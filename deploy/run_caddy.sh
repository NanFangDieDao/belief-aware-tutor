#!/usr/bin/env bash
# 由 supervisord 启动（R16-19，DOC-11 第 8 节）：deploy/.env 里 BAT_CADDY=1 时运行 Caddy。
# 未启用时等 5 秒（超过 startsecs）再以 0 退出，状态显示 EXITED、不重启；配置缺项时立即以 2 退出，几次重试后显示 FATAL。
# 证书和 Caddy 自己的配置放在数据目录 $BAT_DATA_DIR/caddy 下，换发布目录不丢证书（同一 IP 每 7 天最多签 5 张）。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$HERE/.env"
set +a
if [ "${BAT_CADDY:-0}" != "1" ]; then
  echo "$(date '+%F %T') 未启用（BAT_CADDY=${BAT_CADDY:-0}）"
  sleep 5
  exit 0
fi
if [ -z "${BAT_PUBLIC_HOST:-}" ]; then
  echo "$(date '+%F %T') BAT_CADDY=1 但没有填 BAT_PUBLIC_HOST（服务器公网 IP）" >&2
  exit 2
fi
CADDY="${BAT_CADDY_BIN:-/usr/local/bin/caddy}"
if [ ! -x "$CADDY" ]; then
  echo "$(date '+%F %T') 找不到 Caddy：$CADDY" >&2
  exit 2
fi
DIR="${BAT_DATA_DIR:-/root/bat-data}/caddy"
mkdir -p "$DIR/data" "$DIR/config"
export XDG_DATA_HOME="$DIR/data" XDG_CONFIG_HOME="$DIR/config"
export BAT_PUBLIC_HOST BAT_PORT="${BAT_PORT:-8000}"
exec "$CADDY" run --config "$HERE/Caddyfile.ip" --adapter caddyfile
