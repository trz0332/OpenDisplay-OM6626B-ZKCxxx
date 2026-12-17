#ifndef OD_OM6626_PORT_H
#define OD_OM6626_PORT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "opendisplay_structs.h"
#include "od_board.h"

/* 几何与板级特性由 od_board.h 提供（-DOD_BOARD_42 选 4.2 寸）。 */
enum {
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

/* All deadlines use the wrapping 32.768 kHz PMU timer.  Use 64-bit math here:
 * the 300000 ms battery period would overflow the 32-bit multiply
 * (300000 * 32768 > 2^32) and silently become ~38 s. */
#define OD_TICKS(ms) ((uint32_t)(((uint64_t)(ms) * 32768u + 999u) / 1000u))

#define OD_FW_MAJOR 0
#define OD_FW_MINOR 2
/* OD_FW_PATCH 由 od_board.h 按板子给 */

#ifndef OD_ENABLE_I2C
#define OD_ENABLE_I2C 0
#endif

/* 1 = 空闲进 retention sleep（--pm 1）；0 = 常开，最稳 */
#ifndef OD_PM_SLEEP
#define OD_PM_SLEEP 0
#endif

/* 诊断：1 = 用 pm_sleep_check() 的返回值直方图代替 pm_power_manage() */
#ifndef OD_PM_CHK
#define OD_PM_CHK 0     /* 1 = 直接调用 checker 回调（危险，仅离线分析用） */
#endif

#ifndef OD_PM_DIAG
#define OD_PM_DIAG 0
#endif

/* 占空比广播：睡 60 s，醒来开广播 8 s */
#ifndef OD_PM_DUTY
#define OD_PM_DUTY 0
#endif

/* 对照实验：1 = 清醒窗口结束后停掉广播（仅用于定位唤醒源） */
#ifndef OD_PM_STOP_ADV
#define OD_PM_STOP_ADV 0
#endif

void od_receive(const uint8_t *value, size_t size, uint16_t att_capacity, uint32_t now);
void od_session_reset(void);
void od_refresh_complete(bool success);
void od_show_boot_banner(const uint8_t address[6], uint32_t now);
void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6]);

/* 1 = 开机画自检图案（调面板用）。4.2" 有实现，2.13" 没有。 */
#ifndef OD_SELFTEST
#define OD_SELFTEST 0
#endif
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
