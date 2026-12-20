"""The Garmin sync (docs/tasks/garmin-sync.md, "The sync").

A loop in the server process, like the to-do reminders: every few minutes it
asks whether a pass is due, and a pass is due every half hour inside the
user's "Your day" (server/preferences.py), never overnight (Mike,
2026-12-19; half-hourly from 2026-12-20, after a ~200-call backfill drew no
429). Not
a turn and not an agent tool: Marlow only ever reads what a pass stored.

SPARING BY DESIGN. Garmin's terms reserve the right to rate-limit, and a
limited account is worse than a late run. A quiet pass is one call, the
activity list since the newest activity's day, plus last night's sleep until
it has landed. A new run adds one file download, once. A finished day is
fetched once, the next morning, with range calls where Garmin has them. A
pass stops at `budget` calls and the next one carries on. A 429 stops the
sync until the user's midnight; a 401 stops it until a new key is added.
Nothing is retried within a pass.

Freshness is bounded by the watch: nothing reaches Garmin until the watch
syncs to the phone's Garmin Connect app, so polling faster buys nothing.
"""
from __future__ import annotations

import asyncio
import hashlib
import threading
import time
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any, Callable

from server import garmin, garmin_fit, garmin_store
from server.log import get_logger
from server.preferences import minutes

logger = get_logger(__name__)

INTERVAL_MINUTES = 30
TICK_SECONDS = 300
FIRST_SYNC_DAYS = 7
MAX_CALLS_PER_PASS = 40
# Range calls ask for at most this many days at once.
MAX_RANGE_DAYS = 28
PAGE = 100
# `python -m server.garmin backfill`: one deliberate run, paced.
BACKFILL_BUDGET = 400
# One call every 2 s drew no 429 over ~200 calls (Mike's box, 2026-12-20);
# Garmin publishes no limit, so half as slow again (Mike's call).
BACKFILL_PACE_SECONDS = 3.0


# The longest a backfill can run: every pass's budget at its pace, plus an
# hour. A mark older than this was left by one killed outright (a reboot),
# which no handler can clear (review, 2026-12-20).
BACKFILL_MAX_SECONDS = 10 * BACKFILL_BUDGET * BACKFILL_PACE_SECONDS + 3600


def backfilling(state: dict, now: datetime) -> str | None:
    """When the running backfill started, or None: none, or a stale mark."""
    started = _parse(state.get("backfilling"))
    if started is None or (now - started).total_seconds() > BACKFILL_MAX_SECONDS:
        return None
    return state["backfilling"]


class _OverBudget(Exception):
    pass


class _TurnedOff(Exception):
    """The store stopped taking writes mid-pass: Garmin was turned off."""


class _Counted:
    """The client, counting calls against the pass's budget."""

    def __init__(self, client: Any, budget: int, pace: float, sleep: Callable[[float], None],
                 store: garmin_store.Store) -> None:
        self._client, self._left, self._pace, self._sleep = client, budget, pace, sleep
        self._store = store
        self.used = 0

    def _spend(self) -> None:
        if not self._store.writable():
            raise _TurnedOff()
        if self._left <= 0:
            raise _OverBudget()
        if self.used and self._pace:
            self._sleep(self._pace)
        self._left -= 1
        self.used += 1

    def get_json(self, path: str, params: dict | None = None) -> Any:
        self._spend()
        return self._client.get_json(path, params)

    def download(self, activity_id: int) -> bytes:
        self._spend()
        return self._client.download(activity_id)


def _parse(stamp: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(stamp) if isinstance(stamp, str) else None
    except ValueError:
        return None


def _in_day(now_local: datetime, day: tuple[str, str]) -> bool:
    start, end = minutes(day[0]), minutes(day[1])
    at = now_local.hour * 60 + now_local.minute
    if start <= end:
        return start <= at < end
    return at >= start or at < end  # a day that ends after midnight


def due(now: datetime, zone: tzinfo, day: tuple[str, str], state: dict, *, briefing: bool = False) -> bool:
    """A pass is due. `briefing`: one asked for just before a briefing turn,
    which may be before "Your day" starts; every other stop still holds."""
    if state.get("error") == "key_rejected":
        return False
    paused = _parse(state.get("paused_until"))
    if paused and now < paused:
        return False
    if not briefing and not _in_day(now.astimezone(zone), day):
        return False
    # A backfill is asking Garmin already, at its own slow pace, and reads
    # and writes the same resume marks.
    if backfilling(state, now):
        return False
    last = _parse(state.get("last_check"))
    return last is None or now - last >= timedelta(minutes=INTERVAL_MINUTES)


def _is_run(record: dict) -> bool:
    return "running" in record.get("type", "")


def _activities(client: _Counted, store: garmin_store.Store, since: str, today: date, offset: int = 0) -> None:
    """New activities since `since`, laps for recent runs, a page at a time.
    A pass cut short by its budget leaves `activities_resume` in the state,
    and the next pass carries on from that page. Garmin lists newest first,
    so activities added meanwhile shift the pages down: an overlap, which
    `has_activity` skips, never a gap."""
    keep_laps_from = (today - timedelta(days=garmin_store.KEEP_DAYS)).isoformat()
    newest = store.state().get("newest_activity")
    while True:
        page = client.get_json("/activitylist-service/activities/search/activities",
                               {"start": offset, "limit": PAGE, "startDate": since, "endDate": today.isoformat()})
        page = page if isinstance(page, list) else []
        for raw in page:
            record = garmin_store.activity(raw)
            if record is None:
                continue
            if newest is None or record["start"] > newest:
                newest = record["start"]
                store.update_state(newest_activity=newest)
            if store.has_activity(record["id"]):
                # Known: refresh what the list says (fields added later reach
                # it), keep the laps, download nothing (2026-12-20).
                store.refresh_activity(record)
                continue
            # Every recent workout's file, for the watch's recovery time: a
            # whole-body figure it updates after any workout it records,
            # strength included. Laps for runs only (Mike, 2026-12-20).
            if record["start"][:10] >= keep_laps_from:
                try:
                    blob = client.download(record["id"])
                    if _is_run(record):
                        record["laps"] = garmin_fit.laps(blob)
                    recovery = garmin_fit.recovery_minutes(blob)
                    if recovery is not None:
                        record["recovery_h"] = round(recovery / 60, 1)
                except garmin_fit.FitError as e:
                    logger.warning("garmin: activity %s file unreadable: %s", record["id"], e)
                except (garmin.NotFound, garmin.Refused) as e:
                    # Imported from another app (Apple Health), with no file
                    # of its own: kept from the list, and never asked again.
                    logger.info("garmin: activity %s has no file (%s)", record["id"], e)
            store.put_activity(record)
        if len(page) < PAGE:
            store.update_state(activities_resume=None)
            return
        offset += PAGE
        store.update_state(activities_resume={"since": since, "offset": offset})


def _refusable(client: _Counted, path: str, params: dict | None = None) -> Any:
    """A wellness call Garmin may refuse for good (a watch without HRV): no
    data for it, and the rest of the pass carries on (review, 2026-12-20)."""
    try:
        return client.get_json(path, params)
    except garmin.Refused as e:
        logger.info("garmin: %s; carrying on without it", e)
        return None


def _sleep_for(client: _Counted, store: garmin_store.Store, day: str) -> None:
    existing = store.days(day, day)
    if existing and "sleep" in existing[0]:
        return
    night = garmin_store.sleep(_refusable(client, "/sleep-service/sleep/dailySleep", {"date": day}))
    if night:
        store.put_day(day, {"sleep": night})
        # The date only, never a value: when a night reaches the box, so
        # "did it land before the morning brief?" can be read from the log.
        logger.info("garmin: night of %s stored", day)


def _wellness(client: _Counted, store: garmin_store.Store, first: date, last: date) -> None:
    """Finish the days first..last. Records progress a day at a time."""
    # Oldest first, a chunk at a time: the next pass carries on from here.
    last = min(last, first + timedelta(days=MAX_RANGE_DAYS - 1))
    a, b = first.isoformat(), last.isoformat()
    for day, fields in garmin_store.summaries(
            _refusable(client, "/usersummary-service/v2/dailysummaries", {"startDate": a, "endDate": b})).items():
        if a <= day <= b:
            store.put_day(day, fields)
    for day, fields in garmin_store.hrv(_refusable(client, f"/hrv-service/hrv/daily/{a}/{b}")).items():
        if a <= day <= b:
            store.put_day(day, {"hrv": fields})
    for day, value in garmin_store.vo2max(_refusable(client, f"/metrics-service/metrics/maxmet/daily/{a}/{b}")).items():
        if a <= day <= b:
            store.put_day(day, {"vo2max": value})
    day = first
    while day <= last:
        iso = day.isoformat()
        existing = store.days(iso, iso, bookkeeping=True)
        if not (existing and "_hr" in existing[0]):
            fields = garmin_store.heart_rate(
                _refusable(client, "/wellness-service/wellness/dailyHeartRate", {"date": iso}))
            # `_hr` marks the day as asked, data or not, so a pass cut short by
            # its budget never asks for the same day twice.
            store.put_day(iso, {**fields, "_hr": True})
        _sleep_for(client, store, iso)
        store.update_state(wellness_through=iso)
        day += timedelta(days=1)


def _next_midnight(now: datetime, zone: tzinfo) -> datetime:
    local = now.astimezone(zone)
    midnight = datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    return midnight.astimezone(timezone.utc)


def run_pass(client: Any, store: garmin_store.Store, now: datetime, zone: tzinfo, *,
             budget: int = MAX_CALLS_PER_PASS, activities_since: str | None = None,
             wellness_since: str | None = None, pace: float = 0.0,
             sleep: Callable[[float], None] = time.sleep) -> None:
    """One pass. Never raises for Garmin's answers: the outcome is in the
    store's state, which the clients and the tools report."""
    today = now.astimezone(zone).date()
    state = store.state()
    counted = _Counted(client, budget, pace, sleep, store)
    store.update_state(last_check=now.isoformat())
    try:
        newest = state.get("newest_activity")
        resume = state.get("activities_resume")
        if activities_since:
            _activities(counted, store, activities_since, today)
        elif isinstance(resume, dict) and isinstance(resume.get("since"), str) and isinstance(resume.get("offset"), int):
            _activities(counted, store, resume["since"], today, resume["offset"])
        else:
            since = newest[:10] if newest else (today - timedelta(days=FIRST_SYNC_DAYS)).isoformat()
            _activities(counted, store, since, today)
        _sleep_for(counted, store, today.isoformat())
        through = store.state().get("wellness_through")
        first = (date.fromisoformat(wellness_since) if wellness_since
                 else date.fromisoformat(through) + timedelta(days=1) if through
                 else today - timedelta(days=FIRST_SYNC_DAYS))
        yesterday = today - timedelta(days=1)
        if first <= yesterday:
            _wellness(counted, store, first, yesterday)
    except _TurnedOff:
        logger.info("garmin: turned off during a pass; nothing more fetched or kept")
        return
    except _OverBudget:
        logger.info("garmin: pass stopped at its budget of %d calls; the next pass carries on", budget)
    except garmin.KeyRejected:
        store.update_state(error="key_rejected")
        logger.warning("garmin: the key was rejected; sync stopped until a new key is added")
        return
    except garmin.RateLimited:
        store.update_state(error="rate_limited", paused_until=_next_midnight(now, zone).isoformat())
        logger.warning("garmin: rate limited; sync paused until midnight")
        return
    except garmin.NotAllowed:
        logger.exception("garmin: a call off the safe list (a bug)")
        store.update_state(error="unavailable")
        return
    except garmin.GarminError as e:
        store.update_state(error="unavailable")
        logger.warning("garmin: pass failed: %s", e)
        return
    store.fold(today)
    store.update_state(last_ok=now.isoformat(), error=None, paused_until=None)
    logger.info("garmin: pass done, %d calls", counted.used)


# --- the loop -------------------------------------------------------------------

def key_id(key: str) -> str:
    """Which key a state belongs to, without keeping the key in the store."""
    return hashlib.sha256(key.encode()).hexdigest()[:12]


class GarminWatcher:
    """Owns the loop's task, like the to-do reminder watcher."""

    def __init__(self, store: garmin_store.Store | None = None) -> None:
        self._task: asyncio.Task | None = None
        self._store = store or garmin_store.store
        self._client: tuple[str, garmin.Client] | None = None
        # The loop and a briefing's check may ask at once: one pass at a time,
        # and the second sees the first's last_check and skips.
        self._pass_lock = threading.Lock()

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def tick(self, now: datetime | None = None, briefing: bool = False) -> bool:
        """Run a pass if one is due. Returns whether one ran. `briefing`: just
        before a briefing turn, outside "Your day" too, so the morning brief
        has the night's sleep (Mike, 2026-12-20: the 7:30 brief ran five
        seconds before the day's first check)."""
        with self._pass_lock:
            return self._tick(now, briefing)

    def _tick(self, now: datetime | None, briefing: bool) -> bool:
        from server.preferences import preferences_store
        from server.todos import user_zone

        key = garmin.load_key()
        if key is None:
            self._client = None
            return False
        kid = key_id(key)
        state = self._store.state()
        if state.get("key_id") != kid:
            # A new key: whatever stopped the old one no longer applies.
            self._store.update_state(key_id=kid, error=None, paused_until=None)
            state = self._store.state()
        now = now or datetime.now(timezone.utc)
        zone = user_zone(now)
        if not due(now, zone, preferences_store.day(), state, briefing=briefing):
            return False
        if self._client is None or self._client[0] != kid:
            self._client = (kid, garmin.Client(key))
        run_pass(self._client[1], self._store, now, zone)
        return True

    async def _loop(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.tick)
            except Exception:
                logger.exception("garmin sync tick failed")
            await asyncio.sleep(TICK_SECONDS)


garmin_watcher = GarminWatcher()
