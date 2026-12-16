#include <string.h>

#include "om_driver.h"

#include "batt.h"
#include "board.h"
#include "cal_page.h"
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

/* 广播间隔自适应：断开后先 0.5 s 快广播 2 分钟（方便 App/HA 立刻发现），
 * 之后降到 5 s 省电；重新连接后再断开会重新给 2 分钟快广播窗口。
 * 单位 0.625 ms。 */
enum {
    ADV_FAST_INTV = 800,             /* 0.5 s */
    ADV_SLOW_INTV = 8000,            /* 5 s */
    ADV_FAST_WINDOW_MS = 120000u     /* 120 s */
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

/* 原版布局：广播包 = flags + MSD + 服务 UUID；名字放 scan response */
static uint8_t advertisement[] = {
    2, 0x01, 0x06,
    17, 0xff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,   /* MSD，运行期填充 */
    3, 0x03, OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8,
};
static uint8_t scan_response[] = {9, 0x09, 'O', 'D', '0', '0', '0', '0', '0', '0'};

static uint8_t local_address[6];
static ob_data_t adv_data = {advertisement, sizeof(advertisement)};
static ob_data_t scan_data = {scan_response, sizeof(scan_response)};
static ob_adv_param_t adv_params = {
    .own_addr_type = OB_ADV_ADDR_TYPE_RANDOM,
    .prim_phy = OB_ADV_PHY_1M, .secd_phy = OB_ADV_PHY_1M,
    .filter_policy = OB_ADV_FILTER_NONE, .prim_ch_map = OB_ADV_CH_ALL,
    .prim_intv_min = ADV_FAST_INTV, .prim_intv_max = ADV_FAST_INTV,   /* 800 x 0.625ms = 0.5 s */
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
volatile uint8_t od_adv_err = 0xEE;
volatile uint8_t od_adv_tries = 0;
static uint32_t advertise_next;
static bool reboot_requested;
static bool reboot_flag = true;
static uint32_t fast_adv_until;      /* 0 = 快广播窗口已用完 */
volatile uint16_t od_adv_intv;       /* 调试：当前广播间隔（0.625 ms 单位） */
volatile uint8_t od_sleep_block;     /* 1 = 广播反复被停，先别深睡 */
volatile uint8_t od_adv_stops;       /* 调试：非预期停止次数 */
static uint8_t adv_stops;
volatile uint8_t od_adv_running;  /* 调试：栈当前是否在广播 */

/* 切换广播间隔：停掉当前广播，下一轮用新参数重开。 */
static void adv_use_interval(uint16_t intv)
{
    adv_params.prim_intv_min = intv;
    adv_params.prim_intv_max = intv;
    od_adv_intv = intv;
}

static uint16_t att_capacity(void)
{
    return att_mtu - 3u;
}

struct MsdAdvertisement od_msd(void)
{
    /* Battery voltage: 10 bits in units of 10 mV, low 8 bits in
     * battery_voltage_low and bit 8 in status bit0 (OD_MSD_STATUS_BATTERY_
     * VOLTAGE_BIT8).  0 = unknown, which is also what the field reads as while
     * the battery has not been sampled yet. */
    uint16_t mv = od_batt_millivolts();
    uint16_t v10 = mv ? (uint16_t)((mv + 5u) / 10u) : 0u;

    return (struct MsdAdvertisement){
        .company_id = OD_COMPANY_ID,
        .battery_voltage_low = (uint8_t)(v10 & 0xffu),
        .status = (uint8_t)((reboot_flag ? OD_MSD_STATUS_REBOOT_FLAG : 0) |
                            ((v10 & 0x100u) ? OD_MSD_STATUS_BATTERY_VOLTAGE_BIT8 : 0)),
    };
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
    reboot_requested = true;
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
        fast_adv_until = 0;
        od_batt_request(board_now());      /* a client is about to read the battery */
        break;
    case OB_GAP_EVT_DISCONNECTED:
        connection = NO_CONNECTION;
        clear_session();
        adv_use_interval(ADV_FAST_INTV);                 /* 重新给 2 分钟快广播 */
        fast_adv_until = board_now() + OD_TICKS(ADV_FAST_WINDOW_MS);
        advertise_next = board_now();
        advertise_pending = true;
        break;
    case OB_GAP_EVT_ADV_STATE_CHANGED: {
        uint8_t state = evt->gap.adv_state_changed.state;
        if (state == OB_GAP_ADV_ST_STARTED) {
            od_adv_running = 1;
            break;
        }
        od_adv_running = 0;
        /* 广播一旦被停（超时/意外/我们切间隔），只要没连着就马上安排重开 */
        if (connection == NO_CONNECTION) {
            advertise_pending = true;
            advertise_next = board_now() + OD_TICKS(100);
        }
        if (state != OB_GAP_ADV_ST_STOPPED_BY_USER && state != OB_GAP_ADV_ST_STOPPED_BY_CONNECTED) {
            if (adv_stops < 200) ++adv_stops;
            od_adv_stops = adv_stops;
            /* 反复被意外停掉：多半是深睡把射频事件弄丢了，先放弃深睡保证能被搜到 */
            if (adv_stops >= 3) od_sleep_block = 1;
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
        }
        break;
    case OB_GATTS_EVT_WRITE_REQ:
        if (evt->gatt.conn_idx == connection && !disconnecting && !reboot_requested &&
            evt->gatt.write_req.att_hdl == first_handle + VALUE_INDEX &&
            tx_count <= TX_SLOTS - OD_CONFIG_MAX_FRAMES) {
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
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        scan_response[4 + i * 2] = (uint8_t)hex[byte >> 4];
        scan_response[5 + i * 2] = (uint8_t)hex[byte & 15];
    }
    if (ob_gatts_add_service(&service, &first_handle) != OB_ERROR_NO_ERR ||
        ob_event_callback_reg(on_event) != OB_ERROR_NO_ERR) return false;
    adv_use_interval(ADV_FAST_INTV);
    fast_adv_until = board_now() + OD_TICKS(ADV_FAST_WINDOW_MS);
    advertise_next = board_now();
    advertise_pending = true;
    return true;
}

bool od_ble_poll(uint32_t now)
{
    if (reboot_requested && tx_count == 0) NVIC_SystemReset();

    /* 2 分钟快广播窗口用完 → 降到 5 s（断开状态下要重启广播生效）。
     * 注意不能 stop 之后立刻 start：栈里 stop 是异步的，紧跟着 start 会失败。 */
    if (fast_adv_until && (int32_t)(now - fast_adv_until) >= 0) {
        fast_adv_until = 0;
        adv_use_interval(ADV_SLOW_INTV);
        if (connection == NO_CONNECTION) {
            (void)ob_gap_adv_stop(0);
            advertise_pending = true;
            advertise_next = now + OD_TICKS(100);
        }
    }

    if (advertise_pending && (int32_t)(now - advertise_next) >= 0) {
        struct MsdAdvertisement msd = od_msd();
        memcpy(advertisement + 5, &msd, sizeof(msd));
        { int _e = (int)ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data);
          od_adv_err = (uint8_t)_e; od_adv_tries++;
          if (_e == OB_ERROR_NO_ERR) {
            advertise_pending = false;
        } else {
            advertise_next = now + OD_TICKS(250u);
        } }
    }

    if (tx_count == 0 || disconnecting) return advertise_pending;
    /* Panel polling can queue a notification after the loop sampled now. */
    if ((int32_t)(now - tx_progress) >= (int32_t)OD_TICKS(3000u)) {
        disconnecting = ob_gap_disconnect(connection, 0x13) == OB_ERROR_NO_ERR;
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


