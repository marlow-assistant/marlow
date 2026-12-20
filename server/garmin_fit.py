"""Lap summaries from a Garmin activity's original FIT file
(docs/tasks/garmin-sync.md).

The file comes from Garmin's Personal API and holds the run second by second,
GPS track included. The box keeps only what this returns: per lap, duration,
distance, pace, heart rate, cadence, step length and power. The file itself
is dropped once this has read it, so no route is ever stored.

Hand-written rather than a FIT library: the format is a simple record stream,
the parser needs one message type, and a dependency that holds a user's raw
health file is one more thing to vet. Field numbers and scales are from the
published FIT profile (message 19, `lap`).

Running cadence in FIT is strides per minute (one per foot pair); Garmin's
apps show steps per minute, twice that. `total_cycles` counts strides too, so
the average step length is distance / (2 * strides): Garmin's "stride length"
in its apps is this per-step figure.
"""
from __future__ import annotations

import io
import struct
import zipfile

LAP = 19

# Field number -> (key, divisor). Integers stay integers where divisor is None.
_FIELDS = {
    7: ("elapsed_s", 1000),
    8: ("moving_s", 1000),
    9: ("distance_m", 100),
    13: ("_avg_speed", 1000),       # older files: 16-bit speed
    110: ("_enhanced_speed", 1000),  # newer files: 32-bit speed, preferred
    15: ("avg_hr", None),
    16: ("max_hr", None),
    17: ("_cadence", None),
    80: ("_fractional_cadence", 128),
    19: ("avg_power_w", None),
    10: ("_strides", None),
}

# FIT base type (low 5 bits) -> (struct code, the "no value" filler).
_BASE = {
    0x00: ("B", 0xFF), 0x01: ("b", 0x7F), 0x02: ("B", 0xFF), 0x0A: ("B", 0x00),
    0x03: ("h", 0x7FFF), 0x04: ("H", 0xFFFF), 0x0B: ("H", 0x0000),
    0x05: ("i", 0x7FFFFFFF), 0x06: ("I", 0xFFFFFFFF), 0x0C: ("I", 0x00000000),
}

MAX_BYTES = 20 * 1024 * 1024
MAX_LAPS = 500


class FitError(ValueError):
    """The file isn't a FIT file this parser can read."""


def unzip(blob: bytes) -> bytes:
    """The FIT file from Garmin's download (a ZIP), or the bytes as they are."""
    if blob[:2] != b"PK":
        return blob
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = [i for i in zf.infolist() if i.filename.lower().endswith(".fit")]
            if not names:
                raise FitError("no .fit file in the download")
            if names[0].file_size > MAX_BYTES:
                raise FitError("the activity file is too large")
            return zf.read(names[0])
    except zipfile.BadZipFile:
        raise FitError("the download isn't a valid ZIP") from None


def _value(raw: bytes, base: int, big: bool) -> int | None:
    spec = _BASE.get(base & 0x1F)
    if spec is None or struct.calcsize(spec[0]) != len(raw):
        return None
    value = struct.unpack((">" if big else "<") + spec[0], raw)[0]
    return None if value == spec[1] else value


def _lap(fields: dict[str, int], number: int) -> dict:
    out: dict = {"lap": number}
    for key in ("elapsed_s", "moving_s", "distance_m"):
        if key in fields:
            out[key] = round(fields[key], 1)
    speed = fields.get("_enhanced_speed", fields.get("_avg_speed"))
    if speed is not None:
        out["avg_speed_mps"] = round(speed, 3)
    for key in ("avg_hr", "max_hr"):
        if key in fields:
            out[key] = fields[key]
    if "_cadence" in fields:
        out["avg_cadence_spm"] = round((fields["_cadence"] + fields.get("_fractional_cadence", 0)) * 2, 1)
    if "avg_power_w" in fields:
        out["avg_power_w"] = fields["avg_power_w"]
    strides, distance = fields.get("_strides"), fields.get("distance_m")
    if strides and distance:
        out["avg_step_m"] = round(distance / (2 * strides), 3)
    return out


def _messages(data: bytes, wanted: int):
    """Each data message numbered `wanted`, as [(field number, bytes, base
    type)] and its byte order. Raises FitError on a file it can't walk."""
    data = unzip(data)
    if len(data) < 12 or data[8:12] != b".FIT":
        raise FitError("not a FIT file")
    header = data[0]
    size = struct.unpack_from("<I", data, 4)[0]
    end = min(header + size, len(data))
    pos = header
    defs: dict[int, tuple[int, bool, list[tuple[int, int, int]], int]] = {}
    try:
        while pos < end:
            record = data[pos]
            pos += 1
            if record & 0x80:  # compressed timestamp header: a data message
                local, is_def, has_dev = (record >> 5) & 0x3, False, False
            else:
                local, is_def, has_dev = record & 0x0F, bool(record & 0x40), bool(record & 0x20)
            if is_def:
                big = data[pos + 1] == 1
                gnum = struct.unpack_from(">H" if big else "<H", data, pos + 2)[0]
                count = data[pos + 4]
                pos += 5
                fields = [tuple(data[pos + 3 * i: pos + 3 * i + 3]) for i in range(count)]
                pos += 3 * count
                dev_size = 0
                if has_dev:
                    dev_count = data[pos]
                    pos += 1
                    dev_size = sum(data[pos + 3 * i + 1] for i in range(dev_count))
                    pos += 3 * dev_count
                defs[local] = (gnum, big, fields, dev_size)
                continue
            if local not in defs:
                raise FitError("data before its definition")
            gnum, big, fields, dev_size = defs[local]
            if gnum == wanted:
                values, p = [], pos
                for num, size_, base in fields:
                    values.append((num, data[p:p + size_], base))
                    p += size_
                yield values, big
            pos += sum(f[1] for f in fields) + dev_size
    except (IndexError, struct.error):
        raise FitError("the FIT file is truncated") from None
    if pos > end:
        raise FitError("the FIT file is truncated")


def laps(data: bytes) -> list[dict]:
    """Every lap in the file, in order. Raises FitError on a file it can't
    walk; a field missing or holding FIT's "no value" filler is left out."""
    out: list[dict] = []
    for fields, big in _messages(data, LAP):
        values: dict[str, float] = {}
        for num, raw, base in fields:
            if num in _FIELDS:
                value = _value(raw, base, big)
                if value is not None:
                    key, divisor = _FIELDS[num]
                    values[key] = value / divisor if divisor else value
        out.append(_lap(values, len(out) + 1))
        if len(out) > MAX_LAPS:
            raise FitError("too many laps")
    return out


def raw_fields(data: bytes, message: int) -> list[dict[int, int]]:
    """Each `message` in the file as {field number: raw value}, fillers left
    out. For `python -m server.garmin probe` only: message 140 is
    undocumented (VO2 max, recovery time), so its fields are matched by hand
    against what the watch showed (2026-12-20)."""
    out = []
    for fields, big in _messages(data, message):
        values = {num: v for num, raw, base in fields if (v := _value(raw, base, big)) is not None}
        out.append(values)
    return out


# Undocumented message 140 and its recovery-time field. Matched by hand on
# Mike's account (2026-12-20) with `probe`: in the same message, field 4 held
# the run's aerobic training effect x10 and field 7 its VO2 max in Garmin's
# fixed point (/65536 x 3.5), both exactly as the activity list gave them;
# field 9 held a plausible recovery time in minutes.
PHYSIOLOGY = 140
RECOVERY_FIELD = 9
# Garmin's watch shows at most four days; anything past a week is not this.
MAX_RECOVERY_MINUTES = 7 * 24 * 60


def recovery_minutes(data: bytes) -> int | None:
    """The watch's recovery time for the activity, in minutes, or None."""
    for fields in raw_fields(data, PHYSIOLOGY):
        value = fields.get(RECOVERY_FIELD)
        if isinstance(value, int) and 0 < value <= MAX_RECOVERY_MINUTES:
            return value
    return None
