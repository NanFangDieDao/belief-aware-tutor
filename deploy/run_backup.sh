#!/usr/bin/env bash
# 由 supervisord 启动（DOC-11）：每日数据库备份守护进程。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$HERE/.env"
set +a
cd "$HERE/../backend"
exec "${BAT_PYTHON:-python3}" tools/backup.py loop
