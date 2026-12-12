#include "board.h"
#include "nfc.h"
#include "opendisplay_protocol.h"
#include <string.h>

enum {
    TAG_ADDRESS = 0x55,       /* Stock NFC reads use 7-bit address 0x55. */
    BLOCK_BYTES = 16,
    USER_BYTES = 0x370,
    CC_OFFSET = 12,
    NDEF_TLV = 0x03,
    END_TLV = 0xfe,
    NDEF_HEADER = 6,
    MAX_WRITE = 512,
    MAX_TLV = 544,             /* Rounded to a block, including record and TLV headers. */
};

static struct {
    uint16_t total, received;
    uint8_t type;
    uint8_t bytes[MAX_WRITE];
} staged;

struct NfcTrace {
    uint8_t operation, stage, block, cc[4];
    struct BoardI2cTrace bus;
};
static struct NfcTrace trace;

void od_nfc_reset(void)
{
    staged.total = 0;
    staged.received = 0;
}

struct TagReader {
    uint8_t bytes[BLOCK_BYTES];
    uint8_t block;
    uint16_t offset;
    uint16_t end;
};

static bool read_block(uint8_t block, uint8_t *data, enum OdNfcStage failure)
{
    trace.block = block;
    bool ok = board_i2c_read(TAG_ADDRESS, &block, 1, data, BLOCK_BYTES);
    trace.bus = board_i2c_trace();
    if (!ok) trace.stage = failure;
    return ok;
}

static bool next_byte(struct TagReader *tag, uint8_t *out)
{
    if (tag->offset >= tag->end) return false;
    uint8_t block = (uint8_t)(tag->offset / BLOCK_BYTES);
    if (tag->block != block) {
        if (!read_block(block, tag->bytes, OD_NFC_USER_READ))
            return false;
        tag->block = block;
    }
    *out = tag->bytes[tag->offset++ % BLOCK_BYTES];
    return true;
}

static uint16_t tag_user_size(bool write)
{
    uint8_t header[BLOCK_BYTES];
    if (!read_block(0, header, OD_NFC_CC_READ)) return 0;
    memcpy(trace.cc, header + CC_OFFSET, sizeof(trace.cc));
    if (trace.cc[0] != 0xe1 || (trace.cc[1] >> 4) != 1 || (trace.cc[3] >> 4) != 0) {
        trace.stage = OD_NFC_CC_FORMAT;
        return 0;
    }
    if (write && (trace.cc[3] & 0x0f)) {
        trace.stage = OD_NFC_CC_READ_ONLY;
        return 0;
    }
    uint16_t user_size = (uint16_t)trace.cc[2] * 8u;
    return user_size > USER_BYTES ? USER_BYTES : user_size;
}

static bool read_ndef(uint8_t *out, uint16_t capacity, uint16_t *size)
{
    trace = (struct NfcTrace){.operation = NFC_SUB_READ, .stage = OD_NFC_LAYOUT};
    if (od_panel_busy()) {
        trace.stage = OD_NFC_DISPLAY_BUSY;
        return false;
    }
    struct TagReader tag = {.offset = BLOCK_BYTES, .end = BLOCK_BYTES + tag_user_size(false)};

    uint8_t type;
    while (next_byte(&tag, &type) && type != END_TLV) {
        if (type == 0) continue;
        uint8_t marker;
        if (!next_byte(&tag, &marker)) return false;
        uint16_t len = marker;
        if (marker == 0xff) {
            uint8_t hi, lo;
            if (!next_byte(&tag, &hi) || !next_byte(&tag, &lo)) return false;
            len = (uint16_t)((uint16_t)hi << 8 | lo);
        }
        if (len > tag.end - tag.offset) return false;
        if (type == NDEF_TLV) {
            if (len > capacity) {
                trace.stage = OD_NFC_TOO_LARGE;
                return false;
            }
            for (uint16_t i = 0; i < len; ++i)
                if (!next_byte(&tag, out + i)) return false;
            *size = len;
            trace.stage = OD_NFC_DONE;
            return true;
        }
        tag.offset += len;
    }
    return false;
}

static uint16_t be16(const uint8_t *data)
{
    return (uint16_t)((uint16_t)data[0] << 8 | data[1]);
}

static bool valid_type(uint8_t type)
{
    return type <= OD_NFC_REC_RAW_NDEF;
}

static uint16_t encode_record(uint8_t *out, uint8_t type, const uint8_t *data, uint16_t size)
{
    if (size == 0 || size > MAX_WRITE) return 0;
    if (type == OD_NFC_REC_RAW_NDEF) {
        memcpy(out, data, size);
        return size;
    }

    static const uint8_t text_type = 'T', uri_type = 'U';
    static const uint8_t text_prefix[] = {2, 'e', 'n'}, uri_prefix[] = {0};
    const uint8_t *name, *prefix;
    uint8_t name_size, prefix_size, tnf = 1;
    if (type == OD_NFC_REC_TEXT || type == OD_NFC_REC_URI) {
        bool text = type == OD_NFC_REC_TEXT;
        name = text ? &text_type : &uri_type;
        prefix = text ? text_prefix : uri_prefix;
        name_size = 1;
        prefix_size = text ? sizeof(text_prefix) : sizeof(uri_prefix);
    } else {
        name_size = *data++;
        if (name_size == 0 || name_size > --size) return 0;
        name = data;
        data += name_size;
        size -= name_size;
        prefix = NULL;
        prefix_size = 0;
        if (type == OD_NFC_REC_MIME) tnf = 2;
    }

    uint16_t payload = size + prefix_size;
    uint16_t pos = 0;
    out[pos++] = (uint8_t)(0xc0 | tnf | (payload <= 255 ? 0x10 : 0));
    out[pos++] = name_size;
    if (payload > 255) {
        out[pos++] = 0;
        out[pos++] = 0;
        out[pos++] = (uint8_t)(payload >> 8);
    }
    out[pos++] = (uint8_t)payload;
    memcpy(out + pos, name, name_size);
    pos += name_size;
    if (prefix_size) memcpy(out + pos, prefix, prefix_size);
    pos += prefix_size;
    memcpy(out + pos, data, size);
    return pos + size;
}

static bool write_block(uint8_t block, const uint8_t *data)
{
    uint8_t packet[1 + BLOCK_BYTES] = {block}, check[BLOCK_BYTES];
    memcpy(packet + 1, data, BLOCK_BYTES);
    trace.block = block;
    bool written = board_i2c_write(TAG_ADDRESS, packet, sizeof(packet));
    trace.bus = board_i2c_trace();
    if (!written) {
        trace.stage = OD_NFC_EEPROM_WRITE;
        return false;
    }
    board_i2c_eeprom_delay();
    if (!read_block(block, check, OD_NFC_VERIFY_READ)) return false;
    if (memcmp(data, check, sizeof(check)) != 0) {
        trace.stage = OD_NFC_VERIFY_COMPARE;
        return false;
    }
    return true;
}

static bool write_ndef(uint8_t type, const uint8_t *data, uint16_t size)
{
    uint8_t original[MAX_TLV], replacement[MAX_TLV];
    const uint8_t first_block = 1;
    trace = (struct NfcTrace){.operation = NFC_SUB_WRITE, .stage = OD_NFC_LAYOUT};
    if (od_panel_busy()) {
        trace.stage = OD_NFC_DISPLAY_BUSY;
        return false;
    }
    uint16_t capacity = tag_user_size(true);
    if (capacity < BLOCK_BYTES ||
        !read_block(first_block, original, OD_NFC_USER_READ) || original[0] != NDEF_TLV)
        return false;

    /* This board has a leading NDEF TLV. Preserve unrelated or proprietary data. */
    uint32_t old_end = original[1] == 0xff ? 4u + be16(original + 2) : 2u + original[1];
    if (old_end >= capacity || old_end >= MAX_TLV) return false;
    uint16_t encoded = encode_record(replacement + 4, type, data, size);
    if (encoded == 0) {
        trace.stage = OD_NFC_PAYLOAD;
        return false;
    }
    uint16_t header = encoded < 255 ? 2 : 4;
    uint16_t new_end = header + encoded;
    if (new_end >= capacity) {
        trace.stage = OD_NFC_TOO_LARGE;
        return false;
    }
    uint16_t last = old_end > new_end ? old_end : new_end;
    size_t blocks = last / BLOCK_BYTES + 1;
    if (blocks * BLOCK_BYTES > capacity) return false;
    for (uint8_t block = 2; block <= blocks; ++block) {
        if (!read_block(block, original + (block - 1u) * BLOCK_BYTES, OD_NFC_USER_READ))
            return false;
    }
    if (original[old_end] != END_TLV) return false;
    for (uint16_t pos = old_end + 1; pos <= new_end; ++pos) {
        if (original[pos] != 0) {
            trace.stage = OD_NFC_PRESERVE;
            return false;
        }
    }

    if (header == 2) memmove(replacement + 2, replacement + 4, encoded);
    replacement[0] = NDEF_TLV;
    replacement[1] = header == 2 ? (uint8_t)encoded : 0xff;
    if (header == 4) {
        replacement[2] = (uint8_t)(encoded >> 8);
        replacement[3] = (uint8_t)encoded;
    }
    replacement[new_end] = END_TLV;
    if (new_end < old_end) memset(replacement + new_end + 1, 0, old_end - new_end);
    memcpy(replacement + last + 1, original + last + 1, blocks * BLOCK_BYTES - last - 1);

    if (memcmp(original, replacement, blocks * BLOCK_BYTES) == 0) return true;
    if (blocks == 1) {
        if (write_block(first_block, replacement)) return true;
        struct NfcTrace failure = trace;
        (void)write_block(first_block, original);
        trace = failure;
        return false;
    }

    /* Publish the header only after all following blocks have been verified. */
    uint8_t empty[BLOCK_BYTES] = {NDEF_TLV, 0, END_TLV};
    if (!write_block(first_block, empty)) {
        struct NfcTrace failure = trace;
        (void)write_block(first_block, original);
        trace = failure;
        return false;
    }
    uint8_t block = 2;
    for (; block <= blocks; ++block) {
        size_t offset = (block - 1u) * BLOCK_BYTES;
        if (memcmp(original + offset, replacement + offset, BLOCK_BYTES) != 0 &&
            !write_block(block, replacement + offset)) break;
    }
    if (block > blocks && write_block(first_block, replacement)) return true;
    struct NfcTrace failure = trace;
    if (block > blocks) block = (uint8_t)blocks;
    bool recovered = true;
    for (; block > 1; --block) {
        size_t offset = (block - 1u) * BLOCK_BYTES;
        if (memcmp(original + offset, replacement + offset, BLOCK_BYTES) != 0 &&
            !write_block(block, original + offset)) recovered = false;
    }
    (void)write_block(first_block, recovered ? original : empty);
    trace = failure;
    return false;
}

volatile uint8_t od_nfc_ok;
volatile uint8_t od_nfc_stage;
char od_nfc_url[96];

/* 把 "https://<base>?n=ODxxxxxx" 写成 NDEF URI 记录。
 * 名字的 6 位十六进制取自 BLE 地址（和 scan response 里的名字一致）。 */
void od_nfc_program(const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    const char *base = OD_NFC_URI_BASE "?n=" OD_BLE_NAME_PREFIX;
    unsigned n = 0;

    od_nfc_ok = 0;
    od_nfc_stage = OD_NFC_NONE;
    while (base[n] && n < sizeof(od_nfc_url) - 8)
        od_nfc_url[n] = base[n], ++n;
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        od_nfc_url[n++] = hex[byte >> 4];
        od_nfc_url[n++] = hex[byte & 15];
    }
    od_nfc_url[n] = 0;

    od_nfc_ok = write_ndef(OD_NFC_REC_URI, (const uint8_t *)od_nfc_url, (uint16_t)n) ? 1 : 0;
    od_nfc_stage = trace.stage;
}

static void send_diagnostics(void)
{
    const uint8_t reply[] = {RESP_ACK, RESP_NFC_ENDPOINT, OD_NFC_SUB_DIAGNOSTICS, 1,
        trace.operation, trace.stage, trace.block, trace.bus.phase, trace.bus.pins,
        trace.bus.status, trace.bus.control,
        (uint8_t)trace.bus.interrupts, (uint8_t)(trace.bus.interrupts >> 8),
        (uint8_t)trace.bus.abort, (uint8_t)(trace.bus.abort >> 8),
        trace.cc[0], trace.cc[1], trace.cc[2], trace.cc[3]};
    od_notify(reply, sizeof(reply));
}

static uint8_t write_command(const uint8_t *payload, size_t len)
{
    switch (payload[0]) {
    case NFC_SUB_WRITE:
    case NFC_SUB_WRITE_START: {
        bool inline_write = payload[0] == NFC_SUB_WRITE;
        if (len < 4 || (!inline_write && len != 4)) return NFC_ERR_MALFORMED;
        uint16_t size = be16(payload + 2);
        if (inline_write && size != len - 4) return NFC_ERR_MALFORMED;
        if (!valid_type(payload[1])) return NFC_ERR_INVALID_REC_TYPE;
        if (size == 0 || size > MAX_WRITE) return NFC_ERR_BAD_TOTAL_LEN;
        od_nfc_reset();
        if (inline_write)
            return write_ndef(payload[1], payload + 4, size) ? 0 : NFC_ERR_TAG_WRITE_FAILED;
        staged.type = payload[1];
        staged.total = size;
        return 0;
    }
    case NFC_SUB_WRITE_DATA:
        if (staged.total == 0) return NFC_ERR_CHUNK_NO_START;
        if (len == 1) return NFC_ERR_MALFORMED;
        if (len - 1 > (size_t)(staged.total - staged.received)) {
            od_nfc_reset();
            return NFC_ERR_CHUNK_OVERFLOW;
        }
        memcpy(staged.bytes + staged.received, payload + 1, len - 1);
        staged.received += (uint16_t)(len - 1);
        return 0;
    case NFC_SUB_WRITE_END: {
        if (staged.total == 0) return NFC_ERR_CHUNK_NO_START;
        if (len != 1) return NFC_ERR_MALFORMED;
        if (staged.received != staged.total) return NFC_ERR_END_LEN_MISMATCH;
        bool written = write_ndef(staged.type, staged.bytes, staged.total);
        od_nfc_reset();
        return written ? 0 : NFC_ERR_TAG_WRITE_FAILED;
    }
    default:
        return NFC_ERR_UNKNOWN_SUBCMD;
    }
}

void od_nfc_command(const uint8_t *payload, size_t len, uint16_t capacity)
{
    uint8_t response[MAX_RESPONSE_DATA_SIZE] = {
        RESP_ACK, RESP_NFC_ENDPOINT, NFC_STATUS_READ_DATA, OD_NFC_REC_RAW_NDEF, 0, 0
    };
    uint16_t size;
    uint8_t error = NFC_ERR_READ_FAILED;
    if (capacity > sizeof(response)) capacity = sizeof(response);
    if (len == 0 || (payload[0] == NFC_SUB_READ && len != 1)) {
        error = NFC_ERR_MALFORMED;
    } else if (payload[0] == OD_NFC_SUB_DIAGNOSTICS) {
        if (len == 1 || (len == 2 && payload[1] == 1)) {
            if (len == 2) (void)read_ndef(response + NDEF_HEADER, sizeof(response) - NDEF_HEADER, &size);
            send_diagnostics();
            return;
        }
        error = NFC_ERR_MALFORMED;
    } else if (payload[0] != NFC_SUB_READ) {
        error = write_command(payload, len);
        if (error == 0) {
            const bool staging = payload[0] == NFC_SUB_WRITE_START || payload[0] == NFC_SUB_WRITE_DATA;
            if (!staging) trace.stage = OD_NFC_DONE;
            const uint8_t ack[] = {RESP_ACK, RESP_NFC_ENDPOINT,
                staging ? NFC_STATUS_CHUNK_ACCEPTED : NFC_STATUS_WRITE_COMMITTED};
            if (!od_notify(ack, sizeof(ack)) && staging) od_nfc_reset();
            return;
        }
    } else if (capacity >= NDEF_HEADER &&
               read_ndef(response + NDEF_HEADER, capacity - NDEF_HEADER, &size)) {
        response[4] = (uint8_t)(size >> 8);
        response[5] = (uint8_t)size;
        od_notify(response, size + NDEF_HEADER);
        return;
    }
    const uint8_t nack[] = {RESP_NACK, RESP_NFC_ENDPOINT, RESP_NACK, error};
    od_notify(nack, sizeof(nack));
}
