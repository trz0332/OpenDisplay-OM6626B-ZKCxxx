# OD Toolbox Configuration

| Packet | Confirmed Details |
|---|---|
| `0x01` System | `ic_type=10` in the port schema, BLE enabled, `pwr_pin=0xFF`. |
| `0x02` Manufacturer | DIY manufacturer ID, revision 13, driver preset index 34, and panel preset index 50 (based on the local schema). The actual board model is recorded in the profile. |
| `0x04` Power | Battery-powered. Capacity and chemistry are unknown; voltage monitoring is not implemented in this version. |
| `0x20` Display | ID `1031` (JD79661), 152 × 296 resolution, 31 × 60 mm active area, BWRY (black/white/red/yellow) color scheme, 0° rotation, full-refresh mode. The `0x1B` flags indicate support for DIRECT, PIPE, zlib, and streaming decompression. |

All mandatory packets and the single display unit are present. The sequence
for the two-bit color codes on the panel is: `black, white, yellow, red`. Panel power management via GPIO7, signal polarities, and debug pins are defined in the [hardware profile](../config/board-profile.json). GPIO7 enables the JD79661 driver itself during the update process. Changing the `pwr_pin` setting in a Toolbox file will not alter the behavior of this build. Version 0.1.4 introduces an RGB block, `0x21`. The `I2C=0` build outputs 157 bytes, while the `I2C=1` build adds blocks `0x24` (I²C) and `0x2A` (NFC), resulting in a total output of 223 bytes. The `make test` command verifies these configurations against the firmware data.

Toolbox configurations lacking the OM6626B preset may result in an "unknown" MCU or panel being identified, or the assignment of a different label upon subsequent export. This port does not require the proprietary Toolbox 3.x identifiers or update waveform packets; all necessary settings are embedded directly within the firmware. The configuration file serves as a reference and a backup of the settings reported by the device.

```sh
python3 tools/check_config.py config/OD-ZKC21B.json
python3 tools/check_config.py new-export.json --correct-target corrected.json
```

The script validates the length, CRC, packet composition and sequence, dimensions, color scheme, and pin assignments for this model. The `--expect <config.bin>` flag requires a byte-for-byte match against a reference file. The `--correct-target` flag generates a new file, preserving the binary packet while retaining the existing JSON fields.
