import json
from uuid import uuid4

import pytest
from aristotle_backend.config import PROJECT_ROOT
from aristotle_backend.db import Attempt, DiagnosticRound, Graph, LearningScope, Question
from aristotle_backend.design_seed import seed_design_flow
from aristotle_backend.resource_seed import import_resource_demo, validate_resource_question
from sqlalchemy import func, select


def test_resource_demo_replaces_learning_data_and_preserves_history(app, client, login):
    seed_design_flow(app.state.sessions)
    headers = login()
    assert (
        client.patch("/api/v1/learning-scope", headers=headers, json={"scope_id": "stack"}).status_code == 200
    )
    diagnostic = client.post("/api/v1/diagnostics", headers=headers, json={}).json()
    task_id = diagnostic["segments"][0]["task_id"]
    client.post(f"/api/v1/tasks/{task_id}/actions", headers=headers, json={"action": "accept"})
    task = client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()
    question = task["questions"][0]
    with app.state.sessions() as db:
        answer = db.get(Question, question["key"]).answer
    assert (
        client.post(
            f"/api/v1/tasks/{task_id}/attempts",
            headers=headers,
            json={
                "question_key": question["key"],
                "selected": answer,
                "submission_id": str(uuid4()),
            },
        ).status_code
        == 200
    )

    first = import_resource_demo(app.state.sessions)
    second = import_resource_demo(app.state.sessions)
    assert first == {
        "knowledge_points": 203,
        "questions": 2030,
        "inserted_questions": 2030,
        "supplemental_questions": 9,
        "inserted_supplemental": 9,
        "scopes": 24,
        "graph_version": first["graph_version"],
    }
    assert second["inserted_questions"] == second["inserted_supplemental"] == 0

    with app.state.sessions() as db:
        active = db.scalar(select(Graph).order_by(Graph.sequence.desc()).limit(1))
        assert active.version == first["graph_version"] and len(active.nodes) == 203
        assert db.scalar(select(func.count()).select_from(Attempt)) == 1
        assert (
            db.scalar(
                select(func.count()).select_from(Question).where(Question.source.like("resource 本地演示题%"))
            )
            == 2039
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(LearningScope)
                .where(LearningScope.id.like("resource-%"), LearningScope.published.is_(True))
            )
            == 24
        )
        assert not db.get(LearningScope, "stack").published

    context = client.get("/api/v1/learning-context", headers=headers).json()
    assert context["selected_scope"] is None
    client.patch(
        "/api/v1/learning-scope", headers=headers, json={"scope_id": "resource-DS-1"}
    ).raise_for_status()
    knowledge = client.get("/api/v1/knowledge", headers=headers).json()
    assert knowledge["nodes"] and all(node["id"].startswith("DS-") for node in knowledge["nodes"])
    assert client.get("/api/v1/history", headers=headers).json()["total"] == 1
    next_diagnostic = client.post("/api/v1/diagnostics", headers=headers, json={})
    assert next_diagnostic.status_code == 201, next_diagnostic.text
    first_segment = next_diagnostic.json()["segments"][0]
    next_task = client.get(f"/api/v1/tasks/{first_segment['task_id']}", headers=headers).json()
    assert next_task["questions"][0]["question_id"].startswith("DS-")


def test_resource_import_rolls_back_earlier_points_when_a_later_point_has_no_questions(app, tmp_path):
    original = PROJECT_ROOT / "resource" / "data-structures"
    points = [json.loads(line) for line in (original / "knowledge_points.jsonl").read_text().splitlines()[:2]]
    first_question = json.loads((original / "questions.jsonl").read_text().splitlines()[0])
    assert first_question["knowledge_point_id"] == points[0]["id"]
    manifest = {
        "exports": {"graph": "graph.json"},
        "subjects": [{"directory": ".", "subject": "数据结构", "knowledge_points": 2, "questions": 1}],
        "total_knowledge_points": 2,
        "total_questions": 1,
    }
    graph = {"nodes": [{"id": point["id"], "prerequisites": []} for point in points]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "graph.json").write_text(json.dumps(graph))
    (tmp_path / "knowledge_points.jsonl").write_text("\n".join(map(json.dumps, points)))
    (tmp_path / "questions.jsonl").write_text(json.dumps(first_question))
    with pytest.raises(ValueError, match="知识点没有题目"):
        import_resource_demo(app.state.sessions, tmp_path)
    with app.state.sessions() as db:
        assert db.scalar(select(Graph).where(Graph.version.like("resource-demo-%"))) is None
        assert db.scalar(select(Question).where(Question.question_id == first_question["id"])) is None


def test_all_resource_chapters_keep_external_prerequisites(app, client, login):
    import_resource_demo(app.state.sessions)
    headers = login()
    scopes = client.get("/api/v1/scopes", headers=headers).json()["items"]
    chapters = [s for s in scopes if s["published"]]
    assert len(chapters) == 24
    for chapter in chapters:
        ids = set(chapter["knowledge_ids"])
        client.patch(
            "/api/v1/learning-scope", headers=headers, json={"scope_id": chapter["id"]}
        ).raise_for_status()
        state = client.get("/api/v1/learning-state", headers=headers)
        state.raise_for_status()
        assert {s["knowledge_id"] for s in state.json()["states"]} == ids
        atlas = client.get("/api/v1/knowledge-map", headers=headers).json()
        nodes = {n["id"]: n for n in atlas["nodes"]}
        assert len(nodes) == 203
        for s in state.json()["states"]:
            assert set(s["unmet_prerequisites"]) == set(nodes[s["knowledge_id"]]["prerequisites"])
        diagnostic = client.post("/api/v1/diagnostics", headers=headers, json={})
        assert diagnostic.status_code == 201, (chapter["id"], diagnostic.text)
        assert {s["knowledge_id"] for s in diagnostic.json()["segments"]} == ids


@pytest.mark.parametrize("level", ["understand", "apply"])
def test_stack_retest_uses_fresh_questions_and_only_preset_items_count_toward_completion(
    app, client, login, level
):
    import_resource_demo(app.state.sessions)
    h = login()
    client.patch("/api/v1/learning-scope", headers=h, json={"scope_id": "resource-DS-3"}).raise_for_status()
    target = {"knowledge_id": "DS-stack", "target_level": level}
    # At launch only one non-preset segment was available. Publish the remaining
    # inventory after the chapter assessment so the first local retest is fresh.
    with app.state.sessions() as db:
        chapter_ids = db.get(LearningScope, "resource-DS-3").knowledge_ids
        quiz = db.scalar(
            select(Question).where(
                Question.knowledge_id.in_(chapter_ids),
                Question.knowledge_id != "DS-stack",
                Question.status == "published",
            )
        )
        stocked = db.scalars(
            select(Question).where(
                Question.knowledge_id.in_(db.get(LearningScope, "resource-DS-3").knowledge_ids),
                Question.key != quiz.key,
                Question.status == "published",
            )
        ).all()
        keys = [q.key for q in stocked]
        for q in stocked:
            q.status = "retired"
        db.commit()
    initial = client.post("/api/v1/diagnostics", headers=h, json={}).json()
    assert initial["kind"] == "initial" and initial["missing"]
    url = "/api/v1/tasks/" + initial["segments"][0]["task_id"]
    q = client.post(url + "/actions", headers=h, json={"action": "accept"}).json()["task"]["questions"][0]
    client.post(
        url + "/attempts",
        headers=h,
        json={"question_key": q["key"], "selected": q["options"][0], "submission_id": str(uuid4())},
    ).raise_for_status()
    client.post(url + "/actions", headers=h, json={"action": "complete"}).raise_for_status()
    with app.state.sessions() as db:
        for q in db.scalars(select(Question).where(Question.key.in_(keys))):
            q.status = "published"
        db.commit()
    with app.state.sessions() as db:
        inventory = set(
            db.scalars(
                select(Question.question_id).where(
                    Question.knowledge_id == "DS-stack",
                    Question.level == level,
                    Question.status == "published",
                )
            )
        )
    preset_path = PROJECT_ROOT / "resource/data-structures/questions.jsonl"
    preset_ids = {json.loads(line)["id"] for line in preset_path.read_text().splitlines()}
    rounds = []
    for round_index in range((len(inventory) + 2) // 3 + 1):
        response = client.post("/api/v1/diagnostics", headers=h, json=target)
        response.raise_for_status()
        (segment,) = response.json()["segments"]
        path = f"/api/v1/tasks/{segment['task_id']}"
        task = client.post(path + "/actions", headers=h, json={"action": "accept"}).json()["task"]
        with app.state.sessions() as db:
            (entry,) = db.get(DiagnosticRound, response.json()["id"]).blueprint
            expected_fresh = min(3, max(0, len(inventory) - round_index * 3))
            assert entry["fresh_count"] == expected_fresh
        assert any("曾练习过" in w for w in task["warnings"]) == (expected_fresh < 3)
        assert len(task["questions"]) == 3
        rounds.append({q["question_id"] for q in task["questions"]})
        for q in task["questions"]:
            assert q["level"] == level
            client.post(
                path + "/attempts",
                headers=h,
                json={
                    "question_key": q["key"],
                    "selected": q["options"][0],
                    "submission_id": str(uuid4()),
                },
            ).raise_for_status()
        client.post(path + "/actions", headers=h, json={"action": "complete"}).raise_for_status()
        states = client.get("/api/v1/learning-state", headers=h).json()["states"]
        stack = next(s for s in states if s["knowledge_id"] == "DS-stack")
        assert next(d["count"] for d in stack["cognitive"] if d["level"] == level) == 3
    assert rounds[0].isdisjoint(rounds[1])
    assert set.union(*rounds) == inventory
    assert rounds[-1] == rounds[0]
    progress = client.get("/api/v1/knowledge-points/DS-stack/progress", headers=h).json()
    assert progress["total_count"] == 10
    assert progress["completed_count"] == len(inventory & preset_ids)


def test_supplement_cannot_reuse_a_preset_question_id(app, tmp_path):
    root = PROJECT_ROOT / "resource"
    manifest = json.loads((root / "manifest.json").read_text())
    for name in ["manifest.json", "exports", *(s["directory"] for s in manifest["subjects"])]:
        (tmp_path / name).symlink_to(root / name)
    existing = (root / "data-structures" / "questions.jsonl").read_text().splitlines()[0]
    (tmp_path / "supplemental_diagnostics.jsonl").write_text(existing)
    with pytest.raises(ValueError, match="题号重复"):
        import_resource_demo(app.state.sessions, tmp_path)
    with app.state.sessions() as db:
        assert db.scalar(select(Graph).where(Graph.version.like("resource-demo-%"))) is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"knowledge_point_id": "absent"}, "引用未知知识点"),
        ({"cognitive_level_candidate": "absent"}, "认知层级无效"),
        ({"answer": "X"}, "答案不在选项中"),
        ({"options": dict.fromkeys("ABCD", "重复")}, "选项文本重复"),
    ],
)
def test_diagnostic_supplement_validates_each_question(change, message):
    path = PROJECT_ROOT / "resource" / "supplemental_diagnostics.jsonl"
    question = json.loads(path.read_text().splitlines()[0])
    with pytest.raises(ValueError, match=message):
        validate_resource_question(question | change, {"DS-stack"})


def test_resource_publication_batches_question_reads(app):
    from sqlalchemy import event

    reads = []

    def record(_connection, _cursor, statement, *_args):
        sql = " ".join(statement.lower().split())
        if sql.startswith("select") and (" from questions " in sql or " from standard_questions " in sql):
            reads.append(sql)

    event.listen(app.state.engine, "before_cursor_execute", record)
    try:
        count = json.loads((PROJECT_ROOT / "resource/manifest.json").read_text())["total_questions"]
        chunks = (count + 499) // 500
        for expected in (count, 0):
            reads.clear()
            assert import_resource_demo(app.state.sessions)["inserted_questions"] == expected
            # At most six reads per 500-key batch across both versioned tables.
            assert 0 < len(reads) <= 6 * chunks
    finally:
        event.remove(app.state.engine, "before_cursor_execute", record)
