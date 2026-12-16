"""Isolated catalog, review, rating and vote integration tests."""
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from server import config, host, puzzle_quality, puzzles, store
from server.app import app
from server.library import HALL_PUZZLES


class PuzzleQualityTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DATABASE_URL", f"sqlite:///{folder}/test.db"))
        self.enterContext(patch.object(store, "_engine", None))
        self.enterContext(patch.object(config, "ADMIN_USER", "qa-admin"))
        self.enterContext(patch.object(config, "ADMIN_PASSWORD", "fixture-admin-1234"))
        self.client = self.enterContext(TestClient(app))
        self.addCleanup(lambda: store._engine and store._engine.dispose())
        players = [("qa-admin", "fixture-admin-1234"), ("qa-player", "fixture-pass-1234"),
                   ("qa-peer", "fixture-pass-1234")]
        store.create_user(*players[1], status="active")
        store.create_user(*players[2], status="active")
        self.tokens = [self.client.post("/api/login", json={"username": name, "password": password}).json()["token"]
                       for name, password in players]

    def auth(self, actor=0):
        return {"Authorization": f"Bearer {self.tokens[actor]}"}

    def quality(self, pid, actor=0):
        response = self.client.get(f"/api/puzzle-quality/{pid}", headers=self.auth(actor))
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def action(self, pid, digest, action, actor=0, **values):
        return self.client.post(f"/api/puzzle-quality/{pid}", headers=self.auth(actor),
                                json={"digest": digest, "action": action, **values})

    def test_submission_publication_recommendation_and_revision(self):
        self.enterContext(patch.object(host, "classify_submission", AsyncMock(return_value=[])))
        self.enterContext(patch.object(host, "blind_test_puzzle", AsyncMock(return_value={"solved": True})))
        imported = {**HALL_PUZZLES[0], "id": "qa_import"}
        response = self.client.post("/api/puzzle-quality/import", headers=self.auth(), json=imported)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(self.client.post("/api/puzzle-quality/import", headers=self.auth(), json=imported).status_code, 409)
        pid = imported["id"]
        self.assertEqual(self.client.get(f"/api/puzzle-quality/{pid}", headers=self.auth(1)).status_code, 403)
        digest = self.quality(pid)["digest"]
        self.assertEqual(self.action(pid, digest, "approve", note="合格", trial="两位试玩").status_code, 422)
        self.assertEqual(self.action(pid, digest, "submit").status_code, 200)
        self.enterContext(patch.object(host, "audit_puzzle_quality", AsyncMock(return_value={
            "scores": dict.fromkeys(puzzle_quality.RUBRIC, 9), "mapping_complete": True,
        })))
        self.assertEqual(self.action(pid, digest, "audit").status_code, 200)
        self.assertEqual(self.client.get("/api/puzzles/recommended", headers=self.auth(1)).json()["puzzles"], [])
        def attempt(actor, action, **values):
            return self.client.post(f"/api/trials/{pid}", headers=self.auth(actor),
                                    json={"digest": digest, "action": action, **values})
        self.assertEqual(attempt(0, "open").status_code, 409)
        self.enterContext(patch.object(host, "judge_guess", AsyncMock(side_effect=[{"correct": True}, {"correct": False}])))
        for actor in (1, 2):
            self.assertEqual(len(self.client.get("/api/trials", headers=self.auth(actor)).json()["items"]), 1)
            self.assertNotIn("truth", attempt(actor, "open").json())
            self.assertEqual(attempt(actor, "fair", fair=True).status_code, 409)
            self.assertIn("truth", attempt(actor, "guess", text="我的推断").json())
            self.assertFalse(store.is_published(store.get_puzzle(pid)))
            self.assertTrue(attempt(actor, "fair", fair=True).json()["ok"])
            self.assertEqual(attempt(actor, "fair", fair=True).status_code, 409)
        cards = self.client.get("/api/puzzles/recommended", headers=self.auth(1)).json()["puzzles"]
        self.assertEqual([card["id"] for card in cards], [pid])
        self.assertIsNone(cards[0].get("truth"))
        self.assertIsNone(cards[0].get("facts"))
        updated = {**imported, "surface": "\n".join(imported["surface"]), "title": "新标题"}
        self.assertEqual(self.client.put(f"/api/puzzles/{pid}", headers={**self.auth(), "If-Match": digest},
                                         json=updated).status_code, 200)
        self.assertEqual(self.action(pid, digest, "approve", note="合格", trial="两位试玩").status_code, 422)
        self.assertFalse(self.client.get("/api/puzzles/recommended", headers=self.auth(1)).json()["puzzles"])
        self.assertEqual(len(self.quality(pid)["versions"]), 2)
        self.assertEqual(self.client.delete(f"/api/puzzles/{pid}", headers=self.auth()).status_code, 200)
        self.assertEqual(store.get_puzzle(pid)["status"], "hidden")

    def test_trial_fairness_and_anonymous_retention(self):
        for index, (solved, fair) in enumerate(((False, True), (True, False), (True, True))):
            author = store.create_user("writer"+str(index), "fixture-author-123")
            code = store.create_room("留存", author)["code"]
            p = store.create_custom_puzzle(author, dict(HALL_PUZZLES[0], status="active", room_code=code))
            pid, digest = p["id"], puzzle_quality.fingerprint(p)
            with self.assertRaises(ValueError):
                store.save_quality_result(pid, digest, "submission", {"by": author})
            store.save_quality_result(pid, digest, "blind_test", {"solved": True})
            store.save_quality_result(pid, digest, "submission", {"by": author})
            store.record_puzzle_reveals(pid, [1], "editor")
            with self.assertRaises(ValueError):
                store.independent_trial(1, pid, digest, "open")
            for uid in (2, 3):
                store.independent_trial(uid, pid, digest, "open")
                store.independent_trial(uid, pid, digest, "guess", solved=solved)
                store.independent_trial(uid, pid, digest, "fair", fair=uid == 2 or fair)
            self.assertEqual(store.is_published(store.get_puzzle(pid)), solved and fair)
            store.delete_user(author)
            if solved and fair:
                kept = store.get_puzzle(pid)
                self.assertTrue(store.is_published(kept))
                self.assertIsNone(kept["room_code"])
                self.assertIsNone(kept["owner_id"])
            else:
                self.assertIsNone(store.get_puzzle(pid))

    def test_migration_private_screening_and_deletion(self):
        uid = store.create_user("pending-qa", "blocked-password", status="pending")
        banned = store.create_user("banned-qa", "blocked-password", status="banned")
        code = store.create_room("待启用", uid, status="pending")["code"]
        closed = store.create_room("已关闭", uid, status="closed")["code"]
        store.initialize()
        self.assertEqual(store.get_user(uid)["status"], "active")
        self.assertEqual(store.get_user(banned)["status"], "banned")
        self.assertEqual(store.get_room(code)["status"], "active")
        self.assertEqual(store.get_room(closed)["status"], "closed")
        store.log_usage(uid, "pending-qa", code, "ask", "私人记录", "是", 1, 2)
        store.record_round(uid, 5, "高光", 1)
        self.assertEqual(self.client.delete(f"/api/admin/user/{uid}", headers=self.auth()).status_code, 200)
        self.assertIsNone(store.get_user(uid))
        self.assertIsNone(store.get_room(code))
        self.assertIsNone(store.recent_usage(uid)[0]["question"])
        code = self.client.post("/api/rooms", headers=self.auth(1), json={"name":"试映"}).json()["room"]["code"]
        p = HALL_PUZZLES[0]
        body = dict(p, surface="\n".join(p["surface"]))
        route = f"/api/rooms/{code}/puzzles"
        with patch.object(host, "_mechanism_response", AsyncMock(side_effect=[
            {"rating":"general","tags":[]}, {"rating":"adult","tags":["血迹"]},
            {"rating":"blocked","tags":[]}, IOError(), {"rating":"general","tags":[]}])):
            for mark in (True, False):
                card = self.client.post(route, headers=self.auth(1), json=dict(body, adult=mark)).json()["puzzle"]
                self.assertTrue(card["adult"])
                self.assertFalse(card["surface"])
            for _ in range(2):
                pid = self.client.post(route, headers=self.auth(1), json=body).json()["puzzle"]["id"]
                draft = store.get_puzzle(pid)
                self.assertFalse(store.can_use_puzzle(draft, store.get_user(2), store.get_room(code)))
                self.assertEqual(draft["status"], "private")
                self.assertEqual(self.client.post(f"/api/puzzles/{pid}/visibility", headers=self.auth(1),
                                                  json={"public": True}).status_code, 409)
            self.assertEqual(self.client.put(f"/api/puzzles/{pid}", headers=self.auth(1), json=body).status_code, 200)
            self.assertFalse(puzzles.adult(store.get_puzzle(pid)))
        self.assertEqual(self.client.post(f"/api/admin/room/{code}/delete", headers=self.auth()).status_code, 200)
        self.assertIsNone(store.get_puzzle(pid))
        self.assertIsNone(store.get_room(code))

    def test_blind_solver_gets_only_public_transcript(self):
        solver = AsyncMock(side_effect=[{"action": "ask", "text": "纸的两面有关吗？"},
                                        {"action": "guess", "text": "是背面看过去"}])
        self.enterContext(patch.object(host, "_mechanism_response", solver))
        self.enterContext(patch.object(host, "judge_answer", AsyncMock(return_value={
            "answer": "是", "split": "内部细节", "new_facts": ["f1"],
        })))
        self.enterContext(patch.object(host, "judge_guess", AsyncMock(return_value={"correct": False, "matched": []})))
        item = self.quality("jade_rubbing")
        response = self.action("jade_rubbing", item["digest"], "blind")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["result"]["questions"], 1)
        for call in solver.await_args_list:
            self.assertEqual(set(call.args[1]), {"surface", "qa", "remaining"})
        self.assertEqual(solver.await_args_list[1].args[1]["qa"],
                         [{"name": "盲测", "q": "纸的两面有关吗？", "a": "是"}])

    def test_all_table_vote_automatically_starts_next_round_and_records_stats(self):
        self.enterContext(patch.object(host, "judge_guess", AsyncMock(side_effect=lambda puzzle, _: {
            "correct": True, "matched": list(puzzles.completion_keys(puzzle)),
        })))
        self.enterContext(patch.object(host, "judge_awards", AsyncMock(return_value=[])))
        response = self.client.post("/api/rooms", headers=self.auth(), json={"name": "验收房"})
        code = response.json()["room"]["code"]

        def state(ws, condition):
            for _ in range(15):
                msg = ws.receive_json()
                self.assertNotEqual(msg["type"], "error", msg)
                if msg["type"] == "state" and condition(msg["state"]):
                    return msg["state"]
            self.fail("未收到预期房间快照")

        with self.client.websocket_connect(f"/ws?token={self.tokens[0]}") as one,              self.client.websocket_connect(f"/ws?token={self.tokens[1]}") as two:
            for ws in (one, two):
                ws.send_json({"type": "enter", "room": code})
                state(ws, lambda s: s["phase"] == "lobby")
            two.send_json({"type": "vote_soup", "puzzle_id": "jade_rubbing"})
            state(one, lambda s: bool(s["vote"]))
            one.send_json({"type": "vote_soup", "puzzle_id": "jade_rubbing"})
            first = state(one, lambda s: s["phase"] == "playing")["round_id"]
            for ws in (one, two):
                ws.send_json({"type": "guess", "text": "试玩答复"})
            state(one, lambda s: s["phase"] == "revealed")
            response = self.client.post(f"/api/rounds/{first}/puzzle-rating", headers=self.auth(1),
                                        json={"rating": 4, "feedback": "线索很好"})
            self.assertEqual(response.status_code, 200, response.text)
            stats = store.puzzle_statistics(["jade_rubbing"])["jade_rubbing"]
            self.assertEqual((stats["samples"], stats["completion_rate"], stats["rating"]), (2, 1, 4))
            two.send_json({"type": "next_suggest", "round_id": first})
            card = state(one, lambda s: bool(s["next_cards"]))["next_cards"][0]
            for ws in (two, one):
                ws.send_json({"type": "next_vote", "round_id": first, "puzzle_id": card["id"]})
            new = state(one, lambda s: s["phase"] == "playing")
            self.assertNotEqual(new["round_id"], first)
            self.assertEqual(new["card"]["id"], card["id"])


if __name__ == "__main__":
    unittest.main()
