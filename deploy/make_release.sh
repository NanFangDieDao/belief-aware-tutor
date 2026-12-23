#!/usr/bin/env bash
# 生成发布包（DOC-11 第 3 节）：仓库当前提交的全部文件 + 前端构建结果，服务器上只需要 Python，不需要 Node。
# 用法（仓库根目录下，需要 Node 20 与 git）：deploy/make_release.sh            输出 dist-release/bat-<提交号>.tar.gz
# 包里的 RELEASE 写版本号、提交号与打包时间（R16-09）；后端与前端版本号不一致时拒绝打包。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "工作区有未提交的修改，请先提交再打包。" >&2
  exit 1
fi
REV="$(git rev-parse --short HEAD)"
VER="$(sed -n "s/^__version__ = '\(.*\)'$/\1/p" backend/app/__init__.py)"
PKG="$(sed -n 's/^  "version": "\(.*\)",$/\1/p' frontend/package.json)"
if [ -z "$VER" ] || [ "$VER" != "$PKG" ]; then
  echo "后端版本（$VER）与前端 package.json（$PKG）不一致，请先改成一致再打包。" >&2
  exit 1
fi
OUT="$ROOT/dist-release"
mkdir -p "$OUT"
(cd frontend && npm ci --no-audit --no-fund && npm run build)
TMP="$(mktemp -d)"
git archive --format=tar --prefix=bat/ HEAD | tar -x -C "$TMP"
cp -r frontend/dist "$TMP/bat/frontend/dist"
# RELEASE（R16-09）：版本号、提交号、打包时间各一行，app.cli check 据此显示并与程序版本核对
printf 'version=%s\ncommit=%s\nbuilt=%s\n' "$VER" "$REV" "$(TZ=Asia/Shanghai date '+%Y-%m-%d %H:%M')" > "$TMP/bat/RELEASE"
tar -czf "$OUT/bat-$REV.tar.gz" -C "$TMP" bat
rm -rf "$TMP"
echo "发布包：$OUT/bat-$REV.tar.gz（版本 $VER）"
