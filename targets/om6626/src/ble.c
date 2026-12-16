#include <string.h>

#include "om_driver.h"

#include "board.h"
#include "cal_page.h"
#include "batt.h"
#include "ble.h"
#include "omble.h"
#include "opendisplay_protocol.h"

enum {
    NO_CONNECTION = 0xff,
    ATT_MIN_MTU = 23,
    ATT_MAX_MTU = 247,
    TX_SLOTS = OD_CONFIG_MAX_FRAMES + 3,
    VALUE_INDEX = 2
};

/* 广播间隔：固定 0.5 s，不随状态切换。
 *
 * 为什么不再做"2 分钟快广播 + 之后 5 s 慢广播"：2026-12-11 在空中实测，
 * 那次 stop/start 切间隔之后控制器就不再发包了（每隔 40 s 才漏一个包），
 * 而 0.5 s 固定广播可以一直正常。栈的 stop 是异步的，且 adv_params 指针
 * 在广播中改不得，与其和这套状态机较劲，不如固定一个间隔：
 * 每次广播事件约 2 ms 的射频/唤醒开销 → 平均约 20 µA，CR2032（220 mAh）
 * 仍是一年量级，换来的是"任何时候都搜得到"。
 * 单位 0.625 ms，800 x 0.625 = 0.5 s。 */
enum {
#ifndef OD_ADV_INTV_UNITS
#define OD_ADV_INTV_UNITS 800
#endif
    ADV_INTV = OD_ADV_INTV_UNITS,   /* 0.625 ms 单位；800 = 0.5 s */
    ADV_RESTART_DELAY_MS = 100u,
    CONN_IDLE_MS = 60000u,
    CONN_FORCE_MS = 5000u
};

static const uint8_t uuid[] = {OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8};
static const ob_gatt_item_t attributes[] = {
    {ob_att_char_def, OB_UUID_16BIT, OB_ATT_PROP_READ, 0, 0},
    {uuid, OB_UUID_16BIT, OB_ATT_PROP_WRITE | OB_ATT_PROP_WRITE_CMD | OB_ATT_PROP_NTF, 0, 0},
    {ob_att_cccd_def, OB_UUID_16BIT, OB_ATT_PROP_READ | OB_ATT_PROP_WRITE, 0, 0},
};
static const ob_gatt_serv_t service = {
    uuid, OB_UUID_16BIT, sizeof(attributes) / sizeof(attributes[0]), attributes
};

/* 设备名 = OD_BLE_NAME_PREFIX + 6 位地址。
 *   2.13"： "OD-21BNE4-" + 6 位  ->  OD-21BNE4-D5D040
 *   4.2" ： "OD-42BNE4-" + 6 位  ->  OD-42BNE4-D5D040
 *
 * 广播包（31 B 上限）= flags(3) + 完整名字(2+16) + 服务 UUID(4) = 25 B，
 * 名字放在**主广播**里：任何扫描器（含只做被动扫描的手机）都能直接看到型号，
 * 不依赖 scan response。
 * MSD（battery/status，18 B）挪到 scan response。 */
#define OD_NAME_CHARS ((int)(sizeof(OD_BLE_NAME_TEMPLATE) - 1))
static const char OD_BLE_NAME_TEMPLATE[] = OD_BLE_NAME_PREFIX "000000";
enum {
    ADV_NAME_LEN_OFF = 3,               /* flags 之后是 长度/类型 两个字节 */
    ADV_NAME_DATA_OFF = 5,
    ADV_UUID_OFF = 5 + OD_NAME_CHARS,
};
static uint8_t advertisement[3 + 2 + OD_NAME_CHARS + 4];
/* scan response 只有 MSD：长度(17) + 0xff + 16 字节 */
static uint8_t scan_response[18] = {17, 0xff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
enum {
    ADV_MSD_OFFSET = 2,                 /* scan_response: 长度/类型 之后 */
    OD_NAME_PREFIX_CHARS = OD_NAME_CHARS - 6,
};
/* flags 段固定在前三个字节，初始化时补齐 */
#define ADV_FLAGS_INIT  advertisement[0] = 2, advertisement[1] = 0x01, advertisement[2] = 0x06

static uint8_t local_address[6];
static ob_data_t adv_data = {advertisement, sizeof(advertisement)};
static ob_data_t scan_data = {scan_response, sizeof(scan_response)};
static ob_adv_param_t adv_params = {
    .own_addr_type = OB_ADV_ADDR_TYPE_RANDOM,
    .prim_phy = OB_ADV_PHY_1M, .secd_phy = OB_ADV_PHY_1M,
    .filter_policy = OB_ADV_FILTER_NONE, .prim_ch_map = OB_ADV_CH_ALL,
    .prim_intv_min = ADV_INTV, .prim_intv_max = ADV_INTV,
    .adv_properties = OB_ADV_PROP_LEGACY_IND,
    .local_addr = local_address,
};

static struct Notification {
    uint8_t len;
    uint8_t value[MAX_RESPONSE_DATA_SIZE];
} tx_queue[TX_SLOTS];
static unsigned tx_head;
static unsigned tx_count;
static bool tx_in_flight;
static bool disconnecting;
static uint16_t tx_id;
static uint32_t tx_progress;
static uint16_t first_handle;
static uint16_t att_mtu = ATT_MIN_MTU;
static uint8_t connection = NO_CONNECTION;
static bool advertise_pending;
static bool adv_suspended;                /* 占空比广播：暂停期间不自动开播 */
volatile uint8_t od_adv_err = 0xEE;
volatile uint8_t od_adv_tries = 0;
static uint32_t advertise_next;
static bool reboot_requested;
static uint32_t reboot_at;
static bool reboot_flag = true;
volatile uint16_t od_adv_intv = ADV_INTV;   /* 调试：当前广播间隔（0.625 ms 单位） */
volatile uint8_t od_adv_stops;       /* 调试：非预期停止次数 */
static uint8_t adv_stops;
volatile uint8_t od_adv_running;  /* 调试：栈当前是否在广播 */

/* 广播状态机。
 *
 * 踩过的坑：早期版本切间隔时"stop 之后 100 ms 直接 start"。栈里的 stop 是
 * 异步的，start 会返回成功、栈也报 STARTED，但控制器其实没在发——空中实测
 * 每 40 s 才漏一个包（正常 0.5 s 一个）。所以现在：
 *   - 间隔固定为 ADV_INTV，**只在 start 之前**写进 adv_params
 *     （栈持有 adv_params 指针，广播中改它属于未定义行为）；
 *   - 只有确认当前没在广播才允许 start，广播中再 start 一次没有意义；
 *   - start 返回成功但迟迟没有 STARTED 事件时，60 s 兜底重来一次
 *     （见 od_ble_poll 里的 watchdog）。 */
static bool adv_up;                       /* 收到 STARTED 且之后没有 STOPPED */
static uint32_t adv_state_at;             /* 最近一次 start/stop 的时刻（兜底用） */
static uint32_t conn_activity;            /* 连接上最后一次有数据活动/开始断开的时刻 */

/* adv_params 只在 start 之前写：栈持有这个指针，广播中改它属于未定义行为。 */
static bool adv_start_now(uint32_t now)
{
    struct MsdAdvertisement msd = od_msd();
    memcpy(scan_response + ADV_MSD_OFFSET, &msd, sizeof(msd));
    adv_params.prim_intv_min = ADV_INTV;
    adv_params.prim_intv_max = ADV_INTV;
    adv_state_at = now;
    int e = (int)ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data);
    od_adv_err = (uint8_t)e;
    ++od_adv_tries;
    if (e == 0) {
        advertise_pending = false;
        return true;
    }
    advertise_next = now + OD_TICKS(250u);
    return false;
}

static uint16_t att_capacity(void)
{
    return att_mtu - 3u;
}

#if OD_PM_SLEEP
extern volatile uint32_t od_pm_wakes;   /* 调试用：main.c 里的唤醒计数 */
#endif

struct MsdAdvertisement od_msd(void)
{
    /* 10 bits, 10 mV/LSB: low 8 bits here, bit 8 in status bit0. 0 = unknown. */
    uint16_t mv = od_batt_millivolts();
    uint16_t v10 = mv ? (uint16_t)((mv + 5u) / 10u) : 0u;
    struct MsdAdvertisement msd = {
        .company_id = OD_COMPANY_ID,
        .battery_voltage_low = (uint8_t)(v10 & 0xffu),
        .status = (uint8_t)((reboot_flag ? OD_MSD_STATUS_REBOOT_FLAG : 0) |
                            ((v10 & 0x100u) ? OD_MSD_STATUS_BATTERY_VOLTAGE_BIT8 : 0)),
    };
#if OD_PM_SLEEP
    /* 省电实验专用：dynamic[0..1] = 唤醒计数（小端），扫描即可读，
     * 用来判断"深睡后还在按时被 BLE 事件唤醒"还是"已经卡死"。 */
    uint32_t w = od_pm_wakes;
    msd.dynamic[0] = (uint8_t)(w & 0xff);
    msd.dynamic[1] = (uint8_t)((w >> 8) & 0xff);
#endif
    return msd;
}

bool od_notify(const uint8_t *data, size_t size)
{
    if (connection == NO_CONNECTION || disconnecting || tx_count == TX_SLOTS ||
        size > sizeof(tx_queue[0].value) || size > att_capacity()) return false;
    if (tx_count == 0) tx_progress = board_now();
    struct Notification *entry = &tx_queue[(tx_head + tx_count) % TX_SLOTS];
    memcpy(entry->value, data, size);
    entry->len = (uint8_t)size;
    ++tx_count;
    return true;
}

void od_reboot_request(void)
{
    if (reboot_requested) return;
    reboot_requested = true;
    /* Let the last reply / ATT write response leave the radio before the
     * CPU reset. */
    reboot_at = board_now() + OD_TICKS(300u);
}

static void clear_session(void)
{
    tx_head = 0;
    tx_count = 0;
    tx_in_flight = false;
    disconnecting = false;
    att_mtu = ATT_MIN_MTU;
    od_session_reset();
}

static void on_event(uint16_t event, const omble_evt_t *evt)
{
    switch (event) {
    case OB_GAP_EVT_CONNECTED:
        clear_session();
        connection = evt->gap.conn_idx;
        advertise_pending = false;
        conn_activity = board_now();
        od_batt_request(board_now());      /* refresh before the client reads MSD */
        break;
    case OB_GAP_EVT_DISCONNECTED:
        connection = NO_CONNECTION;
        clear_session();
        adv_up = false;                   /* 连接会停掉广播，栈不会再给 STARTED */
        advertise_next = board_now();
        advertise_pending = true;
        conn_activity = board_now();
        break;
    case OB_GAP_EVT_ADV_STATE_CHANGED: {
        uint8_t state = evt->gap.adv_state_changed.state;
        if (state == OB_GAP_ADV_ST_STARTED) {
            od_adv_running = 1;
            adv_up = true;
            break;
        }
        od_adv_running = 0;
        adv_up = false;
        adv_state_at = board_now();
        /* 广播一旦被停（超时/意外），只要没连着就马上安排重开 */
        if (connection == NO_CONNECTION) {
            advertise_pending = true;
            advertise_next = board_now() + OD_TICKS(ADV_RESTART_DELAY_MS);
        }
        if (state != OB_GAP_ADV_ST_STOPPED_BY_USER && state != OB_GAP_ADV_ST_STOPPED_BY_CONNECTED) {
            if (adv_stops < 200) ++adv_stops;
            od_adv_stops = adv_stops;
            /* 反复被意外停掉：多半是深睡把射频事件弄丢了，先放弃深睡保证能被搜到 */
        }
        break;
    }
    case OB_GATT_EVT_MTU_EXCHANGED:
        if (evt->gatt.conn_idx == connection) {
            uint16_t mtu = evt->gatt.mtu_exchanged.mtu;
            if (mtu >= ATT_MIN_MTU && mtu <= ATT_MAX_MTU) att_mtu = mtu;
        }
        break;
    case OB_GATT_EVT_TX_COMPLETE:
        if (evt->gatt.conn_idx == connection && tx_in_flight &&
            evt->gatt.tx_complete.id == tx_id) {
            tx_in_flight = false;
            const struct Notification *sent = &tx_queue[tx_head];
            if (sent->value[0] == RESP_ACK && sent->value[1] == RESP_CONFIG_READ)
                reboot_flag = false;
            tx_head = (tx_head + 1) % TX_SLOTS;
            --tx_count;
            tx_progress = board_now();
            conn_activity = board_now();
        }
        break;
    case OB_GATTS_EVT_WRITE_REQ:
        if (evt->gatt.conn_idx == connection && !disconnecting && !reboot_requested &&
            evt->gatt.write_req.att_hdl == first_handle + VALUE_INDEX &&
            tx_count <= TX_SLOTS - OD_CONFIG_MAX_FRAMES) {
            conn_activity = board_now();
            od_receive(evt->gatt.write_req.data, evt->gatt.write_req.len,
                       att_capacity(), board_now());
        }
        break;
    }
}

bool od_ble_init(const uint8_t address[6])
{
    memcpy(local_address, address, sizeof(local_address));
    static const char hex[] = "0123456789ABCDEF";
    /* 主广播：flags + 完整名字(类型 0x09) + 服务 UUID */
    ADV_FLAGS_INIT;
    advertisement[ADV_NAME_LEN_OFF] = (uint8_t)(OD_NAME_CHARS + 1);
    advertisement[ADV_NAME_LEN_OFF + 1] = 0x09;
    memcpy(advertisement + ADV_NAME_DATA_OFF, OD_BLE_NAME_TEMPLATE, (size_t)OD_NAME_CHARS);
    advertisement[ADV_UUID_OFF + 0] = 3;
    advertisement[ADV_UUID_OFF + 1] = 0x03;
    advertisement[ADV_UUID_OFF + 2] = (uint8_t)(OD_COMPANY_ID & 0xff);
    advertisement[ADV_UUID_OFF + 3] = (uint8_t)(OD_COMPANY_ID >> 8);
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        advertisement[ADV_NAME_DATA_OFF + OD_NAME_PREFIX_CHARS + i * 2] = (uint8_t)hex[byte >> 4];
        advertisement[ADV_NAME_DATA_OFF + OD_NAME_PREFIX_CHARS + i * 2 + 1] = (uint8_t)hex[byte & 15];
    }
    if (ob_gatts_add_service(&service, &first_handle) != OB_ERROR_NO_ERR ||
        ob_event_callback_reg(on_event) != OB_ERROR_NO_ERR) return false;
    advertise_next = board_now();
    advertise_pending = true;
    return true;
}

const uint8_t *od_ble_local_address(void)
{
    return local_address;
}

void od_ble_suspend_adv(void)
{
    adv_suspended = true;
    advertise_pending = false;
    if (adv_up) { ob_gap_adv_stop(0); adv_up = false; }
    od_adv_running = 0;
}

void od_ble_resume_adv(uint32_t now)
{
    adv_suspended = false;
    advertise_next = now;
    advertise_pending = true;
}

bool od_ble_poll(uint32_t now)
{
    /* Delay briefly so the last OTA END ACK / ATT write response can leave
     * the radio, then reset the CPU.  Do NOT touch the live BLE baseband here:
     * the BLE stack is still running with interrupts enabled, and resetting
     * the always-on baseband from this context can hard-fault the CPU before
     * the reset executes.  The new app resets the baseband at startup before
     * omble_init() instead. */
    if (reboot_requested && (int32_t)(now - reboot_at) >= 0)
        drv_pmu_force_reboot();

    /* 兜底（必须有）：控制器偶尔会进入"栈认为在广播、空中没有包"的静默状态。
     * 60 s 没进展就再发一次 start；实测能把广播救回来（每 60 s 最多一次）。 */
    if (connection == NO_CONNECTION && !adv_up && !advertise_pending && !adv_suspended &&
        (int32_t)(now - adv_state_at) >= (int32_t)OD_TICKS(60000u)) {
        advertise_pending = true;
        advertise_next = now;
    }

    if (advertise_pending && !adv_up && !adv_suspended && (int32_t)(now - advertise_next) >= 0) {
        if (connection == NO_CONNECTION) adv_start_now(now);
        else advertise_pending = false;
    }

    /* Connection watchdog.  The controller occasionally drops the link
     * without delivering OB_GAP_EVT_DISCONNECTED; then the app keeps
     * connection != NO_CONNECTION forever and never advertises again.
     * After 60 s with no traffic, ask for a disconnect; if the stack still
     * does not report one within 5 s, clear the local session and advertise
     * again. */
    if (connection != NO_CONNECTION) {
        if (!disconnecting &&
            (int32_t)(now - conn_activity) >= (int32_t)OD_TICKS(CONN_IDLE_MS)) {
            disconnecting = ob_gap_disconnect(connection, 0x13) == OB_ERROR_NO_ERR;
            conn_activity = now;
        }
        if (disconnecting &&
            (int32_t)(now - conn_activity) >= (int32_t)OD_TICKS(CONN_FORCE_MS)) {
            connection = NO_CONNECTION;
            clear_session();
            adv_up = false;
            advertise_pending = true;
            advertise_next = now;
            conn_activity = now;
            return advertise_pending;
        }
    }

    if (tx_count == 0 || disconnecting) return advertise_pending;
    /* Panel polling can queue a notification after the loop sampled now. */
    if ((int32_t)(now - tx_progress) >= (int32_t)OD_TICKS(3000u)) {
        disconnecting = ob_gap_disconnect(connection, 0x13) == OB_ERROR_NO_ERR;
        conn_activity = now;
        return !disconnecting;
    }
    if (!tx_in_flight) {
        const struct Notification *entry = &tx_queue[tx_head];
        ob_gatts_hvx_t hvx = {
            .type = OB_HANDLE_VALUE_NTF, .att_hdl = first_handle + VALUE_INDEX,
            .data = entry->value, .len = entry->len, .id = ++tx_id,
        };
        tx_in_flight = ob_gatts_send_hvx(connection, &hvx) == OB_ERROR_NO_ERR;
    }
    return true;
}

