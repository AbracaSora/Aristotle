"""Explicit pytest deployment rehearsal with a fresh, loopback-only pgvector container."""

import os
import re
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from uuid import uuid4

import httpx
import pytest
import uvicorn
from aristotle_backend.config import database_url
from aristotle_backend.db import User, open_database
from aristotle_backend.release import create_app
from aristotle_backend.schema_contract import schema_head
from aristotle_backend.security import hash_password

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def scratch_postgres():
    name = "aristotle-smoke-" + uuid4().hex
    password = secrets.token_urlsafe(30)
    env = {**os.environ, "POSTGRES_PASSWORD": password}
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            name,
            "-p",
            "127.0.0.1::5432",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-e",
            "POSTGRES_PASSWORD",
            "--health-cmd",
            "pg_isready -h 127.0.0.1 -U postgres",
            "--health-interval",
            "1s",
            "--health-timeout",
            "2s",
            "--health-retries",
            "40",
            "pgvector/pgvector:pg17",
        ],
        check=True,
        env=env,
        timeout=160,
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            status = docker_value("inspect", "-f", "{{.State.Health.Status}}", name)
            if status == "healthy":
                break
            time.sleep(1)
        else:
            pytest.fail("临时 PostgreSQL 未就绪")
        port = docker_value("port", name, "5432/tcp").rsplit(":", 1)[1]
        yield f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/postgres"
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=True, timeout=30, stdout=subprocess.DEVNULL)


def docker_value(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=10).strip()


@contextmanager
def published_app():
    app = create_app()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started, "发布服务器未就绪"
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            app.state.engine.dispose()


@pytest.fixture(scope="module")
def production(tmp_path_factory):
    temp = tmp_path_factory.mktemp("release")
    with pytest.MonkeyPatch.context() as patch, scratch_postgres() as url:
        for key in list(os.environ):
            if key.startswith("ARISTOTLE_"):
                patch.delenv(key)
        patch.setenv("PYTHON_DOTENV_DISABLED", "1")
        patch.setenv("ARISTOTLE_ENV", "production")
        patch.setenv("ARISTOTLE_DATABASE_URL", url)
        patch.setenv("ARISTOTLE_DELETION_JOURNAL", str(temp / "deletions.sqlite3"))
        for args in (["-m", "aristotle_backend.migrations"], ["scripts/material_deletions.py", "init"]):
            subprocess.run([sys.executable, *args], cwd=ROOT, check=True, timeout=90)
        with published_app() as origin, httpx.Client(base_url=origin, trust_env=False) as client:
            yield client


def test_release_assets_and_schema(production):
    health = production.get("/health").json()
    assert (health["status"], health["database"], health["schema_revision"]) == (
        "ok",
        "postgresql",
        schema_head(),
    )
    page = production.get("/")
    assert page.status_code == 200
    scripts = re.findall(r'<script[^>]+src="(/assets/[^"]+\.js)"', page.text)
    assert scripts, "请先构建 Vue 发布产物"
    for src in scripts:
        asset = production.get(src)
        assert asset.status_code == 200 and "javascript" in asset.headers["content-type"]


def publish_smoke_content(client):
    subjects = ["data-structures", "computer-organization", "operating-systems", "computer-networks"]
    account = {"username": "smoke_editor", "password": secrets.token_urlsafe(24)}
    engine, sessions = open_database(database_url())
    try:
        with sessions.begin() as db:
            db.add(
                User(
                    id=uuid4().hex,
                    username=account["username"],
                    password_hash=hash_password(account["password"]),
                    role="maintainer",
                )
            )
    finally:
        engine.dispose()
    login = client.post("/api/v1/auth/login", json=account)
    login.raise_for_status()
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    common = {"order": 0, "subject_id": subjects[0]}
    catalog = {
        "graph_version": "smoke-v1",
        "questions": [],
        "subjects": [{"id": key, "name": key, "order": i} for i, key in enumerate(subjects)],
        "chapters": [{**common, "id": "linear", "name": "发布演练章节"}],
        "knowledge_points": [
            {
                **common,
                "chapter_id": "linear",
                "id": "stack",
                "name": "栈",
                "preset_set": {"id": "stack-set", "version": 1, "question_keys": []},
            }
        ],
    }
    client.post("/api/v1/admin/curriculum", headers=headers, json=catalog).raise_for_status()


def test_release_student_session(production):
    assert production.get("/api/v1/knowledge").status_code == 401
    account = {"username": "smoke_student", "password": secrets.token_urlsafe(24)}
    assert production.post("/api/v1/auth/register", json=account).status_code == 201
    login = production.post("/api/v1/auth/login", json=account)
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert production.get("/api/v1/auth/me", headers=headers).json()["role"] == "student"
    graph = "/api/v1/knowledge"
    assert production.get(graph, headers=headers).status_code == 503
    publish_smoke_content(production)
    published = production.get(graph, headers=headers)
    assert published.status_code == 200
    assert published.json()["version"] == "smoke-v1"
    assert production.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert production.get("/api/v1/auth/me", headers=headers).status_code == 401


@pytest.mark.parametrize("worker", ["import_worker", "model_jobs", "final_tests"])
def test_release_worker_polls_empty_queue(production, worker):
    subprocess.run([sys.executable, "-m", "aristotle_backend." + worker, "--once"], check=True, timeout=30)
