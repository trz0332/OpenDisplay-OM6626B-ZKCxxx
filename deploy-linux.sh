#!/usr/bin/env bash
# OpenDisplay-OM6626B: Linux 构建环境一键准备 + 编译（不烧写）
# 用法: bash deploy-linux.sh [i2c0|i2c1|both]
set -euo pipefail

VARIANT="${1:-i2c1}"
XPACK_VER="12.3.1-1.2"
XPACK_DIR="$HOME/opt/xpack-arm-none-eabi-gcc-$XPACK_VER"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> 1/4 系统依赖"
if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y --no-install-recommends \
        build-essential git curl tar ca-certificates python3 perl zlib1g-dev
elif command -v dnf >/dev/null; then
    sudo dnf install -y gcc make git curl tar python3 perl zlib-devel
elif command -v pacman >/dev/null; then
    sudo pacman -S --needed --noconfirm base-devel git curl python perl zlib
fi

echo "==> 2/4 xPack arm-none-eabi-gcc $XPACK_VER"
if [ ! -x "$XPACK_DIR/bin/arm-none-eabi-gcc" ]; then
    mkdir -p "$HOME/opt"
    tmp="$(mktemp -d)"
    curl -fL --retry 3 -o "$tmp/gcc.tar.gz" \
        "https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v$XPACK_VER/xpack-arm-none-eabi-gcc-$XPACK_VER-linux-x64.tar.gz"
    tar -xzf "$tmp/gcc.tar.gz" -C "$HOME/opt"
    rm -rf "$tmp"
fi
export PATH="$XPACK_DIR/bin:$PATH"
arm-none-eabi-gcc --version | head -1

echo "==> 3/4 拉取 SDK / uzlib / QR 依赖"
cd "$REPO_DIR"
make deps

echo "==> 4/4 编译 + 镜像自检"
case "$VARIANT" in
    both) make build I2C=0; make build I2C=1 ;;
    i2c0) make build I2C=0 ;;
    i2c1) make build I2C=1 ;;
    *) echo "用法: $0 [i2c0|i2c1|both]" >&2; exit 2 ;;
esac
make verify IMAGE_DIR="targets/om6626/build/$VARIANT"

echo
echo "完成。镜像目录: $REPO_DIR/targets/om6626/build/$VARIANT"
echo "烧写: 终端1 -> tools/listen.sh stlink ; 终端2 -> python3 tools/flash.py --image-dir <目录> --check"
