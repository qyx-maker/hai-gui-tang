# 新版前端 · 前后端契约

> 分支 `ui-desktop-v3`。**后端先动，前端后跟。** 这份文件是给人看的索引，不是协议定义；
> 字段和消息以 `server/` 代码为准，类型以 `frontend/src/types/game.ts` 为准。
> 机器可跑的漂移检查见 `tools/ui_contract.py`。

## 医院独立班次

`/ws/night` 和普通房隔离。登录后明确声明成年才发起连接。首帧 JSON 携带登录 token 和布尔值 adult，拒绝访客和同账号重复连接。ready 仅返回本人可续玩的存档摘要。create 可带 save 分支号，join 带 code。choose 认领角色，start 由领班触发。类型见 [night/types.ts](../frontend/src/night/types.ts)。

- shift 按接收人生成，含个人 notes、tools、自己的 hurt、队友可见状态及全队共用的进度、通信和地图。move 同步姿态，correct 校正违规位移。act 携带 station、option 和 revision，服务器验证位置、朝向、阶段、道具和版本。note 仅发给操作者。
- 第一章 shift 增加 clock 和 objective。state 包括证物、照明实验、帘子、装置占用、分支和追踪位置。move 可附带缝帘人坐标 seam，追上玩家时服务器广播带新 revision 的 shift。录音机截取使用整数秒 option，其他操作用字符串。旧存档进入时补齐新字段。脚步位置用于实时同步，关键剧情动作写入存档。
- ready.saves 包含第一章未完成、第一章已完成和第二章未完成的个人分支。create.save 只接受本人分支。第一章完结派生第二章，原始 JSON 保留，无表结构迁移。第二章完结仅入库。
- 第二章沿用 move 的 x、z、yaw、pitch、low、torch。shift.map 提供走廊与门碰撞。state.chapter=2，origin / tape / cup / priority / door 记录继承条件。carrier、trapped 用岗位标识，dropped 与 source 为 [x,z] 或空数组。serial 是声音事件序号，lamp 是对应灯格，sample 与 calls 为现场字幕及最近 16 条复核记录。deadline 为服务器秒时间戳，0 表示无计时。
- act 仍需 revision。window2 / west / bed / board / end 默认空选项对应 E。board 可选 now、delay、retry、plain、cross。portable 仅本人在东尽头第三次实验后使用。end 可选 answer 或 knock。meter 可选 lift、plug、stop。第一章 family 新增 archive。延时任务按到期时的真实位置判定，单独广播 shift，不占用总机。续档重置延时、手持与被困，保留落地位置和实验进度。
- 第二章 ask 只匹配已公开事实的完整问句，其他文本标未核实，不使用聊天上下文。设备回声不写入 history。
- talk 和 ask 分开记录。询问仅在收到正式判答时入历史，失败返回 error。ping 对应 pong。断线释放岗位，末人离开销毁临时班次。night_saves 按账号和分支保存共享剧情进度，注销账号删除个人副本。普通房按原有协议运行。
- `python -m unittest tools.test_night` 使用临时 SQLite 覆盖多人动作、角色、观察与存档。`python tools/ui_contract.py` 分开检查两类连接的静态动作。

## 1. 两个人的分工

| 角色 | 范围 | 落点 |
| --- | --- | --- |
| codex | 房间状态机、WebSocket 协议、REST、数据库迁移、最终合并 | `main` |
| 我 | 前端界面、交互、类型对齐、产品提案 | `ui-desktop-v3` |

1. codex 在 `main` 上完成并推送后端。
2. 我 `git fetch` 后把 `ui-desktop-v3` rebase 到最新的 `main`。
3. 先对契约（本文件 / 类型 / 检查脚本），再写界面。
4. 后端改协议时，同一次提交里更新 `types/game.ts` 和本文件的表格。
5. 前端分支只改 `frontend/`、`docs/UI-*`、`tools/ui_contract.py`；**不碰 `server/`**。
6. 需要新字段或新消息时，先在 `jiaohu/to-codex/` 写提案，codex 合入后我再接。
   协作规则见工作区的 `jiaohu/AGENTS.md`；提案不入库，长期结论再回写本文件。

**产品定位**：不是完整商业游戏，是朋友之间能快速开一局的开源项目。
优先级：团队交互体验 > 玩法创新 > 游玩闭环 > 新老玩家体验。
“完整”不是目标，缩短“想玩”到“第一问”的距离才是。

如果 codex 一次只做后端、不接前端，请把"新增/变更的协议"写进提交说明或本文件，
否则前端只能靠读代码猜，必然对不齐。

## 2. 事实来源

| 东西 | 文件 | 说明 |
| --- | --- | --- |
| 房间状态 | `server/game.py::Room.snapshot()` | 全量广播，前端按 `round_id` / `seq` 重建 |
| 私人状态 | `server/game.py::Room.private_state()` | 只发给对应座位，别进公共快照 |
| 客户端动作 | `server/app.py::ws_endpoint()` | `type` 白名单，未知类型直接报错 |
| 服务端事件 | `server/app.py::broadcast()` 等 | `hello / entered / state / error / left / kicked / pong / prank_*` |
| REST | `server/app.py` 的 `@app.*` | 登录、房间、题库、质量验收、管理 |
| 前端类型 | `frontend/src/types/game.ts` | 字段名照抄后端，不改名 |

## 3. 客户端动作矩阵

状态：✅ 已接 / ⚠ 接了但参数不对 / ❌ 未接。

选单中 `adult=true` 的题只显示强烈内容与可展开的 `tags`，汤面留空。房内用 `state.consent` 提示，中途进房用 `adult_join.proposal`。客户端回传 `adult_reply`、确认编号 `id`、布尔 `adult` 和 `visual`。仅暗房、电梯、裁缝铺三关已确认现场的玩家可带 Bearer 凭据读取 `GET /api/scenes/{round_id}`。仅文字玩家收到 `state.findings`。强烈内容不进入跨局复盘。

全屏现场读 `card.has_scene` 与 `state.scene`。后者包含 `revision`、`objects`、`last`、`found`。近看、井口或堂屋视角、音量留在本机。公开问答按顺序合并 `state.earlier_answers` 与 `state.history` 的公开回答，`aside` 仅展示，不影响 `a` 和计分。

病区的 `state.scene.ward` 包含出生点、碰撞体、交互范围、纸面内容和现场玩家姿态。仅文字席不接收该对象、姿态事件或底图。客户端本地预测移动，服务端校验移动距离、沿途碰撞、操作距离、视线、照明和持续观察。门、帘、镜、床头灯等操作仍走 `inspect_scene`。位置包不增加现场版本，也不扣问数。

四格回放选汤读 `card.has_film`，局内读 `state.film`。只返回当前任务、可选行动、本步误选和已解锁发现，完成后才返回建议问题。提交时用 `found.length` 作步骤，过期提交不能推进。经典创作页的 `POST /api/puzzles/analyze` 试推约定见 [AI 指南](AI-GUIDE.md)。

| 界面动作 | 消息 | 后端入口 | 状态 |
| --- | --- | --- | --- |
| 进房间 / 练习 | `enter` / `tutorial` | `ws_endpoint` | ✅ / ❌（v2 还没有教程入口） |
| 准备 | `ready` | `Room.set_ready` | ✅ |
| 改房间设置 | `settings` | `store.set_room_settings` | ✅ |
| 选汤开局 | `start` | `Room.start` | ✅ |
| 投票选汤 | `vote_soup` | `_cast_room_vote` | ✅ |
| 提问 | `ask` | `Room.begin_question` | ✅ |
| 全屏现场 | `inspect_scene` | `Room.inspect_scene` | ✅ 携带 `round_id`、当前整数 `revision` 和动作 `action`。服务端校验座位、轮次、版本和物件状态，过期提交不执行。 |
| 病区走动 | `ward_pose` | `relay_ward_pose` | ✅ 带 `round_id`、米制 `x,z`、弧度 `yaw,pitch` 和布尔 `low,torch`。同局现场同伴收到 `pid,pose`，越界时本人收到 `correction`。 |
| 现场回放 | `inspect_film` | `Room.inspect_film` | ✅ 带 `round_id`、`step`、`picks`。步骤 0、1 传两个不同的底片下标（0–3），步骤 2 传一个行动下标（0–2），均为数组。 |
| 发言 | `talk` | `Room.talk` | ✅ |
| 选汤聊天 | `room_talk` | `Room.talk_in_lobby` | ✅（仅大厅，使用 `state.room_chat`） |
| 尝试完整通关 | `guess` | `Room.guess` | ✅ |
| 组队交答 | `group_answer` / `group_answer_reply` | `Room.propose_group_answer` | ✅ |
| 判讨论 | `judge_talk` | `Room.judge_talk(text)` | ⚠ 没带 `text`，后端必报"要判哪一句？" |
| 复核问答 | `review_answer` | `Room.begin_review` | ✅ |
| 领方向 | `hint` | `Room.hint` | ✅ |
| 旧桌面操作 | `table_presence`、`causal_chain`、拍桌、掀桌、投掷等 | 旧协议保留 | 新版普通房入口已撤下，混合客户端仍处理清洗和等待状态。 |
| 贴合度评估 | `answer_fit` | `Room.begin_answer_fit` | `round_id`，`version` 为自己的想法版本或 `null` 代表最近正式交答；可指向本人有揭底权限的上一碗 |
| 提交想法 | `theory_submit` | `Room.submit_theory` | ✅（`round_id`、`text`、`public`，可选 `revises`） |
| 结束个人推理 | `conclude` | `Room.conclude` | ✅（`round_id`、`confirmed: true`，可选 `text`、`public`、`revises`） |
| 经典个人结束 | `give_up` / `reveal` | `Room.give_up` | 经典兼容入口 |
| 结束本局 | `end` | `Room.end_round` | ✅ |
| 旁观 / 回来 | `watch` / `unwatch` | `Room.watch` | ✅ |
| 续局推荐 / 投票 | `next_suggest` / `next_vote` | `_suggest_next` | ✅ |
| 新人路线 | `guided_advance` / `guided_reveal` / `guided_continue` | `GuidedRoom` | ✅ |
| 机制房 | `mechanism_*` | `_mechanism_action` | ✅ |
| 移除访客 | `remove_guest` | `ws_endpoint` | — 不做：访客不移除（2026-12-04 用户定） |
| 重同步 | `resync` | `ws_endpoint` | — 不做：重连走 `enter` |
| 退出 | `leave` | `Room.leave` | ✅ |

## 4. 服务端事件

| 事件 | 前端处理 | 说明 |
| --- | --- | --- |
| `hello` | ✅ | 玩家 id / 角色 |
| `entered` | ✅ | 先切视图，再等 `state` |
| `state` | ✅ | 全量快照 + `private` |
| `error` | ✅ | 统一 toast；房间码错误有 `code` |
| `left` / `kicked` | ✅ | 回大厅 / 登录 |
| `prank_action` | ✅ | 保留兼容接收，新版不展示桌边特效 |
| `prank_defense` | ✅ | 缩壳结果回执 |
| `pong` | — | 心跳回包，`ws.ts` 内部消费 |

普通题的公开 `state.previous_round` 只有探索贡献、因果链和公开奖项。个人汤底、想法和贴合度回执只跟随本人的 `private.previous_round`。状态以 `round_id` 对齐。

## 5. REST 覆盖

自定义汤封面通过 `PUT /api/puzzles/{pid}/cover` 上传图片字节，`DELETE` 撤下。题目卡片携带 `cover_url`。专属房间图片请求沿用登录或访客令牌与房间权限。

新版头像从 `/api/me` 或当前房间成员快照读取 `avatar_url`。`PUT /api/me/avatar` 仅接受正式账号上传的图片字节，成功返回新地址。通过该地址只读取重编码后的小图。

已接：登录/注册/`/api/me`、`/api/status`、房间列表、推荐汤、房间题库、访客开关、
普通建房、质量验收、单局评价、邀请预览与加入。

`POST /api/puzzle-quality/{pid}` 的 submit 由作者发起。独立玩家经 `GET /api/trials` 选题，`POST /api/trials/{pid}` 携带版本 digest 和 open、ask、guess 或 fair 动作。强烈内容每次请求带本人同意标志 adult。编辑读取强烈内容需确认后传 `?adult=yes`。管理员账号操作只保留封禁、解封和删除。房间封禁、解封和永久删除通过 `POST /api/admin/room/{code}/{action}` 的 ban、unban、delete 操作完成。

未接（v2 仍跳经典界面）：其他模式建房 / 改房 / 关房、汤库与创作、玩家主页、好友、管理后台、反馈。
建房是“快速开局”的必经环节，另按 `jiaohu` 的提案处理，不在这里先做。

## 6. 已知不对齐（按优先级）

1. **`judge_talk` 永远失败**：`App.vue:96` 只发类型，不带 `text`。按钮应取当前讨论原文，
   并带上 `round_id`（后端按文本判重、记次）。
2. **设计稿有、后端没有**：`docs/shot-ui-v2-desk.png` 的"讨论倒计时 / 阶段流程 / 发言队列"
   不在 `Phase`（只有 `lobby / playing / revealed`）里。不要照图实现。
3. **`/` 仍是旧前端**：新前端只挂 `/preview/`。要不要切默认入口是产品决定，单独讨论。
4. **v2 只覆盖核心玩法**：建房、题库、创作、档案、管理、反馈仍在 `web/`；`PLAY.md` 写的
   “大厅新手教程”在 v2 也没有入口，只是后端有 `tutorial`。
5. **访客不移除**：不做 `remove_guest` 入口。访客自行离开或到期，房主不提供踢人 UI。
   后端保留该消息不影响前端。

## 7. 验收

```bash
cd frontend && npm run build          # vue-tsc + vite
python3 tools/ui_contract.py          # 协议漂移检查（见下）
```

浏览器流程至少走：登录 → 大厅 → 进房 → 准备 → 选汤 → 提问 → 交答 → 揭底 → 续局 → 退房。

## 8. 下一步（前端工作包，按依赖排序）

1. **契约收口**：类型与快照逐字段对齐。
2. **把核心玩法补完整**：新人路线/教程入口、第一问引导、续局/推荐的可视化。
3. **一局闭环**：揭底后的复盘卡（团队推理路径、贡献、漏掉的线索）。
4. **团队交互**：谁还没问过、假设板、接力等 `jiaohu` 里已提案的机制。
5. **迁移剩余页面**：建房、汤库/创作、个人主页、管理后台、反馈。
6. **桌面输入**　全屏现场只适配电脑端鼠标和键盘。
7. **视觉打磨**：沿用雨夜推理室 token，去掉设计稿里后端不存在的阶段。

具体做哪一块，等 codex 这一轮的后端范围确定后再排。
