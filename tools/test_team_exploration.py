"""Team exploration and legacy accounting on an isolated SQLite database."""
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy import select, update

from server import host, puzzles, store
from server.awards import validate_awards
from server.game import Room


class TeamExplorationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DATABASE_URL", f"sqlite:///{folder}/test.sqlite3"))
        self.enterContext(patch.object(store, "_engine", None))
        store.initialize()
        self.addCleanup(lambda: store._engine.dispose())
        store.seed_puzzles(puzzles.PUZZLES)
        self.user = store.create_user("explorer-a", "test-pass-123", status="active")
        self.room = Room("exploration-test")
        self.a = self.room.join(self.user, "甲")

    def start(self):
        state = self.room.start(self.a.id, "seven_minutes")
        self.assertEqual(state["settings"]["ruleset"], "explore")
        self.assertEqual(state["ranking"], [])
        return state["round_id"]

    async def question(self, person, text, *facts, verdict="是", score=3, reply=None):
        person.last_ask_at = 0
        result = {"answer": verdict, "new_facts": list(facts), "score": score, "repeat": False,
                  "comment": "", "coach": "", "split": ""}
        pending = self.room.begin_question(person.id, text, reply_to=reply)
        with patch.object(host, "judge_answer", AsyncMock(return_value=result)):
            return await self.room.answer_question(pending)

    def recap(self):
        return self.room.snapshot()["exploration"]

    async def test_solo_unsolved_settlement_gets_recap_and_preserves_legacy_history(self):
        for _ in range(4):
            store.record_round(self.user, 6, rank_score=8)
        old_profile = store.player_profile(self.user)
        round_id = self.start()
        await self.question(self.a, "先核对光线的方向", "f1")
        self.room.submit_theory(self.a.id, round_id, "只是一种可能", True)
        self.room.conclude(self.a.id, round_id)
        state = self.room.snapshot()
        self.assertEqual(state["phase"], "revealed")
        self.assertTrue(state["exploration"]["closed"])
        self.assertEqual(state["exploration"]["outcome"], "open")
        self.assertEqual(state["exploration"]["people"][0]["status"], "concluded")
        self.assertEqual(state["exploration"]["totals"]["found"], 1)
        self.assertFalse(self.a.solved)
        self.assertEqual(state["round_awards"]["status"], "queued")
        self.assertEqual(state["round_awards"]["awards"], [])
        self.assertNotIn(self.room.puzzle["truth"], str(state["exploration"]))
        self.assertEqual(store.player_profile(self.user), old_profile)
        progress = store.exploration_profile(self.user)
        self.assertEqual((progress["rounds"], progress["found"], progress["hypotheses"]), (1, 1, 1))
        store.record_exploration(round_id, {self.user: state["exploration"]["people"][0]["counts"]})
        self.assertEqual(store.exploration_profile(self.user), progress)
        self.room.end_round(self.a.id)
        self.assertEqual(self.recap(), state["exploration"])
        self.start()
        self.assertEqual(self.recap()["totals"]["found"], 0)

    async def test_team_deduplicates_facts_tracks_people_and_reclassifies_after_review(self):
        b = self.room.join(store.create_user("explorer-b", "test-pass-123", status="active"), "乙")
        round_id = self.start()
        await self.room.talk(self.a.id, "也许先找光的来源")
        discussion = self.room.history[-1]["seq"]
        first = await self.question(b, "先验证它是否反光", "f1", reply=discussion)
        await self.question(self.a, "换个角度确认这件事", "f1")
        await self.question(self.a, "这一事实第三次出现", "f1")
        await self.question(b, "可以排除有人在屋里吗", verdict="否")
        await self.question(self.a, "可以排除有人在屋里吗？", verdict="否")
        draft = self.recap()
        self.assertEqual(draft["totals"]["found"], 1)
        self.assertEqual(draft["totals"]["excluded"], 1)
        self.assertEqual(draft["totals"]["relays"], 1)
        self.assertEqual(draft["relays"][0]["source_text"], "也许先找光的来源")
        self.assertEqual(draft["relays"][0]["question_text"], "先验证它是否反光")
        self.assertEqual({p["name"]: p["counts"]["found"] for p in draft["people"]}, {"甲": 1, "乙": 1})
        self.assertTrue(all(p["counts"]["relays"] == 1 for p in draft["people"]))
        # 随机轮次 UUID 本身也会包含 f1，单独检查它，其余字段仍逐字查泄漏。
        self.assertEqual(draft["round_id"], round_id)
        self.assertNotIn("f1", str({k: v for k, v in draft.items() if k != "round_id"}))
        self.room.conclude(self.a.id, round_id)
        self.assertIsNone(self.room.private_state(b.id)["reveal"])
        self.assertFalse(self.recap()["closed"])
        self.room._apply_review(first, {"answer": "否", "new_facts": [], "score": 3, "comment": "", "coach": "", "split": ""})
        self.assertEqual(self.recap()["totals"]["relays"], 0)
        self.assertEqual(self.recap()["totals"]["found"], 1)
        self.assertEqual(self.recap()["discoveries"][0]["author_id"], self.a.id)
        self.room.end_round(self.a.id)
        self.assertTrue(self.recap()["closed"])
        self.assertEqual(self.recap()["people"][0]["counts"]["found"], 1)

    async def test_public_revisions_omit_private_entries_and_private_parent(self):
        b = self.room.join(store.create_user("explorer-b", "test-pass-123", status="active"), "乙")
        round_id = self.start()
        self.room.submit_theory(self.a.id, round_id, "私密原稿")
        self.assertEqual(self.recap()["totals"]["hypotheses"], 0)
        self.room.submit_theory(self.a.id, round_id, "公开推测", True, revises=1)
        self.room.submit_theory(self.a.id, round_id, "修改成另一个方向", True, revises=2)
        self.room.submit_theory(self.a.id, round_id, " 修改成另一个方向 ", True, revises=3)
        with self.assertRaisesRegex(ValueError, "自己的想法"):
            self.room.submit_theory(b.id, round_id, "伪造他人版本", True, revises=2)
        snapshot = self.room.snapshot()
        both = snapshot["exploration"]["hypotheses"]
        self.assertEqual([row.get("revises") for row in both], [None, 2, 3])
        self.assertEqual(snapshot["exploration"]["totals"]["hypotheses"], 1)
        self.assertEqual(snapshot["exploration"]["totals"]["revised"], 1)
        self.assertNotIn("revises", snapshot["theories"][0])
        self.assertNotIn("私密原稿", str(snapshot))
        self.assertEqual(self.room.private_state(self.a.id)["theories"][1]["revises"], 1)
        self.assertEqual(self.room.private_state(b.id)["theories"], [])

    async def test_causal_work_uses_existing_contributors_and_freezes_existing_draft(self):
        b = self.room.join(store.create_user("explorer-b", "test-pass-123", status="active"), "乙")
        round_id = self.start()
        cause = (await self.question(self.a, "先找原因", "f1"))["seq"]
        action = (await self.question(b, "再看接下来的动作", "f2"))["seq"]
        for seat in (self.a, b):
            self.room.set_table_presence(seat.id, round_id, True)

        def edit(seat, **fields):
            return self.room.edit_causal_chain(seat.id, {"round_id": round_id, "revision": self.room.causal_chain.revision,
                                                         **fields})

        edit(b, action="add", seq=cause)
        edit(b, action="stage", seq=cause, stage="cause")
        edit(self.a, action="add", seq=action)
        edit(self.a, action="stage", seq=action, stage="action")
        edit(b, action="link", source=cause, target=action, reason="先发生的原因触发了行动")
        with self.assertRaises(ValueError):
            edit(b, action="submit")
        self.room.end_round(self.a.id)
        self.assertEqual(self.recap()["totals"]["linked"], 1)
        self.assertEqual(self.recap()["totals"]["organized"], 4)
        self.assertEqual([p["counts"]["linked"] for p in self.recap()["people"]], [0, 1])
        self.assertEqual(len(self.room.snapshot()["causal_review"]["links"]), 1)

    async def test_awards_include_public_relay_and_valid_chain_contributions(self):
        b = self.room.join(store.create_user("explorer-award", "test-pass-123", status="active"), "乙")
        round_id = self.start()
        await self.room.talk(self.a.id, "我想先检查起因")
        relay = self.room.history[-1]["seq"]
        cause = (await self.question(b, "先找原因", "f1", reply=relay))["seq"]
        action = (await self.question(self.a, "再看接下来的动作", "f2"))["seq"]
        self.room.submit_theory(self.a.id, round_id, "未公开的另一种猜法")
        for seat in (self.a, b):
            self.room.set_table_presence(seat.id, round_id, True)

        def edit(seat, **fields):
            self.room.edit_causal_chain(seat.id, {"round_id": round_id, "revision": self.room.causal_chain.revision, **fields})

        edit(b, action="add", seq=cause)
        edit(b, action="stage", seq=cause, stage="cause")
        edit(self.a, action="add", seq=action)
        edit(self.a, action="stage", seq=action, stage="action")
        edit(b, action="link", source=cause, target=action, reason="起因之后才采取行动")
        self.room.conclude(self.a.id, round_id)
        self.room.conclude(b.id, round_id)
        events = self.room.round_awards.events
        self.assertNotIn("未公开的另一种猜法", str(events))
        candidates = {row["kind"]: row for row in events}
        nominations = [{"category": category, "seq": candidates[kind]["seq"], "reason": "推进了公开调查"}
                       for category, kind in [("assist", "relay"), ("organize", "organized"), ("causal", "linked")]]
        awards = validate_awards(events, nominations)
        self.assertEqual({award["category"] for award in awards}, {"assist", "organize", "causal"})
        self.assertIn("起因之后才采取行动", candidates["linked"]["text"])

    async def test_existing_rooms_default_to_explore_and_can_opt_into_ranked(self):
        code = store.create_room("旧房间", self.user, status="active")["code"]
        with store.engine().begin() as connection:
            connection.execute(update(store.rooms).where(store.rooms.c.code == code).values(ruleset="standard"))
        self.assertEqual(store.room_settings(store.get_room(code))["ruleset"], "explore")
        self.assertEqual(store.set_room_settings(code, self.user, 3, 3, "ranked")["ruleset"], "ranked")
        self.room.apply_settings(store.room_settings(store.get_room(code)))
        state = self.room.start(self.a.id, "seven_minutes")
        self.assertIsNone(state["exploration"])
        self.assertEqual(len(state["ranking"]), 1)
        with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": ["f4", "f5"]})):
            await self.room.guess(self.a.id, "完整推理")
        self.assertEqual(store.player_profile(self.user)["rank_rounds"], 1)
        self.assertEqual(store.exploration_profile(self.user)["rounds"], 0)
        with store.engine().connect() as connection:
            self.assertEqual(connection.scalar(select(store.users.c.rank_total).where(store.users.c.id == self.user)), 13)

    def test_reopening_an_old_database_adds_only_the_exploration_history(self):
        store.record_round(self.user, 5, rank_score=9)
        original = store.player_profile(self.user)
        store.exploration_rounds.drop(store.engine())
        store._engine.dispose()
        store._engine = None
        store.initialize()
        self.assertEqual(store.player_profile(self.user), original)
        self.assertEqual(store.exploration_profile(self.user)["rounds"], 0)


if __name__ == "__main__":
    unittest.main()
