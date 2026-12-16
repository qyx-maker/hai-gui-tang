# 新版前端交接

新版 Vue 前端已合并到 `main`，入口是 `/preview/`。经典界面 `web/` 仍由 `/` 提供。正式账号的注册审批、建房及房间管理可以在经典界面完成。

## 新版实机截图

### 现场回放 · 2026-12-16 分支验收

两张图都在本地隔离房拍摄，使用单独注入的演示题《闭馆后的灯》。灯灭了，门缝却开始透光。拖动中间的分界线，就能在同一位置对照两格。演示题不进入正式题库。

![桌面回放，夹住熄灯的一格，对照夜巡时的门缝](shot-film-desktop.jpg)

![手机回放，四格底片与同桌已经查到的发现](shot-film-mobile.jpg)

### 早期版本截图

《雨停过三次》用同一场景展示汤面封面和湿纸局部。掀桌只改变本人的视角。截图来自本地隔离测试房。

![手机上灯下的线索卡，湿纸局部与汤面封面同源](shot-preview-scene-clue.jpg)

![桌板翻出视野后的本人画面，仅留桌角与倒计时](shot-preview-overturned.jpg)

以下截图记录了前一版推理桌的桌边操作、证物夹和因果板。

![桌面推理桌，座位之间可进行蓄力投掷，桌上收纳已确认的证物](shot-preview-workbench-desktop.jpg)

![手机推理桌，待归类证物放在四个阶段上方](shot-preview-workbench-mobile.jpg)

以下早期因果链截图使用隔离测试房和演示题《闭馆后的灯》。

![桌面推理桌，证据按起因、行动、机制和结果横向排列](shot-preview-causal-desktop.png)

![手机推理桌，四个阶段纵向排列并用红线连接](shot-preview-causal-mobile.png)

## 推理记录

私密想法默认只有本人可见，公开要主动切换；本局记录按版本排时间线。桌面和手机都从推理桌进入。

![桌面推理记录，三个入口和本局版本时间线](shot-theory-desktop.png)

![手机推理记录，三个入口在首屏可见](shot-theory-mobile.png)

## 功能和入口

| 场景 | 新版功能 |
| --- | --- |
| 大厅 | 找房、凭码进房、好汤推荐和题库验收 |
| 普通房 | 默认团队探索，支持全桌投票、问答、自由想法及修正、桌内进展、局末探索回顾、可选经典排位 |
| 机制房 | 选场景、认领身份、查看和分享证物、整理时间线、交答以及投票续局 |
| 推理桌 | 公开线索、关注和引用，以及按版本同步的协作因果链 |
| 题库验收 | 投稿审查、JSON 导入、版本记录、AI 审查和盲测、真人试玩记录与游玩统计 |

## 代码位置

- `frontend/src/App.vue` 选择大厅、房间或对局视图；`frontend/src/store.ts` 保存 WebSocket 快照和发起动作。
- `frontend/src/views/DeductionTable.vue` 展示线索；`frontend/src/components/CausalBoard.vue` 提供证据分类、连线、提交和回顾。
- `frontend/src/components/TheoryPanel.vue` 提供想法编辑、二次确认、本局版本时间线及全桌公开记录，由 `QuizDesk.vue` 接入。
- `frontend/src/components/ExplorationReview.vue` 在对局、推理桌和收桌后的房间大厅展示公开成果。布局按维度记录，玩家顺序沿用座次。
- `HostPersonaPicker.vue` 接入普通房设置，`HostBanter.vue` 接入问答侧的最近一条插话和讨论历史。静音保存在浏览器。
- `RoomChat.vue` 提供选汤讨论，普通房和机制房大厅共用。同一套颜色用于房间消息与局内发言，自己视角的绿底由客户端判定。
- `PrankTable.vue` 把汤面与推理桌放在同一层，桌边接拍桌、蓄力和缩壳，桌面承载翻倒、反弹和命中。打开推理桌后，座位、证物夹和因果链共用一张桌。投掷与落影沿不同高度运动，入局后房主可在桌边开关。
- `frontend/src/components/SoupVote.vue` 显示投票状态；`frontend/src/views/QualityDesk.vue` 对接验收 API。
- `server/causal_chain.py` 校验连线与版本；`server/puzzle_quality.py` 提供质量校验与内容指纹；题目版本和游玩统计由 `server/store.py` 持久化。

## 状态和验证

- `PuzzleCover.vue` 按题目 ID 读取 56 个公开场景。封面与局内使用同源插画，线索局部只从对应场景裁取。用户上传通过 `PUT /api/puzzles/{pid}/cover`，撤下用 `DELETE`。房间专属封面按原题目访问权限读取。覆盖图存为 640×420 WebP。
- `PersonalChain.vue` 只在当前浏览器为当前房间与座位保存一局的笔记。公开协作仍走既有 `causal_chain`。冷静期间只给掀桌者保留四个桌角，个人冷静状态继续从快照恢复。

- 新版大厅使用 `PUT /api/me/avatar` 上传，客户端会先缩小超过 1 MB 的原图，服务端统一生成 128×128 WebP，并去掉原图元数据。REST `/api/me`、WebSocket `hello` 和成员快照提供 `avatar_url`。访客由 `PlayerAvatar.vue` 显示小乌龟。

- 初始选汤使用 `vote_soup`。揭底后使用 `next_suggest` 和 `next_vote`。全员投完或倒计时结束，按票数自动开局。同票沿用最早有效票。
- 因果链从已确认的公开线索收录证据。服务端校验轮次、版本和连线结构。提交保存协作方案，通关判定继续走原交答。掉线可以恢复本局桌面；重启应用会结束内存中的实时对局。
- `theory_submit` 带 `round_id`、`text`、`public`。私密提交只给本人刷新快照。公共 `state.theories` 只有公开版本，`private.theories` 是收件人自己当前可见的版本，掀桌收起的卡片暂不返回。结案使用 `conclude`，另带 `confirmed: true`，文本可空。经典入口沿用 `give_up` 和 `reveal`。
- 玩家公开状态中 `concluded` 兼容 `gave_up`。配合 `solved`、`watching` 和对局阶段区分进行中与终态。公开 `theory_submitted` 只反映公开想法，本人的标记来自私有快照。两种想法可见性都与个人是否结束独立。
- `state.exploration` 含团队维度计数、玩家贡献、公开线索、假设和接力记录。因果链本体继续读取 `causal_chain` 或大厅的 `causal_review`。快照用 `closed` 标识收桌，用 `outcome` 区分已经解开或仍开放。接力保留公开原文，修订沿 `revises` 引用公开父版本。收桌可以复制公开记录。模式值沿用 `explore`，经典排位为 `ranked`。
- 题库质量记录绑定内容版本。AI 结果只作辅助，公开发布投稿需要真人试玩审核。统计从新对局开始累计。
- `settings` 追加可选的 `persona`、`banter_enabled`，开局后读取本局快照。主持人插话使用公开 `history` 中独立的 `banter` 条目。完整配置、节奏和隐私边界见[主持人插话](HOST-PERSONA.md)。
- `prank_flights` 的 `reflected_ms` 表示起飞后何时折返，`prank_defense` 只回本人。掀桌冷却、待恢复和选择仅跟随本人的 `private.table_flip`，全桌历史只出现一条提示。
- `private.answer_fit` 只在本人可看汤底且有自己的可评估文本时出现。一次成功评估，失败允许再试一次。百分比与通关、排位、颁奖独立。默认团队探索的 `round_awards` 在全桌揭晓后根据有效公开记录生成。
- `state.previous_round` 保留最近收桌的公开探索、因果链和奖项。与之同轮的 `private.previous_round` 才有具备原有揭底权限的个人回顾。续局可用原来的轮次 ID 请求 `answer_fit`。后台回执按原轮次更新。内存仅保存最近一局。
- `AnswerFitReview.vue` 和 `RoundAwardsReview.vue` 供当前局和上一碗复用。贴合度回执的 `result.criteria` 包含原题要点、语义判定和理由，只进入对应玩家的快照。
- 新版设置只提交模式、提示上限和主持选项。旧客户端发送的 `rounds` 继续兼容。`room_talk` 只在房间大厅可用，重连从 `state.room_chat` 恢复。

```bash
npm --prefix frontend run build
.venv/bin/python -m unittest tools.test_team_exploration tools.test_free_theory tools.test_causal_chain tools.test_puzzle_quality
```

浏览器验收覆盖选汤投票、局末评分、自动续局、因果链分类和连线，以及触屏点选。浏览器用隔离 SQLite 和模拟主持；真人试玩与线上模型实测需单独记录。

自由推理使用两个隔离浏览器会话验收桌面和 390 像素触屏，覆盖默认私密、公开修订、重连恢复、取消与确认结束、个人汤底和全桌收束。经典版验证了零提问的个人结束入口。

团队探索沿用同样的隔离会话，验证了思路接力、无解回顾、公开记录复制和刷新恢复。经典界面验证了登录、个人结束及团队回顾。
