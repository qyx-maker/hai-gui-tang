"""夜班总机的账号隔离、多人协作与可达性。临时 SQLite，不调用在线模型。"""
from collections import deque
import math
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from server import app, config, host, night, night_case as case, store


class NightTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DATABASE_URL", f"sqlite:///{directory}/night.db"))
        self.enterContext(patch.object(store, "_engine", None))
        self.addCleanup(lambda: store._engine and store._engine.dispose())
        self.enterContext(patch.multiple(night, rooms={}, clients={}))
        self.enterContext(patch.multiple(config, ADMIN_USER="night-host", ADMIN_PASSWORD="local-only-123"))
        self.client = self.enterContext(TestClient(app.app))
        self.users = []

    def token(self):
        uid = store.create_user("值班"+str(len(self.users)), "local-only-123")
        self.users.append(uid)
        return store.create_session(uid)

    def socket(self, token=None):
        ws = self.enterContext(self.client.websocket_connect("/ws/night"))
        ws.send_json(dict(token=token or self.token(), adult=True))
        self.assertEqual(ws.receive_json()["type"], "ready")
        return ws

    def request(self, ws, kind, expect="shift", **kw):
        ws.send_json(dict(type=kind, **kw))
        ws.send_json(dict(type="ping"))
        batch = []
        while True:
            msg = ws.receive_json()
            if msg["type"] == "pong":
                break
            batch.append(msg)
        self.assertTrue(any(row["type"] == expect for row in batch), batch)
        return next(row for row in reversed(batch) if row["type"] == expect)

    def test_consent_auth_and_role_ownership(self):
        for data in [dict(token=self.token(), adult=1), dict(token="invalid", adult=True)]:
            with self.client.websocket_connect("/ws/night") as ws:
                ws.send_json(data)
                with self.assertRaises(WebSocketDisconnect):
                    ws.receive_json()
        one = self.socket()
        code = self.request(one, "create")["code"]
        self.request(one, "choose", role="doctor")
        two = self.socket()
        self.request(two, "join", code=code)
        self.request(two, "choose", role="doctor", expect="error")
        self.request(one, "start", expect="error")
        self.request(two, "choose", role="nurse")
        self.request(two, "start", expect="error")
        self.request(one, "start")
        self.request(two, "choose", role="family", expect="error")
        self.request(two, "act", revision=0, station="doctor", expect="error")
        self.request(two, "act", revision=42, station="nurse", expect="error")
        state = self.request(one, "act", revision=0, station="doctor")
        self.assertTrue(state["notes"])
        self.assertTrue(state["state"]["traced"])
        view = self.request(two, "talk", text="电话旁有人吗")
        self.assertFalse(view["notes"])
        self.assertEqual(view["history"][-1]["name"], "值班2")
        with patch.object(host, "judge_answer", AsyncMock(return_value={"answer": "是"})):
            two.send_json(dict(type="ask", text="有心跳吗"))
            while True:
                packet = two.receive_json()
                if packet.get("history") and packet["history"][-1]["kind"] == "ask":
                    self.assertEqual(packet["history"][-1]["answer"].strip(), "是")
                    break
        third = self.socket()
        self.request(third, "join", code=code)
        self.request(third, "choose", role="family")
        fourth = self.socket()
        self.request(fourth, "join", code=code)
        self.request(fourth, "choose", role="orderly")
        self.request(self.socket(), "join", code=code, expect="error")

    def test_four_player_full_shift(self):
        players = {role:self.socket() for role in case.ROLES}
        code = self.request(players["doctor"], "create")["code"]
        for role, ws in players.items():
            if role != "doctor":
                self.request(ws, "join", code=code)
            self.request(ws, "choose", role=role)
        self.request(players["doctor"], "start")
        route = [("doctor",""), ("nurse","18"), ("orderly",""),
                 ("family","short"), ("family","short"), ("family","long"), ("nurse","18")]
        for rev, (role, opt) in enumerate(route):
            actor = next(p for p in night.rooms[code].members.values() if p.role == role)
            actor.last_action = -100
            res = self.request(players[role], "act", station=role, option=opt, revision=rev)
            self.assertEqual(res["state"]["revision"], rev+1)
        for uid in self.users:
            self.assertEqual(store.read_nights(uid)[0]["progress"]["ending"], "record")

    def test_personal_saves_fork_and_delete(self):
        token = self.token()
        one = self.socket(token)
        code = self.request(one, "create")["code"]
        self.request(one, "choose", role="doctor")
        self.request(one, "start")
        self.request(one, "act", revision=0, station="doctor")
        saved = store.read_nights(self.users[0])[0]
        self.request(self.socket(), "create", save=saved["branch"], expect="error")
        one.close()
        two = self.socket(token)
        state = self.request(two, "create", save=saved["branch"])
        self.assertTrue(state["state"]["traced"])
        self.assertNotEqual(state["code"], code)
        self.request(two, "choose", role="nurse")
        self.request(two, "start")
        self.request(two, "act", station="nurse", option="18", revision=1)
        self.assertEqual(sorted(r["progress"]["stage"] for r in store.read_nights(self.users[0])), [0, 1])
        two.close()
        store.delete_user(self.users[0])
        self.assertFalse(store.read_nights(self.users[0]))

    def test_spawns_walkable_and_all_destinations_reachable(self):
        self.assertEqual(len(set(case.SPAWNS.values())), 4)
        for role in case.ROLES:
            pos = case.spawn(role)
            self.assertEqual(case.target(pos), role)
            start = (pos["x"], pos["z"])
            self.assertTrue(case.clear(*start))
            queue = deque([start])
            seen = {start}
            while queue:
                x, z = queue.popleft()
                for dx, dz in ((.5, 0), (-.5, 0), (0, .5), (0, -.5)):
                    pt = round(x+dx, 1), round(z+dz, 1)
                    if pt not in seen and case.clear(*pt):
                        seen.add(pt)
                        queue.append(pt)
            for key, (tx, tz, _) in case.STATIONS.items():
                self.assertTrue(any(case.target(dict(x=x, z=z, low=False, pitch=0, yaw=math.atan2(x-tx,z-tz))) == key
                                    for x,z in seen), (role, key))
        player = night.Player(1,"测试","",None)
        player.choose("doctor")
        player.at -= 1
        self.assertFalse(player.move(case.spawn("family")))

    def test_sightline_changes_with_position_and_role(self):
        player = night.Player(1, "观察者", "", None)
        for role in case.ROLES:
            player.choose(role)
            for x in (.1, 2):
                player.pose.update(x=x,z=5,yaw=math.atan2(x,15),pitch=.42)
                self.assertEqual(case.target(player.pose),"window")
                text, harm = case.operate(case.fresh(),player,"window","")
                self.assertEqual("一只手" in text,x<1)
                self.assertFalse(harm)
                player.pose.update(pitch=0)
                self.assertNotEqual(case.target(player.pose),"window")

    def test_solo_tools_and_both_endings(self):
        for role in case.ROLES:
            for result in ("17","18"):
                p = night.Player(1, "测试", "", None)
                p.choose(role)
                state = case.fresh()
                for station in case.TOOLS:
                    case.operate(state,p,station,"")
                for station, op in [("doctor",""),("nurse","18"),("orderly",""),
                                    ("family","short"),("family","short"),("family","long"),("nurse",result)]:
                    self.assertFalse(case.operate(state,p,station,op)[1])
                self.assertEqual(state["ending"], "repeat" if result=="17" else "record")

    def test_injury_seen_by_peer_and_rescue_on_either_side(self):
        for solo in (True,False):
            p = night.Player(1,"甲","",None)
            q = night.Player(2,"乙","",None)
            p.choose("nurse")
            q.choose("doctor")
            shift = night.Shift("demo",dict(case.fresh(),traced=True))
            shift.join(p)
            shift.join(q)
            bad = dict(option="17",station="nurse",revision=0)
            shift.act(p,bad)
            self.assertEqual(shift.view(p)["members"][0]["injury"],0)
            self.assertEqual(shift.view(q)["members"][0]["injury"],1)
            p.last_action = -100
            shift.act(p,bad)
            self.assertEqual(p.injury,2)
            if solo:
                p.pose.update(x=-3,z=2,yaw=0)
                p.last_action = -100
                shift.act(p,dict(station="tree",revision=0))
            else:
                q.pose=case.spawn("nurse")
                shift.act(q,dict(bad,option="rescue"))
            self.assertEqual(p.injury,0)
