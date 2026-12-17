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

    def route(self, erase=False, result="18"):
        knock = [("family",k) for k in ("short","short","long")]
        return ([("doctor",""),("nurse","18"),("orderly","")] + knock
                + [("tree",""),("west",""),("van",17),("window",""),("east",""),
                   ("window",""),("window","low")]
                + ([("van","ring")] if erase else knock)
                + [("orderly","low"),("east","17"),("nurse",result),("window",result)]
                + ([("family","open")] if not erase and result=="18" else []))

    def test_four_player_full_shift(self):
        players = {role:self.socket() for role in case.ROLES}
        code = self.request(players["doctor"], "create")["code"]
        for role, ws in players.items():
            if role != "doctor":
                self.request(ws, "join", code=code)
            self.request(ws, "choose", role=role)
        self.request(players["doctor"], "start")
        shift=night.rooms[code]
        for rev,(station,opt) in enumerate(self.route()):
            role = station if station in players else "doctor"
            actor = next(p for p in shift.members.values() if p.role == role)
            actor.last_action = -100
            if station in players:
                actor.pose = case.spawn(role)
            elif station=="window":
                actor.pose.update(x=0,z=5,yaw=0,pitch=.45)
            else:
                x,z,_ = case.STATIONS[station]
                actor.pose.update(x=x-math.copysign(2,x),z=z,yaw=-math.copysign(math.pi/2,x),pitch=0)
                if station=="van":
                    actor.pose.update(x=x,z=z+2,yaw=0)
            actor.pose["low"]=opt=="low"
            self.assertTrue(case.clear(actor.pose["x"],actor.pose["z"]))
            res=self.request(players[role],"act",station=station,option=opt,revision=rev)
            self.assertEqual(res["state"]["revision"],rev+1,station)
        for uid in self.users:
            self.assertEqual(store.read_nights(uid)[0]["progress"]["ending"],"witness")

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

    def test_solo_all_three_endings(self):
        for role in case.ROLES:
            for erased, result, name in [(False,"17","repeat"),(True,"18","record"),(False,"18","witness")]:
                p=night.Player(1,"测试","",None)
                p.choose(role)
                state=case.fresh()
                for station in case.TOOLS:
                    case.operate(state,p,station,"")
                for station,op in self.route(erased,result):
                    p.pose.update(x=0,low=op=="low")
                    self.assertFalse(case.operate(state,p,station,op)[1],(role,station))
                self.assertEqual(state["ending"],name)

    def test_cannot_skip_experiment_and_legacy_checkpoint(self):
        s=case.restore(dict(stage=2,revision=6,ending="",released=True,traced=True,beats=""))
        p=night.Player(1,"甲","",None)
        p.choose("nurse")
        case.operate(s,p,"nurse","18")
        self.assertFalse(s["ending"])
        for key in ("tree","west","van"):
            case.operate(s,p,key,"")
        self.assertEqual(s["stage"],2)
        case.operate(s,p,"van",17)
        self.assertEqual(s["stage"],3)
        p.pose.update(x=0)
        for low in [False,False,True]:
            p.pose["low"]=low
            case.operate(s,p,"window","")
        self.assertEqual(s["seen"],"1")
        self.assertEqual(s["stage"],3)

    def test_pursuit_and_learned_signal(self):
        p=night.Player(1,"甲","",None)
        p.choose("family")
        s=dict(case.fresh(),stage=5,released=True,guard="nurse")
        self.assertTrue(case.operate(s,p,"nurse","18")[1])
        self.assertTrue(case.operate(s,p,"family","short")[1])
        self.assertEqual(s["stage"],4)
        for k in ("short","short","long"):
            case.operate(s,p,"family",k)
        self.assertFalse(s["guard"])
        p.pose.update(x=-8,z=5,low=True)
        start=s["seam"]
        for _ in range(20):
            self.assertFalse(case.pursue(s,p.pose,.3))
        self.assertEqual(s["seam"],start)
        p.pose["low"]=False
        self.assertTrue(any(case.pursue(s,p.pose,.25) for _ in range(20)))
        case.repel(s)
        self.assertEqual(s["guard"],"orderly")

    def test_footsteps_catch_shared_and_persisted(self):
        one=self.socket()
        code=self.request(one,"create")["code"]
        self.request(one,"choose",role="doctor")
        two=self.socket()
        self.request(two,"join",code=code)
        self.request(two,"choose",role="nurse")
        self.request(one,"start")
        shift=night.rooms[code]
        shift.progress.update(stage=5,released=True,seam=[-6,-6.3])
        actor=shift.members[self.users[0]]
        actor.at -= 1
        low=dict(case.spawn("doctor"),low=True,x=-5.8)
        one.send_json(dict(type="move",**low))
        self.request(one,"talk",text="别动")
        self.assertEqual(shift.progress["catches"],0)
        actor.at -= 1
        state=self.request(one,"move",**case.spawn("doctor"))
        self.assertEqual(state["state"]["guard"],"orderly")
        self.assertEqual(state["state"]["catches"],1)
        self.assertTrue(state["hurt"])
        for uid in self.users:
            self.assertEqual(store.read_nights(uid)[0]["progress"]["stage"],4)
        self.request(two,"act",station="nurse",option="18",revision=0,expect="error")

    def test_rescue_draws_her_back(self):
        s=dict(case.fresh(),stage=5,released=True,erased=True)
        shift=night.Shift("demo",s)
        p=night.Player(1,"甲","",None)
        q=night.Player(2,"乙","",None)
        p.choose("doctor")
        p.injury=2
        q.choose("nurse")
        shift.join(p)
        shift.join(q)
        with patch.object(shift,"checkpoint"):
            shift.act(q,dict(revision=0,station="nurse",option="rescue"))
        self.assertEqual(p.injury,0)
        self.assertEqual(s["guard"],"nurse")
        self.assertTrue(s["erased"])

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
