"""Check Cortex-M vectors and that both images write only the application slot."""

import struct
import sys
from pathlib import Path

FLASH_BASE = 0x404000
# Application slot: 312 KB. The last 12 KB of the old 324 KB slot
# (0x452000..0x454FFF) are reserved for the firmware's own image store, see
# IMG_STORE_ADDR in targets/om6626/src/protocol.c.
FLASH_END = 0x452000
RAM_BASE = 0x20000000
RAM_END = 0x20014000


def verify(image: bytes, ihex: str) -> None:
    if not __debug__:
        raise ValueError("Image verification requires Python assertions to be enabled")
    assert 8 <= len(image) <= FLASH_END - FLASH_BASE, "BIN outside application slot"
    stack, reset = struct.unpack_from("<II", image)
    assert RAM_BASE < stack <= RAM_END and stack % 8 == 0, "invalid stack pointer"
    assert reset & 1 and FLASH_BASE <= reset - 1 < FLASH_BASE + len(image), "invalid reset vector"

    reconstructed = bytearray(len(image))
    written = set()
    address_hi = None
    eof = False
    for line in ihex.splitlines():
        assert not eof and line.startswith(":"), "invalid Intel HEX record"
        record = bytes.fromhex(line[1:])
        count, address, kind = struct.unpack_from(">BHB", record)
        assert len(record) == count + 5 and sum(record) % 256 == 0, "invalid HEX checksum or length"
        data = record[4:-1]
        if kind == 4:
            assert count == 2 and address == 0, "invalid extended linear address"
            address_hi = int.from_bytes(data, "big") << 16
        elif kind == 0:
            assert address_hi is not None, "missing extended linear address"
            offset = address_hi + address - FLASH_BASE
            assert 0 <= offset and offset + count <= len(image), "HEX outside the BIN write range"
            for position in range(offset, offset + count):
                assert position not in written, "overlapping HEX records"
                written.add(position)
            reconstructed[offset : offset + count] = data
        elif kind == 1:
            assert count == 0 and address == 0, "invalid HEX end record"
            eof = True
        elif kind == 5:
            assert count == 4 and address == 0, "invalid HEX entry record"
            assert int.from_bytes(data, "big") == reset, "HEX entry differs from reset vector"
        else:
            raise ValueError(f"unexpected HEX record type {kind}")
    assert eof and reconstructed == image, "BIN and HEX differ"
    print(f"Verified {len(image)} bytes at 0x{FLASH_BASE:08x}, SP={stack:#010x}, reset={reset:#010x}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_text(encoding="ascii"))
