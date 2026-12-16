#ifndef OD_OM6626_BATT_H
#define OD_OM6626_BATT_H

#include <stdint.h>

/* Battery / VCC sensing on Pin30 (GPIO12 = ADC06).
 *
 * od_batt_probe() runs once after board_init(); od_batt_tick() is called from the
 * main loop and resamples on its own schedule, and only while the panel is idle
 * so a refresh does not drag the reading down.
 *
 * The SWD-readable globals below are the diagnostic interface:
 *   od_batt_mv     calibrated millivolts, 0 = unknown
 *   od_batt_code   raw GPADC code the value came from
 *   od_batt_alt    raw code of the internal VBAT channel (0 = not sampled)
 *   od_batt_flags  BATT_FLAG_* bits
 *   od_batt_count  how many samples have run
 */
enum {
    BATT_FLAG_PRIMARY_OK = 1u << 0,  /* GPIO12 code inside the valid window */
    BATT_FLAG_ALT_OK     = 1u << 1,  /* internal VBAT code inside the window */
    BATT_FLAG_ALT_USED   = 1u << 2,  /* the reported value came from the VBAT channel */
    BATT_FLAG_CROSSCHECK = 1u << 3,  /* this sample also read the VBAT channel */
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

uint16_t od_batt_millivolts(void);   /* calibrated millivolts, 0 = unknown */

#endif
