"""Offline tests for the batch OTA catalog/planning logic."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import batch_ota as bo  # noqa: E402
from custom_components.opendisplay_zk import protocol as od  # noqa: E402


def test_catalog_targets_and_embedded_build_shas() -> None:
    catalog = bo.load_catalog(bo.DEFAULT_RELEASE_ROOT)
    assert len(catalog) == 34
    assert bo.latest_version(catalog) == "0.2.12"
    latest = catalog[("0.2.12", "21", "i2c1")]
    assert latest.byte_size == 177816
    assert latest.build_sha == "7e9fe5724cea"
    assert latest.path.name.endswith(".ota.bin")
    assert catalog[("0.2.12", "42", "i2c0")].build_sha == "75bafbd893e7"


def test_variant_is_inferred_from_current_build_sha() -> None:
    catalog = bo.load_catalog(bo.DEFAULT_RELEASE_ROOT)
    assert bo.infer_variant(
        catalog, od.FirmwareVersion(0, 2, 11, "cffd8c4bf9a7"), od.MODEL_21
    ) == "i2c1"
    assert bo.infer_variant(
        catalog, od.FirmwareVersion(0, 2, 11, "a9e12ea03323"), od.MODEL_21
    ) == "i2c0"
    assert bo.infer_variant(
        catalog, od.FirmwareVersion(0, 2, 11, "deadbeef0000"), od.MODEL_21
    ) is None


def test_model_validation() -> None:
    ident = od.Ident(3, 128, 1, 1031, 122, 250, 3)
    model, error = bo.choose_model("OD-21BNE4-C7F607", ident)
    assert model is od.MODEL_21 and error is None
    model, error = bo.choose_model("OD-24BTTF-5ae2f3", ident)
    assert model is None and "unsupported model" in error
    assert bo.model_from_ident(od.Ident(3, 128, 1, 1031, 400, 300, 3)) is od.MODEL_42


def test_upgrade_decisions() -> None:
    kwargs = dict(allow_legacy_bootloader=False, allow_downgrade=False)
    assert bo.decision(od.FirmwareVersion(0, 2, 11, "x"), "0.2.12", **kwargs)[0] == "upgrade"
    assert bo.decision(od.FirmwareVersion(0, 2, 12, "x"), "0.2.12", **kwargs)[0] == "skip"
    assert bo.decision(od.FirmwareVersion(0, 2, 9, "x"), "0.2.12", **kwargs)[0] == "legacy"
    assert bo.decision(od.FirmwareVersion(0, 1, 20, "x"), "0.2.12", **kwargs)[0] == "skip"
    assert bo.decision(od.FirmwareVersion(0, 2, 13, "x"), "0.2.12", **kwargs)[0] == "skip"
    assert bo.decision(
        od.FirmwareVersion(0, 2, 13, "x"),
        "0.2.12",
        allow_legacy_bootloader=False,
        allow_downgrade=True,
    )[0] == "upgrade"
