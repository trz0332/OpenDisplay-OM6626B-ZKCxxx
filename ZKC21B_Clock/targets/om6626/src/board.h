#ifndef OD_OM6626_BOARD_H
#define OD_OM6626_BOARD_H

#include "od_port.h"

bool board_led_color(uint8_t red, uint8_t green, uint8_t blue);
bool board_led_delay(uint16_t delay_ms);
void board_led_cancel(void);

void board_init(void);
uint32_t board_now(void);
bool board_epd_power_on(void);
void board_epd_power_off(void);
void board_epd_reset(bool high);
bool board_epd_ready(void);
bool board_epd_send(bool data, const uint8_t *bytes, uint16_t length);

#if OD_ENABLE_I2C
enum BoardI2cPhase {
    BOARD_I2C_NONE, BOARD_I2C_NOT_READY, BOARD_I2C_ARGUMENT,
    BOARD_I2C_DEBUG, BOARD_I2C_PINMUX, BOARD_I2C_TX, BOARD_I2C_TX_STOP,
    BOARD_I2C_RX, BOARD_I2C_RX_STOP, BOARD_I2C_DONE,
};

struct BoardI2cTrace {
    uint8_t phase, pins, status, control;
    uint16_t interrupts, abort;
};

struct BoardI2cTrace board_i2c_trace(void);
bool board_i2c_read(uint8_t address, const uint8_t *prefix, uint16_t prefix_len,
                    uint8_t *data, uint16_t length);
bool board_i2c_write(uint8_t address, const uint8_t *data, uint16_t length);
void board_i2c_eeprom_delay(void);
#endif

#endif
