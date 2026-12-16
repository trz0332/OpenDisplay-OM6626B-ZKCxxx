#ifndef CAL_PAGE_H
#define CAL_PAGE_H

#include <stdbool.h>
#include <stdint.h>

/* mode 0 = image upload page, 1 = calendar page */
void cal_set_mode(uint8_t mode, uint32_t now);
bool cal_is_calendar(void);
void cal_set_time(const uint8_t *cts10, uint32_t now);
bool cal_has_time(void);
uint32_t cal_epoch(uint32_t now);
uint16_t cal_battery_mv(void);
/* Redraw the calendar if the displayed day changed (midnight rollover). */
void cal_tick(uint32_t now);
/* Force a calendar redraw. */
void cal_render(uint32_t now);

#endif
