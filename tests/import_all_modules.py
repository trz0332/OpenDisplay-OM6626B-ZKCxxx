#!/usr/bin/env python3
"""Import every module of the integration against a stubbed Home Assistant.

Run as a subprocess by ``tests/test_module_imports.py`` so the stubs never leak
into the other tests.  Exits non-zero with the failing module and traceback.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import ha_stub  # noqa: E402

ha_stub.install()

PACKAGE = "custom_components.opendisplay_zk"
MODULES = (
    "__init__",
    "ble",
    "button",
    "client",
    "config_flow",
    "const",
    "diagnostics",
    "entity",
    "errors",
    "image",
    "imaging",
    "light",
    "protocol",
    "runtime",
    "select",
    "sensor",
    "services",
    "text_render",
)


def main() -> int:
    failures = 0
    for module in MODULES:
        name = f"{PACKAGE}.{module}"
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 - report every failure
            failures += 1
            print(f"FAILED {name}", file=sys.stderr)
            traceback.print_exc()
        else:
            print(f"ok     {name}")
    print(f"\n{len(MODULES) - failures}/{len(MODULES)} modules imported")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
