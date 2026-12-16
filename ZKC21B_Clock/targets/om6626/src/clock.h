#ifndef ZKC21B_CLOCK_H
#define ZKC21B_CLOCK_H

#include <stdbool.h>
#include <stdint.h>

/* Called once after board_init()/omble_init(). */
void clock_init(void);

/* Called from the main loop; refreshes the panel at most once per minute. */
void clock_poll(uint32_t now);

/* Current Time Service (0x2A2B) write: 10-byte BLE CTS structure. */
void clock_set_time(const uint8_t *data, uint16_t len);

/* ble.c hooks. */
void od_session_reset(void);

/* Implemented in ble.c: true while a central is connected. */
bool od_ble_connected(void);

#endif
