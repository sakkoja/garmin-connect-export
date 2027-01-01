# Garmin Connect Export

A standalone Python script that exports your recorded Garmin Connect activities and optional daily health metrics as JSON through the official Personal API. It uses Python's standard library.

## Run an export

Create a Personal API key in Garmin Connect and set `GARMIN_PERSONAL_API_KEY` in your shell environment. Keep the key private. [Garmin Personal API setup](https://developer.garmin.com/gc-developer-program/personal/personal-api/)

```sh
mkdir -p exports
python3 garmin_export.py > exports/activities.json
python3 garmin_export.py --include-daily > exports/training.json
```

The default window is 30 calendar days, including today. For a custom range, pass both `--start-date` and `--end-date` in `YYYY-MM-DD` format.

The exporter omits GPS fields, account identifiers, and activity IDs by default. Use `--include-gps`, `--include-identifiers`, or `--include-activity-ids` to retain each group independently. The [output specification](garmin_export_spec.md) describes the fields and the sensitive data that can still appear in an export.

Keep personal exports in the ignored `exports/` directory. Git also ignores JSON files elsewhere in the project.

## License

This project is available under the [MIT License](LICENSE).
