from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe

import pytest


def test_student_registration_is_atomic_and_login_is_reusable(client):
    body = {"username": "  学习者_01  ", "password": token_urlsafe(18)}
    route = "/api/v1/auth/register"
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(route, json=body), range(2)))
    assert sorted(r.status_code for r in responses) == [201, 409]
    registered = next(r.json() for r in responses if r.status_code == 201)
    headers = {"Authorization": "Bearer " + registered["access_token"]}
    user = registered["user"]
    assert user["role"] == "student" and user["username"] == "学习者_01"
    assert client.get("/api/v1/auth/me", headers=headers).json() == user
    assert client.get("/api/v1/history", headers=headers).json()["total"] == 0
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
    other = {**body, "password": token_urlsafe(18)}
    assert client.post(route, json=other).status_code == 409
    assert client.post("/api/v1/auth/login", json=other).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).json()["user"] == user


@pytest.mark.parametrize(
    ("overrides", "status"),
    [
        ({"role": "admin"}, 422),
        ({"username": "admin"}, 409),
        ({"username": "a b"}, 422),
        ({"password": "abc"}, 422),
    ],
)
def test_registration_rejects_invalid_or_reserved_input(client, overrides, status):
    body = {"username": "新同学", "password": token_urlsafe(18), **overrides}
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == status
    assert body["password"] not in response.text
