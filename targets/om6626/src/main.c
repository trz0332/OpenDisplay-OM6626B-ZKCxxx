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

#include "ble.h"
#include "board.h"

/* Three erased sectors in the V1.3 dump, separate from factory NVDS at 0xfc000. */
#define PORT_NVDS_OFFSET 0x000f0000u

static bool load_address(uint8_t address[6])
{
    if (nvds_init(PORT_NVDS_OFFSET) != NVDS_OK) return false;

    nvds_tag_len_t len = 6;
    if (nvds_get(NVDS_TAG_BD_ADDRESS, &len, address) == NVDS_OK &&
        len == 6 && (address[5] & 0xc0u) == 0xc0u) return true;

    /* Random static BLE identity, stable after reboot and unique per tag. */
    uint32_t first = drv_rng_get();
    uint32_t second = drv_rng_get();
    memcpy(address, &first, 4);
    address[4] = (uint8_t)second;
    address[5] = (uint8_t)((second >> 8) & 0x3fu) | 0xc0u;
    return nvds_put(NVDS_TAG_BD_ADDRESS, 6, address) == NVDS_OK;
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
    board_init();
    drv_rf_init();
    evt_init();
    evt_timer_init();
    if (!load_address(address) || omble_init(&stack) != OB_ERROR_NO_ERR ||
        !od_ble_init(address)) {
        for (;;) __WFI();
    }

    __enable_irq();
    od_show_boot_banner(address, board_now());
    while (1) {
        evt_schedule();
        uint32_t now = board_now();
        od_panel_poll(now);
        bool pending = od_ble_poll(now);
        if (!pending && !od_panel_busy()) {
            OM_CRITICAL_BEGIN();
            if (evt_get_all() == 0) pm_power_manage();
            OM_CRITICAL_END();
        }
    }
}
