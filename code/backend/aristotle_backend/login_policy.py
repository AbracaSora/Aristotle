"""Serialize password checks per network peer and exact login name, across workers."""

import json
import math
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .api_access import fail
from .db import LoginEvent, LoginWindow, User
from .security import token_hash, verify_password

WINDOW_SECONDS = 15 * 60
FAILURE_LIMIT = 5
PAUSE_SECONDS = 5 * 60


def enter_window(db, request, username):
    # Only ASGI's resolved peer. Do not trust arbitrary forwarding headers.
    peer = request.client.host if request.client else ""
    key = token_hash(json.dumps([peer, username]))
    now = request.app.state.clock()
    stale = select(LoginWindow.key).where(LoginWindow.expires_at <= now).limit(64)
    if db.bind.dialect.name == "postgresql":
        stale = stale.with_for_update(skip_locked=True)
    db.execute(
        delete(LoginWindow).where(LoginWindow.key.in_(stale)).execution_options(synchronize_session=False)
    )
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    stmt = insert(LoginWindow).values(
        key=key, trace=str(uuid4()), failures=[], blocked_until=0, expires_at=now + WINDOW_SECONDS
    )
    # A conflicting write takes the row lock until the verdict and event commit together.
    db.execute(stmt.on_conflict_do_update(index_elements=["key"], set_={"key": key}))
    return db.get(LoginWindow, key)


def audit(db, window, event, now):
    db.add(LoginEvent(id=str(uuid4()), trace=window.trace, event=event, at=now))


def pause(db, window, event, now):
    seconds = math.ceil(window.blocked_until - now)
    audit(db, window, event, now)
    db.commit()
    raise HTTPException(
        status_code=429,
        detail=f"登录尝试过多，请在 {seconds} 秒后重试。",
        headers={"Retry-After": str(seconds)},
    )


def failed(db, window, now):
    window.failures = [t for t in window.failures if t > now - WINDOW_SECONDS] + [now]
    window.expires_at = now + WINDOW_SECONDS
    if len(window.failures) >= FAILURE_LIMIT:
        window.failures = []
        window.blocked_until = now + PAUSE_SECONDS
        window.expires_at = window.blocked_until
        pause(db, window, "suspended", now)
    audit(db, window, "failed", now)
    db.commit()
    fail(401, "用户名或密码错误")


def authenticate(db, request, body):
    window = enter_window(db, request, body.username)
    state = request.app.state
    now = state.clock()
    if window.blocked_until > now:
        pause(db, window, "blocked", now)
    user = db.scalar(select(User).where(User.username == body.username))
    password_hash = user.password_hash if user else state.dummy_hash
    valid = verify_password(body.password, password_hash)
    if not valid or not user:
        failed(db, window, now)
    if window.failures:
        audit(db, window, "reset", now)
    db.delete(window)
    return user
