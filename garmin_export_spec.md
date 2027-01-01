# Garmin export output specification

[garmin_export.py](garmin_export.py) writes a single JSON document to stdout. Set `GARMIN_PERSONAL_API_KEY` in the environment before running either export.

| Mode | Command | JSON root |
| --- | --- | --- |
| Activities | `python3 garmin_export.py > exports/activities.json` | Array of activity objects |
| Activities and daily metrics | `python3 garmin_export.py --include-daily > exports/training.json` | Object with `activities` and `daily` arrays |

Both modes default to 30 calendar days, ending today in the script's local time zone. To select a different inclusive range, supply both `--start-date YYYY-MM-DD` and `--end-date YYYY-MM-DD`. A successful export exits with status `0`. Invalid arguments exit with status `2`. Handled authentication, network, response, and serialization errors exit with status `1` and write a diagnostic to stderr. The exporter waits for all requested data before emitting JSON. Shell redirection can still create or truncate the output file before the export succeeds.

## Location and identifiers

Both modes omit the fields below by default. Each flag independently retains its listed fields when Garmin supplies them. The filter also checks nested objects and arrays.

| Flag | Fields retained |
| --- | --- |
| `--include-gps` | `startLatitude`, `startLongitude`, `endLatitude`, `endLongitude`, `locationName`, and the coordinate, route, track, and polyline keys listed in `GPS_FIELDS` in the script. |
| `--include-identifiers` | `ownerId`, `ownerDisplayName`, `ownerFullName`, `ownerProfileImageUrlSmall`, `ownerProfileImageUrlMedium`, `ownerProfileImageUrlLarge`, and `userProfilePK` in the sleep summary. |
| `--include-activity-ids` | `activityId` and `activityUUID` for joins or deduplication. |

To keep activity IDs while omitting GPS and account identifiers, run `python3 garmin_export.py --include-activity-ids`. Add `--include-daily` to include daily metrics in the same export.

Distance, elevation, and activity classification IDs remain available with default settings. Activity names and descriptions can still reveal places or names. Exact timestamps, workout data, and daily health metrics can reveal routines and sensitive health information. The filter matches field names and leaves free text as Garmin returned it.

## Activities in both modes

The script preserves Garmin's activity fields after applying the location and identifier filters. It preserves Garmin's page order, which was newest first by `startTimeGMT` in the sample. The activity array is `[]` when Garmin returns no activities. Fields can vary by device, sport, and available data. The fields below are an observed reference, and consumers should tolerate omitted fields, nulls, and new keys. [Garmin Personal API reference](https://developer.garmin.com/gc-developer-program/personal/swagger-docs/) · [Garmin activity search endpoint](https://github.com/garmin/connect-personal-api-python#endpoint-wrappers)

| Observed fields | JSON type and meaning |
| --- | --- |
| `activityId`, `activityUUID` | Integer ID and string UUID, included with `--include-activity-ids`. |
| `sportTypeId`, `activityName`, `description`, `manufacturer` | The sport classification ID is an integer. The other fields are strings. `description` appears when supplied. |
| `activityType`, `eventType`, `privacy` | Objects with integer `typeId` and string `typeKey`. `activityType` also contains integer `parentTypeId`. |
| `startTimeLocal`, `startTimeGMT`, `endTimeGMT`, `beginTimestamp` | The first three are Garmin timestamp strings. `beginTimestamp` is an integer epoch timestamp in milliseconds. Use `startTimeLocal` for the local activity date. |
| `distance`, `duration`, `elapsedDuration`, `movingDuration` | Numbers. Distance is in metres and durations are in seconds. |
| `averageSpeed`, `maxSpeed`, `avgGradeAdjustedSpeed` | Numbers in metres per second. Maximum and grade-adjusted speed may be absent. |
| `elevationGain`, `elevationLoss`, `avgElevation`, `minElevation`, `maxElevation` | Optional numbers in metres. |
| `startLatitude`, `startLongitude`, `endLatitude`, `endLongitude`, `locationName` | Coordinates in decimal degrees and a string location name, included with `--include-gps`. |
| `averageHR`, `maxHR`, `hrTimeInZone_1` through `hrTimeInZone_5` | Numbers. Heart rate is in bpm and time in zone is in seconds. |
| `activityTrainingLoad`, `aerobicTrainingEffect`, `anaerobicTrainingEffect` | Numbers for the individual activity. The corresponding effect messages and `trainingEffectLabel` are strings. |
| `calories`, `bmrCalories`, `steps`, `lapCount`, `vO2MaxValue` | Numbers. Calories are in kcal. Steps and lap count were integers. Steps and VO₂ max can be absent. |
| `avgPower`, `maxPower`, `normPower`, `max20MinPower`, `maxAvgPower_*`, `powerTimeInZone_*` | Optional numbers for power-enabled activities. Power is in watts and time in zone is in seconds. |
| `averageRunningCadenceInStepsPerMinute`, `maxRunningCadenceInStepsPerMinute`, `avgStrideLength`, `avgGroundContactTime`, `avgVerticalOscillation`, `avgVerticalRatio` | Optional numbers for running dynamics. The two cadence fields are in steps per minute. |
| `minRespirationRate`, `avgRespirationRate`, `maxRespirationRate` | Optional numbers in breaths per minute for the activity. |
| `splitSummaries` | Array of summary objects, possibly empty. Observed keys include string `splitType`, integer `noOfSplits`, and numeric `distance`, `duration`, and `averageSpeed`. |
| `summarizedExerciseSets`, `totalSets`, `activeSets`, `totalReps` | Optional strength data. The totals are integers. The array contains summary objects with string `category` and optional `subCategory`, integer `reps`, `sets`, `maxWeight`, and `volume`, and numeric `duration`. |
| `summarizedDiveInfo`, `strokes`, `avgStrokeDistance`, `maxStrokeCadence` | Sport-specific fields. The dive object in the sample contains an empty `summarizedDiveGases` array. The optional swim fields are numbers. |
| `isFavorite`, `isPR`, `isManualActivity`, `hasImages`, `hasVideo` | Boolean activity flags. Garmin may provide aliases such as `favorite` and `isFavorite`. |
| `ownerId`, `ownerDisplayName`, `ownerFullName`, `ownerProfileImageUrlSmall` and other image sizes | Owner ID is an integer. Names and URLs are strings. These fields are included with `--include-identifiers`. |

Activity-only example with `--include-activity-ids`, using synthetic values and a subset of the activity fields.

```json
[
  {
    "activityId": 1001,
    "activityName": "Example run",
    "activityType": {"typeId": 1, "typeKey": "running", "parentTypeId": 0},
    "startTimeLocal": "2026-01-15 07:30:00",
    "distance": 5000.0,
    "duration": 1800.0,
    "averageHR": 145.0
  }
]
```

## Daily metrics with `--include-daily`

The `daily` array contains one row for every requested calendar date, in ascending order, including days with no activity or wellness data. Each row has all eight keys. A missing metric is represented by `null`. A recorded zero, such as zero steps, stays zero. An available Garmin object can itself contain fields that are null or absent.

| Key | JSON type | Meaning and source |
| --- | --- | --- |
| `date` | string | Calendar date in `YYYY-MM-DD` format. |
| `sleep` | object or null | Garmin sleep summary for the date. `userProfilePK` is included with `--include-identifiers`. |
| `resting_heart_rate_bpm` | number or null | Resting heart rate in beats per minute from daily summary `heartRate.restingValue`. |
| `hrv` | object or null | Garmin overnight HRV summary for the date, passed through from the HRV daily endpoint. |
| `weight_kg` | number or null | Latest logged weigh-in on that date. Garmin's `latestWeight.weight` is converted from grams to kilograms. Days without a weigh-in stay null. |
| `steps` | integer or null | Daily step count from `movement.steps.value` in the daily summary. |
| `respiration` | object or null | Garmin's daily `respiration` object, passed through from the daily summary. |
| `acute_training_load` | null | Always null in this version. The Personal API does not expose Garmin's daily acute training load. The activity-level `activityTrainingLoad` remains available when Garmin supplies it. [Garmin developer forum discussion](https://forums.garmin.com/developer/connect-iq/f/discussion/449306/accessing-training-load-focus-and-training-status-via-the-garmin-connect-personal-api) |

### Observed daily subfields

| Object | Observed fields |
| --- | --- |
| `sleep` | `calendarDate` is a string. `sleepTimeSeconds`, `deepSleepSeconds`, `lightSleepSeconds`, `remSleepSeconds`, `awakeSleepSeconds`, `napTimeSeconds`, and `unmeasurableSleepSeconds` are integer durations in seconds. `awakeCount` is an integer. `sleepStartTimestampGMT`, `sleepEndTimestampGMT`, `sleepStartTimestampLocal`, and `sleepEndTimestampLocal` are integer timestamps in milliseconds. Garmin supplies the local timestamp variants separately. |
| `sleep.sleepScores` | Contains `overall` and component objects such as `totalDuration`, `stress`, `restlessness`, `awakeCount`, `deepPercentage`, `lightPercentage`, and `remPercentage`. The sample's `overall` objects contain integer `value` and string `qualifierKey`. |
| Sleep respiration and oxygen saturation | `sleep.averageRespirationValue`, `sleep.lowestRespirationValue`, and `sleep.highestRespirationValue` are numbers in breaths per minute during sleep. `sleep.averageSpO2Value`, `sleep.lowestSpO2Value`, and `sleep.highestSpO2Value` are numeric percentages. |
| `hrv` | `lastNightAvg`, `lastNight5MinHigh`, and `weeklyAvg` are numeric HRV values in milliseconds. `baseline` is an object containing numeric `lowUpper`, `balancedLow`, `balancedUpper`, and `markerValue`. `calendarDate`, `status`, `feedbackPhrase`, and `createTimeStamp` are strings. |
| `respiration` | `avgValue`, `minValue`, `maxValue`, and `latestValue` are numbers in breaths per minute. `latestTimestampGmt` is a string and `algorithmVersion` is an integer. |

Combined example with one synthetic daily row and an empty activity array.

```json
{
  "activities": [],
  "daily": [
    {
      "date": "2026-01-15",
      "sleep": {
        "calendarDate": "2026-01-15",
        "sleepTimeSeconds": 27000,
        "sleepScores": {"overall": {"value": 82, "qualifierKey": "GOOD"}}
      },
      "resting_heart_rate_bpm": 52,
      "hrv": {"calendarDate": "2026-01-15", "lastNightAvg": 47},
      "weight_kg": null,
      "steps": 8000,
      "respiration": {"avgValue": 15, "minValue": 11, "maxValue": 19},
      "acute_training_load": null
    }
  ]
}
```

## 30-day sample check

The activity array in `exports/activities_30d.json` matches the `activities` array in `exports/training_30d.json` across all 45 records. The combined export contains 30 consecutive daily rows, with 26 weight readings and four null weights. All 30 rows have null acute training load. These local files were saved before the filters were added and still contain the original location and identifier fields. The examples above use synthetic values.
