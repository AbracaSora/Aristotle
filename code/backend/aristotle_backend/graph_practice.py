"""Graph practice rounds are independent of historical diagnostic evidence."""

from random import SystemRandom
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from .api_access import fail
from .curriculum import attempt_statistics, lock_user
from .db import Attempt, CurriculumPoint, Graph, Question, Task, TaskProgress
from .prerequisites import qualifying_points, threshold
from .task_storage import store_task

POLICY = "graph-practice-v2"


def graph_questions(db):
    latest: dict[str, Question] = {}
    for question in db.scalars(select(Question).where(Question.status == "published")):
        previous = latest.get(question.question_id)
        if not previous or question.version > previous.version:
            latest[question.question_id] = question
    return sorted((q for q in latest.values() if q.level), key=lambda q: q.key)


def graph_nodes(db):
    graph = db.scalar(select(Graph).order_by(Graph.sequence.desc()).limit(1))
    if not graph:
        fail(503, "尚未发布知识结构")
    return graph


def graph_progress(db, user_id):
    graph = graph_nodes(db)
    attempts = attempt_statistics(db, user_id)
    values: dict[str, dict[str, Any]] = {
        node["id"]: {"total": 0, "completed": 0, "latest_correct_count": 0} for node in graph.nodes
    }
    groups: dict[str, list[str]] = {key: [] for key in values}
    for question in graph_questions(db):
        if question.knowledge_id not in values:
            continue
        groups[question.knowledge_id].append(question.key)
        value = values[question.knowledge_id]
        value["total"] += 1
        row = attempts.get(question.key)
        value["completed"] += int(row is not None)
        value["latest_correct_count"] += int(bool(row and row.latest_correct))
    earned = qualifying_points(db, user_id, groups)
    for key, value in values.items():
        value.update(required_correct_count=threshold(value["total"]), prerequisite_qualified=key in earned)
    for node in graph.nodes:
        unmet = [
            key for key in node["prerequisites"] if not values.get(key, {}).get("prerequisite_qualified")
        ]
        values[node["id"]].update(unlocked=not unmet, unmet_prerequisite_ids=unmet)
    return values


def assert_graph_unlocked(db, user_id, knowledge_id):
    value = graph_progress(db, user_id).get(knowledge_id)
    if value is None:
        fail(404, "知识点不存在或未发布")
    if not value["unlocked"]:
        fail(409, "每个直接先修知识点须全部作答，且各题最近一次正确数至少为题数的三分之二")


def graph_lifecycle(task):
    return task.decision.get("lifecycle", "active")


def graph_tasks(db, user_id, knowledge_id):
    return list(
        db.scalars(
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.decision["knowledge_id"].as_string() == knowledge_id,
            )
            .order_by(Task.created_at.desc(), Task.id.desc())
        )
    )


def completed_before(db, tasks):
    for task in tasks:
        if task.decision.get("graph_practice"):
            if graph_lifecycle(task) == "completed":
                return True
            continue
        progress = db.get(TaskProgress, task.id)
        if progress and progress.status == "completed":
            return True
        answered = set(db.scalars(select(Attempt.question_key).where(Attempt.task_id == task.id)))
        keys = set(task.decision.get("question_keys", []))
        if keys and keys <= answered:
            return True
    return False


def resume_round(db, tasks, keys, version):
    for task in tasks:
        if not task.decision.get("graph_practice") or graph_lifecycle(task) != "active":
            continue
        if set(task.decision["question_keys"]) == set(keys) and task.graph_version == version:
            return task
        task.decision = {**task.decision, "lifecycle": "superseded"}
    return None


def create_graph_round(db, user, knowledge_id, now):
    lock_user(db, user.id)
    assert_graph_mode(db)
    assert_graph_unlocked(db, user.id, knowledge_id)
    graph = graph_nodes(db)
    questions = [q for q in graph_questions(db) if q.knowledge_id == knowledge_id]
    keys = [q.key for q in questions]
    if not keys:
        fail(409, "该知识点没有有效题目")
    tasks = graph_tasks(db, user.id, knowledge_id)
    existing = resume_round(db, tasks, keys, graph.version)
    if existing:
        return existing, False
    review = completed_before(db, tasks)
    if review:
        SystemRandom().shuffle(keys)
    task = Task(
        id=str(uuid4()),
        user_id=user.id,
        mode="practice",
        graph_version=graph.version,
        decision=round_decision(knowledge_id, keys, review, {q.level for q in questions}),
        evidence_snapshot=[],
        created_at=now,
    )
    store_task(db, task)
    return task, True


def round_decision(knowledge_id, keys, review, levels):
    return {
        "graph_practice": True,
        "is_review": review,
        "lifecycle": "active",
        "knowledge_id": knowledge_id,
        "target_level": next(iter(levels)) if len(levels) == 1 else None,
        "question_keys": keys,
        "reason": "复习本知识点全部有效题目" if review else "学习本知识点全部有效题目",
        "warnings": [],
        "policy_version": POLICY,
        "material_ids": [],
        "status": "ready",
    }


def assert_graph_actionable(db, task):
    assert_graph_mode(db)
    assert_graph_unlocked(db, task.user_id, task.decision["knowledge_id"])
    if graph_lifecycle(task) != "active":
        fail(409, "本轮已结束，请重新进入知识点")
    keys = [q.key for q in graph_questions(db) if q.knowledge_id == task.decision["knowledge_id"]]
    if set(keys) != set(task.decision["question_keys"]):
        fail(409, "有效题集已更新，请重新进入知识点")
    if task.graph_version != graph_nodes(db).version:
        fail(409, "知识结构已更新，请重新进入知识点")


def complete_graph_round(db, task, action, now):
    if action != "complete":
        fail(409, "图谱练习仅支持完成本轮；中途退出可继续")
    if graph_lifecycle(task) == "completed":
        return
    assert_graph_actionable(db, task)
    rows = list(db.scalars(select(Attempt).where(Attempt.task_id == task.id)))
    if len(rows) != len(task.decision["question_keys"]):
        fail(409, "尚未完成所有题目，不能标记本轮完成")
    feedback = {
        "answered": len(rows),
        "correct": sum(row.correct for row in rows),
        "knowledge_id": task.decision["knowledge_id"],
        "next_action": "review",
        "message": "本轮作答已保存，可返回地图或再次复习。",
    }
    task.decision = {**task.decision, "lifecycle": "completed", "completed_at": now, "feedback": feedback}


def assert_graph_mode(db):
    if db.scalar(select(CurriculumPoint.id).limit(1)):
        fail(409, "已发布课程请使用预设练习接口")
