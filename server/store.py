"""持久层：SQLAlchemy Core，SQLite（开发/单机）与 MySQL（部署）同一套代码。

连接串来自 `HAIGUITANG_DATABASE_URL`：
    sqlite:///data/app.db                                  ← 默认，零依赖
    mysql+pymysql://user:pass@host:3306/db?charset=utf8mb4 ← 生产

设计说明：
- 账号、房间、会话、审计、用量、题库都在库里。
- **房间的实时状态仍然在内存**（谁在线、待答问题、问答历史）。换数据库不会减轻内存压力，
  问答与分数变化需要实时广播，走库还得处理多进程一致性。
- 所有表由 SQLAlchemy 定义，`initialize()` 时自动建表（首次启动即用）。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from functools import lru_cache
from pathlib import Path

from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    and_,
    case,
    create_engine,
    delete,
    func,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from . import puzzle_quality
from .banter import DEFAULT_PERSONA, PERSONAS
from .exploration import DIMENSIONS

ROOT = Path(__file__).resolve().parent.parent

PBKDF2_ROUNDS = 200_000
SESSION_TTL = 7 * 86400
DEFAULT_HINT_COST = 2
DEFAULT_RULESET = "explore"


def _default_url() -> str:
    p = Path(os.environ.get("HAIGUITANG_DB") or (ROOT / "data" / "app.db"))
    p.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{p}"


from . import config  # noqa: E402  只为读 .env 里的连接串

DATABASE_URL = config.DATABASE_URL or _default_url()

metadata = MetaData()

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(40), unique=True, nullable=False),
    Column("pass_hash", String(128), nullable=False),
    Column("pass_salt", String(64), nullable=False),
    Column("role", String(16), nullable=False, default="player"),
    Column("status", String(16), nullable=False, default="active"),
    Column("created_at", Float, nullable=False),
    Column("last_login", Float),
    # 历史战绩和新贡献排位各自累计
    Column("rounds_played", Integer, default=0),
    Column("total_score", Integer, default=0),
    Column("best_round", Integer, default=0),
    Column("rank_rounds", Integer, default=0),
    Column("rank_total", Integer, default=0),
    Column("prank_hits", Integer, nullable=False, server_default="0"),
    Column("highlights", JSON),  # 每局最佳提问，最新在前，最多 12 条
    Column("bio", Text),         # 模型生成的玩家画像
    Column("bio_at", Float),
    Column("bio_rounds", Integer, default=0),  # 生成画像时的场次，用来限频
)

night_saves = Table(
    "night_saves", metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("branch", String(32), primary_key=True),
    Column("updated", Float, nullable=False),
    Column("progress", JSON, nullable=False),
)


def save_night(ids, branch, progress):
    # Each member owns an independent checkpoint. A fork never writes to its parent.
    with engine().begin() as c:
        for uid in ids:
            c.execute(delete(night_saves).where(night_saves.c.user_id == uid, night_saves.c.branch == branch))
            c.execute(insert(night_saves).values(user_id=uid, branch=branch, updated=time.time(), progress=progress))


def read_nights(uid):
    with engine().connect() as c:
        return [dict(r) for r in c.execute(select(night_saves).where(night_saves.c.user_id == uid)
                .order_by(night_saves.c.updated.desc())).mappings()]


player_avatars = Table(
    "player_avatars", metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("version", String(64), nullable=False),
    Column("image", LargeBinary, nullable=False),
)


def avatar_url(user_id: int) -> str | None:
    with engine().connect() as c:
        version = c.scalar(select(player_avatars.c.version).where(player_avatars.c.user_id == user_id))
    return f"/api/avatars/{user_id}/{version}" if version else None


def avatar_image(user_id: int, version: str) -> bytes | None:
    with engine().connect() as c:
        return c.scalar(select(player_avatars.c.image).where(
            player_avatars.c.user_id == user_id, player_avatars.c.version == version,
        ))


def save_avatar(user_id: int, image: bytes) -> str:
    version = hashlib.sha256(image).hexdigest()
    values = {"user_id": user_id, "version": version, "image": image}
    changes = {"version": version, "image": image}
    with engine().begin() as c:
        if c.dialect.name == "sqlite":
            stmt = sqlite_insert(player_avatars).values(**values).on_conflict_do_update(
                index_elements=[player_avatars.c.user_id], set_=changes,
            )
        else:
            stmt = mysql_insert(player_avatars).values(**values).on_duplicate_key_update(**changes)
        c.execute(stmt)
    return f"/api/avatars/{user_id}/{version}"


rooms = Table(
    "rooms", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("code", String(16), unique=True, nullable=False),
    Column("name", String(40), nullable=False),
    Column("host_id", Integer, nullable=False),
    Column("pass_hash", String(128)),
    Column("pass_salt", String(64)),
    Column("status", String(16), nullable=False, default="active"),
    Column("pranks_enabled", Integer, nullable=False, server_default="0"),
    Column("guest_invite", String(64)),
    Column("mode", String(16), nullable=False, server_default="classic"),
    # 房间设置：开局时冻结进 Room.settings，改设置不影响进行中的一局
    Column("rounds", Integer, nullable=False, server_default="3"),
    Column("hints_per_round", Integer, nullable=False, server_default="3"),
    Column("ruleset", String(16), nullable=False, server_default=DEFAULT_RULESET),
    Column("persona", String(16), nullable=False, server_default=DEFAULT_PERSONA),
    Column("banter_enabled", Integer, nullable=False, server_default="1"),
    Column("created_at", Float, nullable=False),
)

mechanism_cases = Table(
    "mechanism_cases", metadata,
    Column("room_code", String(16), primary_key=True),
    Column("case_id", String(32), primary_key=True),
    Column("definition", JSON, nullable=False),
)

sessions = Table(
    "sessions", metadata,
    Column("token", String(64), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("created_at", Float, nullable=False),
    Column("expires_at", Float, nullable=False),
)

audit_log = Table(
    "audit", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("at", Float, nullable=False),
    Column("actor_id", Integer),
    Column("action", String(40), nullable=False),
    Column("detail", String(255)),
)

feedback = Table(
    "feedback", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=False),
    Column("username", String(40), nullable=False),
    Column("category", String(20), nullable=False),
    Column("topic", String(80), nullable=False),
    Column("message", Text, nullable=False),
    Column("created_at", Float, nullable=False),
)

usage_log = Table(
    "usage_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("at", Float, nullable=False),
    Column("user_id", Integer, nullable=False, index=True),
    Column("username", String(40)),
    Column("room", String(16)),
    Column("kind", String(16)),
    Column("question", String(400)),
    Column("answer", String(40)),
    Column("ptok", Integer, nullable=False, default=0),
    Column("ctok", Integer, nullable=False, default=0),
    Column("total", Integer, nullable=False, default=0),
)

puzzles = Table(
    "puzzles", metadata,
    Column("id", String(40), primary_key=True),
    Column("title", String(60), nullable=False),
    Column("type", String(40)),
    Column("flavor", String(60)),
    Column("difficulty", String(16)),
    Column("per_player", Integer, nullable=False, default=5),
    Column("surface", JSON, nullable=False),
    Column("truth", Text, nullable=False),
    Column("core", Text, nullable=False),
    Column("facts", JSON, nullable=False),
    Column("forbidden", JSON),
    Column("openers", JSON),
    Column("keystones", JSON),  # 通关点：确认这些事实就算破案
    Column("accepted", JSON),   # 可接受的猜底说法
    Column("reject", JSON),     # 听起来像但不算的说法
    Column("direction", Text),
    Column("twist", Text),
    Column("hidden_info", Text),
    Column("status", String(16), nullable=False, default="active"),
    Column("owner_id", Integer),  # NULL = 内置汤；有值 = 谁加的自定义汤
    Column("room_code", String(16), index=True),
    Column("series", String(32)),
    Column("warnings", JSON),   # 内容提示：死亡 / 超自然
    Column("source", String(16), nullable=False, default="builtin"),  # builtin | custom
    Column("cover_key", String(48)),
    Column("created_at", Float, nullable=False),
)

puzzle_covers = Table(
    "puzzle_covers", metadata,
    Column("puzzle_id", ForeignKey("puzzles.id", ondelete="CASCADE"), primary_key=True),
    Column("image", LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False),
)


def save_puzzle_cover(puzzle_id: str, image: bytes | None) -> str | None:
    key = secrets.token_hex(24) if image else None
    with engine().begin() as c:
        c.execute(update(puzzles).where(puzzles.c.id == puzzle_id).values(cover_key=key))
        c.execute(delete(puzzle_covers).where(puzzle_covers.c.puzzle_id == puzzle_id))
        if image:
            c.execute(insert(puzzle_covers).values(puzzle_id=puzzle_id, image=image))
    return key


def puzzle_cover_image(puzzle_id: str, key: str) -> bytes | None:
    with engine().connect() as c:
        return c.scalar(select(puzzle_covers.c.image).join(puzzles, puzzles.c.id == puzzle_covers.c.puzzle_id)
                        .where(puzzles.c.id == puzzle_id, puzzles.c.cover_key == key, puzzles.c.status != "hidden"))


puzzle_versions = Table(
    "puzzle_versions", metadata,
    Column("puzzle_id", String(40), primary_key=True),
    Column("digest", String(64), primary_key=True),
    Column("saved_at", Float, nullable=False),
    Column("actor_id", Integer),
    Column("content", JSON, nullable=False),
    Column("ai_review", JSON),
    Column("blind_test", JSON),
    Column("submission", JSON),
    Column("human_review", JSON),
)

trials = Table(
    "independent_trials", metadata,
    Column("puzzle_id", String(40), primary_key=True),
    Column("digest", String(64), primary_key=True),
    Column("user_id", Integer, primary_key=True),
    Column("qa", JSON, nullable=False),
    Column("solved", Integer),
    Column("fair", Integer),
)

puzzle_plays = Table(
    "puzzle_plays", metadata,
    Column("round_id", String(32), primary_key=True),
    Column("user_id", Integer, primary_key=True),
    Column("puzzle_id", String(40), nullable=False, index=True),
    Column("digest", String(64), nullable=False),
    Column("solved", Integer, nullable=False),
    Column("asks", Integer, nullable=False),
    Column("seconds", Integer, nullable=False),
    Column("hinted", Integer, nullable=False),
    Column("gave_up", Integer, nullable=False),
    Column("disputes", Integer, nullable=False),
    Column("rating", Integer),
    Column("feedback", String(400)),
)

puzzle_reveals = Table(
    "puzzle_reveals", metadata,
    Column("user_id", Integer, primary_key=True),
    Column("puzzle_id", String(40), primary_key=True),
    Column("first_round_id", String(32), nullable=False),
)

exploration_rounds = Table(
    "exploration_rounds", metadata,
    Column("round_id", String(32), primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True, index=True),
    *(Column(dimension, Integer, nullable=False) for dimension in DIMENSIONS),
)

round_awards = Table(
    "round_awards", metadata,
    Column("round_id", String(32), primary_key=True),
    Column("category", String(32), primary_key=True),
    Column("user_id", Integer, nullable=False, index=True),
    Column("name", String(40), nullable=False),
    Column("puzzle_title", String(100), nullable=False),
    Column("reason", String(100), nullable=False),
    Column("created_at", Float, nullable=False),
)

game_settings = Table(
    "game_settings", metadata,
    Column("name", String(32), primary_key=True),
    Column("value", Integer, nullable=False),
)

friendships = Table(
    "friendships", metadata,
    Column("user_a", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("user_b", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
    Column("requester_id", Integer, nullable=False),
    Column("accepted", Integer, nullable=False, default=0),
)

_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is not None:
        return _engine
    kw: dict = {"pool_pre_ping": True, "future": True}
    if DATABASE_URL.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    else:
        kw["pool_recycle"] = 1800
        kw["pool_size"] = 5
    _engine = create_engine(DATABASE_URL, **kw)
    if DATABASE_URL.startswith("sqlite"):
        with _engine.connect() as c:
            c.exec_driver_sql("PRAGMA journal_mode=WAL")
    metadata.create_all(_engine)
    return _engine


def initialize() -> str:
    """建表 + 补列，返回使用的连接串摘要（不含密码）。"""
    eng = engine()
    _migrate(eng)
    with eng.begin() as c:
        for table in (users, rooms):
            c.execute(update(table).where(table.c.status == "pending").values(status="active"))
    if DATABASE_URL.startswith("sqlite"):
        return DATABASE_URL
    # mysql+pymysql://user:***@host:3306/db
    head, _, tail = DATABASE_URL.partition("://")
    cred, _, host = tail.partition("@")
    user, _, _ = cred.partition(":")
    return f"{head}://{user}:***@{host}"


def _migrate(eng) -> None:
    """老库补列。没有迁移框架，就手写几条幂等的 ALTER。"""
    from sqlalchemy import inspect

    try:
        insp = inspect(eng)
    except Exception:  # noqa: BLE001
        return

    def _add(table: str, cols: list[tuple[str, str]]) -> None:
        try:
            have = {c["name"] for c in insp.get_columns(table)}
        except Exception:  # noqa: BLE001  表还不存在
            return
        stmts = [f"ALTER TABLE {table} ADD COLUMN {name} {typ}" for name, typ in cols if name not in have]
        if stmts:
            with eng.begin() as c:
                for s in stmts:
                    c.exec_driver_sql(s)

    _add(
        "puzzles",
        [
            ("owner_id", "INTEGER"),
            ("room_code", "VARCHAR(16)"),
            ("series", "VARCHAR(32)"),
            ("source", "VARCHAR(16) DEFAULT 'builtin'"),
            ("keystones", "JSON"),
            ("accepted", "JSON"),
            ("reject", "JSON"),
            ("direction", "TEXT"),
            ("twist", "TEXT"),
            ("hidden_info", "TEXT"),
            ("warnings", "JSON"),
            ("cover_key", "VARCHAR(48)"),
        ],
    )
    _add(
        "rooms",
        [
            ("rounds", "INTEGER NOT NULL DEFAULT 3"),
            ("hints_per_round", "INTEGER NOT NULL DEFAULT 3"),
            ("ruleset", "VARCHAR(16) NOT NULL DEFAULT 'explore'"),
            ("persona", "VARCHAR(16) NOT NULL DEFAULT 'relaxed'"),
            ("banter_enabled", "INTEGER NOT NULL DEFAULT 1"),
        ],
    )
    _add(
        "users",
        [
            ("rounds_played", "INTEGER DEFAULT 0"),
            ("total_score", "INTEGER DEFAULT 0"),
            ("best_round", "INTEGER DEFAULT 0"),
            ("rank_rounds", "INTEGER DEFAULT 0"),
            ("rank_total", "INTEGER DEFAULT 0"),
            ("prank_hits", "INTEGER NOT NULL DEFAULT 0"),
            ("highlights", "JSON"),
            ("bio", "TEXT"),
            ("bio_at", "FLOAT"),
            ("bio_rounds", "INTEGER DEFAULT 0"),
        ],
    )
    _add("rooms", [("pranks_enabled", "INTEGER NOT NULL DEFAULT 0"),
                   ("mode", "VARCHAR(16) NOT NULL DEFAULT 'classic'"),
                   ("guest_invite", "VARCHAR(64)")])


def _row(r) -> dict | None:
    return dict(r._mapping) if r is not None else None


def _rows(rs) -> list[dict]:
    return [dict(r._mapping) for r in rs]


@lru_cache(maxsize=1)
def get_hint_cost() -> int:
    stmt = select(game_settings.c.value).where(game_settings.c.name == "hint_cost")
    with engine().connect() as c:
        value = c.execute(stmt).scalar_one_or_none()
    return DEFAULT_HINT_COST if value is None else value


def set_hint_cost(cost: int, actor_id: int) -> None:
    with engine().begin() as c:
        if c.dialect.name == "sqlite":
            stmt = sqlite_insert(game_settings).values(name="hint_cost", value=cost)
            stmt = stmt.on_conflict_do_update(index_elements=[game_settings.c.name], set_={"value": cost})
        else:
            stmt = mysql_insert(game_settings).values(name="hint_cost", value=cost)
            stmt = stmt.on_duplicate_key_update(value=cost)
        c.execute(stmt)
        c.execute(insert(audit_log).values(at=time.time(), actor_id=actor_id, action="hint_cost", detail=str(cost)))
    get_hint_cost.cache_clear()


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

class UsernameTakenError(ValueError):
    pass


def create_user(username: str, password: str, role: str = "player", status: str = "active") -> int:
    username = (username or "").strip()
    if not (3 <= len(username) <= 20):
        raise ValueError("用户名 3–20 个字符")
    if len(password or "") < 8:
        raise ValueError("密码至少 8 位")
    h, s = _hash(password)
    try:
        with engine().begin() as c:
            res = c.execute(
                insert(users).values(
                    username=username, pass_hash=h, pass_salt=s,
                    role=role, status=status, created_at=time.time(),
                )
            )
            uid = int(res.inserted_primary_key[0])
            c.execute(
                insert(audit_log).values(at=time.time(), actor_id=uid, action="register", detail=f"{username}/{role}/{status}")
            )
            return uid
    except IntegrityError:
        if get_user_by_name(username):
            raise UsernameTakenError("这个用户名已经被用了") from None
        raise


def get_user(user_id: int) -> dict | None:
    with engine().connect() as c:
        return _row(c.execute(select(users).where(users.c.id == user_id, users.c.status != "deleted")).first())


def get_user_by_name(username: str) -> dict | None:
    with engine().connect() as c:
        return _row(c.execute(select(users).where(users.c.username == (username or "").strip())).first())


def list_friendships(user_id: int) -> list[dict]:
    other = case((friendships.c.user_a == user_id, friendships.c.user_b), else_=friendships.c.user_a)
    stmt = select(users.c.id, users.c.username, friendships.c.requester_id, friendships.c.accepted).join_from(
        friendships, users, users.c.id == other,
    ).where(or_(friendships.c.user_a == user_id, friendships.c.user_b == user_id), users.c.status == "active"
            ).order_by(users.c.username)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


def _friend_pair(user_id: int, other_id: int):
    low, high = sorted((user_id, other_id))
    return (friendships.c.user_a == low, friendships.c.user_b == high)


def request_friend(user_id: int, other_id: int) -> bool:
    low, high = sorted((user_id, other_id))
    try:
        with engine().begin() as c:
            c.execute(insert(friendships).values(user_a=low, user_b=high, requester_id=user_id, accepted=0))
    except IntegrityError:
        with engine().connect() as c:
            if c.execute(select(friendships.c.user_a).where(*_friend_pair(user_id, other_id))).first():
                return False
        raise
    return True


def accept_friend(user_id: int, other_id: int) -> bool:
    stmt = update(friendships).where(*_friend_pair(user_id, other_id), friendships.c.accepted == 0,
                                     friendships.c.requester_id == other_id).values(accepted=1)
    with engine().begin() as c:
        return bool(c.execute(stmt).rowcount)


def remove_friend(user_id: int, other_id: int) -> bool:
    with engine().begin() as c:
        return bool(c.execute(delete(friendships).where(*_friend_pair(user_id, other_id))).rowcount)


def set_user_status(user_id: int, status: str, actor_id: int | None = None, *, expected: str | None = None) -> bool:
    stmt = update(users).where(users.c.id == user_id)
    if expected is not None:
        stmt = stmt.where(users.c.status == expected)
    with engine().begin() as c:
        if not c.execute(stmt.values(status=status)).rowcount:
            return False
        c.execute(
            insert(audit_log).values(at=time.time(), actor_id=actor_id, action=f"user_{status}", detail=str(user_id))
        )
        return True


def list_users(status: str | None = None) -> list[dict]:
    stmt = select(users).where(users.c.status != "deleted").order_by(users.c.created_at.desc())
    if status:
        stmt = stmt.where(users.c.status == status)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


def record_round(
    user_id: int, score: int, best_q: str = "", weight: float = 1.0, *, rank_score: int | None = None,
) -> dict:
    """一局结束给玩家记账。

    score 是这局的原始得分；weight 是这碗汤的难度系数。
    **一问简单汤的问题不等于一问困难汤的问题**，所以累加的是折算后的分：

        weight = 每人问数 / 5      （浅汤 5 问 = 1.0 倍基准）

    5 问的汤拿 10 分记 10；10 问的汤拿 10 分记 20。
    """
    weight = max(0.4, min(4.0, float(weight or 1.0)))
    gained = int(round(int(score or 0) * weight))

    with engine().begin() as c:
        row = c.execute(
            select(
                users.c.rounds_played,
                users.c.total_score,
                users.c.best_round,
                users.c.highlights,
                users.c.rank_rounds,
                users.c.rank_total,
            ).where(users.c.id == user_id)
        ).first()
        if row is None:
            return {}
        rounds = int(row[0] or 0) + 1
        total = int(row[1] or 0) + gained
        best = max(int(row[2] or 0), gained)
        hl = list(row[3] or [])
        q = (best_q or "").strip()
        if q:
            hl = [q[:160]] + hl[:11]
        values = dict(rounds_played=rounds, total_score=total, best_round=best, highlights=hl)
        rank = None
        if rank_score is not None:
            from .ranks import rank_of

            previous_rounds, previous_total = int(row[4] or 0), int(row[5] or 0)
            previous_avg = previous_total / previous_rounds if previous_rounds else 0
            new_rounds, new_total = previous_rounds + 1, previous_total + rank_score
            new_avg = new_total / new_rounds
            values.update(rank_rounds=new_rounds, rank_total=new_total)
            rank = {
                "before": rank_of(previous_avg, previous_rounds)["name"],
                "current": rank_of(new_avg, new_rounds),
                "avg": round(new_avg, 2),
            }
        c.execute(update(users).where(users.c.id == user_id).values(**values))
    return {"gained": gained, "weight": weight, "rank": rank}


def player_profile(user_id: int) -> dict:
    from .ranks import rank_of

    row = get_user(user_id)
    if not row:
        return {}
    rounds = int(row.get("rounds_played") or 0)
    total = int(row.get("total_score") or 0)
    avg = round(total / rounds, 2) if rounds else 0.0
    rank_rounds = int(row.get("rank_rounds") or 0)
    rank_avg = int(row.get("rank_total") or 0) / rank_rounds if rank_rounds else 0.0
    return {
        "user_id": user_id,
        "username": row.get("username"),
        "role": row.get("role"),
        "rounds": rounds,
        "total": total,
        "avg": avg,
        "best": int(row.get("best_round") or 0),
        "highlights": (row.get("highlights") or [])[:6],
        "rank_rounds": rank_rounds,
        "rank_avg": round(rank_avg, 2),
        "prank_hits": int(row["prank_hits"]),
        "rank": rank_of(rank_avg, rank_rounds),
        "awards": player_awards(user_id),
        "bio": row.get("bio") or "",
        "bio_at": row.get("bio_at") or 0,
        "bio_rounds": int(row.get("bio_rounds") or 0),
    }


def save_round_awards(round_id: str, title: str, awards: list[dict]) -> None:
    if not awards:
        return
    now = time.time()
    rows = [
        {**{key: award[key] for key in ("category", "user_id", "name", "reason")},
         "round_id": round_id, "puzzle_title": title[:100], "created_at": now}
        for award in awards
    ]
    with engine().begin() as c:
        c.execute(insert(round_awards), rows)


def player_awards(user_id: int) -> list[dict]:
    with engine().connect() as c:
        rows = c.execute(
            select(round_awards.c.name, round_awards.c.puzzle_title, round_awards.c.reason)
            .where(round_awards.c.user_id == user_id)
            .order_by(round_awards.c.created_at.desc(), round_awards.c.category).limit(20)
        ).mappings()
        return [dict(row) for row in rows]


def record_prank_hit(user_id: int) -> None:
    with engine().begin() as c:
        if not c.execute(update(users).where(users.c.id == user_id, users.c.status == "active")
                         .values(prank_hits=users.c.prank_hits + 1)).rowcount:
            raise ValueError("对方已不在可参与状态")


def set_bio(user_id: int, text: str, rounds: int) -> None:
    with engine().begin() as c:
        c.execute(
            update(users)
            .where(users.c.id == user_id)
            .values(bio=text[:1200], bio_at=time.time(), bio_rounds=int(rounds or 0))
        )


def touch_login(user_id: int) -> None:
    with engine().begin() as c:
        c.execute(update(users).where(users.c.id == user_id).values(last_login=time.time()))


def change_password(user_id: int, new_password: str) -> None:
    if len(new_password or "") < 8:
        raise ValueError("密码至少 8 位")
    h, s = _hash(new_password)
    with engine().begin() as c:
        c.execute(update(users).where(users.c.id == user_id).values(pass_hash=h, pass_salt=s))


def user_count() -> int:
    with engine().connect() as c:
        return int(c.scalar(select(func.count()).select_from(users).where(users.c.status != "deleted")) or 0)


# ---------------- 会话 ----------------

def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with engine().begin() as c:
        c.execute(
            insert(sessions).values(token=token, user_id=user_id, created_at=now, expires_at=now + SESSION_TTL)
        )
    return token


def session_user(token: str) -> dict | None:
    if not token:
        return None
    j = sessions.join(users, sessions.c.user_id == users.c.id)
    stmt = select(
        users.c.id, users.c.username, users.c.role, users.c.status, sessions.c.expires_at
    ).select_from(j).where(sessions.c.token == token)
    with engine().connect() as c:
        row = _row(c.execute(stmt).first())
    if not row:
        return None
    if row["expires_at"] < time.time():
        drop_session(token)
        return None
    return row


def drop_session(token: str) -> None:
    with engine().begin() as c:
        c.execute(delete(sessions).where(sessions.c.token == token))


def drop_sessions_for_user(user_id: int) -> None:
    with engine().begin() as c:
        c.execute(delete(sessions).where(sessions.c.user_id == user_id))


# ---------------- 房间 ----------------

def _gen_code() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


class RoomLimitError(ValueError):
    pass


def create_room(
    name: str, host_id: int, password: str | None = None, status: str = "active", *,
    limited: bool = False, mode: str = "classic",
) -> dict:
    if mode not in ("classic", "mechanism", "guided"):
        raise ValueError("不支持的房间类型")
    name = (name or "").strip()[:20] or "未命名房间"
    if password and not 4 <= len(password) <= 128:
        raise ValueError("房间口令需为 4–128 位")
    ph = ps = None
    if password:
        ph, ps = _hash(password)
    eng = engine()
    for _ in range(5):
        code = _gen_code()
        try:
            with eng.begin() as c:
                if limited:
                    # 先锁这位创建者再查额度，防止两个建房请求同时通过。
                    c.execute(update(users).where(users.c.id == host_id).values(id=users.c.id))
                    if c.scalar(select(rooms.c.id).where(rooms.c.host_id == host_id, rooms.c.status != "closed").limit(1)):
                        raise RoomLimitError("你已有一个房间，关闭后才能创建新房间")
                c.execute(
                    insert(rooms).values(
                        code=code, name=name, host_id=host_id, pass_hash=ph, pass_salt=ps,
                        status=status, mode=mode, created_at=time.time(),
                    )
                )
                c.execute(
                    insert(audit_log).values(
                        at=time.time(), actor_id=host_id, action="room_create", detail=f"{code}/{name}/{status}"
                    )
                )
            return {"code": code, "name": name, "status": status, "mode": mode}
        except IntegrityError:  # 房间码唯一键冲突时重试
            continue
    raise RuntimeError("生成房间码失败，请重试")


_ROOM_SELECT = select(
    rooms.c.id,
    rooms.c.code,
    rooms.c.name,
    rooms.c.host_id,
    rooms.c.pass_hash,
    rooms.c.pass_salt,
    rooms.c.status,
    rooms.c.pranks_enabled,
    rooms.c.guest_invite,
    rooms.c.mode,
    rooms.c.rounds,
    rooms.c.hints_per_round,
    rooms.c.ruleset,
    rooms.c.persona,
    rooms.c.banter_enabled,
    rooms.c.created_at,
    users.c.username.label("host_name"),
).select_from(rooms.join(users, rooms.c.host_id == users.c.id))


def get_room(code: str) -> dict | None:
    with engine().connect() as c:
        return _row(c.execute(_ROOM_SELECT.where(rooms.c.code == code)).first())


def list_rooms(status: str | None = None, *, host_id: int | None = None) -> list[dict]:
    stmt = _ROOM_SELECT.order_by(rooms.c.created_at.desc())
    if status:
        stmt = stmt.where(rooms.c.status == status)
    if host_id is not None:
        stmt = stmt.where(rooms.c.host_id == host_id)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


def set_room_status(code: str, status: str, actor_id: int | None = None) -> bool:
    with engine().begin() as c:
        allowed = {"active": rooms.c.status == "banned", "banned": rooms.c.status == "active",
                   "closed": rooms.c.status == "active"}[status]
        if not c.execute(update(rooms).where(rooms.c.code == code, allowed).values(status=status, **({"guest_invite": None} if status == "banned" else {}))).rowcount:
            return False
        c.execute(
            insert(audit_log).values(at=time.time(), actor_id=actor_id, action=f"room_{status}", detail=code)
        )
    return True


def update_room(code: str, actor_id: int, *, name: str, password: str | None = None) -> None:
    name = name.strip()
    if not name or len(name) > 20:
        raise ValueError("房间名需为 1–20 字")
    if password and not 4 <= len(password) <= 128:
        raise ValueError("房间口令需为 4–128 位")
    values = {"name": name}
    if password is not None:
        values["pass_hash"], values["pass_salt"] = _hash(password) if password else (None, None)
    with engine().begin() as c:
        if not c.execute(update(rooms).where(rooms.c.code == code, rooms.c.status != "closed").values(**values)).rowcount:
            raise ValueError("房间已关闭")
        c.execute(insert(audit_log).values(at=time.time(), actor_id=actor_id, action="room_update", detail=code))


def set_room_pranks(code: str, enabled: bool) -> None:
    with engine().begin() as c:
        if not c.execute(update(rooms).where(rooms.c.code == code, rooms.c.status == "active")
                         .values(pranks_enabled=int(enabled))).rowcount:
            raise ValueError("房间未开放")


ROUNDS_RANGE = (1, 9)
HINTS_RANGE = (0, 9)
RULESETS = ("ranked", DEFAULT_RULESET, "standard")


def normalize_ruleset(ruleset: object) -> str:
    return "ranked" if ruleset == "ranked" else DEFAULT_RULESET


def room_settings(row: dict) -> dict:
    """从房间行里取设置，缺列/老库一律回落到默认值。"""
    def _int(name: str, default: int) -> int:
        try:
            return int(row.get(name))
        except (TypeError, ValueError):
            return default

    persona = row.get("persona")
    return {
        "rounds": max(ROUNDS_RANGE[0], min(ROUNDS_RANGE[1], _int("rounds", 3))),
        "hints_per_round": max(HINTS_RANGE[0], min(HINTS_RANGE[1], _int("hints_per_round", 3))),
        "ruleset": normalize_ruleset(row.get("ruleset")),
        "persona": persona if isinstance(persona, str) and persona in PERSONAS else DEFAULT_PERSONA,
        "banter_enabled": bool(row.get("banter_enabled", True)),
    }


def set_room_settings(
    code: str, actor_id: int, rounds: int, hints_per_round: int, ruleset: str,
    *, persona: str | None = None, banter_enabled: bool | None = None,
) -> dict:
    """房主在房间内改设置。只允许活跃房间。"""
    if not ROUNDS_RANGE[0] <= rounds <= ROUNDS_RANGE[1]:
        raise ValueError("轮数请在 1–9 之间")
    if not HINTS_RANGE[0] <= hints_per_round <= HINTS_RANGE[1]:
        raise ValueError("提示次数请在 0–9 之间")
    if ruleset not in RULESETS:
        raise ValueError("没有这个模式")
    values = {"rounds": rounds, "hints_per_round": hints_per_round, "ruleset": normalize_ruleset(ruleset)}
    if persona is not None:
        if not isinstance(persona, str) or persona not in PERSONAS:
            raise ValueError("请选择可用的主持人气质")
        values["persona"] = persona
    if banter_enabled is not None:
        if not isinstance(banter_enabled, bool):
            raise ValueError("请选择开启或关闭主持人插话")
        values["banter_enabled"] = int(banter_enabled)
    with engine().begin() as c:
        updated = c.execute(
            update(rooms)
            .where(rooms.c.code == code, rooms.c.status == "active")
            .values(**values)
        )
        if not updated.rowcount:
            raise ValueError("房间未开放")
        c.execute(insert(audit_log).values(at=time.time(), actor_id=actor_id, action="room_settings", detail=code))
        state = c.execute(select(rooms).where(rooms.c.code == code)).mappings().one()
        return room_settings(dict(state))


def set_guest_invite(code: str, actor_id: int, invite: str | None) -> None:
    with engine().begin() as c:
        updated = c.execute(update(rooms).where(rooms.c.code == code, rooms.c.status == "active")
                            .values(guest_invite=invite))
        if not updated.rowcount:
            raise ValueError("房间未开放")
        c.execute(insert(audit_log).values(at=time.time(), actor_id=actor_id, action="room_guest_invite", detail=code))


def check_room_password(row: dict, password: str) -> bool:
    if not row.get("pass_hash"):
        return True
    return bool(password) and verify(password, row["pass_hash"], row["pass_salt"])


def mechanism_case_cards(code: str) -> list[dict]:
    with engine().connect() as conn:
        cases = conn.execute(select(mechanism_cases.c.definition).where(
            mechanism_cases.c.room_code == code).order_by(mechanism_cases.c.case_id)).scalars().all()
    return [{key: case[key] for key in ("id", "title", "summary", "min_players")} for case in cases]


def get_mechanism_case(code: str, case_id: str) -> dict | None:
    with engine().connect() as conn:
        return conn.execute(select(mechanism_cases.c.definition).where(
            mechanism_cases.c.room_code == code, mechanism_cases.c.case_id == case_id)).scalar_one_or_none()


def save_mechanism_cases(code: str, definitions: list[dict]) -> None:
    with engine().begin() as conn:
        room_filter = (rooms.c.code == code) & (rooms.c.status != "closed") & (rooms.c.mode == "mechanism")
        if not conn.execute(update(rooms).where(room_filter).values(name=rooms.c.name)).rowcount:
            raise ValueError("机制汤房已经关闭")
        current = set(conn.execute(select(mechanism_cases.c.case_id).where(mechanism_cases.c.room_code == code)).scalars())
        if len(current.union(case["id"] for case in definitions)) > 30:
            raise ValueError("每间机制汤房最多保存 30 碗自定义机制汤")
        for case in definitions:
            case_id = case["id"]
            if case_id in current:
                conn.execute(update(mechanism_cases).where(
                    mechanism_cases.c.room_code == code, mechanism_cases.c.case_id == case_id).values(definition=case))
            else:
                conn.execute(insert(mechanism_cases).values(room_code=code, case_id=case_id, definition=case))


# ---------------- 用量 ----------------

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
    with engine().begin() as c:
        c.execute(
            insert(usage_log).values(
                at=time.time(),
                user_id=user_id,
                username=(username or "")[:40],
                room=(room or "")[:16],
                kind=(kind or "")[:16],
                question=(question or "")[:400],
                answer=(answer or "")[:40],
                ptok=int(ptok or 0),
                ctok=int(ctok or 0),
                total=int(ptok or 0) + int(ctok or 0),
            )
        )


def usage_summary() -> dict[int, dict]:
    stmt = select(
        usage_log.c.user_id,
        func.count().label("calls"),
        func.sum(usage_log.c.total).label("tokens"),
        func.max(usage_log.c.at).label("last_at"),
    ).group_by(usage_log.c.user_id)
    with engine().connect() as c:
        rows = _rows(c.execute(stmt).all())
    return {
        int(r["user_id"]): {
            "calls": int(r["calls"]),
            "tokens": int(r["tokens"] or 0),
            "last_at": r["last_at"],
        }
        for r in rows
    }


def recent_usage(user_id: int, limit: int = 10) -> list[dict]:
    stmt = select(usage_log).where(usage_log.c.user_id == user_id).order_by(usage_log.c.id.desc()).limit(limit)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


def _remove_projects(c, condition):
    for row in c.execute(select(puzzles).where(condition).with_for_update()).mappings().all():
        pid = row["id"]
        approved = c.scalar(select(puzzle_versions.c.human_review).where(
            puzzle_versions.c.puzzle_id == pid, puzzle_versions.c.digest == puzzle_quality.fingerprint(row)))
        keep = row["status"] == "active" and (approved or {}).get("approved") and approved.get("trial")
        c.execute(delete(puzzle_covers).where(puzzle_covers.c.puzzle_id == pid))
        if keep:
            c.execute(delete(trials).where(trials.c.puzzle_id == pid))
            c.execute(update(puzzles).where(puzzles.c.id == pid).values(
                owner_id=None, room_code=None, cover_key=None))
            c.execute(delete(puzzle_versions).where(puzzle_versions.c.puzzle_id == pid,
                      puzzle_versions.c.digest != puzzle_quality.fingerprint(row)))
            c.execute(update(puzzle_versions).where(puzzle_versions.c.puzzle_id == pid).values(
                actor_id=None, submission=None, blind_test=None, ai_review=None, human_review={"approved": True, "trial": "匿名保留"}))
        else:
            for table in (puzzle_versions, puzzle_reveals, trials):
                c.execute(delete(table).where(table.c.puzzle_id == pid))
            c.execute(delete(puzzles).where(puzzles.c.id == pid))


def _erase_room(c, code):
    _remove_projects(c, puzzles.c.room_code == code)
    c.execute(update(usage_log).where(usage_log.c.room == code).values(room=None, question=None))
    c.execute(update(audit_log).where(audit_log.c.detail.like(code + "/%")).values(detail="已删除房间"))
    c.execute(delete(mechanism_cases).where(mechanism_cases.c.room_code == code))
    c.execute(delete(rooms).where(rooms.c.code == code))


def erase_room(code):
    with engine().begin() as c:
        _erase_room(c, code)


def delete_user(user_id: int) -> None:
    # 保留不可登录的匿名占位以维持历史外键，防止 SQLite 再分配旧 ID。
    with engine().begin() as c:
        for code in c.scalars(select(rooms.c.code).where(rooms.c.host_id == user_id)).all():
            _erase_room(c, code)
        _remove_projects(c, puzzles.c.owner_id == user_id)
        for table in (sessions, puzzle_reveals, player_avatars, feedback, night_saves):
            c.execute(delete(table).where(table.c.user_id == user_id))
        c.execute(delete(trials).where(trials.c.user_id == user_id, trials.c.fair.is_(None)))
        c.execute(update(trials).where(trials.c.user_id == user_id).values(qa=[]))
        c.execute(update(audit_log).where(audit_log.c.actor_id == user_id).values(actor_id=None, detail="匿名"))
        c.execute(update(usage_log).where(usage_log.c.user_id == user_id).values(username="匿名", question=None))
        c.execute(update(round_awards).where(round_awards.c.user_id == user_id).values(name="匿名", reason="已匿名"))
        c.execute(update(puzzle_plays).where(puzzle_plays.c.user_id == user_id).values(feedback=None))
        c.execute(delete(friendships).where(or_(friendships.c.user_a == user_id, friendships.c.user_b == user_id)))
        c.execute(update(users).where(users.c.id == user_id).values(status="deleted",
            username="注销_"+secrets.token_hex(12), pass_hash=secrets.token_hex(32),
            pass_salt=secrets.token_hex(16), role="player", bio=None, highlights=[]))


# ---------------- 审计 ----------------

def audit(actor_id: int | None, action: str, detail: str = "") -> None:
    with engine().begin() as c:
        c.execute(
            insert(audit_log).values(at=time.time(), actor_id=actor_id, action=action, detail=(detail or "")[:255])
        )


def recent_audit(limit: int = 50) -> list[dict]:
    j = audit_log.outerjoin(users, audit_log.c.actor_id == users.c.id)
    stmt = select(
        audit_log.c.at, audit_log.c.action, audit_log.c.detail, users.c.username
    ).select_from(j).order_by(audit_log.c.id.desc()).limit(limit)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


# ---------------- 玩家反馈 ----------------

def create_feedback(user: dict, category: str, topic: str, message: str) -> None:
    with engine().begin() as c:
        c.execute(insert(feedback).values(
            user_id=user["id"], username=user["username"], category=category,
            topic=topic, message=message, created_at=time.time(),
        ))


def list_feedback(before: int | None, limit: int) -> list[dict]:
    stmt = select(feedback).order_by(feedback.c.id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(feedback.c.id < before)
    with engine().connect() as c:
        return _rows(c.execute(stmt).all())


# ---------------- 题库 ----------------

def first_puzzle_reveal(user_id: int, puzzle_id: str) -> str | None:
    stmt = select(puzzle_reveals.c.first_round_id).where(
        puzzle_reveals.c.user_id == user_id, puzzle_reveals.c.puzzle_id == puzzle_id,
    )
    with engine().connect() as c:
        return c.scalar(stmt)


def puzzle_seen_counts(user_ids: list[int], puzzle_ids: list[str]) -> dict[str, int]:
    with engine().connect() as conn:
        rows = conn.execute(select(puzzle_reveals.c.puzzle_id, func.count()).where(
            puzzle_reveals.c.user_id.in_(user_ids), puzzle_reveals.c.puzzle_id.in_(puzzle_ids),
        ).group_by(puzzle_reveals.c.puzzle_id))
        return dict(rows.tuples().all())


def record_puzzle_reveals(puzzle_id: str, user_ids: list[int], round_id: str) -> None:
    with engine().begin() as c:
        for uid in sorted({uid for uid in user_ids if uid > 0}):
            # 按账号串行记录，SQLite 和 MySQL 都只保留第一次看到汤底的来源。
            c.execute(update(users).where(users.c.id == uid).values(id=users.c.id))
            existing = c.scalar(select(puzzle_reveals.c.first_round_id).where(
                puzzle_reveals.c.user_id == uid, puzzle_reveals.c.puzzle_id == puzzle_id,
            ).with_for_update())
            if existing is None:
                c.execute(insert(puzzle_reveals).values(user_id=uid, puzzle_id=puzzle_id, first_round_id=round_id))


def _insert_once(c, table, values, keys):
    if c.dialect.name == "sqlite":
        stmt = sqlite_insert(table).values(values).on_conflict_do_nothing(index_elements=keys)
    else:
        raw = mysql_insert(table).values(values)
        stmt = raw.on_duplicate_key_update(**{keys[0]: table.c[keys[0]]})
    c.execute(stmt)


def record_exploration(round_id: str, contributions: dict[int, dict[str, int]]) -> None:
    if not contributions:
        return
    with engine().begin() as c:
        for user_id, counts in sorted(contributions.items()):
            _insert_once(c, exploration_rounds, {
                "round_id": round_id, "user_id": user_id, **{key: counts[key] for key in DIMENSIONS},
            }, ["round_id", "user_id"])


def exploration_profile(user_id: int) -> dict:
    columns = exploration_rounds.c
    query = select(func.count().label("rounds"), *(func.sum(columns[key]).label(key) for key in DIMENSIONS))
    with engine().connect() as c:
        row = c.execute(query.where(columns.user_id == user_id)).mappings().one()
    return {key: int(value or 0) for key, value in row.items()}


def _save_version(c, puzzle, actor_id=None):
    digest = puzzle_quality.fingerprint(puzzle)
    _insert_once(c, puzzle_versions, {
        "puzzle_id": puzzle["id"], "digest": digest, "content": puzzle_quality.content(puzzle),
        "saved_at": time.time(), "actor_id": actor_id,
    }, ["puzzle_id", "digest"])
    return digest


def current_quality_status(rows: list[dict]) -> dict:
    if not rows:
        return {}
    digests = {row["id"]: puzzle_quality.fingerprint(row) for row in rows}
    version = puzzle_versions.c
    with engine().connect() as c:
        saved = c.execute(select(version.puzzle_id, version.digest, version.ai_review, version.submission, version.human_review)
                          .where(version.puzzle_id.in_(digests))).mappings()
        return {row["puzzle_id"]: {"ai_reviewed": bool(row["ai_review"]),
                                  "submitted": bool(row["submission"]),
                                  "review": (row["human_review"] or {}).get("approved")}
                for row in saved if row["digest"] == digests[row["puzzle_id"]]}


def puzzle_quality_record(puzzle_id: str) -> dict | None:
    with engine().begin() as c:
        puzzle = c.execute(select(puzzles).where(puzzles.c.id == puzzle_id).with_for_update()).mappings().first()
        if not puzzle:
            return None
        digest = _save_version(c, puzzle)
        history = _rows(c.execute(select(puzzle_versions).where(puzzle_versions.c.puzzle_id == puzzle_id)
                                  .order_by(puzzle_versions.c.saved_at.desc())).all())
    return {"puzzle": dict(puzzle), "digest": digest, "versions": history,
            "stats": puzzle_statistics([puzzle_id]).get(puzzle_id)}


def save_quality_result(puzzle_id: str, digest: str, column: str, value: dict) -> None:
    if column not in ("ai_review", "blind_test", "submission"):
        raise ValueError("未知的验收记录")
    with engine().begin() as c:
        puzzle = c.execute(select(puzzles).where(puzzles.c.id == puzzle_id).with_for_update()).mappings().first()
        if not puzzle or (current := _save_version(c, puzzle)) != digest:
            raise ValueError("题目已更新，请重新打开当前版本")
        key = and_(puzzle_versions.c.puzzle_id == puzzle_id, puzzle_versions.c.digest == current)
        old = c.execute(select(puzzle_versions).where(key)).mappings().one()
        if column == "submission" and old["human_review"]:
            raise ValueError("该版本已完成盲测，请修改后重新提交")
        if column == "submission" and (not (old["blind_test"] or {}).get("solved")
                or not puzzle_quality.check(puzzle)["passed"] or puzzle["status"] == "hidden"
                or "复核未完成" in (puzzle["warnings"] or [])):
            raise ValueError("请先完成结构、分级与 AI 试推")
        c.execute(update(puzzle_versions).where(key).values(**{column: value}))


def approved_puzzles(*, recommended_only=False) -> list[dict]:
    with engine().connect() as c:
        rows = c.execute(select(puzzles, puzzle_versions.c.digest, puzzle_versions.c.ai_review,
                                puzzle_versions.c.human_review)
                         .join(puzzle_versions, puzzle_versions.c.puzzle_id == puzzles.c.id)
                         .where(puzzles.c.status == "active", puzzle_versions.c.human_review.is_not(None))).mappings()
        result = []
        for row in rows:
            human = row["human_review"] or {}
            ai = row["ai_review"]
            if (not human.get("approved") or not human.get("trial") or
                row["digest"] != puzzle_quality.fingerprint(row)):
                continue
            is_recommended = puzzle_quality.recommended(ai)
            if not recommended_only or is_recommended:
                result.append({**row, "recommended": is_recommended,
                               "quality_score": round(sum(ai["scores"].values()) / len(ai["scores"]), 1) if is_recommended else 0})
    return result


def is_published(puzzle: dict) -> bool:
    if puzzle["status"] != "active" or puzzle["source"] == "builtin":
        return False
    digest = puzzle_quality.fingerprint(puzzle)
    with engine().connect() as c:
        review = c.scalar(select(puzzle_versions.c.human_review).where(
            puzzle_versions.c.puzzle_id == puzzle["id"], puzzle_versions.c.digest == digest,
        ))
    return bool(review and review.get("approved") and review.get("trial"))


def record_puzzle_plays(rows: list[dict]) -> None:
    if rows:
        with engine().begin() as c:
            for row in rows:
                _insert_once(c, puzzle_plays, row, ["round_id", "user_id"])


def rate_puzzle(round_id: str, user_id: int, rating: int, feedback: str) -> bool:
    with engine().begin() as c:
        key = and_(puzzle_plays.c.round_id == round_id, puzzle_plays.c.user_id == user_id)
        if not c.scalar(select(puzzle_plays.c.user_id).where(key)):
            return False
        c.execute(update(puzzle_plays).where(key).values(rating=rating, feedback=feedback))
    return True


def puzzle_statistics(ids: list[str]) -> dict:
    if not ids:
        return {}
    plays = puzzle_plays.c
    stmt = select(plays.puzzle_id, func.count().label("samples"),
                  func.avg(plays.solved).label("completion_rate"), func.avg(plays.asks).label("average_questions"),
                  func.avg(plays.seconds).label("average_seconds"), func.avg(plays.hinted).label("hint_rate"),
                  func.avg(plays.gave_up).label("give_up_rate"), func.sum(plays.disputes).label("disputes"),
                  func.avg(plays.rating).label("rating"), func.count(plays.rating).label("rating_count"),
                  ).where(plays.puzzle_id.in_(ids)).group_by(plays.puzzle_id)
    with engine().connect() as c:
        return {row["puzzle_id"]: {key: float(value) if value is not None else None for key, value in row.items()
                                  if key != "puzzle_id"} for row in c.execute(stmt).mappings()}


def puzzle_feedback(puzzle_id: str) -> list[dict]:
    with engine().connect() as c:
        return _rows(c.execute(select(puzzle_plays.c.rating, puzzle_plays.c.feedback)
                               .where(puzzle_plays.c.puzzle_id == puzzle_id, puzzle_plays.c.rating.is_not(None))
                               .limit(50)).all())


def seed_puzzles(items: list[dict], *, refresh_existing: bool = False) -> int:
    """按 ID 导入内置题。刷新只更新未被管理员编辑的内置题内容。"""
    eng = engine()
    changed = 0
    with eng.begin() as c:
        catalog = select(puzzles).where(puzzles.c.id.in_([p["id"] for p in items]))
        existing = {row["id"]: row for row in c.execute(catalog).mappings()}
        edited = select(audit_log.c.id).where(
            audit_log.c.action == "puzzle_update", audit_log.c.detail == puzzles.c.id
        ).exists()
        for p in items:
            content = {
                **{key: p.get(key) for key in ("title", "type", "flavor", "difficulty", "surface",
                                               "truth", "core", "facts", "series")},
                **{key: p.get(key) or [] for key in ("forbidden", "openers", "keystones", "accepted", "reject", "warnings")},
                "per_player": int(p.get("per_player") or 5),
            }
            current = existing.get(p["id"])
            if current is not None:
                if refresh_existing and current["source"] == "builtin" and any(
                    current[key] != value for key, value in content.items()
                ):
                    _save_version(c, current)
                    result = c.execute(update(puzzles).where(
                        puzzles.c.id == p["id"], puzzles.c.source == "builtin", ~edited,
                    ).values(**content))
                    changed += result.rowcount
                continue
            c.execute(
                insert(puzzles).values(
                    id=p["id"],
                    **content,
                    status="active",
                    owner_id=None,
                    source="builtin",
                    created_at=time.time(),
                )
            )
            changed += 1
    return changed


def list_puzzles(include_hidden: bool = False) -> list[dict]:
    stmt = select(puzzles)
    if not include_hidden:
        stmt = stmt.where(puzzles.c.status == "active")
    with engine().connect() as c:
        return _rows(c.execute(stmt.order_by(puzzles.c.created_at)).all())


def list_puzzles_for(user: dict, room: dict | None = None) -> list[dict]:
    """查询内置题与当前房间的题。没有房间时，仅额外读取自己的旧汤。"""
    scopes = [and_(puzzles.c.source == "builtin", puzzles.c.room_code.is_(None))]
    if room:
        scopes.append(puzzles.c.room_code == room["code"])
    if room is None or room["host_id"] == user["id"]:
        scopes.append(and_(puzzles.c.room_code.is_(None), puzzles.c.owner_id == user["id"]))
    published = {p["id"]: p["digest"] for p in approved_puzzles() if p["source"] != "builtin"}
    scopes.append(puzzles.c.id.in_(published))
    stmt = select(puzzles).where(or_(*scopes))
    with engine().connect() as c:
        rows = _rows(c.execute(stmt.order_by(puzzles.c.created_at)).all())
    return [p for p in rows if (p["status"] == "active" and published.get(p["id"]) == puzzle_quality.fingerprint(p))
            or (p["owner_id"] == user["id"] and p["status"] == "private") or can_use_puzzle(p, user, room)]


def can_use_puzzle(p: dict | None, user: dict, room: dict | None = None) -> bool:
    if not p or p["status"] == "hidden" or "复核未完成" in (p.get("warnings") or []):
        return False
    if p["source"] == "builtin":
        return p["status"] == "active"
    if is_published(p):
        return True
    if not p["room_code"]:
        return p["owner_id"] == user["id"] and (room is None or room["host_id"] == user["id"])
    return bool(room and p["room_code"] == room["code"] and (
        p["status"] == "active" or p["owner_id"] == user["id"] or user["role"] == "admin"
    ))


def create_custom_puzzle(owner_id: int, data: dict, *, puzzle_id: str | None = None) -> dict:
    """自定义汤只进数据库，不动代码里的内置题库。默认私有，只有作者和管理员能选。"""
    pid = puzzle_id or "c" + secrets.token_hex(6)
    with engine().begin() as c:
        c.execute(
            insert(puzzles).values(
                id=pid,
                title=(data.get("title") or "无题")[:60],
                type=(data.get("type") or "")[:40],
                flavor=(data.get("flavor") or "")[:60],
                difficulty=(data.get("difficulty") or "")[:16],
                per_player=int(data.get("per_player") or 6),
                surface=data["surface"],
                truth=data["truth"],
                core=data.get("core") or "",
                facts=data.get("facts") or [],
                forbidden=data.get("forbidden") or [],
                openers=data.get("openers") or [],
                keystones=data.get("keystones") or [],
                accepted=data.get("accepted") or [],
                reject=data.get("reject") or [],
                direction=data.get("direction") or "",
                twist=data.get("twist") or "",
                hidden_info=data.get("hidden_info") or "",
                status=data.get("status") or "private",
                owner_id=owner_id,
                room_code=data.get("room_code"),
                series=data.get("series"),
                warnings=data.get("warnings") or [],
                source="custom",
                created_at=time.time(),
            )
        )
        c.execute(
            insert(audit_log).values(
                at=time.time(), actor_id=owner_id, action="puzzle_create", detail=f"{pid}/{data.get('title')}"
            )
        )
    return get_puzzle(pid) or {}


_PUZZLE_EDITABLE = {
    "warnings", "status",
    "title", "surface", "truth", "type", "flavor",
    "difficulty", "per_player", "core", "facts", "forbidden", "openers",
    "keystones", "accepted", "reject", "direction", "twist", "hidden_info", "series",
}


def update_puzzle(puzzle_id: str, data: dict, actor_id: int | None = None, *, expected: str | None = None) -> dict | None:
    allowed = {k: v for k, v in data.items() if k in _PUZZLE_EDITABLE and v is not None}
    if not allowed:
        return get_puzzle(puzzle_id)
    with engine().begin() as c:
        current = c.execute(select(puzzles).where(puzzles.c.id == puzzle_id).with_for_update()).mappings().first()
        if not current:
            return None
        if expected is not None and puzzle_quality.fingerprint(current) != expected:
            raise ValueError("题目已更新，请重新打开当前版本")
        _save_version(c, current, actor_id)
        c.execute(update(puzzles).where(puzzles.c.id == puzzle_id).values(**allowed))
        _save_version(c, {**current, **allowed}, actor_id)
        c.execute(
            insert(audit_log).values(
                at=time.time(), actor_id=actor_id, action="puzzle_update", detail=puzzle_id
            )
        )
    return get_puzzle(puzzle_id)


def set_puzzle_status(puzzle_id: str, status: str, actor_id: int | None = None) -> None:
    with engine().begin() as c:
        c.execute(update(puzzles).where(puzzles.c.id == puzzle_id).values(status=status))
        c.execute(
            insert(audit_log).values(
                at=time.time(), actor_id=actor_id, action=f"puzzle_{status}", detail=puzzle_id
            )
        )


def get_puzzle(puzzle_id: str) -> dict | None:
    with engine().connect() as c:
        return _row(c.execute(select(puzzles).where(puzzles.c.id == puzzle_id)).first())


# ---------------- 初始化 ----------------

def ensure_admin(username: str, password: str) -> bool:
    if not username or not password:
        return False
    if get_user_by_name(username):
        return False
    create_user(username, password, role="admin", status="active")
    return True


def trial_queue(uid):
    """只列当前通过试推的版本，不对试玩者返回其他人的操作。"""
    with engine().connect() as c:
        v = puzzle_versions.c
        rows = c.execute(select(puzzles, v.digest, v.submission, v.blind_test, v.human_review)
                         .join(puzzle_versions, puzzles.c.id == v.puzzle_id)
                         .where(puzzles.c.owner_id != uid, puzzles.c.status != "hidden",
                                puzzles.c.source == "custom", v.submission.is_not(None))).mappings()
        seen = set(c.scalars(select(puzzle_reveals.c.puzzle_id).where(puzzle_reveals.c.user_id == uid)))
        result = []
        for p in rows:
            if (not p["submission"] or not (p["blind_test"] or {}).get("solved") or p["human_review"]
                    or p["digest"] != puzzle_quality.fingerprint(p)):
                continue
            finished = _finished_trials(c, p["id"], p["digest"])
            waiting = any(t["user_id"] == uid and t["fair"] is None for t in finished)
            if waiting or (p["id"] not in seen and len(finished) < 2):
                result.append(dict(p))
        return result


def _finished_trials(c, pid, digest):
    t = trials.c
    return c.execute(select(trials).where(t.puzzle_id == pid, t.digest == digest,
                                          t.solved.is_not(None))).mappings().all()


def independent_trial(uid, pid, digest, action, *, answer=None, solved=None, fair=None, step=None):
    """按题目锁定，模型在事务外运行，写回前再校验版本、席位和揭底记录。"""
    with engine().begin() as c:
        p = c.execute(select(puzzles).where(puzzles.c.id == pid).with_for_update()).mappings().first()
        key = and_(puzzle_versions.c.puzzle_id == pid, puzzle_versions.c.digest == digest)
        version = c.execute(select(puzzle_versions).where(key)).mappings().first()
        if (not p or p["source"] != "custom" or p["owner_id"] in (uid, None) or p["status"] == "hidden"
                or puzzle_quality.fingerprint(p) != digest or not version or version["human_review"]
                or not version["submission"] or not (version["blind_test"] or {}).get("solved")):
            raise ValueError("该版本不开放盲测")
        mine = and_(trials.c.puzzle_id == pid, trials.c.digest == digest, trials.c.user_id == uid)
        row = c.execute(select(trials).where(mine)).mappings().first()
        if row is None and action != "open":
            raise ValueError("请先独立入场")
        qa = (row or {}).get("qa", [])
        result = (row or {}).get("solved")
        if result is None:
            if (c.scalar(select(puzzle_reveals.c.user_id).where(puzzle_reveals.c.user_id == uid,
                         puzzle_reveals.c.puzzle_id == pid)) or len(_finished_trials(c, pid, digest)) >= 2):
                raise ValueError("已看过汤底或本次盲测已满")
            if row is None:
                c.execute(insert(trials).values(user_id=uid, puzzle_id=pid, digest=digest, qa=[]))
            if action == "fair" or (action == "ask" and len(qa) >= p["per_player"]):
                raise ValueError("请先提交完整推断")
            if step is not None and len(qa) != step:
                raise ValueError("盲测进度已变化")
            if answer:
                qa = [*qa, answer]
                c.execute(update(trials).where(mine).values(qa=qa))
            if solved is not None:
                result = int(solved)
                c.execute(update(trials).where(mine).values(solved=result))
                c.execute(insert(puzzle_reveals).values(user_id=uid, puzzle_id=pid, first_round_id="trial"))
        elif row["fair"] is not None or action not in ("fair", "open"):
            raise ValueError("本次盲测已交答")
        elif action == "fair":
            if type(fair) is not bool:
                raise ValueError("请独立评价线索")
            c.execute(update(trials).where(mine).values(fair=int(fair)))
            finished = _finished_trials(c, pid, digest)
            if len(finished) == 2 and all(t["fair"] is not None for t in finished):
                passed = all(t["fair"] for t in finished) and any(t["solved"] for t in finished)
                review = dict(approved=passed, trial="两人独立盲测", solved=sum(t["solved"] for t in finished),
                              fair=sum(t["fair"] for t in finished), at=time.time())
                c.execute(update(puzzle_versions).where(key).values(human_review=review))
                if passed:
                    c.execute(update(puzzles).where(puzzles.c.id == pid).values(status="active"))
        return dict(p), qa, result
