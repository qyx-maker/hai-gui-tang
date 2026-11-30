#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"

if [ -z "${HAIGUITANG_API_KEY:-}" ] && [ -z "${DEEPSEEK_API_KEY:-}" ]; then
  echo "· 未设置 HAIGUITANG_API_KEY，将尝试读取本机 Hermes 的 .env"
fi

LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")
echo ""
echo "  本地：http://127.0.0.1:${PORT}"
[ -n "$LAN_IP" ] && echo "  局域网：http://${LAN_IP}:${PORT}  （朋友用这个）"
echo ""

exec python3 -m uvicorn server.app:app --host 0.0.0.0 --port "$PORT" --reload
