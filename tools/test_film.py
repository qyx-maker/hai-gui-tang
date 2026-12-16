"""普通房现场回放的隔离验收。运行 python -m unittest tools.test_film。"""
from collections import defaultdict
from itertools import combinations
import json
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from server import app, config, film, game, host, puzzles, store
from server.library import HALL_PUZZLES


def inspect(round_id, step, picks):
    return {"type": "inspect_film", "round_id": round_id, "step": step, "picks": list(picks)}


class FilmTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DATABASE_URL", f"sqlite:///{directory}/fixture.db"))
        self.enterContext(patch.object(store, "_engine", None))
        self.addCleanup(lambda: store._engine and store._engine.dispose())
        self.enterContext(patch.multiple(app, registry=game.RoomRegistry(), CONN=defaultdict(dict),
                                         USER_WS={}, USER_ROOM={}, GUESTS={}))
        self.enterContext(patch.multiple(config, ADMIN_USER="film-host", ADMIN_PASSWORD="fixture-only-123"))
        self.model = self.enterContext(patch.object(host, "_get_client", side_effect=AssertionError("离线验收")))
        self.client = self.enterContext(TestClient(app.app))

    def room(self, pid="slow_reflection", *, practice=False):
        room = game.Room("film-test", practice=practice)
        room.join(1, "甲")
        room.join(2, "乙")
        room.start("u1", pid)
        return room

    def test_eight_reels_cooperate_across_every_choice_without_automatic_credit(self):
        ids = {p["id"] for p in HALL_PUZZLES if puzzles.public_card(p)["has_film"]}
        self.assertEqual(ids, set(film.REELS))
        self.assertEqual(len(ids), 8)
        for pid, reel in film.REELS.items():
            with self.subTest(pid=pid):
                room = self.room(pid)
                puzzle = room.puzzle
                self.assertEqual(len(puzzles.completion_keys(puzzle)), 3)
                initial = room.snapshot()
                self.assertTrue(initial["card"]["has_film"])
                self.assertFalse({"truth", "core", "facts", "keystones", "warnings"} & initial["card"].keys())
                self.assertEqual(len(reel.frames), 4)
                self.assertEqual(len(reel.descriptions), 4)
                self.assertEqual(len(set(reel.choices)), 3)
                self.assertEqual(len(reel.consequences), 3)
                self.assertNotEqual(reel.cuts[0].pair, reel.cuts[1].pair)
                for step in range(3):
                    comparing = step < 2
                    options = list(combinations(range(4), 2)) if comparing else [(0,), (1,), (2,)]
                    target = reel.cuts[step].pair if comparing else (reel.correct,)
                    options.remove(target)
                    public = room.snapshot()["film"]
                    self.assertEqual(set(public), {"frames", "descriptions", "task", "choices", "found", "missed", "question"})
                    self.assertEqual(public["task"], reel.cuts[step].task if comparing else reel.decision)
                    self.assertEqual(public["choices"], [] if comparing else reel.choices)
                    self.assertFalse(public["missed"] or public["question"])
                    self.assertEqual(len(public["found"]), step)
                    for picks in options:
                        msg = inspect(room.round_id, step, picks)
                        self.assertTrue(room.inspect_film("u1", msg))
                        self.assertFalse(room.inspect_film("u2", msg))
                    current = room.snapshot()["film"]
                    self.assertEqual(len(current["missed"]), len(options))
                    self.assertEqual(current["found"], public["found"])
                    wire = json.dumps(current, ensure_ascii=False)
                    for private in (puzzle["truth"], puzzle["core"], reel.question, reel.consequences[reel.correct],
                                    *(cut.finding for cut in reel.cuts[step:])):
                        self.assertNotIn(private, wire)
                    sender = "u2" if step == 1 else "u1"
                    msg = inspect(room.round_id, step, reversed(target))
                    self.assertTrue(room.inspect_film(sender, msg))
                    note = reel.cuts[step].finding if comparing else reel.consequences[reel.correct]
                    found = room.snapshot()["film"]["found"][-1]
                    self.assertEqual(found, {"name": room.players[sender].name, "picks": list(target), "note": note})
                    with self.assertRaises(ValueError):
                        room.inspect_film("u2", msg)
                done = room.snapshot()
                self.assertEqual(done["film"]["question"], reel.question)
                self.assertEqual(len(done["film"]["found"]), 3)
                self.assertNotIn(puzzle["truth"], str(done))
                self.assertNotIn(puzzle["core"], str(done))
                for fact in puzzle["facts"]:
                    self.assertNotIn(fact["text"], str(done["film"]))
                self.assertFalse(done["film"]["choices"] or done["film"]["task"] or done["film"]["missed"])
                self.assertEqual(done["phase"], "playing")
                for key in ("asks_used", "budget", "board", "players", "history", "exploration"):
                    self.assertEqual(initial[key], done[key], key)
                self.assertFalse(room.confirmed or room.hint_used or room.ranked_keys)
                for player in room.players.values():
                    self.assertFalse(player.finished or player.personal_facts or player.hints_taken or player.score)
                    self.assertIsNone(room.private_state(player.id)["reveal"])
                    self.assertFalse(store.recent_usage(player.user_id))
        self.model.assert_not_called()

    def test_invalid_input_roles_and_round_boundaries(self):
        room = self.room()
        before = room.snapshot()["film"]
        msg = inspect(room.round_id, 0, film.REELS["slow_reflection"].cuts[0].pair)
        for step in (None, True, False, -1, 1, "0", 0.0, 4):
            with self.subTest(step=step), self.assertRaises(ValueError):
                room.inspect_film("u2", dict(msg, step=step))
        for picks in (None, {}, "01", [], [0], [0, 0], [-1, 0], [0, 4], [0, 2, 3], [True, 0], [0, 1.0]):
            with self.subTest(picks=picks), self.assertRaises(ValueError):
                room.inspect_film("u2", dict(msg, picks=picks))
        with self.assertRaises(ValueError):
            room.inspect_film("u3", msg)
        room.watch("u2")
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        room.unwatch("u2")
        room.leave("u2")
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        player = room.join(2, "乙")
        room.set_pranks_enabled(True)
        player.prank_unlock_at = time.monotonic() + 60
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        room.set_pranks_enabled(False)
        room.flip_table("u2", room.round_id)
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        player.table_flip = None
        player.solved = True
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        player.solved = False
        room.give_up("u2")
        with self.assertRaises(ValueError):
            room.inspect_film("u2", msg)
        self.assertEqual(room.snapshot()["film"], before)
        self.assertTrue(room.inspect_film("u1", msg))
        self.assertIsNone(room.end_round("u1")["film"])
        room.start("u1", "slow_reflection")
        with self.assertRaises(ValueError):
            room.inspect_film("u1", msg)
        self.assertEqual(room.snapshot()["film"], before)

    def test_admin_revision_keeps_current_round_but_disables_old_reel_next_time(self):
        room = self.room()
        pid = room.puzzle["id"]
        for field in ("title", "surface", "truth", "core", "facts", "keystones", "source"):
            self.assertFalse(film.available({**room.puzzle, field: "改稿"}), field)
        revised = store.update_puzzle(pid, {"truth": "此处是管理员另写的故事，原证词已经不适用。"}, 1)
        self.assertFalse(puzzles.public_card(revised)["has_film"])
        self.assertTrue(room.inspect_film("u2", inspect(room.round_id, 0, film.REELS[pid].cuts[0].pair)))
        room.end_round("u1")
        self.assertIsNone(room.start("u1", pid)["film"])
        self.assertIsNone(self.room("jade_rubbing").snapshot()["film"])
        self.assertIsNone(self.room("night_watch", practice=True).snapshot()["film"])

    def packets(self, ws, message=None, *, error=False):
        # 同一连接按顺序处理消息。pong 是本次动作广播结束的边界，重复点选也无需等待快照。
        if message:
            ws.send_json(message)
        ws.send_json({"type": "ping"})
        events = []
        while True:
            packet = ws.receive_json()
            if packet["type"] == "pong":
                break
            events.append(packet)
        errors = [p["message"] for p in events if p["type"] == "error"]
        self.assertEqual(bool(errors), error, errors)
        return [p for p in events if p["type"] == "state"]

    def test_real_guest_ws_shared_progress_reconnect_and_three_key_guess(self):
        token = self.client.post("/api/login", json={"username": config.ADMIN_USER, "password": config.ADMIN_PASSWORD}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        code = self.client.post("/api/rooms", headers=auth, json={"name": "回放测试"}).json()["room"]["code"]
        invite = self.client.put(f"/api/rooms/{code}/guest-invite", headers=auth, json={"enabled": True}).json()["invite"]
        guest = self.client.post(f"/api/invites/{code}/join", json={"invite": invite, "nickname": "同桌"}).json()["token"]
        enter = {"type": "enter", "room": code}
        one = self.enterContext(self.client.websocket_connect(f"/ws?token={token}"))
        self.packets(one, enter)
        pid = "slow_reflection"
        reel = film.REELS[pid]
        with self.client.websocket_connect(f"/ws?token={guest}") as two:
            self.packets(two, enter)
            first = self.packets(one, {"type": "start", "puzzle_id": pid})[-1]["state"]
            rid = first["round_id"]
            self.assertEqual(first["film"], self.packets(two)[-1]["state"]["film"])
            wrong_pair = next(pair for pair in combinations(range(4), 2) if pair != reel.cuts[0].pair)
            wrong = inspect(rid, 0, wrong_pair)
            missed = self.packets(one, wrong)[-1]["state"]["film"]
            self.assertEqual(missed["missed"][0]["note"], reel.cuts[0].retry)
            self.assertEqual(self.packets(two)[-1]["state"]["film"], missed)
            self.assertEqual(self.packets(two, wrong), [])
            self.assertEqual(self.packets(one), [])
            msg = inspect(rid, 0, reel.cuts[0].pair)
            step1 = self.packets(two, {**msg, "name": "冒名", "note": "伪造"})[-1]["state"]["film"]
            self.assertEqual(step1, self.packets(one)[-1]["state"]["film"])
            self.assertEqual(step1["found"][0]["name"], "同桌")
            self.assertEqual(step1["found"][0]["note"], reel.cuts[0].finding)
            self.assertEqual(self.packets(one, msg, error=True)[-1]["state"]["film"], step1)
        two = self.enterContext(self.client.websocket_connect(f"/ws?token={guest}"))
        self.assertEqual(self.packets(two, enter)[-1]["state"]["film"], step1)
        self.packets(one, inspect(rid, 1, reel.cuts[1].pair))
        self.packets(two, inspect(rid, 2, [3]), error=True)
        done = self.packets(two, inspect(rid, 2, [reel.correct]))[-1]["state"]
        self.assertEqual(done["film"], self.packets(one)[-1]["state"]["film"])
        self.assertEqual(done["asks_used"], 0)
        self.model.assert_not_called()

        keys = store.get_puzzle(pid)["keystones"]
        self.assertEqual(len(keys), 3)
        self.enterContext(patch.object(game, "RATE_LIMIT_GUESS", 0))
        self.enterContext(patch.object(host, "judge_guess", AsyncMock(side_effect=[
            {"correct": True, "matched": keys[:2]}, {"correct": False, "matched": keys},
        ])))
        answer = {"type": "guess", "text": "仅作者可见的回答"}
        partial = self.packets(one, answer)[-1]
        self.assertIn("2/3", partial["private"]["guess_feedback"])
        self.assertIsNone(partial["private"]["reveal"])
        solved = self.packets(one, answer)[-1]
        self.assertEqual(solved["private"]["reveal"]["truth"], store.get_puzzle(pid)["truth"])
        self.assertEqual(solved["state"]["phase"], "playing")
        other = self.packets(two)[-1]
        self.assertIsNone(other["private"]["reveal"])
        self.assertNotIn(answer["text"], str(other))
        self.assertNotIn(solved["private"]["reveal"]["truth"], str(other))


if __name__ == "__main__":
    unittest.main()
