"""Made-up Garmin answers, shaped like the Personal API's (field names from
the probe on Mike's account, 2026-12-19, and Garmin's own client; every value
invented). Nothing here is real data."""
from __future__ import annotations

ACTIVITY_RUN = {
    "activityId": 1001,
    "activityName": "Riverside Running",
    "activityType": {"typeKey": "running", "typeId": 1},
    "startTimeLocal": "2026-12-18 07:05:00",
    "startTimeGMT": "2026-12-18 14:05:00",
    "startLatitude": 51.234567,
    "startLongitude": -114.876543,
    "endLatitude": 51.240001,
    "endLongitude": -114.870002,
    "locationName": "Springfield",
    "ownerFullName": "Some Person",
    "ownerDisplayName": "someperson",
    "ownerProfileImageUrlLarge": "https://example.invalid/p.png",
    "ownerId": 999,
    "duration": 1830.5,
    "movingDuration": 1800.0,
    "elapsedDuration": 1900.0,
    "distance": 5012.3,
    "averageHR": 152.0,
    "maxHR": 171.0,
    "averageRunningCadenceInStepsPerMinute": 171.4,
    "maxRunningCadenceInStepsPerMinute": 184.0,
    "avgStrideLength": 117.6,
    "averageSpeed": 2.738,
    "elevationGain": 41.0,
    "elevationLoss": 39.5,
    "avgPower": 255.0,
    "hrTimeInZone_1": 60.0,
    "hrTimeInZone_2": 300.0,
    "hrTimeInZone_3": 900.0,
    "hrTimeInZone_4": 500.0,
    "hrTimeInZone_5": 70.5,
    "aerobicTrainingEffect": 3.1,
    "anaerobicTrainingEffect": 0.8,
    "trainingEffectLabel": "TEMPO",
    "calories": 380.0,
    "vO2MaxValue": 48.0,
    "splitSummaries": [{"noOfSplits": 5}],
    # Seen in `probe` on Mike's account, 2026-12-20 (values invented):
    "activityTrainingLoad": 112.4,
    "aerobicTrainingEffectMessage": "IMPROVING_AEROBIC_BASE_8",
    "anaerobicTrainingEffectMessage": "NO_ANAEROBIC_BENEFIT_0",
    "avgGradeAdjustedSpeed": 2.801,
    "fastestSplit_1000": 352.1, "fastestSplit_1609": 571.0, "fastestSplit_5000": 1825.0,
    "isPR": True, "pr": True,
    "normPower": 262.0, "maxPower": 410.0,
    "powerTimeInZone_1": 100.0, "powerTimeInZone_2": 400.0, "powerTimeInZone_3": 800.0,
    "powerTimeInZone_4": 450.0, "powerTimeInZone_5": 80.5,
    "endTimeGMT": "2026-12-18 14:36:00", "steps": 5200,
}

ACTIVITY_STRENGTH = {
    "activityId": 1002,
    "activityType": {"typeKey": "strength_training"},
    "startTimeLocal": "2026-12-17 18:00:00",
    "duration": 2400.0,
    "averageHR": 110.0,
    "maxHR": 140.0,
    "calories": 250.0,
}

SLEEP = {
    "calendarDate": "2026-12-18",
    "sleepStartTimestampLocal": 1_797_549_000_000,  # 2026-12-17 23:10 as "local" ms
    "sleepEndTimestampLocal": 1_797_577_200_000,    # 2026-12-18 07:00
    "sleepStartTimestampGMT": 1_797_574_200_000,
    "sleepTimeSeconds": 26_400,
    "deepSleepSeconds": 4_800,
    "lightSleepSeconds": 14_400,
    "remSleepSeconds": 7_200,
    "awakeSleepSeconds": 1_800,
    "unmeasurableSleepSeconds": 0,
    "averageRespirationValue": 14.0,
    "lowestRespirationValue": 11.0, "highestRespirationValue": 19.0,
    "avgSleepStress": 18.4, "awakeCount": 2,
    "sleepScores": {"overall": {"value": 71, "qualifierKey": "FAIR"}},
    "sleepScoreFeedback": "NEGATIVE_LONG_BUT_NOT_RESTFUL",
    "userProfilePK": 999,
}

# An empty night: what came back for a date a year before the watch.
SLEEP_NONE = {"calendarDate": "2025-12-19", "sleepTimeSeconds": None, "deepSleepSeconds": None,
              "sleepStartTimestampLocal": None, "id": None}

HEART_RATE = {
    "calendarDate": "2026-12-18",
    "startTimestampGMT": "2026-12-18T07:00:00.0",
    "startTimestampLocal": "2026-12-18T00:00:00.0",
    "restingHeartRate": 52,
    "lastSevenDaysAvgRestingHeartRate": 53,
    "maxHeartRate": 171,
    "minHeartRate": 48,
    # [GMT ms, bpm]; None where the watch was off the wrist.
    "heartRateValues": [
        [1_797_577_200_000, 50],   # 07:00 GMT = 00:00 local
        [1_797_578_100_000, 54],   # 00:15 local
        [1_797_579_000_000, None],  # 00:30 local, off-wrist
        [1_797_580_800_000, 60],   # 01:00 local
        [1_797_606_000_000, 150],  # 08:00 local
        [1_797_606_900_000, 171],  # 08:15 local
    ],
    "heartRateValueDescriptors": [{"key": "timestamp", "index": 0}, {"key": "heartrate", "index": 1}],
}

# The Personal API's daily summary, as `shapes` showed it on Mike's box
# (2026-12-20): a day's fields come in groups, stress durations in
# milliseconds. Values made up. The keys inside movement.steps and
# movement.floorsAscended weren't shown yet; "value" is the guess.
DAILY_SUMMARIES = {"data": [
    {
        "calendarDate": "2026-12-17", "userProfilePk": 999, "uuid": "u-1", "source": "GARMIN",
        "includesActivityData": True, "includesWellnessData": True,
        "movement": {"steps": {"value": 9_100, "goal": 8_000, "distanceInMeters": 7_000},
                     "floorsAscended": {"value": 7.0, "goal": 10, "distanceInMeters": 21.0},
                     "floorsDescended": {"value": 6.0, "distanceInMeters": 18.0}, "pushes": {}},
        "calories": {"burnedActive": 610, "burnedResting": 1_820, "burnedTotal": 2_430},
        "intensityMinutes": {"goal": 150, "moderate": 20, "vigorous": 15},
        "heartRate": {"maxValue": 160, "minValue": 48, "restingValue": 53},
        "stress": {"avgLevel": 31, "maxLevel": 88, "qualifier": "BALANCED",
                   "restDurationInMillis": 30_000_000, "lowStressDurationInMillis": 14_400_000,
                   "mediumStressDurationInMillis": 5_400_000, "highStressDurationInMillis": 1_200_000,
                   "totalDurationInMillis": 86_400_000},
        "bodyBattery": {"maxValue": 84, "minValue": 22, "chargedValue": 60, "drainedValue": 58,
                        "latestValue": 30, "featureVersion": "1"},
        "respiration": {"avgValue": 14, "minValue": 10, "maxValue": 20},
        "hydration": {}, "jetLag": {}, "pulseOx": {},
        "wellnessChronology": {"startTimestampLocal": "2026-12-17T00:00:00.0"},
    },
    {"calendarDate": "2026-12-18", "movement": {"steps": {"value": 11_250}},
     "heartRate": {"restingValue": 52}},
]}

HRV = {"hrvSummaries": [
    {"calendarDate": "2026-12-17", "lastNightAvg": 44, "weeklyAvg": 47, "status": "BALANCED",
     "lastNight5MinHigh": 70, "baseline": {"lowUpper": 40, "balancedLow": 42, "balancedUpper": 55}},
    {"calendarDate": "2026-12-18", "lastNightAvg": 39, "weeklyAvg": 46, "status": "UNBALANCED"},
]}

VO2MAX = [
    {"generic": {"calendarDate": "2026-12-16", "vo2MaxPreciseValue": 48.3, "vo2MaxValue": 48.0}, "cycling": None},
    {"generic": {"calendarDate": "2026-12-18", "vo2MaxValue": 49.0}, "cycling": None},
]
