#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
if [[ ! -f frontend/dist/index.html ]] || [[ -n "$(find frontend/src frontend/public frontend/index.html frontend/package-lock.json frontend/vite.config.ts -newer frontend/dist/index.html -print -quit)" ]]; then
  [[ -x frontend/node_modules/.bin/vite ]] || npm --prefix frontend ci
  npm --prefix frontend run build
fi

if [ -z "${HAIGUITANG_API_KEY:-}" ] && [ -z "${DEEPSEEK_API_KEY:-}" ]; then
  echo "· 未设置 HAIGUITANG_API_KEY，将尝试读取项目内 .env"
fi

ADMIN_USER=$(grep -E '^HAIGUITANG_ADMIN_USER=' .env 2>/dev/null | head -1 | cut -d= -f2- || true)
LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")

echo ""
echo "  本地：http://127.0.0.1:${PORT}"
[ -n "$LAN_IP" ] && echo "  局域网：http://${LAN_IP}:${PORT}"
echo ""
if [ -n "$ADMIN_USER" ]; then
  echo "  管理员账号：${ADMIN_USER}"
  echo "  密码：见 .env 里的 HAIGUITANG_ADMIN_PASSWORD（不在这里打印）"
else
  echo "  ⚠ 没有配置管理员。请在 .env 里设 HAIGUITANG_ADMIN_USER / HAIGUITANG_ADMIN_PASSWORD"
fi
echo ""

# 只监视 server/：改 tools/ 下的测试脚本不该把服务重启掉
exec python3 -m uvicorn server.app:app --host "${HOST:-0.0.0.0}" --port "$PORT" --reload --reload-dir server
