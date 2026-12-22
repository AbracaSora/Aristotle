"""Published curriculum and controlled model fixtures."""

import json

import httpx
import pytest
from aristotle_backend.curriculum import publish_curriculum
from aristotle_backend.curriculum_schemas import CurriculumPublication
from aristotle_backend.db import Question


@pytest.fixture
def curriculum(app):
    subjects = [
        {"id": sid, "name": sid, "order": i}
        for i, sid in enumerate(
            ["data-structures", "computer-organization", "operating-systems", "computer-networks"]
        )
    ]
    chapters = [
        {"id": "chapter-a", "subject_id": subjects[0]["id"], "name": "第一章", "order": 0},
        {"id": "chapter-b", "subject_id": subjects[1]["id"], "name": "跨科章节", "order": 1},
    ]
    points, questions = [], []
    # Two prerequisites, cross-subject dependency and a zero-question predecessor.
    layout = [
        ("root", [], 5),
        ("other", [], 3),
        ("child", ["root", "other"], 2),
        ("empty", [], 0),
        ("empty-child", ["empty"], 1),
    ]
    with app.state.sessions() as db:
        for i, (kid, prerequisites, count) in enumerate(layout):
            keys = []
            for j in range(count):
                qid, key = f"fixture-{kid}-{j}", f"fixture-{kid}-{j}:v1"
                row = Question(
                    key=key,
                    question_id=qid,
                    version=1,
                    knowledge_id=kid,
                    prompt=f"{kid} 的自编测试题 {j}",
                    options=["正确选项", "错误选项"],
                    answer="正确选项",
                    explanation="自编内容解析",
                    source="团队自编夹具",
                    status="published",
                    level="understand",
                    dataset="test-authored",
                )
                db.add(row)
                keys.append(key)
                questions.append(
                    {
                        "question_id": qid,
                        "key": key,
                        "version": 1,
                        "knowledge_id": kid,
                        "stem": row.prompt,
                        "options": [{"id": "A", "text": "正确选项"}, {"id": "B", "text": "错误选项"}],
                        "answer": {"option_id": "A"},
                        "explanation": row.explanation,
                        "source": {"type": "authored", "title": row.source},
                        "review_status": "published",
                        "bloom_level": "understand",
                        "dataset": "test-authored",
                        "created_at": "2026-11-23T00:00:00Z",
                        "updated_at": "2026-11-23T00:00:00Z",
                    }
                )
            points.append(
                {
                    "id": kid,
                    "name": kid,
                    "order": i,
                    "subject_id": subjects[int(kid == "child")]["id"],
                    "chapter_id": "chapter-b" if kid == "child" else "chapter-a",
                    "prerequisite_ids": prerequisites,
                    "preset_set": {"id": "preset-" + kid, "version": 1, "question_keys": keys},
                }
            )
        db.flush()
        body = CurriculumPublication.model_validate(
            {
                "graph_version": "contract-fixture",
                "subjects": subjects,
                "chapters": chapters,
                "knowledge_points": points,
                "questions": questions,
            }
        )
        publish_curriculum(db, body)
        db.commit()
    return body.model_dump(mode="json")


@pytest.fixture
def provider(app, monkeypatch):
    monkeypatch.setenv("ARISTOTLE_LLM_BASE_URL", "https://fixture.invalid/v1")
    monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "fixture-model")
    monkeypatch.setenv("ARISTOTLE_LLM_API_KEY", "test-key")
    monkeypatch.setenv("ARISTOTLE_MODEL_RETRIES", "0")
    monkeypatch.setenv("ARISTOTLE_MODEL_DAILY_LIMIT", "200")
    calls = []
    control = {"fail_generation": False, "fail_feedback": False, "invalid": False}

    def reply(request):
        payload = json.loads(request.content)
        content = json.loads(payload["messages"][-1]["content"])
        calls.append(content)
        if "question_count" in content:
            if control["fail_generation"]:
                return httpx.Response(500)
            blueprint = content.get("final_blueprint") or {}
            levels = [k for k, n in blueprint.items() for _ in range(n)]
            prefix = len(calls) if content.get("excluded_stems") else 0
            result = {
                "questions": [
                    {
                        "stem": f"自编变式题 {i}" if not prefix else f"新题 {prefix}-{i}",
                        "options": [{"id": "A", "text": "是"}, {"id": "B", "text": "否"}],
                        "answer": {"option_id": "C" if control["invalid"] else "A"},
                        "explanation": "自编变式解析",
                        "bloom_level": levels[i] if levels else content.get("bloom_level") or "apply",
                    }
                    for i in range(content["question_count"])
                ]
            }
        else:
            if control["fail_feedback"]:
                return httpx.Response(500)
            result = {"summary": "请结合解析回顾。", "suggestions": ["关注操作步骤。"]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

    app.state.model_transport = httpx.MockTransport(reply)
    return calls, control


@pytest.fixture
def rich_bank(curriculum, app):
    """Published v4 point with enough original items for all stage allocations."""
    from copy import deepcopy

    data = deepcopy(curriculum)
    point = data["knowledge_points"][0]
    levels = ("remember", "understand", "apply", "analyze")
    point["final_blueprint"] = dict.fromkeys(levels, 2)
    keys = []
    with app.state.sessions() as db:
        for level in levels:
            for number in range(7):
                qid = f"rich-{level}-{number}"
                key = qid + ":v1"
                item = {
                    **data["questions"][0],
                    "key": key,
                    "question_id": qid,
                    "bloom_level": level,
                    "stem": f"自编试题 {level} {number}",
                }
                data["questions"].append(item)
                keys.append(key)
                db.add(
                    Question(
                        key=key,
                        question_id=qid,
                        version=1,
                        knowledge_id="root",
                        prompt=item["stem"],
                        options=["正确选项", "错误选项"],
                        answer="正确选项",
                        explanation=item["explanation"],
                        source="团队自编夹具",
                        status="published",
                        level=level,
                        dataset=item["dataset"],
                    )
                )
        db.flush()
        point["preset_set"].update(version=2, question_keys=keys)
        publish_curriculum(db, CurriculumPublication.model_validate(data))
        db.commit()
    return data


@pytest.fixture
def scripted(app, provider):
    requests, replies = [], []

    def reply(request):
        data = json.loads(request.content)
        requests.append(data)
        value = replies.pop(0)
        message = value(data) if callable(value) else value
        return httpx.Response(200, json={"choices": [{"message": message}]})

    app.state.model_transport = httpx.MockTransport(reply)
    return requests, replies
