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
