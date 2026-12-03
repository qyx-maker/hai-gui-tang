# 新版桌面端界面 · 交接说明

分支 `ui-desktop-v2`。只做了**电脑端**的两块新界面，旧版 `web/` 一行未动。

## 1. 跑起来

```bash
cd frontend
npm install
npx vite --port 5199
# 预览（三个视图可在右下角切换）
open http://localhost:5199/preview/demo.html?view=room    # 房间内
open http://localhost:5199/preview/demo.html?view=desk    # 推理桌 · 卡片墙
open http://localhost:5199/preview/demo.html?view=quiz    # 推理桌 · 问答
```

加 `&chrome=0` 可隐藏右下角切换器（截图用）。
`vue-tsc --noEmit` 当前零错误。

## 2. 文件

```
frontend/
  demo.html                    预览入口（独立，不动 index.html）
  src/demo.ts                  预览挂载
  src/Demo.vue                 三视图切换壳（只给 demo 用，接入时删）
  src/styles/tokens.css        设计 token：色板 / 字体 / 8pt 间距 / .panel .btn .field
  src/types/game.ts            与 server/game.py snapshot() 对齐的类型
  src/mock/scene.ts            演示数据，字段名与后端一致
  src/components/
    BrandMark.vue              「海龟汤 / Mystery Soup」标识
    Icon.vue                   内联 SVG 图标集（无图标库依赖）
    CoverArt.vue               程序化封面插画（雨夜楼体），真实封面到位后可替换
  src/views/
    RoomInterior.vue           房间内（对应设计稿 4）
    DeductionTable.vue         推理桌 · 卡片墙（设计稿 2）
    QuizDesk.vue               推理桌 · 问答（设计稿 3）
```

## 3. 数据映射（视图 props ← WS 快照）

| 界面元素 | 来源字段 | 状态 |
| --- | --- | --- |
| 房间玩家列表 / 房主标 / 在线 | `state.players[]`、`state.host` | ✅ 现成 |
| 本轮汤题卡（标题/简介/标签/难度/时长） | `state.card`（`puzzles.public_card()`） | ✅ 现成 |
| 聊天与活动记录 | `state.history[]`（`kind`: system/talk/answer/score/hint/coach/prank） | ✅ 现成 |
| 汤面正文 + 目标 | `state.card.surface` | ✅ 现成 |
| 问答记录 | `msg.private.questions[]` 或 `state.history` 中 `kind==="answer"` | ✅ 现成 |
| 是/否/无关/一半对 判定 | `Clue.a` | ✅ 现成 |
| 卡片墙三列（已确认/已排除/待验证） | `state.table.cards.{confirmed,excluded,pending}`（`Room.table_cards()`） | ✅ 现成 |
| 已钉事实进度 | `state.board.confirmed / total` | ✅ 现成 |
| 提问次数 / 预算 / 上限 | `state.asks_used`、`asks_pending`、`budget`、`cap`、`hint_cost` | ✅ 现成 |
| 玩家推理进度条 / 百分比 | — | ⚠️ 后端无此字段，需新增 |
| 讨论倒计时 | — | ⚠️ 后端无讨论阶段计时，需新增 |
| 房间设置（轮数 / 每轮提示次数 / 模式 / 交流方式） | — | ⚠️ 后端无此结构，需新增 |
| 准备状态（已准备 / 未准备） | — | ⚠️ 后端无 ready 概念，需新增 |
| 我的推理进度 checklist（关键信息 3/5 等） | — | ⚠️ 设计稿独有，建议由 `board.confirmed/total` + 事实分组推导 |
| 线索发现 3/8 | `state.board.clues` 长度可近似 | ⚠️ 需确认口径 |
| 发言队列 | — | ⚠️ 无语音链路，建议先隐藏或改成"最近发言者" |

## 4. 接入建议（给 Codex）

1. **路由与门禁**：沿用 `vite.config.ts` 的 `base: "/preview/"`，构建产物放 `/preview/`；主站入口按 UA/视口宽度分流——桌面端进 `/preview/room`，移动端继续走 `web/`。不要在 `web/app.js` 里加判断以外的逻辑。
2. **连接**：三个视图的 props 已经是快照形状，接 `onWs` 的 `msg.type === "state"` 与 `msg.private` 即可，不需要改视图内部。
3. **需要后端先补的字段**（建议一次性加在 `Room.snapshot()` 顶层，旧前端忽略即可）：
   ```jsonc
   {
     "settings": {"rounds": 3, "hints_per_round": 3, "ruleset": "standard", "channel": "voice_text"},
     "ready": {"u1": true, "u2": false},
     "discussion": {"deadline_ms": 0, "stage": "free|vote|reveal"},
     "progress": {"u1": 0.42}
   }
   ```
   前两项是房间内视图变成"真能开局"的前提；后两项缺了可以先用静态值顶上（demo 里就是静态值）。
4. **互动事件**：`RoomInterior` 已 emit `prepare / start / leave / invite / draw`，`DeductionTable` emit `speak / vote / open-clues / end`，接 WS 消息即可，视图不用改。

## 5. 已知未做 / 建议下一步

- **移动端**：按约定不做。三栏布局在 1280 以下会挤，需要另写单列版的响应式或直接回落旧前端。
- **动效与音效**：设计稿的"沉浸"里有一大半是氛围音和纸片动效，这一版是静态视觉。
- **真实美术**：`CoverArt.vue` 是程序化占位（雨夜楼体剪影）。要真做到设计稿质感，需要：① 一张无 UI 的桌面场景底图（当前用登录页效果图修补的 `room-backdrop.png`，中间有涂抹痕迹）；② 每碗汤的封面图；③ 纸张纹理贴图。
- **字体**：标题走宋体栈（Songti SC / 思源宋体）。设计稿里的书法标题是字体或手写素材，纯 CSS 只能近似。
- **无障碍**：`prefers-reduced-motion`、键盘 Tab 顺序、对比度复核都没做。
