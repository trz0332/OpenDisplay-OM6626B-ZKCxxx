/* Application-side OTA receiver.
 *
 * The application writes the new image to the staging area in SFlash and, on
 * success, leaves a validated header there.  The next reset runs the
 * bootloader at OTA_BOOT_BASE, which verifies the header/image and copies the
 * image into the application slot.  See ota_layout.h for the flash map.
 */
#include <string.h>

#include "ota.h"
#include "ota_layout.h"
#include "ota_sha.h"
#include "om_driver.h"

#define STAGE_OFF(addr) ((uint32_t)((addr) - OTA_FLASH_BASE))

static bool ota_active;
static uint32_t ota_size;
static uint32_t ota_expected;
static uint32_t ota_erased;
static uint8_t ota_sha[32];
static uint8_t ota_sha_parts;
static bool ota_sha_ready;
static SHA256_CTX ota_ctx;

static uint32_t get_le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void erase_stage_header(void)
{
    __disable_irq();
    drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, STAGE_OFF(OTA_STAGE_BASE));
    __enable_irq();
}

static bool vectors_ok(uint32_t size)
{
    uint32_t vec[2];
    drv_sf_read(OM_SF, DRV_SFS_IFLASH, STAGE_OFF(OTA_STAGE_IMAGE), vec, sizeof(vec));
    const uint32_t sp = vec[0];
    const uint32_t reset = vec[1];
    if ((sp & 7u) || sp < 0x20000000u || sp > 0x20014000u) return false;
    if (!(reset & 1u)) return false;
    const uint32_t entry = reset - 1u;
    return entry >= OTA_APP_BASE && entry < OTA_APP_BASE + size;
}

static bool write_staging_header(void)
{
    ota_header_t header;
    memset(&header, 0, sizeof(header));
    header.magic = OTA_MAGIC;
    header.size = ota_size;
    memcpy(header.sha256, ota_sha, sizeof(header.sha256));

    __disable_irq();
    drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, STAGE_OFF(OTA_STAGE_BASE));
    drv_sf_write(OM_SF, DRV_SFS_IFLASH, STAGE_OFF(OTA_STAGE_BASE),
                 &header, sizeof(header));
    __enable_irq();

    /* Read back through the flash driver: XIP may still return stale data
     * right after programming. */
    ota_header_t check;
    drv_sf_read(OM_SF, DRV_SFS_IFLASH, STAGE_OFF(OTA_STAGE_BASE),
                &check, sizeof(check));
    return memcmp(&header, &check, sizeof(header)) == 0;
}

bool ota_handle(uint16_t command, const uint8_t *payload, size_t len)
{
    switch (command) {
    case OTA_CMD_BEGIN: {
        if (len != 4 + 32) return false;
        const uint32_t size = get_le32(payload);
        if (size < 8u || size > OTA_APP_SIZE) return false;
        ota_size = size;
        ota_expected = 0;
        ota_erased = 0;
        memcpy(ota_sha, payload + 4, sizeof(ota_sha));
        ota_sha_parts = 3;
        ota_sha_ready = true;
        sha256_init(&ota_ctx);
        ota_active = true;
        erase_stage_header();
        return true;
    }
    case OTA_CMD_BEGIN_SHORT: {
        if (len != 4u) return false;
        const uint32_t size = get_le32(payload);
        if (size < 8u || size > OTA_APP_SIZE) return false;
        ota_size = size;
        ota_expected = 0;
        ota_erased = 0;
        memset(ota_sha, 0, sizeof(ota_sha));
        ota_sha_parts = 0;
        ota_sha_ready = false;
        sha256_init(&ota_ctx);
        ota_active = true;
        erase_stage_header();
        return true;
    }
    case OTA_CMD_SHA_PART: {
        if (!ota_active || ota_sha_ready || len != 1u + 16u || payload[0] > 1u)
            return false;
        memcpy(ota_sha + (size_t)payload[0] * 16u, payload + 1, 16u);
        ota_sha_parts |= (uint8_t)(1u << payload[0]);
        if (ota_sha_parts == 3u) ota_sha_ready = true;
        return true;
    }
    case OTA_CMD_DATA: {
        if (!ota_active || !ota_sha_ready || len < 5u) return false;
        const uint32_t offset = get_le32(payload);
        const uint32_t count = (uint32_t)(len - 4);
        if (offset != ota_expected || count > ota_size - offset) return false;
        const uint32_t end = offset + count;

        /* Erase each image sector the first time it is touched.  The first
         * byte of a sector is only reached after all prior data is written. */
        __disable_irq();
        while (ota_erased < end) {
            drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH,
                                STAGE_OFF(OTA_STAGE_IMAGE) + ota_erased);
            ota_erased += DRV_SF_SECTOR_SIZE;
        }
        drv_sf_write(OM_SF, DRV_SFS_IFLASH,
                     STAGE_OFF(OTA_STAGE_IMAGE) + offset, payload + 4, count);
        __enable_irq();

        sha256_update(&ota_ctx, payload + 4, count);
        ota_expected = end;
        return true;
    }
    case OTA_CMD_END: {
        if (!ota_active || !ota_sha_ready || ota_expected != ota_size) {
            ota_active = false;
            return false;
        }
        uint8_t digest[32];
        ota_sha_final(&ota_ctx, digest);
        ota_active = false;
        if (memcmp(digest, ota_sha, sizeof(digest)) != 0) return false;
        if (!vectors_ok(ota_size)) return false;
        if (!write_staging_header()) {
            erase_stage_header();
            return false;
        }
        return true;
    }
    case OTA_CMD_ABORT:
        ota_active = false;
        ota_sha_parts = 0;
        ota_sha_ready = false;
        erase_stage_header();
        return true;
    default:
        return false;
    }
}
