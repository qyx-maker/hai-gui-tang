# 海龟汤 · 好友推理派对

**问出一条线索，和朋友把真相连起来。**

展厅已经闭馆，值班员关掉了所有灯，走廊尽头却多出了一条光带。你会从哪里问起？

[打开新版试玩](https://45.205.18.78:9818/preview/) · [三步开局](#三步开局) · [本地快速开始](#本地快速开始)

![新版海龟汤推理桌，四张线索卡用红线串成起因、行动、机制和结果，右侧显示 AI 问答](docs/shot-preview-causal-desktop.png)

*新版实机截图，使用演示题。*

## 这桌怎么玩

- **同桌追问。** 普通房最多 10 人。大家可以并行向 AI 主持提问，收到「是／否／无关／一半对」的裁决，也可以请主持复核、和队友共同交答。
- **把证据摆上桌。** 从已确认线索收录证据，归入起因、行动、机制、结果，给每条红线写下推理依据。全桌实时共编，掉线回来还能接着推，局末可以回看提交版本和队友贡献。
- **一桌投票，接着玩。** 普通房投票开局，揭底后继续投下一碗。第一次可以走三碗新人路线。想分头调查，就进 2–5 人机制房，查物件、与角色对话、分享证物。

题库内置 48 碗原创正式汤、6 碗练习和 2 碗机制汤。新版大厅的「好汤推荐」展示通过 AI 质量审查和真人试玩审核的题目。

<details>
<summary>看手机上的推理桌</summary>

![手机新版推理桌，四个推理阶段纵向排列，通过红线连接](docs/shot-preview-causal-mobile.png)

</details>

## 三步开局

1. **叫朋友入座。** 已有房间的玩家凭房间码加入，房主也可以开启访客、分享邀请链接。首次创建房间到经典界面，正式账号和普通玩家建房需要审批。
2. **投票选汤。** 打开新版 `/preview/` 进房，点「选汤投票」。全员投完或倒计时结束后，最高票自动开局。
3. **开始推理。** 从一个反常细节问起，把公开线索连成因果链，再独自或约队友交答。揭底后，留在原房间投下一碗。

## 本地快速开始

需要 Python 3.12、Node.js 22 和可用的主持模型 API 密钥。在项目根目录运行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
test -f .env || cp .env.example .env
```

在 `.env` 填写 `HAIGUITANG_API_KEY`、`HAIGUITANG_ADMIN_USER` 和 `HAIGUITANG_ADMIN_PASSWORD`，运行 `./run.sh`，打开 [本机新版](http://127.0.0.1:8000/preview/)。经典界面入口是 `/`。

## 文档

- **玩家** · [玩法、计分与复盘](docs/PLAY.md) · [机制汤创作](docs/MECHANISM-SOUP.md#网站内创作机制汤)
- **管理** · [本地配置与账号管理](docs/LOCAL-SETUP.md) · [题库质量验收](server/PUZZLE-STANDARD.md#库存验收与发布) · [部署与回滚](docs/DEPLOY_ROCKY.md)
- **开发** · [新版前端交接](docs/UI-V2-HANDOFF.md) · [项目交接](docs/HANDOFF.md) · [路线图](docs/ROADMAP.md) · [开发日志](docs/DEVLOG.md)
