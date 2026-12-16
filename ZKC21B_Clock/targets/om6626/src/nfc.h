#ifndef OD_OM6626_NFC_H
#define OD_OM6626_NFC_H

#include "od_port.h"

#define OD_NFC_SUB_DIAGNOSTICS 0x7fu

enum OdNfcStage {
    OD_NFC_NONE, OD_NFC_DISPLAY_BUSY, OD_NFC_CC_READ, OD_NFC_CC_FORMAT,
    OD_NFC_CC_READ_ONLY, OD_NFC_USER_READ, OD_NFC_LAYOUT, OD_NFC_TOO_LARGE,
    OD_NFC_PAYLOAD, OD_NFC_PRESERVE, OD_NFC_EEPROM_WRITE, OD_NFC_VERIFY_READ,
    OD_NFC_VERIFY_COMPARE, OD_NFC_DONE,
};

void od_nfc_command(const uint8_t *payload, size_t len, uint16_t capacity);
void od_nfc_reset(void);

#endif
