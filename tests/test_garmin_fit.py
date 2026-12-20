"""Lap summaries from a FIT file (server/garmin_fit.py, docs/tasks/garmin-sync.md).
Synthetic files only (tests/fitbuilder.py): no real run is in this repo."""
from __future__ import annotations

import io
import zipfile

import pytest

from server import garmin_fit
from tests.fitbuilder import INVALID_U8, INVALID_U16, INVALID_U32, run_with_laps

# elapsed ms, timer ms, distance cm, speed mm/s, avg HR, max HR,
# cadence strides/min, fractional cadence /128, power W, strides
LAP_1 = (305_000, 300_000, 100_000, 3333, 150, 160, 85, 64, 250, 425)
LAP_2 = (290_500, 290_500, 100_000, 3442, 158, 171, 86, 0, 262, 416)


def test_reads_each_lap_in_units_a_coach_uses() -> None:
    out = garmin_fit.laps(run_with_laps([LAP_1, LAP_2]))
    assert out == [
        {"lap": 1, "elapsed_s": 305.0, "moving_s": 300.0, "distance_m": 1000.0, "avg_speed_mps": 3.333,
         "avg_hr": 150, "max_hr": 160, "avg_cadence_spm": 171.0, "avg_power_w": 250,
         "avg_step_m": 1.176},
        {"lap": 2, "elapsed_s": 290.5, "moving_s": 290.5, "distance_m": 1000.0, "avg_speed_mps": 3.442,
         "avg_hr": 158, "max_hr": 171, "avg_cadence_spm": 172.0, "avg_power_w": 262,
         "avg_step_m": 1.202},
    ]


def test_reads_the_fit_inside_garmins_zip_download() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("123_ACTIVITY.fit", run_with_laps([LAP_1]))
    assert [lap["lap"] for lap in garmin_fit.laps(buffer.getvalue())] == [1]


def test_big_endian_files_read_the_same() -> None:
    assert garmin_fit.laps(run_with_laps([LAP_1, LAP_2], big_endian=True)) == garmin_fit.laps(
        run_with_laps([LAP_1, LAP_2]))


def test_fields_holding_fits_no_value_filler_are_left_out() -> None:
    # A watch-only lap with no power and no stride count, as a strap-less run
    # writes them: the filler must not turn into 255 W or a 0 m step.
    lap = (305_000, 300_000, 100_000, 3333, 150, 160, 85, 64, INVALID_U16, INVALID_U32)
    (out,) = garmin_fit.laps(run_with_laps([lap]))
    assert "avg_power_w" not in out and "avg_step_m" not in out
    assert out["avg_cadence_spm"] == 171.0


def test_a_lap_with_no_heart_rate_keeps_the_rest() -> None:
    lap = (305_000, 300_000, 100_000, 3333, INVALID_U8, INVALID_U8, 85, 0, 250, 425)
    (out,) = garmin_fit.laps(run_with_laps([lap]))
    assert "avg_hr" not in out and out["distance_m"] == 1000.0


@pytest.mark.parametrize("blob", [b"", b"not a fit file at all", b"PK\x03\x04broken zip"])
def test_junk_is_a_fit_error(blob: bytes) -> None:
    with pytest.raises(garmin_fit.FitError):
        garmin_fit.laps(blob)


def test_a_truncated_file_is_a_fit_error_not_a_crash() -> None:
    whole = run_with_laps([LAP_1, LAP_2])
    with pytest.raises(garmin_fit.FitError):
        garmin_fit.laps(whole[: len(whole) - 20])


def test_a_zip_without_a_fit_is_a_fit_error() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("notes.txt", "hello")
    with pytest.raises(garmin_fit.FitError):
        garmin_fit.laps(buffer.getvalue())


def test_no_laps_is_an_empty_list() -> None:
    assert garmin_fit.laps(run_with_laps([])) == []


def test_every_truncation_is_a_fit_error_or_a_result_never_a_crash() -> None:
    whole = run_with_laps([LAP_1, LAP_2])
    for cut in range(len(whole)):
        blob = bytearray(whole[:cut])
        if len(blob) >= 8:
            blob[4:8] = len(whole[14:-2]).to_bytes(4, "little")  # header still claims the full size
        try:
            assert isinstance(garmin_fit.laps(bytes(blob)), list)
        except garmin_fit.FitError:
            pass


# --- the by-hand probe's raw read (2026-12-20) ---

def test_raw_fields_list_one_messages_numbered_values() -> None:
    """For `probe`: message 140 is undocumented (VO2 max, recovery time), so
    its fields come back by number to match against what the watch showed."""
    from tests.fitbuilder import U8, U16, U32, FitBuilder

    b = FitBuilder()
    b.define(0, 0, [(0, U8)]).data(0, 4)
    b.define(1, 140, [(4, U16), (7, U32), (9, U16), (11, U8)]).data(1, 1440, 3_145_728, 0xFFFF, 31)
    b.define(2, 19, [(7, U32)]).data(2, 600_000)
    assert garmin_fit.raw_fields(b.build(), 140) == [{4: 1440, 7: 3_145_728, 11: 31}]
    assert garmin_fit.raw_fields(b.build(), 141) == []


def test_recovery_time_is_message_140_field_9_in_minutes() -> None:
    """Matched on Mike's account (2026-12-20): in the same message, field 4
    held the run's aerobic training effect x10 and field 7 its VO2 max."""
    assert garmin_fit.recovery_minutes(run_with_laps([LAP_1], recovery_min=1500)) == 1500


def test_no_message_140_or_an_implausible_value_is_no_recovery_time() -> None:
    assert garmin_fit.recovery_minutes(run_with_laps([LAP_1])) is None
    assert garmin_fit.recovery_minutes(run_with_laps([LAP_1], recovery_min=0)) is None
    assert garmin_fit.recovery_minutes(run_with_laps([LAP_1], recovery_min=20_000)) is None
