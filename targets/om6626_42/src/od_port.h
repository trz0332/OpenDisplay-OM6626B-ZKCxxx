#ifndef OD_OM6626_PORT_H
#define OD_OM6626_PORT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "opendisplay_structs.h"

enum {
    /* ZKC42B-NE4：4.2 寸 400x300 四色（黑/白/红/黄），2bpp */
    OD_WIDTH = 400,
    OD_HEIGHT = 300,
    /* 400 能被 4 整除，控制器行宽就等于可见宽度，不需要补齐 */
    OD_STRIDE = 400,
    OD_X_OFFSET = 0,
    /* Frame layout from the host/protocol: width*height/4, rows packed continuously. */
    OD_IMAGE_BYTES = (OD_WIDTH * OD_HEIGHT + 3) / 4,
    /* Panel buffer actually streamed to the controller: whole bytes per row. */
    OD_PANEL_BYTES = (OD_STRIDE / 4) * OD_HEIGHT,
    OD_COMPANY_ID = 0x2446,
    OD_CONFIG_MAX_FRAMES = 15,
    OD_EPD_CS = 22,
    OD_EPD_RESET = 16,
    OD_EPD_SCLK = 15,
    OD_EPD_MOSI = 21,
    OD_EPD_DC = 20,
    OD_EPD_BUSY = 3,
    OD_EPD_ENABLE = 7,
    OD_LED_R = 4,
    OD_LED_G = 18,
    OD_LED_B = 17,
    OD_I2C_SCL = 0,
    OD_I2C_SDA = 1,
    OD_NTAG_ENABLE = 19,
    OD_I2C_HZ = 100000
};

/* All deadlines use the wrapping 32.768 kHz PMU timer. */
#define OD_TICKS(ms) (((ms) * 32768u + 999u) / 1000u)

#define OD_FW_MAJOR 0
#define OD_FW_MINOR 1
#define OD_FW_PATCH 1

/* 1 = 开机直接画自检图案（不上 BLE、不管存图），用来确认面板真实几何。 */
#ifndef OD_SELFTEST
#define OD_SELFTEST 0
#endif

#ifndef OD_ENABLE_I2C
#define OD_ENABLE_I2C 0
#endif

void od_receive(const uint8_t *value, size_t size, uint16_t att_capacity, uint32_t now);
void od_session_reset(void);
void od_refresh_complete(bool success);
void od_show_boot_banner(const uint8_t address[6], uint32_t now);
void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6]);
#if OD_SELFTEST
void od_selftest_pattern(uint32_t now);
#endif

/* Implemented by the target or host test harness. */
bool od_notify(const uint8_t *data, size_t size);
struct MsdAdvertisement od_msd(void);
void od_reboot_request(void);
bool od_panel_busy(void);
void od_panel_start(const uint8_t *image, uint32_t now);
void od_panel_poll(uint32_t now);
bool od_led_start(const struct LedFlashPattern *pattern);
void od_led_stop(void);
void od_led_tick(void);

#endif
