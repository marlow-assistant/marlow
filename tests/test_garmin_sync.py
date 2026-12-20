"""The sync pass and its timing (server/garmin_sync.py, docs/tasks/garmin-sync.md,
"The sync"). A fake client stands in for Garmin and records every call, so
each test can count requests: the rate budget is part of the behaviour."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from server import garmin, garmin_store, garmin_sync
from tests import garmin_samples as s
from tests.fitbuilder import run_with_laps

ZONE = ZoneInfo("America/Edmonton")  # local() converts, so the offset never matters here
DAY = ("08:00", "23:00")


def local(y, mo, d, h, mi=0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=ZONE).astimezone(timezone.utc)


NOW = local(2026, 12, 19, 9)
LAP = (305_000, 300_000, 100_000, 3333, 150, 160, 85, 64, 250, 425)


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict | None]] = []
        self.activities = [copy.deepcopy(s.ACTIVITY_RUN), copy.deepcopy(s.ACTIVITY_STRENGTH)]
        self.sleep_by_date: dict[str, dict] = {"2026-12-18": s.SLEEP}
        self.fail: Exception | None = None
        self.fail_after = 0
        self.fit = run_with_laps([LAP])

    def _record(self, path: str, params: dict | None) -> None:
        self.calls.append((path, params))
        if self.fail is not None and len(self.calls) > self.fail_after:
            raise self.fail

    def get_json(self, path: str, params: dict | None = None):
        self._record(path, params)
        if path.startswith("/activitylist-service"):
            start, limit = params["start"], params["limit"]
            chosen = [a for a in self.activities
                      if params["startDate"] <= a["startTimeLocal"][:10] <= params["endDate"]]
            return chosen[start:start + limit]
        if path == "/sleep-service/sleep/dailySleep":
            return self.sleep_by_date.get(params["date"], {"calendarDate": params["date"], "sleepTimeSeconds": None})
        if path == "/usersummary-service/v2/dailysummaries":
            return s.DAILY_SUMMARIES
        if path.startswith("/hrv-service"):
            return s.HRV
        if path == "/wellness-service/wellness/dailyHeartRate":
            return dict(s.HEART_RATE, calendarDate=params["date"])
        if path.startswith("/metrics-service"):
            return s.VO2MAX
        raise AssertionError(f"unexpected {path}")

    def download(self, activity_id: int) -> bytes:
        self._record(f"/download-service/files/activity/{activity_id}", None)
        return self.fit

    def paths(self) -> list[str]:
        return [p for p, _ in self.calls]


@pytest.fixture
def store(tmp_path) -> garmin_store.Store:
    return garmin_store.Store(tmp_path / "garmin.json")


@pytest.fixture
def client() -> FakeClient:
    return FakeClient()


# --- a first pass ---

def test_a_first_pass_fetches_a_week_of_activities_and_laps_for_runs_only(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    listing = next(p for path, p in client.calls if path.startswith("/activitylist"))
    assert (listing["startDate"], listing["endDate"]) == ("2026-12-12", "2026-12-19")
    assert client.paths().count("/download-service/files/activity/1001") == 1
    # Every workout's file is read, for the watch's recovery time; laps are
    # kept for runs only (Mike, 2026-12-20).
    assert client.paths().count("/download-service/files/activity/1002") == 1
    run, strength = store.activities("2026-12-17", "2026-12-18")[::-1]
    assert run["id"] == 1001 and run["laps"][0]["avg_cadence_spm"] == 171.0
    assert strength["id"] == 1002 and "laps" not in strength


def test_a_first_pass_fills_the_last_week_of_wellness_with_range_calls(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    paths = client.paths()
    assert paths.count("/usersummary-service/v2/dailysummaries") == 1
    assert sum(p.startswith("/hrv-service") for p in paths) == 1
    assert sum(p.startswith("/metrics-service") for p in paths) == 1
    hr_dates = [p["date"] for path, p in client.calls if path.endswith("dailyHeartRate")]
    assert hr_dates == [f"2026-12-{d}" for d in range(12, 19)]  # finished days only, not today
    day = store.days("2026-12-17", "2026-12-17")[0]
    assert day["steps"] == 9100 and day["body_battery"]["high"] == 84 and day["hrv"]["status"] == "BALANCED"
    assert day["hr_hourly"]["08"] == [150, 160, 171]
    assert store.days("2026-12-18", "2026-12-18")[0]["sleep"]["asleep_min"] == 440
    assert store.state()["wellness_through"] == "2026-12-18"


def test_the_pass_records_when_it_ran_and_the_newest_activity(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    state = store.state()
    assert state["last_check"] == state["last_ok"] == NOW.isoformat()
    assert state["newest_activity"] == "2026-12-18T07:05:00"
    assert "error" not in state


# --- the routine pass after it ---

def test_a_quiet_hourly_pass_is_one_listing_plus_tonights_sleep_until_it_lands(client, store) -> None:
    client.sleep_by_date = {}
    garmin_sync.run_pass(client, store, NOW, ZONE)
    client.calls.clear()
    garmin_sync.run_pass(client, store, NOW + timedelta(hours=1), ZONE)
    assert client.paths() == ["/activitylist-service/activities/search/activities",
                              "/sleep-service/sleep/dailySleep"]
    listing = client.calls[0][1]
    assert listing["startDate"] == "2026-12-18"  # from the newest activity's day
    client.sleep_by_date = {"2026-12-19": dict(s.SLEEP, calendarDate="2026-12-19")}
    garmin_sync.run_pass(client, store, NOW + timedelta(hours=2), ZONE)
    client.calls.clear()
    garmin_sync.run_pass(client, store, NOW + timedelta(hours=3), ZONE)
    assert client.paths() == ["/activitylist-service/activities/search/activities"]


def test_a_known_activity_is_never_downloaded_again(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    garmin_sync.run_pass(client, store, NOW + timedelta(hours=1), ZONE)
    assert client.paths().count("/download-service/files/activity/1001") == 1


def test_the_next_morning_finalises_yesterday_once(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    client.calls.clear()
    tomorrow = local(2026, 12, 20, 8, 30)
    garmin_sync.run_pass(client, store, tomorrow, ZONE)
    hr_dates = [p["date"] for path, p in client.calls if path.endswith("dailyHeartRate")]
    assert hr_dates == ["2026-12-19"]
    assert store.state()["wellness_through"] == "2026-12-19"


# --- failures ---

def test_a_rejected_key_stops_the_pass_and_says_so(client, store) -> None:
    client.fail = garmin.KeyRejected("dead")
    garmin_sync.run_pass(client, store, NOW, ZONE)
    state = store.state()
    assert state["error"] == "key_rejected" and state["last_check"] == NOW.isoformat()
    assert len(client.calls) == 1
    assert not garmin_sync.due(NOW + timedelta(hours=5), ZONE, DAY, state)


def test_a_rate_limit_pauses_until_the_users_midnight(client, store) -> None:
    client.fail = garmin.RateLimited("slow down")
    garmin_sync.run_pass(client, store, NOW, ZONE)
    state = store.state()
    assert state["error"] == "rate_limited"
    assert state["paused_until"] == local(2026, 12, 20, 0).isoformat()
    assert not garmin_sync.due(local(2026, 12, 19, 22), ZONE, DAY, state)
    assert garmin_sync.due(local(2026, 12, 20, 8), ZONE, DAY, state)


def test_garmin_down_is_recorded_and_tried_again_next_hour(client, store) -> None:
    client.fail = garmin.GarminError("Garmin answered 503")
    garmin_sync.run_pass(client, store, NOW, ZONE)
    state = store.state()
    assert state["error"] == "unavailable" and "last_ok" not in state
    assert garmin_sync.due(NOW + timedelta(hours=1), ZONE, DAY, state)


def test_a_refused_wellness_endpoint_is_skipped_and_the_rest_still_lands(client, store) -> None:
    """A watch without HRV: Garmin may refuse that one endpoint for good, and
    every pass would otherwise stop there before sleep and heart rate."""
    plain = client.get_json

    def get_json(path, params=None):
        if path.startswith("/hrv-service"):
            client._record(path, params)
            raise garmin.Refused("Garmin refused hrv-service (403)")
        return plain(path, params)

    client.get_json = get_json
    garmin_sync.run_pass(client, store, NOW, ZONE)
    state = store.state()
    assert "error" not in state and state["wellness_through"] == "2026-12-18"
    assert "sleep" in store.days("2026-12-18", "2026-12-18")[0]


def test_a_file_that_wont_parse_keeps_the_run_without_laps(client, store) -> None:
    client.fit = b"not a fit file"
    garmin_sync.run_pass(client, store, NOW, ZONE)
    run = store.activities("2026-12-18", "2026-12-18")[0]
    assert run["id"] == 1001 and "laps" not in run


def test_the_budget_caps_a_pass_and_the_next_one_carries_on(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE, budget=8)
    assert len(client.calls) == 8
    through = store.state().get("wellness_through")
    assert through is None or through < "2026-12-18"
    for hour in range(1, 6):
        garmin_sync.run_pass(client, store, NOW + timedelta(hours=hour), ZONE, budget=8)
    assert store.state()["wellness_through"] == "2026-12-18"
    hr_dates = [p["date"] for path, p in client.calls if path.endswith("dailyHeartRate")]
    assert sorted(hr_dates) == sorted(set(hr_dates))  # no day fetched twice


# --- turning off mid-pass ---

def test_turning_off_during_a_pass_leaves_nothing_behind(client, tmp_path, monkeypatch) -> None:
    """The clients' delete can land while a pass is between calls: nothing the
    pass fetched after it may be written back, and the pass stops calling."""
    from server import garmin_tools

    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "garmin_key.json")
    garmin.save_key("k")
    guarded = garmin_store.Store(tmp_path / "garmin.json", guard=lambda: garmin.key_path().exists())
    monkeypatch.setattr(garmin_tools, "_store", lambda: guarded)
    plain = client.get_json

    def get_json(path, params=None):
        if path == "/sleep-service/sleep/dailySleep" and garmin.key_path().exists():
            garmin_tools.turn_off()
            client.turned_off_at = len(client.calls)
        return plain(path, params)

    client.get_json = get_json
    garmin_sync.run_pass(client, guarded, NOW, ZONE)
    assert not guarded.path.exists() and garmin.load_key() is None
    assert len(client.calls) == client.turned_off_at + 1  # the call in flight, then nothing


# --- backfill ---

def test_a_backfill_cut_short_carries_on_from_where_it_stopped(client, store) -> None:
    for i in range(250):
        raw = copy.deepcopy(s.ACTIVITY_STRENGTH)
        raw["activityId"] = 7000 + i
        raw["startTimeLocal"] = f"2025-{4 + i // 28:02d}-{1 + i % 28:02d} 12:00:00"
        client.activities.append(raw)
    garmin_sync.run_pass(client, store, NOW, ZONE, activities_since="2025-03-30", budget=4)  # list, the recent run's and strength's files, list
    client.calls.clear()
    garmin_sync.run_pass(client, store, NOW + timedelta(hours=1), ZONE, budget=40)
    first = next(p for path, p in client.calls if path.startswith("/activitylist"))
    assert (first["startDate"], first["start"]) == ("2025-03-30", 200)
    assert all(store.has_activity(7000 + i) for i in range(250))
    assert "activities_resume" not in store.state()


def test_backfill_pages_through_history_but_downloads_only_recent_workouts(client, store) -> None:
    old = []
    for i in range(150):
        raw = copy.deepcopy(s.ACTIVITY_RUN)
        raw["activityId"] = 5000 + i
        raw["startTimeLocal"] = f"2025-{4 + i // 28:02d}-{1 + i % 28:02d} 07:00:00"
        old.append(raw)
    client.activities += old
    garmin_sync.run_pass(client, store, NOW, ZONE, activities_since="2025-03-30", budget=500)
    listings = [p for path, p in client.calls if path.startswith("/activitylist")]
    assert [p["start"] for p in listings] == [0, 100]
    assert sum(p.startswith("/download-service") for p in client.paths()) == 2  # the recent run and strength
    assert store.counts()["activities"] + store.counts()["months"] > 0
    assert store.has_activity(1001)


# --- when a pass is due ---

@pytest.mark.parametrize("when, last_check, expected", [
    (local(2026, 12, 19, 7, 59), None, False),         # before "Your day"
    (local(2026, 12, 19, 8, 0), None, True),
    (local(2026, 12, 19, 23, 1), None, False),         # after it
    (local(2026, 12, 19, 9, 30), local(2026, 12, 19, 9, 1), False),  # 29 minutes since
    (local(2026, 12, 19, 9, 31), local(2026, 12, 19, 9, 1), True),   # half an hour (Mike, 2026-12-20)
])
def test_due_half_hourly_within_your_day(when, last_check, expected) -> None:
    state = {"last_check": last_check.isoformat()} if last_check else {}
    assert garmin_sync.due(when, ZONE, DAY, state) is expected


def test_no_pass_while_a_backfill_runs_unless_its_mark_is_stale() -> None:
    """The backfill and a pass would ask Garmin for the same pages at once."""
    when = local(2026, 12, 19, 9, 0)
    running = {"backfilling": (when - timedelta(minutes=10)).isoformat()}
    assert not garmin_sync.due(when, ZONE, DAY, running)
    stale = {"backfilling": (when - timedelta(days=1)).isoformat()}
    assert garmin_sync.due(when, ZONE, DAY, stale)


def test_a_day_that_ends_after_midnight_still_counts() -> None:
    assert garmin_sync.due(local(2026, 12, 20, 0, 30), ZONE, ("08:00", "01:00"), {})
    assert not garmin_sync.due(local(2026, 12, 20, 1, 30), ZONE, ("08:00", "01:00"), {})


def test_a_long_wellness_range_is_done_oldest_first_in_chunks(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE, wellness_since="2026-10-01", budget=500)
    summary = next(p for path, p in client.calls if path.endswith("dailysummaries"))
    assert summary == {"startDate": "2026-10-01", "endDate": "2026-10-28"}
    assert store.state()["wellness_through"] == "2026-10-28"
    for hour in range(1, 4):
        garmin_sync.run_pass(client, store, NOW + timedelta(hours=hour), ZONE, budget=500)
    assert store.state()["wellness_through"] == "2026-12-18"
    hr_dates = [p["date"] for path, p in client.calls if path.endswith("dailyHeartRate")]
    assert hr_dates[0] == "2026-10-01" and len(hr_dates) == len(set(hr_dates)) == 79


def test_bookkeeping_never_shows_in_the_stored_day(client, store) -> None:
    garmin_sync.run_pass(client, store, NOW, ZONE)
    for day in store.days("2026-12-01", "2026-12-31"):
        assert not any(key.startswith("_") or key == "hr_checked" for key in day)


# --- the loop's tick ---

@pytest.fixture
def watcher(store, client, monkeypatch, tmp_path):
    from server import todos
    from server.preferences import preferences_store

    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "garmin_key.json")
    monkeypatch.setattr(garmin, "Client", lambda key: client)
    monkeypatch.setattr(todos, "user_zone", lambda now=None: ZONE)
    monkeypatch.setattr(preferences_store, "day", lambda: DAY)
    return garmin_sync.GarminWatcher(store)


def test_no_key_no_pass(watcher, client) -> None:
    assert watcher.tick(NOW) is False and client.calls == []


def test_a_pass_runs_when_due_and_not_again_within_half_an_hour(watcher, client) -> None:
    garmin.save_key("key-one")
    assert watcher.tick(NOW) is True
    assert watcher.tick(NOW + timedelta(minutes=20)) is False
    assert watcher.tick(NOW + timedelta(minutes=30)) is True


def test_a_new_key_lifts_a_rejection(watcher, client, store) -> None:
    garmin.save_key("key-one")
    client.fail = garmin.KeyRejected("dead")
    watcher.tick(NOW)
    assert watcher.tick(NOW + timedelta(hours=2)) is False
    client.fail = None
    garmin.save_key("key-two")
    assert watcher.tick(NOW + timedelta(hours=2)) is True
    assert "error" not in store.state()
    assert "key-two" not in store.path.read_text() and "key-one" not in store.path.read_text()


def test_a_stored_activity_listed_again_gains_new_fields_and_keeps_its_laps(client, store) -> None:
    """Fields added to what's kept (2026-12-20) reach activities already
    stored at the next listing, with no second download."""
    old = garmin_store.activity(s.ACTIVITY_RUN)
    old.pop("training_load")
    old["laps"] = [{"lap": 1, "avg_cadence_spm": 170.0}]
    old["recovery_h"] = 25.0
    store.put_activity(old)
    garmin_sync.run_pass(client, store, NOW, ZONE, activities_since="2026-12-01")
    kept = next(a for a in store.activities("2026-12-18", "2026-12-18") if a["id"] == 1001)
    assert kept["training_load"] == 112.4 and kept["laps"] == [{"lap": 1, "avg_cadence_spm": 170.0}]
    assert kept["recovery_h"] == 25.0  # from the file, like the laps
    assert "/download-service/files/activity/1001" not in client.paths()


def test_a_new_run_keeps_its_recovery_time_in_hours(client, store) -> None:
    client.fit = run_with_laps([LAP], recovery_min=1500)
    garmin_sync.run_pass(client, store, NOW, ZONE, activities_since="2026-12-01")
    run = next(a for a in store.activities("2026-12-18", "2026-12-18") if a["id"] == 1001)
    assert run["recovery_h"] == 25.0


def test_any_workout_keeps_the_watchs_recovery_time(client, store) -> None:
    """Recovery time is the watch's whole-body figure, updated after any
    workout it records, strength included (Mike, 2026-12-20)."""
    client.fit = run_with_laps([LAP], recovery_min=600)
    garmin_sync.run_pass(client, store, NOW, ZONE)
    strength = next(a for a in store.activities("2026-12-17", "2026-12-17") if a["id"] == 1002)
    assert strength["recovery_h"] == 10.0 and "laps" not in strength


def test_a_workout_with_no_file_is_kept_and_the_pass_goes_on(client, store) -> None:
    """One imported from another app (through Apple Health) may have no
    original file: Garmin answers 404 for it, every pass, for good."""
    plain = client.download

    def download(activity_id):
        if activity_id == 1002:
            client._record(f"/download-service/files/activity/{activity_id}", None)
            raise garmin.NotFound("Garmin answered 404")
        return plain(activity_id)

    client.download = download
    garmin_sync.run_pass(client, store, NOW, ZONE)
    assert "error" not in store.state()
    assert store.has_activity(1002) and store.has_activity(1001)


# --- before a briefing (Mike, 2026-12-20: the 7:30 briefing ran 5 s before
# the day's first check, without the night's sleep) ---

def test_a_briefing_check_runs_before_the_day_starts(watcher, client) -> None:
    garmin.save_key("k")
    early = local(2026, 12, 19, 6, 0)
    assert watcher.tick(early) is False  # the loop: outside "Your day"
    assert watcher.tick(early, briefing=True) is True and client.calls


def test_a_briefing_check_skips_a_recent_check_and_keeps_every_stop(watcher, client, store) -> None:
    garmin.save_key("k")
    store.update_state(key_id=garmin_sync.key_id("k"), last_check=(NOW - timedelta(minutes=10)).isoformat())
    assert watcher.tick(NOW, briefing=True) is False
    store.update_state(last_check=None, paused_until=(NOW + timedelta(hours=3)).isoformat())
    assert watcher.tick(NOW, briefing=True) is False
    store.update_state(paused_until=None, error="key_rejected")
    assert watcher.tick(NOW, briefing=True) is False
    assert client.calls == []


def test_the_night_landing_is_logged_by_date_only(client, store, caplog) -> None:
    import logging

    caplog.set_level(logging.INFO, logger="server.garmin_sync")
    client.sleep_by_date["2026-12-19"] = s.SLEEP
    garmin_sync.run_pass(client, store, NOW, ZONE)
    assert "garmin: night of 2026-12-19 stored" in caplog.text
