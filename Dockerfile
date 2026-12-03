# 前端先单独打一版：Node 只在构建阶段出现，不进最终镜像
FROM node:22-slim AS web
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server ./server
COPY web ./web

# 新版桌面端（Vue + Vite）。app.py 只在 dist/index.html 存在时才挂 /preview，
# 所以这一行缺失时新版页面是 404、旧界面 / 照常——不会把线上搞挂。
COPY --from=web /build/dist ./frontend/dist

EXPOSE 8000

# 必须单进程：房间的实时状态在内存里，多 worker 会分裂成互不相通的房间
CMD ["python", "-m", "uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--log-level", "warning"]
