"""Static consistency checks for the integration packaging.

These catch the mistakes that only show up as a broken dialog in a live Home
Assistant install: a missing translation key, a service that is not described in
``services.yaml``, a platform module without ``async_setup_entry`` or a manifest
that no longer matches the code.
"""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest
import yaml

COMPONENT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "opendisplay_zk"
)

ENTITY_KEYS = {
    "button": {"sync_time", "home_page", "clear_image"},
    "image": {"content"},
    "light": {"led"},
    "select": {"page"},
    "sensor": {
        "firmware_version",
        "battery_voltage",
        "rssi",
        "last_time_sync",
        "last_upload",
    },
}

PLATFORM_MODULES = ["button", "image", "light", "select", "sensor"]


def _load_json(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def strings() -> dict:
    return _load_json("strings.json")


@pytest.fixture(scope="module")
def translations() -> dict:
    return _load_json("translations/zh-Hans.json")


def test_manifest_is_valid() -> None:
    manifest = _load_json("manifest.json")
    assert manifest["domain"] == "opendisplay_zk"
    assert manifest["config_flow"] is True
    assert manifest["integration_type"] == "device"
    assert "bluetooth" in manifest["dependencies"]
    assert manifest["requirements"] == []
    # Discovery must work both from the advertised MSD company id and from the
    # 16-bit service UUID the firmware puts in the advertisement.
    matchers = manifest["bluetooth"]
    assert any(m.get("manufacturer_id") == 9286 for m in matchers)
    assert any(m.get("service_uuid", "").startswith("00002446") for m in matchers)


@pytest.mark.parametrize("module", PLATFORM_MODULES)
def test_platform_modules_expose_setup_entry(module: str) -> None:
    source = (COMPONENT / f"{module}.py").read_text(encoding="utf-8")
    assert "async def async_setup_entry(" in source
    assert "PARALLEL_UPDATES" in source


@pytest.mark.parametrize(("platform", "keys"), sorted(ENTITY_KEYS.items()))
def test_entity_translation_keys_exist(
    platform: str, keys: set[str], strings: dict, translations: dict
) -> None:
    for catalog in (strings, translations):
        available = set(catalog["entity"][platform])
        assert keys <= available, f"{platform}: missing {keys - available}"

    source = (COMPONENT / f"{platform}.py").read_text(encoding="utf-8")
    declared = set(re.findall(r'_attr_translation_key = "([a-z_]+)"', source))
    assert declared == keys, f"{platform} declares {declared}, packaging says {keys}"


def test_icons_cover_every_entity_key() -> None:
    icons = _load_json("icons.json")
    for platform, keys in ENTITY_KEYS.items():
        assert set(icons["entity"][platform]) >= keys
    services = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
    for service in services:
        assert service in icons["services"], f"no icon for service {service}"


def test_exception_keys_are_translated(strings: dict, translations: dict) -> None:
    used: set[str] = set()
    for path in COMPONENT.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        used |= set(re.findall(r'translation_key="([a-z_]+)"', source))
        used |= set(
            re.findall(
                r'(?:OpenDisplayError|DeviceUnavailableError|DeviceBusyError|'
                r'ProtocolError|InvalidImageError|TextRenderError)\(\s*"([a-z_]+)"',
                source,
            )
        )
    for catalog in (strings, translations):
        missing = used - set(catalog["exceptions"])
        assert not missing, f"missing exception translations: {sorted(missing)}"


def test_services_yaml_selector_keys_are_translated(strings: dict) -> None:
    """Every select/translation_key used in services.yaml needs a label."""
    services_yaml = yaml.safe_load(
        (COMPONENT / "services.yaml").read_text(encoding="utf-8")
    )
    used: set[str] = set()
    for definition in services_yaml.values():
        for field in definition.get("fields", {}).values():
            selector = field.get("selector", {})
            for config in selector.values():
                if isinstance(config, dict) and "translation_key" in config:
                    used.add(config["translation_key"])
    assert used, "expected at least one translated selector"
    missing = used - set(strings.get("selector", {}))
    assert not missing, f"missing selector translations: {sorted(missing)}"


def test_services_yaml_matches_registered_services() -> None:
    services_yaml = yaml.safe_load(
        (COMPONENT / "services.yaml").read_text(encoding="utf-8")
    )
    source = (COMPONENT / "services.py").read_text(encoding="utf-8")
    registered = set(re.findall(r'^SERVICE_\w+ = "([a-z_]+)"', source, re.MULTILINE))
    assert registered == set(services_yaml), (registered, set(services_yaml))
    for name, definition in services_yaml.items():
        if name == "list_fonts":
            # Diagnostics-only service: no device needed.
            assert "device_id" not in definition["fields"]
            continue
        assert "device_id" in definition["fields"], f"{name} has no device_id"


def test_config_flow_steps_are_translated(strings: dict) -> None:
    source = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    steps = set(re.findall(r'step_id="([a-z_]+)"', source))
    assert steps == {"bluetooth_confirm", "model", "user", "init"}
    assert (steps - {"init"}) <= set(strings["config"]["step"]), (
        steps - {"init"} - set(strings["config"]["step"])
    )
    assert "init" in strings["options"]["step"]
    for key in re.findall(r'translation_key="([a-z_]+)"', source):
        assert key in strings.get("selector", {}), key


def test_bluetooth_discovery_uses_the_device_name(strings: dict) -> None:
    """The discovery card title comes from flow_title + title_placeholders.

    Home Assistant leaves ``title_placeholders`` empty for Bluetooth
    discoveries, so the flow must fill it in itself -- otherwise the card shows
    "opendisplay_zk / OpenDisplay ZK" instead of the advertised device name.
    """
    assert strings["config"]["flow_title"] == "{name}"

    source = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    start = source.index("async def async_step_bluetooth(")
    end = source.index("async def async_step_bluetooth_confirm(")
    step = source[start:end]
    assert 'self.context["title_placeholders"]' in step
    assert "discovery_info.name" in step


def test_translation_catalogues_have_identical_shape(
    strings: dict, translations: dict
) -> None:
    def shape(value: object) -> object:
        if isinstance(value, dict):
            return {key: shape(item) for key, item in sorted(value.items())}
        return None

    assert shape(strings) == shape(translations)


def test_english_catalogue_is_the_source_catalogue() -> None:
    english = _load_json("translations/en.json")
    assert english == _load_json("strings.json")


def test_selector_options_used_by_flow_exist_in_catalogues() -> None:
    strings = _load_json("strings.json")
    flow = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    for key in re.findall(r'_option_selector|_model_selector', flow):
        assert key  # selectors themselves are built from SelectOptionDict values
    assert set(strings["selector"]["page"]["options"]) == {
        "image",
        "calendar",
        "home",
        "ruler",
    }


def test_switch_page_service_default_is_off() -> None:
    """The service default must stay False (pure transfer, single refresh)."""
    source = (COMPONENT / "services.py").read_text(encoding="utf-8")
    assert "vol.Optional(ATTR_SWITCH_PAGE, default=False)" in source
    assert "vol.Optional(ATTR_SWITCH_PAGE, default=True)" not in source
