/* OTA bootloader, linked at OTA_BOOT_BASE (0x00404000).
 *
 * At reset the chip starts at the application start; this image only checks
 * the OTA staging header, verifies the staged application (SHA-256), copies
 * it into the application slot, then jumps there.  It has no BLE stack: OTA
 * reception happens in the application (src/ota.c), and this bootloader is
 * what makes power loss during the copy recoverable (the staging header is
 * still valid, so the next boot retries).
 */
#include <string.h>

#include "om.h"
#include "om_driver.h"
#include "nvds.h"
#include "sha256.h"

#include "ota_layout.h"
#include "ota_sha.h"

#define FLASH_OFF(addr) ((uint32_t)((addr) - OTA_FLASH_BASE))

/* The BLE baseband is in the always-on/PMU domain and is not reset by the
 * Cortex-M reset.  If it is still active while this bootloader erases/writes
 * the application slot, the flash/DMA operations can fail or hang.  A cold
 * power cycle starts it clean; a software/OTA reboot does not.  Reset it here,
 * after the CPU reset and with interrupts disabled, and hold it until the
 * bootloader is done. */
static void hold_ble_baseband_in_reset(void)
{
    uint32_t value = OM_PMU->MISC_CTRL;
    value &= ~PMU_MISC_CTRL_BB_32K_SOFT_RSTN_MASK;
    value |= PMU_MISC_CTRL_BB_1_RESET_MASK |
             PMU_MISC_CTRL_BB_2_RESET_MASK |
             PMU_MISC_CTRL_BB_2_APB_RESET_MASK;
    OM_PMU->MISC_CTRL = value;
    DRV_DELAY_US(20);
}

static void release_ble_baseband(void)
{
    uint32_t value = OM_PMU->MISC_CTRL;
    value &= ~(PMU_MISC_CTRL_BB_1_RESET_MASK |
               PMU_MISC_CTRL_BB_2_RESET_MASK |
               PMU_MISC_CTRL_BB_2_APB_RESET_MASK);
    value |= PMU_MISC_CTRL_BB_32K_SOFT_RSTN_MASK;
    OM_PMU->MISC_CTRL = value;
    DRV_DELAY_US(20);
}

static bool image_ok(uint32_t flash_addr, uint32_t size)
{
    uint32_t vec[2];
    if (size < 8u || size > OTA_APP_SIZE) return false;
    drv_sf_read(OM_SF, DRV_SFS_IFLASH, FLASH_OFF(flash_addr), vec, sizeof(vec));
    const uint32_t sp = vec[0];
    const uint32_t reset = vec[1];
    if ((sp & 7u) || sp < 0x20000000u || sp > 0x20014000u) return false;
    if (!(reset & 1u)) return false;
    const uint32_t entry = reset - 1u;
    return entry >= OTA_APP_BASE && entry < OTA_APP_BASE + size;
}

static bool sha_matches(uint32_t flash_addr, uint32_t size, const uint8_t expected[32])
{
    uint8_t buffer[256];
    uint8_t digest[32];
    SHA256_CTX ctx;
    sha256_init(&ctx);
    for (uint32_t off = 0; off < size; ) {
        uint32_t n = size - off;
        if (n > sizeof(buffer)) n = sizeof(buffer);
        drv_sf_read(OM_SF, DRV_SFS_IFLASH, FLASH_OFF(flash_addr) + off, buffer, n);
        sha256_update(&ctx, buffer, n);
        off += n;
    }
    ota_sha_final(&ctx, digest);
    return memcmp(digest, expected, sizeof(digest)) == 0;}

static void erase_app(uint32_t size)
{
    for (uint32_t off = 0; off < size; off += DRV_SF_SECTOR_SIZE)
        drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH,
                            FLASH_OFF(OTA_APP_BASE) + off);
}

static void copy_app(uint32_t size)
{
    uint8_t buffer[256];
    for (uint32_t off = 0; off < size; off += sizeof(buffer)) {
        uint32_t n = size - off;
        if (n > sizeof(buffer)) n = sizeof(buffer);
        drv_sf_read(OM_SF, DRV_SFS_IFLASH,
                    FLASH_OFF(OTA_STAGE_IMAGE) + off, buffer, n);
        drv_sf_write(OM_SF, DRV_SFS_IFLASH,
                     FLASH_OFF(OTA_APP_BASE) + off, buffer, n);
    }
}

static bool install_staged(bool *app_modified)
{
    ota_header_t header;
    *app_modified = false;
    drv_sf_read(OM_SF, DRV_SFS_IFLASH, FLASH_OFF(OTA_STAGE_BASE),
                &header, sizeof(header));
    if (header.magic != OTA_MAGIC || header.size < 8u ||
        header.size > OTA_APP_SIZE)
        return false;
    if (!image_ok(OTA_STAGE_IMAGE, header.size))
        return false;
    if (!sha_matches(OTA_STAGE_IMAGE, header.size, header.sha256))
        return false;

    *app_modified = true;
    erase_app(header.size);
    copy_app(header.size);

    if (!sha_matches(OTA_APP_BASE, header.size, header.sha256))
        return false;

    /* Only after the application is verified, mark the staging area empty.
     * A reset before this point simply retries on the next boot. */
    drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, FLASH_OFF(OTA_STAGE_BASE));
    return true;
}

static void jump_to_app(void)
{
    const uint32_t *vec = (const uint32_t *)OTA_APP_BASE;
    typedef void (*entry_t)(void);
    release_ble_baseband();
    __disable_irq();
    SCB->VTOR = OTA_APP_BASE;
    __DSB();
    __ISB();
    __set_MSP(vec[0]);
    ((entry_t)vec[1])();
    for (;;) { }
}

int main(void)
{
    hold_ble_baseband_in_reset();
    drv_wdt_init(0);
    drv_icache_enable();
    drv_pmu_dcdc_enable(true);
    /* nvds_init also brings up the SFlash driver on this SDK. */
    (void)nvds_init(OTA_NVDS_OFFSET);

    bool app_modified = false;
    bool installed = install_staged(&app_modified);
    if (!installed && (app_modified || !image_ok(OTA_APP_BASE, OTA_APP_SIZE))) {
        /* Either the copy failed after the application was touched, or there
         * is no valid image to run.  Keep the bootloader alive for SWD
         * recovery / a retry on the next reset instead of jumping into
         * possibly erased flash. */
        for (;;) __WFI();
    }
    jump_to_app();
}
