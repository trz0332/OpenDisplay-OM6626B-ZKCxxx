"""A stand-in for the Home Assistant package, used only for import checks.

The integration is written against Home Assistant, so importing its modules on
a machine without Home Assistant raises ``ModuleNotFoundError``.  This module
registers just enough of the ``homeassistant.*`` (plus ``aiohttp`` and
``bleak_retry_connector``) module tree to execute every integration module --
which is what catches import-time mistakes such as a missing ``dataclasses``
import that Python's compiler does not report.

Only names *used at import time* need to behave like real objects:

* base classes (``Entity``, ``LightEntity``, ...) must be sub-classable,
* ``ConfigEntry[Runtime]`` must support subscription,
* ``ConfigFlow`` subclasses are declared with ``domain=...``,
* enum-like constants (``Platform.BUTTON``, ``ColorMode.RGB``) must be hashable.
"""

from __future__ import annotations

import sys
import types

# Everything the integration imports, in parent-first order.
MODULE_NAMES = (
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.bluetooth",
    "homeassistant.components.button",
    "homeassistant.components.http",
    "homeassistant.components.http.auth",
    "homeassistant.components.image",
    "homeassistant.components.light",
    "homeassistant.components.media_source",
    "homeassistant.components.select",
    "homeassistant.components.sensor",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.exceptions",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.config_validation",
    "homeassistant.helpers.device_registry",
    "homeassistant.helpers.dispatcher",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.entity_platform",
    "homeassistant.helpers.event",
    "homeassistant.helpers.network",
    "homeassistant.helpers.restore_state",
    "homeassistant.helpers.selector",
    "homeassistant.helpers.typing",
    "homeassistant.util",
    "homeassistant.util.dt",
    "aiohttp",
    "bleak_retry_connector",
)


class _AnyMeta(type):
    """Turn any class attribute into a hashable, callable placeholder."""

    def __getattr__(cls, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        setattr(cls, name, name)
        return name


class _Any(metaclass=_AnyMeta):
    """Placeholder base class: sub-classable, callable, generic."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    def __class_getitem__(cls, item: object) -> type:
        return cls

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__()

    def __call__(self, *args: object, **kwargs: object) -> "_Any":
        return self

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        setattr(self, name, name)
        return name

    def __hash__(self) -> int:
        return id(self)


class _StubModule(types.ModuleType):
    """Module whose missing attributes are created on demand as classes."""

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        value = type(name, (_Any,), {})
        setattr(self, name, value)
        return value


def _install(name: str) -> types.ModuleType:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    module = _StubModule(name)
    module.__path__ = []  # type: ignore[attr-defined]
    sys.modules[name] = module
    parent_name, _, leaf = name.rpartition(".")
    if parent_name:
        parent = _install(parent_name)
        setattr(parent, leaf, module)
    return module


def install() -> None:
    """Register the stub tree (idempotent)."""
    for name in MODULE_NAMES:
        _install(name)
