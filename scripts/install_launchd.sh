#!/usr/bin/env bash
# 把 ops/launchd/ 的作业模板填成本机绝对路径，装到 LaunchAgents（2026-12-22）。
# 公开仓库只放模板：__REPO_ROOT__＝主工作区，__HOME__＝主目录。模板不能直接 cp 安装。
#
# 用法：scripts/install_launchd.sh [--out <目录>] [<作业> …]      只生成并显示与已装的差异，不碰 LaunchAgents
#       scripts/install_launchd.sh --install (--all | <作业> …)   写入有差异的，并（重新）装载这几份
#   <作业> 写 day.brief 或 com.nutmeg.day.brief；不写＝全部。预览退出码：0 全部一致，1 有差异。
#   --install 会重启正在跑的常驻作业（agent、decision.web）；与已装一致且已装载的不动。
# 装载是 Jun 的行权门：没有他当次的明确要求，不许加 --install。
set -euo pipefail
cd "$(dirname "$0")/.."

# 作业一律跑在主工作区：从别的 git 工作区运行本脚本，填的也是主工作区的路径
REPO_ROOT=$(cd "$(git rev-parse --git-common-dir)/.." && pwd -P)
TARGET=$HOME/Library/LaunchAgents
usage() { sed -n '5,8p' "$0" >&2; exit 2; }

install=0 all=0 out="" labels=""
while [ $# -gt 0 ]; do
  case "$1" in
    --install) install=1 ;;
    --all) all=1 ;;
    --out) [ $# -ge 2 ] || usage; out=$2; shift ;;
    -*) usage ;;
    *) labels="$labels com.nutmeg.${1#com.nutmeg.}" ;;
  esac
  shift
done
if [ "$install" = 1 ] && [ "$all" = 0 ] && [ -z "$labels" ]; then
  echo "--install 要点名作业，或写 --all" >&2; exit 2
fi
if [ "$all" = 1 ] || [ -z "$labels" ]; then
  labels=$(cd ops/launchd && ls com.nutmeg.*.plist | sed 's/\.plist$//')
fi
# 路径会进 sed、XML 和不带引号的 shell 命令：有特殊字符就停，不猜怎么转义
case "$HOME$REPO_ROOT" in
  *[!A-Za-z0-9/._-]*) echo "主目录或仓库路径含特殊字符，不生成：$HOME ｜ $REPO_ROOT" >&2; exit 2 ;;
esac

if [ -z "$out" ]; then
  out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
fi
mkdir -p "$out"
if [ "$(cd "$out" && pwd -P)" = "$(cd "$TARGET" 2>/dev/null && pwd -P)" ]; then
  echo "--out 不能是 LaunchAgents：安装走 --install" >&2; exit 2
fi

# 先全部生成、全部检查，再谈安装
for label in $labels; do
  src=ops/launchd/$label.plist
  [ -f "$src" ] || { echo "没有这份模板：$src" >&2; exit 2; }
  sed -e "s|__REPO_ROOT__|$REPO_ROOT|g" -e "s|__HOME__|$HOME|g" "$src" > "$out/$label.plist"
  if grep -q '__[A-Z_]*__' "$out/$label.plist"; then
    echo "$label：还有没填的占位符" >&2; exit 2
  fi
  python3 -B -c 'import plistlib,sys; plistlib.load(open(sys.argv[1],"rb"))' "$out/$label.plist"
done

changed=0
for label in $labels; do
  new=$out/$label.plist cur=$TARGET/$label.plist same=1
  if [ ! -f "$cur" ]; then
    same=0; echo "未安装  $label"
  elif ! cmp -s "$cur" "$new"; then
    same=0; echo "有差异  $label"; diff -u "$cur" "$new" || true
  else
    echo "一致    $label"
  fi
  [ "$same" = 1 ] || changed=1
  [ "$install" = 1 ] || continue

  loaded=0; if launchctl list "$label" >/dev/null 2>&1; then loaded=1; fi
  if [ "$same" = 1 ] && [ "$loaded" = 1 ]; then continue; fi
  if [ "$loaded" = 1 ]; then launchctl unload "$cur"; fi
  mkdir -p "$TARGET"
  if [ "$same" = 0 ]; then cp "$new" "$cur"; fi
  launchctl load "$cur"
  # load 失败时退出码也可能是 0：以 list 为准
  launchctl list "$label" >/dev/null 2>&1 || { echo "装载失败：$label" >&2; exit 1; }
  echo "已装载  $label"
done
[ "$install" = 1 ] || exit "$changed"
