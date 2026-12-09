from copy import deepcopy
from uuid import uuid4

from .helpers import finish, new_test, state, submit_sheet, task

API = "/api/v1"
PRACTICE = API + "/knowledge-points/other/ai-practices"


def test_private_practice_before_preset_completion_is_independent(curriculum, provider, client, login):
    h = login()
    t = task(client, h, "other")
    key = t["questions"][0]["key"]
    attempt = {"question_key": key, "selected_option_id": "A", "submission_id": str(uuid4())}
    client.post(f"{API}/tasks/{t['id']}/attempts", headers=h, json=attempt).raise_for_status()
    before = state(client, h, "other")
    assert before["completed_count"] == 1 and before["total_count"] == 3
    evidence = client.get(API + "/learning-state", headers=h).json()
    body = {"request_id": str(uuid4()), "question_count": 2}

    def create(data):
        return client.post(PRACTICE, headers=h, json=data)

    paper = create(body).json()
    assert create(body).json()["practice_id"] == paper["practice_id"]
    assert create({**body, "question_count": 3}).status_code == 409
    assert create({**body, "request_id": str(uuid4())}).status_code == 409
    url = API + "/ai-practices/" + paper["practice_id"]
    assert client.get(url, headers=login("student2")).status_code == 404
    page = client.get(url, headers=h).json()
    assert page["status"] == "ready" and len(page["questions"]) == 2
    assert all("answer" not in q and "explanation" not in q for q in page["questions"])
    assert page["questions"][0]["dataset"] == "user-practice"
    for q in page["questions"]:
        answer = {"submission_id": str(uuid4()), "question_key": q["key"], "selected_option_id": "A"}

        def send(data):
            return client.post(url + "/answers", headers=h, json=data)

        marked = send(answer)
        assert marked.status_code == 200 and marked.json()["correct"]
        assert send(answer).json() == marked.json()
        assert send({**answer, "selected_option_id": "B"}).status_code == 409
    assert client.get(url, headers=h).json()["status"] == "completed"
    history = client.get(PRACTICE, headers=h).json()
    assert history["total"] == 1 and history["items"][0]["correct"] == 2
    assert state(client, h, "other") == before
    assert client.get(API + "/learning-state", headers=h).json() == evidence
    assert new_test(client, h, "other").status_code == 409
    report = {
        "practice_sheet_id": paper["practice_id"],
        "category": "label",
        "question_key": q["key"],
        "message": "核对标签",
    }
    assert client.post(API + "/content-reports", headers=h, json=report).status_code == 201


def test_practice_requires_unlock_but_no_preset_attempts(curriculum, provider, client, login):
    h = login()
    body = {"request_id": str(uuid4()), "question_count": 1}
    assert client.post(PRACTICE.replace("other", "child"), headers=h, json=body).status_code == 409
    row = client.post(PRACTICE, headers=h, json=body).json()
    url = API + "/ai-practices/" + row["practice_id"]
    bad = {"submission_id": str(uuid4()), "question_key": "wrong:v1", "selected_option_id": "A"}
    assert client.post(url + "/answers", headers=h, json=bad).status_code == 422
    assert client.post(url + "/abandon", headers=h).json()["status"] == "abandoned"
    assert client.post(url + "/abandon", headers=h).status_code == 200
    assert client.post(url + "/answers", headers=h, json=bad).status_code == 409
    assert client.post(PRACTICE, headers=h, json={**body, "request_id": str(uuid4())}).status_code == 202


def test_targeted_correction_uses_latest_version_and_preserves_whole_set(curriculum, client, login):
    h = login()
    t = finish(client, h, "other")
    detail = API + "/knowledge-points/other/progress-detail"
    keys = client.get(detail, headers=h).json()["correction_question_keys"]
    assert keys == t["question_keys"]
    for key in keys[:2]:
        url = f"{API}/knowledge-points/other/corrections/{key}"
        correction = client.post(url, headers=h).json()
        assert (
            correction["question_keys"] == [key]
            and client.post(url, headers=h).json()["id"] == correction["id"]
        )
        result = client.post(
            f"{API}/tasks/{correction['id']}/attempts",
            headers=h,
            json={"selected_option_id": "A", "question_key": key, "submission_id": str(uuid4())},
        )
        result.raise_for_status()
        assert client.post(url, headers=h).status_code == 409
    assert client.get(detail, headers=h).json()["correction_question_keys"] == keys[2:]
    assert state(client, h, "other")["prerequisite_qualified"]
    assert task(client, h, "other")["id"] == t["id"]


def test_paper_closure_releases_publication_with_history(curriculum, provider, client, login):
    h, editor = login(), login("editor")
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    changed = deepcopy(curriculum)
    changed["knowledge_points"][0]["preset_set"]["version"] = 2

    def publish():
        return client.post(API + "/admin/curriculum", headers=editor, json=changed)

    assert publish().status_code == 422
    assert (
        client.get(API + "/admin/knowledge-points/root/open-tests", headers=editor).json()["items"][0][
            "test_id"
        ]
        == tid
    )
    assert client.post(f"{API}/ai-tests/{tid}/abandon", headers=login("student2")).status_code == 404
    result = client.post(
        f"{API}/admin/ai-tests/{tid}/abandon", headers=editor, json={"reason": "发布修订题集"}
    )
    assert result.json()["status"] == "abandoned"
    assert client.post(f"{API}/ai-tests/{tid}/abandon", headers=h).status_code == 200
    page = client.get(f"{API}/ai-tests/{tid}", headers=h).json()
    assert page["result"] is None and page["error"]["message"] == "发布修订题集"
    assert publish().status_code == 200


def test_private_paper_report_is_reviewable_only_for_submitted_item(curriculum, provider, client, login):
    h, editor = login(), login("editor")
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    paper = API + "/ai-tests/" + tid
    key = client.get(paper, headers=h).json()["questions"][0]["key"]
    body = {"final_test_id": tid, "question_key": key, "message": "核对本题答案", "category": "answer"}

    def report(user, **fields):
        return client.post(API + "/content-reports", headers=user, json={**body, **fields})

    assert report(h).status_code == 404
    submit_sheet(client, h, tid)[0].raise_for_status()
    assert (
        report(login("student2")).status_code == 404 and report(h, question_key="other:v1").status_code == 404
    )
    rid = report(h).json()["id"]
    item = client.get(API + "/admin/content-reports", headers=editor).json()["items"][0]
    assert item["id"] == rid and item["reported_question"]["key"] == key and item["final_test_id"] == tid
    url = f"{API}/admin/content-reports/{rid}/resolve"
    assert (
        client.post(url, headers=editor, json={"action": "retire", "reason": "不能停用公共题"}).status_code
        == 409
    )
    assert client.post(url, headers=editor, json={"action": "resolve", "reason": "已核对"}).status_code == 200
    assert client.get(paper, headers=h).json()["result"]["passed"]
