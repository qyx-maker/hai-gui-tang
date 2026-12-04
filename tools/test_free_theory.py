"""Run with .venv/bin/python -m unittest tools.test_free_theory."""
import unittest
from unittest.mock import AsyncMock, patch

from server import host, store
from server.game import Room
from server.mechanism import MechanismRoom


class FreeTheoryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room("theories")
        self.room.frozen["ruleset"] = "ranked"
        self.a = self.room.join(301, "甲")
        self.b = self.room.join(302, "乙")
        self.room.phase = "playing"
        self.room.round_id = "test-round"
        self.room.puzzle = {
            "id": "fixture", "title": "一碗测试汤", "surface": "汤面", "truth": "秘密汤底", "core": "核心",
            "type": "物理机制", "flavor": "清汤", "difficulty": "浅", "per_player": 8,
            "facts": [{"id": "key", "text": "秘密事实"}], "keystones": ["key"],
        }
        self.room.budget = 12
        self.patch(store, "first_puzzle_reveal", return_value=None)
        self.patch(store, "record_puzzle_reveals")
        self.patch(store, "record_puzzle_plays")
        self.store_round = self.patch(store, "record_round", return_value={"rank": {"name": "定段中"}})

    def patch(self, target, name, **kwargs):
        patcher = patch.object(target, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_versions_cost_nothing_and_reconnect_only_restores_own_private_versions(self):
        before = self.room.snapshot()
        with patch.object(host, "judge_guess", AsyncMock()) as judge, patch.object(store, "log_usage") as usage:
            self.room.submit_theory(self.a.id, "test-round", "只有自己能看到")
            self.room.submit_theory(self.a.id, "test-round", "全桌一起看", True)
            judge.assert_not_called()
            usage.assert_not_called()
        self.assertEqual(self.room.phase, "playing")
        self.assertFalse(self.a.finished or self.a.has_progress)
        self.assertEqual(self.a.score, 0)
        after = self.room.snapshot()
        self.assertEqual(after["asks_used"], before["asks_used"])
        self.assertEqual(after["history"], before["history"])
        self.assertEqual([row["text"] for row in after["theories"]], ["全桌一起看"])
        self.assertNotIn("只有自己能看到", str(after))
        self.assertEqual(self.room.private_state(self.b.id)["theories"], [])
        self.room.leave(self.a.id)
        self.room.join(self.a.user_id, "甲")
        mine = self.room.private_state(self.a.id)["theories"]
        self.assertEqual([row["version"] for row in mine], [1, 2])
        self.assertTrue(all(row["round_id"] == "test-round" and row["author_id"] == self.a.id and
                            row["submitted_at"] > 0 for row in mine))

    async def test_conclude_keeps_contributions_and_only_ends_own_seat(self):
        self.b.asks, self.b.score, self.b.question_quality = 1, 7, 2
        self.b.assist_score = 1
        self.b.ranked_facts.add("key")
        self.room.conclude(self.a.id, "test-round")
        self.assertTrue(self.a.concluded)
        self.assertFalse(self.a.solved)
        self.assertEqual(self.room.phase, "playing")
        self.assertEqual(self.room.private_state(self.a.id)["reveal"]["truth"], "秘密汤底")
        self.assertIsNone(self.room.private_state(self.b.id)["reveal"])
        self.assertNotIn("秘密汤底", str(self.room.snapshot()))
        with self.assertRaisesRegex(ValueError, "已结束"):
            self.room.unwatch(self.a.id)
        await self.room.talk(self.b.id, "继续聊")
        self.room.conclude(self.b.id, "test-round", "暂时无法确定")
        self.assertEqual(self.room.phase, "revealed")
        self.assertEqual(self.b.score, 7)
        result = self.room.private_state(self.b.id)["round_result"]
        self.assertEqual(result["status"], "ranked")
        self.assertEqual(result["breakdown"], {"discovery": 10, "quality": 2, "talk": 1, "completion": 0})
        self.assertEqual(self.room.private_state(self.a.id)["round_result"]["status"], "no_contribution")
        self.store_round.assert_called_once()
        self.room.end_round(self.a.id)
        self.assertEqual(self.room.snapshot()["theories"], [])
        self.assertEqual(self.room.private_state(self.b.id)["theories"], [])

    async def test_formal_guess_still_requires_every_completion_key(self):
        self.a.score = 4
        with patch.object(host, "judge_guess", AsyncMock(side_effect=[{"matched": []}, {"matched": ["key"]}])), \
                patch.object(store, "log_usage"):
            await self.room.guess(self.a.id, "还少一环")
            self.assertEqual(self.a.score, 4)
            self.assertFalse(self.a.finished)
            self.a.last_guess_at = 0
            await self.room.guess(self.a.id, "已写出完整经过")
        self.assertTrue(self.a.solved)
        self.assertFalse(self.a.concluded)
        self.assertGreater(self.a.score, 4)

    def test_contribution_settles_when_host_ends_before_other_players(self):
        self.a.asks, self.a.score, self.a.question_quality = 1, 3, 3
        self.room.conclude(self.a.id, "test-round")
        self.assertEqual(self.room.phase, "playing")
        self.room.end_round(self.a.id)
        result = self.room.private_state(self.a.id)["round_result"]
        self.assertEqual((result["status"], result["total"]), ("ranked", 3))
        self.assertEqual(result["breakdown"]["completion"], 0)

    def test_validation_and_unavailable_mechanism_action(self):
        for round_id, text, public in [
            ("stale", "想法", False), ("test-round", " ", False), ("test-round", "一" * 1001, False),
            ("test-round", "想法", "false"), ("test-round", None, False),
        ]:
            with self.subTest(round_id=round_id, public=public), self.assertRaises(ValueError):
                self.room.submit_theory(self.a.id, round_id, text, public)
        self.assertFalse(self.a.theories)
        self.room.watch(self.a.id)
        with self.assertRaisesRegex(ValueError, "旁观"):
            self.room.conclude(self.a.id, "test-round")
        mechanism = MechanismRoom("mechanism")
        player = mechanism.join(301, "甲")
        mechanism.phase, mechanism.round_id = "playing", "mechanism-round"
        self.assertFalse(mechanism.private_state(player.id)["can_submit_theory"])
        with self.assertRaisesRegex(ValueError, "不支持"):
            mechanism.submit_theory(player.id, mechanism.round_id, "机制汤")


if __name__ == "__main__":
    unittest.main()
