"""FastAPI 应用：静态前端 + WebSocket 房间。"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, host, puzzles
from .game import Room, registry

BASE = Path(__file__).resolve().parent.parent
WEB = BASE / "web"

app = FastAPI(title="海龟汤 · 联机版", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(WEB)), name="static")

CONN: dict[str, dict[str, WebSocket]] = defaultdict(dict)


@app.get("/")
async def index():
    return FileResponse(str(WEB / "index.html"))


@app.get("/api/puzzles")
async def api_puzzles():
    return {"puzzles": [puzzles.public_card(p) for p in puzzles.PUZZLES]}


@app.get("/api/status")
async def api_status(check: bool = False):
    info = config.status()
    if check and info["llm_ready"]:
        info["health"] = await host.healthcheck()
    return info


async def broadcast(room: Room, extra: dict | None = None) -> None:
    payload = {"type": "state", "state": room.snapshot()}
    if extra:
        payload.update(extra)
    dead = []
    for pid, ws in list(CONN[room.id].items()):
        try:
            await ws.send_json(payload)
        except Exception:  # noqa: BLE001
            dead.append(pid)
    for pid in dead:
        CONN[room.id].pop(pid, None)
        room.leave(pid)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    room: Room | None = None
    pid: str | None = None

    async def err(msg: str):
        await ws.send_json({"type": "error", "message": msg})

    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")

            if kind == "join":
                name = str(msg.get("name") or "").strip()[:12]
                if not name:
                    await err("先起个名字")
                    continue
                room = registry.get_or_create(str(msg.get("room") or "lobby"))
                try:
                    p = room.join(name, (str(msg.get("client_id") or "")[:16] or None))
                except ValueError as e:
                    await err(str(e))
                    room = None
                    continue
                pid = p.id
                CONN[room.id][pid] = ws
                await ws.send_json({"type": "hello", "player_id": pid, "name": p.name})
                await broadcast(room)
                continue

            if room is None or pid is None:
                await err("还没进房间")
                continue

            try:
                if kind == "start":
                    room.start(pid, str(msg.get("puzzle_id") or ""))
                    await broadcast(room)

                elif kind == "ask":
                    text = str(msg.get("text") or "")
                    await ws.send_json({"type": "thinking", "who": room._name_of(pid), "text": text})
                    await broadcast(room, {"type": "thinking", "who": room._name_of(pid), "text": text})
                    await room.ask(pid, text)
                    await broadcast(room)

                elif kind == "guess":
                    text = str(msg.get("text") or "")
                    await broadcast(room, {"type": "thinking", "who": room._name_of(pid), "text": "（正在提交答案）"})
                    room_snap = await room.guess(pid, text)
                    await broadcast(room)

                elif kind == "hint":
                    room.hint(pid)
                    await broadcast(room)

                elif kind == "pass":
                    room.pass_turn(pid)
                    await broadcast(room)

                elif kind == "reveal":
                    room.reveal(pid)
                    await broadcast(room)

                elif kind == "end":
                    room.end_round(pid)
                    await broadcast(room)

                elif kind == "watch":
                    room.watch(pid)
                    await broadcast(room)

                elif kind == "unwatch":
                    room.unwatch(pid)
                    await broadcast(room)

                elif kind == "leave":
                    room_id = room.id
                    room.leave(pid, hard=True)
                    CONN[room_id].pop(pid, None)
                    await ws.send_json({"type": "left"})
                    await broadcast(room)
                    registry.drop_if_empty(room_id)
                    room = None
                    pid = None

                elif kind == "ping":
                    await ws.send_json({"type": "pong"})

                elif kind == "resync":
                    await ws.send_json({"type": "state", "state": room.snapshot()})

                else:
                    await err(f"不认识的消息类型：{kind}")

            except ValueError as e:
                await err(str(e))
            except Exception as e:  # noqa: BLE001
                await err(f"出错了：{e}")

    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        if room and pid:
            CONN[room.id].pop(pid, None)
            room.leave(pid, hard=False)
            await broadcast(room)
            registry.drop_if_empty(room.id)


@app.get("/healthz")
async def healthz():
    return JSONResponse({"ok": True, "rooms": len(registry.rooms)})
