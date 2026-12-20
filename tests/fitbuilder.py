"""Build small synthetic FIT files for tests (tests/test_garmin_fit.py and the
sync tests). Only what the parser reads: definition and data messages, the
compressed-timestamp header, developer fields, either byte order. Values are
made up; nothing here comes from a real device."""
from __future__ import annotations

import struct

# FIT base types used here: (base type byte, struct code, size).
U8 = (0x02, "B", 1)
U16 = (0x84, "H", 2)
U32 = (0x86, "I", 4)
STR8 = (0x07, "8s", 8)


class FitBuilder:
    def __init__(self, big_endian: bool = False) -> None:
        self.big = big_endian
        self.body = bytearray()
        self._defs: dict[int, list[tuple[int, tuple]]] = {}
        self._dev: dict[int, list[tuple[int, int, int]]] = {}

    @property
    def _order(self) -> str:
        return ">" if self.big else "<"

    def define(self, local: int, gnum: int, fields: list[tuple[int, tuple]],
               dev: list[tuple[int, int, int]] | None = None) -> "FitBuilder":
        header = 0x40 | local | (0x20 if dev else 0)
        self.body += bytes([header, 0, 1 if self.big else 0])
        self.body += struct.pack(self._order + "H", gnum) + bytes([len(fields)])
        for num, (base, _, size) in fields:
            self.body += bytes([num, size, base])
        if dev:
            self.body += bytes([len(dev)]) + b"".join(bytes(d) for d in dev)
        self._defs[local] = fields
        self._dev[local] = dev or []
        return self

    def data(self, local: int, *values, compressed: bool = False, dev_bytes: bytes = b"") -> "FitBuilder":
        header = (0x80 | (local << 5) | 3) if compressed else local
        self.body += bytes([header])
        for (_, (_, code, _)), value in zip(self._defs[local], values):
            self.body += struct.pack(self._order + code, value)
        self.body += dev_bytes
        return self

    def build(self) -> bytes:
        header = bytes([14, 0x20]) + struct.pack("<H", 2100) + struct.pack("<I", len(self.body)) + b".FIT" + b"\0\0"
        return header + bytes(self.body) + b"\0\0"


INVALID_U8 = 0xFF
INVALID_U16 = 0xFFFF
INVALID_U32 = 0xFFFFFFFF

# lap (19) fields the parser reads, in the order the helpers below write them.
LAP_FIELDS = [
    (254, U16),  # message_index
    (7, U32),    # total_elapsed_time, ms
    (8, U32),    # total_timer_time, ms
    (9, U32),    # total_distance, cm
    (110, U32),  # enhanced_avg_speed, mm/s
    (15, U8),    # avg_heart_rate
    (16, U8),    # max_heart_rate
    (17, U8),    # avg_cadence, strides/min
    (80, U8),    # avg_fractional_cadence, 1/128
    (19, U16),   # avg_power, W
    (10, U32),   # total_cycles, strides
]


def run_with_laps(laps: list[tuple], *, big_endian: bool = False, with_record: bool = True,
                  recovery_min: int | None = None) -> bytes:
    """A run: file_id, some per-second records (one compressed, one carrying a
    developer field), then the laps. Each lap is a LAP_FIELDS tuple without
    message_index."""
    b = FitBuilder(big_endian)
    b.define(0, 0, [(0, U8)]).data(0, 4)  # file_id: type activity
    if with_record:
        b.define(1, 207, [(3, U8)]).data(1, 0)  # developer_data_id
        b.define(2, 206, [(0, U8), (1, U8), (2, U8), (3, STR8)]).data(2, 0, 0, 0x84, b"Power\0\0\0")
        b.define(3, 20, [(253, U32), (3, U8), (4, U8)], dev=[(0, 2, 0)])
        for i in range(3):
            b.data(3, 1000 + i, 150, 85, dev_bytes=struct.pack("<H", 250))
        b.data(3, 1003, 151, 86, compressed=True, dev_bytes=struct.pack("<H", 251))
    b.define(0, 19, LAP_FIELDS)  # reuse local 0 for laps: redefinition must work
    for i, lap in enumerate(laps):
        b.data(0, i, *lap)
    if recovery_min is not None:
        # Undocumented message 140, as a real run file carries it (field
        # numbers matched on Mike's account, 2026-12-20; values invented):
        # 4 aerobic training effect x10, 7 VO2 max fixed-point, 9 recovery
        # time in minutes.
        b.define(4, 140, [(4, U8), (7, U32), (9, U16)]).data(4, 31, 840_000, recovery_min)
    return b.build()
