"""What the box keeps from Garmin (docs/tasks/garmin-sync.md, "Scope: the
safe list").

The functions at the top turn one Garmin answer into the fields the box keeps,
and nothing else: this is where the safe list is enforced on the data, as
`garmin.ALLOWED` enforces it on the endpoints. Each reads only named fields,
so a field Garmin adds later is dropped by default, and none raises on a
shape it doesn't expect (it gives nothing instead, and the sync logs that).

LOCATION IS TOWN LEVEL. An activity keeps its start point rounded to one
decimal (about 10 km), as the phone's location is kept on disk
(server/location.py, DISK_DECIMALS), and the place name Garmin gives. The end
point, the GPS track and the owner's name and profile are never kept.

Field names were read from the probe on Mike's account (2026-12-19) and
Garmin's own client. The ones the probe did not open up (inside the daily
summary and HRV answers) are Garmin Connect's usual names; a mismatch shows
as "no fields recognised" in the sync log, not as wrong numbers.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

LOCATION_DECIMALS = 1
MAX_PLACE_CHARS = 80

_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\[\]]")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    number = _num(value)
    return None if number is None else int(round(number))


def _put(out: dict, key: str, value: Any) -> None:
    if value is not None:
        out[key] = value


def _line(value: Any) -> str | None:
    """Text someone typed (a place name), on one short line with no brackets,
    so it can't pose as a line or a block of its own in a tool's answer."""
    if not isinstance(value, str):
        return None
    text = " ".join(_UNSAFE.sub(" ", value).split())[:MAX_PLACE_CHARS].strip()
    return text or None


def _date(value: Any) -> str | None:
    return value if isinstance(value, str) and _DATE.match(value) else None


# --- activities ---------------------------------------------------------------

def activity(raw: Any) -> dict | None:
    """One activity from the activity list, or None if it has no id or start."""
    if not isinstance(raw, dict):
        return None
    activity_id = raw.get("activityId")
    start = raw.get("startTimeLocal")
    if not isinstance(activity_id, int) or isinstance(activity_id, bool) or not isinstance(start, str):
        return None
    try:
        start_iso = datetime.fromisoformat(start.replace(" ", "T")).isoformat(timespec="seconds")
    except ValueError:
        return None
    kind = raw.get("activityType")
    type_key = kind.get("typeKey") if isinstance(kind, dict) else None
    out: dict = {"id": activity_id, "type": _line(type_key) or "unknown", "start": start_iso}
    _put(out, "place", _line(raw.get("locationName")))
    lat, lon = _num(raw.get("startLatitude")), _num(raw.get("startLongitude"))
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        out["lat"], out["lon"] = round(lat, LOCATION_DECIMALS), round(lon, LOCATION_DECIMALS)
    _put(out, "duration_s", _num(raw.get("duration")))
    _put(out, "moving_s", _num(raw.get("movingDuration")))
    _put(out, "distance_m", _num(raw.get("distance")))
    _put(out, "avg_hr", _int(raw.get("averageHR")))
    _put(out, "max_hr", _int(raw.get("maxHR")))
    _put(out, "avg_cadence_spm", _num(raw.get("averageRunningCadenceInStepsPerMinute")))
    _put(out, "max_cadence_spm", _num(raw.get("maxRunningCadenceInStepsPerMinute")))
    stride_cm = _num(raw.get("avgStrideLength"))
    if stride_cm:
        out["avg_step_m"] = round(stride_cm / 100, 3)
    _put(out, "avg_speed_mps", _num(raw.get("averageSpeed")))
    _put(out, "elev_gain_m", _num(raw.get("elevationGain")))
    _put(out, "elev_loss_m", _num(raw.get("elevationLoss")))
    _put(out, "avg_power_w", _int(raw.get("avgPower")))
    zones = [_num(raw.get(f"hrTimeInZone_{i}")) for i in range(1, 6)]
    if any(z is not None for z in zones):
        out["hr_zone_s"] = [z or 0.0 for z in zones]
    effect: dict = {}
    _put(effect, "aerobic", _num(raw.get("aerobicTrainingEffect")))
    _put(effect, "anaerobic", _num(raw.get("anaerobicTrainingEffect")))
    _put(effect, "label", _line(raw.get("trainingEffectLabel")))
    if effect:
        out["training_effect"] = effect
    _put(out, "calories", _int(raw.get("calories")))
    _put(out, "vo2max", _num(raw.get("vO2MaxValue")))
    return out


# --- sleep --------------------------------------------------------------------

def _clock(local_ms: Any) -> str | None:
    """Garmin's "...TimestampLocal" is the local wall clock written as if it
    were UTC milliseconds."""
    ms = _num(local_ms)
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%H:%M")
    except (OverflowError, OSError, ValueError):
        return None


def _minutes(seconds: Any) -> int | None:
    value = _num(seconds)
    return None if value is None else int(round(value / 60))


def sleep(raw: Any) -> dict | None:
    """One night, or None when Garmin has none for the date (yet)."""
    if not isinstance(raw, dict):
        return None
    asleep = _minutes(raw.get("sleepTimeSeconds"))
    if not asleep:
        return None
    out: dict = {}
    _put(out, "bed", _clock(raw.get("sleepStartTimestampLocal")))
    _put(out, "wake", _clock(raw.get("sleepEndTimestampLocal")))
    out["asleep_min"] = asleep
    for key, field in (("deep_min", "deepSleepSeconds"), ("light_min", "lightSleepSeconds"),
                       ("rem_min", "remSleepSeconds"), ("awake_min", "awakeSleepSeconds")):
        _put(out, key, _minutes(raw.get(field)))
    scores = raw.get("sleepScores")
    overall = scores.get("overall") if isinstance(scores, dict) else None
    if isinstance(overall, dict):
        _put(out, "score", _int(overall.get("value")))
    return out


# --- all-day heart rate -------------------------------------------------------

def _offset_seconds(raw: dict) -> float | None:
    """Local minus GMT for the day, from the answer's own two start stamps."""
    try:
        local = datetime.fromisoformat(str(raw["startTimestampLocal"]))
        gmt = datetime.fromisoformat(str(raw["startTimestampGMT"]))
    except (KeyError, ValueError):
        return None
    return (local - gmt).total_seconds()


def heart_rate(raw: Any) -> dict:
    """Resting HR and hourly [min, average, max] in local hours ("07")."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    _put(out, "resting_hr", _int(raw.get("restingHeartRate")))
    samples = raw.get("heartRateValues")
    offset = _offset_seconds(raw)
    if isinstance(samples, list) and offset is not None:
        hours: dict[str, list[float]] = {}
        for sample in samples:
            if not (isinstance(sample, list) and len(sample) >= 2):
                continue
            ms, bpm = _num(sample[0]), _num(sample[1])
            if ms is None or bpm is None or not 20 <= bpm <= 250:
                continue
            try:
                hour = datetime.fromtimestamp(ms / 1000 + offset, timezone.utc).strftime("%H")
            except (OverflowError, OSError, ValueError):
                continue
            hours.setdefault(hour, []).append(bpm)
        if hours:
            out["hr_hourly"] = {
                h: [int(min(v)), int(round(sum(v) / len(v))), int(max(v))] for h, v in sorted(hours.items())
            }
    return out


# --- daily summaries, HRV, VO2 max ---------------------------------------------

def _dated_items(raw: Any, *keys: str) -> list[dict]:
    """The per-date objects in an answer: a list of them, one of them, or
    either under one of `keys`."""
    for key in keys:
        if isinstance(raw, dict) and key in raw:
            raw = raw[key]
            break
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict) and _date(item.get("calendarDate"))]


def summaries(raw: Any) -> dict[str, dict]:
    days: dict[str, dict] = {}
    for item in _dated_items(raw, "data"):
        day: dict = {}
        _put(day, "steps", _int(item.get("totalSteps")))
        _put(day, "floors", _int(item.get("floorsAscended")))
        _put(day, "active_kcal", _int(item.get("activeKilocalories")))
        _put(day, "resting_kcal", _int(item.get("bmrKilocalories")))
        intensity: dict = {}
        _put(intensity, "moderate", _int(item.get("moderateIntensityMinutes")))
        _put(intensity, "vigorous", _int(item.get("vigorousIntensityMinutes")))
        if intensity:
            day["intensity_min"] = intensity
        _put(day, "resting_hr", _int(item.get("restingHeartRate")))
        stress: dict = {}
        _put(stress, "avg", _int(item.get("averageStressLevel")))
        _put(stress, "max", _int(item.get("maxStressLevel")))
        for key, field in (("rest_min", "restStressDuration"), ("low_min", "lowStressDuration"),
                           ("medium_min", "mediumStressDuration"), ("high_min", "highStressDuration")):
            _put(stress, key, _minutes(item.get(field)))
        if stress:
            day["stress"] = stress
        battery: dict = {}
        for key, field in (("high", "bodyBatteryHighestValue"), ("low", "bodyBatteryLowestValue"),
                           ("charged", "bodyBatteryChargedValue"), ("drained", "bodyBatteryDrainedValue")):
            _put(battery, key, _int(item.get(field)))
        if battery:
            day["body_battery"] = battery
        if day:
            days[item["calendarDate"]] = day
    return days


def hrv(raw: Any) -> dict[str, dict]:
    nights: dict[str, dict] = {}
    for item in _dated_items(raw, "hrvSummaries", "hrvSummary"):
        night: dict = {}
        _put(night, "last_night_avg", _int(item.get("lastNightAvg")))
        _put(night, "weekly_avg", _int(item.get("weeklyAvg")))
        _put(night, "status", _line(item.get("status")))
        if night:
            nights[item["calendarDate"]] = night
    return nights


def vo2max(raw: Any) -> dict[str, float]:
    values: dict[str, float] = {}
    if not isinstance(raw, list):
        return values
    for item in raw:
        generic = item.get("generic") if isinstance(item, dict) else None
        if not isinstance(generic, dict) or not _date(generic.get("calendarDate")):
            continue
        value = _num(generic.get("vo2MaxPreciseValue"))
        if value is None:
            value = _num(generic.get("vo2MaxValue"))
        if value is not None:
            values[generic["calendarDate"]] = value
    return values
