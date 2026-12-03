# 新版桌面端界面 · 已接后端

分支 `ui-desktop-v2`。旧前端 `web/` 一行未改，也没删。

## 能走完的流程

登录 → 大厅 → 进房间 → 改房间设置 → 准备 → 选汤开局 → 提问 / 发言 / 领方向 / 交答
→ 结束本轮 → 再开一碗 → 退出房间。

两个脚本是真的跑这条路，不是读 mock：
`tools/test_room_settings.py`（后端协议，12 项）、`tools/e2e_ui.py`（浏览器全流程，13 项）。

## 后端这次补的逻辑

| 能力 | 落在哪 | 语义 |
| --- | --- | --- |
| 房间设置 | `rooms.rounds / hints_per_round / ruleset` | 房主在房间内改，写库并广播；**开局冻结**到 `Room.frozen`，改设置只影响下一碗 |
| 准备状态 | `Room.ready`（内存） | `ready {value}` 消息；开局清空，退出房间自动摘掉 |
| 每轮方向上限 | `Room.hint()` | `len(hint_used) >= hints_per_round` 直接拒；不再受题库 openers 数量隐式限制 |
| 探索局 | `ruleset = "explore"` | 前两次方向免费（快照里 `hint_cost` 给 0），无效提问不扣分 |
| 轮次计数 | `Room.round_index` | 每次 `start` +1，快照暴露；界面显示「第 X/N 碗」 |
| 结束本局 | `end_round` 保留 `puzzle` | 回大厅仍显示上一碗，可以原样再开或换汤 |

快照新增三个字段，旧前端不认就忽略，不影响它：
```jsonc
{
  "settings": {"rounds": 3, "hints_per_round": 3, "ruleset": "standard"},
  "round_index": 1,
  "ready": ["u1", "u2"]
}
```

`hint_cost` 的含义改成「**下一次**买方向实际要花几问」——探索局免费时是 0，前端直接拿它当报价。

## 还没做的（界面上的置灰项）

- **交流方式（语音）**：没有音频链路，界面上删掉了这一栏，不留假开关
- **讨论阶段**：设计稿的倒计时 / 发言队列 / 投票 / 结束讨论，`phase` 只有 lobby/playing/revealed，要开新阶段
- **玩家推理进度百分比**：无字段，用 `hits / 事实总数` 近似
- **真实封面图**：`CoverArt.vue` 是程序化雨夜楼体，底图是从登录页效果图修补的

## 目录

```
frontend/
  index.html / src/main.ts      入口（挂 App.vue）
  demo.html / src/Demo.vue      静态预览（mock，用于对比设计稿）
  src/store.ts                  状态机 + WS 动作
  src/lib/ws.ts                 WS 客户端（心跳、重连、4002/4401 不重连）
  src/lib/format.ts             汤面数组归一、难度文案
  src/entry.ts                  登录页 fetch 封装
  src/LoginView.vue             登录/注册/访客（登录成功后进 /preview/）
  src/App.vue                   boot → login → lobby → room
  src/views/Lobby.vue           大厅
  src/views/RoomInterior.vue    房间内（phase=lobby）
  src/views/QuizDesk.vue        推理桌问答（phase=playing / revealed）
  src/views/DeductionTable.vue  推理桌卡片墙（设计稿形态，暂未接路由）
  src/styles/tokens.css         设计 token
  src/types/game.ts             对齐 server/game.py 的类型
```

## 协议对照

| 界面动作 | 消息 | 后端 |
| --- | --- | --- |
| 改设置 | `settings {rounds, hints_per_round, ruleset}` | `store.set_room_settings` + `Room.update_settings` |
| 准备 | `ready {value}` | `Room.set_ready` |
| 私密房间 | `PUT /api/rooms/{code}/guest-invite {enabled}` | 已有的访客开关 |
| 选汤开局 | `start {puzzle_id}` | `Room.start`（冻结设置、轮次+1） |
| 提问 | `ask {text, round_id}` | `Room.begin_question` + AI 裁决 |
| 发言 | `talk {text}` | `Room.talk` |
| 领方向 | `hint {cost}` | `Room.hint`（上限 + 免费判定） |
| 交答 | `guess {text}` | `Room.guess` |
| 结束本轮 | `end` | `Room.end_round` |
| 退出 | `leave` | `Room.leave` |

## 入口

- 新前端：`/preview/`（`npm run build` 后由 `server/app.py` 直接挂载）
- 旧前端：`/`，未改动
- 登录成功后跳 `/preview/`；大厅里「打开经典界面」回 `/`（建房 / 汤库 / 档案 / 后台继续用旧版）
- **没有改 `/` 路由**：要让桌面端默认进新版，需要在 nginx 按 UA 或宽度分流，这一步涉及线上路由，没有擅自改

## 验收

```bash
./run.sh                                             # 后端
cd frontend && npm install && npx vite --port 5199   # 新前端

.venv/bin/python tools/test_room_settings.py         # 后端协议 12 项
.venv/bin/python tools/e2e_ui.py                     # 浏览器全流程 13 项（dev）
E2E_WEB=http://127.0.0.1:8000/preview/ .venv/bin/python tools/e2e_ui.py   # 生产构建
```

两个脚本都会自己建房并在结束时关闭；e2e 每次用独立 Chrome profile，
否则残留页面会把新连接挤成「账号在别处打开」。
