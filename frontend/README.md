# 新版登录预览

Vue、TypeScript 和 Vite。设计沿用用户提供的登录参考图和 UI 规范。左侧用 CSS 裁切参考图里的调查室场景，登录和注册页签、按钮、输入框及交互状态由页面控件实现。

## 本地预览

先按[本地运行指南](../docs/LOCAL-SETUP.md)在 8000 端口启动游戏后端，再运行：

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

打开 Vite 输出的 `/preview/` 地址。使用正式账号登录，或将邀请链接的路径改为 `/preview/` 并保留房间码和片段。登录与入房沿用现有接口，成功后同源接回经典大厅或房间。

## 让 FastAPI 提供预览

```bash
npm --prefix frontend run build
```

重启本地后端后，从同一个端口访问 `/preview/`。经典版仍走 `/`。预览构建产物可直接移除，经典入口和原有发布构建继续使用 `web/`。

两种规则模式的实现合同见[普通房规则模式方案](../docs/RULE-MODES.md)。
