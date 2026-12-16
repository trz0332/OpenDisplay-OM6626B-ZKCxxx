#ifndef OD_OM6626_BATT_H
#define OD_OM6626_BATT_H

#include <stdint.h>

/* Battery / VCC sensing through the chip's internal ADC_CH_VBAT channel,
 * following the original vendor firmware (0x418CFC).
 *
 * od_batt_probe() runs once after board_init(); od_batt_tick() is called from the
 * main loop and resamples on its own schedule, and only while the panel is idle
 * so a refresh does not drag the reading down.
 *
 * The SWD-readable globals below are the diagnostic interface:
 *   od_batt_mv     millivolts returned by drv_adc_read(), 0 = unknown
 *   od_batt_code   last raw GPADC VBAT (CH_1) code (diagnostic)
 *   od_batt_alt    kept for old debug tools; always 0 on the VBAT-only path
 *   od_batt_flags  BATT_FLAG_* bits
 *   od_batt_count  how many samples have run
 */
enum {
    BATT_FLAG_PRIMARY_OK = 1u << 0,  /* VBAT reading is inside the valid window */
    BATT_FLAG_DEFERRED   = 1u << 4,  /* last tick skipped: panel was busy */
};

extern volatile int32_t  od_batt_mv;
extern volatile int32_t  od_batt_code;
extern volatile int32_t  od_batt_alt;
extern volatile uint32_t od_batt_flags;
extern volatile uint32_t od_batt_count;

void od_batt_probe(void);
void od_batt_tick(uint32_t now);
/* Ask for a fresh sample soon (used when a client connects, so the value it
 * reads is current even though the periodic resample is slow). */
void od_batt_request(uint32_t now);

uint16_t od_batt_millivolts(void);   /* millivolts, 0 = unknown */

#endif
