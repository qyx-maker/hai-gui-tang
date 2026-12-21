# 新版前端交接

## 统一入口

根路径与 `/preview/` 共用同一份 Vue 构建。原房间链接、访客片段和正式账号登录继续有效。旧版资源已退出构建。

| 范围 | 合并前的差异 | 现在的入口 |
| --- | --- | --- |
| 建房 | 新版仅能建普通房 | 大厅可选普通汤、新人路线、机制汤，房间列表可改名、改口令或关闭 |
| 管理 | 旧版独有 | 大厅「管理」按账号、房间和状态筛选，查看用量、反馈、题库、方向费用和审计 |
| 账号与社交 | 新版缺档案、好友、密码和反馈 | 大厅对应入口，局内点昵称查公开资料 |
| 练习与创作 | 新版可盲测和验收，缺练习、投稿和机制编辑 | 大厅「练习与汤库」「盲测与验收」，房间「创作」「机制创作」 |
| 普通汤 | 新版已有双输入、聊天分色、折叠汤面、共同交答、猜想和复盘 | 保留这些操作，补充问答搜索、失败重试、引用、已判线索和未读提醒 |
| 新版专属 | 全屏现场、夜班总机、成人题同意流程 | 沿用现有入口与协议 |

未迁移旧版的教程轮播、三题专用手印与配乐、普通汤桌边恶作剧及单人移除访客入口。机制房仍可用协作桌。旧版只针对旧 DOM 的截图工具由 `tools/check_vue.py` 替代。

以下为临时库测试账号与虚构样例。后文截图记录各功能开发过程，版式以此处为准。

![大厅](shot-vue-lobby.jpg)
![管理](shot-vue-admin.jpg)
![普通汤](shot-vue-ordinary.jpg)

## 新版实机截图

### 夜班总机

隔离环境的电脑端 Chrome 实机。拍摄时隐藏临时班次码和房间号。人物选角采用用户提供的三视图。四个玩家岗位均已接入基础骨骼模型。下方旧图保留供对照。第一章部分镜头使用临时场景进度，隐藏班次码和调查字幕。当前开放范围见[章节设计](NIGHT-SHIFT.md)。

![夜班总机入口与内容声明](shot-night-gate.jpg)
![四个可选岗位](shot-night-cast.jpg)
![从北楼看雨棚、院心和住院楼](shot-night-yard.jpg)
![手电照到近处队友，显示昵称](shot-night-peer.jpg)

#### 第二章《空号》

Chrome 临时库的留底样例，从旧档新开班次，护士出生点朝北。两条 02:11 同时可见，操作提示放在上方。未显示真实账号或班次码。

![护士站接线板](shot-night-switchboard.jpg)

#### 周明山贴图验收

左为原始三视图，右为导出 GLB 回读后的 Blender MCP Cycles 静止骨架。近景可见眼睑、发际线和下颌仍偏硬。实机沿用下方旧样板的 02:17 北楼医生视角，临时队友「接线员」在 1.5 米处举灯。

![原图与贴图版三视图](shot-night-zhou-texture.jpg)
![贴图版脸部近景](shot-night-zhou-face.jpg)
![贴图版雨夜双手电](shot-night-zhou-texture-game.jpg)

#### 周明山 MCP 样板

同一台 Blender 4.5.18 的 MCP look 视图，按静止骨架正面、右侧、背面排版。上排为原文件，下排为本次样板。下方两图为临时库 Chrome 实机，医生站在北楼，家属从 1.5 米处举灯，再退至 2 米处蹲下。昵称为临时测试名。

![周明山前后三视图](shot-night-zhou-mcp.jpg)
![雨夜双手电](shot-night-zhou-torch.jpg)
![蹲姿举灯](shot-night-zhou-low.jpg)

#### 周明山建模对照 · 旧版存档

临时库，1152 × 720。医生站在北楼出生点，另一测试玩家使用家属身份，距离两米。前后两张使用同一视角、俯角和手电状态。雨滴及光照随时间变化。绷带手为家属自己的视角。

![替换前](shot-night-family-before.jpg)
![周明山 GLB](shot-night-family-after.jpg)
![蹲下转向并打开手电](shot-night-family-low.jpg)
![探视门前的握灯前臂](shot-night-family-grip.jpg)

<details><summary>第一章现场实拍，包含反派造型和惊悚画面</summary>

![缝帘人守在南楼](shot-night-seam.jpg)

</details>

### 普通汤双输入

仅验收时注入独立样例《闭馆后的灯》，采用模拟判答。右侧问答与讨论独立，收起汤面不卸载消息列表。

![汤面展开与两个常驻输入框](shot-night-soup.jpg)
![收起汤面后放大的问答记录](shot-night-folded.jpg)

### 按题分级

`ContentConsent.vue` 在全员确认和中途加入时展示。下图是本地隔离样例《闭馆后的灯》临时标记强烈内容后的演示，仅拍摄确认步骤。

![桌面端进入现场或仅看文字](shot-consent.jpg)

`Afterdark.vue` 在服务器许可后获取暗房、电梯和裁缝铺三处现场的底图。选取物件、显示操作、听音和近看由本机控制。实验按房间同步，文字席位只接收发现。返回大厅后清除强烈内容的复盘。


### 第一人称病区

本地隔离样例《夜班查房》借用病区，Chrome 实机拍摄。样例只在验收时注入，下面两张截图均为锁定鼠标后的玩家视角。

![夜班走廊的护士车、长椅和病室门](shot-ward-hall.jpg)

![雨夜病房的床头灯、隔帘与窗影](shot-ward-window.jpg)

`QuizDesk.vue` 只在收到 `state.scene.ward` 时异步加载 `Ward.vue`。几何、纹理、镜面和空间音效在浏览器内生成。进入输入框或记录面板会释放鼠标。减少动态效果设置关闭视角晃动和闪电，保留操作后的物件状态。WebGL 2 不可用时仍可问答、查看发现和交答。详见[键位](PLAY.md#第一人称病区)和[协议](UI-CONTRACT.md)。

### 电脑端全屏现场 · 2026-12-16

截图来自本地隔离演示房《闭馆后的灯》，只在验收时注入。借用卧室场景演示物件操作与调查记录。问答采用模拟响应，账号和房间仅在测试进程内有效。

![显示可操作物件和现场听音开关](shot-scene.jpg)

![近看时用 J 展开自动整理的发现与主持问答](shot-journal.jpg)

### 上一版现场回放 · 历史截图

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

私密想法默认只有本人可见，公开要主动切换；本局记录按版本排时间线。当前电脑端通过「记下猜想」进入。下面两张为历史截图。

![桌面推理记录，三个入口和本局版本时间线](shot-theory-desktop.png)

![手机推理记录，三个入口在首屏可见](shot-theory-mobile.png)

## 功能和入口

| 场景 | 新版功能 |
| --- | --- |
| 大厅 | 直接创建普通房、凭码进房、好汤推荐、独立盲测和题库验收 |
| 普通房 | 默认团队探索，支持全桌投票、问答、自由想法及修正、桌内进展、局末探索回顾、可选经典排位 |
| 机制房 | 选场景、认领身份、查看和分享证物、整理时间线、交答以及投票续局 |
| 调查记录 | J 键展开现场发现、公开判答与最近发言，支持复核、引用 |
| 题库验收 | 投稿审查、JSON 导入、版本记录、AI 审查和盲测、真人试玩记录与游玩统计 |

## 代码位置

- `frontend/src/App.vue` 选择大厅、房间或对局视图；`frontend/src/store.ts` 保存 WebSocket 快照和发起动作。
- `Investigation.vue` 处理三处现场的操作、近看与显示，`lib/sceneAudio.ts` 负责音效。状态和发现由 `server/scene.py` 判定。其他五碗回放使用 `FilmViewer.vue`。
- `frontend/src/components/TheoryPanel.vue` 提供想法编辑、二次确认、本局版本时间线及全桌公开记录，由 `QuizDesk.vue` 接入。
- `frontend/src/components/ExplorationReview.vue` 在揭底后和收桌后的房间大厅展示公开成果。布局按维度记录，玩家顺序沿用座次。
- `HostPersonaPicker.vue` 接入普通房设置，`HostBanter.vue` 接入问答侧的最近一条插话和讨论历史。静音保存在浏览器。
- `RoomChat.vue` 提供选汤讨论，普通房和机制房大厅共用。局内问答和聊天按玩家统一着色，显示本人标识，房间讨论保留本人绿底。
- `frontend/src/components/SoupVote.vue` 显示投票状态；`frontend/src/views/QualityDesk.vue` 对接验收 API。
- `server/causal_chain.py` 校验连线与版本；`server/puzzle_quality.py` 提供质量校验与内容指纹；题目版本和游玩统计由 `server/store.py` 持久化。

## 状态和验证

- `PuzzleCover.vue` 按题目 ID 读取 56 个公开场景。封面与局内使用同源插画，线索局部只从对应场景裁取。用户上传通过 `PUT /api/puzzles/{pid}/cover`，撤下用 `DELETE`。房间专属封面按原题目访问权限读取。覆盖图存为 640×420 WebP。

- 新版大厅使用 `PUT /api/me/avatar` 上传，客户端会先缩小超过 1 MB 的原图，服务端统一生成 128×128 WebP，并去掉原图元数据。REST `/api/me`、WebSocket `hello` 和成员快照提供 `avatar_url`。访客由 `PlayerAvatar.vue` 显示小乌龟。

- 初始选汤使用 `vote_soup`。揭底后使用 `next_suggest` 和 `next_vote`。全员投完或倒计时结束，按票数自动开局。同票沿用最早有效票。
- `theory_submit` 带 `round_id`、`text`、`public`。私密提交只给本人刷新快照。公共 `state.theories` 只有公开版本，`private.theories` 是收件人自己当前可见的版本，掀桌收起的卡片暂不返回。结案使用 `conclude`，另带 `confirmed: true`，文本可空。经典入口沿用 `give_up` 和 `reveal`。
- 玩家公开状态中 `concluded` 兼容 `gave_up`。配合 `solved`、`watching` 和对局阶段区分进行中与终态。公开 `theory_submitted` 只反映公开想法，本人的标记来自私有快照。两种想法可见性都与个人是否结束独立。
- `state.exploration` 含团队维度计数、玩家贡献、公开线索、假设和接力记录。因果链本体继续读取 `causal_chain` 或大厅的 `causal_review`。快照用 `closed` 标识收桌，用 `outcome` 区分已经解开或仍开放。接力保留公开原文，修订沿 `revises` 引用公开父版本。收桌可以复制公开记录。模式值沿用 `explore`，经典排位为 `ranked`。
- 新增 `BlindTrials.vue`，独立提交问题、推断和公平评价。当前版本的结构、AI 试推和两人盲测全部通过后自动公开。
- `settings` 追加可选的 `persona`、`banter_enabled`，开局后读取本局快照。主持人插话使用公开 `history` 中独立的 `banter` 条目。完整配置、节奏和隐私边界见[主持人插话](HOST-PERSONA.md)。
- `prank_flights` 的 `reflected_ms` 表示起飞后何时折返，`prank_defense` 只回本人。掀桌冷却、待恢复和选择仅跟随本人的 `private.table_flip`，全桌历史只出现一条提示。
- `private.answer_fit` 只在本人可看汤底且有自己的可评估文本时出现。一次成功评估，失败允许再试一次。百分比与通关、排位、颁奖独立。默认团队探索的 `round_awards` 在全桌揭晓后根据有效公开记录生成。
- 除强烈内容外，`state.previous_round` 保留最近收桌的公开探索、因果链和奖项。与之同轮的 `private.previous_round` 才有具备原有揭底权限的个人回顾。续局可用原来的轮次 ID 请求 `answer_fit`。后台回执按原轮次更新。内存仅保存最近一局。
- `AnswerFitReview.vue` 和 `RoundAwardsReview.vue` 供当前局和上一碗复用。贴合度回执的 `result.criteria` 包含原题要点、语义判定和理由，只进入对应玩家的快照。
- 新版设置只提交模式、提示上限和主持选项。旧客户端发送的 `rounds` 继续兼容。`room_talk` 只在房间大厅可用，重连从 `state.room_chat` 恢复。

```bash
npm --prefix frontend run build
.venv/bin/python -m unittest tools.test_team_exploration tools.test_free_theory tools.test_causal_chain tools.test_puzzle_quality
```

本次桌面端验收覆盖三个现场、普通汤、四格回放及独立演示题。

### 既往版本验收

浏览器验收覆盖选汤投票、局末评分、自动续局、因果链分类和连线，以及触屏点选。浏览器用隔离 SQLite 和模拟主持；真人试玩与线上模型实测需单独记录。

自由推理使用两个隔离浏览器会话验收桌面和 390 像素触屏，覆盖默认私密、公开修订、重连恢复、取消与确认结束、个人汤底和全桌收束。经典版验证了零提问的个人结束入口。

团队探索沿用同样的隔离会话，验证了思路接力、无解回顾、公开记录复制和刷新恢复。经典界面验证了登录、个人结束及团队回顾。
