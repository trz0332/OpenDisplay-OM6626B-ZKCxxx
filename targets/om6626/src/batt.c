/* Battery / VCC voltage sensing for the ZKC21B-NAE4 (OM6626B).
 *
 * Hardware, measured on this board with a multimeter (2026-12-10):
 *   Pin30 = GPIO12 = ADC06 is wired straight to VCC, with a single decoupling
 *   capacitor to ground and no external divider.  The GPADC channel on pad12 is
 *   therefore the sense node; the chip's internal VBAT channel sees the same
 *   node and is used here as a cross-check.
 *
 * Bench calibration differs between the two boards:
 *   - i2c1 (NFC, target C7F607): 3.00 V == code 13224.  Re-checked 2026-12-16
 *     at 3.30 V -> raw ~14584, which fits this slope (~3.31 V).
 *   - i2c0: V20 bench anchor 3.292 V == code 12632 (2026-12-11).
 * Using the i2c0 anchor on the i2c1 board made a 3.3 V supply read 3.8 V and
 * fall outside the old 14000-code window, which showed as "--.--V".  The
 * calibration is therefore per variant, and the code window covers both.
 *
 * Four reasons the earlier readings were wrong, all avoided here:
 *   1. sampling straight after power-up -- the analog block and its reference
 *      need ~100 ms, so the first conversions read low.  Every sample here waits
 *      for the settle time and throws the first four conversions away.
 *   2. hand-fitted coefficients that only held near 3.3 V -- replaced by the one
 *      bench-calibrated slope above.
 *   3. drv_adc_read()'s own mV conversion (raw*1000/2048) is off by ~2.2x, so we
 *      read the raw code from the channel register and convert it ourselves.
 *   4. DAIF.PD_CFG0 bit21 (CALI_EN_VBAT) resets to 1, which switches the input to
 *      the internal reference and yields a voltage-independent code.  It is
 *      cleared before every sample.
 *
 * The ADC analog block is powered down between samples: a sample costs ~100 ms
 * of settling plus a dozen conversions, so it runs every 5 minutes rather than
 * continuously (at 60 s that would burn ~60 mAh a year out of the CR2032).
 * Connecting a client pulls the next sample forward by 2 s, so a read over BLE
 * is always current.
 */

#include "om.h"
#include "om_driver.h"
#include "drv_adc.h"

#include "board.h"
#include "od_port.h"
#include "batt.h"

#define BATT_PAD            12
#define BATT_CH             ADC_CH_GPIO12   /* channel bit 1 << 9 */
#define BATT_CH_INDEX       9
#define BATT_ALT_CH         ADC_CH_VBAT     /* channel bit 1 << 1 */
#define BATT_ALT_INDEX      1

/* Raw code window that can plausibly be this board's VCC while it is running.
 * Anything else is a mis-sampled channel and is reported as unknown rather
 * than as a voltage. */
#define BATT_CODE_MIN       6500u
#define BATT_CODE_MAX       16500u
#define BATT_MV_MIN         1700
#define BATT_MV_MAX         3600

/* Per-variant anchors (see the note above). */
#if OD_ENABLE_I2C
#define BATT_CAL_CODE       13224u          /* i2c1 target */
#define BATT_CAL_MV         3000u
#else
#define BATT_CAL_CODE       12632u          /* i2c0 V20 */
#define BATT_CAL_MV         3292u
#endif
#define BATT_TRIM_PM        1000u           /* per-mille single-point trim */

#define BATT_DISCARD        4               /* first conversions after power-up */
#define BATT_SAMPLES        8               /* conversions entering the median */
#define BATT_SETTLE_MS      100u            /* analog block / reference settling */
#define BATT_PERIOD_MS      300000u         /* resample interval: 5 min, see below */
#define BATT_CROSSCHECK_EVERY 8u            /* read the VBAT channel every Nth sample */
#define BATT_REQUEST_DELAY_MS 2000u         /* settle a fresh link before sampling */

volatile int32_t  od_batt_mv;
volatile int32_t  od_batt_code;
volatile int32_t  od_batt_alt;
volatile uint32_t od_batt_flags;
volatile uint32_t od_batt_count;

static uint32_t next_sample;
static uint32_t sample_serial;

static volatile uint32_t *const gpadc = (volatile uint32_t *)OM_GPADC_BASE;

static void batt_delay_ms(unsigned ms)
{
    uint32_t start = board_now();
    uint32_t still = 0;

    while (board_now() - start < OD_TICKS(ms)) {
        /* If the PMU timer is not running the loop would never end; bail out
         * instead of hanging the boot. */
        if (board_now() == start && ++still > 200000u) return;
    }
}

static void batt_adc_config(uint16_t channel)
{
    drv_adc_config_t cfg = {
        .channel = channel,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_3,
        .sampling_cycles = ADC_SAMPLING_CYCLES_128,
        .sum_num = ADC_SUM_NUM_256,
    };
    drv_adc_init(&cfg);
    /* bit5 = 0: VBAT as a single-ended input; bit21 = 0: do not switch the
     * input over to the internal reference (see the header comment). */
    *(volatile uint32_t *)0x400A0000u &= ~((1u << 5) | (1u << 21));
}

/* Trigger one conversion and return the raw code from that channel's own data
 * register.  The driver reads CH_<index>_DATA as well (CH_0_DATA + channel), so
 * this matches the SDK's own mapping; ADC_DBG0.DATA_RDY_VECT is used to confirm
 * which register was just updated. */
static bool batt_convert(uint16_t channel, int ch_index, uint32_t *raw)
{
    int16_t scratch = 0;
    if (drv_adc_read(channel, &scratch, 1) != OM_ERROR_OK) return false;

    uint32_t rdy = (gpadc[0x58 / 4] & GPADC_DATA_RDY_VECT_MASK) >> GPADC_DATA_RDY_VECT_POS;
    int idx = ch_index;
    if (rdy && !(rdy & (1u << ch_index))) {
        /* The channel bit is not set: only trust a single distinct bit. */
        int only = -1;
        for (int i = 0; i < 12; ++i) {
            if (!(rdy & (1u << i))) continue;
            if (only >= 0) { only = -1; break; }
            only = i;
        }
        if (only >= 0) idx = only;
    }

    uint32_t code = gpadc[0x20 / 4 + (uint32_t)idx] & 0xFFFFu;
    if (code == 0 && idx != 0) {
        /* Fall back to the sequence slot in case the driver wrote CH_0. */
        code = gpadc[0x20 / 4] & 0xFFFFu;
    }
    *raw = code;
    return code != 0xFFFFu;         /* 0xFFFF = saturated / invalid */
}

/* Drop the first conversions, then take the median of the rest: that is the
 * cheapest statistic that shrugs off RF bursts and single-sample glitches. */
static uint32_t batt_collect(uint16_t channel, int ch_index)
{
    uint16_t codes[BATT_SAMPLES];
    int n = 0;

    for (int i = 0; i < BATT_DISCARD + BATT_SAMPLES; ++i) {
        uint32_t raw = 0;
        if (batt_convert(channel, ch_index, &raw) && i >= BATT_DISCARD) codes[n++] = (uint16_t)raw;
        for (volatile int d = 0; d < 2000; ++d) { }
    }

    for (int i = 1; i < n; ++i) {
        uint16_t key = codes[i];
        int j = i - 1;
        while (j >= 0 && codes[j] > key) {
            codes[j + 1] = codes[j];
            --j;
        }
        codes[j + 1] = key;
    }
    return n ? codes[n / 2] : 0;
}

static bool batt_code_plausible(uint32_t code)
{
    return code >= BATT_CODE_MIN && code <= BATT_CODE_MAX;
}

static int32_t batt_mv_from_code(uint32_t code)
{
    return (int32_t)((uint64_t)code * BATT_CAL_MV * BATT_TRIM_PM /
                     ((uint64_t)BATT_CAL_CODE * 1000u));
}

/* One sampling burst.  crosscheck also reads the internal VBAT channel, which
 * costs another settle window, so it runs on the first sample and every Nth
 * sample after that. */
static void batt_sample(bool crosscheck)
{
    uint32_t primary = 0;
    uint32_t alt = 0;
    uint32_t flags = 0;

    batt_adc_config(BATT_CH);
    batt_delay_ms(BATT_SETTLE_MS);
    primary = batt_collect(BATT_CH, BATT_CH_INDEX);

    if (crosscheck) {
        batt_adc_config(BATT_ALT_CH);
        batt_delay_ms(BATT_SETTLE_MS);
        alt = batt_collect(BATT_ALT_CH, BATT_ALT_INDEX);
        flags |= BATT_FLAG_CROSSCHECK;
        if (batt_code_plausible(alt)) flags |= BATT_FLAG_ALT_OK;
    }

    /* Leave the ADC analog block off between samples. */
    drv_adc_control(ADC_CONTROL_DISABLE_CLOCK, NULL);

    if (batt_code_plausible(primary)) flags |= BATT_FLAG_PRIMARY_OK;

    uint32_t used = primary;
    if ((flags & BATT_FLAG_PRIMARY_OK) == 0) {
        if (flags & BATT_FLAG_ALT_OK) {
            used = alt;
            flags |= BATT_FLAG_ALT_USED;
        } else {
            used = 0;
        }
    }

    int32_t mv = used ? batt_mv_from_code(used) : 0;
    if (mv < BATT_MV_MIN || mv > BATT_MV_MAX) mv = 0;

    od_batt_mv = mv;
    od_batt_code = (int32_t)used;
    if (flags & BATT_FLAG_CROSSCHECK) od_batt_alt = (int32_t)alt;
    od_batt_flags = flags;
    ++od_batt_count;
}

void od_batt_probe(void)
{
    static const pin_config_t pad = {
        BATT_PAD, {PINMUX_PAD12_INPUT_MODE_CFG}, PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL
    };

    /* Analog input: the pinmux alone is not enough, the pad has to be
     * high-impedance (FLOAT) or the digital pull will skew the sense node. */
    drv_pin_init(&pad, 1);

    sample_serial = 0;
    batt_sample(true);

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
    ++sample_serial;
    batt_sample((sample_serial % BATT_CROSSCHECK_EVERY) == 0);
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
