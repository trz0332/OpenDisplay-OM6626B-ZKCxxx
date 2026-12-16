"""Test configuration: make the integration importable from the repo root."""

from __future__ import annotations

import sys
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _stub_package(name: str, path: Path) -> None:
    """Register ``name`` as a namespace package without running its ``__init__``.

    ``custom_components/opendisplay_zk/__init__.py`` imports Home Assistant, which
    the protocol/image unit tests do not need.  Importing the submodules through
    an empty package keeps those tests fast and dependency free; tests that do
    need Home Assistant (``test_client.py``) still import it explicitly.
    """
    if name in sys.modules:
        return
    module = types.ModuleType(name)
    module.__path__ = [str(path)]  # type: ignore[attr-defined]
    module.__package__ = name
    sys.modules[name] = module


_stub_package("custom_components", ROOT / "custom_components")
_stub_package(
    "custom_components.opendisplay_zk", ROOT / "custom_components" / "opendisplay_zk"
)


def _stub_homeassistant() -> None:
    """Provide the one Home Assistant symbol the pure modules need.

    ``errors.py`` derives from ``HomeAssistantError`` so Home Assistant can
    translate the messages.  The protocol/transport tests run on machines
    without Home Assistant installed, so the base class is stubbed there; when
    a working Home Assistant is importable the real class is used instead.
    """
    try:
        from homeassistant.exceptions import HomeAssistantError  # noqa: F401
    except Exception:  # noqa: BLE001 - any import failure means "not usable"
        exceptions = types.ModuleType("homeassistant.exceptions")

        class HomeAssistantError(Exception):
            def __init__(
                self,
                *args: object,
                translation_domain: str | None = None,
                translation_key: str | None = None,
                translation_placeholders: dict[str, object] | None = None,
            ) -> None:
                super().__init__(*args)
                self.translation_domain = translation_domain
                self.translation_key = translation_key
                self.translation_placeholders = translation_placeholders

        exceptions.HomeAssistantError = HomeAssistantError  # type: ignore[attr-defined]
        package = sys.modules.get("homeassistant") or types.ModuleType("homeassistant")
        package.__path__ = []  # type: ignore[attr-defined]
        sys.modules.setdefault("homeassistant", package)
        sys.modules["homeassistant.exceptions"] = exceptions


_stub_homeassistant()

