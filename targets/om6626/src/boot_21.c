/* SPDX-License-Identifier: GPL-3.0-only */
#include "od_port.h"
#include "boot_font.h"
#include "boot_logo.h"
#include "boot_code_21.h"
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

static void draw_text(uint8_t *frame, unsigned x, unsigned y, unsigned scale, const char *text,
                      uint8_t ink)
{
    for (; *text; ++text, x += 6 * scale) {
        const char *glyph = strchr(boot_font_chars, *text);
        if (!glyph) continue;
        const uint8_t *columns = boot_font[glyph - boot_font_chars];
        for (unsigned col = 0; col < 5; ++col) {
            for (unsigned row = 0; row < 7; ++row) {
                if (columns[col] & (1u << row))
                    fill(frame, x + col * scale, y + row * scale, scale, scale, ink);
            }
        }
    }
}

static void format_mac(char out[18], const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    for (unsigned i = 0; i < 6; ++i) {
        uint8_t byte = address[5 - i];
        out[i * 3] = hex[byte >> 4];
        out[i * 3 + 1] = hex[byte & 15];
        if (i < 5) out[i * 3 + 2] = ':';
    }
    out[17] = '\0';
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

/* 二维码指向本机的网页：https://tmall.52hengshan.com:10996/tag?n=ODD5D040
 * （2.13" 的名字是 OD + 地址后 3 字节；手机扫一下就能打开页面并直连）*/
static void draw_qr(uint8_t *frame, const uint8_t address[6], unsigned x0, unsigned y0)
{
    static const char hex[] = "0123456789ABCDEF";
    /* 和 BLE 名字、NFC NDEF 用同一个前缀，保证三处一致 */
    char url[96] = "https://tmall.52hengshan.com:10996/tag?n=" OD_BLE_NAME_PREFIX;
    size_t pos = strlen(url);
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        url[pos++] = hex[byte >> 4];
        url[pos++] = hex[byte & 15];
    }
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

/* 左侧微信小程序码（1 位黑白图，来自 boot_code_21.h） */
static void draw_code(uint8_t *frame, unsigned x0, unsigned y0)
{
    for (unsigned y = 0; y < BOOT_CODE_H; ++y) {
        const uint8_t *row = boot_code_bits + y * BOOT_CODE_STRIDE;
        for (unsigned x = 0; x < BOOT_CODE_W; ++x) {
            if (row[x >> 3] & (0x80u >> (x & 7)))
                fill(frame, x0 + x, y0 + y, 1, 1, INK_BLACK);
        }
    }
}

void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    /* 名字和 BLE / NFC / 二维码保持一致：OD_BLE_NAME_PREFIX + 6 位地址 */
    char title[] = "ZKONG model:ZKC21B id:" OD_BLE_NAME_PREFIX "000000";
    const unsigned base = sizeof("ZKONG model:ZKC21B|id:" OD_BLE_NAME_PREFIX) - 1;
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        title[base + i * 2] = hex[byte >> 4];
        title[base + i * 2 + 1] = hex[byte & 15];
    }

    memset(frame, 0x55, OD_PANEL_BYTES);
    char mac[18];
    format_mac(mac, address);
    static const char info[] =
        "FW:"STRINGIFY(OD_FW_MAJOR) "." STRINGIFY(OD_FW_MINOR) "." STRINGIFY(OD_FW_PATCH)
        "|122x250|BWRY";
    draw_text(frame, 6, 4, 1, title, INK_BLACK);
    draw_text(frame, 6, 15, 1, info, INK_BLACK);
    /* Full BLE address (not just the 6-hex name suffix), in red. */
    draw_text(frame, 6 + 6 * (sizeof(info) - 1) + 2, 15, 1, mac, INK_RED);
    /* Keep the old home page's four-colour stripe at the bottom.  The
     * mini-program code grew to 88 px, so place the rule/codes above it
     * instead of letting the 10 px stripe clip the code. */
    const unsigned code_y = 112u - BOOT_CODE_H;
    const unsigned rule_y = code_y > 26u ? 26u : code_y - 1u;
    fill(frame, 0, rule_y, OD_HEIGHT, 1, INK_BLACK);
    draw_code(frame, 43, code_y);
    draw_qr(frame, address, 168, code_y);
    static const uint8_t inks[4] = {INK_BLACK, INK_WHITE, INK_YELLOW, INK_RED};
    const unsigned band = OD_HEIGHT / 4u;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned width = (i == 3u) ? OD_HEIGHT - 3u * band : band;
        fill(frame, i * band, 112, width, 10, inks[i]);
    }
}
