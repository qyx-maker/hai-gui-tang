# 新版桌面端界面 · 已接后端

分支 `ui-desktop-v2`。旧前端 `web/` 一行未改，也没删。

## 已经能跑通的路径

登录 → 大厅 → 进房间 → 选汤 → 开局 → 提问 / 发言 / 提示 / 交答 → 退出房间。

`tools/e2e_ui.py` 是这条链路的真实端到端脚本（CDP 驱动 headless Chrome，
真登录、真建房、真提问），跑法见文末。

## 目录

```
frontend/
  index.html / src/main.ts      新前端入口（挂在 App.vue）
  demo.html / src/Demo.vue      静态预览（mock 数据，不连后端，用于对比设计稿）
  src/store.ts                  全局状态 + WS 动作 + 视图状态机
  src/lib/ws.ts                 WS 客户端（心跳、断线重连、4002/4401 不重连）
  src/lib/format.ts             汤面数组/字符串归一、难度文案
  src/entry.ts                  登录页用的 fetch 封装（Codex 写的，沿用）
  src/LoginView.vue             登录/注册/访客（Codex 写的；只改了登录成功后的跳转）
  src/App.vue                   boot → login → lobby → room 的壳
  src/views/Lobby.vue           大厅：房间列表 / 房间码加入 / 回到上次的桌子
  src/views/RoomInterior.vue    房间内（phase=lobby）
  src/views/QuizDesk.vue        推理桌问答（phase=playing / revealed）
  src/views/DeductionTable.vue  推理桌卡片墙（设计稿形态，暂未接路由，见下）
  src/styles/tokens.css         设计 token
  src/types/game.ts             对齐 server/game.py 的类型
```

## 数据与协议

WS：`/ws?token=<token>`，进房发 `{type:"enter", room, password, resume}`。
动作全部走 `store.ts`，与 `server/app.py ws_endpoint()` 一一对应：

| 界面动作 | 发出的消息 | 后端方法 |
| --- | --- | --- |
| 选汤开局 | `start {puzzle_id}` | `Room.start` |
| 提问 | `ask {text, round_id}` | `Room.begin_question` + AI 裁决 |
| 发言 | `talk {text}` | `Room.talk` |
| 使用提示 | `hint {cost}` | `Room.hint` |
| 提交推理 | `guess {text}` | `Room.guess` |
| 结束本轮 | `end` | `Room.end_round` |
| 退出房间 | `leave` | `Room.leave` |

渲染用的字段：`state.players / card / history / board / table / asks_*`，
个人侧 `msg.private.asks_available / guess_feedback / questions / can_give_up`。
汤面 `surface` 在库里是**逐行数组**，`lib/format.ts` 统一收口。

## 这一版故意没做的（后端没有，按钮置灰并标注）

- 房间设置：轮数 / 每轮提示次数 / 模式 / 交流方式 — 需要房间级配置 + 开局冻结
- 准备状态：后端只有房主直接开局，没有 ready 概念
- 私密房间开关：后端只在建房时定 `guest_invite`
- 讨论阶段（倒计时 / 发言队列 / 投票 / 结束讨论）：`phase` 只有 lobby/playing/revealed
- 玩家推理进度百分比：无字段，当前用 `hits / 事实总数` 近似
- 语音：没有音频链路，界面上的麦克风只是在线状态提示

## 入口与切换

- 新前端：`/preview/`（vite `base: "/preview/"`）
- 旧前端：`/`（未改动，仍在服务）
- 登录成功后跳 `/preview/`；登录页保留「返回经典界面」链接
- 大厅里「打开经典界面」去 `/`，那边的建房 / 汤库 / 档案 / 后台继续用旧版
- **没有改 `/` 路由**。要让桌面端默认进新版，在 nginx 里按 UA 或宽度分流到 `/preview/`，
  或者直接给用户新地址；这一步涉及线上路由，没有擅自改。

## 本地验收

```bash
# 1. 后端（已有 .env 的管理员账号）
./run.sh

# 2. 新前端
cd frontend && npm install && npx vite --port 5199

# 3. 静态预览（mock，不连后端）
open http://localhost:5199/preview/demo.html?view=room

# 4. 端到端（真登录 / 真建房 / 真提问，截图落在 /tmp/e2e）
.venv/bin/python tools/e2e_ui.py
```

`tools/e2e_ui.py` 会自己建房，结束时不会自动清理——跑完记得在经典界面把
「新版界面验收」这些测试房关掉。
