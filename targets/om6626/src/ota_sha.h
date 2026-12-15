#ifndef OTA_SHA_H
#define OTA_SHA_H

#include <stdint.h>

#include "sha256.h"

/* The SDK's software SHA-256 (components/crypto/sha256.c) is built with
 * SHA256_LITTLE_ENDIAN=1 in the SDK header.  In that mode sha256_final()
 * writes the digest as a little-endian 256-bit value (the 32-byte digest is
 * reversed), not as the standard big-endian SHA-256 used by WebCrypto,
 * hashlib and the OTA protocol.  Convert once here so the app, bootloader and
 * all clients agree on the standard digest. */
static inline void ota_sha_final(SHA256_CTX *ctx, uint8_t out[32])
{
    uint8_t tmp[32];
    sha256_final(ctx, tmp);
#if SHA256_LITTLE_ENDIAN
    for (unsigned i = 0; i < 32; ++i)
        out[i] = tmp[31 - i];
#else
    for (unsigned i = 0; i < 32; ++i)
        out[i] = tmp[i];
#endif
}

#endif /* OTA_SHA_H */
