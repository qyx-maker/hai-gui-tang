# 新版海龟汤前端

Vue、TypeScript 和 Vite。生产入口为 `/` 和 `/preview/`，覆盖房间投票、普通汤与机制汤、多人因果链及题库验收。

《空床费》在电脑端按需加载 Three.js，需 WebGL 2。操作见[第一人称病区](../docs/PLAY.md#第一人称病区)。仅文字席沿用问答界面。

## 本地开发

按[本地运行指南](../docs/LOCAL-SETUP.md)在 8000 端口启动后端，再运行：

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

打开 Vite 输出的 `/preview/` 地址。Vite 会将游戏 API 和 WebSocket 转给本地后端。可以直接用正式账号登录或打开新版房主分享的访客邀请。

## 生产构建

```bash
npm --prefix frontend run build
```

构建后启动 FastAPI，访问同一端口的 `/preview/`。Docker 镜像构建包含此步骤。根路径返回同一份 HTML。静态资源基址仍为 `/preview/`，旧邀请无需重发。

目录、功能边界和验收入口见[新版前端交接](../docs/UI-V2-HANDOFF.md)。
