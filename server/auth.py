"""登录、会话、失败限流。

密码哈希在 store 里（PBKDF2 + salt）。这里只管"谁能进来"。
"""
from __future__ import annotations

import time
from collections import defaultdict

from . import store

# 登录失败限流：按 用户名|IP 记，5 分钟内 5 次就锁
_FAILS: dict[str, list[float]] = defaultdict(list)
MAX_FAILS = 5
WINDOW = 300


def _key(username: str, ip: str) -> str:
    return f"{(username or '').lower()}|{ip or '-'}"


def _check_rate(username: str, ip: str) -> None:
    now = time.time()
    k = _key(username, ip)
    stamps = [t for t in _FAILS[k] if now - t < WINDOW]
    _FAILS[k] = stamps
    if len(stamps) >= MAX_FAILS:
        raise ValueError(f"尝试太频繁，{WINDOW // 60} 分钟后再试")


def _note_fail(username: str, ip: str) -> None:
    _FAILS[_key(username, ip)].append(time.time())


def _clear_fail(username: str, ip: str) -> None:
    _FAILS.pop(_key(username, ip), None)


def public_user(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "status": row["status"],
    }


def register(username: str, password: str) -> dict:
    """注册后是 pending，必须等管理员批准。"""
    username = (username or "").strip()
    uid = store.create_user(username, password, role="player", status="pending")
    return {"id": uid, "username": username, "status": "pending"}


def login(username: str, password: str, ip: str) -> tuple[str, dict]:
    _check_rate(username, ip)
    row = store.get_user_by_name(username or "")
    if not row or not store.verify(password or "", row["pass_hash"], row["pass_salt"]):
        _note_fail(username, ip)
        raise ValueError("用户名或密码不对")

    if row["status"] == "pending":
        raise ValueError("账号还在等管理员审核，通过后就能登录")
    if row["status"] == "banned":
        raise ValueError("这个账号已被封禁")
    if row["status"] != "active":
        raise ValueError("账号状态异常，请联系管理员")

    _clear_fail(username, ip)
    store.touch_login(row["id"])
    token = store.create_session(row["id"])
    store.audit(row["id"], "login", username)
    return token, public_user(row)


def current(token: str | None) -> dict | None:
    if not token:
        return None
    row = store.session_user(token)
    if not row or row["status"] != "active":
        return None
    return public_user(row)


def verify_guest_password(room: dict, password: str, ip: str) -> None:
    key = f"guest:{room['code']}"
    _check_rate(key, ip)
    if not store.check_room_password(room, password):
        _note_fail(key, ip)
        raise ValueError("房间口令不正确")
    _clear_fail(key, ip)


def logout(token: str | None, uid: int | None = None) -> None:
    if token:
        store.drop_session(token)
        if uid:
            store.audit(uid, "logout")
