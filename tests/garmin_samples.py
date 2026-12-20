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

DAILY_SUMMARIES = {"data": [
    {
        "calendarDate": "2026-12-17",
        "totalSteps": 9_100, "floorsAscended": 7.0,
        "activeKilocalories": 610, "bmrKilocalories": 1_820,
        "moderateIntensityMinutes": 20, "vigorousIntensityMinutes": 15,
        "restingHeartRate": 53,
        "averageStressLevel": 31, "maxStressLevel": 88,
        "restStressDuration": 30_000, "lowStressDuration": 14_400,
        "mediumStressDuration": 5_400, "highStressDuration": 1_200,
        "bodyBatteryHighestValue": 84, "bodyBatteryLowestValue": 22,
        "bodyBatteryChargedValue": 60, "bodyBatteryDrainedValue": 58,
        "userProfileId": 999, "wellnessStartTimeLocal": "2026-12-17T00:00:00.0",
    },
    {"calendarDate": "2026-12-18", "totalSteps": 11_250, "restingHeartRate": 52},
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
