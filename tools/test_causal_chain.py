"""Run with .venv/bin/python -m unittest tools.test_causal_chain."""
import unittest

from server.causal_chain import CausalChain, STAGES
from server.game import Room
from server.mechanism import MechanismRoom


class CausalChainTest(unittest.TestCase):
    def setUp(self):
        self.room = Room("test")
        self.room.join(1, "小林", as_host=True)
        self.room.join(2, "小周")
        self.room.phase = "playing"
        self.room.round_id = "round-a"
        self.room.causal_chain = CausalChain("测试汤")
        for player in ("u1", "u2"):
            self.room.set_table_presence(player, "round-a", True)

    def clue(self, player="u1", answer="是"):
        return self.room._push(
            "answer", answer, pid=player, name=self.room.players[player].name,
            q=f"线索 {self.room.seq + 1}", a=answer, split="", score=2,
        )

    def edit(self, player="u1", **payload):
        message = {"round_id": "round-a", "revision": self.room.causal_chain.revision, **payload}
        return self.room.edit_causal_chain(player, message)

    def complete_chain(self):
        seqs = []
        for stage in STAGES:
            seq = self.clue()["seq"]
            self.edit("u2", action="add", seq=seq)
            self.edit(action="stage", seq=seq, stage=stage)
            seqs.append(seq)
        for source, target in zip(seqs, seqs[1:]):
            self.edit("u2", action="link", source=source, target=target, reason="依据公开线索推断")
        return seqs

    def test_structural_submission_keeps_scoring_independent_and_archives_version(self):
        seqs = self.complete_chain()
        history = self.room.history.copy()
        self.edit(action="submit")
        self.assertFalse(self.edit(action="submit"))
        state = self.room.snapshot()
        submission = state["causal_chain"]["submission"]
        self.assertEqual(self.room.phase, "playing")
        self.assertEqual([player.score for player in self.room.players.values()], [0, 0])
        self.assertIsNone(self.room.private_state("u1")["reveal"])
        self.assertEqual(self.room.history, history)
        self.assertEqual([row["found"] for row in submission["contributions"]], [4, 0])
        self.edit("u2", action="remove", seq=seqs[0])
        self.assertEqual(len(self.room.causal_chain.links), 2)
        settled = self.room.end_round("u1")
        self.assertEqual(settled["causal_review"]["submission"], submission)
        self.assertIsNone(settled["causal_chain"])

    def test_stale_updates_wrong_direction_and_orphans_are_rejected(self):
        seqs = self.complete_chain()
        chain = self.room.causal_chain
        revision = chain.revision
        with self.assertRaisesRegex(ValueError, "刚更新"):
            self.edit(action="remove", seq=seqs[0], revision=revision - 1)
        with self.assertRaisesRegex(ValueError, "对局已切换"):
            self.edit(action="remove", seq=seqs[0], round_id="round-old")
        with self.assertRaisesRegex(ValueError, "下一阶段"):
            self.edit(action="link", source=seqs[2], target=seqs[1], reason="逆向")
        self.assertEqual(chain.revision, revision)
        self.edit(action="unlink", source=seqs[1], target=seqs[2])
        with self.assertRaisesRegex(ValueError, "每张证据"):
            self.edit(action="submit")

    def test_reconnect_restores_chain_and_review_changes_invalidate_cards(self):
        seqs = self.complete_chain()
        before = self.room.snapshot()["causal_chain"]
        self.room.leave("u2")
        self.room.join(2, "小周")
        self.assertEqual(self.room.snapshot()["causal_chain"], before)
        self.room.history[0]["a"] = "否"
        self.assertFalse(self.room.snapshot()["causal_chain"]["cards"][0]["valid"])
        with self.assertRaisesRegex(ValueError, "已改判"):
            self.edit(action="submit")
        with self.assertRaisesRegex(ValueError, "先进入推理桌"):
            self.edit("u2", action="remove", seq=seqs[0])

    def test_classic_and_mechanism_only_publish_allowed_evidence(self):
        excluded = self.clue(answer="否")
        with self.assertRaisesRegex(ValueError, "已确认的公开线索"):
            self.edit(action="add", seq=excluded["seq"])
        room = MechanismRoom("scene")
        room._push("mechanism_line", "未公开", to="u1")
        evidence = room._push("mechanism_line", "公开证物", evidence_id="prop", finder_pid="u2", finder_name="小周")
        self.assertEqual(list(room.causal_sources()), [evidence["seq"]])


if __name__ == "__main__":
    unittest.main()
