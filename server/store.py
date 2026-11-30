"""SQLite 持久层：用户、房间、会话、审计。

设计要点：
- 密码只存 PBKDF2 哈希 + 随机 salt，不存明文，日志里也不出现。
- 所有 SQL 参数化。
- 单连接 + 线程锁：SQLite 在本项目的写入量下完全够，WAL 模式避免读写互斥。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(
    os.environ.get("HAIGUITANG_DB")
    or (Path(__file__).resolve().parent.parent / "data" / "app.db")
)

PBKDF2_ROUNDS = 200_000
SESSION_TTL = 7 * 86400  # 7 天

_conn: sqlite3.Connection | None = None
_lock = threading.Lock()


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _init(_conn)
    return _conn


def _init(c: sqlite3.Connection) -> None:
    with _lock, c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                username    TEXT UNIQUE NOT NULL,
                pass_hash   TEXT NOT NULL,
                pass_salt   TEXT NOT NULL,
                role        TEXT NOT NULL DEFAULT 'player',
                status      TEXT NOT NULL DEFAULT 'pending',
                created_at  REAL NOT NULL,
                last_login  REAL
            );

            CREATE TABLE IF NOT EXISTS rooms (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                code        TEXT UNIQUE NOT NULL,
                name        TEXT NOT NULL,
                host_id     INTEGER NOT NULL,
                pass_hash   TEXT,
                pass_salt   TEXT,
                status      TEXT NOT NULL DEFAULT 'pending',
                created_at  REAL NOT NULL,
                FOREIGN KEY(host_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token       TEXT PRIMARY KEY,
                user_id     INTEGER NOT NULL,
                created_at  REAL NOT NULL,
                expires_at  REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS audit (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                at          REAL NOT NULL,
                actor_id    INTEGER,
                action      TEXT NOT NULL,
                detail      TEXT
            );

            CREATE TABLE IF NOT EXISTS usage_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                at          REAL NOT NULL,
                user_id     INTEGER NOT NULL,
                username    TEXT,
                room        TEXT,
                kind        TEXT,
                question    TEXT,
                answer      TEXT,
                ptok        INTEGER NOT NULL DEFAULT 0,
                ctok        INTEGER NOT NULL DEFAULT 0,
                total       INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_usage_user ON usage_log(user_id);
            CREATE INDEX IF NOT EXISTS idx_usage_at ON usage_log(at);
            """
        )


# ---------------- 密码 ----------------

def _hash(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return dk.hex(), salt.hex()


def verify(password: str, hash_hex: str, salt_hex: str) -> bool:
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ROUNDS
    )
    return hmac.compare_digest(dk.hex(), hash_hex)


# ---------------- 用户 ----------------

def create_user(username: str, password: str, role: str = "player", status: str = "pending") -> int:
    username = username.strip()
    if not (3 <= len(username) <= 20):
        raise ValueError("用户名 3–20 个字符")
    if len(password) < 8:
        raise ValueError("密码至少 8 位")
    h, s = _hash(password)
    c = conn()
    with _lock, c:
        try:
            cur = c.execute(
                "INSERT INTO users (username, pass_hash, pass_salt, role, status, created_at)"
                " VALUES (?,?,?,?,?,?)",
                (username, h, s, role, status, time.time()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("这个用户名已经被用了") from None
        c.execute(
            "INSERT INTO audit (at, actor_id, action, detail) VALUES (?,?,?,?)",
            (time.time(), cur.lastrowid, "register", f"{username}/{role}/{status}"),
        )
        return int(cur.lastrowid)


def get_user_by_name(username: str) -> sqlite3.Row | None:
    return conn().execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()


def get_user(user_id: int) -> sqlite3.Row | None:
    return conn().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def set_user_status(user_id: int, status: str, actor_id: int | None = None) -> None:
    c = conn()
    with _lock, c:
        c.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
        c.execute(
            "INSERT INTO audit (at, actor_id, action, detail) VALUES (?,?,?,?)",
            (time.time(), actor_id, f"user_{status}", str(user_id)),
        )


def list_users(status: str | None = None) -> list[sqlite3.Row]:
    c = conn()
    if status:
        return c.execute(
            "SELECT * FROM users WHERE status = ? ORDER BY created_at DESC", (status,)
        ).fetchall()
    return c.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()


def touch_login(user_id: int) -> None:
    c = conn()
    with _lock, c:
        c.execute("UPDATE users SET last_login = ? WHERE id = ?", (time.time(), user_id))


# ---------------- 会话 ----------------

def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    c = conn()
    with _lock, c:
        c.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
            (token, user_id, now, now + SESSION_TTL),
        )
    return token


def session_user(token: str) -> sqlite3.Row | None:
    if not token:
        return None
    row = conn().execute(
        "SELECT u.id, u.username, u.role, u.status, u.created_at, s.expires_at"
        " FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,),
    ).fetchone()
    if not row:
        return None
    if row["expires_at"] < time.time():
        drop_session(token)
        return None
    return row


def drop_session(token: str) -> None:
    c = conn()
    with _lock, c:
        c.execute("DELETE FROM sessions WHERE token = ?", (token,))


def drop_sessions_for_user(user_id: int) -> None:
    c = conn()
    with _lock, c:
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


# ---------------- 房间 ----------------

def _gen_code() -> str:
    # 去掉容易看错的字符
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def create_room(name: str, host_id: int, password: str | None = None, status: str = "pending") -> dict:
    name = name.strip()[:20] or "未命名房间"
    if password and len(password) < 4:
        raise ValueError("房间口令至少 4 位")
    ph = ps = None
    if password:
        ph, ps = _hash(password)
    c = conn()
    for _ in range(5):
        code = _gen_code()
        with _lock, c:
            try:
                cur = c.execute(
                    "INSERT INTO rooms (code, name, host_id, pass_hash, pass_salt, status, created_at)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (code, name, host_id, ph, ps, status, time.time()),
                )
            except sqlite3.IntegrityError:
                continue
            c.execute(
                "INSERT INTO audit (at, actor_id, action, detail) VALUES (?,?,?,?)",
                (time.time(), host_id, "room_create", f"{code}/{name}/{status}"),
            )
            return {"code": code, "name": name, "status": status}
    raise RuntimeError("生成房间码失败，请重试")


def get_room(code: str) -> sqlite3.Row | None:
    return conn().execute(
        "SELECT r.*, u.username AS host_name FROM rooms r JOIN users u ON u.id = r.host_id"
        " WHERE r.code = ?",
        (code,),
    ).fetchone()


def list_rooms(status: str | None = None) -> list[sqlite3.Row]:
    c = conn()
    sql = (
        "SELECT r.*, u.username AS host_name FROM rooms r JOIN users u ON u.id = r.host_id"
    )
    if status:
        return c.execute(sql + " WHERE r.status = ? ORDER BY r.created_at DESC", (status,)).fetchall()
    return c.execute(sql + " ORDER BY r.created_at DESC").fetchall()


def set_room_status(code: str, status: str, actor_id: int | None = None) -> None:
    c = conn()
    with _lock, c:
        c.execute("UPDATE rooms SET status = ? WHERE code = ?", (status, code))
        c.execute(
            "INSERT INTO audit (at, actor_id, action, detail) VALUES (?,?,?,?)",
            (time.time(), actor_id, f"room_{status}", code),
        )


def check_room_password(row: sqlite3.Row, password: str) -> bool:
    if not row["pass_hash"]:
        return True
    return bool(password) and verify(password, row["pass_hash"], row["pass_salt"])


# ---------------- 用量记录 ----------------

def log_usage(
    user_id: int,
    username: str,
    room: str,
    kind: str,
    question: str,
    answer: str,
    ptok: int,
    ctok: int,
) -> None:
    """每次模型调用记一条：谁、在哪、问了什么、花了多少 token。"""
    c = conn()
    with _lock, c:
        c.execute(
            "INSERT INTO usage_log (at, user_id, username, room, kind, question, answer, ptok, ctok, total)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                time.time(),
                user_id,
                username[:20],
                room,
                kind,
                (question or "")[:300],
                (answer or "")[:40],
                int(ptok or 0),
                int(ctok or 0),
                int(ptok or 0) + int(ctok or 0),
            ),
        )


def usage_summary() -> dict[int, dict]:
    """按用户聚合：调用次数、总 token、最近一次。"""
    rows = conn().execute(
        "SELECT user_id, MAX(username) AS username, COUNT(*) AS calls,"
        " SUM(total) AS tokens, MAX(at) AS last_at"
        " FROM usage_log GROUP BY user_id"
    ).fetchall()
    return {
        int(r["user_id"]): {
            "calls": int(r["calls"]),
            "tokens": int(r["tokens"] or 0),
            "last_at": r["last_at"],
        }
        for r in rows
    }


def recent_usage(user_id: int, limit: int = 10) -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM usage_log WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()


def delete_user(user_id: int) -> None:
    """删账号：先清掉他名下的房间，再删会话和账号。用量记录保留（审计用）。"""
    c = conn()
    with _lock, c:
        c.execute("DELETE FROM rooms WHERE host_id = ?", (user_id,))
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        c.execute("DELETE FROM users WHERE id = ?", (user_id,))


# ---------------- 审计 ----------------

def audit(actor_id: int | None, action: str, detail: str = "") -> None:
    c = conn()
    with _lock, c:
        c.execute(
            "INSERT INTO audit (at, actor_id, action, detail) VALUES (?,?,?,?)",
            (time.time(), actor_id, action, detail),
        )


def recent_audit(limit: int = 50) -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT a.*, u.username FROM audit a LEFT JOIN users u ON u.id = a.actor_id"
        " ORDER BY a.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


# ---------------- 初始化 ----------------

def ensure_admin(username: str, password: str) -> bool:
    """按 .env 配置确保管理员存在。返回是否新建。"""
    if not username or not password:
        return False
    existing = get_user_by_name(username)
    if existing:
        return False
    create_user(username, password, role="admin", status="active")
    return True


def user_count() -> int:
    row = conn().execute("SELECT COUNT(*) AS n FROM users").fetchone()
    return int(row["n"])
