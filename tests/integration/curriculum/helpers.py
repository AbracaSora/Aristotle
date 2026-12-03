"""Student requests shared by curriculum scenarios."""

from uuid import uuid4


def task(client, headers, kid="root"):
    r = client.post("/api/v1/tasks", headers=headers, json={"mode": "practice", "knowledge_id": kid})
    assert r.status_code in (200, 201), r.text
    return r.json()


def finish(client, headers, kid="root", option="B"):
    t = task(client, headers, kid)
    for q in t["questions"]:
        r = client.post(
            f"/api/v1/tasks/{t['id']}/attempts",
            headers=headers,
            json={"question_key": q["key"], "selected_option_id": option, "submission_id": str(uuid4())},
        )
        assert r.status_code == 200, r.text
    return t


def state(client, headers, kid="root"):
    return client.get(f"/api/v1/knowledge-points/{kid}/progress", headers=headers).json()


def new_test(client, headers, kid="root", request_id=None):
    return client.post(
        f"/api/v1/knowledge-points/{kid}/ai-tests",
        headers=headers,
        json={"request_id": request_id or str(uuid4()), "rules": {"question_count": 2, "pass_score": 0.8}},
    )


def submit_sheet(client, headers, test_id, option="A", submission_id=None):
    paper = client.get(f"/api/v1/ai-tests/{test_id}", headers=headers).json()
    body = {
        "submission_id": submission_id or str(uuid4()),
        "answers": [{"question_key": q["key"], "selected_option_id": option} for q in paper["questions"]],
    }
    return client.post(f"/api/v1/ai-tests/{test_id}/submit", headers=headers, json=body), body
