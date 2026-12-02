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
            unsigned pixel = (OD_HEIGHT - 1u - lx) * OD_WIDTH + ly;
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

static void draw_logo(uint8_t *frame)
{
    const unsigned left = OD_HEIGHT - BOOT_LOGO_WIDTH - 7;
    for (unsigned y = 0; y < BOOT_LOGO_HEIGHT; ++y) {
        for (unsigned x = 0; x < BOOT_LOGO_WIDTH; ++x) {
            if (boot_logo[y][x / 8] & (0x80u >> (x % 8)))
                fill(frame, left + x, 3 + y, 1, 1, INK_BLACK);
        }
    }
}

static void draw_qr(uint8_t *frame, const uint8_t address[6])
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
                fill(frame, 204 + QR_QUIET + x * QR_SCALE, 43 + QR_QUIET + y * QR_SCALE,
                     QR_SCALE, QR_SCALE, INK_BLACK);
        }
    }
}

void od_boot_render(uint8_t frame[OD_IMAGE_BYTES], const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    char identity[] = "ID: OD000000";
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        identity[6 + i * 2] = hex[byte >> 4];
        identity[7 + i * 2] = hex[byte & 15];
    }

    memset(frame, 0x55, OD_IMAGE_BYTES);
    draw_text(frame, 8, 5, 1, "ZKONG ESL");
    draw_text(frame, 8, 18, 2, "OpenDisplay ZKC26B");
    draw_logo(frame);
    fill(frame, 0, 38, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 8, 50, 1, "URL: OpenDisplay.org");
    draw_text(frame, 8, 63, 2, identity);
    draw_text(frame, 8, 83, 1, "FW:  OD ver " STRINGIFY(OD_FW_MAJOR) "." STRINGIFY(OD_FW_MINOR) "." STRINGIFY(OD_FW_PATCH));
    draw_text(frame, 8, 103, 1, "KEY1: not set");
    draw_text(frame, 8, 114, 1, "KEY2: not set");
    draw_qr(frame, address);
    fill(frame, 0, 126, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 36, 129, 1, "BWRY");
    draw_text(frame, 111, 129, 1, "Full refresh");
    draw_text(frame, 223, 129, 1, "152x296");
    fill(frame, 0, 140, OD_HEIGHT, 12, INK_BLACK);
    fill(frame, 75, 141, 72, 10, INK_WHITE);
    fill(frame, 149, 141, 72, 10, INK_RED);
    fill(frame, 223, 141, 72, 10, INK_YELLOW);
}
