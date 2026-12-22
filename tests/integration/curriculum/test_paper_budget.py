"""A stale worker must not block the next student-initiated practice or test."""

import time

from aristotle_backend.db import PracticeSheet
from aristotle_backend.final_generation import expire_generating

from .helpers import finish, new_test


def test_queued_papers_share_the_configured_deadline(curriculum, provider, client, login, app, monkeypatch):
    from aristotle_backend import curriculum_routes, practice_sheets

    monkeypatch.setenv("ARISTOTLE_FINAL_TEST_TIMEOUT", "35")
    monkeypatch.setenv("ARISTOTLE_FINAL_TEST_BUDGET", "40")
    monkeypatch.setattr(curriculum_routes, "run_generation", lambda *a: None)
    monkeypatch.setattr(practice_sheets, "run_generation", lambda *a: None)
    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    path = "/api/v1/knowledge-points/root/ai-practices"
    pid = client.post(path, headers=h, json={"request_id": "waiting"}).json()["practice_id"]
    for offset, expected in ((50, "generating"), (75, "generation_failed")):
        expire_generating(app.state.sessions, now=time.time() + offset)
        expire_generating(app.state.sessions, now=time.time() + offset, model=PracticeSheet)
        for url in ("/api/v1/ai-tests/" + tid, "/api/v1/ai-practices/" + pid):
            assert client.get(url, headers=h).json()["status"] == expected
    assert client.post(path, headers=h, json={"request_id": "another"}).status_code == 202
    assert not provider[0]


def test_claimed_feedback_expires_to_existing_rules_after_budget(
    curriculum, provider, client, login, app, monkeypatch
):
    from aristotle_backend import curriculum_routes, final_tests
    from aristotle_backend.db import FinalTest

    from .helpers import submit_sheet

    monkeypatch.setattr(curriculum_routes, "enrich_feedback", lambda *a: None)
    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    submit_sheet(client, h, tid)[0].raise_for_status()
    assert final_tests.claim_feedback(app.state.sessions, tid)
    final_tests.recover_feedback(app.state.sessions, now=time.time() + 100)
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        state = row.result["learning_feedback"]
        assert state["status"] == "fallback" and state["error_code"] == "interrupted"
        assert state["source"] == "rule" and row.status == "submitted"
    assert len(provider[0]) == 1


def test_reading_pending_papers_can_recover_without_a_worker(
    curriculum, provider, client, login, app, monkeypatch
):
    from aristotle_backend import curriculum_routes, practice_sheets
    from aristotle_backend.db import FinalTest

    monkeypatch.setattr(curriculum_routes, "run_generation", lambda *a: None)
    monkeypatch.setattr(practice_sheets, "run_generation", lambda *a: None)
    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    path = "/api/v1/knowledge-points/root/ai-practices"
    pid = client.post(path, headers=h, json={"request_id": "overdue"}).json()["practice_id"]
    with app.state.sessions() as db:
        for model, key in ((FinalTest, tid), (PracticeSheet, pid)):
            row = db.get(model, key)
            row.generation_context = {**row.generation_context, "deadline": 1}
        db.commit()
    for url in ("/api/v1/ai-tests/" + tid, "/api/v1/ai-practices/" + pid):
        assert client.get(url, headers=h).json()["status"] == "generation_failed"
    assert not provider[0]
