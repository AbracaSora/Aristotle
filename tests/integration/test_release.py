import pytest
from aristotle_backend import release
from fastapi.testclient import TestClient


def test_release_serves_built_ui_alongside_protected_api(tmp_path, monkeypatch, test_database_url):
    monkeypatch.setattr(release, "PROJECT_ROOT", tmp_path)
    from aristotle_backend.migrations import upgrade_database

    upgrade_database(test_database_url)
    monkeypatch.setenv("ARISTOTLE_DATABASE_URL", test_database_url)
    with pytest.raises(RuntimeError, match="npm run build"):
        release.create_app()
    dist = tmp_path / "code/frontend/dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html>Aristotle release</html>")
    with TestClient(release.create_app()) as client:
        assert "Aristotle release" in client.get("/").text
        assert client.get("/demo").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/knowledge").status_code == 401
        assert client.get("/missing-asset.js").status_code == 404
