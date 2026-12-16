#include <string.h>

#include "om.h"
#include "om_driver.h"
#include "evt.h"
#include "evt_timer.h"
#include "nvds.h"
#include "nvds_tags.h"
#include "ob_config.h"
#include "omble.h"
#include "pm.h"
#include "drv_pmu.h"

#include "ble.h"
#include "batt.h"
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

/* ==== 空闲深睡 ==========================================================
 * 不干活时进 retention sleep（数据手册 ~1.2 µA），靠 BLE 事件 / PMU 定时器 /
 * GPIO 唤醒；这样 CR2032 才可能从“几天”变成“几个月”。
 *
 * 两个关键点：
 * 1) BLE 协议栈在 ROM 里，它用 rom_pm_sleep_prevent/allow 记录自己的占用，
 *    状态位在 0x20013F28（PM_ID_NUM = 64 → 2 个字）；本工程链接的 SDK pm.c
 *    是另一份实现，两边的 pm_env 不共享。所以这里直接读 ROM 那两个字：
 *    BLE 一占用就只 WFI、绝不深睡。
 * 2) 面板状态机是靠轮询推进的，刷新期间给它一个 10 ms 的唤醒节拍，
 *    并且不允许深睡。
 * 上电后先保持清醒 30 s，方便 SWD 连接（刷机/调试）。
 */
enum {
    ROM_PM_STATE_ADDR = 0x20013F28,
    AWAKE_AFTER_BOOT_MS = 30000u,
    PANEL_TICK_MS = 10u
};

/* 调试开关：1 = 完全禁止深睡（用于隔离"深睡 vs 广播"的问题，正常构建为 0）。 */
#ifndef OD_DEBUG_NO_SLEEP
#define OD_DEBUG_NO_SLEEP 0
#endif

static evt_timer_t idle_tick;
static bool tick_armed;
static bool sleep_locked;
static uint32_t awake_until;
volatile uint32_t od_loops;          /* 调试：主循环圈数 */
volatile uint32_t od_deep_sleeps;    /* 调试：进入“可深睡”状态的圈数 */

static void idle_tick_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
}

static bool ble_allows_sleep(void)
{
    const volatile uint32_t *state = (const volatile uint32_t *)ROM_PM_STATE_ADDR;
    return state[0] == 0 && state[1] == 0;
}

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
    /* 电池/VCC 采样：先等模拟块稳定再采第一次，之后主循环定期重采。 */
    od_batt_probe();
    awake_until = board_now() + OD_TICKS(AWAKE_AFTER_BOOT_MS);
    /* 开机有存图就直接显示上次上传的图，没有才画二维码启动页。 */
    if (od_image_load()) od_show_saved_image(board_now());
    else od_show_boot_banner(address, board_now());
    while (1) {
        evt_schedule();
        uint32_t now = board_now();
        ++od_loops;
        od_panel_poll(now);
        cal_tick(now);
        od_batt_tick(now);
        bool pending = od_ble_poll(now);

        /* 面板状态机靠轮询推进：刷新期间给它 10 ms 节拍，并禁止深睡。 */
        bool busy = od_panel_busy() || pending;
        if (busy && !tick_armed) {
            evt_timer_set(&idle_tick, PANEL_TICK_MS, EVT_TIMER_REPEAT, idle_tick_cb, NULL);
            tick_armed = true;
        } else if (!busy && tick_armed) {
            evt_timer_del(&idle_tick);
            tick_armed = false;
        }

        /* 空闲且 BLE 侧没占用才允许深睡；上电 30 s 内保持清醒；
         * 若广播反复被停（od_sleep_block），说明深睡会弄丢射频事件，放弃深睡。 */
        bool can_sleep = !OD_DEBUG_NO_SLEEP && !busy && (int32_t)(now - awake_until) >= 0 &&
                         !od_sleep_block && ble_allows_sleep();
        if (can_sleep) {
            if (sleep_locked) { pm_sleep_allow(PM_ID_USER0); sleep_locked = false; }
            ++od_deep_sleeps;
        } else if (!sleep_locked) {
            pm_sleep_prevent(PM_ID_USER0);
            sleep_locked = true;
        }
        /* 放松锁时进 retention sleep，否则只 WFI 等中断（面板节拍 / BLE / 定时器）。 */
        pm_power_manage();
    }
}
