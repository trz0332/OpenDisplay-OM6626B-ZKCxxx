#ifndef OTA_LAYOUT_H
#define OTA_LAYOUT_H

#include <stdint.h>

/* Flash layout for the OTA build (shared by app, bootloader and tools):
 *
 *   0x00400000..0x00403FFF  MBR / CPFT / factory, untouched
 *   0x00404000..0x00413FFF  OTA bootloader (64 KB)
 *   0x00414000..0x00451FFF  application slot (248 KB, ends at the image store)
 *   0x00452000..0x00455FFF  picture store (2.13") / unused (4.2")
 *   0x00456000..0x00456FFF  OTA staging header (one 4K sector)
 *   0x00457000..0x00494FFF  OTA staging image (OTA_APP_SIZE bytes max)
 *   0x004F0000..            NVDS
 */
#define OTA_FLASH_BASE   0x00400000u
#define OTA_BOOT_BASE    0x00404000u
#define OTA_BOOT_SIZE    0x00010000u
#define OTA_APP_BASE     (OTA_BOOT_BASE + OTA_BOOT_SIZE)
#define OTA_APP_END      0x00452000u
#define OTA_APP_SIZE     (OTA_APP_END - OTA_APP_BASE)
#define OTA_STAGE_BASE   0x00456000u
#define OTA_STAGE_IMAGE  (OTA_STAGE_BASE + 0x1000u)
#define OTA_STAGE_MAX    OTA_APP_SIZE
#define OTA_NVDS_BASE    0x004F0000u
#define OTA_NVDS_OFFSET  (OTA_NVDS_BASE - OTA_FLASH_BASE)

#define OTA_MAGIC        0x3154414Fu  /* "OTA1" in flash byte order */

typedef struct {
    uint32_t magic;
    uint32_t size;
    uint32_t flags;
    uint32_t reserved;
    uint8_t sha256[32];
} ota_header_t;

#if (OTA_APP_BASE + OTA_APP_SIZE) > OTA_APP_END
#error "application slot overlaps the image store"
#endif
#if (OTA_APP_END + 0x3000u) > OTA_STAGE_BASE
#error "application slot overlaps the OTA staging header"
#endif
#if (OTA_STAGE_IMAGE + OTA_STAGE_MAX) > OTA_NVDS_BASE
#error "OTA staging image overlaps NVDS"
#endif

#endif /* OTA_LAYOUT_H */
