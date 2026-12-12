#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "board.h"

static uint8_t image[OD_IMAGE_BYTES];
static uint8_t commands[32];
static size_t count;
static size_t written;
static bool powered;
static bool ready;
static bool io_ok;
static bool result;
static unsigned completions;

bool board_epd_power_on(void) { powered = true; return true; }
void board_epd_power_off(void) { powered = false; }
void board_epd_reset(bool high) { (void)high; assert(powered); }
bool board_epd_ready(void) { return ready; }

bool board_epd_send(bool data, const uint8_t *bytes, uint16_t length)
{
    assert(powered && bytes && length != 0);
    if (!data) {
        assert(length == 1 && count < sizeof(commands));
        commands[count++] = bytes[0];
    } else if (commands[count - 1] == 0x00) {
        assert(length == 2 && bytes[0] == 0x0f && bytes[1] == 0x29);
    } else if (commands[count - 1] == 0x10) {
        assert(length <= sizeof(image) - written);
        assert(memcmp(bytes, image + written, length) == 0);
        written += length;
    }
    return io_ok;
}

void od_refresh_complete(bool success)
{
    assert(!powered && !od_panel_busy());
    result = success;
    ++completions;
}

static void poll_ms(uint32_t start, unsigned ms)
{
    od_panel_poll(start + OD_TICKS(ms));
}

int main(void)
{
    for (size_t i = 0; i < sizeof(image); ++i) image[i] = (uint8_t)i;
    uint32_t start = UINT32_MAX - OD_TICKS(70u);
    io_ok = true;

    od_panel_start(image, start);
    poll_ms(start, 100);
    poll_ms(start, 111);
    poll_ms(start, 132);
    poll_ms(start, 143);
    assert(od_panel_busy() && count == 0);
    ready = true;
    for (unsigned ms = 144; ms < 193; ++ms) poll_ms(start, ms);
    assert(written == sizeof(image));
    assert(commands[0] == 0x4d && commands[14] == 0x10);
    assert(commands[15] == 0x04);
    ready = false;
    poll_ms(start, 220);
    assert(count == 16);
    ready = true;
    poll_ms(start, 221);
    assert(commands[16] == 0x12);
    poll_ms(start, 322);
    assert(commands[17] == 0x02);
    poll_ms(start, 343);
    assert(commands[18] == 0x07 && completions == 1 && result);

    ready = false;
    od_panel_start(image, 0);
    poll_ms(0, 100);
    poll_ms(0, 111);
    poll_ms(0, 132);
    poll_ms(0, 1700);
    assert(completions == 2 && !result && !od_panel_busy());

    ready = true;
    io_ok = false;
    od_panel_start(image, 0);
    poll_ms(0, 100);
    poll_ms(0, 111);
    poll_ms(0, 132);
    poll_ms(0, 143);
    assert(completions == 3 && !result && !od_panel_busy());
    puts("OM6626 panel sequence and timeout tests passed");
}
