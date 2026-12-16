#!/bin/sh
set -eu

root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
device=${OD_DEVICE:-OD-ZKC26B}

case "${1:-}" in
    scan) shift; set -- scan "$@" ;;
    info) shift; set -- info --device "$device" "$@" ;;
    test-image) shift; set -- upload --device "$device" --dither-mode none "$root/examples/four-colors.png" "$@" ;;
    nfc-diagnose)
        shift
        exec uv run --no-project --with 'py-opendisplay[cli]==8.3.1' --python 3.13 \
            python "$root/tools/nfc_diagnose.py" --device "$device" "$@"
        ;;
    *) printf 'Usage: %s scan|info|test-image|nfc-diagnose [CLI options]\n' "$0" >&2; exit 2 ;;
esac

exec uv run --no-project --with 'py-opendisplay[cli]==8.3.1' --python 3.13 opendisplay "$@"
