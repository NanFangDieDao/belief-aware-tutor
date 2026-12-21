#!/usr/bin/env bash
# 登记开机自启（R16-09，DOC-11 第 6 节）：往当前用户的 crontab 加一行 @reboot，重复运行只保留一行。
# 用法：/root/bat/deploy/install_autostart.sh            去掉：/root/bat/deploy/install_autostart.sh --remove
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if ! command -v crontab >/dev/null; then
  echo "没有 crontab，先安装：apt-get install -y cron" >&2
  exit 1
fi
# 发布包升级时整个目录会被换掉，这里登记的是固定路径下的脚本，换目录后不用重新登记
LINE="@reboot sleep 20 && $HERE/autostart.sh >> $HERE/run/autostart.log 2>&1"
CUR="$(crontab -l 2>/dev/null | grep -v 'deploy/autostart.sh' || true)"
if [ "${1:-}" = "--remove" ]; then
  printf '%s\n' "$CUR" | sed '/^$/d' | crontab -
  echo "已去掉开机自启。"
  exit 0
fi
{ printf '%s\n' "$CUR" | sed '/^$/d'; echo "$LINE"; } | crontab -
echo "已登记开机自启："
crontab -l | grep 'deploy/autostart.sh'
