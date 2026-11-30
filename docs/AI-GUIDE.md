# 接手的模型先读这个

> 你可能是 Claude、Codex、Cursor、Copilot 或别的模型。这份文件是本项目的**主线定义**。
> 动手前先读完，再看一遍 `docs/DEVLOG.md` 的最新一条。**偏离这里写下的约束，等于把这个项目做废。**
>
> 文件名说明：`AGENTS.md` 会被某些工具自动注入上下文，写入需要额外授权，所以正式版本放在这里。
> 如果你需要自动加载，把本文件复制成 `AGENTS.md` 即可——**复制前确认内容一致，以本文件为准**。

---

## 1. 这个项目是什么

一个**多人实时联机的海龟汤（情境猜谜）Web 游戏**。真人注册登录、进房间、轮流提问，大模型当主持人。

主持人的职责不是"讲故事"，是**裁判 + 教练**：

- 只回答 `是 / 否 / 无关 / 一半对`
- 给每个人的提问打分（0–3）
- 点评**问法**，不点评答案
- 在不泄底的前提下纠偏

## 2. 安全红线（优先级高于一切功能）

`.env` 里有用户的 API 密钥和管理员密码。

- **不要读取 `.env`**。不要 `cat`、不要打开它、不要写脚本解析它、不要"看一下格式对不对"。
- **不要把密钥写进任何地方**：代码、注释、测试、示例、文档、日志、commit message、回复里。
- **不要把密钥放进 LLM 的 prompt 或上下文**。
- 不要为了调试把 `get_api_key()` 的返回值打印出来。要看配置状态用 `config.status()`，
  它只返回 `llm_ready / model / base_url / key_source / register_open / admin_configured`。
- **`HAIGUITANG_ADMIN_PASSWORD` 同样是密钥**：不读、不打印、不复述。
  要验证管理员能登录，用 `tools/auth_test.py` 的临时账号，或让脚本自己从 `.env` 读。
- 需要真实调用就跑 `python3 smoke.py --llm`，让它自己从环境读取。
- 密钥没配，**告诉用户自己去 `.env` 填**，不要代填、不要猜。
- `.env` 在 `.gitignore` 里，`.env.example` 只放占位符。

配置只允许从两处读：环境变量，或**项目根**的 `.env`。**不允许读项目之外的任何文件**。

## 3. 设计主线（不要擅自改）

### 3.1 四值回答 + 代码兜底

`server/host.py` 里 `ALLOWED_ANSWERS = ("是", "否", "无关", "一半对")`。
模型输出后再过 `_sanitize()`：白名单、分数夹紧、**泄底词过滤**。

改 prompt 可以，**删 `_sanitize()` 不行**。模型不可信，兜底必须在代码里。

### 3.2 点评的是问法，不是答案

`comment` 只许谈：复合问句 / 带假设 / 指代模糊 / 封闭不了 / 问错层。
`coach` 只给层面和形式，**永远不给内容**。

这是用户最在意的功能，原话：*"不是引导向正确答案，而是针对玩家的问题进行深一层或者纠偏，比如想对了但问得不好这种。"*

任何改动让 `coach` 说出汤底里的事实，都算事故，不算"更贴心"。

### 3.3 汤面必须能推出汤底

每碗汤的 `facts` 是关键事实，主持人用它算进度、判分。
汤面必须给每个 fact 留一个可问出来的钩子（一个名词、一个数字、一个动作）。

自查标准见 `docs/DEVLOG.md` 的「可推性五测」。**加新汤必须过这五条**，否则就是只有作者知道答案的假谜题。

### 3.4 题库按机制分型

六种类型：物理机制 / 身份错位 / 语义陷阱 / 数字诡计 / 红汤现场 / 人心长期行为。

**「人心长期行为」是限额类，每套最多 1 碗。** 这一型最好写，也最容易把题库写成同一碗汤换皮——用户明确抱怨过。

### 3.5 房间常驻，退出的只是这一局

状态分 `lobby / playing / revealed`，玩家身份独立于局面。

- 房主在局内点「回房间」= 结束本局回大厅，**人留在房间**
- 其他玩家点「退出本局」= 旁观，座位保留
- 只有在大厅点「离开房间」才回房间列表

**不要**改回"点退出就踢回登录页"，这是用户明确纠正过的。
房主掉线必须交棒（`transfer_host`），否则全房卡死。

### 3.6 轮转制

服务端按 `order` 轮转，`watching` 和 `offline` 自动跳过。不要改成自由抢问，除非用户明确要求；抢答只走「我要说答案」。

### 3.7 账号与权限（v0.3 起）

- 角色：`admin` / `player`；用户状态：`pending / active / banned / rejected`。
- **账号默认由管理员创建**（管理面板「新建账号」，建完直接 active）。
  自助注册默认关闭（`HAIGUITANG_ALLOW_REGISTER` 默认 `0`）；
  打开后仍走 pending 审核，**不要**因为"方便"改成自动通过。
- **建房一律 pending**（管理员建的直接 `active`）。未批准的房，除 admin 外**任何人不许进**，
  **包括房主自己**——需求原话是"需要管理员同意才可以创建成功"。
- 封禁 = 状态置 `banned` + 删除该用户所有会话 + 断开在线 WebSocket。
- 删除账号 = 踢出 → 删会话 → 删他名下的房间 → 删账号；**用量记录保留**（审计用）。
- 管理员不能删除/封禁自己。
- **管理员只能由 `.env` 初始化**。绝对不要实现"第一个注册的人自动成为管理员"——
  服务一旦暴露公网，那个人可能是陌生人。
- 管理员同时是玩家，同一账号两套能力，不做互斥。
- 密码用 PBKDF2（200k 轮加盐），**不要改成明文或弱哈希**；会话过期 7 天。
- **管理员密码可以不配**：`.env` 里留空时，首次启动生成随机密码，
  只写服务端日志 + `data/admin_password.txt`（600）。
  **绝对不能**通过任何 HTTP 接口把初始密码返回出去——那等于把它挂在公网上。
- 用户自助改密码走 `POST /api/me/password`（`old_password` + `new_password`），
  旧密码必须校验，不允许管理员"直接重置别人的密码"（目前没做）。
- 部署时数据库的库/账号/密码由 compose 环境变量自动创建，MySQL 端口不对外暴露。
  不要把 MySQL 的 3306 映射到宿主机。

### 3.10 自定义汤（v0.5 起）

- 用户加的汤**只进数据库**（`puzzles` 表，`source='custom'`），
  绝不写回 `puzzles.py`——那是内置题库，改了影响所有人。
- 加汤只要汤面 + 汤底。其余参数（类型 / 清红 / 难度 / 问数 / facts / 禁词）
  由 `host.ANALYZE_PROMPT` 先判断，**用户可任意覆盖**，包括把问数调到 15。
- **判断只看汤底**（v0.6）。汤面只用于：① 禁词过滤（汤面已出现的词不算泄）
  ② 完整性提醒。不要退回到"汤面+汤底一起判"——很多汤的汤面故意什么都不说。
- **浑浊直接拒收**（v0.6）：汤底太短、与汤面无关、只有情绪、依赖未提及的设定、
  自相矛盾 → 返回 `{"muddy": true, "reason": ...}`，接口 400，
  文案「汤底太浑浊 喝不下去～ 无法判断。。。」+ 原因。别让它降级成"凑合能用"。
- **私有是默认**：`status='private'`，只有 `owner_id` 和管理员能用；
  作者可以切到 `status='active'` 公开给所有人（`POST /api/puzzles/{id}/visibility`）。
- 内置汤：`status='active'`、`source='builtin'`、`owner_id=NULL`，
  所有人可用，且**不可删、不可改**。
- 能不能用某碗汤统一走 `store.can_use_puzzle()`；
  WS 的 `start` 必须校验，不能只靠前端不显示。
- 汤底只能通过 `GET /api/puzzles/{id}` 给作者/管理员（回填编辑用），
  `public_card()` 永远不含 `truth`。
- `facts` 必须是**陈述句**（不是问句）——它会被直接拼进主持人 prompt，
  写成问句会让主持人误判"这条已经被问过"。
- 汤多了列表要分组 + 搜索（v0.6）：我加的 / 内置 / 大家加的。

### 3.8 用量必须记账（v0.3.1 起）

用户放公网的核心诉求之一是"知道谁在烧我的额度"。所以：

- 每次 `judge_answer` / `judge_guess` 都要 `store.log_usage()`，记 user_id、房间、问题、答案、token。
- token 从 `resp.usage` 取；**取不到就记 0，但不能因此抛异常**——记账不能影响问答。
- `smoke.py` 会写 `usage_log`，所以它必须用临时库（`HAIGUITANG_DB`），别污染真实数据。
- 不要为了"省事"把记账挪到后台异步队列——现在量级下同步写 SQLite 足够，且不会丢。

### 3.9 数据库（v0.4 起）

- `server/store.py` 用 **SQLAlchemy Core**，一套代码同时支持 SQLite 和 MySQL。
  连接串来自 `HAIGUITANG_DATABASE_URL`（留空 = `sqlite:///data/app.db`）。
- **不要把房间的实时状态搬进库**。用户说过"加数据库减轻内存压力"——这个说法是错的，
  不要顺着实现：实时状态（在线、轮转、历史、预算）必须在进程内，走库只会更慢且需要分布式协调。
  数据库负责持久化、备份、共享和后台管理。
- 表定义都在 `store.py`，`initialize()` 自动 `create_all`。**没有迁移工具**，
  改表结构要自己写 ALTER（或重建库）。
- 题库以**数据库**为准，`server/puzzles.py` 只是首次的种子数据（表空才导）。
  不要在业务代码里再直接读 `puzzles.PUZZLES`。
- 部署：`Dockerfile` + `docker-compose.yml`。**uvicorn 不加 `--workers`**（同上）。
  `.env` 和 `data/` 在 `.dockerignore` 里，不会进镜像。

## 4. 代码约定

- Python 3.11+，`from __future__ import annotations`，类型注解。
- 前端：单页 + 原生 JS + 一个 CSS，**不引入构建工具、不引入框架**。刻意的：用户要能直接打开改。
- 用户输入渲染一律 `textContent` / `createElement`，**不用 `innerHTML` 拼用户内容**。
- 房间状态全量广播（`snapshot()`），前端靠 `seq` 做增量渲染。别为"优化"改成增量推送。
- CSS 选择器注意作用域：`main{...}` 这种全局规则会污染多个视图（踩过），优先用 `#app main`。
- 注释和面向用户的文案用中文。

## 5. 文件地图

```
server/app.py      FastAPI + WebSocket；路由、鉴权、广播、连接池
server/auth.py     登录、会话校验、失败限流
server/store.py    SQLite：用户 / 房间 / 会话 / 审计
server/game.py     房间状态机：轮转、预算、评分、旁观、揭底、回大厅
server/host.py     主持人：prompt、JSON 约束、后处理、猜底判定
server/puzzles.py  题库（加汤只改这里）
server/config.py   配置：环境变量 + 项目内 .env
web/               前端（index.html / app.js / style.css）
smoke.py           离线自检；--llm 时真调一次
tools/             认证测试、多人联机测试、headless 浏览器驱动、密钥扫描
docs/              想法、日志、路线图
```

协议（客户端 → 服务端）：`enter / start / ask / guess / hint / pass / reveal / end / watch / unwatch / leave / resync`
服务端 → 客户端：`hello / entered / state / thinking / error / left / kicked`

WebSocket 连接需要 `?token=<会话 token>`；`enter` 要带 `room` 和 `password`。

## 6. 改完必须验证

```bash
python3 smoke.py                    # 不花 token：题库/后处理/房间流程/退出旁观/故障
python3 smoke.py --llm              # 真调一次，验四值不漂
python3 tools/auth_test.py          # 注册/审核/建房审批/踢人/封禁/口令（自动起临时服务+临时库）
python3 tools/multiplayer_test.py   # 需服务已启动 ./run.sh
python3 tools/check_secrets.py      # 提交前扫密钥和本机路径
```

前端改动另外跑浏览器路径（`tools/cdp_auth.py` / `cdp_drive.py` / `cdp_back.py` / `cdp_leaving.py`，
需 `--remote-debugging-port=9222` 的 headless Chrome），或手动点一遍。

**只改 prompt 也算改逻辑**，必须跑 `--llm` 那档。

## 7. 踩过的坑

| 坑 | 现象 | 修法 |
|---|---|---|
| `display:grid` 覆盖 `hidden` | 登录页永远盖在游戏上 | 全局 `[hidden]{display:none!important}` |
| 全局 `main{display:grid}` | 房间列表/管理面板被套成两列 | 用 `#app main` 限定作用域 |
| `prompt()` / `confirm()` | 移动端、内嵌浏览器不可靠 | 页内二次确认 / 内联输入 |
| `offline_since = 0` | `if p.offline_since` 把 0 当 False | 用 `is not None` |
| monkeypatch 泄漏 | 后面的"真实调用"跑的是假数据 | `finally` 恢复原函数 |
| 房主掉线 | 没人能选汤/揭底 | `transfer_host()` |
| `entered` 与 `state` 顺序 | 前端还没切视图就收到状态，或测试等不到 | 先发 `entered` 再 broadcast |
| 房主能进未批准的房 | 与"需管理员同意"的需求冲突 | 只有 admin 能进 `pending` 房间 |
| 汤面含 `forbidden` 词 | 提前泄底 | `smoke.py` 有断言，别绕过 |
| 缓存 `.env` 但文件后创建 | 进程内永远读不到 | 按 mtime 失效 |

## 8. 关于"更贴心"的诱惑

这个项目的难点不是功能，是**分寸**：

- 不要给免费提示。提示花 2 问，方向花 2 问——**成本是游戏的一部分**。
- 玩家卡住时不要递答案，指出"卡在哪个层面"。
- 不要给每句话加鼓励。"很棒！""接近了！"会破坏裁判的中立。
- 不要为了过测试改断言。先判断：是断言过时，还是行为真的坏了？
- 不要为了"操作方便"放宽权限（自动批准注册、自动通过建房、管理员免审）。
  用户把服务放公网就是为了挡住陌生人。

## 9. 改动流程

1. 读 `docs/DEVLOG.md` 最新一条，了解上一轮为什么那么改。
2. 小步改，一次一件事。
3. 跑第 6 节的验证。
4. 在 `docs/DEVLOG.md` **最上方**追加一条：日期 / 动机 / 改了什么 / 验证结果 / 遗留。
5. 要改第 3 节的主线约束，**先跟用户确认**，并同步更新本文档。

---

**最后一句**：这个项目已经能跑通、能玩、能放公网。你的任务通常是"让它更好"，不是"让它更大"。加东西前先确认现有行为是对的。
