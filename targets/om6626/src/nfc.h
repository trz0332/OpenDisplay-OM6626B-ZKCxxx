#ifndef OD_OM6626_NFC_H
#define OD_OM6626_NFC_H

#include "od_port.h"

#define OD_NFC_SUB_DIAGNOSTICS 0x7fu

/* 手机碰一下要打开的页面；后面会拼上 "?n=ODxxxxxx"（本机 BLE 名字）。
 * 换域名/换路径只改这一处。 */
#ifndef OD_NFC_URI_BASE
#define OD_NFC_URI_BASE "https://tmall.52hengshan.com:10996/tag"
#endif

enum OdNfcStage {
    OD_NFC_NONE, OD_NFC_DISPLAY_BUSY, OD_NFC_CC_READ, OD_NFC_CC_FORMAT,
    OD_NFC_CC_READ_ONLY, OD_NFC_USER_READ, OD_NFC_LAYOUT, OD_NFC_TOO_LARGE,
    OD_NFC_PAYLOAD, OD_NFC_PRESERVE, OD_NFC_EEPROM_WRITE, OD_NFC_VERIFY_READ,
    OD_NFC_VERIFY_COMPARE, OD_NFC_DONE,
};

/* 调试可见：NDEF 是否已就位 / 失败时停在哪一步 / 实际写进去的 URL。 */
extern volatile uint8_t od_nfc_ok;
extern volatile uint8_t od_nfc_stage;
extern char od_nfc_url[96];

void od_nfc_command(const uint8_t *payload, size_t len, uint16_t capacity);
void od_nfc_reset(void);

/* 把本机的连接参数写进 NTAG 的 NDEF（URI 记录）。
 * 已有的内容相同就不写（避免 EEPROM 磨损）；有调试器连着时会跳过（SWD 占着引脚）。 */
void od_nfc_program(const uint8_t address[6]);

#endif
