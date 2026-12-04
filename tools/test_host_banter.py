"""Offline checks for automatic host interjections."""
import asyncio
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from server import app, banter, config, host, puzzles, store
from server.game import GuidedRoom, Room, RoomRegistry


class HostBanterTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.registry = self.enterContext(patch.object(app, "registry", RoomRegistry()))
        self.tasks = self.enterContext(patch.object(app, "BANTER_TASKS", set()))
        self.enterContext(patch.object(config, "get_api_key", return_value="offline-fixture"))
        self.logs = self.enterContext(patch.object(store, "log_usage"))
        self.broadcast = self.enterContext(patch.object(app, "broadcast", AsyncMock()))
        self.puzzle = puzzles.PUZZLES[0]
        self.enterContext(patch.object(store, "get_puzzle", return_value=self.puzzle))
        self.enterContext(patch.object(store, "first_puzzle_reveal", return_value=None))
        self.room = app.registry.get_or_create("banter-test")
        self.player = self.room.join(7, "甲")
        self.room.start(self.player.id, self.puzzle["id"])

    def fill(self, count=banter.MIN_TURNS):
        for i in range(count):
            self.room._push("talk", f"先看看这个细节 {i}", pid=self.player.id, name=self.player.name)

    async def test_publishes_once_from_public_activity_and_keeps_round_metrics(self):
        self.room.submit_theory(self.player.id, self.room.round_id, "私下的猜想内容")
        self.room._push("talk", "定向记录", to=self.player.id)
        self.room._push("coach", "私人引导", to=self.player.name)
        self.fill(banter.MIN_TURNS - 1)
        before = self.room.asks_used, self.player.score
        response = {"say": "这桌的语气已经像在开案情会了。", "_usage": {"ptok": 12, "ctok": 8}}
        with patch.object(host, "generate_banter", AsyncMock(return_value=response)) as model:
            app._maybe_banter(self.room)
            model.assert_not_called()
            self.room._push("answer", "否", q="这句话说得准吗", a="否")
            app._maybe_banter(self.room)
            app._maybe_banter(self.room)
            await asyncio.gather(*app.BANTER_TASKS)
            app._maybe_banter(self.room)
        persona, context = model.await_args.args
        self.assertEqual(persona, "relaxed")
        self.assertEqual(context["answers"][0]["verdict"], "否")
        for private in (self.puzzle["truth"], "私下的猜想内容", "私人引导", "定向记录"):
            self.assertNotIn(private, str(context))
        model.assert_awaited_once()
        self.assertEqual(self.room.history[-1]["kind"], "banter")
        self.assertEqual((self.room.asks_used, self.player.score), before)
        self.assertEqual(self.logs.call_args.args[-3:], ("已发布", 12, 8))
        self.broadcast.assert_awaited_once()

    async def test_pending_and_late_response(self):
        self.fill()
        pending = self.room.begin_question(self.player.id, "还在等主持回答")
        issued, release = asyncio.Event(), asyncio.Event()

        async def delayed(*args):
            issued.set()
            await release.wait()
            return {"say": "这桌开起会来了。"}

        with patch.object(host, "generate_banter", AsyncMock(side_effect=delayed)) as model:
            app._maybe_banter(self.room)
            model.assert_not_called()
            self.room.pending_questions.discard(pending)
            app._maybe_banter(self.room)
            await asyncio.wait_for(issued.wait(), 2)
            old = self.room.banter_round
            self.room.phase = "revealed"
            self.room.start(self.player.id, self.puzzle["id"])
            release.set()
            await asyncio.gather(*app.BANTER_TASKS)
        self.assertFalse(any(item["kind"] == "banter" for item in self.room.history))
        self.assertFalse(old.pending)
        self.broadcast.assert_not_awaited()
        self.assertEqual(self.logs.call_args.args[-3], "静默")

    async def test_model_failure_or_empty_result_is_silent(self):
        self.fill()
        with patch.object(host, "generate_banter", AsyncMock(side_effect=TimeoutError)):
            app._maybe_banter(self.room)
            await asyncio.gather(*app.BANTER_TASKS)
        self.assertFalse(self.room.banter_round.pending)
        self.assertEqual(self.logs.call_args.args[-3], "失败")
        self.assertEqual(self.room.history[-1]["kind"], "talk")
        self.broadcast.assert_not_awaited()

    def test_defaults_frozen_options_guided_and_practice(self):
        self.room.apply_settings({"persona": "whale", "banter_enabled": False})
        self.assertEqual(self.room.snapshot()["settings"]["persona"], "relaxed")
        self.assertIsNotNone(self.room.banter_round)
        self.room.phase = "revealed"
        self.room.start(self.player.id, self.puzzle["id"])
        self.assertEqual(self.room.snapshot()["settings"]["persona"], "whale")
        self.assertIsNone(self.room.banter_round)
        for room in (GuidedRoom("route"), Room("practice", practice=True)):
            seat = room.join(1, "乙")
            room.start(seat.id, self.puzzle["id"])
            self.assertIsNone(room.banter_round)

    def test_cooldown_attempt_budget_and_silence(self):
        state = banter.BanterRound(turns=banter.MIN_TURNS)
        self.assertTrue(state.reserve(10, lambda: .99))
        state.pending = False
        state.turns += 1
        self.assertFalse(state.reserve(11, lambda: 0))
        state.turns += 1
        self.assertFalse(state.reserve(190, lambda: .99))
        self.assertFalse(state.reserve(190, lambda: 0))
        state.turns += 1
        self.assertTrue(state.reserve(190, lambda: 0))
        state.pending = False
        state.turns += 1
        self.assertTrue(state.reserve(370, lambda: 0))
        state.pending = False
        state.turns += 1
        self.assertFalse(state.reserve(550, lambda: 0))

    def test_output_requires_atmosphere_and_filters_hidden_fragments(self):
        puzzle = {"truth": "重要仪器藏在旧木箱背后。", "facts": [{"text": "屋里有一台独特的机器"}],
                  "forbidden": ["暗门"]}
        for value in (None, "是。", "你猜对了。", "这推理证明了是暗门。", "看起来仪器藏在旧木箱背后。",
                      "屋里有一台独特的机器。", "https://example.invalid", "嘿" * 121):
            self.assertEqual(banter.clean_reply(value, puzzle), "")
        line = "这桌一认真起来，连打字声都像开案情会。"
        self.assertEqual(banter.clean_reply(line, puzzle), line)


class HostBanterSettingsTest(unittest.TestCase):
    def test_old_schema_adds_preferences_and_legacy_updates_keep_them(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DATABASE_URL", f"sqlite:///{folder}/old.sqlite3"))
        self.enterContext(patch.object(store, "_engine", None))
        store.initialize()
        self.addCleanup(lambda: store._engine.dispose())
        user_id = store.create_user("banter-test", "fixture-pass-123", status="active")
        room = store.create_room("旧房间", user_id, status="active")["code"]
        with store.engine().begin() as connection:
            connection.exec_driver_sql("ALTER TABLE rooms DROP COLUMN persona")
            connection.exec_driver_sql("ALTER TABLE rooms DROP COLUMN banter_enabled")
        store.initialize()
        settings = store.room_settings(store.get_room(room))
        self.assertEqual((settings["persona"], settings["banter_enabled"]), ("relaxed", True))
        store.set_room_settings(room, user_id, 3, 3, "explore", persona="whale", banter_enabled=False)
        settings = store.set_room_settings(room, user_id, 5, 2, "explore")
        self.assertEqual((settings["persona"], settings["banter_enabled"]), ("whale", False))
        with self.assertRaises(ValueError):
            store.set_room_settings(room, user_id, 3, 3, "explore", persona="guide")


if __name__ == "__main__":
    unittest.main()
