import pytest
from aristotle_backend.app import create_app
from aristotle_backend.db import Material
from aristotle_backend.deletion_journal import (
    JournalUnavailable,
    initialize,
    journal_path,
    next_keys,
    open_journal,
    replay_deletions,
)

VARIABLE = "ARISTOTLE_DELETION_JOURNAL"


def material(client, headers):
    response = client.post(
        "/api/v1/materials",
        headers=headers,
        json={"title": "个人笔记", "text": "恢复前的私有正文", "knowledge_id": "linear"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_durable_deletions_survive_restore(app, client, login, monkeypatch, tmp_path, test_database_url):
    owner = login()
    prior, key = material(client, owner), material(client, owner)
    endpoint = "/api/v1/materials/"
    assert client.delete(endpoint + prior, headers=owner).status_code == 204
    path = tmp_path / "journal.db"
    monkeypatch.setenv(VARIABLE, str(path))
    with app.state.sessions() as db:
        initialize(path, db)
        with pytest.raises(FileExistsError):
            initialize(path, db)
    assert path.stat().st_mode & 0o777 == 0o600
    assert client.delete(endpoint + key, headers=login("student2")).status_code == 404
    assert next_keys(path, "") == [prior]
    for _ in range(2):
        assert client.delete(endpoint + key, headers=owner).status_code == 204
    assert next_keys(path, "") == sorted([prior, key])
    with open_journal(path) as journal:
        journal.executemany("INSERT INTO deleted_materials VALUES (?)", ((f"!{i:03}",) for i in range(260)))
    with app.state.sessions.begin() as db:
        row = db.get(Material, key)
        row.deleted, row.confirmed, row.external_processing_allowed, row.text = False, True, True, "旧备份"
    restored = create_app(test_database_url)
    try:
        with restored.state.sessions() as db:
            row = db.get(Material, key)
            assert row.deleted and not row.text and not row.external_processing_allowed and not row.confirmed
        assert replay_deletions(restored.state.sessions) == 0
    finally:
        restored.state.engine.dispose()


def test_missing_or_invalid_journal_fails_closed(
    app, client, login, tmp_path, monkeypatch, test_database_url
):
    headers = login()
    key = material(client, headers)
    path = tmp_path / "missing.db"
    monkeypatch.setenv(VARIABLE, str(path))
    assert client.delete("/api/v1/materials/" + key, headers=headers).status_code == 503
    with app.state.sessions() as db:
        assert not db.get(Material, key).deleted
    assert not path.exists()
    path.write_bytes(b"corrupt")
    with pytest.raises(JournalUnavailable):
        create_app(test_database_url)


def test_production_requires_absolute_journal_path(monkeypatch):
    monkeypatch.setenv("ARISTOTLE_ENV", "production")
    for value in ("", "relative.db"):
        monkeypatch.setenv(VARIABLE, value)
        with pytest.raises(JournalUnavailable):
            journal_path()
