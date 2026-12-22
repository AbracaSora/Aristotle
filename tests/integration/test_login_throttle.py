"""Authentication cooldown is local to a source and login name, persistent across requests."""

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import select

URL = "/api/v1/auth/login"


def check(client, password="wrong-secret", username="student1", **kwargs):
    return client.post(URL, json={"username": username, "password": password}, **kwargs)


def test_rolling_window_reset_and_expiry(app, client):
    now = [1_800_000_000.0]
    app.state.clock = lambda: now[0]
    assert check(client).status_code == 401
    now[0] += 850
    assert [check(client).status_code for _ in range(3)] == [401] * 3
    now[0] += 50
    assert check(client).status_code == 401
    assert check(client, "demo-password").status_code == 200
    assert [check(client).status_code for _ in range(4)] == [401] * 4
    locked = check(client, headers={"Origin": "http://localhost:5173"})
    assert "Retry-After" in locked.headers["access-control-expose-headers"]
    assert locked.status_code == 429 and locked.headers["Retry-After"] == "300"
    now[0] += 299.5
    with TestClient(app) as another:
        blocked = check(another, "demo-password", headers={"X-Forwarded-For": "192.0.2.7"})
        assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "1"
        assert "access_token" not in blocked.json()
    now[0] += 0.5
    assert check(client).status_code == 401
    assert check(client, "demo-password").status_code == 200

    from aristotle_backend.db import LoginEvent, LoginWindow

    with app.state.sessions() as db:
        assert list(db.scalars(select(LoginEvent.event))).count("reset") == 2
        assert db.scalar(select(LoginWindow)) is None


def test_peer_and_name_isolation_and_private_audit(app, client):
    for _ in range(5):
        last = check(client, username="private-name")
    assert last.status_code == 429
    assert check(client, username="private-name").status_code == 429
    assert check(client, "demo-password").status_code == 200
    with TestClient(app, client=("192.0.2.7", 12345)) as other:
        assert check(other, username="private-name").status_code == 401
    from aristotle_backend.db import LoginEvent, LoginWindow

    with app.state.sessions() as db:
        events = db.scalars(select(LoginEvent).order_by(LoginEvent.at)).all()
        windows = db.scalars(select(LoginWindow)).all()
        assert len(windows) == 2 and len({row.trace for row in events}) == 2
        assert [row.event for row in events] == ["failed"] * 4 + ["suspended", "blocked", "failed"]
        saved = str([vars(row) for row in events + windows])
        assert not any(s in saved for s in ("private-name", "192.0.2.7", "wrong-secret", "demo-password"))


def test_concurrent_failures_share_one_limit(client):
    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(lambda _: check(client).status_code, range(6)))
    assert sorted(codes) == [401] * 4 + [429] * 2
    assert check(client, "demo-password").status_code == 429
