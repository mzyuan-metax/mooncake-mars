#!/usr/bin/env bash
# install_deps.sh — mooncake-mars Python 运行依赖离线安装（air-gapped 感知）。
#
# 用法：
#   bash mars/scripts/install_deps.sh [wheelhouse-dir]
#
# 行为：
#   - 在真卡机上：pip install --no-index --find-links <wheelhouse> -r
#     mars/requirements.txt（wheelhouse 缺省为常见 closure 目录探测）；
#   - 本地（有网）环境：直接 pip install -r（按精确版本）。
#
# 核心传输测试不依赖本脚本所列包（仅 CLI/包级面模块需要）。
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REQ="$HERE/../requirements.txt"
VENV=${MOONCAKE_VENV:-$HOME/venv-mooncake}
PIP="$VENV/bin/pip"
[ -x "$PIP" ] || PIP=pip

WHEELHOUSE="${1:-}"
if [ -z "$WHEELHOUSE" ]; then
    # 探测常见离线 wheelhouse closure 目录（真卡机多工作线布局）
    for d in /home/test/*wheelhouse*/closure /home/test/pkgs/*/closure; do
        if [ -d "$d" ] && ls "$d"/aiohttp-*.whl >/dev/null 2>&1; then
            WHEELHOUSE="$d"
            break
        fi
    done
fi

if [ -n "$WHEELHOUSE" ] && [ -d "$WHEELHOUSE" ]; then
    echo "[install_deps] offline mode: find-links=$WHEELHOUSE"
    "$PIP" install --no-index --find-links "$WHEELHOUSE" -r "$REQ"
else
    echo "[install_deps] no offline wheelhouse found; falling back to index install"
    "$PIP" install -r "$REQ"
fi

echo "[install_deps] done. verify:"
"$PIP" list 2>/dev/null | grep -iE "aiohttp|requests|msgpack" || true
