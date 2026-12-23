"""Offline v4 contract, permissions, worker lifecycle and retrieval."""

import json
import time
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from aristotle_backend import mineru_client as cloud
from aristotle_backend.db import ServiceJob
from aristotle_backend.design_seed import seed_design_flow
from aristotle_backend.import_jobs import claim_import, expire_imports, run_import
from aristotle_backend.material_imports import import_segments
from aristotle_backend.mineru_content import parse_archive
from fastapi import HTTPException
from pypdf import PdfWriter

ROOT = "/api/v1/"
PDF = ROOT + "material-imports/pdf"
OPTIONS = {"parser": "mineru", "allow_mineru": "true", "target": "chapter:stack"}
TABLE = "<table><tr><th>类型</th><th>规则</th></tr><tr><td>队列</td><td>FIFO</td></tr></table>"
ROWS = [
    {"type": "text", "text": "线性表", "page_idx": 0},
    {"type": "table", "table_body": TABLE, "page_idx": 0},
    {"type": "image", "img_path": "private.jpg", "page_idx": 1},
    {"type": "equation", "text": r"$$n^2+\frac{1}{n}$$", "page_idx": 2},
]


def archive(rows):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr("abc_content_list.json", json.dumps(rows))
        z.writestr("images/private.jpg", b"ignored")
    return buffer.getvalue()


def pdf(encrypted=False):
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(400, 400)
    if encrypted:
        writer.encrypt("fixture")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def setup(app, client, login, monkeypatch):
    seed_design_flow(app.state.sessions)
    monkeypatch.setenv("ARISTOTLE_MINERU_TOKEN", "fixture")
    monkeypatch.setattr(cloud, "INTERVAL", 0)
    return login()


def enqueue(client, h, options=OPTIONS, encrypted=False):
    return client.post(
        PDF, headers=h, data=options, files={"file": ("student.pdf", pdf(encrypted), "application/pdf")}
    )


def test_opt_in_and_server_configuration(client, setup, monkeypatch):
    h = setup
    for options in [
        {**OPTIONS, "allow_mineru": "false"},
        {**OPTIONS, "parser": "local"},
        {**OPTIONS, "parser": "vlm"},
        {"parser": "mineru", "allow_mineru": "true"},
    ]:
        assert enqueue(client, h, options).status_code == 422
    assert client.get(ROOT + "material-targets", headers=h).json()["mineru_available"]
    monkeypatch.delenv("ARISTOTLE_MINERU_TOKEN")
    assert not client.get(ROOT + "material-targets", headers=h).json()["mineru_available"]
    assert enqueue(client, h).status_code == 503
    assert enqueue(client, h, {"target": "chapter:stack"}).json()["implementation"] == "pypdf-text"
    with pytest.raises(HTTPException) as missing:
        cloud.download(b"")
    assert missing.value.status_code == 503
    with pytest.raises(HTTPException) as denied:
        import_segments({"source_type": "pdf", "pdf_base64": "", "parser": "mineru"})
    assert denied.value.status_code == 403


def happy_handler(requests):
    def reply(request):
        requests.append(request)
        if request.url.host == "mineru.net":
            assert request.headers["Authorization"] == "Bearer fixture"
        else:
            assert "authorization" not in request.headers
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["enable_table"] and body["enable_formula"] and body["model_version"] == "pipeline"
            assert body["files"][0]["name"] == "notes.pdf"
            data = {
                "batch_id": "test-batch",
                "file_urls": [f"https://{cloud.UPLOAD}/api-upload/notes?signature=private"],
            }
        elif request.method == "PUT":
            assert request.content.startswith(b"%PDF-")
            return httpx.Response(200)
        elif request.url.host == cloud.DOWNLOAD:
            return httpx.Response(200, content=archive(ROWS))
        else:
            assert request.url.path.endswith("/extract-results/batch/test-batch")
            identity = json.loads(requests[0].content)["files"][0]["data_id"]
            data = {
                "extract_result": [
                    {
                        "state": "pending" if len(requests) == 3 else "done",
                        "data_id": identity,
                        "full_zip_url": f"https://{cloud.DOWNLOAD}/pdf/report.zip",
                    }
                ]
            }
        return httpx.Response(200, json={"code": 0, "data": data})

    return reply


def test_cloud_import_through_worker(app, client, setup, monkeypatch, caplog):
    requests = []
    monkeypatch.setattr(
        httpx, "AsyncHTTPTransport", lambda **kw: httpx.MockTransport(happy_handler(requests))
    )
    response = enqueue(client, setup)
    assert response.status_code == 202 and not requests
    job_id = response.json()["id"]
    path = ROOT + "jobs/" + job_id
    assert client.post(path + "/run", headers=setup).status_code == 409
    assert run_import(app.state.sessions, job_id)["status"] == "succeeded"
    assert run_import(app.state.sessions, job_id) is None
    assert len(requests) == 5
    result = client.get(path, headers=setup).json()["result"]
    assert result["implementation"] == "mineru-pipeline" and result["skipped_pages"] == ["第 2 页"]
    assert "signature=" not in caplog.text
    with app.state.sessions() as db:
        job = db.get(ServiceJob, job_id)
        assert "pdf_base64" not in job.params and "fixture" not in str(job.params)
    docs = client.get(ROOT + "materials", headers=setup).json()["items"]
    doc = next(row for row in docs if row["id"] == result["material_id"])
    assert "队列 | FIFO" in doc["text"] and "private.jpg" not in doc["text"]
    assert doc["chunks"][1]["location"] == "第 3 页" and "\\frac" in doc["chunks"][1]["text"]
    hits = client.post(
        ROOT + "retrieval/search", headers=setup, json={"knowledge_id": "stack", "query": "FIFO"}
    ).json()
    source = next(hit for hit in hits["items"] if hit["material_id"] == doc["id"])
    assert not source["external_processing_allowed"] and "第 1 页" in source["location"]


@pytest.mark.parametrize("encrypted,expected", [(True, 422), (False, 429)])
def test_cloud_failures_are_terminal(app, client, setup, encrypted, expected, monkeypatch):
    calls = []

    def refuse(request):
        calls.append(request)
        return httpx.Response(429, text="do not log this")

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kw: httpx.MockTransport(refuse))
    job_id = enqueue(client, setup, encrypted=encrypted).json()["id"]
    assert run_import(app.state.sessions, job_id)["status"] == "failed"
    assert len(calls) == (0 if encrypted else 1)
    with app.state.sessions() as db:
        job = db.get(ServiceJob, job_id)
        assert job.result["status_code"] == expected and job.result["error_code"] == "mineru_failed"
        assert "pdf_base64" not in job.params and "do not log" not in str(job.result)
        assert not job.result["retryable"]


def test_worker_grace_period(app, client, setup):
    job_id = enqueue(client, setup).json()["id"]
    sessions = app.state.sessions
    assert claim_import(sessions, job_id, False)
    assert expire_imports(sessions, time.time() + 70) == 0
    assert expire_imports(sessions, time.time() + 300) == 1
    with sessions() as db:
        job = db.get(ServiceJob, job_id)
        assert job.status == "failed" and job.result["implementation"] == cloud.ENGINE


def test_archive_validation():
    for bad in [b"not a zip", archive([]), archive([{"page_idx": -1, "type": "text", "text": "bad"}])]:
        with pytest.raises(HTTPException):
            parse_archive(bad, 3, 500)
    with pytest.raises(HTTPException):
        parse_archive(archive(ROWS), 3, 3)
    rows = [
        {"page_idx": 0, "type": "code", "code_body": "A" * 1150},
        {"page_idx": 0, "type": "list", "list_items": ["B" * 100]},
    ]
    parts = parse_archive(archive(rows), 1, 3000)
    assert len(parts) == 2 and parts[1]["location"] == "第 1 页 · 分段 2"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://example.org",
        "https://user@" + cloud.UPLOAD,
        "https://" + cloud.UPLOAD + ":8000",
    ],
)
def test_untrusted_locations_rejected(url):
    with pytest.raises(ValueError):
        cloud.checked_url(url, cloud.UPLOAD)


@pytest.mark.parametrize(
    "mode,status", [("broken", 502), ("denied", 502), ("excess", 413), ("timeout", 408), ("code", 502)]
)
def test_transport_errors_are_sanitized(monkeypatch, mode, status):
    def reject(request):
        if mode == "timeout":
            raise httpx.ReadTimeout("private")
        if mode == "code":
            return httpx.Response(200, json={"code": -3, "msg": "private"})
        return httpx.Response(
            403 if mode == "denied" else 200, content=b"private" * (30000 if mode == "excess" else 1)
        )

    monkeypatch.setenv("ARISTOTLE_MINERU_TOKEN", "fixture")
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kw: httpx.MockTransport(reject))
    with pytest.raises(HTTPException) as exc:
        cloud.download(b"")
    assert exc.value.status_code == status and "private" not in exc.value.detail
