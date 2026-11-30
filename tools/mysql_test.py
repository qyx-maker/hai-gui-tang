"""在 MySQL 上跑一遍持久层全部功能（建表、用户、会话、房间、口令、用量、删除）。

先起一个 MySQL，例如：
    docker run -d --name hgt-mysql-test -p 3307:3306 \
      -e MYSQL_ROOT_PASSWORD=root-test-pass -e MYSQL_DATABASE=haiguitang \
      -e MYSQL_USER=hgt -e MYSQL_PASSWORD=hgt-test-pass mysql:8.0 \
      --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci

    python3 tools/mysql_test.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT = "mysql+pymysql://hgt:hgt-test-pass@127.0.0.1:3307/haiguitang?charset=utf8mb4"
os.environ["HAIGUITANG_DATABASE_URL"] = os.environ.get("HAIGUITANG_MYSQL_URL") or DEFAULT

from sqlalchemy import delete  # noqa: E402

from server import puzzles, store  # noqa: E402


def main() -> int:
    dsn = store.initialize()
    print("✓ 连接：", dsn)

    # 重复跑时先清表（puzzles 保留，验证"表非空就不重复导入"）
    with store.engine().begin() as c:
        for t in (store.audit_log, store.usage_log, store.sessions, store.rooms, store.puzzle_reveals, store.users):
            c.execute(delete(t))

    n = store.seed_puzzles(puzzles.PUZZLES)
    print(f"✓ 题库导入 {n} 碗（已有则跳过）")
    listed = store.list_puzzles()
    assert len(listed) == len(puzzles.PUZZLES), len(listed)
    assert isinstance(listed[0]["surface"], list), "JSON 列应反序列化为 list"
    print(f"✓ 题库读回正常，surface 是 {type(listed[0]['surface']).__name__}，facts 是 {type(listed[0]['facts']).__name__}")

    uid = store.create_user("mysqltest", "mysql-test-pass", "player", "active")
    print("✓ 建用户 id =", uid)

    row = store.get_user_by_name("mysqltest")
    assert row["username"] == "mysqltest"
    assert store.verify("mysql-test-pass", row["pass_hash"], row["pass_salt"])
    assert not store.verify("wrong", row["pass_hash"], row["pass_salt"])
    print("✓ 密码哈希与校验正常")

    tok = store.create_session(uid)
    s = store.session_user(tok)
    assert s and s["id"] == uid and s["role"] == "player", s
    print("✓ 会话正常")

    room = store.create_room("测试房", uid, "roompass", "active")
    print("✓ 建房：", room["code"])
    r = store.get_room(room["code"])
    assert r["host_name"] == "mysqltest", r
    assert store.check_room_password(r, "roompass")
    assert not store.check_room_password(r, "wrong")
    print("✓ 房间口令校验正常")

    store.log_usage(uid, "mysqltest", room["code"], "ask", "对面那间有人住吗", "是", 1200, 70)
    store.log_usage(uid, "mysqltest", room["code"], "guess", "有人住在里面", "没中", 900, 40)
    summ = store.usage_summary()
    assert summ[uid]["calls"] == 2 and summ[uid]["tokens"] == 2210, summ
    print(f"✓ 用量汇总正确：{summ[uid]}")
    assert len(store.recent_usage(uid, 5)) == 2
    print("✓ 用量明细正常")

    store.audit(uid, "test", "hello")
    assert any(a["action"] == "test" for a in store.recent_audit(20))
    print("✓ 审计正常")

    store.set_user_status(uid, "banned", uid)
    assert store.get_user(uid)["status"] == "banned"
    print("✓ 状态变更正常")

    assert store.first_puzzle_reveal(uid, "seven_minutes") is None
    store.record_puzzle_reveals("seven_minutes", [uid, uid], "first-round")
    store.record_puzzle_reveals("seven_minutes", [uid], "second-round")
    store.drop_sessions_for_user(uid)
    assert store.first_puzzle_reveal(uid, "seven_minutes") == "first-round"
    print("✓ 汤底查看记录只保留首次来源")

    store.delete_user(uid)
    assert store.get_user(uid) is None
    assert store.first_puzzle_reveal(uid, "seven_minutes") is None
    assert store.get_room(room["code"]) is None, "删用户应连带删掉他建的房间"
    print("✓ 删除账号连带房间")

    print("\nMySQL 持久层全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
