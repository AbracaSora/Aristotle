"""Personal retrieval works without entering a diagnostic scope or publishing lesson resources."""

from pathlib import Path

from aristotle_backend.db import Material, Task
from aristotle_backend.task_sources import source_refs
from sqlalchemy import select

API = "/api/v1/"


def upload(client, h, target, *, pdf=False):
    if pdf:
        content = Path("code/frontend/tests/e2e/fixtures/linear-notes.pdf").read_bytes()
        response = client.post(
            API + "material-imports/pdf",
            headers=h,
            data={"title": "我的讲义", "target": target},
            files={"file": ("notes.pdf", content, "application/pdf")},
        )
    else:
        body = {"title": "课堂笔记", "text": "笔记 cactus\n\n即使提及别的点也不改变范围", "target": target}
        response = client.post(API + "material-imports", headers=h, json={"source_type": "text", **body})
    assert response.status_code == 202, response.text
    job = client.post(API + "jobs/" + response.json()["id"] + "/run", headers=h).json()
    assert job["status"] == "succeeded", job
    assert not job["result"]["requires_confirmation"]
    return job["result"]["material_id"]


def search(client, headers, key, query="cactus"):
    result = client.post(
        API + "retrieval/search", headers=headers, json={"knowledge_id": key, "query": query}
    )
    assert result.is_success, result.text
    return [hit for hit in result.json()["items"] if hit["source_type"] == "personal"]


def test_chapter_upload_and_retarget_without_scope(curriculum, app, client, login):
    h, other = login(), login("student2")
    mid = upload(client, h, "chapter:chapter-a")
    for point in ("root", "empty", "chapter:chapter-a"):
        assert search(client, h, point)[0]["material_id"] == mid
    assert not search(client, h, "child")
    assert not search(client, other, "root")
    assert not search(client, h, "root")[0]["external_processing_allowed"]
    path = API + "materials/" + mid
    choice = {"target": "point:child"}
    assert client.patch(path + "/target", headers=other, json=choice).status_code == 404
    assert client.patch(path + "/target", headers=h, json=choice).is_success
    assert not search(client, h, "root")
    assert search(client, h, "child")
    with app.state.sessions() as db:
        material = db.get(Material, mid)
        from aristotle_backend.db import User

        assert not source_refs(db, db.get(User, material.user_id), "child")
        assert not db.scalar(select(Task.id))
    assert client.delete(path, headers=h).is_success
    assert not search(client, h, "child")


def test_point_pdf_is_scoped_and_keeps_page(curriculum, client, login):
    h = login()
    mid = upload(client, h, "point:root", pdf=True)
    hit = search(client, h, "root", "predecessor")[0]
    assert hit["material_id"] == mid and "第 1 页" in hit["location"]
    assert not search(client, h, "empty", "predecessor")
