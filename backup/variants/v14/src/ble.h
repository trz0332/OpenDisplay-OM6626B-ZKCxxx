#ifndef OD_OM6626_BLE_H
#define OD_OM6626_BLE_H

#include "od_port.h"

bool od_ble_init(const uint8_t address[6]);
bool od_ble_poll(uint32_t now);

#endif
