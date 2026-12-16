"""自检脚本。

python3 smoke.py        只测逻辑，不花 token
python3 smoke.py --llm  额外真调一次主持人（验证接口与 JSON 约束）
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

# 自检不许往真实数据库写东西
_TMPDB = Path(tempfile.gettempdir()) / f"hgt_smoke_{os.getpid()}.db"
os.environ["HAIGUITANG_DB"] = str(_TMPDB)

from server import host, puzzles, store  # noqa: E402
from server.awards import award_events, validate_awards  # noqa: E402
from server.game import Room  # noqa: E402
from server.library import HALL_PUZZLES  # noqa: E402
from server.mechanism import MechanismRoom  # noqa: E402


def check_puzzles() -> None:
    assert puzzles.PUZZLES, "题库空了"
    ids = [p["id"] for p in puzzles.PUZZLES]
    assert len(ids) == len(set(ids)), "汤 id 重复"

    for p in puzzles.PUZZLES:
        assert len(p["surface"]) >= 3, f"{p['id']} 汤面太短"
        assert len(p["facts"]) >= 4, f"{p['id']} 关键事实太少"
        assert p.get("core"), f"{p['id']} 缺 core"
        assert p.get("truth"), f"{p['id']} 缺汤底"
        assert len(p.get("forbidden") or []) >= 3, f"{p['id']} 泄底禁词太少"
        assert len(p.get("openers") or []) >= 3, f"{p['id']} 方向板太少"
        assert p["per_player"] >= 3

        joined = "".join(p["surface"])
        for w in p["forbidden"]:
            assert w not in joined, f"{p['id']} 的汤面里出现了禁词「{w}」"

    types = {p["type"] for p in puzzles.PUZZLES}
    assert len(types) >= 4, f"类型太单一：{types}"
    print(f"✓ 题库 {len(puzzles.PUZZLES)} 碗，{len(types)} 种类型：{', '.join(sorted(types))}")


def check_sanitize() -> None:
    p = puzzles.get_puzzle("seven_minutes")
    dirty = {
        "answer": "是的",
        "score": 9,
        "comment": "你猜到了广告牌，很好",
        "coach": "往反射那层想",
        "new_facts": ["f2", "zzz"],
    }
    clean = host._sanitize(p, dirty)
    assert clean["answer"] == "是", clean
    assert clean["score"] == 3, clean
    assert clean["comment"] == "" , clean       # 含禁词被清空
    assert clean["coach"] == "", clean          # 含禁词被清空
    assert clean["new_facts"] == ["f2"], clean
    print("✓ 后处理：答案白名单 / 分数夹紧 / 泄底词过滤 正常")


async def check_hall() -> None:
    from server import draft_review
    from server.app import _await_soup_vote, _finish_soup_vote

    assert len(HALL_PUZZLES) == len({p["id"] for p in HALL_PUZZLES})
    for puzzle in HALL_PUZZLES:
        draft_review.check_draft(puzzle)
        assert puzzle["series"] in puzzles.BUILTIN_SERIES[1:]
        assert len(puzzles.completion_keys(puzzle)) == (3 if puzzle["difficulty"] == "深" else 2), puzzle["id"]
        assert all(word not in "".join(puzzle["surface"]) for word in puzzle["forbidden"])
    cards = [puzzles.public_card(p) for p in HALL_PUZZLES]
    assert {(p["tradition"], p["tone"]) for p in cards} == {
        (tradition, tone) for tradition in ("本格", "变格") for tone in ("清汤", "红汤", "黑汤")
    }
    assert all("truth" not in p and "facts" not in p for p in cards)
    assert store.seed_puzzles(HALL_PUZZLES) == len(HALL_PUZZLES)
    for seed in HALL_PUZZLES:
        if not seed["accepted"]:
            continue
        stored = store.get_puzzle(seed["id"])
        assert stored["per_player"] == seed["per_player"]
        if seed["difficulty"] == "深":
            assert len(stored["facts"]) >= 6
        assert stored["accepted"] == seed["accepted"] and stored["reject"] == seed["reject"]
        assert puzzles.completion_keys(stored) == set(seed["keystones"])
    store.set_puzzle_status("return_ticket", "hidden")
    assert store.seed_puzzles(HALL_PUZZLES) == 0
    assert store.get_puzzle("return_ticket")["status"] == "hidden"

    seed = puzzles.get_puzzle("seven_minutes")
    old_catalog = [dict(p, truth="旧版汤底") if p["id"] == "well_of_noon" else p for p in HALL_PUZZLES]
    assert store.seed_puzzles([seed, *old_catalog], refresh_existing=True) == 1
    original_hidden = store.get_puzzle("return_ticket")
    store.update_puzzle("well_of_noon", {"truth": "管理员改写的汤底"})
    refreshed = [dict(p, truth="修订版汤底") if p["id"] in {"return_ticket", "well_of_noon"} else p for p in HALL_PUZZLES]
    assert store.seed_puzzles(refreshed, refresh_existing=True) == 1
    hidden = store.get_puzzle("return_ticket")
    assert hidden["truth"] == "修订版汤底" and hidden["status"] == "hidden"
    assert hidden["created_at"] == original_hidden["created_at"]
    assert store.get_puzzle("well_of_noon")["truth"] == "管理员改写的汤底"
    assert store.seed_puzzles(refreshed, refresh_existing=True) == 0

    room = Room("hall-test")
    a, b = (room.join(uid, f"玩家{uid}") for uid in (401, 402))
    vote, created = room.cast_vote(a.id, "silent_meter")
    assert created and vote.public()["counts"] == {"silent_meter": 1}
    assert room.private_state(b.id)["voted_for"] is None
    assert not room.cast_vote(a.id, "jade_rubbing")[1]
    assert room.snapshot()["vote"]["counts"] == {"jade_rubbing": 1}
    vote.expires_at = 0
    await _await_soup_vote(room, vote)
    assert room.puzzle["id"] == "jade_rubbing"
    assert not _finish_soup_vote(room, vote)

    uid = store.create_user("教程玩家", "test-pass-123", status="active")
    practice = Room("tutorial-test", practice=True)
    player = practice.join(uid, "教程玩家")
    practice.start(player.id, "seven_minutes")
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4", "f5"]})):
        await practice.guess(player.id, "确认广告屏和反光")
    profile = store.player_profile(uid)
    assert practice.phase == "revealed" and profile["rounds"] == profile["rank_rounds"] == 0
    print("✓ 大厅题库增量导入、下架保留、投票可改、教程独立结算")


async def check_game_flow() -> None:
    calls = {"n": 0}

    async def fake_judge(puzzle, ctx, question):
        calls["n"] += 1
        # 第一问钉住 f1，后面不推进
        facts = ["f1"] if calls["n"] == 1 else []
        return {
            "answer": "是" if calls["n"] == 1 else "否",
            "split": "",
            "score": 3 if calls["n"] == 1 else 1,
            "comment": "" if calls["n"] == 1 else "问得太宽",
            "coach": "",
            "new_facts": facts,
            "repeat": False,
            "downgraded": False,
            "_usage": {"ptok": 120, "ctok": 30},
        }

    async def fake_guess(puzzle, text):
        return {"correct": False, "matched": []}

    fake_judge_saved = host.judge_answer
    fake_guess_saved = host.judge_guess
    host.judge_answer = fake_judge
    host.judge_guess = fake_guess
    try:
        await _flow_body()
    finally:
        host.judge_answer = fake_judge_saved
        host.judge_guess = fake_guess_saved


async def _flow_body() -> None:

    room = Room("test")
    room.settings["ruleset"] = "ranked"
    a = room.join(301, "甲")
    b = room.join(302, "乙")
    assert room.phase == "lobby"

    snap = room.start(a.id, "seven_minutes")
    assert snap["phase"] == "playing"
    assert snap["budget"] == 10, snap["budget"]      # 浅汤 5 问 × 2 人
    assert snap["asks_pending"] == 0

    # 甲问
    r = await room.ask(a.id, "对面那间有人住吗")
    assert r["item"]["a"] == "是"
    assert room.players[a.id].score == 4           # 3 分 + 1 条新事实
    assert "f1" in room.confirmed

    # 乙问
    await room.ask(b.id, "灯是有人开的吗")
    assert room.players[b.id].asks == 1

    # 未通过只发私密反馈，不改变已获得的分数
    await room.guess(b.id, "有人住在里面")
    assert room.players[b.id].score == 1
    assert "0/2" in room.private_state(b.id)["guess_feedback"]
    assert "有人住在里面" not in str(room.snapshot())

    # 买提示花 2 问
    used_before = room.asks_used
    room.hint(a.id)
    assert room.asks_used == used_before + 2
    assert room.snapshot()["board"]["openers_shown"] == [0]

    # 放弃只解锁自己的汤底，其他人仍能继续。
    spectator = room.join(350, "观众")
    room.watch(spectator.id)
    room.give_up(b.id)
    assert room.phase == "playing" and room.private_state(b.id)["reveal"]["truth"]
    assert room.private_state(a.id)["reveal"] is None
    room.give_up(a.id)
    final = room.snapshot()
    assert final["phase"] == "revealed"
    assert "reveal" not in final and room.private_state(spectator.id)["reveal"] is None
    assert final["ranking"][0]["rank"] == 1
    print(f"✓ 房间流程：提问 / 预算 / 评分 / 提示 / 揭底 / 排名 正常（{len(final['history'])} 条记录）")
    print("  最终排名：" + "，".join(f"{r['name']} {r['score']}分" for r in final["ranking"]))

    # 用量入库（主持人 mock 带了 _usage）
    from server import store as store_mod

    summ = store_mod.usage_summary()
    assert a.user_id in summ and summ[a.user_id]["calls"] >= 1, summ
    assert summ[a.user_id]["tokens"] > 0
    print(f"✓ 用量入库：甲 {summ[a.user_id]['calls']} 次 / {summ[a.user_id]['tokens']} tokens")


async def check_leaving() -> None:
    """退出 / 掉线 / 房主交棒 / 回大厅。"""

    # 场景 1：房主主动退出 → 座位移除，房主交给下一个人，房间继续
    r1 = Room("leave-1")
    a = r1.join(101, "甲")
    b = r1.join(102, "乙")
    c = r1.join(103, "丙")
    assert r1.host_id == a.id
    r1.start(a.id, "seven_minutes")
    assert r1.snapshot()["budget"] == 12, r1.snapshot()["budget"]   # 浅汤基准 8 + 2 × 2 人
    assert r1.snapshot()["cap"] == 5, r1.snapshot()["cap"]          # ceil(12 / 3) + 1
    r1.leave(a.id, hard=True)
    assert a.id not in r1.players
    assert r1.host_id == b.id
    assert r1.snapshot()["phase"] == "playing"
    print(f"✓ 房主主动退出：座位移除，房主交给 {r1.players[r1.host_id].name}，房间继续")

    # 场景 2：房主直接关浏览器（掉线）→ 必须交棒，否则全房卡死
    r2 = Room("leave-2")
    x = r2.join(201, "老房主")
    y = r2.join(202, "二手房主")
    r2.start(x.id, "seven_minutes")
    r2.leave(x.id, hard=False)
    assert x.id in r2.players and not r2.players[x.id].online
    assert r2.host_id == y.id
    print(f"✓ 房主掉线自动交棒给 {r2.players[r2.host_id].name}（房间不会卡死）")

    # 重连：座位恢复，但不抢回房主（避免来回跳）
    r2.join(x.user_id, "老房主")
    assert r2.players[x.id].online
    assert r2.host_id == y.id
    print("✓ 原房主重连：座位恢复，不抢回房主")

    # 结束本局回大厅
    r2.end_round(y.id)
    snap = r2.snapshot()
    assert snap["phase"] == "lobby" and snap["card"]["id"] == "seven_minutes" and snap["round_id"] is None
    assert all(p["score"] == 0 and p["asks"] == 0 for p in snap["players"])
    print("✓ 结束本局回大厅：轮次 / 分数 / 进度已重置，上一碗公开卡片仍可看")

    # 掉线超时的座位被回收
    r2.leave(x.id, hard=False)
    r2.players[x.id].offline_since = 0
    r2.gc_offline(ttl=1)
    assert x.id not in r2.players
    print("✓ 掉线超时（默认 180 秒）的座位被回收")

    # 旁观：退出本局但留在房间
    r3 = Room("leave-3")
    m = r3.join(301, "甲")
    n = r3.join(302, "乙")
    r3.start(m.id, "seven_minutes")
    r3.watch(n.id)
    assert r3.players[n.id].watching
    try:
        await r3.ask(n.id, "对面那间有人住吗")
        raise AssertionError("旁观的人不该能提问")
    except ValueError as e:
        assert "旁观" in str(e), e
    r3.unwatch(n.id)
    assert not r3.players[n.id].watching
    print("✓ 退出本局留房旁观：不能提问、随时能回来玩")

    # 非房主不能结束本局；最后一人退出后房间为空
    try:
        r2.end_round("nobody")
        raise AssertionError("非房主不该能结束本局")
    except ValueError:
        pass
    r2.leave(y.id, hard=True)
    assert not r2.players
    print("✓ 非房主不能结束本局；最后一人退出后房间为空（可回收）")


async def check_failure_paths() -> None:
    """主持人故障 / 限流：不能把系统问题伪装成玩家的错。"""
    from server import host as host_mod

    async def boom(puzzle, ctx, question):
        raise RuntimeError("simulated network failure")

    r = Room("fail-1")
    p = r.join(401, "甲")
    r.start(p.id, "seven_minutes")
    used = r.asks_used

    saved = host_mod.judge_answer
    host_mod.judge_answer = boom
    try:
        res = await r.ask(p.id, "对面那间有人住吗")
    finally:
        host_mod.judge_answer = saved

    assert res["item"] is None, res
    assert r.asks_used == used, f"故障不该计次：{r.asks_used} vs {used}"
    assert r.players[p.id].score == 0
    assert not r.pending_questions and "不计次" in r.private_state(p.id)["ask_error"]
    assert "不计次" not in str(r.snapshot())
    print("✓ 主持人故障：不计次、不扣分、明确提示（不再伪装成「无关」）")

    async def boom2(puzzle, text):
        raise RuntimeError("simulated")

    saved2 = host_mod.judge_guess
    host_mod.judge_guess = boom2
    try:
        p.last_guess_at = 0
        await r.guess(p.id, "有人住在里面")
    finally:
        host_mod.judge_guess = saved2
    assert r.players[p.id].score == 0, "猜底失败不该扣分"
    print("✓ 猜底服务故障：不扣分，私下提示")

    async def ok(puzzle, ctx, question):
        return {
            "answer": "否", "split": "", "score": 1, "comment": "",
            "coach": "", "new_facts": [], "repeat": False, "downgraded": False,
        }

    host_mod.judge_answer = ok
    try:
        p.last_ask_at = 0
        await r.ask(p.id, "第一问")
        try:
            await r.ask(p.id, "马上第二问")
            raise AssertionError("连点应该被限流")
        except ValueError as e:
            assert "慢一点" in str(e), e
    finally:
        host_mod.judge_answer = saved
    print("✓ 连点被限流（同一人 1 秒内不重复提交）")


async def check_parallel_questions() -> None:
    room = Room("parallel-questions")
    room.settings["ruleset"] = "ranked"
    a = room.join(601, "甲")
    b = room.join(602, "乙")
    room.start(a.id, "seven_minutes")
    room.budget = 3
    started = asyncio.Event()
    release = asyncio.Event()
    late_started = asyncio.Event()
    late_release = asyncio.Event()

    async def judge(puzzle, ctx, question):
        if question == "甲的慢问":
            started.set()
            await release.wait()
        elif question == "换汤前发出的问题":
            late_started.set()
            await late_release.wait()
        return {"answer": "是", "score": 3, "repeat": False, "new_facts": ["f2"],
                "split": "", "comment": "", "coach": ""}

    with patch.object(host, "judge_answer", judge):
        slow = asyncio.create_task(room.ask(a.id, "甲的慢问"))
        await asyncio.wait_for(started.wait(), 2)
        assert room.private_state(a.id)["pending_asks"] == 1
        assert room.private_state(b.id)["pending_asks"] == 0
        assert (await room.ask(b.id, "乙的快问"))["item"]["pid"] == b.id
        assert not slow.done() and room.asks_used == 1 and b.score == 4 and a.score == 0
        try:
            room.hint(b.id)
        except ValueError:
            pass
        else:
            raise AssertionError("提示占用了正在判定的问数")
        release.set()
        duplicate = (await slow)["item"]
        assert duplicate["repeat"] and duplicate["delta"] == 0
        assert "f2" in a.personal_facts and room.asks_used == 2

        a.last_ask_at = 0
        late = asyncio.create_task(room.ask(a.id, "换汤前发出的问题"))
        await asyncio.wait_for(late_started.wait(), 2)
        try:
            room.begin_question(b.id, "预算外的问题")
        except ValueError as error:
            assert "问数" in str(error)
        else:
            raise AssertionError("并发提问可以超出问数上限")
        room.end_round(a.id)
        room.start(a.id, "seven_minutes")
        late_release.set()
        assert (await late)["item"] is None
        assert room.asks_used == 0 and not room.pending_questions and "换汤前发出" not in str(room.snapshot())
    print("✓ 并行问答、独立计分、预算预留与换汤后丢弃旧回答")


async def check_discussion_assists() -> None:
    room = Room("discussion-assists")
    room.settings["ruleset"] = "ranked"
    a, b, c = [
        room.join(store.create_user(name, "test-pass-123", status="active"), name)
        for name in ("助攻甲", "助攻乙", "助攻丙")
    ]
    room.start(a.id, "seven_minutes")

    async def discussion(player, text):
        player.last_talk_at = 0
        await room.talk(player.id, text)
        return room.history[-1]["seq"]

    async def question(fact, refs=None, *, reply=None, answer="是", player=b):
        player.last_ask_at = 0
        response = {"answer": answer, "score": 3 if fact else 0, "repeat": False,
                    "new_facts": [fact] if fact else [], "split": "", "comment": "", "coach": ""}
        pending = room.begin_question(player.id, "测试提问", reply_to=reply, discussion_refs=refs)
        with patch.object(host, "judge_answer", AsyncMock(return_value=response)) as judge:
            item = await room.answer_question(pending)
        assert judge.await_count == 1
        assert judge.await_args.args[1]["discussion_refs"] == pending.progress.discussion_refs
        return item

    with patch.object(host, "judge_answer", AsyncMock()) as judge, patch.object(host, "judge_talk", AsyncMock()) as judge_talk:
        first = await discussion(a, "光源也许在别处！")
        copied = await discussion(c, "光源也许在别处")
        second = await discussion(a, "可能有固定播放时间")
        third = await discussion(c, "先核对亮灯的时间")
        self_ref = await discussion(b, "先问窗口")
        assert judge.await_count == judge_talk.await_count == 0
    assert room.asks_used == 0 and all(p.score == 0 for p in (a, b, c))

    independent = await question("f1")
    assert independent["delta"] == 4 and not independent["discussion_credits"]
    assert not (a.assist_score or b.assist_score or c.assist_score)

    invalid = await question(None, [first], answer="无关")
    assert invalid["a"] == "无关" and not invalid["discussion_credits"]
    assert not a.assist_score

    single = await question("f2", [copied, copied], reply=first)
    assert [ref["seq"] for ref in single["discussion_refs"]] == [first]
    assert single["discussion_credits"] == [{"pid": a.id, "seq": first, "name": a.name}]
    assert single["delta"] == 4 and a.score == a.assist_score == 1 and c.score == 0

    shared = await question("f3", [second, third, self_ref])
    assert {credit["pid"] for credit in shared["discussion_credits"]} == {a.id, c.id}
    assert shared["delta"] == 4 and (a.assist_score, b.assist_score, c.assist_score) == (2, 0, 1)

    repeated_reference = await question("f4", [first], player=c)
    assert repeated_reference["new_facts"] == ["f4"] and not repeated_reference["discussion_credits"]
    unused = await discussion(c, "看这个周期是不是巧合")
    repeated_fact = await question("f3", [unused], player=a)
    assert not repeated_fact["new_facts"] and not repeated_fact["discussion_credits"]

    capped = await discussion(a, "也许光源按固定周期切换")
    beyond_cap = await question("f6", [capped, unused])
    assert [credit["pid"] for credit in beyond_cap["discussion_credits"]] == [c.id]
    assert a.assist_score == c.assist_score == 2

    for bad_refs in ([True], [single["seq"]], [room.seq + 1], [first, second, third, self_ref]):
        try:
            room.begin_question(a.id, "无效引用", discussion_refs=bad_refs)
        except ValueError:
            pass
        else:
            raise AssertionError("接受了无效的讨论引用")

    room._settle(ranked=True)
    assert room.round_results[a.id]["breakdown"]["talk"] == 2
    assert room.round_results[b.id]["breakdown"]["talk"] == 0
    assert room.round_results[c.id]["breakdown"]["talk"] == 2
    assert a.talk_score == b.talk_score == c.talk_score == 0

    room.end_round(a.id)
    room.start(a.id, "seven_minutes")
    assert not room.credited_discussions and all(p.assist_score == 0 for p in (a, b, c))
    private_ref = await discussion(a, "先判断光像会不会随着表面移动")
    verdict = {"answer": "是", "score": 3, "repeat": False, "new_facts": ["f4", "f5"],
               "split": "", "comment": "", "coach": ""}
    pending = room.begin_question(b.id, "不能出现在房间里的通关提问", discussion_refs=[private_ref])
    with patch.object(host, "judge_answer", AsyncMock(return_value=verdict)):
        assert await room.answer_question(pending) is None
    assert b.solved and a.assist_score == 1 and room.private_state(a.id)["reveal"] is None
    assert "不能出现在房间里的通关提问" not in str(room.snapshot())
    assert not any(item.get("discussion_credits") for item in room.snapshot()["history"])

    late_ref = await discussion(a, "也核对是不是来自另一侧")
    duplicate_private_fact = await question("f5", [late_ref], player=c)
    assert not duplicate_private_fact["discussion_credits"] and a.assist_score == 1
    print("✓ 讨论归因覆盖独立提问、原作者、多方助攻、无效提问、重复引用、重复事实和排位上限")


async def check_pranks() -> None:
    room = Room("pranks")
    room.settings["ruleset"] = "ranked"
    a, b, c = [
        room.join(store.create_user(name, "test-pass-123", status="active"), name)
        for name in ("捣蛋甲", "捣蛋乙", "捣蛋丙")
    ]
    room.start(a.id, "two_of_everything")
    assert not room.pranks_enabled and room.private_state(b.id)["pranks"] is None
    room.set_pranks_enabled(True)
    unlock_at = 0.0
    for hits, spent in enumerate((1, 3, 6), 1):
        flight = room.throw_prank(a.id, b.id, power=100 if hits % 2 else 0)
        assert room.asks_used == spent and room.asks_available_for(a) == 8 - spent
        assert room.asks_available_for(b) == 8
        assert flight.duration == (2.4 if hits % 2 else 3.4)
        assert room.land_prank(flight) is None
        assert room.private_state(b.id)["pranks"]["splats"] == hits - 1
        if hits == 1:
            assert room.reflect_prank(b.id, flight.id) == "early"
        with patch("server.game.time.monotonic", return_value=flight.deadline):
            assert room.land_prank(flight)["action"] == "hit"
            assert room.land_prank(flight) is None
        assert room.private_state(b.id)["pranks"]["splats"] == hits
        if hits == 1:
            unlock_at = b.prank_unlock_at
        assert b.prank_unlock_at == unlock_at, "重复命中不能延长恢复时间"
        assert room.private_state(c.id)["pranks"]["splats"] == 0
    try:
        room.begin_question(b.id, "输入框被遮挡时的提问")
    except ValueError as exc:
        assert "清洗" in str(exc)
    else:
        raise AssertionError("被击中的玩家不能绕过界面发送文字")
    assert room.private_state(a.id)["pranks"]["throw_cost"] is None
    with patch.object(store, "record_prank_hit", wraps=store.record_prank_hit) as record:
        try:
            room.throw_prank(a.id, b.id)
        except ValueError as exc:
            assert "最多" in str(exc)
        else:
            raise AssertionError("应禁止第四次投掷")
        assert not record.called
    room.wash_prank(b.id)
    assert room.asks_used == 9 and room.asks_available_for(b) == 5
    assert room.private_state(b.id)["pranks"]["splats"] == 0
    assert store.player_profile(b.user_id)["prank_hits"] == 3
    assert all(p.score == p.asks == 0 for p in (a, b, c))
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4", "f5"]})):
        await room.guess(b.id, "命中两个通关点")
    assert b.solved and b.score == 10, f"玩笑费用不能降低效率分（实际 {b.score}）"
    flight = room.throw_prank(c.id, a.id, power=100)
    assert flight.public()["duration_ms"] == 2400
    assert 800 <= flight.public()["window_ms"] <= 1200
    assert flight.public()["opens_ms"] >= 900 and flight.deadline - flight.closes_at >= 0.21
    assert room.private_state(a.id)["pranks"]["splats"] == 0
    with patch("server.game.time.monotonic", return_value=(flight.opens_at + flight.closes_at) / 2):
        assert room.reflect_prank(a.id, flight.id) == "reflected"
        assert flight.public()["thrower_id"] == c.id
        assert flight.public()["opens_ms"] <= flight.public()["reflected_ms"]
    with patch("server.game.time.monotonic", return_value=flight.deadline):
        hit = room.land_prank(flight)
    assert hit["action"] == "reflect" and hit["target_id"] == c.id
    assert room.private_state(c.id)["pranks"]["splats"] == 1
    assert store.player_profile(a.user_id)["prank_hits"] == 0
    assert store.player_profile(c.user_id)["prank_hits"] == 1
    try:
        room.slap_table(a.id, "unknown")
    except ValueError as exc:
        assert "拍桌短语" in str(exc)
    else:
        raise AssertionError("拍桌应只接受快捷短语")
    assert room.slap_table(a.id, "speak")["phrase"] == "大家静静，我要发言了"
    with patch("server.game.time.monotonic", return_value=time.monotonic() + 1):
        try:
            room.slap_table(a.id)
        except ValueError as exc:
            assert "还在晃" in str(exc)
        else:
            raise AssertionError("拍桌应限制连点")
    assert room.asks_used == 10
    pending = room.throw_prank(c.id, a.id)
    room.set_pranks_enabled(False)
    assert room.private_state(a.id)["pranks"] is None
    room.set_pranks_enabled(True)
    assert room.private_state(a.id)["pranks"]["splats"] == 0
    with patch("server.game.time.monotonic", return_value=pending.deadline):
        assert room.land_prank(pending) is None
    room.end_round(a.id)
    room.start(a.id, "two_of_everything")
    assert room.private_state(a.id)["pranks"]["throw_cost"] == 1
    assert not room.private_state(a.id)["pranks"]["shell_used"]
    assert store.player_profile(b.user_id)["prank_hits"] == 3
    with patch("server.game.random.uniform", side_effect=lambda low, high: low):
        first = room.throw_prank(a.id, b.id)
    with patch("server.game.random.uniform", side_effect=lambda low, high: high):
        second = room.throw_prank(b.id, a.id)
    assert len(room.snapshot()["prank_flights"]) == 2
    assert first.public()["window_ms"] != second.public()["window_ms"]
    assert first.public()["opens_ms"] != second.public()["opens_ms"]
    try:
        room.throw_prank(c.id, b.id)
    except ValueError as exc:
        assert "已有一颗" in str(exc) and c.prank_asks == 0
    else:
        raise AssertionError("同一玩家不应同时被多次瞄准")
    with patch("server.game.time.monotonic", return_value=second.closes_at):
        assert room.reflect_prank(a.id, second.id) == "late"
    with patch("server.game.time.monotonic", return_value=first.deadline):
        assert room.land_prank(first)
    assert b.prank_unlock_at - first.deadline == 60.0
    used = room.asks_used
    with patch("server.game.time.monotonic", return_value=b.prank_unlock_at - 0.01):
        assert not room.expire_prank_input(b, b.prank_unlock_at)
        assert room.private_state(b.id)["pranks"]["splats"] == 1
    with patch("server.game.time.monotonic", return_value=b.prank_unlock_at):
        assert room.expire_prank_input(b, b.prank_unlock_at)
        assert room.private_state(b.id)["pranks"]["splats"] == 0
    assert room.asks_used == used
    print("✓ 蓄力飞行、缩壳判定、拍桌冷却、投掷和清洗费用、独立计分与累计次数")


async def check_llm() -> None:
    from server import config

    info = config.status()
    print(f"· 模型 {info['model']} @ {info['base_url']} （key 来源：{info['key_source']}）")
    if not info["llm_ready"]:
        print("✗ 没有 API key，跳过真实调用")
        return

    hc = await host.healthcheck()
    print("✓ 连通性：", hc)

    p = puzzles.get_puzzle("seven_minutes")
    ctx = {"confirmed_facts": [], "recent": [], "asks_used": 0, "budget": 10, "asker": "测试"}
    r = await host.judge_answer(p, ctx, "对面那间屋子是空的吗？")
    print("✓ 主持判定：", r)
    assert r["answer"] in ("是", "否", "无关", "一半对")

    r2 = await host.judge_answer(p, ctx, "为什么那盏灯每天晚上都亮？")
    print("✓ 开放问句处理：", r2)

    g = await host.judge_guess(p, "对面是空房，灯其实是街对面广告屏映在玻璃上的反光")
    print("✓ 猜底判定：", g)
    assert g["correct"] and set(g["matched"]) == puzzles.completion_keys(p)
    partial = await host.judge_guess(p, "光不是从空着的房间里发出来的")
    assert not partial["correct"], partial
    jade = store.get_puzzle("jade_rubbing")
    jade_guess = await host.judge_guess(jade, "那张纸是从原玉佩上压出来的印，透过纸从背后看所以左右反了。")
    assert jade_guess["correct"], jade_guess
    print("✓ 正式题《双鱼印》可用同义答案命中两个必解点")

    analysis = await host.analyze_puzzle(
        "", "", inspiration="空屋每天亮灯七分钟。其实是街对面广告屏的光映在窗上，广告每轮播七分钟。",
        direction="走物理机制，汤面保留空屋和七分钟，隐去光源。",
    )
    assert analysis["ready"], "明确的混合草稿应直接生成出题稿"
    draft = analysis["draft"]
    assert all(draft[key] for key in ("surface", "truth", "twist", "hidden_info"))
    assert "广告屏" not in "".join(draft["surface"]), "汤面提前揭示了光源"
    print("✓ 混合草稿：生成汤面、汤底、反转和隐藏信息，汤面隐去光源")


async def check_private_completion() -> None:
    names = ("甲解谜", "乙解谜", "丙解谜", "丁解谜")
    room = Room("completion")
    room.settings["ruleset"] = "ranked"
    a, b, c, d = [room.join(store.create_user(name, "test-pass-123", status="active"), name) for name in names]
    room.start(a.id, "seven_minutes")
    assert room.private_state(a.id)["can_conclude"]
    assert room.private_state(a.id)["reveal"] is None
    def answer(fact, repeat=False):
        return {"answer": "是", "score": 3, "repeat": repeat, "new_facts": [fact], "split": "", "comment": "", "coach": ""}

    with patch.object(host, "judge_answer", AsyncMock(side_effect=[answer("f4"), answer("f5"), answer("f5", True)])):
        await room.ask(a.id, "第一条公开线索")
        await room.ask(b.id, "第二条公开线索")
        assert not any(p.solved for p in (a, b)) and room.phase == "playing"
        a.last_ask_at = 0
        await room.ask(a.id, "通关原句只给主持人")
    assert a.solved and room.phase == "playing"
    assert "reveal" not in room.snapshot() and "通关原句" not in str(room.snapshot())
    assert room.private_state(a.id)["reveal"]["truth"] == room.puzzle["truth"]
    assert room.private_state(b.id)["reveal"] is None
    for action in (room.talk(a.id, "发言"), room.guess(a.id, "继续答"), room.judge_talk(a.id, "再引导")):
        try:
            await action
        except ValueError as err:
            assert "已通关" in str(err)
        else:
            raise AssertionError("已通关座位仍能参与")
    room.leave(a.id, hard=True)
    assert room.join(a.user_id, a.name).solved

    room.propose_group_answer(b.id, "共同答案的私密内容", [c.id])
    proposal = room.private_state(c.id)["group_answer"]
    assert proposal["text"] == "共同答案的私密内容"
    assert room.private_state(d.id)["group_answer"] is None
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4", "f5"]})) as judge:
        try:
            await room.reply_group_answer(d.id, proposal["id"], True)
        except ValueError:
            pass
        assert judge.await_count == 0
        await room.reply_group_answer(c.id, proposal["id"], True)
        assert judge.await_count == 1 and b.solved and c.solved and not d.solved
        assert room.phase == "playing" and "共同答案的私密内容" not in str(room.snapshot())
        assert all("共同答案的私密内容" not in str(row) for row in store.recent_usage(b.user_id))
        await room.guess(d.id, "最后一位的私密答案")
    assert room.phase == "revealed" and "最后一位的私密答案" not in str(room.snapshot())
    assert all(store.player_profile(p.user_id)["rank_rounds"] == 1 for p in (a, b, c, d))
    result = room.private_state(a.id)["round_result"]
    assert result["status"] == "ranked" and result["total"] == sum(result["breakdown"].values())
    assert "round_result" not in room.snapshot()
    room.end_round(b.id)
    assert room.private_state(a.id)["round_result"] == result
    assert store.player_profile(a.user_id)["rank_rounds"] == 1
    assert store.player_profile(a.user_id)["rank"]["name"] == "定段中"
    replay = Room("completion-replay")
    replay.settings["ruleset"] = "ranked"
    again = replay.join(a.user_id, a.name)
    replay.start(again.id, "seven_minutes")
    assert replay.private_state(again.id)["replay"] and replay.private_state(again.id)["reveal"] is None
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4", "f5"]})):
        await replay.guess(again.id, "答对已看过的汤")
    assert again.solved and store.player_profile(a.user_id)["rank_rounds"] == 1
    assert replay.private_state(again.id)["round_result"]["status"] == "replay"
    assert store.player_profile(a.user_id)["rounds"] == 1
    print("✓ 个人与组队通关、汤底私发、旁观禁言、结算及跨房复玩防刷")


async def check_give_up() -> None:
    uid = store.create_user("主动结束", "test-pass-123", status="active")
    room = Room("give-up")
    room.settings["ruleset"] = "ranked"
    player = room.join(uid, "主动结束")
    room.start(player.id, "seven_minutes")
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4"]})):
        await room.guess(player.id, "只猜中一半")
    assert room.private_state(player.id)["can_give_up"]
    room.give_up(player.id)
    assert room.phase == "revealed" and player.gave_up and not player.solved
    assert room.private_state(player.id)["reveal"]
    assert store.player_profile(uid)["rounds"] == store.player_profile(uid)["rank_rounds"] == 1
    assert room.private_state(player.id)["round_result"]["breakdown"]["completion"] == 0
    room.leave(player.id, hard=True)
    assert room.join(uid, player.name).gave_up and room.private_state(player.id)["reveal"]
    room.start(player.id, "seven_minutes")
    assert room.private_state(player.id)["replay"] and room.private_state(player.id)["reveal"] is None
    print("✓ 主动结束保留已经获得的贡献、无通关奖励、同局重连可恢复汤底")


def check_import_analysis() -> None:
    surface = "他每晚看到对面的空屋亮灯七分钟。"
    truth = "街对面的广告屏正好会映在空屋窗上，每轮七分钟。"
    result = host._normalize_analysis({"ready": True, "draft": {
        "facts": [{"id": "f1", "text": "广告屏反光"}], "keystones": ["f1"],
        "surface": "擅自改写的汤面", "truth": "擅自改写的汤底", "forbidden": ["空屋", "广告屏"],
    }}, "", None, original=(surface, truth))["draft"]
    assert result["surface"] == [surface] and result["truth"] == truth
    assert result["keystones"] == ["f1"] and result["forbidden"] == ["广告屏"]
    print("✓ 完整导入只提取判定资料，保留原汤面、汤底")


def check_awards() -> None:
    a = store.create_user("奖项测试甲", "test-pass-123", status="active")
    b = store.create_user("奖项测试乙", "test-pass-123", status="active")
    history = [
        {"seq": 1, "kind": "talk", "text": "闲聊"},
        {"seq": 2, "kind": "answer", "pid": f"u{a}", "name": "甲", "q": "无关问题", "a": "无关", "score": 0},
        {"seq": 3, "kind": "answer", "pid": f"u{a}", "name": "甲", "q": "值得核对", "a": "否", "score": 3},
        {"seq": 4, "kind": "score", "pid": f"u{a}", "name": "甲", "evaluated_text": "连接线索", "evaluated_score": 2},
        {"seq": 5, "kind": "prank", "pid": f"u{b}", "name": "乙", "action": "reflect", "text": "反弹命中"},
        {"seq": 6, "kind": "mechanism_line", "evidence_id": "letter",
         "finder_pid": f"u{b}", "finder_name": "乙", "text": "公开信件"},
    ]
    events = award_events(history)
    assert [event["seq"] for event in events] == [3, 4, 5]
    assert validate_awards(events, []) == []
    assert validate_awards(events, [{"category": "assist", "seq": 1, "reason": "无效证据"}]) == []
    nominees = {"absurd": 3, "breakthrough": 3, "negative": 3, "assist": 4, "prediction": 4, "shell": 5}
    assert validate_awards(events, [{"category": "evidence", "seq": 6, "reason": "未用于通关"}]) == []
    nominees["evidence"] = 6
    awards = validate_awards(award_events(history, relevant_evidence={"letter"}), [
        {"category": category, "seq": seq, "reason": "公开记录支持"} for category, seq in nominees.items()
    ])
    assert {award["category"] for award in awards} == set(nominees)
    assert [award["user_id"] for award in awards].count(a) == 5
    store.save_round_awards("award-smoke-test", "测试汤", awards)
    assert len(store.player_profile(a)["awards"]) == 5
    assert {award["name"] for award in store.player_profile(b)["awards"]} == {"龟壳名场面", "关键取证奖"}
    print("✓ 颁奖证据排除闲聊，支持空结果或评选多个有据奖项，同一玩家多奖和个人主页持久化")


async def check_guided_route() -> None:
    from server.game import GuidedRoom
    from server.library import GUIDED_ROUTE

    room = GuidedRoom("guided-smoke")
    a = room.join(store.create_user("路线甲", "test-pass-123", status="active"), "路线甲")
    b = room.join(store.create_user("路线乙", "test-pass-123", status="active"), "路线乙")
    ids = [puzzle_id for puzzle_id, _ in GUIDED_ROUTE]
    assert [store.get_puzzle(pid)["difficulty"] for pid in ids] == ["浅", "中", "深"]
    for step, (puzzle_id, opening) in enumerate(GUIDED_ROUTE, 1):
        round_id = room.round_id
        try:
            room.advance(b.id, round_id)
        except ValueError:
            pass
        else:
            raise AssertionError("普通成员不能推进")
        room.advance(a.id, round_id)
        assert room.snapshot()["guided"] == {"step": step, "total": len(ids), "opening": opening}
        assert room.puzzle["id"] == puzzle_id and room.private_state(b.id)["reveal"] is None
        room.hint(b.id, 0)
        assert room.asks_used == 0 and room.hint_used == [0]
        if step == 1:
            with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f1", "f2"]})):
                await room.guess(a.id, room.puzzle["core"])
            assert a.solved and b.solved
        else:
            room.show_solution(a.id, room.round_id)
        assert room.phase == "revealed" and room.private_state(b.id)["reveal"]
    try:
        room.advance(a.id, room.round_id)
    except ValueError:
        pass
    else:
        raise AssertionError("新人路线不能越过最后一碗")
    assert all(store.player_profile(p.user_id)["rank_rounds"] == 0 for p in (a, b))
    recommendation = room.snapshot()["guided"]["recommendation"]
    assert recommendation["seen"] == 0 and recommendation["id"] not in ids
    assert store.get_puzzle(recommendation["id"])["difficulty"] == "中"
    assert room.snapshot()["guided"]["recommendation"] == recommendation
    room.enter_classic(a.id, room.round_id, recommendation["id"])
    assert "guided" not in room.snapshot() and room.hint_cost == store.get_hint_cost()
    with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f1", "f2"]})):
        await room.guess(a.id, room.puzzle["core"])
    assert a.solved and not b.finished and room.phase == "playing"
    print("✓ 新人路线三碗顺序、免费方向、全桌揭底，推荐未看过的中汤并转为普通对局")


async def check_ambience_cue() -> None:
    room = Room("ambience-smoke")
    player = room.join(store.create_user("氛围测试", "test-pass-123", status="active"), "氛围测试")
    room.start(player.id, "slow_reflection")
    assert room.snapshot()["ambience"] == "glass" and not room.snapshot()["ambience_cue"]
    for fact_id, expected in (("f3", False), ("f5", True)):
        player.last_ask_at = 0
        answer = {"answer": "是", "split": "", "new_facts": [fact_id], "score": 3, "repeat": False,
                  "comment": "", "coach": ""}
        with patch.object(host, "judge_answer", AsyncMock(return_value=answer)):
            await room.ask(player.id, f"检查 {fact_id}")
        assert room.snapshot()["ambience_cue"] is expected
    room.end_round(player.id)
    assert room.snapshot()["ambience"] is None and not room.snapshot()["ambience_cue"]
    print("✓ 恐怖汤氛围仅由指定公开事实触发，结束时清理")


def check_rank_placement() -> None:
    from server.ranks import contribution_score

    uid = store.create_user("旧战绩", "test-pass-123", status="active")
    store.record_round(uid, 36)
    assert store.player_profile(uid)["rank_rounds"] == 0
    assert contribution_score(2, 2, 50, 10, 9) == 20
    for _ in range(4):
        store.record_round(uid, 6, rank_score=9)
    assert store.player_profile(uid)["rank"]["remaining_rounds"] == 1
    settlement = store.record_round(uid, 6, rank_score=9)["rank"]
    profile = store.player_profile(uid)
    assert profile["rounds"] == 6 and profile["best"] == 36
    assert profile["rank_rounds"] == 5 and profile["rank_avg"] == 9 and profile["rank"]["name"] == "苏卡达"
    assert settlement == {"before": "定段中", "current": profile["rank"], "avg": 9}
    print("✓ 旧战绩保留，五局贡献定段，单局贡献最高 20 分")


async def check_mechanism_room() -> None:
    room = MechanismRoom("mechanism-test")
    a = room.join(601, "甲")
    b = room.join(602, "乙")
    room.begin_scene(a.id)
    assert room.snapshot()["mechanism"]["reveal"] == ""
    room.move_role(a.id, "plate1")
    room.move_role(b.id, "plate2")
    first = room.begin_turn(a.id, "外婆发车前到了吗？")
    second = room.begin_turn(b.id, "外婆发车前到了吗？")
    room.move_role(a.id, "plate3")
    reply = {"kind": "claim", "key": "arrival", "negated": False, "variant": 0}
    with patch.object(host, "mechanism_intent", new=AsyncMock(return_value=reply)):
        await asyncio.gather(room.answer_turn(first), room.answer_turn(second))
    lines = {item["to"]: item["text"] for item in room.history if "to" in item}
    assert lines[a.id] == "「不是。」" and "没出声" in lines[b.id]
    assert room.begin_turn(b.id, "申请更正", submit=True) is None
    room.inspect(b.id, "receipt")
    room.last_request.clear()
    final = room.begin_turn(a.id, "符合时间线和证词的更正申请", submit=True)
    with patch.object(host, "mechanism_solution", new=AsyncMock(return_value={"timeline": True, "roles": True})):
        await room.answer_turn(final)
    assert room.snapshot()["mechanism"]["outcome"] == "solved"
    first_scene = room.snapshot()
    truth = first_scene["mechanism"]["reveal"]
    assert truth
    assert (a.score, b.score, room.asks_used) == (0, 0, 0)
    room.reset_scene(a.id)
    assert not room.snapshot()["mechanism"]["holders"] and not room.history

    room.begin_scene(a.id, "low_tide")
    assert not room.snapshot()["mechanism"]["roles"]
    previous = room.snapshot()["previous_round"]
    assert previous["round_id"] == first_scene["round_id"] and truth not in str(previous)
    assert room.private_state(b.id)["previous_round"]["reveal"]["truth"] == truth
    newcomer = room.join(603, "丙")
    assert room.private_state(newcomer.id)["previous_round"] is None
    room.inspect(a.id, "present")
    assert "present" not in room.evidence
    room.inspect(a.id, "logbook")
    room.inspect(b.id, "sketch")
    room.inspect(b.id, "token")
    before = room.begin_turn(a.id, "她把信送到了吗？")
    room.share_evidence(a.id, "logbook")
    room.share_evidence(b.id, "sketch")
    room.share_evidence(b.id, "token")
    room.inspect(b.id, "present")
    after = room.begin_turn(b.id, "她把信送到了吗？")
    verdict = {"kind": "claim", "key": "sent", "negated": False, "variant": 0}
    with patch.object(host, "mechanism_intent", new=AsyncMock(return_value=verdict)):
        await asyncio.gather(room.answer_turn(before), room.answer_turn(after))
    assert [item["text"] for item in room.history if item.get("name") == "守灯人"][-2:] == ["「不是。」", "「是。」"]
    room.submit_timeline(a.id, ["signal", "letter", "departure"])
    assert room.snapshot()["mechanism"]["outcome"] == "solved"
    print("✓ 机制房可切换场景，持牌答复和无牌动作均能独立通关")


async def check_answer_review() -> None:
    room = Room("review-test")
    a, b = (room.join(store.create_user(name, "test-pass-123", status="active"), name) for name in ("复核甲", "复核乙"))
    room.start(a.id, "two_of_everything")
    reply = {"answer": "是", "split": "", "new_facts": ["f1"], "score": 3, "repeat": False, "comment": "", "coach": ""}
    with patch.object(host, "judge_answer", AsyncMock(return_value=reply)):
        first = (await room.ask(a.id, "首先问的这条"))["item"]
        second = (await room.ask(b.id, "另一条独立的问题"))["item"]
    budget_and_scores = (room.asks_used, a.score, b.score)
    room.begin_review(b.id, first["seq"])
    amended = dict(reply, answer="否", new_facts=[])
    with patch.object(host, "judge_answer", AsyncMock(return_value=amended)):
        await room.review_answer(first, b.id, room.round_id)
    assert first["a"] == "否" and first["review"] == "corrected"
    assert room.confirmed == {"f1"} and second["new_facts"] == ["f1"]
    assert not a.personal_facts and b.personal_facts == {"f1"}
    assert (room.asks_used, a.score, b.score) == budget_and_scores
    assert store.puzzle_seen_counts([a.user_id], [room.puzzle["id"]]) == {}
    store.record_puzzle_reveals(room.puzzle["id"], [a.user_id], room.round_id)
    assert store.puzzle_seen_counts([a.user_id, b.user_id], [room.puzzle["id"]]) == {room.puzzle["id"]: 1}
    print("✓ 复核保留独立线索、已结算分数和问数，续局按已看人数统计")


async def main() -> None:
    store.initialize()
    store.seed_puzzles(puzzles.PUZZLES)
    check_puzzles()
    check_sanitize()
    await check_hall()
    await check_game_flow()
    await check_leaving()
    await check_failure_paths()
    await check_parallel_questions()
    await check_discussion_assists()
    await check_pranks()
    await check_private_completion()
    await check_give_up()
    check_import_analysis()
    check_rank_placement()
    check_awards()
    await check_guided_route()
    await check_ambience_cue()
    await check_mechanism_room()
    await check_answer_review()
    if "--llm" in sys.argv:
        print("--- 真实调用主持人 ---")
        await check_llm()
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(_TMPDB) + suffix)
        if p.exists():
            p.unlink()
    print("\n全部通过。")


if __name__ == "__main__":
    asyncio.run(main())
