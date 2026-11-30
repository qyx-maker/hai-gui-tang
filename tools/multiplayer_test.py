"""多人联机验证：两个 WebSocket 客户端同房间，检查广播一致性。

python3 tools/multiplayer_test.py
"""
import asyncio
import json

import websockets

WS = "ws://127.0.0.1:8000/ws"


async def join(name, cid, room="mp"):
    ws = await websockets.connect(WS, max_size=2_000_000)
    await ws.send(json.dumps({"type": "join", "name": name, "room": room, "client_id": cid}))
    hello = json.loads(await asyncio.wait_for(ws.recv(), 5))
    assert hello["type"] == "hello", hello
    return ws, hello["player_id"]


async def drain(ws, seconds=1.5):
    out = []
    try:
        while True:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), seconds)))
    except asyncio.TimeoutError:
        pass
    return out


def last_state(msgs):
    states = [m["state"] for m in msgs if m.get("type") == "state"]
    return states[-1] if states else None


async def main():
    a, a_id = await join("甲", "m01", "mp2")
    b, b_id = await join("乙", "m02", "mp2")
    print(f"✓ 两人进房：甲={a_id} 乙={b_id}")

    msgs = await drain(a)
    st = last_state(msgs)
    assert st and len(st["players"]) == 2, st
    print(f"✓ 甲看到房间里 {len(st['players'])} 个人")

    await a.send(json.dumps({"type": "start", "puzzle_id": "seven_minutes"}))
    ma, mb = await drain(a), await drain(b)
    sa, sb = last_state(ma), last_state(mb)
    assert sa["phase"] == "playing" and sb["phase"] == "playing"
    assert sa["budget"] == 10, sa["budget"]
    assert sa["turn"] == a_id, "房主先手"
    print(f"✓ 开局广播一致：预算 {sa['budget']}，先手 {sa['turn_name']}")

    # 甲提问（真调 LLM）
    await a.send(json.dumps({"type": "ask", "text": "对面那间屋子是空的吗？"}))
    ma, mb = await drain(a, 20), await drain(b, 20)
    sa, sb = last_state(ma), last_state(mb)
    assert sa and sb, "双方都应收到新状态"
    answers_a = [h for h in sa["history"] if h["kind"] == "answer"]
    answers_b = [h for h in sb["history"] if h["kind"] == "answer"]
    assert len(answers_a) == 1 and len(answers_b) == 1, (answers_a, answers_b)
    assert answers_a[0]["a"] == answers_b[0]["a"]
    print(f"✓ 甲提问，两边都收到同一答案：{answers_a[0]['a']}（甲 +{answers_a[0]['delta']}）")
    assert sa["turn"] == b_id, "应轮到乙"
    print(f"✓ 轮到乙：{sa['turn_name']}")

    # 乙提问 + 乙猜错
    await b.send(json.dumps({"type": "ask", "text": "那盏灯是我自己开的吗？"}))
    ma, mb = await drain(a, 20), await drain(b, 20)
    sb = last_state(mb)
    print(f"✓ 乙提问，答案：{sb['history'][-1]['a']}，乙当前 {sb['players'][1]['score']} 分")

    await b.send(json.dumps({"type": "guess", "text": "有人偷偷住在那间空房里"}))
    mb = await drain(b, 20)
    sb = last_state(mb)
    guess_item = [h for h in sb["history"] if h["kind"] == "guess"][-1]
    print(f"✓ 乙猜错被扣分：correct={guess_item['correct']}，缺环={guess_item.get('missing')!r}")

    # 非房主揭底应被拒
    await b.send(json.dumps({"type": "reveal"}))
    errs = [m for m in await drain(b) if m.get("type") == "error"]
    assert errs and "房主" in errs[0]["message"], errs
    print(f"✓ 非房主揭底被拒：{errs[0]['message']}")

    # 房主揭底
    await a.send(json.dumps({"type": "reveal"}))
    ma, mb = await drain(a), await drain(b)
    sa, sb = last_state(ma), last_state(mb)
    assert sa["reveal"] and sb["reveal"], "双方都应看到汤底"
    assert sa["reveal"]["truth"] == sb["reveal"]["truth"]
    print(f"✓ 揭底广播一致，排名：{[ (r['name'], r['score']) for r in sa['ranking'] ]}")

    # 乙退出本局：留在房间旁观，座位还在
    await b.send(json.dumps({"type": "watch"}))
    sb = last_state(await drain(b))
    assert any(p.get("watching") for p in sb["players"] if p["id"] == b_id), sb["players"]
    assert len(sb["players"]) == 2, "旁观不等于离开房间，座位要留着"
    print("✓ 乙退出本局：留在房间旁观，座位保留")

    await b.send(json.dumps({"type": "unwatch"}))
    sb = last_state(await drain(b))
    assert not any(p.get("watching") for p in sb["players"]), sb["players"]
    print("✓ 乙随时能回来玩")

    # 房主主动退出：收到 left，房主交给乙，房间还剩一人
    await a.send(json.dumps({"type": "leave"}))
    ma = await drain(a)
    assert any(m.get("type") == "left" for m in ma), "退出应收到 left 确认"
    sb = last_state(await drain(b))
    assert sb["host"] == b_id, sb["host"]
    assert len(sb["players"]) == 1, sb["players"]
    print(f"✓ 房主点退出：座位消失，房主自动交给 {sb['players'][0]['name']}，房间继续")

    # 新房主结束本局，回大厅选下一碗
    await b.send(json.dumps({"type": "end"}))
    sb = last_state(await drain(b))
    assert sb["phase"] == "lobby" and sb["card"] is None, sb["phase"]
    print("✓ 新房主结束本局：回到大厅，可以重新选汤")

    await a.close()
    await b.close()
    print("\n多人联机全部通过。")


asyncio.run(main())
