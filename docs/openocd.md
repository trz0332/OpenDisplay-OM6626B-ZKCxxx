# OpenOCD debug profile

Connect SWCLK to GPIO0, SWDIO to GPIO1 and GND to the board. Use a 3.3 V logic probe and the board's supply as VTref where the probe requires it. The tested ST-Link attach path uses neither BOOT nor a wired reset. A cold start can help when stock firmware has already changed the shared pins away from SWD.

## Start and inspect

```sh
tools/listen.sh stlink
python3 tools/debug.py status
```

Run the listener and the status check in separate terminals. The listener first tries 1000 kHz and then 100 kHz. Use `tools/listen.sh cmsisdap` to select the CMSIS-DAP configuration. ST-Link v2 with OpenOCD 0.12.0 is the bench-tested combination.

`hold.tcl` halts the CPU and checks the Cortex-M4 ID. `apply-profile.tcl` also checks the ZKC21B-NAE4 model and display pin data before applying `om26-debug-profile.tcl`. The profile pauses the watchdog in its PMU register and verifies the key and stable counter over 17 seconds. `OM26_READY` means those checks passed. These settings live in registers and the OpenOCD session. Firmware and factory flash stay intact.

`OD_UART=keep` is the default. `OD_UART=uart0` or `OD_UART=uart1` changes only the GPIO5/6 mux fields. Tcl listens on `127.0.0.1:6666`. Set `OD_TCL_PORT` on the listener and pass `--port` to the Python tools when using a different port.

## Debug with GDB

```sh
OD_GDB_PORT=3333 OD_UART=uart0 tools/listen.sh stlink
```

In a second terminal, use the ELF from your local build for symbols.

```sh
arm-none-eabi-gdb targets/om6626/build/i2c1/opendisplay-zkc21b-nae4.elf
```

```gdb
target remote 127.0.0.1:3333
monitor om26_profile_status
```

Set breakpoints and continue as needed. `I2C=1` firmware gives an active debugger priority on the shared pads. For standalone NFC reads over BLE, disconnect the SWD lines and perform a cold start.

## Roll back

While the target is halted and the original OpenOCD session is still open, restore the saved watchdog mode and UART mux with:

```sh
python3 tools/debug.py rollback
```

In GDB the equivalent is `monitor om26_profile_rollback`. Closing OpenOCD discards its saved baseline. After that, cold-start the tag to restore normal hardware initialization. Use `Ctrl+C` in the listener terminal to stop OpenOCD.
