/* SPDX-License-Identifier: GPL-3.0-only */
#include "od_port.h"
#include "boot_font.h"
#include "boot_logo.h"
#include "qrcode.h"

#include <string.h>

#define STRINGIFY_INNER(x) #x
#define STRINGIFY(x) STRINGIFY_INNER(x)

enum {
    INK_BLACK = 0, INK_WHITE = 1, INK_YELLOW = 2, INK_RED = 3,
    QR_VERSION = 4, QR_MODULES = 4 * QR_VERSION + 17,
    QR_SCALE = 2, QR_QUIET = 4 * QR_SCALE,
};

static void fill(uint8_t *frame, unsigned x, unsigned y, unsigned width, unsigned height,
                 uint8_t ink)
{
    /* The banner is landscape, while the controller RAM is portrait. */
    for (unsigned ly = y; ly < y + height; ++ly) {
        for (unsigned lx = x; lx < x + width; ++lx) {
            unsigned pixel = (OD_HEIGHT - 1u - lx) * OD_STRIDE + ly + OD_X_OFFSET;
            unsigned shift = 6u - (pixel % 4u) * 2u;
            frame[pixel / 4u] = (uint8_t)((frame[pixel / 4u] & ~(3u << shift)) | (ink << shift));
        }
    }
}

static void draw_text(uint8_t *frame, unsigned x, unsigned y, unsigned scale, const char *text)
{
    for (; *text; ++text, x += 6 * scale) {
        const char *glyph = strchr(boot_font_chars, *text);
        if (!glyph) continue;
        const uint8_t *columns = boot_font[glyph - boot_font_chars];
        for (unsigned col = 0; col < 5; ++col) {
            for (unsigned row = 0; row < 7; ++row) {
                if (columns[col] & (1u << row))
                    fill(frame, x + col * scale, y + row * scale, scale, scale, INK_BLACK);
            }
        }
    }
}

static void __attribute__((unused)) draw_logo(uint8_t *frame)
{
    const unsigned left = OD_HEIGHT - BOOT_LOGO_WIDTH - 7;
    for (unsigned y = 0; y < BOOT_LOGO_HEIGHT; ++y) {
        for (unsigned x = 0; x < BOOT_LOGO_WIDTH; ++x) {
            if (boot_logo[y][x / 8] & (0x80u >> (x % 8)))
                fill(frame, left + x, 3 + y, 1, 1, INK_BLACK);
        }
    }
}

static void draw_qr(uint8_t *frame, const uint8_t address[6], unsigned x0, unsigned y0)
{
    static const char alphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    /* Firmware_Unified's normal boot link. This port has no legacy tag type or key. */
    uint8_t payload[23] = {0, 0, address[2], address[1], address[0]};
    payload[21] = (uint8_t)(OD_MANUFACTURER_DIY >> 8);
    payload[22] = (uint8_t)OD_MANUFACTURER_DIY;
    char url[64] = "https://opendisplay.org/l/?";
    size_t pos = strlen(url);
    uint16_t bits = 0;
    unsigned count = 0;
    for (size_t i = 0; i < sizeof(payload); ++i) {
        bits = (uint16_t)((bits << 8) | payload[i]);
        count += 8;
        while (count >= 6) {
            count -= 6;
            url[pos++] = alphabet[(bits >> count) & 63];
        }
    }
    url[pos++] = alphabet[(bits << (6 - count)) & 63];
    url[pos] = '\0';

    QRCode qr;
    uint8_t modules[(QR_MODULES * QR_MODULES + 7) / 8];
    if (qrcode_initText(&qr, modules, QR_VERSION, ECC_MEDIUM, url) != 0) return;
    for (unsigned y = 0; y < qr.size; ++y) {
        for (unsigned x = 0; x < qr.size; ++x) {
            if (qrcode_getModule(&qr, x, y))
                fill(frame, x0 + QR_QUIET + x * QR_SCALE, y0 + QR_QUIET + y * QR_SCALE,
                     QR_SCALE, QR_SCALE, INK_BLACK);
        }
    }
}

void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    char identity[] = "ID: OD000000";
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        identity[6 + i * 2] = hex[byte >> 4];
        identity[7 + i * 2] = hex[byte & 15];
    }

    memset(frame, 0x55, OD_PANEL_BYTES);
    draw_text(frame, 6, 4, 1, "ZKONG ESL");
    draw_text(frame, 6, 14, 2, "OD ZKC21B");
    fill(frame, 0, 30, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 6, 36, 1, "URL: OpenDisplay.org");
    draw_text(frame, 6, 48, 2, identity);
    draw_text(frame, 6, 64, 1, "FW: " STRINGIFY(OD_FW_MAJOR) "." STRINGIFY(OD_FW_MINOR) "." STRINGIFY(OD_FW_PATCH));
    draw_text(frame, 6, 76, 1, "122x250 BWRY");
    draw_qr(frame, address, 168, 32);
    static const uint8_t inks[4] = {INK_BLACK, INK_WHITE, INK_YELLOW, INK_RED};
    const unsigned band = OD_HEIGHT / 4u;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned width = (i == 3u) ? OD_HEIGHT - 3u * band : band;
        fill(frame, i * band, 108, width, 10, inks[i]);
    }
}
