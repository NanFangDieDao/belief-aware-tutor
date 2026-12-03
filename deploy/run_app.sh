#!/usr/bin/env bash
# 由 supervisord 启动（DOC-11）：读取 deploy/.env，在 backend 目录下以单进程运行应用。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$HERE/.env"
set +a
cd "$HERE/../backend"
exec "${BAT_PYTHON:-python3}" -m uvicorn app.main:app --host "${BAT_HOST:-0.0.0.0}" --port "${BAT_PORT:-8000}" \
  --workers 1 --no-access-log --timeout-graceful-shutdown 20
