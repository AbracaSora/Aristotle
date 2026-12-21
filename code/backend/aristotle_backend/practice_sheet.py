"""Validate one point-practice sheet under the student's existing write lock."""

from pydantic import Field
from sqlalchemy import select

from .api_access import fail
from .curriculum import assert_unlocked
from .db import Attempt, PresetTask, Question, StandardQuestion, TaskQuestion
from .graph_practice import assert_graph_actionable
from .option_order import submission_options
from .schemas import AttemptInput, Input


class PracticeSheet(Input):
    draft_revision: int | None = Field(default=None, ge=0, strict=True)
    answers: list[AttemptInput] = Field(max_length=1000)


def normalize_selection(body, options):
    # Normalize IDs against the frozen option order, preserving old text clients.
    if body.selected_option_id is not None:
        mapping = {chr(65 + i): value for i, value in enumerate(options)}
        selected = mapping.get(body.selected_option_id)
        if selected is None or (body.selected is not None and selected != body.selected):
            fail(422, "选项 ID 无效或与答案文本冲突")
        body.selected = selected


def check_current(db, task):
    if task.decision.get("graph_practice"):
        assert_graph_actionable(db, task)
        return
    point = assert_unlocked(db, task.user_id, task.decision["knowledge_id"])
    preset = point.data["preset_set"]
    binding = db.get(PresetTask, (task.user_id, preset["id"], preset["version"]))
    if not binding or binding.task_id != task.id:
        fail(409, "预设练习已更新，请重新进入知识点")


def validate_sheet_keys(answers, saved, keys):
    supplied = {a.question_key for a in answers}
    if len(supplied) != len(answers) or len({a.submission_id for a in answers}) != len(answers):
        fail(422, "题目和提交编号均不得重复")
    if supplied | saved.keys() != keys or not keys:
        fail(422, "请完成本轮全部题目，不得包含其他题目")


def require_sheet(task):
    if not task.decision.get("graph_practice") and "preset_set_id" not in task.decision:
        fail(409, "仅知识点练习和复习支持整卷提交")
    if "corrects_attempt_id" in task.decision:
        fail(409, "请单独提交订正")


def pending_answers(db, task, sheet):
    require_sheet(task)
    questions = {
        q.key: q
        for q in db.scalars(select(Question).join(TaskQuestion).where(TaskQuestion.task_id == task.id))
    }
    saved = {a.question_key: a for a in db.scalars(select(Attempt).where(Attempt.task_id == task.id))}
    partial = {} if task.decision.get("policy_version") == "mastery-v4" else saved
    validate_sheet_keys(sheet.answers, partial, set(questions))
    used = {a.submission_id for a in saved.values()}
    pending = []
    for item in sheet.answers:
        q = questions[item.question_key]
        normalize_selection(item, submission_options(task, q))
        if requires_save(item, q, saved.get(q.key), used):
            pending.append((q, item))
    if pending:
        check_current(db, task)
        check_revision(task.decision, sheet)
    return pending


def check_revision(decision, sheet):
    if decision.get("policy_version") != "mastery-v4":
        return
    current = decision.get("draft_revision", 0)
    if sheet.draft_revision is None:
        # Older callers can finish an unchanged draft, never overwrite a saved choice.
        saved = decision.get("draft_answers", {})
        choices = {item.question_key: item.selected_option_id for item in sheet.answers}
        if not current or (saved and all(choices.get(k) == v for k, v in saved.items())):
            return
    if sheet.draft_revision != current:
        fail(409, "草稿版本已变化，请重新读取后交卷")


def requires_save(item, question, previous, used):
    if previous:
        if (item.selected, item.submission_id) != (previous.selected, previous.submission_id):
            fail(409, "已提交的答案不能更改，请重新打开练习")
        return False
    if item.submission_id in used:
        fail(409, "提交编号已被其他作答使用")
    if question.status != "published" or item.selected not in question.options:
        fail(422, "题目已停用或选项无效，请重新打开练习")
    return True


class PracticeDraft(Input):
    answers: dict[str, str] = Field(max_length=1000)
    revision: int = Field(ge=0)


def save_draft(db, task, body):
    decision = task.decision
    if decision.get("policy_version") != "mastery-v4" or "corrects_attempt_id" in decision:
        fail(409, "本任务不支持普通练习草稿")
    check_current(db, task)
    if db.scalar(select(Attempt.id).where(Attempt.task_id == task.id).limit(1)):
        fail(409, "本轮已经交卷")
    if body.revision != decision.get("draft_revision", 0):
        fail(409, "草稿已在其他页面更新，请重新打开练习")
    keys = set(db.scalars(select(TaskQuestion.question_key).where(TaskQuestion.task_id == task.id)))
    for key, option in body.answers.items():
        snapshot = db.get(StandardQuestion, key)
        if key not in keys or not snapshot:
            fail(422, "题目不属于本轮试卷")
        if option not in {item["id"] for item in snapshot.data["options"]}:
            fail(422, "选项 ID 无效")
    task.decision = {
        **decision,
        "draft_answers": dict(body.answers),
        "draft_revision": body.revision + 1,
    }
