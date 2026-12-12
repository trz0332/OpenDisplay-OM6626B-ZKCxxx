#include "board.h"

enum PanelState {
    PANEL_IDLE, PANEL_RESET_RELEASE, PANEL_RESET_ASSERT, PANEL_RESET_FINISH,
    PANEL_INIT, PANEL_WRITE_RAM, PANEL_POWER_ON, PANEL_REFRESH, PANEL_POWER_OFF
};

static enum PanelState state;
static uint32_t earliest;
static uint32_t deadline;
static const uint8_t *frame;
static uint16_t written;

/* JD79661 settings based on stock panel selector 0xb8, flash 0x00407f84. */
static const struct PanelCommand {
    uint8_t reg;
    uint8_t len;
    uint8_t args[7];
} init_commands[] = {
    {0x4d, 1, {0x78}},
    /* 这块 4.2" 玻璃的扫描方向默认是反的：0x11=0x00 让 X/Y 都反向，
     * 屏幕上的图就正过来了（软件里只保留 2/3 颜色互换）。 */
    {0x11, 1, {0x00}},
    /* PSR.UD (bit 3) maps OpenDisplay row 0 to the top of this panel. */
    {0x00, 2, {0x0f, 0x29}},
    {0x01, 2, {0x07, 0x00}},
    {0x03, 3, {0x10, 0x54, 0x44}},
    {0x06, 7, {0x0f, 0x0a, 0x2f, 0x25, 0x22, 0x2e, 0x21}},
    {0x50, 1, {0x37}},
    {0x60, 2, {0x02, 0x02}},
    {0x61, 4, {OD_STRIDE >> 8, OD_STRIDE & 0xff, OD_HEIGHT >> 8, OD_HEIGHT & 0xff}},
    {0xe7, 1, {0x1c}},
    {0xe3, 1, {0x22}},
    {0xb4, 1, {0xd0}},
    {0xb5, 1, {0x03}},
    {0xe9, 1, {0x01}},
    {0x30, 1, {0x08}},
};

static bool command(uint8_t reg, const uint8_t *args, uint8_t size)
{
    return board_epd_send(false, &reg, 1) &&
           (size == 0 || board_epd_send(true, args, size));
}

static void wait_until(enum PanelState next, uint32_t now, uint32_t delay, uint32_t timeout)
{
    state = next;
    earliest = now + delay;
    deadline = now + timeout;
}

static void complete(bool success)
{
    board_epd_power_off();
    state = PANEL_IDLE;
    frame = NULL;
    od_refresh_complete(success);
}

bool od_panel_busy(void)
{
    return state != PANEL_IDLE;
}

void od_panel_start(const uint8_t *image, uint32_t now)
{
    if (!board_epd_power_on()) {
        complete(false);
        return;
    }
    frame = image;
    written = 0;
    wait_until(PANEL_RESET_RELEASE, now, OD_TICKS(100u), OD_TICKS(1000u));
}

void od_panel_poll(uint32_t now)
{
    if (state == PANEL_IDLE || (int32_t)(now - earliest) < 0) return;
    if ((int32_t)(now - deadline) >= 0) {
        complete(false);
        return;
    }

    const uint8_t zero = 0;
    switch (state) {
    case PANEL_RESET_RELEASE:
        board_epd_reset(true);
        wait_until(PANEL_RESET_ASSERT, now, OD_TICKS(10u), OD_TICKS(1000u));
        break;
    case PANEL_RESET_ASSERT:
        board_epd_reset(false);
        wait_until(PANEL_RESET_FINISH, now, OD_TICKS(20u), OD_TICKS(1000u));
        break;
    case PANEL_RESET_FINISH:
        board_epd_reset(true);
        wait_until(PANEL_INIT, now, OD_TICKS(10u), OD_TICKS(1500u));
        break;
    case PANEL_INIT:
        if (!board_epd_ready()) break;
        for (size_t i = 0; i < sizeof(init_commands) / sizeof(init_commands[0]); ++i) {
            const struct PanelCommand *step = &init_commands[i];
            if (!command(step->reg, step->args, step->len)) {
                complete(false);
                return;
            }
        }
        if (!command(0x10, NULL, 0)) {
            complete(false);
            break;
        }
        wait_until(PANEL_WRITE_RAM, now, 0, OD_TICKS(2000u));
        break;
    case PANEL_WRITE_RAM: {
        uint16_t count = OD_PANEL_BYTES - written;
        if (count > 256) count = 256;
        if (!board_epd_send(true, frame + written, count)) {
            complete(false);
            break;
        }
        written += count;
        if (written == OD_PANEL_BYTES) {
            if (!command(0x04, NULL, 0)) {
                complete(false);
                break;
            }
            wait_until(PANEL_POWER_ON, now, OD_TICKS(20u), OD_TICKS(5000u));
        }
        break;
    }
    case PANEL_POWER_ON:
        if (!board_epd_ready()) break;
        if (!command(0x12, &zero, 1)) {
            complete(false);
            break;
        }
        wait_until(PANEL_REFRESH, now, OD_TICKS(100u), OD_TICKS(60000u));
        break;
    case PANEL_REFRESH:
        if (!board_epd_ready()) break;
        if (!command(0x02, &zero, 1)) {
            complete(false);
            break;
        }
        wait_until(PANEL_POWER_OFF, now, OD_TICKS(20u), OD_TICKS(5000u));
        break;
    case PANEL_POWER_OFF: {
        const uint8_t sleep_key = 0xa5;
        if (board_epd_ready()) complete(command(0x07, &sleep_key, 1));
        break;
    }
    case PANEL_IDLE:
        break;
    }
}
