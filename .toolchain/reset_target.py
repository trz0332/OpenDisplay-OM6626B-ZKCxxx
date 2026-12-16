import sys
import types

# flash.py imports fcntl only for file locking; shim it on Windows.
m = types.ModuleType("fcntl")
m.LOCK_EX = 2
m.LOCK_NB = 4
m.LOCK_SH = 1
m.LOCK_UN = 8
m.flock = lambda f, o: None
sys.modules["fcntl"] = m

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / "targets").is_dir():
    ROOT = ROOT / "OpenDisplay-OM6626B"
sys.path.insert(0, str(ROOT / "tools"))
from flash import OpenOCD  # noqa: E402

try:
    with OpenOCD(6666) as o:
        o.call("reset run")
    print("RESET_OK")
except Exception as e:
    print("RESET_ERR:", e)
    sys.exit(1)
