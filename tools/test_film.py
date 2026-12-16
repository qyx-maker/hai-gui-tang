"""普通房现场回放的隔离验收。运行 python -m unittest tools.test_film。"""
from collections import defaultdict
from itertools import combinations
import json
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from server import app, config, film, game, host, puzzles, scene, store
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

    def room(self, pid="night_watch", *, practice=False):
        room = game.Room("film-test", practice=practice)
        room.join(1, "甲")
        room.join(2, "乙")
        room.start("u1", pid)
        return room

    def test_five_reels_cooperate_across_every_choice_without_automatic_credit(self):
        ids = {p["id"] for p in HALL_PUZZLES if puzzles.public_card(p)["has_film"]}
        self.assertEqual(ids, set(film.REELS))
        self.assertEqual(len(ids), 5)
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
        msg = inspect(room.round_id, 0, film.REELS["night_watch"].cuts[0].pair)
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
        room.start("u1", "night_watch")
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

    def test_three_scenes_are_optional_and_discoveries_are_shared(self):
        ids = {p["id"] for p in HALL_PUZZLES if puzzles.public_card(p)["has_scene"]}
        scenarios = {
            scene.MIRROR: ("lamp m1 position position m2 tie", "bells"),
            scene.GONG: ("strike strike listen strike walk strike strike strike strike listen", "我家five"),
            scene.WELL: ("pour table place observe table", "print"),
        }
        self.assertEqual(ids, set(scenarios) | {"negative", "lift", "thread", "ward"})
        for puzzle_id, (actions, key) in scenarios.items():
            room = self.room(puzzle_id)
            self.assertFalse(scene.available(dict(room.puzzle, truth="管理员改稿")))
            self.assertFalse(room.playback)
            before = room.snapshot()
            self.assertEqual(before["scene"]["found"], [])
            for rev, action in enumerate(actions.split()):
                msg = dict(round_id=room.round_id, action=action, revision=rev, name="冒名")
                room.inspect_scene("u2" if rev % 2 else "u1", msg)
                with self.assertRaises(ValueError):
                    room.inspect_scene("u2", msg)
            self.assertIn(key, room.scene.found)
            after = room.snapshot()
            self.assertNotIn("冒名", str(after["scene"]))
            self.assertNotIn(room.puzzle["truth"], str(after))
            for k in ("history", "board", "players", "budget", "asks_used"):
                self.assertEqual(before[k], after[k])
            self.assertIsNone(room.end_round("u1")["scene"])
            room.start("u1", puzzle_id)
            self.assertEqual(room.scene.revision, 0)
            with self.assertRaises(ValueError):
                room.inspect_scene("u1", dict(msg, revision=0))
        self.model.assert_not_called()

    def test_early_public_answers_survive_discussion_and_exclude_private_fields(self):
        room = self.room(scene.MIRROR)
        fields = dict(pid="u1", name="甲", split="", score=1)
        room._push("answer", "是", q="早先的问题", a="是", observations=["只供复核"], **fields)
        room._push("answer", "否", q="不公开的问题", a="否", to="u1", **fields)
        for n in range(40):
            room._push("system", str(n))
        public = room.snapshot()["earlier_answers"]
        self.assertEqual([row["q"] for row in public], ["早先的问题"])
        self.assertNotIn("observations", public[0])

    def test_scene_rejects_invalid_actions_and_spectators(self):
        room = self.room(scene.GONG)
        msg = dict(round_id=room.round_id, action="strike", revision=0)
        for patch_msg in ({"action": "listen"}, {"revision": False}, {"action": []}, {"action": "lamp"}):
            with self.assertRaises(ValueError):
                room.inspect_scene("u1", {**msg, **patch_msg})
        room.watch("u2")
        with self.assertRaises(ValueError):
            room.inspect_scene("u2", msg)
        self.assertEqual(room.scene.revision, 0)
        self.assertIsNone(self.room(scene.WELL, practice=True).scene)
        self.assertIsNone(self.room("night_watch").scene)

    def test_author_asides_require_evidence_exact_question_and_verdict(self):
        for pid, q, key, answer in (
            (scene.WELL, "爸爸把土倒进井里了吗？", "dust", "是"),
            (scene.MIRROR, "镜子里的灯也灭了吗？", "light", "否"),
            (scene.GONG, "我家凑够四响了吗？", "我家four", "是"),
        ):
            self.assertTrue(scene.aside(pid, {key}, q, answer))
            self.assertFalse(scene.aside(pid, set(), q, answer))
            self.assertFalse(scene.aside(pid, {key}, q, "一半对"))
            self.assertFalse(scene.aside(pid, {key}, q + "而且没有别人吗？", answer))

    def test_scene_uses_evidence_at_submission_even_during_review(self):
        import asyncio
        room = self.room(scene.MIRROR)
        room.inspect_scene("u1", dict(round_id=room.round_id, action="lamp", revision=0))
        q = room.begin_question("u2", "镜子里的灯也灭了吗？")
        room.inspect_scene("u1", dict(round_id=room.round_id, action="m1", revision=1))
        verdict = dict(answer="否", split="", score=1, new_facts=[], repeat=False, comment="", coach="")
        with patch.object(host, "judge_answer", AsyncMock(return_value=verdict)) as mock:
            item = asyncio.run(room.answer_question(q))
            self.assertTrue(item["aside"])
            asyncio.run(room._recheck(item))
            for call in mock.await_args_list:
                ctx = call.args[1]
                self.assertEqual(len(ctx["film_notes"]), 1)
                self.assertEqual(ctx["persona"], room.frozen["persona"])
            room._apply_review(item, dict(verdict, answer="是"))
            self.assertEqual(item["aside"], "")

    def test_scene_real_guest_concurrent_action_reconnect_and_guess_without_touching(self):
        token = self.client.post("/api/login", json={"username": config.ADMIN_USER, "password": config.ADMIN_PASSWORD}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        code = self.client.post("/api/rooms", headers=auth, json={"name": "实验测试"}).json()["room"]["code"]
        invite = self.client.put(f"/api/rooms/{code}/guest-invite", headers=auth, json={"enabled": True}).json()["invite"]
        guest = self.client.post(f"/api/invites/{code}/join", json={"invite": invite, "nickname": "同桌"}).json()["token"]
        enter = {"type": "enter", "room": code}
        one = self.enterContext(self.client.websocket_connect(f"/ws?token={token}"))
        self.packets(one, enter)
        with self.client.websocket_connect(f"/ws?token={guest}") as two:
            self.packets(two, enter)
            first = self.packets(one, {"type": "start", "puzzle_id": scene.WELL})[-1]["state"]
            msg = dict(type="inspect_scene", round_id=first["round_id"], action="table", revision=0)
            state = self.packets(two, msg)[-1]["state"]["scene"]
            self.assertEqual(self.packets(one)[-1]["state"]["scene"], state)
            self.assertTrue(state["objects"]["pulled"])
            self.assertEqual(state["last"]["name"], "同桌")
            self.assertEqual(self.packets(one, msg, error=True)[-1]["state"]["scene"], state)
        two = self.enterContext(self.client.websocket_connect(f"/ws?token={guest}"))
        self.assertEqual(self.packets(two, enter)[-1]["state"]["scene"], state)
        keys = store.get_puzzle(scene.WELL)["keystones"]
        with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": keys})):
            self.assertTrue(self.packets(one, {"type": "guess", "text": "完整的推断"})[-1]["private"]["reveal"])
            self.assertIsNone(self.packets(two)[-1]["private"]["reveal"])

    def test_afterdark_consensus_text_seat_late_join_and_history(self):
        token = self.client.post("/api/login", json={"username": config.ADMIN_USER, "password": config.ADMIN_PASSWORD}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        code = self.client.post("/api/rooms", headers=auth, json={"name": "试映"}).json()["room"]["code"]
        invite = self.client.put(f"/api/rooms/{code}/guest-invite", headers=auth, json={"enabled": True}).json()["invite"]
        def guest(name):
            return self.client.post(f"/api/invites/{code}/join", json={"invite": invite, "nickname": name}).json()["token"]

        def socket(bearer):
            return self.enterContext(self.client.websocket_connect(f"/ws?token={bearer}"))

        def last(ws, msg=None):
            return self.packets(ws, msg)[-1]["state"]

        enter = {"type": "enter", "room": code}
        one = socket(token)
        last(one, enter)
        second = guest("文字席")
        two = socket(second)
        last(two, enter)
        cards = self.client.get(f"/api/rooms/{code}/puzzles", headers=auth).json()["puzzles"]
        gated = [c for c in cards if c.get("adult")]
        self.assertEqual(len(gated), 4)
        self.assertTrue(all(not c["surface"] and not c["cover_url"] for c in gated))
        self.assertEqual(self.client.get("/api/puzzles/negative", headers=auth).status_code, 403)
        start = dict(type="start", puzzle_id="negative")
        prop = last(one, start)["consent"]
        self.assertNotIn("surface", prop)
        yes = dict(type="adult_reply", adult=True, visual=True, id=prop["id"])
        self.assertEqual(last(one, yes)["phase"], "lobby")
        no = last(two, dict(yes, adult=False))
        self.assertNotIn("consent", no)
        self.assertNotIn("文字席", no["notice"])
        prop = last(one, start)["consent"]
        self.packets(one, yes, error=True)
        yes["id"] = prop["id"]
        last(one, yes)
        text = last(two, dict(yes, visual=False))
        self.assertEqual(text["phase"], "playing")
        self.assertTrue(text["card"]["surface"])
        self.assertNotIn("scene", text)
        rid = text["round_id"]
        url = f"/api/scenes/{rid}"
        self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer "+second}).status_code, 404)
        self.assertEqual(self.client.get(url, headers=auth).headers["content-type"], "image/png")
        inspect = dict(type="inspect_scene", round_id=rid, revision=0, action="clips")
        self.packets(two, inspect, error=True)
        view = last(one, inspect)
        self.assertEqual(last(two)["findings"], view["scene"]["found"])
        late = socket(guest("新一席"))
        late.send_json(enter)
        self.assertEqual(late.receive_json()["type"], "hello")
        rating = late.receive_json()
        self.assertEqual(rating["type"], "adult_join")
        self.assertNotIn("surface", rating["proposal"])
        self.assertNotIn("scene", last(late, dict(yes, id=rating["proposal"]["id"], visual=False)))
        lobby = last(one, {"type": "end"})
        self.assertIsNone(lobby["previous_round"])
        self.assertIsNone(lobby["card"])
        self.assertIsNone(lobby["scene"])
        self.assertNotIn(view["scene"]["found"][0]["note"], str(lobby))
        self.assertEqual(self.client.get(url, headers=auth).status_code, 404)
        self.assertEqual(last(one, dict(start, puzzle_id="jade_rubbing"))["phase"], "playing")

    def test_adult_timeout_and_evidence(self):
        import asyncio
        async def expiry():
            room = game.Room("idle")
            room.join(1, "甲")
            app._open_soup(room, "u1", store.get_puzzle("thread"))
            await asyncio.sleep(.03)
            self.assertIsNone(room.consent)
            self.assertEqual(room.phase, "lobby")
        with patch.object(app, "CONSENT_SECONDS", .001):
            asyncio.run(expiry())
        for pid, sequence in {"negative":"clips tilt man man", "lift":"feet side down down up",
                              "thread":"hand lamp loosen loosen rewind"}.items():
            with self.assertRaises(ValueError):
                self.room(pid)
            site = scene.Scene(pid)
            for action in sequence.split():
                site.act("甲", dict(action=action, revision=site.revision))
            self.assertGreaterEqual(len(site.found), 3)
            with self.assertRaises(ValueError):
                site.act("甲", dict(action=action, revision=0))

    def test_ward_visual_only_pose_relay_and_direct_guess(self):
        from server.ward import START
        token = self.client.post("/api/login", json={"username": config.ADMIN_USER, "password": config.ADMIN_PASSWORD}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        code = self.client.post("/api/rooms", headers=auth, json={"name": "试映"}).json()["room"]["code"]
        invite = self.client.put(f"/api/rooms/{code}/guest-invite", headers=auth, json={"enabled": True}).json()["invite"]
        def guest(name):
            return self.client.post(f"/api/invites/{code}/join", json={"invite": invite, "nickname": name}).json()["token"]

        def socket(bearer):
            return self.enterContext(self.client.websocket_connect(f"/ws?token={bearer}"))

        def last(ws, msg=None):
            return self.packets(ws, msg)[-1]["state"]

        enter = {"type": "enter", "room": code}
        one = socket(token)
        last(one, enter)
        second = guest("文字席")
        two = socket(second)
        last(two, enter)
        three = socket(guest("现场席"))
        last(three, enter)
        proposal = last(one, dict(type="start", puzzle_id="ward"))["consent"]
        yes = dict(type="adult_reply", adult=True, visual=True, id=proposal["id"])
        last(one, yes)
        last(two, dict(yes, visual=False))
        view = last(three, yes)
        rid = view["round_id"]
        self.assertIn("ward", view["scene"])
        self.assertNotIn("scene", last(two))
        self.assertIn("ward", last(one)["scene"])
        self.assertEqual(self.client.get(f"/api/scenes/{rid}", headers=auth).status_code, 404)
        msg = dict(type="ward_pose", round_id=rid, **START)
        self.assertEqual(self.packets(one, msg), [])
        self.assertEqual(three.receive_json()["pose"], START)
        two.send_json({"type": "ping"})
        self.assertEqual(two.receive_json()["type"], "pong")
        inspect = dict(type="inspect_scene", action="sheet", round_id=rid, revision=0)
        self.packets(one, inspect, error=True)
        self.packets(two, inspect, error=True)
        keys = store.get_puzzle("ward")["keystones"]
        with patch.object(host, "judge_guess", AsyncMock(return_value={"matched": keys})):
            self.assertTrue(self.packets(two, dict(type="guess", text="隔帘两边的推断"))[-1]["private"]["reveal"])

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
        pid = "night_watch"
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
