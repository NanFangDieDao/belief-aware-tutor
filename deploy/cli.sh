#!/usr/bin/env bash
# 带上 deploy/.env 的配置运行后端命令（DOC-11）。例：deploy/cli.sh -m app.cli check
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$HERE/.env"
set +a
cd "$HERE/../backend"
exec "${BAT_PYTHON:-python3}" "$@"
