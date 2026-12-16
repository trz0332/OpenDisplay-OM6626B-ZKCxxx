#ifndef OTA_H
#define OTA_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Vendor OTA commands (BLE, same 0x00Bx opcode space as the other vendor
 * commands).  The host writes the raw application image (linked for
 * OTA_APP_BASE) to the staging area and then reboots; the bootloader verifies
 * and copies it into the application slot. */
#define OTA_CMD_BEGIN 0x00B0u   /* payload: size(LE32) + sha256(32) */
#define OTA_CMD_DATA  0x00B1u   /* payload: offset(LE32) + data */
#define OTA_CMD_END   0x00B2u   /* no payload; verify + write staging header */
#define OTA_CMD_ABORT 0x00B3u   /* no payload; drop the staging header */
/* Short-frame mode for BLE hosts (notably iOS WeChat) whose GATT writes are
 * limited to 20 bytes.  BEGIN_SHORT is size only; the SHA is sent afterwards
 * in two SHA_PART frames.  Both fit within a 20-byte write. */
#define OTA_CMD_BEGIN_SHORT 0x00B4u /* payload: size(LE32) */
#define OTA_CMD_SHA_PART    0x00B5u /* payload: index(1) + 16-byte SHA part */

/* Handle one OTA command.  Returns true to reply ACK, false to reply NACK. */
bool ota_handle(uint16_t command, const uint8_t *payload, size_t len);

#endif /* OTA_H */
