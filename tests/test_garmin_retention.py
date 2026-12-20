"""The Garmin store on disk and its retention (server/garmin_store.py,
docs/tasks/garmin-sync.md, "The store"): 90 days of detail, then monthly
summaries. Invented data only."""
from __future__ import annotations

import stat
from datetime import date, timedelta

import pytest

from server import garmin_store

TODAY = date(2026, 12, 19)


@pytest.fixture
def store(tmp_path) -> garmin_store.Store:
    return garmin_store.Store(tmp_path / "garmin.json")


def run(activity_id: int, day: date, **more) -> dict:
    return {"id": activity_id, "type": "running", "start": f"{day.isoformat()}T07:00:00", **more}


def test_days_merge_and_survive_a_restart(store, tmp_path) -> None:
    store.put_day("2026-12-18", {"steps": 9000})
    store.put_day("2026-12-18", {"sleep": {"asleep_min": 420}})
    again = garmin_store.Store(tmp_path / "garmin.json")
    assert again.days("2026-12-18", "2026-12-18") == [{"date": "2026-12-18", "steps": 9000,
                                                       "sleep": {"asleep_min": 420}}]
    assert stat.S_IMODE((tmp_path / "garmin.json").stat().st_mode) == 0o600


def test_days_come_back_in_date_order_within_the_range(store) -> None:
    for d in ("2026-12-15", "2026-12-17", "2026-12-16", "2026-12-10"):
        store.put_day(d, {"steps": 1})
    assert [d["date"] for d in store.days("2026-12-15", "2026-12-17")] == ["2026-12-15", "2026-12-16", "2026-12-17"]


def test_activities_by_start_and_known_ids(store) -> None:
    store.put_activity(run(2, date(2026, 12, 18)))
    store.put_activity(run(1, date(2026, 12, 16)))
    store.put_activity(run(3, date(2026, 12, 1)))
    assert store.has_activity(1) and not store.has_activity(9)
    assert [a["id"] for a in store.activities("2026-12-10", "2026-12-18")] == [1, 2]


def test_state_updates_and_clears(store) -> None:
    store.update_state(last_check="2026-12-19T08:00:00+00:00", error="x")
    store.update_state(error=None)
    assert store.state() == {"last_check": "2026-12-19T08:00:00+00:00"}


def test_wipe_removes_everything(store, tmp_path) -> None:
    store.put_day("2026-12-18", {"steps": 1})
    store.wipe()
    assert not (tmp_path / "garmin.json").exists()
    assert store.days("2026-01-01", "2026-12-31") == []


def test_days_older_than_90_fold_into_a_monthly_average(store) -> None:
    old = TODAY - timedelta(days=120)  # 2026-08-21
    store.put_day(old.isoformat(), {"steps": 8000, "resting_hr": 50, "sleep": {"asleep_min": 400},
                                    "hrv": {"last_night_avg": 40}, "stress": {"avg": 30},
                                    "body_battery": {"high": 80}})
    store.put_day((old + timedelta(days=1)).isoformat(), {"steps": 10000, "resting_hr": 54,
                                                          "sleep": {"asleep_min": 460}})
    store.put_day((TODAY - timedelta(days=3)).isoformat(), {"steps": 5})
    store.fold(TODAY)
    assert [d["date"] for d in store.days("2026-01-01", "2026-12-31")] == ["2026-12-16"]
    assert store.months("2026-08", "2026-08") == [{
        "month": "2026-08", "days": 2,
        "avg": {"steps": 9000, "resting_hr": 52, "sleep_min": 430, "hrv": 40, "stress": 30,
                "body_battery_high": 80},
        "workouts": {},
    }]


def test_the_90th_day_back_is_still_detail(store) -> None:
    edge = (TODAY - timedelta(days=90)).isoformat()
    store.put_day(edge, {"steps": 1})
    store.fold(TODAY)
    assert [d["date"] for d in store.days(edge, edge)] == [edge]


def test_old_workouts_fold_by_type_with_pace_cadence_and_step(store) -> None:
    old = date(2026, 8, 10)
    store.put_activity(run(1, old, duration_s=1800.0, distance_m=6000.0, avg_cadence_spm=170.0, avg_step_m=1.1,
                           laps=[{"lap": 1}]))
    store.put_activity(run(2, old + timedelta(days=2), duration_s=3600.0, distance_m=10000.0,
                           avg_cadence_spm=176.0, avg_step_m=1.0))
    store.put_activity({"id": 3, "type": "walking", "start": "2026-08-12T12:00:00", "duration_s": 600.0})
    store.fold(TODAY)
    assert store.activities("2026-01-01", "2026-12-31") == []
    (month,) = store.months("2026-08", "2026-08")
    assert month["days"] == 0
    assert month["workouts"] == {
        "running": {"count": 2, "duration_s": 5400.0, "distance_m": 16000.0, "avg_pace_s_per_km": 337.5,
                    "avg_cadence_spm": 174.0, "avg_step_m": 1.033},
        "walking": {"count": 1, "duration_s": 600.0},
    }


def test_folding_a_month_in_pieces_equals_folding_it_at_once(tmp_path) -> None:
    def fill(s: garmin_store.Store) -> None:
        for i, steps in enumerate((1000, 2000, 6000)):
            s.put_day(f"2026-08-0{i + 1}", {"steps": steps, "resting_hr": 50 + i})

    whole = garmin_store.Store(tmp_path / "a.json")
    fill(whole)
    whole.fold(date(2026, 11, 30))
    pieces = garmin_store.Store(tmp_path / "b.json")
    fill(pieces)
    for today in (date(2026, 10, 30), date(2026, 10, 31), date(2026, 11, 1), date(2026, 11, 30)):
        pieces.fold(today)
    assert pieces.months("2026-08", "2026-08") == whole.months("2026-08", "2026-08")
    assert whole.months("2026-08", "2026-08")[0]["avg"] == {"steps": 3000, "resting_hr": 51}


def test_two_writers_on_one_file_lose_nothing(tmp_path) -> None:
    """The server's sync loop and a `backfill` run from the shell are two
    processes on one store: the lock must be on the file, not only in memory."""
    import threading

    path = tmp_path / "garmin.json"
    writers = [garmin_store.Store(path), garmin_store.Store(path)]

    def write(store: garmin_store.Store, offset: int) -> None:
        for i in range(40):
            store.put_day(f"2026-{1 + (i + offset) // 28:02d}-{1 + (i + offset) % 28:02d}", {"steps": i})

    threads = [threading.Thread(target=write, args=(w, n * 40)) for n, w in enumerate(writers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(garmin_store.Store(path).days("2026-01-01", "2026-12-31")) == 80


def test_a_folded_workout_listed_again_is_not_counted_twice(store) -> None:
    """A second backfill lists the same old history: an activity already in
    a month's sums is known, not new."""
    record = run(1, date(2026, 8, 10), duration_s=1800.0, distance_m=6000.0)
    store.put_activity(dict(record))
    store.fold(TODAY)
    assert store.has_activity(1)
    store.put_activity(dict(record))
    store.fold(TODAY)
    (month,) = store.months("2026-08", "2026-08")
    assert month["workouts"]["running"]["count"] == 1


def test_vo2_max_survives_the_fold_to_a_tenth(store) -> None:
    """VO2 max is a long trend (Mike wants to watch it, 2026-12-20) and moves
    in tenths: a month keeps its average to one decimal."""
    old = TODAY - timedelta(days=garmin_store.KEEP_DAYS + 40)
    store.put_day(old.isoformat(), {"vo2max": 48.3})
    store.put_day((old + timedelta(days=1)).isoformat(), {"vo2max": 48.6})
    store.fold(TODAY)
    month = store.months(old.isoformat()[:7], old.isoformat()[:7])[0]
    assert month["avg"]["vo2max"] == 48.5
