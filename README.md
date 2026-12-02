# OpenDisplay for ZKC26B

<img src='examples/specimen.jpg' width=500 />

OpenDisplay port for the ZKONG ZKC26B-NAE4 ESL with an OnMicro OM6626B, a 152×296 four-color JD79661 panel and an RGB LED. The tag advertises as `OD-ZKC26B`. BLE image upload and RGB control were tested on hardware. See the [Firmware_Unified comparison](docs/firmware-unified.md) for feature status and hardware verification.

> [!WARNING]
> This is an unofficial port, provided as-is. You probably don't want to use it on a production hardware. Your warranty is void, if you even have one.  
> Create a full flash backup before the first write.

## Installation

Download the firmware from **Releases** page, or build it yourself.

### Requirments

Python 3, 
* Make
* Add [xPack Arm GNU GCC 12.3.1-1.2](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v12.3.1-1.2) to `PATH`
* `shasum`

```sh
make build I2C=0         # dedicated SWD
make build I2C=1         # SWD at idle
```

Use `I2C=0` for a dedicated debug build. With `I2C=1`, NFC reads and writes briefly use GPIO0/1 for I²C and return them to SWD after each transfer. An active debugger takes precedence. The NTAG has its own radio interface.

Each variant produces a BIN, Intel HEX, SRAM writer and `SHA256SUMS` in `targets/om6626/build/i2c0` or `targets/om6626/build/i2c1`. The release archive uses the same layout with `i2c0/` and `i2c1/` at the top of the extracted folder.

`make deps` fetches the pinned FreeInk SDK, OpenDisplay's uzlib and the QR encoder into `.deps/`. Existing copies can be supplied as absolute `SDK_ROOT`, `UZLIB_ROOT` and `QRCODE_ROOT` paths. `CROSS_COMPILE` selects a compiler prefix. The uzlib directory must contain OpenDisplay's `od_zlib_stream.c` and matching headers. [Pinned dependencies](targets/om6626/README.md#dependencies)

## Verify before flashing

Run these from the repository root. Set `image_dir` to the selected build directory or the corresponding extracted release directory.

```sh
image_dir=targets/om6626/build/i2c1
make verify IMAGE_DIR="$image_dir"
```

`make verify` checks the SHA-256 manifest, application address range, ARM vectors and artifacts.
`make test` is a separate source check. It uses a host C compiler and zlib development headers to test the protocol and panel logic and validate both generated Toolbox configurations.

To check the actual tag, connect GND, SWCLK and SWDIO. Use VCC to 3.3v or CR battery. Board starts a watchdog on boot, that will forcefully disconnect SWD, for successful flash you might need to apply [OpenOCD debug profile](README.md#Debug_preset)

```sh
# Terminal 1. Leave running after OM26_READY.
tools/listen.sh stlink

# Terminal 2. Use the image_dir selected above
python3 tools/flash.py --image-dir "$image_dir" --check
```

`--check` reads the real board's MCU ID, model, panel profile, factory calibration CRC and flash ROM signatures. It confirms the selected image fits the supported sector range. The listener pauses the watchdog and leaves the CPU halted. If the board does not respond, perform a cold start (power off for 30s) and wait for `OM26_READY` again.

## Flash, backup and confirm

```sh
python3 tools/flash.py --image-dir "$image_dir" --write --reset
python3 tools/flash.py --image-dir "$image_dir" --verify
```

`--write` checks the board again and saves a full 1 MiB *backup* in `.work/swd-*/before-flash.bin`. It writes changed application sectors, with the vector sector last, and reads back the application and factory areas. By default, the BIN starts at `0x00404000` and the HEX already carries its addresses.

Adittionaly, `--backup` saves a backup without an image or a flash write, while `--verify` compares the installed bytes with a particular image.

Close any active Toolbox connection before checking BLE with `uv` and `tools/ble.sh`. Set `OD_DEVICE` to the ID from `scan` if several tags have the same name.

```sh
tools/ble.sh scan
tools/ble.sh info --json
tools/ble.sh test-image
```

After `reset run`, ST-Link HLA may print `Error setting register pc` even when the tag starts. Confirm the firmware version over BLE. If flashing was interrupted, keep the initial backup and `sector-progress.txt` before retrying.

## Debug

The listener uses [om26-debug-profile.tcl](tools/openocd/om26-debug-profile.tcl) to pause the hardware watchdog temporarily. It keeps GPIO0/1 in SWD mode, checks the halt and watchdog state, and leaves the UART pins as configured by default. Set `OD_UART=uart0` or `OD_UART=uart1` to route UART to GPIO5/6. See the [debug guide](docs/openocd.md) for GDB, status checks and rollback.


## Acknowledgments

- **OpenDisplay** firmware, BLE protocol, streaming inflater and boot-screen design. [Firmware_Unified](https://github.com/OpenDisplay/Firmware_Unified) · [OpenDisplay/Firmware](https://github.com/OpenDisplay/Firmware) · [GPL-3.0 license](LICENSE)
- **FreeInk and OnMicro** the OM6626 SDK and board bring-up references. [FreeInk](https://github.com/zxcirr/freeink) · [SDK notice](https://raw.githubusercontent.com/zxcirr/freeink/8c6818d8d9adec6ff20ff3d51acd1e0ab660fa21/sdk/NOTICE)
- **Richard Moore and Project Nayuki** the QR encoder. [MIT license](https://github.com/OpenDisplay/Firmware_Unified/blob/8cf27e2d2aaea9638e26ca20ad0e630340472353/third_party/qrcode/LICENSE)

This project is not affiliated with, endorsed, or sponsored by Zkong.
