#include <stdint.h>
#include <stddef.h>

#define SECTOR_SIZE 4096u
#define PAGE_SIZE 256u
#define FIRST_SECTOR 0x4000u
/* Writable range: 0x404000..0x452000 (312 KB application slot, see the
 * generated linker.ld and FLASH_END in tools/verify_image.py). 0x452000 and up
 * holds the firmware's own image store, so the writer must stop there.
 * FIRST_SECTOR still keeps boot + CPFT (0x400000..0x404000) off limits. */
#define END_SECTOR 0x52000u
#define MAILBOX ((volatile struct Mailbox *)0x2000f800u)
#define DATA ((uint8_t *)0x20010000u)

struct Mailbox {
    uint32_t command, offset, status, jedec, first_word, sr1;
};

typedef void (*raw_op_t)(uint8_t, uint8_t, uint32_t *, uint8_t, void *, uint16_t);
#define RAW_OP ((raw_op_t)0x00101f85u)

static void flash_op(uint8_t mode, uint8_t opcode, uint32_t address, uint8_t bits,
                     void *data, uint16_t size)
{
    uint32_t cmd[2] = {((uint32_t)opcode << 24) | address, 0};
    RAW_OP(0, mode, cmd, bits, data, size);
}

static uint8_t status(void)
{
    uint8_t sr = 0xff;
    flash_op(1, 0x05u, 0, 8, &sr, 1);
    return sr;
}

static int ready(void)
{
    for (unsigned i = 0; i < 50000u; ++i)
        if (!(status() & 1u)) return 1;
    return 0;
}

static int writable(void)
{
    flash_op(2, 0x06u, 0, 8, NULL, 0);
    return (status() & 3u) == 2;
}

static uint32_t program(uint32_t offset)
{
    uint8_t readback[PAGE_SIZE];
    if (offset < FIRST_SECTOR || offset >= END_SECTOR || offset % SECTOR_SIZE) return 2;
    if (!ready() || !writable()) return 3;
    flash_op(2, 0x20u, offset, 32, NULL, 0);
    if (!ready()) return 4;
    for (unsigned pos = 0; pos < SECTOR_SIZE; pos += PAGE_SIZE) {
        flash_op(1, 0x03u, offset + pos, 32, readback, PAGE_SIZE);
        for (unsigned i = 0; i < PAGE_SIZE; ++i)
            if (readback[i] != 0xff) return 5;
    }
    for (unsigned pos = 0; pos < SECTOR_SIZE; pos += PAGE_SIZE) {
        if (!writable()) return 6;
        flash_op(2, 0x02u, offset + pos, 32, DATA + pos, PAGE_SIZE);
        if (!ready()) return 7;
        flash_op(1, 0x03u, offset + pos, 32, readback, PAGE_SIZE);
        for (unsigned i = 0; i < PAGE_SIZE; ++i)
            if (readback[i] != DATA[pos + i]) return 8;
    }
    return 0;
}

__attribute__((section(".entry"), noreturn))
void run(void)
{
    __asm volatile("cpsid i");
    uint32_t jedec = 0;
    uint32_t first_word = 0;
    MAILBOX->status = 0xfeedbaadu;
    flash_op(1, 0x9fu, 0, 8, &jedec, 3);
    flash_op(1, 0x03u, FIRST_SECTOR, 32, &first_word, 4);
    MAILBOX->jedec = jedec;
    MAILBOX->first_word = first_word;
    MAILBOX->sr1 = status();

    uint32_t command = MAILBOX->command;
    if (command == 1u) MAILBOX->status = 0;
    else if (command == 2u && (jedec >> 16) == 0x14u) MAILBOX->status = program(MAILBOX->offset);
    else MAILBOX->status = 1;
    __asm volatile("dsb; bkpt #0");
    for (;;) __asm volatile("wfi");
}
