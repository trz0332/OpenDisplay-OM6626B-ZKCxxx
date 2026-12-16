#!/usr/bin/env python3
"""在 Windows 上运行 OpenDisplay-OM6626B/tools/flash.py 的启动器。

仓库自带的 flash.py 使用了 Unix 专属的 fcntl 文件锁，Windows 的 Python 没有该模块，
因此这里注入一个空实现（单工位刷机时不需要并发保护），其余逻辑完全复用原脚本。

用法（与 flash.py 参数一致）：
    python flash_win.py --image-dir OpenDisplay-OM6626B/targets/om6626/build/i2c1 --check
    python flash_win.py --image-dir ... --write --reset
    python flash_win.py --image-dir ... --verify
    python flash_win.py --repo D:/path/to/repo --image-dir ...
"""

import runpy
import sys
import types
from pathlib import Path

DEFAULT_REPO = Path(__file__).resolve().parent
if not (DEFAULT_REPO / "tools" / "flash.py").is_file():
    # Compatibility with the original workspace layout (repo in a subfolder).
    alt = DEFAULT_REPO / "OpenDisplay-OM6626B"
    if (alt / "tools" / "flash.py").is_file():
        DEFAULT_REPO = alt


def install_fcntl_shim() -> None:
    if sys.platform != "win32" or "fcntl" in sys.modules:
        return
    shim = types.ModuleType("fcntl")
    shim.LOCK_SH = 1
    shim.LOCK_EX = 2
    shim.LOCK_NB = 4
    shim.LOCK_UN = 8

    def flock(fd, operation):  # noqa: ANN001, ARG001 - 单工位，互斥交给使用者
        return None

    shim.flock = flock
    sys.modules["fcntl"] = shim


def main() -> None:
    argv = sys.argv[1:]
    repo = DEFAULT_REPO
    if len(argv) >= 2 and argv[0] == "--repo":
        repo = Path(argv[1])
        argv = argv[2:]

    tools = (repo / "tools").resolve()
    flash = tools / "flash.py"
    if not flash.is_file():
        sys.exit(f"找不到 {flash}；请先克隆仓库，或用 --repo 指定仓库根目录")

    install_fcntl_shim()
    sys.path.insert(0, str(tools))
    sys.argv = ["flash.py", *argv]
    runpy.run_path(str(flash), run_name="__main__")


if __name__ == "__main__":
    main()
