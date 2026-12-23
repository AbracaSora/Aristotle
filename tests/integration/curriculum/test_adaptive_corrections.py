from uuid import uuid4

from .helpers import task


def test_variant_requires_whole_sheet_and_ownership(rich_bank, provider, client, login):
    headers = login()
    sheet = task(client, headers)
    key = sheet["question_keys"][0]
    url = f"/api/v1/tasks/{sheet['id']}/corrections/{key}"
    body = {"request_id": str(uuid4())}
    assert client.post(url, headers=login("student2"), json=body).status_code == 404
    assert client.post(url, headers=headers, json=body).status_code == 409
    answers = [
        {"question_key": q["key"], "selected_option_id": "B", "submission_id": str(uuid4())}
        for q in sheet["questions"]
    ]
    response = client.post(f"/api/v1/tasks/{sheet['id']}/submit", headers=headers, json={"answers": answers})
    assert response.status_code == 200, response.text
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == 202, response.text
    assert (
        client.post(url, headers=headers, json=body).json()["practice_id"] == response.json()["practice_id"]
    )
    assert client.post(url, headers=headers, json={"request_id": str(uuid4())}).status_code == 409
    history = client.get("/api/v1/knowledge-points/root/ai-practices", headers=headers).json()
    assert history["total"] == 0


def wrong_sheet(client, headers):
    sheet = task(client, headers)
    answers = [
        {"question_key": q["key"], "selected_option_id": "B", "submission_id": str(uuid4())}
        for q in sheet["questions"]
    ]
    result = client.post(f"/api/v1/tasks/{sheet['id']}/submit", headers=headers, json={"answers": answers})
    assert result.status_code == 200, result.text
    return sheet


def create_variant(client, headers, sheet):
    url = f"/api/v1/tasks/{sheet['id']}/corrections/{sheet['question_keys'][0]}"
    result = client.post(url, headers=headers, json={"request_id": str(uuid4())})
    assert result.status_code == 202, result.text
    return url, "/api/v1/ai-practices/" + result.json()["practice_id"]


def answer_variant(client, headers, url, option):
    page = client.get(url, headers=headers).json()
    return client.post(
        url + "/answers",
        headers=headers,
        json={
            "submission_id": str(uuid4()),
            "question_key": page["questions"][0]["key"],
            "selected_option_id": option,
        },
    )


def test_variant_wrong_retry_then_correct_closes(rich_bank, provider, client, login, app):
    headers = login()
    sheet = wrong_sheet(client, headers)
    history, url = create_variant(client, headers, sheet)
    assert answer_variant(client, headers, url, "B").status_code == 200
    _, retry = create_variant(client, headers, sheet)
    result = answer_variant(client, headers, retry, "A")
    assert result.status_code == 200, result.text
    assert client.post(history, headers=headers, json={"request_id": str(uuid4())}).status_code == 409
    rows = client.get(history, headers=headers).json()
    assert rows["total"] == 2
    from aristotle_backend.db import PracticeSheet

    with app.state.sessions() as db:
        row = db.get(PracticeSheet, retry.rsplit("/", 1)[1])
        assert isinstance(row.submissions[0]["submitted_at"], (float, int))


def test_reopened_sheet_rejects_pending_variant(rich_bank, provider, client, login):
    headers = login()
    sheet = wrong_sheet(client, headers)
    history, url = create_variant(client, headers, sheet)
    reopened = client.post(f"/api/v1/tasks/{sheet['id']}/retry-preset", headers=headers)
    assert reopened.status_code == 201, reopened.text
    assert answer_variant(client, headers, url, "A").status_code == 409
    assert client.post(history, headers=headers, json={"request_id": str(uuid4())}).status_code == 409


def test_generation_failure_allows_new_request(rich_bank, provider, client, login):
    headers = login()
    sheet = wrong_sheet(client, headers)
    provider[1]["fail_generation"] = True
    _, failed = create_variant(client, headers, sheet)
    assert client.get(failed, headers=headers).json()["status"] == "generation_failed"
    provider[1]["fail_generation"] = False
    _, retry = create_variant(client, headers, sheet)
    assert client.get(retry, headers=headers).json()["status"] == "ready"
