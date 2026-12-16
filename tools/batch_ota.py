#!/usr/bin/env python3
"""Batch BLE OTA for OpenDisplay tags, choosing the image by model/version.

What it does
------------
1. Scans for OpenDisplay tags (``OD-...`` names, or use ``--address``).
2. Reads each tag's firmware version and identity (2.13" vs 4.2") over one BLE
   connection.
3. Looks at the release catalog under ``build/ota_test`` and picks the target
   image for the tag's **model** and **i2c variant**.  The variant is inferred
   from the tag's current build SHA; if it is unknown, ``--variant`` (default
   ``auto`` -> ``--default-variant i2c1``) is used.
4. Upgrades only when the current app is older than the target and the
   bootloader is known to be safe (app >= 0.2.10).  Tags on an old bootloader
   (0.2.0-0.2.9) or without OTA support are listed with the SWD command they
   need; they are never written over BLE.
5. Uploads and reads the version/identity **on the same BLE connection**.
   This matters: 0.2.11+ tags have a 60 s connection watchdog, so disconnecting
   after a version query would make the tag unavailable to the OTA step.

Safety
------
* Dry-run is the default.  Add ``--apply`` to actually write.  A dry run still
  connects to read version/identity; on a 0.2.11+ tag that loses the disconnect
  event, the tag can take about 60 s to advertise again.  For an immediate
  batch, use ``--apply`` directly (version read and OTA share one connection)
  or wait before re-scanning.
* No filters means every supported OpenDisplay tag in range.  Use
  ``--name-prefix``, ``--address`` and ``--exclude`` to narrow the set.
* ``--allow-legacy-bootloader`` is an escape hatch for app versions 0.2.0-0.2.9
  whose bootloader was already fixed by SWD; without it those tags are skipped.
  Old 0.1.x tags have no OTA support and are always skipped.
* ``--allow-downgrade`` permits installing an older target version.

Examples
--------
    # see what would happen, no writes
    python tools/batch_ota.py

    # upgrade every 2.13" tag that is safe to OTA
    python tools/batch_ota.py --name-prefix OD-21BNE4- --apply

    # upgrade one tag, explicitly force the 2.13 i2c1 image
    python tools/batch_ota.py --address C4:F2:41:C7:F6:07 --variant i2c1 --apply

    # use a specific target release
    python tools/batch_ota.py --target-version 0.2.15 --apply
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import hardware_smoke as hs  # noqa: E402  (sets up the HA-free import path)
from bleak import BleakScanner  # noqa: E402
from custom_components.opendisplay_zk import protocol as od  # noqa: E402
from custom_components.opendisplay_zk.client import OpenDisplayClient  # noqa: E402

DEFAULT_RELEASE_ROOT = ROOT / "targets/om6626/build/ota_test"
if not DEFAULT_RELEASE_ROOT.is_dir():
    # Compatibility with the original workspace layout.
    DEFAULT_RELEASE_ROOT = ROOT / "OpenDisplay-OM6626B/targets/om6626/build/ota_test"
# Old bootloader: OTA can install the app, but the bootloader then halts in its
# failure loop and the tag needs a power cycle.  0.2.10 fixed this.
SAFE_BOOTLOADER_APP = (0, 2, 10)
FIRST_OTA_APP = (0, 2, 0)
OTA_CHUNK = 200
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
BOOT_FW_RE = re.compile(rb"FW: (\d+\.\d+\.\d+)")
BUILD_SHA_RE = re.compile(rb"[0-9a-f]{12}")


# ---------------------------------------------------------------------------
# Release catalog
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ReleaseImage:
    version: tuple[int, int, int]
    version_text: str
    model_key: str
    variant: str
    path: Path
    image: bytes
    build_sha: str

    @property
    def byte_size(self) -> int:
        return len(self.image)

    @property
    def label(self) -> str:
        return f"{self.version_text} {self.model_key} {self.variant} ({self.build_sha})"


def version_tuple(text: str) -> tuple[int, int, int]:
    parts = text.split(".")
    if len(parts) != 3:
        raise ValueError(f"not a version: {text!r}")
    return int(parts[0]), int(parts[1]), int(parts[2])


def parse_build_sha(image: bytes) -> str:
    """Extract the 12-hex build fingerprint embedded by the build system."""
    candidates = {m.group(0).decode("ascii") for m in BUILD_SHA_RE.finditer(image)}
    candidates.discard("0123456789ab")  # template value in the version response
    if len(candidates) != 1:
        raise ValueError(
            "cannot uniquely find build SHA in image: "
            + ", ".join(sorted(candidates))
        )
    return candidates.pop()


def image_boot_version(image: bytes) -> str | None:
    """Return the ``FW: x.y.z`` text rendered on the boot page, if present."""
    match = BOOT_FW_RE.search(image)
    return match.group(1).decode("ascii") if match else None


def load_catalog(release_root: Path) -> dict[tuple[str, str, str], ReleaseImage]:
    """Build ``(version, model, variant) -> image`` from ``build/ota_test``.

    Every image is checked against its ``ota.sha256`` if that file exists, and
    its embedded boot-page version is checked against the directory name.
    """
    if not release_root.is_dir():
        raise SystemExit(f"release root does not exist: {release_root}")

    catalog: dict[tuple[str, str, str], ReleaseImage] = {}
    for version_dir in sorted(release_root.iterdir()):
        if not version_dir.is_dir() or not VERSION_RE.match(version_dir.name):
            continue
        version_text = version_dir.name
        try:
            version = version_tuple(version_text)
        except ValueError:
            continue
        for model_key in ("21", "42"):
            for variant in ("i2c0", "i2c1"):
                folder = version_dir / f"board{model_key}" / variant
                images = sorted(folder.glob("*.ota.bin")) if folder.is_dir() else []
                if len(images) != 1:
                    if images:
                        print(
                            f"warning: {folder} has {len(images)} .ota.bin files; skipped",
                            file=sys.stderr,
                        )
                    continue
                path = images[0]
                data = path.read_bytes()
                sha_file = folder / "ota.sha256"
                if sha_file.is_file():
                    expected = sha_file.read_text(encoding="utf-8").split()[0]
                    actual = hashlib.sha256(data).hexdigest()
                    if actual != expected:
                        print(
                            f"warning: {path} checksum differs from ota.sha256; skipped",
                            file=sys.stderr,
                        )
                        continue
                boot_version = image_boot_version(data)
                if boot_version is not None and boot_version != version_text:
                    print(
                        f"warning: {path} boot page says {boot_version}, "
                        f"directory says {version_text}; skipped",
                        file=sys.stderr,
                    )
                    continue
                try:
                    build_sha = parse_build_sha(data)
                except ValueError as error:
                    print(f"warning: {path}: {error}; skipped", file=sys.stderr)
                    continue
                catalog[(version_text, model_key, variant)] = ReleaseImage(
                    version=version,
                    version_text=version_text,
                    model_key=model_key,
                    variant=variant,
                    path=path,
                    image=data,
                    build_sha=build_sha,
                )
    if not catalog:
        raise SystemExit(f"no release images found under {release_root}")
    return catalog


def latest_version(catalog: dict[tuple[str, str, str], ReleaseImage]) -> str:
    return max((entry.version_text for entry in catalog.values()), key=version_tuple)


def infer_variant(
    catalog: dict[tuple[str, str, str], ReleaseImage],
    fw: od.FirmwareVersion,
    model: od.Model,
) -> str | None:
    """Infer i2c0/i2c1 from the current build SHA in the release catalog."""
    if not fw.sha:
        return None
    matches = [entry for entry in catalog.values() if entry.build_sha.lower() == fw.sha.lower()]
    if not matches:
        return None
    current_version = (fw.major, fw.minor, fw.patch)
    exact = [
        entry
        for entry in matches
        if entry.model_key == model.key and entry.version == current_version
    ]
    pool = exact or [entry for entry in matches if entry.model_key == model.key] or matches
    variants = {entry.variant for entry in pool}
    return next(iter(variants)) if len(variants) == 1 else None


# ---------------------------------------------------------------------------
# Device / model selection
# ---------------------------------------------------------------------------
def model_from_ident(ident: od.Ident | None) -> od.Model | None:
    if ident is None:
        return None
    if (ident.width, ident.height) == (122, 250):
        return od.MODEL_21
    if (ident.width, ident.height) == (400, 300):
        return od.MODEL_42
    return None


def choose_model(name: str, ident: od.Ident | None) -> tuple[od.Model | None, str | None]:
    """Require a known 21/42 name; validate it against IDENT when available."""
    name_model = od.model_from_name(name)
    if name_model is None:
        return None, f"unsupported model name {name!r}"
    ident_model = model_from_ident(ident)
    if ident_model is not None and ident_model != name_model:
        return None, (
            f"model mismatch: name says {name_model.board}, "
            f"IDENT says {ident.width}x{ident.height}"
        )
    return name_model, None


def decision(
    fw: od.FirmwareVersion,
    target_version: str,
    *,
    allow_legacy_bootloader: bool,
    allow_downgrade: bool,
) -> tuple[str, str]:
    """Return ``(action, reason)``; action is upgrade/skip/legacy."""
    current = (fw.major, fw.minor, fw.patch)
    target = version_tuple(target_version)
    text = f"{fw.major}.{fw.minor}.{fw.patch}"
    if current == target:
        return "skip", "already at target version"
    if current > target and not allow_downgrade:
        return "skip", f"{text} is newer than target {target_version}"
    if current < FIRST_OTA_APP:
        return "skip", f"{text} has no OTA support (needs SWD)"
    if current < SAFE_BOOTLOADER_APP and not allow_legacy_bootloader:
        return "legacy", (
            f"{text} < 0.2.10: old bootloader halts after a successful OTA; "
            "SWD-flash the latest combined image first"
        )
    return "upgrade", f"{text} -> {target_version}"


# ---------------------------------------------------------------------------
# BLE session helpers
# ---------------------------------------------------------------------------
async def read_info(session) -> tuple[od.FirmwareVersion, od.Ident | None]:
    response = await session.command(od.CMD_FIRMWARE_VERSION)
    firmware = od.parse_firmware_version(response.data)
    ident: od.Ident | None = None
    try:
        response = await session.command(od.CMD_READ_IDENT, expect_ack=False)
        if response.ok and response.data:
            ident = od.parse_ident(response.data)
    except Exception:  # older firmware may not implement READ_IDENT
        pass
    return firmware, ident


def validate_ota_image(image: bytes) -> None:
    if not 8 <= len(image) <= od.OTA_APP_SIZE:
        raise ValueError(f"OTA image is {len(image)} bytes, expected 8..{od.OTA_APP_SIZE}")
    sp = int.from_bytes(image[0:4], "little")
    reset = int.from_bytes(image[4:8], "little")
    if (sp & 7) or not 0x20000000 < sp <= 0x20014000:
        raise ValueError(f"image stack pointer is not in RAM: 0x{sp:08x}")
    if not (reset & 1) or not (
        od.OTA_APP_BASE <= reset - 1 < od.OTA_APP_BASE + len(image)
    ):
        raise ValueError(
            f"image reset vector 0x{reset:08x} is not at OTA_APP_BASE "
            f"0x{od.OTA_APP_BASE:08x} (did you select the combined SWD image?)"
        )


async def ota_on_session(session, image: bytes, on_progress) -> tuple[float, int]:
    """Upload ``image`` over the already-open session (same connection)."""
    validate_ota_image(image)
    digest = hashlib.sha256(image).digest()
    chunks = [
        image[offset : offset + OTA_CHUNK]
        for offset in range(0, len(image), OTA_CHUNK)
    ]
    started = time.monotonic()
    await session.command(
        od.CMD_OTA_BEGIN,
        len(image).to_bytes(4, "little") + digest,
    )
    sent = 0
    for chunk in chunks:
        await session.command(
            od.CMD_OTA_DATA,
            sent.to_bytes(4, "little") + chunk,
        )
        sent += len(chunk)
        on_progress(sent / len(image))
    await session.command(od.CMD_OTA_END)
    # New firmware resets itself after a successful END.  Keep CMD_REBOOT for
    # older firmware, but don't treat the expected disconnect as a failure.
    try:
        await session.send_only(od.CMD_REBOOT)
    except Exception:
        pass
    return time.monotonic() - started, len(chunks)


async def find_address(address: str, timeout: float):
    """Wait until ``address`` advertises again, returning its BLEDevice."""
    deadline = time.monotonic() + timeout
    address = address.upper()
    while time.monotonic() < deadline:
        remaining = max(1.0, min(8.0, deadline - time.monotonic()))
        found = await BleakScanner.discover(timeout=remaining, return_adv=True)
        for addr, (device, _adv) in found.items():
            if addr.upper() == address:
                return device
    return None


async def verify_device(
    address: str,
    expected_model: od.Model,
    target: ReleaseImage,
    timeout: float,
) -> tuple[bool, str]:
    device = await find_address(address, timeout)
    if device is None:
        return False, "device did not advertise again"
    connection = hs.TagConnection(address, device)
    client = OpenDisplayClient(None, address, expected_model, connection.factory)
    try:
        async with client._session() as session:
            fw, ident = await read_info(session)
            ident_model = model_from_ident(ident)
            if ident_model is not None and ident_model != expected_model:
                return False, f"model changed to {ident_model.board} after OTA"
            actual = (fw.major, fw.minor, fw.patch)
            if actual != target.version:
                return False, (
                    f"version is {fw.major}.{fw.minor}.{fw.patch}, "
                    f"expected {target.version_text}"
                )
            if fw.sha and fw.sha.lower() != target.build_sha.lower():
                return False, (
                    f"build is {fw.sha}, expected {target.build_sha} "
                    f"(wrong i2c variant?)"
                )
            return True, f"{fw.major}.{fw.minor}.{fw.patch} ({fw.sha})"
    except (Exception, SystemExit) as error:  # noqa: BLE001
        return False, str(error)


# ---------------------------------------------------------------------------
# One device
# ---------------------------------------------------------------------------
@dataclass
class Result:
    name: str
    address: str
    action: str
    reason: str
    model: od.Model | None = None
    fw: od.FirmwareVersion | None = None
    target: ReleaseImage | None = None


async def handle_device(
    name: str,
    address: str,
    ble_device,
    args,
    catalog: dict[tuple[str, str, str], ReleaseImage],
    target_version: str,
) -> Result:
    name_model = od.model_from_name(name)
    provisional = name_model or od.MODEL_21
    connection = hs.TagConnection(address, ble_device)
    client = OpenDisplayClient(None, address, provisional, connection.factory)
    result = Result(name=name, address=address, action="failed", reason="not connected")
    upgraded = False

    try:
        async with client._session() as session:
            fw, ident = await read_info(session)
            result.fw = fw
            model, error = choose_model(name, ident)
            if error:
                result.action, result.reason = "skip", error
                return result
            assert model is not None
            result.model = model

            variant = args.variant if args.variant != "auto" else None
            unknown_variant = None
            if variant is None:
                variant = infer_variant(catalog, fw, model)
                if variant is None:
                    variant = args.default_variant
                    unknown_variant = f"unknown build SHA; using {variant}"
            target = catalog.get((target_version, model.key, variant))
            if target is None:
                result.action, result.reason = "failed", (
                    f"no {target_version} image for board{model.key}/{variant}"
                )
                return result
            result.target = target
            action, reason = decision(
                fw,
                target_version,
                allow_legacy_bootloader=args.allow_legacy_bootloader,
                allow_downgrade=args.allow_downgrade,
            )
            if unknown_variant:
                reason += f"; {unknown_variant}"
            result.action = action
            result.reason = reason
            result.target = target

            if action != "upgrade":
                if action == "legacy" and model is not None:
                    folder = args.release_root / target_version / f"board{model.key}" / variant
                    result.reason += (
                        f"\n                SWD: python tools/flash_win.py --image-dir "
                        f"\"{folder}\" --write"
                    )
                return result

            print(
                f"  {action.upper() if args.apply else 'WOULD UPGRADE'}: "
                f"board{model.key}/{variant} {len(target.image):,} bytes "
                f"build {target.build_sha}",
                flush=True,
            )
            if not args.apply:
                result.action = "would-upgrade"
                return result

            last_percent = -1

            def progress(fraction: float) -> None:
                nonlocal last_percent
                percent = int(fraction * 100)
                if percent >= last_percent + 10 or percent == 100:
                    last_percent = percent
                    print(f"    {percent:3d}%", flush=True)

            seconds, chunks = await ota_on_session(session, target.image, progress)
            print(
                f"  uploaded {len(target.image):,} bytes in {seconds:.1f}s "
                f"({chunks} chunks); waiting for reboot",
                flush=True,
            )
            upgraded = True
    except (Exception, SystemExit) as error:  # noqa: BLE001
        result.action = "failed"
        result.reason = str(error)
        if upgraded:
            result.reason = f"OTA ended but session error: {error}"
        return result

    result.action = "upgraded"
    if args.no_verify:
        return result

    await asyncio.sleep(args.reboot_wait)
    assert result.target is not None and result.model is not None
    ok, detail = await verify_device(
        address, result.model, result.target, args.verify_timeout
    )
    if ok:
        result.reason = f"verified {detail}"
    else:
        result.action = "failed"
        result.reason = f"installed but verification failed: {detail}"
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def collect_candidates(discovered, args) -> list[tuple[str, str, object]]:
    selected: list[tuple[str, str, object]] = []
    wanted_addresses = {address.upper() for address in args.address}
    prefixes = [prefix.upper() for prefix in args.name_prefix]
    excludes = [value.upper() for value in args.exclude]

    for address, (device, adv) in discovered.items():
        name = adv.local_name or device.name or ""
        upper_name = name.upper()
        if wanted_addresses and address.upper() not in wanted_addresses:
            continue
        if prefixes and not any(upper_name.startswith(prefix) for prefix in prefixes):
            continue
        if not wanted_addresses and not prefixes and not upper_name.startswith("OD-"):
            continue
        if any(address.upper() == value or upper_name.startswith(value) for value in excludes):
            continue
        selected.append((name, address, device))
    return sorted(selected, key=lambda item: item[1])


async def async_main(args) -> int:
    try:
        catalog = load_catalog(args.release_root)
    except SystemExit as error:
        print(error, file=sys.stderr)
        return 2
    target_version = args.target_version or latest_version(catalog)
    try:
        target_tuple = version_tuple(target_version)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not any(key[0] == target_version for key in catalog):
        print(f"error: no images for target version {target_version}", file=sys.stderr)
        return 2
    missing = [
        f"{model}/i2c{variant}"
        for model in ("21", "42")
        for variant in ("i2c0", "i2c1")
        if (target_version, model, variant) not in catalog
    ]
    if missing:
        print(
            f"warning: {target_version} is missing {', '.join(missing)}",
            file=sys.stderr,
        )

    print(
        f"release root: {args.release_root}\n"
        f"target: {target_version} ({target_tuple[0]}.{target_tuple[1]}.{target_tuple[2]}) "
        f"| images: {len(catalog)} | variant: {args.variant}\n"
        f"mode: {'APPLY (writing BLE OTA)' if args.apply else 'DRY RUN (no writes)'}"
    )
    print(f"scanning for OpenDisplay tags for {args.scan_seconds:.0f}s ...", flush=True)
    discovered = await BleakScanner.discover(timeout=args.scan_seconds, return_adv=True)
    candidates = collect_candidates(discovered, args)
    if not candidates:
        print("no matching tags found", file=sys.stderr)
        return 2

    for address in sorted({address.upper() for address in args.address}):
        if not any(found_address.upper() == address for _, found_address, _ in candidates):
            print(f"warning: requested address {address} was not found", file=sys.stderr)

    print(f"selected {len(candidates)} tag(s):", flush=True)
    for name, address, _ in candidates:
        print(f"  {name or '(no name)'}  {address}")

    results: list[Result] = []
    for index, (name, address, ble_device) in enumerate(candidates, 1):
        print(f"\n[{index}/{len(candidates)}] {name or '(no name)'}  {address}", flush=True)
        result = await handle_device(
            name, address, ble_device, args, catalog, target_version
        )
        results.append(result)
        if result.fw is not None:
            print(
                f"  current {result.fw.major}.{result.fw.minor}.{result.fw.patch} "
                f"({result.fw.sha or '-'})"
                + (f", model {result.model.board}" if result.model else "")
                + (f", target {result.target.label}" if result.target else ""),
                flush=True,
            )
        print(f"  {result.action.upper()}: {result.reason}", flush=True)

    print("\nsummary:")
    for result in results:
        print(f"  {result.address}  {result.action:8s}  {result.name}  {result.reason.splitlines()[0]}")

    failures = sum(1 for result in results if result.action == "failed")
    if failures:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--release-root",
        type=Path,
        default=DEFAULT_RELEASE_ROOT,
        help="release catalog root containing 0.2.x/board21/i2c0 ...",
    )
    parser.add_argument(
        "--target-version",
        help="target firmware version (default: latest version in the catalog)",
    )
    parser.add_argument(
        "--variant",
        choices=("auto", "i2c0", "i2c1"),
        default="auto",
        help="i2c/NFC build to install; auto infers it from the current build SHA",
    )
    parser.add_argument(
        "--default-variant",
        choices=("i2c0", "i2c1"),
        default="i2c1",
        help="variant used when auto detection cannot identify the current build",
    )
    parser.add_argument("--name-prefix", action="append", default=[], help="BLE name prefix; repeatable")
    parser.add_argument("--address", action="append", default=[], help="BLE address; repeatable")
    parser.add_argument("--exclude", action="append", default=[], help="address or name prefix to exclude; repeatable")
    parser.add_argument("--apply", action="store_true", help="actually upload; without this it is a dry run")
    parser.add_argument("--no-verify", action="store_true", help="skip reading the version back after OTA")
    parser.add_argument("--allow-legacy-bootloader", action="store_true",
                        help="allow OTA for app 0.2.0-0.2.9 (bootloader still needs SWD/power cycle)")
    parser.add_argument("--allow-downgrade", action="store_true", help="allow installing an older target build")
    parser.add_argument("--scan-seconds", type=float, default=8.0)
    parser.add_argument("--reboot-wait", type=float, default=6.0)
    parser.add_argument("--verify-timeout", type=float, default=20.0)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        code = asyncio.run(async_main(args))
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        code = 130
    raise SystemExit(code)


if __name__ == "__main__":
    main()
