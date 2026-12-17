/* Battery / VCC voltage sensing for the ZKC21B-NAE4 (OM6626B).
 *
 * This follows the original vendor firmware (0x418CFC):
 *   - ADC_CH_VBAT, single-ended
 *   - gain 1/3, which selects the chip's internal reference
 *   - sum_num = 2
 *   - sampling_cycles = 128
 *   - drv_adc_read(ADC_CH_VBAT, buf, 16), average the last 8 values
 *
 * The original also loads its ADC calibration from the factory CPFT block
 * (the vendor's startup passes the CPFT ADC fields to
 * drv_adc_control(ADC_CONTROL_SET_PARAM, ...)).  Without that calibration the
 * VBAT path's internal calibration is wrong and drv_adc_read() returns no
 * usable data.  The pointer values below are the CPFT ADC fields used by the
 * vendor firmware on this board:
 *   flash      0x403024 (18-byte per-gain calibration)
 *   flash_ex   0x403036 (gain_error_vbat)
 *   flash_ex_2 0x403038 (VBAT VBG trim)
 *   flash_ex_3 0x40303C (VBAT VBG trim + temperature)
 *
 * DAIF.PD_CFG0.CALI_EN_VBAT (bit 21) selects the internal-reference path.
 * V20 measured its reset value as 1 and cleared it for VBAT sampling; with
 * bit21=1 the same channel reads a fixed internal reference instead of the
 * battery.  Keep it clear; otherwise the reading is not battery voltage.
 *
 * Values returned by drv_adc_read() for ADC_CH_VBAT are already in millivolts.
 * The original firmware compares the sum of the last eight readings against
 * the thresholds 24007 / 23544 / 22472 / 21608 / 20488 (battery percentage);
 * for the voltage display we use their average directly.
 */

#include "om.h"
#include "om_driver.h"
#include "drv_adc.h"

#include "board.h"
#include "od_port.h"
#include "batt.h"

#define BATT_CH              ADC_CH_VBAT
#define BATT_READ_COUNT      16u
#define BATT_AVG_FIRST       8u

#define BATT_MV_MIN          1700
#define BATT_MV_MAX          3600

#define BATT_PERIOD_MS       300000u         /* resample interval: 5 min */
#define BATT_REQUEST_DELAY_MS 2000u          /* settle a fresh link before sampling */

/* Board-level VBAT gain trim.  With the previous 1095 permille trim the
 * bench readings were high by about 3%:
 *   2.50 -> 2.57, 2.10 -> 2.16, 2.30 -> 2.37,
 *   2.70 -> 2.78, 3.00 -> 3.09 V.
 * Scaling displayed/actual through the origin gives 0.971435, so
 * 1095 * 0.971435 = 1063.7; 1064 maps the five points back to 2.50,
 * 2.10, 2.30, 2.70 and 3.00 V within display resolution.
 * Set to 1000 to use the unmodified factory calibration. */
#define BATT_GAIN_TRIM_PM     1064u

volatile int32_t  od_batt_mv;
volatile int32_t  od_batt_code;
volatile int32_t  od_batt_alt;
volatile uint32_t od_batt_flags;
volatile uint32_t od_batt_count;

static uint32_t next_sample;

static volatile uint32_t *const gpadc = (volatile uint32_t *)OM_GPADC_BASE;

/* Load the ADC calibration blobs exactly where the original firmware's CPFT
 * parser puts them.  This supplies gain_error_vbat and the VBAT trim data. */
static void batt_load_cpft_adc(void)
{
    static const drv_adc_cpft_calib_t calib = {
        .efuse = 0,
        .flash = (const drv_adc_flash_calib_t *)0x403024u,
        .flash_ex = (const drv_adc_flash_calib_ex_t *)0x403036u,
        .flash_ex_2 = (const drv_adc_flash_calib_ex_2_t *)0x403038u,
        .flash_ex_3 = (const drv_adc_flash_calib_ex_3_t *)0x40303Cu,
    };
    drv_adc_control(ADC_CONTROL_SET_PARAM, (void *)&calib);
}

/* One sampling burst, exactly in the order used by the original firmware. */
static void batt_sample(void)
{
    drv_adc_config_t cfg = {
        .channel = BATT_CH,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_3,
        .sampling_cycles = ADC_SAMPLING_CYCLES_128,
        .sum_num = ADC_SUM_NUM_2,
    };
    int16_t samples[BATT_READ_COUNT];
    int32_t sum = 0;
    int32_t mv = 0;
    uint32_t flags = 0;

    drv_adc_init(&cfg);
    if (drv_adc_read(BATT_CH, samples, BATT_READ_COUNT) == OM_ERROR_OK) {
        for (uint32_t i = BATT_AVG_FIRST; i < BATT_READ_COUNT; ++i) {
            sum += samples[i];
        }
        mv = sum / (int32_t)(BATT_READ_COUNT - BATT_AVG_FIRST);
        mv = (mv * (int32_t)BATT_GAIN_TRIM_PM + 500) / 1000;
    }
    drv_adc_control(ADC_CONTROL_DISABLE_CLOCK, NULL);

    if (mv < BATT_MV_MIN || mv > BATT_MV_MAX) flags = 0;
    else flags |= BATT_FLAG_PRIMARY_OK;

    od_batt_mv = mv;
    od_batt_code = (int32_t)(gpadc[0x24 / 4] & 0xFFFFu);
    od_batt_alt = 0;
    od_batt_flags = flags;
    ++od_batt_count;
}

void od_batt_probe(void)
{
    /* bit21 selects the internal reference; clear it so the VBAT input is the
     * battery rail.  V20 measured the reset value as 1. */
    *(volatile uint32_t *)0x400A0000u &= ~(1u << 21);

    batt_load_cpft_adc();
    batt_sample();
    next_sample = board_now() + OD_TICKS(BATT_PERIOD_MS);
}

void od_batt_tick(uint32_t now)
{
    if ((int32_t)(now - next_sample) < 0) return;

    /* A panel refresh pulls VCC down; sample between refreshes instead. */
    if (od_panel_busy()) {
        od_batt_flags |= BATT_FLAG_DEFERRED;
        next_sample = now + OD_TICKS(1000u);
        return;
    }

    next_sample = now + OD_TICKS(BATT_PERIOD_MS);
    batt_sample();
}

void od_batt_request(uint32_t now)
{
    /* Bring the next sample forward instead of sampling inside the connection
     * event: the radio is still settling there, and 2 s later is soon enough
     * for whatever the client is about to ask. */
    next_sample = now + OD_TICKS(BATT_REQUEST_DELAY_MS);
}

uint16_t od_batt_millivolts(void)
{
    int32_t mv = od_batt_mv;
    return (uint16_t)(mv > 0 ? mv : 0);
}
