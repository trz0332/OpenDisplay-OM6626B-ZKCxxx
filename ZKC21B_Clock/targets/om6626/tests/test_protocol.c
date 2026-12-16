#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <zlib.h>

#include "od_port.h"
#include "opendisplay_protocol.h"
#if OD_ENABLE_I2C
#include "board.h"
#include "nfc.h"
#endif

static uint8_t replies[16][100];
static size_t lengths[16];
static unsigned reply_count;
static uint8_t pixels[OD_IMAGE_BYTES];
static bool busy;
static bool rebooted;
static unsigned refreshes;
static uint8_t led_rgb[3];
static uint16_t led_delay_ms;
static bool led_io_ok = true;

bool od_notify(const uint8_t *data, size_t size)
{
    assert(reply_count < 16 && size <= sizeof(replies[0]));
    memcpy(replies[reply_count], data, size);
    lengths[reply_count++] = size;
    return true;
}

void od_panel_start(const uint8_t *data, uint32_t now)
{
    (void)now;
    assert(!busy);
    memcpy(pixels, data, sizeof(pixels));
    busy = true;
    ++refreshes;
}

bool od_panel_busy(void) { return busy; }
void od_reboot_request(void) { rebooted = true; }

bool board_led_color(uint8_t red, uint8_t green, uint8_t blue)
{
    led_rgb[0] = red;
    led_rgb[1] = green;
    led_rgb[2] = blue;
    return led_io_ok;
}

bool board_led_delay(uint16_t delay_ms)
{
    led_delay_ms = delay_ms;
    return true;
}

void board_led_cancel(void)
{
    memset(led_rgb, 0, sizeof(led_rgb));
    led_delay_ms = 0;
}

struct MsdAdvertisement od_msd(void)
{
    return (struct MsdAdvertisement){.company_id = 0x2446};
}

static void send(uint16_t cmd, const uint8_t *data, size_t size)
{
    uint8_t frame[244] = {(uint8_t)(cmd >> 8), (uint8_t)cmd};
    assert(size <= sizeof(frame) - 2);
    if (size) memcpy(frame + 2, data, size);
    reply_count = 0;
    od_receive(frame, size + 2, sizeof(frame), 0);
}

static void expect(uint8_t status, uint8_t opcode)
{
    assert(reply_count && lengths[reply_count - 1] >= 2);
    assert(replies[reply_count - 1][0] == status);
    assert(replies[reply_count - 1][1] == opcode);
}

static void led_commands(void)
{
    const uint8_t red = 0xe0;
    const uint8_t blue = 0x03;
    uint8_t pattern[] = {0, 0x71, red, 0x11, 1, blue, 0x11, 0, 0, 0, 0, 1, 0};
    send(CMD_LED_ACTIVATE, pattern, sizeof(pattern));
    expect(RESP_ACK, CMD_LED_ACTIVATE);
    assert(led_rgb[0] == 50 && led_rgb[1] == 0 && led_rgb[2] == 0 && led_delay_ms == 10);
    od_led_tick();
    assert(led_rgb[0] == 0 && led_delay_ms == 90);
    od_led_tick();
    assert(led_delay_ms == 100);
    od_led_tick();
    assert(led_rgb[2] == 50 && led_delay_ms == 10);
    od_led_tick();
    od_led_tick();
    assert(led_rgb[0] == 50);
    send(CMD_LED_STOP, NULL, 0); /* Toolbox without an instance picker. */
    expect(RESP_ACK, CMD_LED_STOP);
    od_led_tick();
    assert(led_rgb[0] == 0 && led_rgb[2] == 0 && led_delay_ms == 0);
    pattern[0] = 1;
    send(CMD_LED_ACTIVATE, pattern, sizeof(pattern));
    expect(RESP_NACK, CMD_LED_ACTIVATE);
    pattern[0] = 0;
    led_io_ok = false;
    send(CMD_LED_ACTIVATE, pattern, sizeof(pattern));
    expect(RESP_NACK, CMD_LED_ACTIVATE);
    assert(led_rgb[0] == 0 && led_delay_ms == 0);
    led_io_ok = true;
}

#if OD_ENABLE_I2C
static uint8_t tag[576];
static bool i2c_ok = true;
static unsigned eeprom_writes;
static uint8_t fail_once_block;
static struct BoardI2cTrace bus_trace;

struct BoardI2cTrace board_i2c_trace(void) { return bus_trace; }

bool board_i2c_read(uint8_t address, const uint8_t *prefix, uint16_t prefix_len,
                    uint8_t *data, uint16_t length)
{
    assert(address == 0x55 && prefix_len == 1 && length == 16);
    bus_trace = (struct BoardI2cTrace){.phase = BOARD_I2C_TX, .interrupts = 0x40, .abort = 1};
    if (!i2c_ok || *prefix >= sizeof(tag) / 16) return false;
    bus_trace = (struct BoardI2cTrace){.phase = BOARD_I2C_DONE};
    memcpy(data, tag + *prefix * 16, length);
    return true;
}

bool board_i2c_write(uint8_t address, const uint8_t *data, uint16_t length)
{
    assert(address == 0x55 && length == 17 && *data > 0 && *data < sizeof(tag) / 16);
    bus_trace = (struct BoardI2cTrace){.phase = BOARD_I2C_TX, .interrupts = 0x40, .abort = 8};
    if (!i2c_ok) return false;
    ++eeprom_writes;
    memcpy(tag + *data * 16, data + 1, 16);
    if (*data == fail_once_block) {
        fail_once_block = 0;
        return false;
    }
    bus_trace = (struct BoardI2cTrace){.phase = BOARD_I2C_DONE};
    return true;
}

void board_i2c_eeprom_delay(void) {}

static void nfc_read(void)
{
    uint8_t subcommand[] = {NFC_SUB_READ};
    static const uint8_t ndef[] = {0xd1, 0x01, 0x04, 'U', 0x03, 'a', '.', 'b'};
    tag[12] = 0xe1;
    tag[13] = 0x10;
    tag[14] = 4;
    /* Value crosses the I2C block boundary. */
    tag[26] = 0x03;
    tag[27] = sizeof(ndef);
    memcpy(tag + 28, ndef, sizeof(ndef));
    send(CMD_NFC_ENDPOINT, subcommand, sizeof(subcommand));
    expect(RESP_ACK, RESP_NFC_ENDPOINT);
    assert(replies[0][2] == NFC_STATUS_READ_DATA);
    assert(replies[0][3] == OD_NFC_REC_RAW_NDEF && replies[0][5] == sizeof(ndef));
    assert(memcmp(replies[0] + 6, ndef, sizeof(ndef)) == 0);

    tag[27] = 40;
    send(CMD_NFC_ENDPOINT, subcommand, sizeof(subcommand));
    expect(RESP_NACK, RESP_NFC_ENDPOINT);
    assert(replies[0][3] == NFC_ERR_READ_FAILED);
    i2c_ok = false;
    send(CMD_NFC_ENDPOINT, subcommand, sizeof(subcommand));
    expect(RESP_NACK, RESP_NFC_ENDPOINT);
    const uint8_t probe[] = {OD_NFC_SUB_DIAGNOSTICS, 1};
    unsigned before = eeprom_writes;
    send(CMD_NFC_ENDPOINT, probe, sizeof(probe));
    expect(RESP_ACK, RESP_NFC_ENDPOINT);
    assert(lengths[0] == 19 && replies[0][2] == OD_NFC_SUB_DIAGNOSTICS && replies[0][3] == 1);
    assert(replies[0][4] == NFC_SUB_READ && replies[0][5] == OD_NFC_CC_READ && replies[0][6] == 0);
    assert(replies[0][7] == BOARD_I2C_TX && replies[0][11] == 0x40 && replies[0][13] == 1);
    assert(eeprom_writes == before);
    subcommand[0] = NFC_SUB_WRITE;
    send(CMD_NFC_ENDPOINT, subcommand, sizeof(subcommand));
    expect(RESP_NACK, RESP_NFC_ENDPOINT);
    assert(replies[0][3] == NFC_ERR_MALFORMED);
    i2c_ok = true;
}

static void nfc_write(void)
{
    memset(tag, 0, sizeof(tag));
    memcpy(tag + 12, "\xe1\x10\xea\x00\x03\x00\xfe", 7);
    tag[64] = 0x5a;
    static const uint8_t uri[] = "https://opendisplay.org";
    uint8_t command[4 + sizeof(uri) - 1] = {NFC_SUB_WRITE, OD_NFC_REC_URI, 0, sizeof(uri) - 1};
    memcpy(command + 4, uri, sizeof(uri) - 1);
    send(CMD_NFC_ENDPOINT, command, sizeof(command));
    expect(RESP_ACK, RESP_NFC_ENDPOINT);
    assert(replies[0][2] == NFC_STATUS_WRITE_COMMITTED && eeprom_writes == 3);
    assert(tag[16] == 3 && tag[17] == 28 && tag[46] == 0xfe && tag[64] == 0x5a);

    uint8_t read[] = {NFC_SUB_READ};
    send(CMD_NFC_ENDPOINT, read, sizeof(read));
    expect(RESP_ACK, RESP_NFC_ENDPOINT);
    assert(replies[0][5] == 28 && memcmp(replies[0] + 6, "\xd1\x01\x18U\x00", 5) == 0);
    assert(memcmp(replies[0] + 11, uri, sizeof(uri) - 1) == 0);

    uint8_t before[sizeof(tag)];
    memcpy(before, tag, sizeof(tag));
    command[4] = 'H';
    command[19] = 'X';
    fail_once_block = 2;
    send(CMD_NFC_ENDPOINT, command, sizeof(command));
    expect(RESP_NACK, RESP_NFC_ENDPOINT);
    assert(replies[0][3] == NFC_ERR_TAG_WRITE_FAILED && memcmp(tag, before, sizeof(tag)) == 0);
    const uint8_t diag[] = {OD_NFC_SUB_DIAGNOSTICS};
    send(CMD_NFC_ENDPOINT, diag, sizeof(diag));
    assert(replies[0][4] == NFC_SUB_WRITE && replies[0][5] == OD_NFC_EEPROM_WRITE && replies[0][6] == 2);
    assert(replies[0][7] == BOARD_I2C_TX && replies[0][13] == 8);
    assert(memcmp(replies[0] + 15, "\xe1\x10\xea\x00", 4) == 0);

    static const uint8_t start[] = {NFC_SUB_WRITE_START, OD_NFC_REC_TEXT, 0, 2};
    static const uint8_t data[] = {NFC_SUB_WRITE_DATA, 'O', 'D'};
    static const uint8_t end[] = {NFC_SUB_WRITE_END};
    send(CMD_NFC_ENDPOINT, start, sizeof(start));
    assert(replies[0][2] == NFC_STATUS_CHUNK_ACCEPTED);
    send(CMD_NFC_ENDPOINT, end, sizeof(end));
    assert(replies[0][3] == NFC_ERR_END_LEN_MISMATCH);
    send(CMD_NFC_ENDPOINT, data, sizeof(data));
    assert(replies[0][2] == NFC_STATUS_CHUNK_ACCEPTED);
    send(CMD_NFC_ENDPOINT, end, sizeof(end));
    assert(replies[0][2] == NFC_STATUS_WRITE_COMMITTED);
    assert(memcmp(tag + 18, "\xd1\x01\x05T\x02" "enOD\xfe", 10) == 0 && tag[64] == 0x5a);

    send(CMD_NFC_ENDPOINT, start, sizeof(start));
    od_session_reset();
    send(CMD_NFC_ENDPOINT, data, sizeof(data));
    assert(replies[0][3] == NFC_ERR_CHUNK_NO_START);

    static const uint8_t oversize[] = {NFC_SUB_WRITE_START, OD_NFC_REC_RAW_NDEF, 2, 1};
    send(CMD_NFC_ENDPOINT, oversize, sizeof(oversize));
    assert(replies[0][3] == NFC_ERR_BAD_TOTAL_LEN);

    static const uint8_t long_start[] = {NFC_SUB_WRITE_START, OD_NFC_REC_URI, 1, 0};
    uint8_t chunk[129] = {NFC_SUB_WRITE_DATA};
    memset(chunk + 1, 'a', sizeof(chunk) - 1);
    send(CMD_NFC_ENDPOINT, long_start, sizeof(long_start));
    send(CMD_NFC_ENDPOINT, chunk, sizeof(chunk));
    send(CMD_NFC_ENDPOINT, chunk, sizeof(chunk));
    send(CMD_NFC_ENDPOINT, end, sizeof(end));
    assert(replies[0][3] == NFC_ERR_TAG_WRITE_FAILED && tag[64] == 0x5a);
    tag[64] = 0;
    send(CMD_NFC_ENDPOINT, long_start, sizeof(long_start));
    send(CMD_NFC_ENDPOINT, chunk, sizeof(chunk));
    send(CMD_NFC_ENDPOINT, chunk, sizeof(chunk));
    send(CMD_NFC_ENDPOINT, end, sizeof(end));
    assert(replies[0][2] == NFC_STATUS_WRITE_COMMITTED);
    assert(memcmp(tag + 16, "\x03\xff\x01\x08\xc1\x01\x00\x00\x01\x01U\x00", 12) == 0);
    assert(tag[284] == 0xfe);
}
#endif

static uint8_t image[OD_IMAGE_BYTES];

static uint8_t boot_pixel(unsigned x, unsigned y)
{
    unsigned pixel = (OD_HEIGHT - 1u - x) * OD_WIDTH + y;
    return (pixels[pixel / 4] >> (6 - (pixel % 4) * 2)) & 3;
}

static void direct_raw(void)
{
    const uint8_t end[] = {0};
    send(CMD_DIRECT_WRITE_START, NULL, 0);
    expect(RESP_ACK, 0x70);
    send(CMD_DIRECT_WRITE_END, end, sizeof(end));
    expect(RESP_NACK, 0x72);
    assert(refreshes == 0);

    send(CMD_DIRECT_WRITE_START, NULL, 0);
    for (size_t i = 0; i < sizeof(image); i += 230) {
        size_t remaining = sizeof(image) - i;
        send(CMD_DIRECT_WRITE_DATA, image + i, remaining < 230 ? remaining : 230);
        expect(RESP_ACK, 0x71);
    }
    send(CMD_DIRECT_WRITE_END, end, sizeof(end));
    expect(RESP_ACK, 0x72);
    assert(refreshes == 1 && memcmp(image, pixels, sizeof(image)) == 0);
    send(CMD_DIRECT_WRITE_START, NULL, 0);
    expect(RESP_NACK, 0x70);
    busy = false;
    reply_count = 0;
    od_refresh_complete(true);
    expect(RESP_ACK, 0x73);
}

static void direct_zlib(void)
{
    uint8_t zip[1024];
    z_stream stream = {0};
    assert(deflateInit2(&stream, 6, Z_DEFLATED, 9, 8, Z_DEFAULT_STRATEGY) == Z_OK);
    stream.next_in = image;
    stream.avail_in = sizeof(image);
    stream.next_out = zip;
    stream.avail_out = sizeof(zip);
    assert(deflate(&stream, Z_FINISH) == Z_STREAM_END);
    size_t length = stream.total_out;
    assert(deflateEnd(&stream) == Z_OK);

    const uint8_t start[] = {OD_IMAGE_BYTES & 255, OD_IMAGE_BYTES >> 8, 0, 0};
    const uint8_t end[] = {1, 0x11, 0x22, 0x33, 0x44};
    send(CMD_DIRECT_WRITE_START, start, sizeof(start));
    expect(RESP_ACK, 0x70);
    for (size_t i = 0; i < length; ++i) {
        send(CMD_DIRECT_WRITE_DATA, zip + i, 1);
        expect(RESP_ACK, 0x71);
    }
    send(CMD_DIRECT_WRITE_END, end, sizeof(end));
    expect(RESP_ACK, 0x72);
    assert(memcmp(image, pixels, sizeof(image)) == 0);
    busy = false;
    reply_count = 0;
    od_refresh_complete(false);
    expect(RESP_ACK, 0x74);

    send(CMD_DIRECT_WRITE_START, start, sizeof(start));
    zip[length - 1] ^= 1;
    for (size_t i = 0; i < length; ++i) send(CMD_DIRECT_WRITE_DATA, zip + i, 1);
    expect(RESP_NACK, 0x71);
    send(CMD_DIRECT_WRITE_END, end, sizeof(end));
    expect(RESP_NACK, 0x72);
}

static void pipe_raw(void)
{
    const uint8_t start[] = {1, 0, 8, 4, 23, 0, OD_IMAGE_BYTES & 255, OD_IMAGE_BYTES >> 8, 0, 0};
    send(CMD_PIPE_WRITE_START, start, sizeof(start));
    expect(RESP_ACK, 0x80);
    assert(replies[0][3] == 1 && replies[0][4] == 1 && replies[0][5] == 23);

    uint8_t frame[21];
    size_t offset = 0;
    unsigned number = 0;
    while (offset < sizeof(image)) {
        size_t size = sizeof(image) - offset;
        if (size > 20) size = 20;
        frame[0] = (uint8_t)number++;
        memcpy(frame + 1, image + offset, size);
        offset += size;
        send(CMD_PIPE_WRITE_DATA, frame, size + 1);
        assert(replies[0][0] == RESP_ACK && replies[0][1] == 0x81 && replies[0][2] == frame[0]);
        expect(RESP_ACK, offset == sizeof(image) ? 0x82 : 0x81);
        if (number == 1 || number == 257) {
            send(CMD_PIPE_WRITE_DATA, frame, size + 1);
            expect(RESP_ACK, 0x81);
        }
    }
    assert(reply_count == 2);
    expect(RESP_ACK, 0x82);
    assert(number > 256 && memcmp(image, pixels, sizeof(image)) == 0);
    od_session_reset();
    busy = false;
    reply_count = 0;
    od_refresh_complete(true);
    assert(reply_count == 0);
}

int main(int argc, char **argv)
{
    static const uint8_t address[] = {0x12, 0x34, 0x56, 0x78, 0x9a, 0xcb};
    od_show_boot_banner(address, 0);
    assert(busy && refreshes == 1);
    assert(boot_pixel(20, 144) == 0 && boot_pixel(100, 144) == 1);
    assert(boot_pixel(180, 144) == 3 && boot_pixel(250, 144) == 2);
    assert(boot_pixel(230, 3) == 0 && boot_pixel(230, 5) == 1);
    assert(boot_pixel(211, 51) == 1 && boot_pixel(212, 51) == 0);
    if (argc == 2 && strcmp(argv[1], "--boot-frame") == 0)
        return fwrite(pixels, 1, sizeof(pixels), stdout) == sizeof(pixels) ? EXIT_SUCCESS : EXIT_FAILURE;
    busy = false;
    refreshes = 0;
    for (size_t i = 0; i < sizeof(image); ++i) image[i] = (uint8_t)(i % 16);
    od_session_reset();
    send(CMD_FIRMWARE_VERSION, NULL, 0);
    expect(RESP_ACK, 0x43);
    size_t sha_len = replies[0][4];
    assert(sha_len == 12 && lengths[0] == sha_len + 6 && lengths[0] <= 20);
    for (size_t i = 0; i < sha_len; ++i) {
        uint8_t c = replies[0][5 + i];
        assert((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'));
    }
    assert(replies[0][5 + sha_len] == OD_FW_PATCH);
    send(CMD_READ_IDENT, NULL, 0);
    expect(RESP_ACK, CMD_READ_IDENT);
    static const uint8_t identity[] = {3, OD_IDENT_TARGET_THIRD_PARTY, 1, 7, 4, 152, 0, 40, 1, 3};
    assert(lengths[0] == 2 + sizeof(identity) && memcmp(replies[0] + 2, identity, sizeof(identity)) == 0);
    reply_count = 0;
    const uint8_t read[] = {0, CMD_CONFIG_READ};
    od_receive(read, sizeof(read), 20, 0);
    expect(RESP_ACK, 0x40);
    assert(reply_count > 1 && lengths[0] == 20);
    unsigned total = replies[0][4] + 256u * replies[0][5];
    size_t received = 0;
    uint8_t config[256];
    for (unsigned i = 0; i < reply_count; ++i) {
        assert(replies[i][2] == i && replies[i][3] == 0);
        size_t header = i ? 4u : 6u;
        size_t size = lengths[i] - header;
        assert(received + size <= sizeof(config));
        memcpy(config + received, replies[i] + header, size);
        received += size;
    }
    assert(total == received && total == (unsigned)(config[0] | config[1] << 8));
    if (argc == 2 && strcmp(argv[1], "--config") == 0) {
        return fwrite(config, 1, received, stdout) == received ? EXIT_SUCCESS : EXIT_FAILURE;
    }
    assert(config[131] == 4 && config[132] == OD_PKT_LED);
    assert(config[135] == OD_LED_R && config[136] == OD_LED_G && config[137] == OD_LED_B);
    led_commands();
#if OD_ENABLE_I2C
    nfc_read();
    nfc_write();
#endif
    direct_raw();
    direct_zlib();
    pipe_raw();
    send(CMD_REBOOT, NULL, 0);
    assert(rebooted);
    puts("OM6626 OpenDisplay protocol tests passed");
}
