"""依赖注入。"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from fastapi import Header, HTTPException

from mllpbench.security.auth import AuthService
from mllpbench.store.bootstrap import bootstrap_store
from mllpbench.store.sqlite_store import SqliteStore


@lru_cache(maxsize=1)
def get_store() -> SqliteStore:
    db_path = Path(os.environ.get("MLLPBENCH_DB", "data/mllpbench.sqlite"))
    fixtures = Path(os.environ.get("MLLPBENCH_FIXTURES", "fixtures"))
    store = SqliteStore(db_path)
    bootstrap_store(store, fixtures)
    return store


def get_auth() -> AuthService:
    return AuthService(get_store())


def require_user(authorization: str | None = Header(default=None)) -> dict:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    user = get_auth().resolve(token)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或会话失效")
    return user