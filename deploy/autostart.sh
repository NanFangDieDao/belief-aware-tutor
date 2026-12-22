#!/usr/bin/env bash
# 开机自启（R16-09，DOC-11 第 6 节）：由 cron 的 @reboot 调用，也可以手动运行。
# supervisord 已在运行时什么也不做；没有运行时清掉上次关机留下的 pid 与 socket，再启动（它会拉起应用与备份两个进程）。
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$HERE/.env"
set +a
BIN="$(dirname "${BAT_PYTHON:-/root/bat-venv/bin/python}")"
SD="$BIN/supervisord"
[ -x "$SD" ] || SD="$(command -v supervisord || true)"
if [ -z "$SD" ]; then
  echo "$(date '+%F %T') 找不到 supervisord（应在 $BIN 下）" >&2
  exit 1
fi
PID="$HERE/run/supervisord.pid"
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null && grep -q supervisord "/proc/$(cat "$PID")/cmdline" 2>/dev/null; then
  echo "$(date '+%F %T') supervisord 已在运行（pid $(cat "$PID")）"
  exit 0
fi
rm -f "$PID" "$HERE/run/supervisor.sock"
if "$SD" -c "$HERE/supervisord.conf"; then
  echo "$(date '+%F %T') 已启动 supervisord（$SD）"
else
  echo "$(date '+%F %T') supervisord 启动失败，看 $HERE/run/supervisord.log" >&2
  exit 1
fi
