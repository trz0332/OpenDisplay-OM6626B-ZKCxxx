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
#include "batt.h"
extern bool od_image_load(void);
extern void od_show_saved_image(uint32_t);

/* Three erased sectors in the V1.3 dump, separate from factory NVDS at 0xfc000. */
#define PORT_NVDS_OFFSET 0x000f0000u

/* Reset the BLE baseband at app startup.  It is in the always-on/PMU domain
 * and is not reset by a CPU system reset; a software reboot would otherwise
 * leave the previous BLE stack active and could hang drv_rf_init() (which runs
 * before omble_init()/bb_init()).  This runs with interrupts still disabled. */
static void reset_ble_baseband(void)
{
    uint32_t value = OM_PMU->MISC_CTRL;
    value &= ~PMU_MISC_CTRL_BB_32K_SOFT_RSTN_MASK;
    value |= PMU_MISC_CTRL_BB_1_RESET_MASK | PMU_MISC_CTRL_BB_2_RESET_MASK |
             PMU_MISC_CTRL_BB_2_APB_RESET_MASK;
    OM_PMU->MISC_CTRL = value;
    DRV_DELAY_US(20);
    value &= ~(PMU_MISC_CTRL_BB_1_RESET_MASK | PMU_MISC_CTRL_BB_2_RESET_MASK |
               PMU_MISC_CTRL_BB_2_APB_RESET_MASK);
    value |= PMU_MISC_CTRL_BB_32K_SOFT_RSTN_MASK;
    OM_PMU->MISC_CTRL = value;
    DRV_DELAY_US(20);
}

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

static struct ob_stack_param ble_stack_param = {
    .max_connection = 1,
    .max_ext_adv_set = 1,
    .max_att_mtu = 247,
    .max_gatt_serv_num = OB_LE_HOST_MAX_GATT_SERV_NUM,
    .max_gatt_write_cache = 0,
    .smp_sc_support = false,
};

void od_restore_bd_addr(void)
{
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, g_bd_addr);
}

/* ==== 主循环 ==========================================================
 * OD_PM_SLEEP = 0（默认）：一直跑、不睡，最稳，空闲约 2–3 mA。
 * OD_PM_SLEEP = 1（`--pm 1`）：空闲进 retention sleep（~1.2 µA），靠 BLE 事件 /
 *   PMU 定时器唤醒，目标 ~20 µA。
 *
 * 深睡的两个关键点（§14.10 / §14.12 的教训）：
 * 1) BLE 栈在 ROM 里，用 rom_pm_sleep_prevent/allow 记自己的占用，状态位在
 *    0x20013F28；工程链接的 SDK pm.c 是另一份实现，看不到。所以直接读那两个字，
 *    栈一占用就只 WFI、绝不深睡（否则射频事件会丢，广播"静默"）。
 * 2) 面板状态机靠轮询推进：刷新期间给 10 ms 节拍，并持有 pm_sleep_prevent，
 *    否则高速时钟被切走会让 SPI 传输死等 FIFO。
 */
volatile uint32_t od_loops;          /* 调试：主循环圈数 */

#if OD_PM_SLEEP
enum {
    ROM_PM_STATE_ADDR = 0x20013F28,   /* ROM 协议栈的 pm_sleep_prevent 状态 */
    AWAKE_AFTER_BOOT_MS = 180000u,    /* 上电先清醒 3 min：留足刷机窗口（深睡出错也被这层保护） */
    PANEL_TICK_MS = 10u               /* 刷新期间唤醒节拍 */
};

static evt_timer_t idle_tick;
static bool tick_armed;
static bool sleep_locked;
static uint32_t awake_until;
volatile uint32_t od_deep_sleeps;    /* 调试：可深睡圈数 */
volatile uint32_t od_pm_wakes;       /* 调试：从 pm_power_manage() 返回的次数（≈ 每次唤醒 +1） */
volatile uint32_t pm_sleep_ticks;    /* 调试：累计在 pm_power_manage() 里睡掉的 32k tick */
volatile uint32_t pm_last_dt;        /* 调试：上一次睡了几个 tick */
volatile uint32_t pm_max_dt;         /* 调试：最长一次睡了几个 tick */
#if OD_PM_DIAG
volatile uint32_t pm_status_cnt[4];  /* 调试：pm_sleep_check() 结果直方图 ACTIVE/IDLE/SLEEP/DEEP */
/* 调试：分别调用三个 checker，记录各自返回值（0=ACTIVE 1=IDLE 2=SLEEP 3=DEEP） */
volatile uint32_t chk_pmu, chk_cal, chk_bb, chk_calls;
#endif

static void idle_tick_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
}

extern volatile uint8_t od_adv_running;   /* ble.c：栈是否在广播（调试/自愈用） */
#if OD_PM_DUTY
/* 占空比广播：睡 N 秒，醒来开广播 W 秒（手机在这段时间内可搜到/连接） */
enum { ADV_WINDOW_MS = 8000u, ADV_SLEEP_MS = 60000u };
static bool window_on;
static uint32_t window_until, next_window;
#endif
#if OD_PM_STOP_ADV
static bool adv_stopped;
#endif
static bool sleep_blocked;          /* 广播不健康时永久放弃深睡（本次上电） */
static uint32_t adv_check_at;
static unsigned adv_stalls;

static bool ble_allows_sleep(void)
{
    const volatile uint32_t *state = (const volatile uint32_t *)ROM_PM_STATE_ADDR;
    return state[0] == 0 && state[1] == 0;
}
#endif

int main(void)
{
    uint8_t address[6];

    drv_wdt_init(0);
    /* 代码是 XIP 跑在片内 SFlash 上的：不开 8 KB I-cache 的话每条指令都要从
     * SPI flash 取，既慢又一直在读 flash（耗电）。SDK 的 SystemInit 只在
     * CONFIG_XIP_FLASH_ALL 下才开，本工程没定义，所以这里显式打开。 */
    drv_icache_enable();
    board_init();
    /* The LED is red until BLE init succeeds; a reset that hangs before the
     * boot page shows no screen flash, so this makes the failure stage visible. */
    board_led_color(255, 0, 0);
    reset_ble_baseband();
    drv_pmu_32k_enable_in_deep_sleep(true);
    drv_rf_init();
    evt_init();
    evt_timer_init();
    if (!load_address(address)) {
        for (;;) __WFI();
    }
    memcpy(g_bd_addr, address, 6);
    if (omble_init(&ble_stack_param) != OB_ERROR_NO_ERR || !od_ble_init(address)) {
        for (;;) __WFI();
    }

    board_led_color(0, 0, 0);
    /* Sample before enabling BLE interrupts: a client that reconnects right
     * after reset must not draw the calendar while the first sample is still
     * missing (which would leave "--.--V" on screen until the next redraw). */
    od_batt_probe();
    __enable_irq();
#if OD_PM_SLEEP
    pm_sleep_enable(true);
    awake_until = board_now() + OD_TICKS(AWAKE_AFTER_BOOT_MS);
    adv_check_at = awake_until;          /* 清醒窗口结束后再检查广播健康度 */
#if OD_PM_DUTY
    window_on = true;
    window_until = awake_until;
    next_window = awake_until;
#endif
#endif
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
        od_batt_tick(now);
        cal_battery_tick(now);
        bool pending = od_ble_poll(now);
#if OD_PM_SLEEP
        bool busy = od_panel_busy() || pending;
        if (busy && !tick_armed) {
            evt_timer_set(&idle_tick, PANEL_TICK_MS, EVT_TIMER_REPEAT, idle_tick_cb, NULL);
            tick_armed = true;
        } else if (!busy && tick_armed) {
            evt_timer_del(&idle_tick);
            tick_armed = false;
        }

        /* 空闲 + 上电满 30 s + 广播没被反复停 + ROM 栈空闲 → 允许深睡 */
#if OD_PM_DUTY
        /* 占空比：窗口内保持广播，窗口外关掉广播去深睡 */
        if ((int32_t)(now - awake_until) >= 0) {
            if (window_on && (int32_t)(now - window_until) >= 0) {
                od_ble_suspend_adv();
                window_on = false;
                next_window = now + OD_TICKS(ADV_SLEEP_MS);
            } else if (!window_on && (int32_t)(now - next_window) >= 0) {
                od_ble_resume_adv(now);
                window_on = true;
                window_until = now + OD_TICKS(ADV_WINDOW_MS);
            }
        }
#endif
#if OD_PM_STOP_ADV
        /* 对照实验：清醒窗口结束后彻底停掉广播，看 CPU 还会不会被 32k 中断顶着转 */
        if (!adv_stopped && (int32_t)(now - awake_until) >= 0) {
            adv_stopped = true;
            ob_gap_adv_stop(0);
        }
#endif
        /* 广播自愈：醒着时如果发现根本没在广播，累计两次就永久不睡 */
        if (!busy && (int32_t)(now - adv_check_at) >= 0) {
            adv_check_at = now + OD_TICKS(3000);
            if (!od_adv_running) {
                if (++adv_stalls >= 2) sleep_blocked = true;
            } else {
                adv_stalls = 0;
            }
        }

        bool can_sleep = !busy && !sleep_blocked && (int32_t)(now - awake_until) >= 0 &&
#if OD_PM_DUTY
                         !window_on &&
#endif
                         ble_allows_sleep();
        if (can_sleep) {
            if (sleep_locked) { pm_sleep_allow(PM_ID_USER0); sleep_locked = false; }
            ++od_deep_sleeps;
        } else if (!sleep_locked) {
            pm_sleep_prevent(PM_ID_USER0);
            sleep_locked = true;
        }
        /* 锁放开时进 retention sleep；持锁时只 WFI 等中断 */
        {
#if OD_PM_DIAG
            /* 诊断版：自己调 pm_sleep_check() 看 SDK 判定的状态，
             * 再照它的结论睡（等价于 pm_power_manage 的内部流程）。 */
            pm_status_t st = pm_sleep_check();
            if ((unsigned)st < 4u) ++pm_status_cnt[st];
            uint32_t t0 = board_now();
            pm_sleep(st);
            uint32_t dt = board_now() - t0;
#else
            uint32_t t0 = board_now();
            pm_power_manage();
            uint32_t dt = board_now() - t0;
#endif
            pm_last_dt = dt;
            if (dt > pm_max_dt) pm_max_dt = dt;
            pm_sleep_ticks += dt;
        }
        ++od_pm_wakes;
#else
        (void)pending;
#endif
    }
}
