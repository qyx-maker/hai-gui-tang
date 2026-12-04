# 新版前端 · 前后端契约

> 分支 `ui-desktop-v3`。**后端先动，前端后跟。** 这份文件是给人看的索引，不是协议定义；
> 字段和消息以 `server/` 代码为准，类型以 `frontend/src/types/game.ts` 为准。
> 机器可跑的漂移检查见 `tools/ui_contract.py`。

## 1. 两个人的分工

| 角色 | 范围 | 落点 |
| --- | --- | --- |
| codex | 后端逻辑、WS/REST 协议、持久层 | `main` |
| 我 | 前端界面、交互、类型对齐 | `ui-desktop-v3` |

1. codex 在 `main` 上完成并推送后端。
2. 我 `git fetch` 后把 `ui-desktop-v3` rebase 到最新的 `main`。
3. 先对契约（本文件 / 类型 / 检查脚本），再写界面。
4. 后端改协议时，同一次提交里更新 `types/game.ts` 和本文件的表格。
5. 前端分支只改 `frontend/`、`docs/UI-*`、`tools/ui_contract.py`；**不碰 `server/`**。

如果 codex 一次只做后端、不接前端，请把"新增/变更的协议"写进提交说明或本文件，
否则前端只能靠读代码猜，必然对不齐。

## 2. 事实来源

| 东西 | 文件 | 说明 |
| --- | --- | --- |
| 房间状态 | `server/game.py::Room.snapshot()` | 全量广播，前端按 `round_id` / `seq` 重建 |
| 私人状态 | `server/app.py::_private()` | 只发给对应座位，别进公共快照 |
| 客户端动作 | `server/app.py::ws_endpoint()` | `type` 白名单，未知类型直接报错 |
| 服务端事件 | `server/app.py::broadcast()` 等 | `hello / entered / state / error / left / kicked / pong / prank_*` |
| REST | `server/app.py` 的 `@app.*` | 登录、房间、题库、质量验收、管理 |
| 前端类型 | `frontend/src/types/game.ts` | 字段名照抄后端，不改名 |

## 3. 客户端动作矩阵

状态：✅ 已接 / ⚠ 接了但参数不对 / ❌ 未接。

| 界面动作 | 消息 | 后端入口 | 状态 |
| --- | --- | --- | --- |
| 进房间 / 练习 | `enter` / `tutorial` | `ws_endpoint` | ✅ / ❌ |
| 准备 | `ready` | `Room.set_ready` | ✅ |
| 改房间设置 | `settings` | `store.set_room_settings` | ✅ |
| 选汤开局 | `start` | `Room.start` | ✅ |
| 投票选汤 | `vote_soup` | `_cast_room_vote` | ✅ |
| 提问 | `ask` | `Room.begin_question` | ✅ |
| 发言 | `talk` | `Room.talk` | ✅ |
| 交答案 | `guess` | `Room.guess` | ✅ |
| 组队交答 | `group_answer` / `group_answer_reply` | `Room.propose_group_answer` | ✅ |
| 判讨论 | `judge_talk` | `Room.judge_talk(text)` | ⚠ 没带 `text`，后端必报"要判哪一句？" |
| 复核问答 | `review_answer` | `Room.begin_review` | ✅ |
| 领方向 | `hint` | `Room.hint` | ✅ |
| 引用 / 关注线索 | `clue_follow` | `Room.follow_clue` | ✅ |
| 推理桌 | `table_presence` | `Room.set_table_presence` | ✅ |
| 因果链编辑 | `causal_chain` | `Room.edit_causal_chain` | ✅ |
| 丢大便 | `prank_throw` / `prank_reflect` / `prank_wash` | `Room.throw_prank` 等 | ✅（动画事件被忽略） |
| 拍桌 | `table_slap` | `Room.slap_table` | ✅ |
| 放弃 / 揭底 | `give_up`（`reveal` 是兼容别名） | `Room.give_up` | ✅（前端只发 `give_up`） |
| 结束本局 | `end` | `Room.end_round` | ✅ |
| 旁观 / 回来 | `watch` / `unwatch` | `Room.watch` | ✅ |
| 续局推荐 / 投票 | `next_suggest` / `next_vote` | `_suggest_next` | ✅ |
| 新人路线 | `guided_advance` / `guided_reveal` / `guided_continue` | `GuidedRoom` | ✅ |
| 机制房 | `mechanism_*` | `_mechanism_action` | ✅ |
| 移除访客 | `remove_guest` | `ws_endpoint` | ❌ |
| 重同步 | `resync` | `ws_endpoint` | ❌（重连走 `enter`） |
| 退出 | `leave` | `Room.leave` | ✅ |

## 4. 服务端事件

| 事件 | 前端处理 | 说明 |
| --- | --- | --- |
| `hello` | ✅ | 玩家 id / 角色 |
| `entered` | ✅ | 先切视图，再等 `state` |
| `state` | ✅ | 全量快照 + `private` |
| `error` | ✅ | 统一 toast；房间码错误有 `code` |
| `left` / `kicked` | ✅ | 回大厅 / 登录 |
| `prank_action` | ❌ | 投掷、反弹、拍桌、清洗特效 |
| `prank_defense` | ❌ | 缩壳结果回执 |
| `pong` | — | 心跳回包，`ws.ts` 内部消费 |

## 5. REST 覆盖

已接：登录/注册/`/api/me`、`/api/status`、房间列表、推荐汤、房间题库、访客开关、
质量验收、单局评价、邀请预览与加入。

未接（v2 仍跳经典界面）：建房 / 改房 / 关房、汤库与创作、玩家主页、好友、管理后台、反馈。

## 6. 已知不对齐（按优先级）

1. **`judge_talk` 永远失败**：`App.vue:96` 只发类型，不带 `text`。按钮应取当前讨论原文，
   并带上 `round_id`（后端按文本判重、记次）。
2. **丢大便没有反馈**：`store.ts:253` 把 `prank_action` 静默丢掉；用户只看到状态变化，
   看不到飞行动画、反弹和拍桌。要么接特效，要么在界面上说明"这版没有动画"。
3. **设计稿有、后端没有**：`docs/shot-ui-v2-desk.png` 的"讨论倒计时 / 阶段流程 / 发言队列"
   不在 `Phase`（只有 `lobby / playing / revealed`）里。不要照图实现。
4. **`/` 仍是旧前端**：新前端只挂 `/preview/`。要不要切默认入口是产品决定，单独讨论。
5. **v2 只覆盖核心玩法**：建房、题库、创作、档案、管理、反馈仍在 `web/`。
6. **类型漂移**：`GameState` 顶层字段齐全，但 `prank_flights`、`round_awards` 等嵌套结构是 `unknown`；
   后端改这些结构时 `vue-tsc` 抓不到。后端加字段时同步 `types/game.ts`，否则界面会悄悄少东西。

## 7. 验收

```bash
cd frontend && npm run build          # vue-tsc + vite
python3 tools/ui_contract.py          # 协议漂移检查（见下）
```

浏览器流程至少走：登录 → 大厅 → 进房 → 准备 → 选汤 → 提问 → 交答 → 揭底 → 续局 → 退房。

## 8. 下一步（前端工作包，按依赖排序）

1. **契约收口**：修 `judge_talk`、补 `prank_*` 处理或明确不做；类型与快照逐字段对齐。
2. **把核心玩法补完整**：新人路线入口、移除访客、续局/推荐的可视化。
3. **迁移剩余页面**：建房、汤库/创作、个人主页、管理后台、反馈。
4. **统一入口与响应式**：`/` 切换到新前端；手机端单列 + 底部输入栏。
5. **视觉打磨**：沿用雨夜推理室 token，去掉设计稿里后端不存在的阶段。

具体做哪一块，等 codex 这一轮的后端范围确定后再排。
