"""Independent authenticated courtyard sessions. Only shared story checkpoints survive a shift."""
import asyncio
from dataclasses import dataclass, field
import logging
import math
import secrets
import time

from fastapi import WebSocket, WebSocketDisconnect

from . import auth, host, night_case as case, store

log = logging.getLogger(__name__)
rooms = {}
clients = {}


@dataclass
class Player:
    uid: int
    name: str
    token: str
    ws: WebSocket
    role: str = ""
    pose: dict = field(default_factory=dict)
    tools: set = field(default_factory=set)
    notes: list = field(default_factory=list)
    injury: int = 0
    at: float = 0
    credit: float = 0
    last_chat: float = -100
    last_ask: float = -100
    last_action: float = -100
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def choose(self, role):
        self.role = role
        self.pose = case.spawn(role)
        self.at = time.monotonic()

    def move(self, msg):
        now = time.monotonic()
        if now-self.at < .035:
            # Accept the last turn before a click without spending movement credit.
            yaw, pitch = msg.get("yaw"), msg.get("pitch")
            if (type(yaw) in (float, int) and type(pitch) in (float, int)
                    and -100 < yaw < 100 and -1.56 <= pitch <= 1.56):
                self.pose = dict(self.pose, yaw=yaw, pitch=pitch)
            return None
        pos = {k: msg.get(k) for k in self.pose}
        if (any(type(pos[k]) not in (int, float) or not -100 < pos[k] < 100 for k in ("x","z","pitch","yaw"))
                or abs(pos["pitch"]) > 1.56 or type(pos["low"]) is not bool or type(pos["torch"]) is not bool):
            raise ValueError("位置无效")
        self.credit = min(1.5, self.credit+(now-self.at)*4.6)
        self.at = now
        x, z = self.pose["x"], self.pose["z"]
        dx, dz = pos["x"]-x, pos["z"]-z
        distance = math.hypot(dx, dz)
        if distance > self.credit or any(not case.clear(x+dx*i/24, z+dz*i/24) for i in range(1,25)):
            return False
        self.credit -= distance
        self.pose = pos
        return True

    async def send(self, packet):
        async with self.lock:
            try:
                await asyncio.wait_for(self.ws.send_json(packet), 3)
            except (WebSocketDisconnect, RuntimeError, OSError, TimeoutError):
                return


@dataclass
class Shift:
    code: str
    progress: dict
    branch: str = field(default_factory=lambda: secrets.token_hex(12))
    members: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    live: bool = False
    serial: int = 0
    task: asyncio.Task | None = None
    outbound: asyncio.Lock = field(default_factory=asyncio.Lock)

    def join(self, p):
        if len(self.members) >= 4:
            raise ValueError("本班已满")
        self.members[p.uid] = p

    def line(self, p, kind, text, answer=""):
        self.serial += 1
        self.history.append(dict(seq=self.serial, name=p.name, role=p.role, kind=kind, text=text, answer=answer))
        self.history = self.history[-80:]

    def view(self, p):
        stage = self.progress["stage"]
        people = [dict(id=q.uid, name=q.name, role=q.role, pose=q.pose,
                       injury=q.injury if q != p or q.injury == 2 else 0) for q in self.members.values()]
        return dict(type="shift", code=self.code, host=next(iter(self.members)), me=p.uid, live=self.live,
                    members=people, history=list(self.history), state=self.progress.copy(), map=case.MAP,
                    title=case.TITLES[stage], intro=case.handover(self.progress),
                    clock=case.CLOCK[stage], objective=case.objective(self.progress),
                    notes=list(p.notes), tools=sorted(p.tools), hurt=bool(p.injury), busy=bool(self.task))

    async def publish(self):
        # Construct snapshots together before awaiting the first socket.
        async with self.outbound:
            views = [(p, self.view(p)) for p in self.members.values()]
            await asyncio.gather(*(p.send(view) for p, view in views))

    def checkpoint(self):
        store.save_night([p.uid for p in self.members.values() if p.role], self.branch, self.progress)

    def act(self, p, msg):
        if type(msg.get("revision")) is not int or msg.get("revision") != self.progress["revision"]:
            raise ValueError("现场已变化，请再看一眼")
        key = case.target(p.pose)
        if not key or key != msg.get("station"):
            raise ValueError("走近并正对设备")
        now = time.monotonic()
        if now-p.last_action < .22:
            raise ValueError("稍候再试")
        p.last_action = now
        old = self.progress.copy()
        injuries = {q.uid:q.injury for q in self.members.values()}
        if p.injury == 2:
            if key != "tree":
                raise ValueError("沿静止的雨滴，去香樟树下找回自己的影子。也可让同伴在电话旁接回你。")
            p.injury = 0
            note = "树下的积水重新映出了你。"
        elif msg.get("option") == "rescue":
            if key != "nurse":
                raise ValueError("走到南楼值班电话前接回队友")
            lost = next((q for q in self.members.values() if q.injury == 2), None)
            if not lost:
                raise ValueError("所有人都在线路这一侧")
            lost.injury = 0
            lost.notes = (lost.notes+["听见队友的回拨，雨重新落下。"])[-32:]
            note = f"你把{lost.name}接回了这边。"
            if self.progress["stage"] in (4,5):
                self.progress["guard"] = "nurse" if self.progress["stage"]==5 else "orderly"
                note += " 她也听到了，重新守住了设备。"
        else:
            note, harm = case.operate(self.progress, p, key, msg.get("option"))
            if harm:
                p.injury += 1
                spoken = next((h["text"] for h in reversed(self.history)
                               if h["kind"] == "talk" and h["role"] != p.role), None)
                if spoken:
                    note += f" 床头呼叫器里传来回声「{spoken[:36]}」。"
                if p.injury == 2:
                    note += " 雨停了。树影下倒映着旧铭牌「活人接线，两短一长」。"
            elif self.progress["stage"] != old["stage"]:
                for q in self.members.values():
                    if q.injury == 1:
                        q.injury = 0
        if old["stage"] != self.progress["stage"] or self.progress["guard"]:
            case.place(self.progress)
        if old != self.progress:
            self.progress["revision"] += 1
            try:
                self.checkpoint()
            except Exception:
                self.progress = old
                for q in self.members.values():
                    q.injury = injuries[q.uid]
                raise
        p.notes = (p.notes+[note])[-32:]
        return note

    async def judge(self, p, question):
        ctx = dict(asker=p.name, film_notes=[case.handover(self.progress), *p.notes[-10:]], recent=[
            dict(name=h["name"], q=h["text"], a=h["answer"]) for h in self.history if h["kind"] == "ask"])
        try:
            result = await asyncio.wait_for(host.judge_answer(case.CASE, ctx, question), 30)
            if result.get("downgraded"):
                raise ValueError
            self.line(p, "ask", question, result["answer"]+" "+result.get("split", ""))
        except Exception:
            await p.send(dict(type="error", message="总机暂时离线，未判答。可以继续调查。"))
        finally:
            self.task = None
            await self.publish()

    async def handle(self, p, msg):
        kind = msg.get("type")
        if kind == "choose" and (not p.role or not self.live):
            role = msg.get("role")
            if role not in case.ROLES or any(q.role == role and q != p for q in self.members.values()):
                raise ValueError("该岗位不可选")
            p.choose(role)
            if self.live:
                try:
                    self.checkpoint()
                except Exception:
                    p.role, p.pose = "", {}
                    raise
        elif kind == "start" and not self.live:
            if next(iter(self.members)) != p.uid or not all(q.role for q in self.members.values()):
                raise ValueError("全员选好岗位后，由领班开始")
            self.checkpoint()
            self.live = True
        elif kind == "talk" and self.live and p.role and not self.progress["ending"]:
            if time.monotonic()-p.last_chat < .4:
                raise ValueError("发言太快，请稍等")
            self.line(p, "talk", words(msg))
            p.last_chat = time.monotonic()
        elif not self.live or not p.role or self.progress["ending"]:
            raise ValueError("当前不在调查中")
        elif kind == "move":
            prev = p.pose
            ok = p.move(msg)
            if ok:
                d = math.hypot(prev["x"]-p.pose["x"], prev["z"]-p.pose["z"])
                before = self.progress.copy()
                if p.injury<2 and case.pursue(self.progress,p.pose,d):
                    case.repel(self.progress)
                    self.progress["revision"] += 1
                    try:
                        self.checkpoint()
                    except Exception:
                        self.progress = before
                        raise
                    p.injury += 1
                    note = "她踩着你的脚印追上来。帘子重新蒙住了镜面。下次按 C 蹲下再走。"
                    if p.injury==2:
                        note += " 树影能把你送回去。"
                    p.notes = (p.notes+[note])[-32:]
                    await p.send(dict(type="note",text=note))
                    await self.publish()
                    return
                packet=dict(type="move",id=p.uid,pose=p.pose,seam=self.progress["seam"])
                await asyncio.gather(*(q.send(packet) for q in list(self.members.values())
                                       if q.role and (q != p or before["seam"]!=packet["seam"])))
            elif ok is False:
                await p.send(dict(type="correct", pose=p.pose))
            return
        elif kind == "act":
            note = self.act(p, msg)
            await p.send(dict(type="note", text=note))
        elif kind == "ask":
            question = words(msg)
            if self.task or time.monotonic()-p.last_ask < 5:
                raise ValueError("总机占线，请稍后再拨")
            p.last_ask = time.monotonic()
            self.task = asyncio.create_task(self.judge(p, question))
        else:
            raise ValueError("此操作现在不可用")
        await self.publish()


def words(msg):
    text = msg.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 240:
        raise ValueError("请输入 1 至 240 字")
    return text.strip()


async def disconnect(uid, token=None):
    p = clients.get(uid)
    if p and (token is None or p.token == token):
        clients.pop(uid, None)
        try:
            await p.ws.close(code=4401)
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass


async def endpoint(ws: WebSocket):
    await ws.accept()
    shift = None
    p = None
    try:
        hello = await asyncio.wait_for(ws.receive_json(), 20)
        if not isinstance(hello, dict) or hello.get("adult") is not True or not isinstance(hello.get("token"), str):
            await ws.close(code=4003)
            return
        user = auth.current(hello["token"])
        if not user:
            await ws.close(code=4401)
            return
        uid = user["id"]
        if uid in clients:
            await ws.close(code=4002)
            return
        p = Player(uid, user["username"], hello["token"], ws)
        clients[uid] = p
        saves = store.read_nights(uid)
        await p.send(dict(type="ready", saves=[dict(id=r["branch"], time=r["updated"],
                          title=case.TITLES[r["progress"]["stage"]]) for r in saves if not r["progress"]["ending"]]))
        checked = time.monotonic()
        while clients.get(uid) is p:
            # Browser timers can be throttled when chat or the game is in the background.
            # Let the WebSocket transport detect a broken link. Keep checking idle sessions.
            try:
                msg = await asyncio.wait_for(ws.receive_json(), 60)
            except TimeoutError:
                msg = None
            if clients.get(uid) is not p:
                break
            if time.monotonic()-checked > 20:
                if not auth.current(p.token):
                    await disconnect(uid)
                    break
                checked = time.monotonic()
            if not isinstance(msg, dict):
                continue
            try:
                kind = msg.get("type")
                if kind == "ping":
                    await p.send({"type": "pong"})
                elif not shift:
                    if kind == "create":
                        progress = case.fresh()
                        if msg.get("save"):
                            record = next((r for r in saves if r["branch"] == msg["save"]), None)
                            if not record or record["progress"]["ending"]:
                                raise ValueError("找不到可续玩的交接记录")
                            progress = case.restore(record["progress"])
                        code = secrets.token_hex(4).upper()
                        while code in rooms:
                            code = secrets.token_hex(4).upper()
                        shift = rooms[code] = Shift(code, progress)
                        shift.join(p)
                    elif kind == "join":
                        match = rooms.get(str(msg.get("code", "")).strip().upper())
                        if not match or match.progress["ending"]:
                            raise ValueError("班次不存在或已结束")
                        match.join(p)
                        shift = match
                    else:
                        raise ValueError("请先选择班次")
                    await shift.publish()
                else:
                    await shift.handle(p, msg)
            except ValueError as e:
                await p.send(dict(type="error", message=str(e)))
            except Exception:
                log.exception("night shift action failed")
                await p.send(dict(type="error", message="操作未完成，请稍后再试"))
    except (WebSocketDisconnect, RuntimeError, TimeoutError, OSError, ValueError):
        pass
    finally:
        if p and clients.get(p.uid) is p:
            clients.pop(p.uid, None)
        if shift and shift.members.get(p.uid) is p:
            shift.members.pop(p.uid)
            if shift.members:
                await shift.publish()
            else:
                rooms.pop(shift.code, None)
                if shift.task:
                    shift.task.cancel()
