#include <string.h>

#include "om.h"
#include "om_driver.h"
#include "evt.h"
#include "evt_timer.h"
#include "nvds.h"
#include "nvds_tags.h"
#include "ob_config.h"
#include "omble.h"
#include "drv_pmu.h"

#include "ble.h"
#if OD_ENABLE_I2C
#include "nfc.h"
#endif
#include "board.h"
#include "cal_page.h"
extern bool od_image_load(void);
extern void od_show_saved_image(uint32_t);

/* Three erased sectors in the V1.3 dump, separate from factory NVDS at 0xfc000. */
#define PORT_NVDS_OFFSET 0x000f0000u

static bool load_address(uint8_t address[6])
{
    if (nvds_init(PORT_NVDS_OFFSET) == NVDS_OK) {
        nvds_tag_len_t len = 6;
        if (nvds_get(NVDS_TAG_BD_ADDRESS, &len, address) == NVDS_OK &&
            len == 6 && (address[5] & 0xc0u) == 0xc0u) return true;
    }
    /* 每台设备独立的随机静态地址（原版逻辑），首次生成后存入 NVDS */
    uint32_t first = drv_rng_get();
    uint32_t second = drv_rng_get();
    memcpy(address, &first, 4);
    address[4] = (uint8_t)second;
    address[5] = (uint8_t)((second >> 8) & 0x3fu) | 0xc0u;
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;
}

uint8_t g_bd_addr[6];

void od_restore_bd_addr(void)
{
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, g_bd_addr);
}

/* ==== 主循环：不睡 ======================================================
 * 2026-12-11 起明确不做任何睡眠（不做 retention deep sleep，也不 WFI 挂起）：
 * 多个手机实测"只有开机那会儿能搜到广播"，而深睡是本工程唯一会动到射频
 * 时钟/唤醒源的东西（§14.10、§14.12）。先把睡眠整段去掉，用最简单的
 * "一直跑 + 固定间隔广播"把链路跑稳，功耗问题以后单独再做。
 * 代价：CPU 常开约 2–3 mA。
 */
volatile uint32_t od_loops;          /* 调试：主循环圈数 */

int main(void)
{
    struct ob_stack_param stack = {
        .max_connection = 1,
        .max_ext_adv_set = 1,
        .max_att_mtu = 247,
        .max_gatt_serv_num = OB_LE_HOST_MAX_GATT_SERV_NUM,
        .max_gatt_write_cache = 0,
        .smp_sc_support = false,
    };
    uint8_t address[6];

    drv_wdt_init(0);
    /* 代码是 XIP 跑在片内 SFlash 上的：不开 8 KB I-cache 的话每条指令都要从
     * SPI flash 取，既慢又一直在读 flash（耗电）。SDK 的 SystemInit 只在
     * CONFIG_XIP_FLASH_ALL 下才开，本工程没定义，所以这里显式打开。 */
    drv_icache_enable();
    board_init();
    drv_pmu_32k_enable_in_deep_sleep(true);
    drv_rf_init();
    evt_init();
    evt_timer_init();
    if (!load_address(address)) {
        for (;;) __WFI();
    }
    memcpy(g_bd_addr, address, 6);
    if (omble_init(&stack) != OB_ERROR_NO_ERR || !od_ble_init(address)) {
        for (;;) __WFI();
    }

    __enable_irq();
#if OD_ENABLE_I2C
    /* 把本机连接参数写进 NTAG：手机碰一下打开网页，URL 里带 ?n=ODxxxxxx，
     * 网页就能只列这一台设备。面板空闲时做，失败也不影响开机。 */
    od_nfc_program(address);
#endif
#if OD_SELFTEST
    /* 自检：只画图案上屏，验证面板几何。 */
    od_selftest_pattern(board_now());
#else
    /* 开机有存图就直接显示上次上传的图，没有才画二维码启动页。 */
    if (od_image_load()) od_show_saved_image(board_now());
    else od_show_boot_banner(address, board_now());
#endif

    while (1) {
        evt_schedule();
        uint32_t now = board_now();
        ++od_loops;
        od_panel_poll(now);
        cal_tick(now);
        od_ble_poll(now);
    }
}
