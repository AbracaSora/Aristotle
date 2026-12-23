"""Cross-device draft persistence and atomic v4 sheet boundaries."""

from uuid import uuid4

from .helpers import task


def test_draft_revision_and_whole_sheet(rich_bank, client, login):
    headers = login()
    paper = task(client, headers)
    base = f"/api/v1/tasks/{paper['id']}"
    first = paper["questions"][0]["key"]
    draft = {"answers": {first: "A"}, "revision": 0}
    saved = client.put(base + "/draft", headers=headers, json=draft)
    assert saved.status_code == 200, saved.text
    assert saved.json()["draft_answers"] == {first: "A"}
    assert client.get(base, headers=headers).json()["draft_revision"] == 1
    assert client.put(base + "/draft", headers=headers, json=draft).status_code == 409
    answers = [
        dict(question_key=q["key"], selected_option_id="A", submission_id=str(uuid4()))
        for q in paper["questions"]
    ]
    assert client.post(base + "/attempts", headers=headers, json=answers[0]).status_code == 409
    assert client.post(base + "/submit", headers=headers, json={"answers": answers[:1]}).status_code == 422
    result = client.post(base + "/submit", headers=headers, json={"answers": answers})
    assert result.status_code == 200, result.text
    assert result.json()["draft_answers"] == {}
    assert client.post(base + "/submit", headers=headers, json={"answers": answers}).status_code == 200
    answers[0]["submission_id"] = str(uuid4())
    assert client.post(base + "/submit", headers=headers, json={"answers": answers}).status_code == 409
    assert client.put(base + "/draft", headers=headers, json={**draft, "revision": 1}).status_code == 409
