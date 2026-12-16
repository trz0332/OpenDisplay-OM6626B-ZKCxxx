#ifndef CAL_PAGE_H
#define CAL_PAGE_H

#include <stdbool.h>
#include <stdint.h>

/* Page mode: 0 = image, 1 = calendar, 2 = ruler, 3 = home/boot page. */
void cal_set_mode(uint8_t mode, uint32_t now);
bool cal_is_calendar(void);
void cal_set_time(const uint8_t *cts10, uint32_t now);
bool cal_has_time(void);
uint32_t cal_epoch(uint32_t now);
/* An uploaded frame is on its way to the panel: from now on the device shows
 * the picture page, so the midnight calendar redraw must stay off.  State only
 * (no repaint) - the upload path already started the refresh. */
void cal_note_image_page(void);
/* Redraw the calendar if the displayed day changed (midnight rollover). */
void cal_tick(uint32_t now);
/* Redraw when the first valid battery reading arrives or it changes enough. */
void cal_battery_tick(uint32_t now);
/* Force a calendar redraw. */
void cal_render(uint32_t now);

#endif
