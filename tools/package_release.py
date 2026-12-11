"""Create an archive for the GitHub Releases page from the two verified builds."""

import argparse
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile

from image_bundle import FILES, read_bundle


ROOT = Path(__file__).resolve().parents[1]


def package(tag, sdk, uzlib, qrcode):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", tag):
        raise ValueError("Expected a vMAJOR.MINOR.PATCH release tag")
    name = f"opendisplay-{tag}-zkc21b-nae4"
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / f"{name}.tar.gz"
    with tempfile.TemporaryDirectory(dir=dist) as directory:
        stage = Path(directory) / name
        for variant in ("i2c0", "i2c1"):
            compiled = ROOT / "targets/om6626/build" / variant
            destination = stage / variant
            destination.mkdir(parents=True)
            for file in (*FILES, "SHA256SUMS"):
                shutil.copyfile(compiled / file, destination / file)
            read_bundle(destination)

        licenses = stage / "licenses"
        licenses.mkdir()
        shutil.copyfile(ROOT / "LICENSE", licenses / "OpenDisplay-GPL-3.0.txt")
        shutil.copyfile(uzlib / "LICENSE", licenses / "uzlib.txt")
        shutil.copyfile(qrcode / "LICENSE", licenses / "QRCode-MIT.txt")
        if (sdk / "NOTICE").is_file():
            shutil.copyfile(sdk / "NOTICE", licenses / "FreeInk-SDK-NOTICE.txt")
        sdk_source = (sdk / "hal/driver/om6626/drv_pinmux.c").read_text()
        notice, end, _ = sdk_source.partition("*/")
        if not end or "Copyright" not in notice:
            raise ValueError("Expected an OnMicro copyright notice in the SDK")
        (licenses / "OnMicro-SDK.txt").write_text(notice + end + "\n")

        temporary_archive = Path(directory) / output.name
        with tarfile.open(temporary_archive, "w:gz") as archive:
            archive.add(stage, arcname=name)
        temporary_archive.replace(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("sdk", type=Path)
    parser.add_argument("uzlib", type=Path)
    parser.add_argument("qrcode", type=Path)
    args = parser.parse_args()
    try:
        print(package(args.tag, args.sdk, args.uzlib, args.qrcode))
    except (OSError, ValueError) as error:
        sys.exit(f"Release error: {error}")
