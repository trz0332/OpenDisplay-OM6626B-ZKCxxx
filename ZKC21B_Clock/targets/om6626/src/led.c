#include "board.h"

enum { FLASH_MS = 10, DELAY_UNIT_MS = 100 };

static struct {
    struct LedStage {
        uint8_t color;
        uint8_t pulses;
        uint16_t spacing_ms;
        uint16_t pause_ms;
    } stages[3];
    uint16_t groups_left;
    uint8_t brightness;
    uint8_t stage;
    uint8_t pulses;
    bool lit;
} led;

void od_led_stop(void)
{
    led.groups_left = 0;
    board_led_cancel();
}

static bool next_step(void)
{
    if (led.groups_left == 0) return true;
    if (led.lit) {
        led.lit = false;
        uint16_t spacing = led.stages[led.stage].spacing_ms;
        uint16_t gap = spacing > FLASH_MS ? spacing - FLASH_MS : 1;
        return board_led_color(0, 0, 0) && board_led_delay(gap);
    }

    while (led.groups_left != 0) {
        if (led.stage == 3) {
            if (led.groups_left != 256) --led.groups_left;
            led.stage = 0;
            continue;
        }
        const struct LedStage *stage = &led.stages[led.stage];
        if (led.pulses < stage->pulses) {
            uint16_t duty = led.brightness * 100u;
            ++led.pulses;
            led.lit = true;
            return board_led_color((stage->color >> 5) * duty / (7u * 16u),
                                   ((stage->color >> 2) & 7u) * duty / (7u * 16u),
                                   (stage->color & 3u) * duty / (3u * 16u)) &&
                   board_led_delay(FLASH_MS);
        }
        ++led.stage;
        led.pulses = 0;
        if (stage->pause_ms) return board_led_delay(stage->pause_ms);
    }
    return true;
}

bool od_led_start(const struct LedFlashPattern *pattern)
{
    uint8_t mode = pattern->mode_brightness & 0x0f;
    if (mode > 1 || pattern->reserved != 0) return false;
    od_led_stop();
    if (mode == 0) return true;

    const uint8_t colors[] = {pattern->color1, pattern->color2, pattern->color3};
    const uint8_t loops[] = {pattern->loop1_delay_count, pattern->loop2_delay_count,
                             pattern->loop3_delay_count};
    const uint8_t pauses[] = {pattern->inter_loop_delay1, pattern->inter_loop_delay2,
                              pattern->inter_loop_delay3};
    if (((loops[0] | loops[1] | loops[2]) & 0x0f) == 0) return true;
    for (size_t i = 0; i < 3; ++i) {
        led.stages[i] = (struct LedStage){colors[i], loops[i] & 0x0f,
                                         (loops[i] >> 4) * DELAY_UNIT_MS,
                                         pauses[i] * DELAY_UNIT_MS};
    }
    led.groups_left = (uint16_t)pattern->group_repeats + 1u;
    led.brightness = (pattern->mode_brightness >> 4) + 1u;
    led.stage = 0;
    led.pulses = 0;
    led.lit = false;
    if (next_step()) return true;
    od_led_stop();
    return false;
}

void od_led_tick(void)
{
    if (!next_step()) od_led_stop();
}
