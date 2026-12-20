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

import contextlib
import fcntl
import json
import os
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from server.config import settings
from server.log import get_logger

logger = get_logger(__name__)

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


def _level(value: Any, top: int) -> int | None:
    """A 0..top reading. Garmin writes -1 or -2 for "too little data"."""
    number = _int(value)
    return number if number is not None and 0 <= number <= top else None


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
    _put(effect, "aerobic_message", _line(raw.get("aerobicTrainingEffectMessage")))
    _put(effect, "anaerobic_message", _line(raw.get("anaerobicTrainingEffectMessage")))
    if effect:
        out["training_effect"] = effect
    _put(out, "calories", _int(raw.get("calories")))
    _put(out, "vo2max", _num(raw.get("vO2MaxValue")))
    # Garmin's own load for the workout: Marlow sums it over 7 and 28 days
    # rather than inventing a measure (seen in `probe`, 2026-12-20).
    _put(out, "training_load", _num(raw.get("activityTrainingLoad")))
    _put(out, "gap_speed_mps", _num(raw.get("avgGradeAdjustedSpeed")))
    fastest: dict = {}
    for key, field in (("1k", "fastestSplit_1000"), ("mile", "fastestSplit_1609"), ("5k", "fastestSplit_5000")):
        _put(fastest, key, _num(raw.get(field)))
    if fastest:
        out["fastest_s"] = fastest
    if raw.get("isPR") is True or raw.get("pr") is True:
        out["pr"] = True
    _put(out, "norm_power_w", _int(raw.get("normPower")))
    power_zones = [_num(raw.get(f"powerTimeInZone_{i}")) for i in range(1, 6)]
    if any(z is not None for z in power_zones):
        out["power_zone_s"] = [z or 0.0 for z in power_zones]
    return out


# --- sleep --------------------------------------------------------------------

def _clock(local_ms: Any) -> str | None:
    """Garmin's "...TimestampLocal" is the local wall clock written as if it
    were UTC milliseconds. Dated: a bare small-hours bedtime filed under the wake date
    read as the wrong night in the first chat about it (2026-12-20)."""
    ms = _num(local_ms)
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M")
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
    # Breathing rate and sleep stress: early illness signals alongside
    # resting HR and HRV (2026-12-20).
    breathing: dict = {}
    for key, field in (("avg", "averageRespirationValue"), ("low", "lowestRespirationValue"),
                       ("high", "highestRespirationValue")):
        value = _num(raw.get(field))
        _put(breathing, key, value if value is not None and value > 0 else None)
    if breathing:
        out["breathing"] = breathing
    _put(out, "stress_avg", _level(raw.get("avgSleepStress"), 100))
    _put(out, "awake_count", _count(raw.get("awakeCount")))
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


def _group(item: dict, *path: str) -> dict:
    for key in path:
        item = item.get(key) if isinstance(item, dict) else None
    return item if isinstance(item, dict) else {}


def _count(value: Any) -> int | None:
    number = _int(value)
    return number if number is not None and number >= 0 else None


def summaries(raw: Any) -> dict[str, dict]:
    """The Personal API's daily summary groups a day's fields (movement,
    stress, bodyBattery...), as `shapes` showed it on Mike's box 2026-12-20;
    stress durations are in milliseconds."""
    days: dict[str, dict] = {}
    for item in _dated_items(raw, "data"):
        day: dict = {}
        _put(day, "steps", _count(_group(item, "movement", "steps").get("value")))
        _put(day, "floors", _count(_group(item, "movement", "floorsAscended").get("value")))
        calories = _group(item, "calories")
        _put(day, "active_kcal", _count(calories.get("burnedActive")))
        _put(day, "resting_kcal", _count(calories.get("burnedResting")))
        minutes = _group(item, "intensityMinutes")
        intensity: dict = {}
        _put(intensity, "moderate", _count(minutes.get("moderate")))
        _put(intensity, "vigorous", _count(minutes.get("vigorous")))
        if intensity:
            day["intensity_min"] = intensity
        _put(day, "resting_hr", _count(_group(item, "heartRate").get("restingValue")))
        raw_stress = _group(item, "stress")
        stress: dict = {}
        _put(stress, "avg", _level(raw_stress.get("avgLevel"), 100))
        _put(stress, "max", _level(raw_stress.get("maxLevel"), 100))
        for key, field in (("rest_min", "restDurationInMillis"), ("low_min", "lowStressDurationInMillis"),
                           ("medium_min", "mediumStressDurationInMillis"),
                           ("high_min", "highStressDurationInMillis")):
            millis = _count(raw_stress.get(field))
            _put(stress, key, None if millis is None else _minutes(millis / 1000))
        if stress:
            day["stress"] = stress
        raw_battery = _group(item, "bodyBattery")
        battery: dict = {}
        _put(battery, "high", _level(raw_battery.get("maxValue"), 100))
        _put(battery, "low", _level(raw_battery.get("minValue"), 100))
        _put(battery, "charged", _count(raw_battery.get("chargedValue")))
        _put(battery, "drained", _count(raw_battery.get("drainedValue")))
        if battery:
            day["body_battery"] = battery
        raw_breathing = _group(item, "respiration")
        breathing: dict = {}
        for key, field in (("avg", "avgValue"), ("low", "minValue"), ("high", "maxValue")):
            value = _count(raw_breathing.get(field))
            _put(breathing, key, value or None)
        if breathing:
            day["breathing"] = breathing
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
        # Garmin's own read of this person's normal range (2026-12-20).
        base = _group(item, "baseline")
        baseline: dict = {}
        _put(baseline, "low", _count(base.get("balancedLow")))
        _put(baseline, "high", _count(base.get("balancedUpper")))
        if baseline:
            night["baseline"] = baseline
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


# --- the store ------------------------------------------------------------------

# Activity fields read from the downloaded file rather than the list.
FROM_FILE = ("laps", "recovery_h")

KEEP_DAYS = 90

# Day fields averaged into a month once the day is past KEEP_DAYS:
# month key -> a path into the day record.
_MONTH_AVERAGES = (
    ("steps", ("steps",)),
    ("resting_hr", ("resting_hr",)),
    ("sleep_min", ("sleep", "asleep_min")),
    ("hrv", ("hrv", "last_night_avg")),
    ("stress", ("stress", "avg")),
    ("body_battery_high", ("body_battery", "high")),
    ("vo2max", ("vo2max",)),
)
# Averages a month keeps to one decimal, not a whole number: VO2 max is a
# long trend that moves in tenths (Mike, 2026-12-20).
_TENTHS = {"vo2max"}


def _dig(record: dict, path: tuple[str, ...]) -> float | None:
    value: Any = record
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return _num(value)


class Store:
    """One user's Garmin data, in one JSON file under the data dir (hidden
    from every turn, boundaries.SECRET_PATHS): `days` by local date,
    `activities` by Garmin's id, `months` past the detail window, and the
    sync's `state`. One lock: the sync loop, the tools and the clients'
    delete all come through here.

    `guard`, when given, is asked under the lock before every write: the
    module's store writes only while a Garmin key is set. So a pass still in
    flight when the clients' "turn off and delete" lands (which removes the
    key and the file under the same lock) can't write anything back."""

    def __init__(self, path: Path | None = None, guard: Callable[[], bool] | None = None) -> None:
        self._path = path
        self._guard = guard
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path or settings.data_dir / "garmin.json"

    @contextlib.contextmanager
    def _locked(self):
        """The thread lock, then an flock on a sidecar file: the server's
        sync loop and `python -m server.garmin backfill` are two processes
        writing one store."""
        with self._lock:
            lock_path = self.path.with_name(self.path.name + ".lock")
            lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                os.close(fd)

    def writable(self) -> bool:
        return self._guard is None or self._guard()

    def _read(self) -> dict:
        try:
            raw = json.loads(self.path.read_text())
        except FileNotFoundError:
            raw = {}
        except ValueError:
            logger.warning("garmin store is not valid JSON; starting empty")
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        for key in ("days", "activities", "months", "state", "folded"):
            if not isinstance(raw.get(key), dict):
                raw[key] = {}
        return raw

    def _write(self, data: dict) -> None:
        path = self.path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.unlink(missing_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, path)

    # --- days ---

    def put_day(self, day: str, fields: dict) -> None:
        if not fields:
            return
        with self._locked():
            if not self.writable():
                return
            data = self._read()
            data["days"].setdefault(day, {}).update(fields)
            self._write(data)

    def days(self, start: str, end: str, *, bookkeeping: bool = False) -> list[dict]:
        """Days within [start, end]. The sync's own marks (keys starting "_")
        only when asked for."""
        with self._locked():
            days = self._read()["days"]
        return [{"date": d, **{k: v for k, v in days[d].items() if bookkeeping or not k.startswith("_")}}
                for d in sorted(days) if start <= d <= end]

    # --- activities ---

    def has_activity(self, activity_id: int) -> bool:
        """Stored, or already folded into a month's sums."""
        with self._locked():
            data = self._read()
            return str(activity_id) in data["activities"] or str(activity_id) in data["folded"]

    def put_activity(self, record: dict) -> None:
        with self._locked():
            if not self.writable():
                return
            data = self._read()
            if str(record["id"]) in data["folded"]:
                return  # listed again (a second backfill): counted once already
            data["activities"][str(record["id"])] = record
            self._write(data)

    def refresh_activity(self, record: dict) -> None:
        """A stored activity's fields from a fresh listing, its laps kept. One
        already folded into a month stays folded."""
        with self._locked():
            if not self.writable():
                return
            data = self._read()
            old = data["activities"].get(str(record["id"]))
            if old is None:
                return
            # What came from the activity file, not the list, stays.
            fresh = {**record, **{k: old[k] for k in FROM_FILE if k in old}}
            if fresh != old:
                data["activities"][str(record["id"])] = fresh
                self._write(data)

    def oldest_activity(self) -> str | None:
        """The earliest date a stored or folded workout is from: how far back
        the workout history reaches. A folded one counts from its month."""
        with self._locked():
            data = self._read()
        dates = [a.get("start", "")[:10] for a in data["activities"].values() if a.get("start")]
        dates += [f"{month}-01" for month in data["folded"].values() if isinstance(month, str)]
        return min(dates, default=None)

    def activities(self, start: str, end: str) -> list[dict]:
        """Activities whose local start date is within [start, end]."""
        with self._locked():
            records = list(self._read()["activities"].values())
        chosen = [a for a in records if start <= a.get("start", "")[:10] <= end]
        return sorted(chosen, key=lambda a: a.get("start", ""))

    # --- state ---

    def state(self) -> dict:
        with self._locked():
            return dict(self._read()["state"])

    def update_state(self, **changes: Any) -> None:
        with self._locked():
            if not self.writable():
                return
            data = self._read()
            for key, value in changes.items():
                if value is None:
                    data["state"].pop(key, None)
                else:
                    data["state"][key] = value
            self._write(data)

    def counts(self) -> dict:
        with self._locked():
            data = self._read()
        return {"days": len(data["days"]), "activities": len(data["activities"]), "months": len(data["months"])}

    def wipe(self, also: Callable[[], None] | None = None) -> None:
        """Delete everything. `also` runs under the same lock first (turning
        off removes the key there, so no write can slip in between)."""
        with self._locked():
            if also is not None:
                also()
            self.path.unlink(missing_ok=True)

    # --- retention ---

    def fold(self, today: date) -> None:
        """Fold detail older than KEEP_DAYS into monthly sums. Sums and counts,
        not averages, are stored, so a month folded a day at a time ends up the
        same as one folded at once."""
        cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
        with self._locked():
            if not self.writable():
                return
            data = self._read()
            old_days = [d for d in data["days"] if d < cutoff]
            old_runs = [k for k, a in data["activities"].items() if a.get("start", "")[:10] < cutoff]
            if not old_days and not old_runs:
                return
            for day in old_days:
                record = data["days"].pop(day)
                month = data["months"].setdefault(day[:7], {"days": 0, "sums": {}, "workouts": {}})
                month["days"] += 1
                for key, path in _MONTH_AVERAGES:
                    value = _dig(record, path)
                    if value is not None:
                        total = month["sums"].setdefault(key, [0.0, 0])
                        total[0] += value
                        total[1] += 1
            for key in old_runs:
                record = data["activities"].pop(key)
                data["folded"][key] = record["start"][:7]
                month = data["months"].setdefault(record["start"][:7], {"days": 0, "sums": {}, "workouts": {}})
                kind = month["workouts"].setdefault(record.get("type", "unknown"), {"count": 0})
                kind["count"] += 1
                duration = _num(record.get("duration_s"))
                distance = _num(record.get("distance_m"))
                if duration:
                    kind["duration_s"] = kind.get("duration_s", 0.0) + duration
                if distance:
                    kind["distance_m"] = kind.get("distance_m", 0.0) + distance
                if duration and distance:
                    kind["paced_s"] = kind.get("paced_s", 0.0) + duration
                    kind["paced_m"] = kind.get("paced_m", 0.0) + distance
                for field in ("avg_cadence_spm", "avg_step_m"):
                    value = _num(record.get(field))
                    if value is not None and duration:
                        kind[field + "_x_s"] = kind.get(field + "_x_s", 0.0) + value * duration
                        kind[field + "_s"] = kind.get(field + "_s", 0.0) + duration
            self._write(data)

    def months(self, start: str, end: str) -> list[dict]:
        """Monthly summaries for months "YYYY-MM" within [start, end]."""
        with self._locked():
            months = self._read()["months"]
        out = []
        for key in sorted(months):
            if not start <= key <= end:
                continue
            month = months[key]
            avg = {name: round(total / count, 1) if name in _TENTHS else int(round(total / count))
                   for name, (total, count) in month.get("sums", {}).items() if count}
            workouts = {}
            for kind, w in sorted(month.get("workouts", {}).items()):
                summary: dict = {"count": w["count"]}
                for field in ("duration_s", "distance_m"):
                    if field in w:
                        summary[field] = round(w[field], 1)
                if w.get("paced_m"):
                    summary["avg_pace_s_per_km"] = round(w["paced_s"] / (w["paced_m"] / 1000), 1)
                if w.get("avg_cadence_spm_s"):
                    summary["avg_cadence_spm"] = round(w["avg_cadence_spm_x_s"] / w["avg_cadence_spm_s"], 1)
                if w.get("avg_step_m_s"):
                    summary["avg_step_m"] = round(w["avg_step_m_x_s"] / w["avg_step_m_s"], 3)
                workouts[kind] = summary
            out.append({"month": key, "days": month.get("days", 0), "avg": avg, "workouts": workouts})
        return out


def _key_set() -> bool:
    from server import garmin

    return garmin.key_path().exists()


store = Store(guard=_key_set)
