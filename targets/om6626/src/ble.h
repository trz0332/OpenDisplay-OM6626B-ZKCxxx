#ifndef OD_OM6626_BLE_H
#define OD_OM6626_BLE_H

#include "od_port.h"

bool od_ble_init(const uint8_t address[6]);
bool od_ble_poll(uint32_t now);

/* 占空比广播：暂停 / 恢复（暂停期间不会自动开播） */
void od_ble_suspend_adv(void);
void od_ble_resume_adv(uint32_t now);

/* 广播反复被停（多半是深睡把射频事件弄丢）时置 1：主循环据此放弃深睡，
 * 宁可费电也要保证能被搜到。 */
extern volatile uint8_t od_sleep_block;
/* 调试：非预期的广播停止次数 */
extern volatile uint8_t od_adv_stops;

#endif
