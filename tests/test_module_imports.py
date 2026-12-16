"""Every integration module must import cleanly.

Python's compiler (``compileall``) does not execute class bodies, so a missing
import such as ``from dataclasses import field`` only fails when Home Assistant
loads the platform -- which surfaces as "Invalid handler specified" in the UI.
This test imports all modules against a stubbed Home Assistant in a subprocess,
which is exactly the failure mode that matters.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def test_every_integration_module_imports() -> None:
    script = Path(__file__).with_name("import_all_modules.py")
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, (
        "integration modules must import without Home Assistant installed\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert "18/18 modules imported" in result.stdout
