from uuid import uuid4

import pytest
from aristotle_backend.db import LearningScope, Material, Question, ServiceJob, SourceChunk
from aristotle_backend.design_seed import seed_design_flow
from sqlalchemy import select


@pytest.fixture
def design(app):
    seed_design_flow(app.state.sessions)
    with app.state.sessions.begin() as db:
        db.add(
            LearningScope(
                id="test-linear",
                title="单知识点测试章",
                knowledge_ids=["linear"],
                description="独立测试章节",
                published=True,
            )
        )
    return app


def choose(client, h, scope="stack"):
    r = client.patch("/api/v1/learning-scope", headers=h, json={"scope_id": scope})
    assert r.status_code == 200, r.text


def action(client, h, task_id, kind):
    r = client.post(f"/api/v1/tasks/{task_id}/actions", headers=h, json={"action": kind})
    assert r.status_code == 200, r.text
    return r.json()


def diagnose_all(client, h, app, weak_apply=False, body=None, wrong_point=None):
    r = client.post("/api/v1/diagnostics", headers=h, json=body or {})
    assert r.status_code == 201, r.text
    diagnostic = r.json()
    for segment in diagnostic["segments"]:
        task_id = segment["task_id"]
        task = action(client, h, task_id, "accept")["task"]
        for q in task["questions"]:
            with app.state.sessions() as db:
                row = db.get(Question, q["key"])
                answer = (
                    next(o for o in row.options if o != row.answer)
                    if (weak_apply and q["level"] == "apply") or row.knowledge_id == wrong_point
                    else row.answer
                )
            r = client.post(
                f"/api/v1/tasks/{task_id}/attempts",
                headers=h,
                json={"question_key": q["key"], "selected": answer, "submission_id": str(uuid4())},
            )
            assert r.status_code == 200, r.text
        action(client, h, task_id, "complete")
    return client.get(f"/api/v1/diagnostics/{diagnostic['id']}", headers=h).json()


def test_original_ac04_two_learners_get_different_plans_and_review_retest_does_not_fake_mastery(
    client, login, design
):
    first, second = login(), login("student2")
    for h in (first, second):
        choose(client, h)
    assert diagnose_all(client, first, design, weak_apply=True)["status"] == "completed"
    assert diagnose_all(client, second, design)["status"] == "completed"
    a = client.post("/api/v1/tasks", headers=first, json={"knowledge_id": "stack"}).json()
    b = client.post("/api/v1/tasks", headers=second, json={"knowledge_id": "stack"}).json()
    assert a["activity"] == "material_review" and a["resources"]
    assert b["activity"] == "practice"
    assert "两道不同" in a["reason"]
    before = client.get("/api/v1/learning-state", headers=first).json()["states"]
    action(client, first, a["id"], "accept")
    completed = action(client, first, a["id"], "complete")["task"]
    assert completed["feedback"]["next_action"] == "retest"
    assert client.get("/api/v1/learning-state", headers=first).json()["states"] == before
    diagnose_all(client, first, design, body={"knowledge_id": "stack", "target_level": "apply"})
    after = client.get("/api/v1/learning-state", headers=first).json()["states"]
    stack = next(s for s in after if s["knowledge_id"] == "stack")
    assert stack["status"] == "provisional"
    assert len(client.get("/api/v1/history", headers=first).json()["items"]) == 12


def test_scope_is_explicit_unsupported_does_not_reset_history_and_cross_scope_tasks_cannot_mutate(
    client, login, design
):
    h = login()
    assert client.post("/api/v1/tasks", headers=h, json={}).status_code == 422
    choose(client, h, "test-linear")
    diagnostic = client.post("/api/v1/diagnostics", headers=h, json={}).json()
    segment = diagnostic["segments"][0]
    assert (
        client.post(
            f"/api/v1/tasks/{segment['task_id']}/attempts",
            headers=h,
            json={"question_key": "l1:v1", "selected": "一对一", "submission_id": str(uuid4())},
        ).status_code
        == 409
    )
    choose(client, h, "stack")
    assert (
        client.post(
            f"/api/v1/tasks/{segment['task_id']}/actions", headers=h, json={"action": "accept"}
        ).status_code
        == 409
    )
    assert (
        client.patch("/api/v1/learning-scope", headers=h, json={"scope_id": "os-planned"}).status_code == 409
    )
    assert client.get("/api/v1/learning-context", headers=h).json()["selected_scope"]["id"] == "stack"


def test_task_accept_skip_replace_and_premature_complete_are_real_states(client, login, design):
    h = login()
    choose(client, h, "test-linear")
    diagnose_all(client, h, design)
    task = client.post("/api/v1/tasks", headers=h, json={"knowledge_id": "linear"}).json()
    assert task["lifecycle"] == "pending"
    assert (
        client.post(f"/api/v1/tasks/{task['id']}/actions", headers=h, json={"action": "complete"}).status_code
        == 409
    )
    result = action(client, h, task["id"], "replace")
    assert result["task"]["lifecycle"] == "superseded"
    assert result["replacement"]["status"] == "material_review"
    assert not result["replacement"]["questions"]
    skipped = action(client, h, result["replacement"]["id"], "skip")
    assert skipped["task"]["lifecycle"] == "skipped"
    assert client.get("/api/v1/learning-timeline", headers=h).json()["items"]


def test_mock_pdf_requires_confirmation_and_deleted_private_chunks_and_jobs_are_purged(client, login, design):
    h = login()
    other = login("student2")
    choose(client, h)
    r = client.post(
        "/api/v1/material-imports",
        headers=h,
        json={"source_type": "text", "title": "私有资料", "text": "栈的私有段落\n\n第二段私人内容"},
    )
    job = r.json()
    assert job["status"] == "queued"
    assert client.get("/api/v1/jobs/" + job["id"], headers=other).status_code == 404
    result = client.post("/api/v1/jobs/" + job["id"] + "/run", headers=h).json()
    mid = result["result"]["material_id"]
    material = client.get("/api/v1/materials", headers=h).json()["items"][0]
    assert len(material["chunks"]) == 2 and all(c["status"] == "pending" for c in material["chunks"])
    chunk = material["chunks"][0]
    path = f"/api/v1/materials/{mid}/chunks/{chunk['id']}"
    assert (
        client.patch(path, headers=other, json={"knowledge_id": "stack", "status": "confirmed"}).status_code
        == 404
    )
    assert (
        client.patch(path, headers=h, json={"knowledge_id": "stack", "status": "confirmed"}).status_code
        == 200
    )
    assert client.delete("/api/v1/materials/" + mid, headers=h).status_code == 204
    with design.state.sessions() as db:
        assert db.get(Material, mid).text == ""
        assert all(
            c.text == "" for c in db.scalars(select(SourceChunk).where(SourceChunk.material_id == mid))
        )
        stored = db.get(ServiceJob, job["id"])
        assert "私有" not in str(stored.params) and "私人" not in str(stored.result)
    assert client.post("/api/v1/material-imports/pdf", headers=h).status_code == 422


@pytest.mark.parametrize("scenario", ["scanned", "encrypted", "oversize", "timeout"])
def test_import_failures_do_not_publish_material(client, login, design, scenario):
    h = login()
    choose(client, h)
    job = client.post(
        "/api/v1/material-imports",
        headers=h,
        json={"source_type": "pdf_mock", "title": "样例", "scenario": scenario},
    ).json()
    result = client.post("/api/v1/jobs/" + job["id"] + "/run", headers=h).json()
    assert result["status"] == "failed" and result["implementation"] == "mock"
    assert not client.get("/api/v1/materials", headers=h).json()["items"]


def test_mock_annotation_config_roles_failure_and_review_gate(client, login, design, monkeypatch):
    editor, admin, h = login("editor"), login("admin"), login()
    assert client.get("/api/v1/admin/provider-settings", headers=editor).status_code == 403
    assert client.get("/api/v1/admin/provider-settings", headers=admin).status_code == 200
    draft = {
        "question_id": "flow_new",
        "version": 1,
        "knowledge_id": "linear",
        "prompt": "测试",
        "options": ["A", "B"],
        "answer": "B",
        "explanation": "样例",
        "source": "自编",
    }
    assert client.post("/api/v1/admin/questions", headers=editor, json=draft).status_code == 201
    job = client.post(
        "/api/v1/admin/questions/flow_new:v1/annotation-jobs",
        headers=editor,
        json={"scenario": "invalid_output", "suggested_level": "understand"},
    ).json()
    failed = client.post("/api/v1/jobs/" + job["id"] + "/run", headers=editor).json()
    assert failed["status"] == "failed" and failed["result"]["real_external_calls"] == 0
    assert client.post("/api/v1/jobs/" + job["id"] + "/retry", headers=editor).status_code == 409
    job = client.post("/api/v1/admin/questions/flow_new:v1/annotation-jobs", headers=editor, json={}).json()
    result = client.post("/api/v1/jobs/" + job["id"] + "/run", headers=editor).json()
    assert result["result"]["requires_review"]
    replay = client.post("/api/v1/jobs/" + job["id"] + "/run", headers=editor).json()
    assert result["result"]["candidate_id"] == replay["result"]["candidate_id"]
    candidates = client.get("/api/v1/admin/candidates", headers=editor).json()["items"]
    assert next(c for c in candidates if c["id"] == result["result"]["candidate_id"])["needs_attention"]
    assert client.get("/api/v1/admin/jobs", headers=h).status_code == 403
    monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "")
    assert client.post("/api/v1/admin/providers/live", headers=admin).status_code == 501


def test_report_retirement_reason_and_role_changes_are_audited(client, login, design):
    h, editor, admin = login(), login("editor"), login("admin")
    choose(client, h, "test-linear")
    diagnose_all(client, h, design)
    r = client.post(
        "/api/v1/content-reports",
        headers=h,
        json={"question_key": "l1:v1", "category": "label", "message": "请复核标签"},
    )
    assert r.status_code == 201
    result = client.post(
        "/api/v1/admin/content-reports/" + r.json()["id"] + "/resolve",
        headers=editor,
        json={"action": "retire", "reason": "样例：暂存争议，等待内容复核"},
    )
    assert result.status_code == 200
    history = client.get("/api/v1/history", headers=h).json()["items"]
    retired = next(a for a in history if a["question_key"] == "l1:v1")
    assert retired["retirement_reason"]
    assert retired["prompt"] == "线性结构中，元素之间的基本关系是？"
    assert client.get("/api/v1/admin/content-reports", headers=h).status_code == 403
    assert (
        client.patch(
            "/api/v1/admin/users/student2/role", headers=admin, json={"role": "maintainer"}
        ).status_code
        == 200
    )
    assert any(
        a["action"] == "role_changed"
        for a in client.get("/api/v1/admin/audit", headers=editor).json()["items"]
    )


def test_import_jobs_survive_refresh_and_only_owner_can_list_them(client, login, design):
    h, other = login(), login("student2")
    choose(client, h)
    job = client.post(
        "/api/v1/material-imports", headers=h, json={"source_type": "text", "title": "可恢复", "text": "段落"}
    ).json()
    assert client.get("/api/v1/jobs", headers=h).json()["items"][0]["id"] == job["id"]
    assert client.get("/api/v1/jobs", headers=other).json()["items"] == []
    assert client.get("/api/v1/admin/jobs", headers=login("editor")).json()["items"] == []


def test_retired_question_in_unfinished_diagnostic_can_rebuild_without_losing_history(client, login, design):
    h, editor = login(), login("editor")
    choose(client, h, "test-linear")
    diagnostic = client.post("/api/v1/diagnostics", headers=h, json={}).json()
    task_id = diagnostic["segments"][0]["task_id"]
    action(client, h, task_id, "accept")
    assert (
        client.post(
            f"/api/v1/tasks/{task_id}/attempts",
            headers=h,
            json={"question_key": "l1:v1", "selected": "一对一", "submission_id": str(uuid4())},
        ).status_code
        == 200
    )
    client.post("/api/v1/admin/questions/l2:v1/retire", headers=editor)
    rebuilt = client.post(f"/api/v1/diagnostics/{diagnostic['id']}/restart", headers=h)
    assert rebuilt.status_code == 201, rebuilt.text
    task = client.get("/api/v1/tasks/" + rebuilt.json()["segments"][0]["task_id"], headers=h).json()
    assert "l2:v1" not in task["question_keys"] and task["warnings"]
    assert client.get(f"/api/v1/tasks/{task_id}", headers=h).json()["lifecycle"] == "superseded"
    assert client.get("/api/v1/history", headers=h).json()["total"] == 1


def test_mock_annotation_quota_reservation_is_atomic_and_retries_count(client, login, design):
    from concurrent.futures import ThreadPoolExecutor

    editor, admin = login("editor"), login("admin")
    assert (
        client.patch(
            "/api/v1/admin/provider-settings", headers=admin, json={"daily_annotation_limit": 1, "retries": 0}
        ).status_code
        == 200
    )
    draft = {
        "question_id": "quota_test",
        "version": 1,
        "knowledge_id": "linear",
        "prompt": "测试",
        "options": ["A", "B"],
        "answer": "A",
        "explanation": "样例",
        "source": "自编",
    }
    client.post("/api/v1/admin/questions", headers=editor, json=draft)

    def reserve(_):
        return client.post(
            "/api/v1/admin/questions/quota_test:v1/annotation-jobs",
            headers=editor,
            json={"scenario": "timeout"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(reserve, range(2)))
    assert sorted(statuses) == [202, 429]
    job = client.get("/api/v1/admin/jobs", headers=editor).json()["items"][0]
    client.post("/api/v1/jobs/" + job["id"] + "/run", headers=editor)
    assert client.post("/api/v1/jobs/" + job["id"] + "/retry", headers=editor).status_code == 429
    assert client.get("/api/v1/admin/audit", headers=admin).status_code == 200


def test_unauthorized_role_action_is_audited_without_request_body(client, login, design):
    secret = "private body should not be copied"
    result = client.post("/api/v1/admin/questions", headers=login(), json={"text": secret})
    assert result.status_code == 403
    events = client.get("/api/v1/admin/audit", headers=login("admin")).json()["items"]
    denied = next(e for e in events if e["action"] == "access_denied")
    assert denied["actor_id"] == "student1" and secret not in str(denied)


def test_understanding_supported_but_application_evidence_insufficient_selects_application(
    client, login, design
):
    h = login()
    choose(client, h)
    with design.state.sessions() as db:
        hidden = list(
            db.scalars(
                select(Question).where(
                    Question.knowledge_id == "stack",
                    Question.level == "apply",
                    Question.key != "wf_stack_a1:v1",
                )
            )
        )
        keys = [q.key for q in hidden]
        for q in hidden:
            q.status = "retired"
        db.commit()
    diagnose_all(client, h, design, weak_apply=True)
    with design.state.sessions() as db:
        for key in keys:
            db.get(Question, key).status = "published"
        db.commit()
    result = client.post("/api/v1/tasks", headers=h, json={"knowledge_id": "stack"}).json()
    assert result["knowledge_id"] == "stack"
    assert result["target_level"] == "apply" and result["activity"] == "practice"
    assert "理解题已有多题支持" in result["reason"]
    assert len(result["questions"]) == 3


@pytest.mark.parametrize(
    "source_case", ["own-confirmed", "own-pending", "other-user", "deleted", "other-point"]
)
@pytest.mark.parametrize(
    "scenario",
    [
        "missing-prerequisite",
        "missing-label",
        "unseen-retest",
        "two-errors",
        "one-published",
        "explicit-understand",
    ],
)
def test_thirty_point_practices_respect_evidence_content_and_owner(
    client, login, design, scenario, source_case
):
    h = login()
    choose(client, h)
    diagnose_all(
        client,
        h,
        design,
        weak_apply=scenario == "two-errors",
        wrong_point="linear" if scenario == "missing-prerequisite" else None,
    )
    owner = login("student2") if source_case == "other-user" else h
    point = "linear" if source_case == "other-point" else "stack"
    note = client.post(
        "/api/v1/materials",
        headers=owner,
        json={"title": "范围验证", "text": "自编来源", "knowledge_id": point},
    )
    note.raise_for_status()
    key = note.json()["id"]
    if source_case != "own-pending":
        client.patch(
            "/api/v1/materials/" + key, headers=owner, json={"knowledge_id": point, "confirmed": True}
        ).raise_for_status()
    if source_case == "deleted":
        client.delete("/api/v1/materials/" + key, headers=owner).raise_for_status()

    with design.state.sessions() as db:
        stack_apply = db.scalars(
            select(Question)
            .where(
                Question.knowledge_id == "stack", Question.level == "apply", Question.status == "published"
            )
            .order_by(Question.key)
        ).all()
        if scenario == "one-published":
            for q in stack_apply[:-1]:
                q.status = "retired"
            db.commit()
    level = {"explicit-understand": "understand", "missing-label": "analyze"}.get(scenario, "apply")
    response = client.post("/api/v1/tasks", headers=h, json={"knowledge_id": "stack", "target_level": level})
    if scenario == "missing-prerequisite":
        assert response.status_code == 409 and "先修" in response.text
        return
    assert response.status_code == 201, response.text
    plan = response.json()
    assert plan["knowledge_id"] == "stack" and plan["graph_version"] and plan["policy_version"]
    assert plan["evidence_facts"] and plan["reason"]
    assert any(r["id"] == key for r in plan["resources"]) == (source_case == "own-confirmed")
    if scenario in {"two-errors", "missing-label"}:
        assert plan["activity"] == "material_review" and not plan["question_keys"]
        if scenario == "two-errors":
            assert plan["target_level"] == "understand" and "两道不同" in plan["reason"]
        return
    assert plan["target_level"] == level and plan["activity"] == "practice"
    assert len(set(plan["question_keys"])) == (1 if scenario == "one-published" else 3)
    assert all(
        q["status"] == "published" and q["level"] == level and q["knowledge_id"] == "stack"
        for q in plan["questions"]
    )
    if scenario == "unseen-retest":
        seen = {r["question_key"] for r in client.get("/api/v1/history?limit=100", headers=h).json()["items"]}
        assert seen.isdisjoint(plan["question_keys"])
    if scenario == "one-published":
        assert plan["warnings"]


def test_explicit_level_takes_precedence_after_understanding_diagnostic(client, login, design):
    headers = login()
    choose(client, headers)
    diagnose_all(client, headers, design)
    diagnose_all(client, headers, design, body={"knowledge_id": "stack", "target_level": "understand"})
    payload = {"knowledge_id": "stack", "target_level": "understand"}
    response = client.post("/api/v1/tasks", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["activity"] == "practice"
    assert result["target_level"] == "understand"
    assert [q["level"] for q in result["questions"]] == ["understand"] * 3


def test_restarted_diagnostic_recognizes_answered_older_version_only_for_its_student(client, login, design):
    student, peer = login(), login("student2")
    for headers in (student, peer):
        choose(client, headers, "test-linear")
    first = client.post("/api/v1/diagnostics", headers=student, json={}).json()
    task = action(client, student, first["segments"][0]["task_id"], "accept")["task"]
    q = task["questions"][0]
    client.post(
        f"/api/v1/tasks/{task['id']}/attempts",
        headers=student,
        json={"question_key": q["key"], "selected": q["options"][0], "submission_id": str(uuid4())},
    ).raise_for_status()
    with design.state.sessions() as db:
        old = db.get(Question, q["key"])
        old.status = "retired"
        new_key = old.question_id + ":v2"
        db.add(
            Question(
                key=new_key,
                question_id=old.question_id,
                version=2,
                knowledge_id=old.knowledge_id,
                prompt=old.prompt,
                options=old.options,
                answer=old.answer,
                explanation=old.explanation,
                source=old.source,
                status="published",
                level=old.level,
                dataset=old.dataset,
            )
        )
        db.commit()

    restart = client.post(f"/api/v1/diagnostics/{first['id']}/restart", headers=student)
    restart.raise_for_status()
    repeated = action(client, student, restart.json()["segments"][0]["task_id"], "accept")["task"]
    assert repeated["questions"][-1]["key"] == new_key
    assert any("有 1 道曾练习过" in w for w in repeated["warnings"])

    other = client.post("/api/v1/diagnostics", headers=peer, json={}).json()
    fresh = action(client, peer, other["segments"][0]["task_id"], "accept")["task"]
    assert fresh["questions"][0]["key"] == new_key
    assert not fresh["warnings"]


def test_practice_and_replacement_rank_by_student_history_across_diagnostic_rounds(client, login, design):
    from aristotle_backend.db import LearnerProfile

    with design.state.sessions() as db:
        for i in range(4, 8):
            db.add(
                Question(
                    key=f"l{i}:v1",
                    question_id=f"l{i}",
                    version=1,
                    knowledge_id="linear",
                    level="remember",
                    prompt=f"顺序表下标从 0 开始，第 {i} 个元素的下标是多少？",
                    options=[str(i - 1), str(i)],
                    answer=str(i - 1),
                    explanation="下标比位序小一。",
                    source="测试夹具",
                    status="published",
                )
            )
        db.commit()
    student = login()
    choose(client, student, "test-linear")
    target = {"knowledge_id": "linear", "target_level": "remember"}
    for expected in ([1, 2, 3], [4, 5, 6]):
        diagnostic = diagnose_all(client, student, design, body=None if expected[0] == 1 else target)
        segment_id = diagnostic["segments"][0]["task_id"]
        task = client.get(f"/api/v1/tasks/{segment_id}", headers=student).json()
        assert task["question_keys"] == [f"l{i}:v1" for i in expected]
    states = client.get("/api/v1/learning-state", headers=student).json()["states"]
    assert states[0]["evidence_count"] == 3

    expected_keys = ["l7:v1", "l1:v1", "l2:v1"]
    plan = client.post("/api/v1/tasks", headers=student, json=target).json()
    assert plan["question_keys"] == expected_keys
    replaced = client.post(
        f"/api/v1/tasks/{plan['id']}/actions",
        headers=student,
        json={
            "action": "replace",
            "reason": "换一组题",
        },
    )
    replaced.raise_for_status()
    assert replaced.json()["replacement"]["question_keys"] == ["l3:v1", "l4:v1", "l5:v1"]

    with design.state.sessions() as db:
        db.delete(db.get(LearnerProfile, "student1"))
        db.commit()
    assert client.post("/api/v1/tasks", headers=student, json=target).json()["question_keys"] == expected_keys
    peer = client.post("/api/v1/tasks", headers=login("student2"), json=target)
    assert peer.json()["question_keys"] == ["l1:v1", "l2:v1", "l3:v1"]


def test_chapter_initial_and_targeted_retest_have_independent_completion(client, login, design):
    headers = login()
    choose(client, headers)

    def context():
        return client.get("/api/v1/learning-context", headers=headers).json()

    def start(body):
        return client.post("/api/v1/diagnostics", headers=headers, json=body)

    target = {"knowledge_id": "stack", "target_level": "apply"}
    assert start(target).status_code == 409
    assert start({"target_level": "apply"}).status_code == 422
    assert start({"knowledge_id": "unknown"}).status_code == 422
    preview = context()["initial_preview"]
    assert preview == {"point_count": 2, "question_count": 9, "segment_count": 3}
    initial = diagnose_all(client, headers, design)
    assert initial["kind"] == "initial" and initial["question_count"] == preview["question_count"]
    assert {"knowledge_id": "linear", "level": "analyze"} in initial["missing"]
    assert start({}).status_code == 409
    retest = start(target).json()
    assert context()["stage"] == "retest"
    assert context()["initial_completed"]
    assert context()["diagnostic"]["kind"] == "retest"
    assert start(target).status_code == 409
    assert client.post("/api/v1/tasks", headers=headers, json={"knowledge_id": "stack"}).status_code == 409
    restart = client.post(f"/api/v1/diagnostics/{retest['id']}/restart", headers=headers).json()
    assert restart["kind"] == "retest" and restart["question_count"] == 3
    (segment,) = restart["segments"]
    task_id = segment["task_id"]
    task = action(client, headers, task_id, "accept")["task"]
    for q in task["questions"]:
        client.post(
            f"/api/v1/tasks/{task_id}/attempts",
            headers=headers,
            json={
                "submission_id": str(uuid4()),
                "question_key": q["key"],
                "selected": q["options"][0],
            },
        ).raise_for_status()
    action(client, headers, task_id, "complete")
    assert context()["diagnostic"]["id"] == initial["id"]


def test_legacy_target_round_cannot_unlock_chapter_practice(client, login, design):
    from aristotle_backend.db import DiagnosticRound

    headers = login()
    choose(client, headers)
    with design.state.sessions() as db:
        db.add(
            DiagnosticRound(
                id="old-local",
                user_id="student1",
                scope_id="stack",
                status="completed",
                blueprint=[{"knowledge_id": "stack", "level": "apply"}],
                created_at=1,
            )
        )
        db.commit()
    assert client.get("/api/v1/learning-context", headers=headers).json()["diagnostic"] is None
    assert client.post("/api/v1/tasks", headers=headers, json={"knowledge_id": "stack"}).status_code == 409
    assert client.get("/api/v1/diagnostics/old-local", headers=headers).json()["kind"] == "legacy"
    initial = diagnose_all(client, headers, design)
    with design.state.sessions() as db:
        db.get(DiagnosticRound, initial["id"]).selection = None
        db.commit()
    assert client.get("/api/v1/learning-context", headers=headers).json()["diagnostic"]["kind"] == "initial"


def test_inflight_retest_preserves_state_and_can_end_without_replacement(client, login, design):
    h, editor = login(), login("editor")
    choose(client, h)
    diagnose_all(client, h, design)
    path = "/api/v1"
    target = {"knowledge_id": "stack", "target_level": "apply"}

    def evidence():
        states = client.get(path + "/learning-state", headers=h).json()["states"]
        node = next(s for s in states if s["knowledge_id"] == "stack")
        return next(i for i in node["cognitive"] if i["level"] == "apply")

    initial = evidence()
    assert initial["count"] == 3

    def start():
        result = client.post(path + "/diagnostics", headers=h, json=target)
        assert result.status_code == 201
        return result.json()

    first = start()
    assert evidence() == initial
    tid = first["segments"][0]["task_id"]
    q = action(client, h, tid, "accept")["task"]["questions"][0]
    client.post(
        f"{path}/tasks/{tid}/attempts",
        headers=h,
        json={"submission_id": str(uuid4()), "question_key": q["key"], "selected": q["options"][0]},
    ).raise_for_status()
    assert evidence() == initial
    cancel = path + "/diagnostics/" + first["id"] + "/cancel"
    assert client.post(cancel, headers=login("student2")).status_code == 404
    assert client.post(cancel, headers=h).json()["status"] == "superseded"
    assert client.post(cancel, headers=h).status_code == 200 and evidence() == initial
    last = start()
    with design.state.sessions() as db:
        keys = db.scalars(
            select(Question.key).where(Question.knowledge_id == "stack", Question.level == "apply")
        ).all()
    for key in keys:
        client.post(f"{path}/admin/questions/{key}/retire", headers=editor).raise_for_status()
    rebuilt = client.post(f"{path}/diagnostics/{last['id']}/restart", headers=h)
    assert rebuilt.status_code == 200 and rebuilt.json()["status"] == "superseded"
    assert client.get(path + "/learning-context", headers=h).json()["initial_completed"]
    assert client.post(path + "/tasks", headers=h, json={"knowledge_id": "stack"}).status_code == 201


def test_pending_practice_matches_explicit_goal_and_scope_counts(client, login, design):
    h = login()
    choose(client, h)
    diagnose_all(client, h, design)

    def practice(goal):
        return client.post("/api/v1/tasks", headers=h, json=goal)

    target = {"knowledge_id": "linear", "target_level": "understand"}
    first = practice(target).json()
    assert practice({}).status_code == 422
    assert practice(target).json()["id"] == first["id"]
    result = practice({**target, "target_level": "apply"})
    assert result.status_code == 409 and first["id"] in result.json()["error"]["message"]
    assert practice({"knowledge_id": "stack", "target_level": "apply"}).json()["knowledge_id"] == "stack"
    action(client, h, first["id"], "skip")
    assert practice({"knowledge_id": "stack", "target_level": "apply"}).json()["knowledge_id"] == "stack"
    info = client.get("/api/v1/admin/scopes/stack/question-coverage", headers=login("editor")).json()
    assert info["sufficient_groups"] == 3 and info["empty_groups"] == 5
    assert info["question_count"] == 9 and len(info["groups"]) == 8

    def timeline(offset):
        return client.get(f"/api/v1/learning-timeline?limit=1&offset={offset}", headers=h).json()

    assert timeline(0)["total"] == timeline(1)["total"] and timeline(0)["items"] != timeline(1)["items"]


def test_finished_retest_publishes_new_result_and_feedback_together(client, login, design):
    headers = login()
    choose(client, headers)
    initial = diagnose_all(client, headers, design)
    assert client.post(f"/api/v1/diagnostics/{initial['id']}/cancel", headers=headers).status_code == 409
    retest = diagnose_all(
        client, headers, design, body={"knowledge_id": "stack", "target_level": "apply"}, weak_apply=True
    )
    task_id = retest["segments"][0]["task_id"]
    task = client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()
    states = client.get("/api/v1/learning-state", headers=headers).json()["states"]
    state = next(item for item in states if item["knowledge_id"] == "stack")
    score = next(item for item in state["cognitive"] if item["level"] == "apply")
    assert score["count"] == 3 and score["correct_rate"] == 0
    assert task["feedback"]["state"] == state


def test_learning_map_requires_explicit_point_and_never_assigns_a_followup(client, login, design):
    h = login()
    schema = client.get("/openapi.json").json()
    assert "/api/v1/recommendations" not in schema["paths"]
    assert "knowledge_id" in schema["components"]["schemas"]["TaskInput"]["required"]
    assert (
        client.post("/api/v1/recommendations", headers=h, json={"knowledge_id": "linear"}).status_code == 404
    )
    for mode in ("practice", "diagnostic"):
        assert client.post("/api/v1/tasks", headers=h, json={"mode": mode}).status_code == 422
    choose(client, h)
    diagnose_all(client, h, design)
    assert client.post("/api/v1/tasks", headers=h, json={}).status_code == 422
    context = client.get("/api/v1/learning-context", headers=h).json()
    assert context["stage"] == "map" and context["current_task"] is None
    assert (
        "diagnosis_and_recommendation" not in client.get("/api/v1/capabilities", headers=h).json()["modules"]
    )
    selected = client.post("/api/v1/tasks", headers=h, json={"knowledge_id": "linear"}).json()
    assert selected["knowledge_id"] == "linear"
    action(client, h, selected["id"], "accept")
    for q in selected["questions"]:
        result = client.post(
            f"/api/v1/tasks/{selected['id']}/attempts",
            headers=h,
            json={"question_key": q["key"], "selected": q["options"][0], "submission_id": str(uuid4())},
        )
        assert result.is_success
    completed = action(client, h, selected["id"], "complete")
    assert completed["task"]["feedback"]["next_action"] == "map"
    assert completed["replacement"] is None
    assert client.get("/api/v1/learning-context", headers=h).json()["current_task"] is None


def test_historical_offer_is_readable_but_never_appears_as_current_or_blocks_choice(client, login, design):
    from aristotle_backend.db import TaskProgress

    h = login()
    choose(client, h)
    diagnose_all(client, h, design)
    url = "/api/v1/tasks"
    old = client.post(url, headers=h, json={"knowledge_id": "linear"}).json()
    with design.state.sessions.begin() as db:
        db.get(TaskProgress, old["id"]).status = "recommended"
    assert client.get(f"{url}/{old['id']}", headers=h).json()["lifecycle"] == "recommended"
    context = client.get("/api/v1/learning-context", headers=h).json()
    assert context["current_task"] is None and context["stage"] == "map"
    current = client.post(url, headers=h, json={"knowledge_id": "stack"}).json()
    assert current["knowledge_id"] == "stack" and current["id"] != old["id"]
    assert client.get(f"{url}/{old['id']}", headers=login("student2")).status_code == 404
