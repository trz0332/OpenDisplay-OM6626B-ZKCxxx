# OpenDisplay for ZKC21B-NAE4 with OM6626B V1.3

Target for the `ZK_EL_OM26V/26SM/26SF_V1.3` board, running the factory firmware
OMBLE2 2.4.7607 and equipped with a 152 × 296 B/W/R/Y display panel. This port utilizes
constants, packet structures, and a streaming zlib decoder from the OpenDisplay/Firmware
repository. The bootloader, radio stack, SPI, GPIO, timer, and BLE address storage
rely on the OnMicro SDK. This port is decoupled from PlatformIO targets.

## Dependencies

Build, verification, and packaging commands are executed from the [repository root](../../README.md).

| Component | Source | Manual Installation |
|---|---|---|
| OnMicro SDK and `rom_lib_ble_1peripheral.a` | `make deps` downloads the `sdk/` directory from [FreeInk `8c6818d`](https://github.com/zxcirr/freeink/tree/8c6818d8d9adec6ff20ff3d51acd1e0ab660fa21/sdk). | Specify the absolute path to the `sdk/` directory for this revision via `SDK_ROOT`. |
| OpenDisplay streaming zlib decoder | `make deps` and `make test` download the required files from [OpenDisplay `2cd03db`](https://github.com/OpenDisplay/Firmware/tree/2cd03dbec89d35d208890e6ce2404faba7e01aeb/lib/uzlib) and verify their hashes. | Specify the absolute path to the `lib/uzlib/` directory for this revision in `UZLIB_ROOT`. |
| Boot QR encoder | `make deps` and `make test` download the MIT-licensed encoder from [Firmware_Unified `8cf27e2`](https://github.com/OpenDisplay/Firmware_Unified/tree/8cf27e2d2aaea9638e26ca20ad0e630340472353/third_party/qrcode) and verify its hashes. | Set `QRCODE_ROOT` to the directory containing `qrcode.c`, `qrcode.h` and `LICENSE`. |
| ARM Compiler | [xPack GNU Arm Embedded GCC 12.3.1-1.2](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v12.3.1-1.2) for building the firmware and the bootloader in SRAM. | Add the `bin` directory to your `PATH` or set the `CROSS_COMPILE` variable. |
| Host `zlib` | The header and library are required only for `make test`. | Install using your operating system's package manager. |

The firmware uses `od_zlib_stream_push` and `od_zlib_stream_poll`. These functions are provided by the `uzlib` copy from the OpenDisplay project. Using a Git submodule would have required including the entire OpenDisplay source repository or extracting its `lib/uzlib` component into a separate repository. The current bootloader retrieves only the necessary files and verifies them using their SHA-256 hashes. A dump of the factory firmware was used to analyze the board.

| Variant | Output Files | Usage |
|---|---|---|
| `I2C=0` | `build/i2c0/opendisplay-zkc21b-nae4.{bin,hex,elf,map}` | BLE, display, RGB LED, and SWD |
| `I2C=1` | `build/i2c1/opendisplay-zkc21b-nae4.{bin,hex,elf,map}` | BLE, display, RGB LED, NFC reads and writes, and SWD between I²C transfers |

Both variants verify the initial stack pointer (SP), the Thumb reset vector, and ensure that the `BIN` and `HEX` files match. Host tests verify RAW and zlib modes, PIPE sequencing and retransmissions, connection drops, configuration fragmentation (at an MTU of 23), screen update procedures, SPI errors, BUSY signal timeouts, LED commands, and flash sequences. With `I2C=1`, the tests also verify NDEF data reading across a two-block boundary. In testing with `py-opendisplay` 8.3.1 via a software transport, all four combinations—DIRECT/PIPE and RAW/zlib—successfully transmitted an accurate frame with an MTU of 247. The PIPE mode also functioned correctly with an MTU of 23. For the DIRECT mode, this client sends 230 bytes of data per block, requiring an MTU of at least 235.

## Format and Peripherals

- The BLE interface advertises a service and characteristic with the UUID `0x2446`, supporting "write," "write without response," and "notifications." The device name is `OD-ZKC21B`. MSD (Manufacturer Specific Data) uses the identifier `0x2446`. The BLE address is generated upon the first boot and stored in a dedicated NVDS region.
- OpenDisplay supports reading configuration and version information, `DIRECT_WRITE` and `PIPE_WRITE` (with a window size of 1), full screen updates, and system restarts. Data transmission supports both RAW and zlib formats, with a 512-byte window. In RAW PIPE mode, the transmission concludes upon receipt of the final block; in compressed (zlib) PIPE mode, an explicit `END` command is required. The board configuration is embedded.
- The display panel accepts 11,248 bytes per frame, with four pixels per byte (most significant pixel first). The color code sequence is: black, white, yellow, and red. The driver monitors the BUSY signal (with a timeout) and powers down the display after an update is complete. - The RGB LED is accessible via commands `0x0073` and `0x0075`. The RGB332 color value and
brightness are converted into PWM signals for Timer 0. Patterns are executed based on a timer.
- With `I2C=1`, `0x0083` reads and writes NDEF over 100 kHz I²C0 to the NT3H1201 at `0x55`. Reads return raw NDEF in one notification and are bounded by the MTU and a 94-byte cap. Writes target the leading NDEF TLV and preserve other tag data. GPIO0/1 revert to SWD after each I²C transfer. An active debugger causes NFC bus operations to fail. Disconnect the probe and power-cycle to test standalone NFC.
- The startup screen is generated in `src/boot.c`. It uses the same frame buffer and full-refresh path as uploaded images. `READ_IDENT` (`0x0046`) reports the built-in JD79661 panel. [Firmware_Unified comparison](../../docs/firmware-unified.md)

| Signal | GPIO | Level or Mode |
|---|---:|---|
| CS, SCLK, MOSI | 22, 15, 21 | SPI1 mode 0, 8 MHz, CS active low |
| DC | 20 | 0 for command, 1 for data |
| EPD RESET | 16 | active low |
| BUSY | 3 | low = busy, high = ready |
| EPD EN | 7 | active high |
| RGB R, G, B | 4, 18, 17 | PWM, active low |
| I²C SCL, SDA | 0, 1 | open-drain with pull-up enabled during exchange |
| SWCLK, SWDIO | 0, 1 | SWD in idle state and with an active debugger |
| BOOT, UART TX/RX, RESET MCU | 4, 5/6, 13 | Standard ROM ISP and MCU reset |
