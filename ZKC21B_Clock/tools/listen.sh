#!/bin/sh
# Wait for the requested adapter and hold the OM6626B ready for flash.py.
set -eu

case "${1:-stlink}" in
    stlink|cmsisdap) adapter=${1:-stlink} ;;
    *) printf 'Usage: %s [stlink|cmsisdap]\n' "$0" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cfg="$root/tools/openocd"
port=${OD_TCL_PORT:-6666}
gdb_port=${OD_GDB_PORT:-disabled}
uart=${OD_UART:-keep}
case "$uart" in
    keep|uart0|uart1) ;;
    *) printf 'OD_UART must be keep, uart0 or uart1\n' >&2; exit 2 ;;
esac
command -v openocd >/dev/null
python3 - "$port" "$gdb_port" <<'PY'
import socket, sys

try:
    ports = [int(sys.argv[1])]
    if sys.argv[2] != "disabled":
        ports.append(int(sys.argv[2]))
    if len(set(ports)) != len(ports) or any(not 1 <= port <= 65535 for port in ports):
        raise ValueError("Tcl and GDB need distinct ports between 1 and 65535")
    for port in ports:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
except (OSError, ValueError) as error:
    sys.exit(f"OpenOCD port unavailable: {error}")
PY

umask 077
mkdir -p "$root/.work"
work=$(mktemp -d "$root/.work/listen.XXXXXX")
log="$work/openocd.log"
probe=''
stop() {
    if [ -n "$probe" ]; then
        kill -TERM "$probe" 2>/dev/null || true
        wait "$probe" 2>/dev/null || true
    fi
}
trap 'stop; exit 130' INT
trap 'stop; exit 143' TERM HUP

printf 'Waiting for ZKC26B-NAE4 using %s. Current OpenOCD log: %s\n' "$adapter" "$log"
while :; do
    for speed in 1000 100; do
        openocd -f "$cfg/$adapter.cfg" -f "$cfg/hold.tcl" -f "$cfg/om26-debug-profile.tcl" \
            -c 'bindto 127.0.0.1' -c "tcl_port $port" -c 'telnet_port disabled' \
            -c "gdb_port $gdb_port" -c "set om26_uart $uart" -c "adapter speed $speed" -c init \
            -f "$cfg/apply-profile.tcl" > "$log" 2>&1 &
        probe=$!
        while kill -0 "$probe" 2>/dev/null; do
            if grep -q '^OM26_READY ' "$log"; then
                grep -E '^OM26_(MATCH|PROFILE_APPLIED|READY) ' "$log"
                printf 'OpenOCD Tcl listens on 127.0.0.1:%s\n' "$port"
                wait "$probe"
                exit
            fi
            sleep 0.15
        done
        wait "$probe" 2>/dev/null || true
        probe=''
        if grep -q '^OM26_NOT_READY ' "$log"; then
            grep '^OM26_NOT_READY ' "$log" >&2
            exit 1
        fi
        sleep 0.3
    done
done
