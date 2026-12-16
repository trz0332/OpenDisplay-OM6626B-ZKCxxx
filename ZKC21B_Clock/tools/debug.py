"""Inspect or roll back the active OpenOCD watchdog/UART profile."""

import argparse
import sys

from flash import OpenOCD


if __name__ == "__main__":
    actions = {"status": "om26_profile_status", "rollback": "om26_profile_rollback"}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    parser.add_argument("--port", type=int, default=6666)
    args = parser.parse_args()
    try:
        with OpenOCD(args.port) as ocd:
            print(ocd.call(actions[args.action]))
    except (OSError, RuntimeError) as error:
        sys.exit(f"OpenOCD error: {error}")
