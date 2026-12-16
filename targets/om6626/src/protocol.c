void od_image_save(void);
#include "cal_page.h"
#include "nvds.h"
#include <string.h>

#include "od_port.h"
#include "opendisplay_protocol.h"
#include "ota.h"
#if OD_ENABLE_I2C
#include "nfc.h"
#endif
#include "uzlib.h"

#define TRANSFER_IDLE_TICKS OD_TICKS(15000u)
#define MAX_COMPRESSED_BYTES (OD_IMAGE_BYTES + 1024u)
#define DIRECT_START_MAX 200u
#define DIRECT_DATA_MAX 230u

/* 掉电保存开关来自 od_board.h（OD_IMG_STORE_ENABLE）。 */

static const char build_sha[] = OD_BUILD_SHA;
enum { BUILD_SHA_LEN = sizeof(build_sha) - 1 };
OD_STATIC_ASSERT(BUILD_SHA_LEN == 12, "Build fingerprint must fit a default GATT MTU");

enum TransferMode { TRANSFER_IDLE, TRANSFER_DIRECT, TRANSFER_PIPE };
enum PipeDataError { PIPE_DATA_DECOMPRESS = 2, PIPE_DATA_SIZE = 3, PIPE_DATA_PROTOCOL = 4 };

static struct {
    enum TransferMode mode;
    bool compressed;
    bool inflate_done;
    size_t received;
    size_t written;
    uint16_t pipe_frame;
    uint32_t pipe_chunks;
    uint32_t last_data;
} transfer;
static bool report_refresh;
static uint8_t image[OD_IMAGE_BYTES];
/* 2.13" 上 122 像素/行要塞进 128 像素的行宽，需要重排缓冲；
 * 4.2" 的 400 正好能被 4 整除，image 就是面板格式，省掉 30 KB RAM。 */
#if !OD_FRAME_IS_IMAGE
static uint8_t panel_frame[OD_PANEL_BYTES];
#define PANEL_FRAME panel_frame
#else
#define PANEL_FRAME image
#endif
static bool image_valid;
#if OD_IMG_STORE_ENABLE
static uint32_t img_saved_crc;     /* 本会话最近一次成功写入图片的 CRC（0 = 还没写过） */
#endif

/* The host sends 122 px rows packed continuously (30.5 bytes/row); the
 * controller consumes 32-byte rows, so expand each row into the panel layout. */
#if OD_FRAME_IS_IMAGE
static void repack_panel_frame(void) { }   /* 400 像素/行 = 100 字节，无需重排 */

#else
static void repack_panel_frame(void)
{
    memset(panel_frame, 0x55, OD_PANEL_BYTES);
    for (unsigned row = 0; row < OD_HEIGHT; ++row) {
        for (unsigned col = 0; col < OD_WIDTH; ++col) {
            unsigned src = (row * OD_WIDTH + col) * 2u;
            unsigned dst = (row * OD_STRIDE + col + OD_X_OFFSET) * 2u;
            uint8_t value = (uint8_t)((image[src >> 3] >> (6 - (src & 7))) & 3u);
            uint8_t *target = &panel_frame[dst >> 3];
            unsigned shift = 6 - (dst & 7);
            *target = (uint8_t)((*target & ~(3u << shift)) | (value << shift));
        }
    }
}
#endif

static uint8_t od_fix_byte(uint8_t b)
{
#if OD_SWAP_RED_YELLOW
    unsigned p[4];
    for (unsigned i = 0; i < 4; ++i) {
        unsigned v = (b >> (6u - i * 2u)) & 3u;
        p[i] = (v == 2u) ? 3u : (v == 3u) ? 2u : v;
    }
    return (uint8_t)((p[0] << 6) | (p[1] << 4) | (p[2] << 2) | p[3]);
#else
    return b;
#endif
}

static void od_fixup_frame(void)
{
    if (!OD_SWAP_RED_YELLOW) return;
    for (unsigned i = 0; i < OD_PANEL_BYTES; ++i) image[i] = od_fix_byte(image[i]);
}


static const struct ConfigPacket {
    struct OuterPacketHeader outer;
    struct SinglePacketHeader system_header;
    struct SystemConfig system;
    struct SinglePacketHeader manufacturer_header;
    struct ManufacturerData manufacturer;
    struct SinglePacketHeader power_header;
    struct PowerOption power;
    struct SinglePacketHeader display_header;
    struct DisplayConfig display;
    struct SinglePacketHeader led_header;
    struct LedConfig led;
#if OD_ENABLE_I2C
    struct SinglePacketHeader bus_header;
    struct DataBus bus;
    struct SinglePacketHeader nfc_header;
    struct NfcConfig nfc;
#endif
} __attribute__((packed)) config = {
    .outer = {.version = OD_CONFIG_VERSION},
    .system_header = {0, OD_PKT_SYSTEM},
    .system = {
        .ic_type = OD_IC_TYPE_OM6626B,
        .communication_modes = OD_COMM_MODE_BLE,
        .pwr_pin = OD_PIN_UNUSED,
        .pwr_pin_2 = OD_PIN_UNUSED,
        .pwr_pin_3 = OD_PIN_UNUSED,
    },
    .manufacturer_header = {1, OD_PKT_MANUFACTURER},
    .manufacturer = {
        .manufacturer_id = OD_MANUFACTURER_DIY,
        .board_revision = 13,
        .simple_config_driver_index = 34,
        .simple_config_display_index = 50,
    },
    .power_header = {2, OD_PKT_POWER},
    .power = {
        .power_mode = OD_POWER_MODE_BATTERY,
        .battery_capacity_mah = {220, 0, 0},          /* CR2032 典型容量 */
        .battery_sense_pin = OD_PIN_UNUSED,
        .battery_sense_enable_pin = OD_PIN_UNUSED,
        .capacity_estimator = OD_CAPACITY_EST_LITHIUM_PRIMARY,  /* 锂锰纽扣电池曲线 */
    },
    .display_header = {3, OD_PKT_DISPLAY},
    .display = {
        .display_technology = OD_DISPLAY_TECH_E_PAPER,
        .panel_ic_type = OD_PANEL_IC_JD79661_026_BWRY,
        .pixel_width = OD_WIDTH, .pixel_height = OD_HEIGHT,
        .active_width_mm = 31, .active_height_mm = 60,
        .reset_pin = OD_EPD_RESET, .busy_pin = OD_EPD_BUSY,
        .dc_pin = OD_EPD_DC, .cs_pin = OD_EPD_CS, .data_pin = OD_EPD_MOSI,
        .color_scheme = OD_COLOR_SCHEME_BWRY,
        .transmission_modes = OD_TRANSMISSION_MODE_DIRECT_WRITE |
                              OD_TRANSMISSION_MODE_PIPE_WRITE |
                              OD_TRANSMISSION_MODE_ZIP |
                              OD_TRANSMISSION_MODE_STREAMING_DECOMPRESSION,
        .clk_pin = OD_EPD_SCLK, .cs_pin_2 = OD_PIN_UNUSED,
    },
    .led_header = {4, OD_PKT_LED},
    .led = {
        .led_type = OD_LED_TYPE_RGB,
        .led_1_r = OD_LED_R, .led_2_g = OD_LED_G, .led_3_b = OD_LED_B,
        .led_4 = OD_PIN_UNUSED,
        .led_flags = OD_LED_FLAG_LED1_INVERT | OD_LED_FLAG_LED2_INVERT | OD_LED_FLAG_LED3_INVERT,
    },
#if OD_ENABLE_I2C
    .bus_header = {5, OD_PKT_DATA_BUS},
    .bus = {
        .bus_type = OD_BUS_TYPE_I2C, .pin_1 = OD_I2C_SCL, .pin_2 = OD_I2C_SDA,
        .pin_3 = OD_PIN_UNUSED, .pin_4 = OD_PIN_UNUSED, .pin_5 = OD_PIN_UNUSED,
        .pin_6 = OD_PIN_UNUSED, .pin_7 = OD_PIN_UNUSED, .bus_speed_hz = OD_I2C_HZ,
        .pullups = 3,
    },
    .nfc_header = {6, OD_PKT_NFC},
    .nfc = {
        .flags = OD_NFC_FLAG_ENABLED,
        .field_detect_pin = OD_PIN_UNUSED, .power_pin = OD_PIN_UNUSED,
    },
#endif
};

/* One chunk starts with six bytes of framing and all others use four. */
OD_STATIC_ASSERT(sizeof(config) + 2 <= 14 + (OD_CONFIG_MAX_FRAMES - 1) * 16,
                 "config requires more GATT notifications than reserved");

static uint16_t get_le16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (uint16_t)p[1] << 8);
}

static uint32_t get_le32(const uint8_t *p)
{
    return get_le16(p) | (uint32_t)get_le16(p + 2) << 16;
}

static void put_le16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static bool reply(uint8_t status, uint8_t opcode)
{
    const uint8_t data[] = {status, opcode};
    return od_notify(data, sizeof(data));
}

static uint16_t config_crc(const uint8_t *data, size_t size)
{
    uint16_t crc = OD_CONFIG_CRC_INIT;
    for (size_t i = 0; i < size; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (unsigned bit = 0; bit < 8; ++bit) {
            uint16_t top = crc & 0x8000u;
            crc = (uint16_t)(crc << 1);
            if (top) crc ^= OD_CONFIG_CRC_POLY;
        }
    }
    return crc;
}

static void send_config(uint16_t capacity)
{
    uint8_t blob[sizeof(config) + 2];
    uint8_t frame[MAX_RESPONSE_DATA_SIZE] = {RESP_ACK, RESP_CONFIG_READ};
    memcpy(blob, &config, sizeof(config));
    put_le16(blob + sizeof(config), config_crc(blob, sizeof(config)));
    put_le16(blob, sizeof(blob));

    if (capacity > sizeof(frame)) capacity = sizeof(frame);
    if (capacity < 7) return;
    for (size_t sent = 0, chunk = 0; sent < sizeof(blob); ++chunk) {
        size_t header = chunk == 0 ? 6 : 4;
        size_t count = sizeof(blob) - sent;
        if (count > capacity - header) count = capacity - header;
        put_le16(frame + 2, (uint16_t)chunk);
        if (chunk == 0) put_le16(frame + 4, sizeof(blob));
        memcpy(frame + header, blob + sent, count);
        if (!od_notify(frame, header + count)) return;
        sent += count;
    }
}

static void start(enum TransferMode mode, bool compressed, uint32_t now)
{
    memset(&transfer, 0, sizeof(transfer));
    transfer.mode = mode;
    transfer.compressed = compressed;
    transfer.last_data = now;
    if (compressed) od_zlib_stream_reset(sizeof(image));
}

static bool consume(const uint8_t *data, size_t size, bool final)
{
    if (!transfer.compressed) {
        if (size > sizeof(image) - transfer.written) return false;
        if (size != 0) memcpy(image + transfer.written, data, size);
        transfer.written += size;
        return !final || transfer.written == sizeof(image);
    }

    if (size > MAX_COMPRESSED_BYTES - transfer.received) return false;
    transfer.received += size;
    if (transfer.inflate_done) return size == 0;
    if (od_zlib_stream_push(data, size, final) == OD_ZLIB_STATUS_ERROR) return false;

    for (;;) {
        /* Once all pixels are decoded, give the parser space to finish the
         * trailer. The configured output limit rejects a further pixel. */
        uint8_t extra;
        size_t produced;
        size_t remaining = sizeof(image) - transfer.written;
        uint8_t *out = remaining ? image + transfer.written : &extra;
        od_zlib_status_t status = od_zlib_stream_poll(out, remaining ? remaining : 1, &produced);
        if (status == OD_ZLIB_STATUS_ERROR || produced > remaining) return false;
        transfer.written += produced;
        if (status == OD_ZLIB_STATUS_OUTPUT_READY) continue;
        if (status == OD_ZLIB_STATUS_DONE) {
            transfer.inflate_done = transfer.written == sizeof(image);
            return transfer.inflate_done;
        }
        return !final;
    }
}

static void pipe_start(const uint8_t *data, size_t len, uint16_t capacity, uint32_t now)
{
    uint8_t err = 0;
    transfer.mode = TRANSFER_IDLE;
    if (len < 10 || data[0] != PIPE_VERSION || od_panel_busy()) {
        err = OD_ERR_PIPE_START_BAD_HEADER;
    } else if (data[1] & ~(PIPE_FLAG_COMPRESSED | PIPE_FLAG_PARTIAL)) {
        err = OD_ERR_PIPE_START_UNKNOWN_FLAG;
    } else if (data[1] & PIPE_FLAG_PARTIAL) {
        err = OD_ERR_PIPE_START_PARTIAL_UNSUPPORTED;
    } else if (len != 10 || get_le16(data + 4) <= PIPE_FRAME_OVERHEAD ||
               capacity <= PIPE_FRAME_OVERHEAD) {
        err = OD_ERR_PIPE_START_BAD_HEADER;
    } else if (get_le32(data + 6) != sizeof(image)) {
        err = OD_ERR_PIPE_START_SIZE_MISMATCH;
    }
    if (err) {
        const uint8_t out[] = {RESP_NACK, (uint8_t)CMD_PIPE_WRITE_START, err, 0};
        od_notify(out, sizeof(out));
        return;
    }

    start(TRANSFER_PIPE, (data[1] & PIPE_FLAG_COMPRESSED) != 0, now);
    transfer.pipe_frame = get_le16(data + 4);
    if (transfer.pipe_frame > capacity) transfer.pipe_frame = capacity;
    if (transfer.pipe_frame > PIPE_MAX_FRAME) transfer.pipe_frame = PIPE_MAX_FRAME;
    /* A single-frame window bounds buffering and supports retransmitting a
     * lost ACK without appending its payload twice. */
    uint8_t out[] = {RESP_ACK, (uint8_t)CMD_PIPE_WRITE_START, PIPE_VERSION, 1, 1, 0, 0, 1};
    put_le16(out + 5, transfer.pipe_frame);
    if (!od_notify(out, sizeof(out))) transfer.mode = TRANSFER_IDLE;
}

static bool pipe_sack(enum PipeDataError error)
{
    uint8_t out[8] = {error ? RESP_NACK : RESP_ACK, (uint8_t)CMD_PIPE_WRITE_DATA};
    size_t pos = 2;
    if (error) out[pos++] = (uint8_t)error;
    out[pos++] = (uint8_t)(transfer.pipe_chunks - 1);
    uint32_t mask = 0;
    if (transfer.pipe_chunks > PIPE_ACK_MASK_BITS) mask = UINT32_MAX;
    else if (transfer.pipe_chunks != 0) mask = (1u << (transfer.pipe_chunks - 1)) - 1u;
    for (unsigned i = 0; i < 4; ++i) out[pos++] = (uint8_t)(mask >> (8 * i));
    return od_notify(out, pos);
}

static void begin_refresh(uint8_t opcode, uint32_t now)
{
    transfer.mode = TRANSFER_IDLE;
    if (!reply(RESP_ACK, opcode)) return;
    report_refresh = true;
    image_valid = true;
    /* 传完图，屏幕就是图片页：把页面模式拨回 0，否则从日历切过来的上传在零点
     * 会被 cal_tick 的日历重绘盖掉（上位机不一定补发 0x00A2 0）。 */
    cal_note_image_page();
    od_image_save();
    repack_panel_frame();
    od_fixup_frame();
    od_panel_start(PANEL_FRAME, now);
}

static void pipe_data(const uint8_t *data, size_t len, uint32_t now)
{
    if (transfer.mode != TRANSFER_PIPE) return;

    enum PipeDataError error = 0;
    if (len < 2 || len + 2 > transfer.pipe_frame) {
        error = PIPE_DATA_PROTOCOL;
    } else {
        uint8_t seq = data[0];
        uint8_t next = (uint8_t)transfer.pipe_chunks;
        if (seq == next) {
            if (consume(data + 1, len - 1, false)) ++transfer.pipe_chunks;
            else error = transfer.compressed ? PIPE_DATA_DECOMPRESS : PIPE_DATA_SIZE;
        } else {
            uint8_t behind = (uint8_t)(next - seq);
            if (behind > PIPE_ACK_MASK_BITS + 1 || behind > transfer.pipe_chunks)
                error = PIPE_DATA_PROTOCOL;
        }
    }
    transfer.last_data = now;
    if (!pipe_sack(error) || error) {
        transfer.mode = TRANSFER_IDLE;
    } else if (!transfer.compressed && transfer.written == sizeof(image)) {
        /* Upstream clients wait for an unsolicited END_ACK on full RAW PIPE. */
        begin_refresh((uint8_t)CMD_PIPE_WRITE_END, now);
    }
}

static void finish(uint8_t opcode, enum TransferMode mode, const uint8_t *payload,
                   size_t len, uint32_t now)
{
    bool ready = transfer.mode == mode && (len == 1 || len == 5) &&
                 payload[0] <= 1 && consume(NULL, 0, true);
    if (ready && mode == TRANSFER_PIPE) ready = pipe_sack(0);
    if (ready) {
        begin_refresh(opcode, now);
    } else {
        transfer.mode = TRANSFER_IDLE;
        reply(RESP_NACK, opcode);
    }
}

void od_show_boot_banner(const uint8_t address[6], uint32_t now)
{
    od_boot_render(PANEL_FRAME, address);
    od_fixup_frame();
    od_panel_start(PANEL_FRAME, now);
}

void od_session_reset(void)
{
    transfer.mode = TRANSFER_IDLE;
    report_refresh = false;
#if OD_ENABLE_I2C
    od_nfc_reset();
#endif
}

void od_refresh_complete(bool success)
{
    if (report_refresh) {
        report_refresh = false;
        reply(RESP_ACK, success ? RESP_DIRECT_WRITE_REFRESH_SUCCESS :
                                 RESP_DIRECT_WRITE_REFRESH_TIMEOUT);
    }
}

/* 图片持久化：写应用区末尾保留的专用扇区，不再塞进 NVDS。
 *
 * 以前把 7625 字节写进 NVDS 会把 BLE 地址记录挤掉（设备名每次重启都变），所以
 * 那段代码被停用过。现在改用应用区后面预留的扇区：
 *   0x452000..0x454FFF（12 KB，对应 linker.ld 的 312K 与 verify_image.py 的 FLASH_END）
 * 布局：16 字节头 + OD_IMAGE_BYTES 图像
 *   u32 magic('ODIM') | u32 length | u32 crc32 | u32 0
 * 这块地和代码区、boot/CPFT(0x400000..0x404000)、NVDS(0x4F0000) 都不重叠，
 * 刷机工具的范围也停在 0x452000，不会误擦。
 */
#include "om_driver.h"

#define IMG_STORE_ADDR    0x00452000u
#define IMG_FLASH_BASE    0x00400000u
#define IMG_MAGIC         0x4D49444Fu          /* "ODIM" */
#define IMG_HDR_BYTES     16u
#define IMG_STORE_SECTORS ((IMG_HDR_BYTES + OD_IMAGE_BYTES + 4095u) / 4096u)
/* 4.2" 一帧 30,000 字节，塞不进 12 KB 的保留区 -> 本版不做掉电保存。
 * 注意：OD_IMAGE_BYTES 是 enum，预处理器看不到，不能写成 (IMG_STORE_SECTORS <= 3)。 */
#if OD_IMG_STORE_ENABLE
OD_STATIC_ASSERT(IMG_STORE_SECTORS <= 3, "image store must fit the reserved sectors");

static uint32_t img_crc32(const uint8_t *data, size_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    while (len--) {
        crc ^= *data++;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static bool img_stored_valid(void)
{
    const volatile uint32_t *header = (const volatile uint32_t *)IMG_STORE_ADDR;
    if (header[0] != IMG_MAGIC || header[1] != sizeof(image)) return false;
    return img_crc32((const uint8_t *)(IMG_STORE_ADDR + IMG_HDR_BYTES), sizeof(image)) == header[2];
}

void od_image_save(void)
{
    const uint32_t offset = IMG_STORE_ADDR - IMG_FLASH_BASE;
    const uint32_t crc = img_crc32(image, sizeof(image));

    /* 同一张图不重复擦写（省时间也省寿命）。注意不能靠"读 flash 比较"来判断：
     * 刚编程完立刻用 XIP 读同一片区域可能读到旧数据（flash 读缓冲），
     * 所以在这里用 RAM 里的 CRC 做缓存。 */
    if (image_valid && crc == img_saved_crc) return;

    uint32_t record[4] = { IMG_MAGIC, sizeof(image), crc, 0 };

    /* 擦扇区 + 编程期间 CPU 不能从同一片 flash 取指，等状态也在这段里，
     * 所以先关中断（整段约 100~200ms，BLE 等这次写入结束后继续）。 */
    __disable_irq();
    for (unsigned sector = 0; sector < IMG_STORE_SECTORS; ++sector)
        drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, offset + sector * DRV_SF_SECTOR_SIZE);
    drv_sf_write(OM_SF, DRV_SFS_IFLASH, offset, record, sizeof(record));
    drv_sf_write(OM_SF, DRV_SFS_IFLASH, offset + IMG_HDR_BYTES, image, sizeof(image));
    __enable_irq();

    img_saved_crc = crc;
}

bool od_image_load(void)
{
    if (!img_stored_valid()) return false;
    const uint8_t *stored = (const uint8_t *)(IMG_STORE_ADDR + IMG_HDR_BYTES);
    /* 全 0x55 的空白页当作“没存过”：首次开机仍显示二维码启动页，
     * 也避免调试写入留下的空白页被当成用户照片。 */
    bool blank = true;
    for (size_t i = 0; i < sizeof(image); ++i)
        if (stored[i] != 0x55u) { blank = false; break; }
    if (blank) return false;
    memcpy(image, stored, sizeof(image));
    image_valid = true;
    img_saved_crc = ((const volatile uint32_t *)IMG_STORE_ADDR)[2];
    return true;
}

bool od_image_available(void)
{
    return image_valid;
}

void od_show_saved_image(uint32_t now)
{
    if (!image_valid) return;
    repack_panel_frame();
    od_fixup_frame();
    od_panel_start(PANEL_FRAME, now);
}

#else  /* 4.2": 30 KB 放不进保留区，本版不做掉电保存 */

bool od_image_load(void) { return false; }
void od_image_save(void) {}
void od_show_saved_image(uint32_t now)
{
    (void)now;
    repack_panel_frame();
    od_fixup_frame();
    od_panel_start(PANEL_FRAME, now);
}

#endif /* OD_IMG_STORE_ENABLE */

#if OD_SELFTEST
/* 自检图案：一次上屏就能看出行宽、原点、镜像、四色映射。
 * 黑=0 白=1 黄=2 红=3（和 cal_page.c 的 INK_* 一致），2bpp、MSB 在左。 */
static void st_put(unsigned x, unsigned y, unsigned ink)
{
    if (x >= OD_WIDTH || y >= OD_HEIGHT) return;
    unsigned pixel = y * OD_STRIDE + x;
    unsigned shift = 6u - (pixel & 3u) * 2u;
    image[pixel >> 2] = (uint8_t)((image[pixel >> 2] & ~(3u << shift)) | ((ink & 3u) << shift));
}

static void st_fill(unsigned x, unsigned y, unsigned w, unsigned h, unsigned ink)
{
    for (unsigned yy = y; yy < y + h; ++yy)
        for (unsigned xx = x; xx < x + w; ++xx)
            st_put(xx, yy, ink);
}

void od_selftest_pattern(uint32_t now)
{
    memset(image, 0x55, sizeof(image));          /* 全白 */

    /* 2px 黑边框 */
    st_fill(0, 0, OD_WIDTH, 2, 0);
    st_fill(0, OD_HEIGHT - 2, OD_WIDTH, 2, 0);
    st_fill(0, 0, 2, OD_HEIGHT, 0);
    st_fill(OD_WIDTH - 2, 0, 2, OD_HEIGHT, 0);

    /* 四角色块：左上黑、右上红、左下黄、右下黑 —— 一眼看出镜像/旋转 */
    st_fill(4, 4, 40, 40, 0);
    st_fill(OD_WIDTH - 44, 4, 40, 40, 3);
    st_fill(4, OD_HEIGHT - 44, 40, 40, 2);
    st_fill(OD_WIDTH - 44, OD_HEIGHT - 44, 40, 40, 0);

    /* 中间区域：10px 栅格（1px 线），验证横向/纵向像素密度 */
    for (unsigned x = 60; x < OD_WIDTH - 60; x += 10) {
        for (unsigned y = 60; y < OD_HEIGHT - 60; ++y) st_put(x, y, 0);
    }
    for (unsigned y = 60; y < OD_HEIGHT - 60; y += 10) {
        for (unsigned x = 60; x < OD_WIDTH - 60; ++x) st_put(x, y, 0);
    }

    /* 每 50px 一根 2px 粗线，数格子就知道实际宽高 */
    for (unsigned x = 50; x < OD_WIDTH; x += 50) st_fill(x, 0, 2, 20, 3);
    for (unsigned y = 50; y < OD_HEIGHT; y += 50) st_fill(0, y, 20, 2, 2);

    /* 顶部四段色带（黑/黄/红/白），验证 2bpp 通道映射 */
    unsigned bw = OD_WIDTH / 4;
    st_fill(0, 25, bw, 25, 0);
    st_fill(bw, 25, bw, 25, 2);
    st_fill(bw * 2, 25, bw, 25, 3);
    st_fill(bw * 3, 25, bw, 25, 1);

    /* 一条 45° 对角线：行宽/步长错了会明显扭 */
    for (unsigned i = 0; i < OD_HEIGHT; ++i) {
        unsigned x = (i * OD_WIDTH) / OD_HEIGHT;
        st_put(x, i, 0);
        st_put(x + 1 < OD_WIDTH ? x + 1 : x, i, 0);
    }

    od_fixup_frame();
    od_panel_start(PANEL_FRAME, now);
}
#endif /* OD_SELFTEST */

void od_receive(const uint8_t *value, size_t size, uint16_t capacity, uint32_t now)
{
    if (size < 2 || size > capacity) return;
    if (transfer.mode != TRANSFER_IDLE && now - transfer.last_data >= TRANSFER_IDLE_TICKS)
        transfer.mode = TRANSFER_IDLE;

    uint16_t command = (uint16_t)((uint16_t)value[0] << 8 | value[1]);
    const uint8_t *payload = value + 2;
    size_t len = size - 2;
    uint8_t opcode = (uint8_t)command;

    switch (command) {
    case CMD_REBOOT:
        /* Allow an explicit reboot even while a panel refresh is in flight:
         * a stuck/long refresh must never make the tag unreachable. */
        if (len == 0) od_reboot_request();
        else reply(RESP_NACK, opcode);
        break;
    case CMD_CONFIG_READ:
        if (len == 0) send_config(capacity);
        else reply(RESP_NACK, opcode);
        break;
    case CMD_FIRMWARE_VERSION: {
        uint8_t version[6 + BUILD_SHA_LEN] = {RESP_ACK, RESP_FIRMWARE_VERSION,
            OD_FW_MAJOR, OD_FW_MINOR, BUILD_SHA_LEN};
        memcpy(version + 5, build_sha, BUILD_SHA_LEN);
        version[5 + BUILD_SHA_LEN] = OD_FW_PATCH;
        if (len == 0) od_notify(version, sizeof(version));
        else reply(RESP_NACK, opcode);
        break;
    }
    case CMD_READ_MSD: {
        struct MsdAdvertisement msd = od_msd();
        uint8_t response[2 + sizeof(msd)] = {RESP_ACK, RESP_MSD_READ};
        memcpy(response + 2, &msd, sizeof(msd));
        if (len == 0) od_notify(response, sizeof(response));
        else reply(RESP_NACK, opcode);
        break;
    }
    case CMD_READ_IDENT: {
        const uint8_t identity[] = {RESP_ACK, CMD_READ_IDENT, OD_PROTOCOL_VERSION_MINOR,
            OD_IDENT_TARGET_THIRD_PARTY, 1,
            (uint8_t)config.display.panel_ic_type, (uint8_t)(config.display.panel_ic_type >> 8),
            (uint8_t)config.display.pixel_width, (uint8_t)(config.display.pixel_width >> 8),
            (uint8_t)config.display.pixel_height, (uint8_t)(config.display.pixel_height >> 8),
            config.display.color_scheme};
        if (len == 0) od_notify(identity, sizeof(identity));
        else reply(RESP_NACK, opcode);
        break;
    }
    case CMD_AUTHENTICATE: {
        const uint8_t no_key[] = {RESP_ACK, RESP_AUTHENTICATE, AUTH_STATUS_NOT_CONFIG};
        od_notify(no_key, sizeof(no_key));
        break;
    }
    case CMD_LED_ACTIVATE: {
        struct LedFlashPattern pattern;
        if (len != 1 + sizeof(pattern) || payload[0] != 0 || od_panel_busy() ||
            transfer.mode != TRANSFER_IDLE) {
            reply(RESP_NACK, opcode);
            break;
        }
        memcpy(&pattern, payload + 1, sizeof(pattern));
        reply(od_led_start(&pattern) ? RESP_ACK : RESP_NACK, opcode);
        break;
    }
    case CMD_LED_STOP:
        if (len > 1 || (len == 1 && payload[0] != 0)) {
            reply(RESP_NACK, opcode);
        } else {
            od_led_stop();
            reply(RESP_ACK, opcode);
        }
        break;
    case CMD_DIRECT_WRITE_START: {
        transfer.mode = TRANSFER_IDLE;
        bool compressed = len >= 4 && len <= DIRECT_START_MAX && get_le32(payload) == sizeof(image);
        if (od_panel_busy() || (len != 0 && !compressed)) {
            reply(RESP_NACK, opcode);
            break;
        }
        start(TRANSFER_DIRECT, compressed, now);
        bool ok = !compressed || consume(payload + 4, len - 4, false);
        if (!reply(ok ? RESP_ACK : RESP_NACK, opcode) || !ok) transfer.mode = TRANSFER_IDLE;
        break;
    }
    case CMD_DIRECT_WRITE_DATA: {
        bool ok = transfer.mode == TRANSFER_DIRECT && len != 0 &&
                  len <= DIRECT_DATA_MAX && consume(payload, len, false);
        transfer.last_data = now;
        if (!reply(ok ? RESP_ACK : RESP_NACK, opcode) || !ok) transfer.mode = TRANSFER_IDLE;
        break;
    }
    case CMD_DIRECT_WRITE_END:
        finish(opcode, TRANSFER_DIRECT, payload, len, now);
        break;
    case CMD_PIPE_WRITE_START:
        pipe_start(payload, len, capacity, now);
        break;
    case CMD_PIPE_WRITE_DATA:
        pipe_data(payload, len, now);
        break;
    case CMD_PIPE_WRITE_END:
        finish(opcode, TRANSFER_PIPE, payload, len, now);
        break;
#if OD_ENABLE_I2C
    case CMD_NFC_ENDPOINT:
        od_nfc_command(payload, len, capacity);
        break;
#endif
    case 0x00A0: {   /* vendor: set time, 10-byte CTS layout */
        if (len == 10) { cal_set_time(payload, now); reply(RESP_ACK, opcode); }
        else reply(RESP_NACK, opcode);
        break;
    }
    case 0x00A2: {   /* vendor: page mode, 0 = image, 1 = calendar, 2 = ruler, 3 = boot page */
        if (len == 1 && payload[0] <= 3) {
            cal_set_mode(payload[0], now);
            if (payload[0] == 3) {
                /* 首页：先切状态再画启动页。以前首页不改 mode，之前停过日历的话
                 * 零点定时器会把日历重画上来。 */
                extern const uint8_t *od_ble_local_address(void);
                od_show_boot_banner(od_ble_local_address(), now);
            }
            reply(RESP_ACK, opcode);
        } else reply(RESP_NACK, opcode);
        break;
    }
    case 0x00A5: {   /* vendor: clear stored image (2.13 inch only) */
        if (len != 0) { reply(RESP_NACK, opcode); break; }
#if OD_IMG_STORE_ENABLE
        {
            const uint32_t off = IMG_STORE_ADDR - IMG_FLASH_BASE;
            __disable_irq();
            for (unsigned s = 0; s < IMG_STORE_SECTORS; ++s)
                drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, off + s * DRV_SF_SECTOR_SIZE);
            __enable_irq();
            img_saved_crc = 0;
            image_valid = false;
            reply(RESP_ACK, opcode);
        }
#else
        /* 4.2 inch has no image store: no erase code is compiled in at all */
        reply(RESP_NACK, opcode);
#endif
        break;
    }
    case OTA_CMD_BEGIN:
    case OTA_CMD_BEGIN_SHORT:
    case OTA_CMD_SHA_PART:
    case OTA_CMD_DATA:
    case OTA_CMD_END:
    case OTA_CMD_ABORT: {
        const bool ok = ota_handle(command, payload, len);
        reply(ok ? RESP_ACK : RESP_NACK, opcode);
        /* A successful END has written a valid staging header.  Reboot from
         * the firmware itself so the update does not depend on the host
         * getting a follow-up 0x000F through (panel busy, BLE disconnect, ...). */
        if (ok && command == OTA_CMD_END) od_reboot_request();
        break;
    }
    case CMD_PARTIAL_WRITE_START: {
        const uint8_t unsupported[] = {RESP_NACK, (uint8_t)CMD_PARTIAL_WRITE_START,
                                       OD_ERR_PARTIAL_UNSUPPORTED, 0};
        od_notify(unsupported, sizeof(unsupported));
        break;
    }
    default:
        reply(RESP_NACK, opcode);
        break;
    }
}
