#!/usr/bin/env bash
# 本机启动。可选 .env 提供工作台 prompt 模式用的 provider key（聊天模型的 key 在 config.json 里）
cd "$(dirname "$0")"
if [ -f .env ]; then
  set -a; source .env; set +a
fi
PORT="${PORT:-5200}"
PY="python3"
[ -x .venv/bin/uvicorn ] && exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --reload
exec $PY -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --reload
