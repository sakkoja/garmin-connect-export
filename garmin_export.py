#!/usr/bin/env python3
"""Export Garmin Connect activities and optional daily metrics as JSON."""

import argparse
from contextlib import closing
from datetime import date, timedelta
from http.client import HTTPException, HTTPSConnection, RemoteDisconnected
import json
import os
import re
import socket
import ssl
import sys
from urllib.parse import urlencode


HOST = "personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
ACTIVITIES_PATH = "/activitylist-service/activities/search/activities"
PAGE_SIZE = 20
DAILY_BATCH_DAYS = 30
GPS_FIELDS = {
    "startLatitude", "startLongitude", "endLatitude", "endLongitude", "locationName",
    "latitude", "longitude", "lat", "lon", "lng", "coordinates", "gpsCoordinates",
    "startCoordinates", "endCoordinates", "positionLat", "positionLong",
    "gps", "gpsData", "gpsTrack", "route", "routePoints", "track", "trackPoints",
    "polyline", "polylines", "encodedPolyline", "geoJson", "geoJSON",
}
IDENTIFIER_FIELDS = {
    "ownerId", "ownerDisplayName", "ownerFullName", "userProfilePK",
    "ownerProfileImageUrlSmall", "ownerProfileImageUrlMedium", "ownerProfileImageUrlLarge",
}
ACTIVITY_ID_FIELDS = {"activityId", "activityUUID"}


class GarminError(Exception):
    """An error that can be shown without exposing credentials."""


def parse_date(value):
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a date in YYYY-MM-DD format") from None
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError("expected a date in YYYY-MM-DD format")
    return parsed


def request(connection, method, path, authorization, operation):
    try:
        connection.request(method, path, headers={
            "Authorization": authorization,
            "Accept": "*/*",
        })
        with connection.getresponse() as response:
            if response.status == 429:
                raise GarminError(f"{operation} hit Garmin's rate limit (HTTP 429). Try again later.")
            if response.status in (401, 403):
                raise GarminError(
                    f"{operation} was denied (HTTP {response.status}). "
                    "Check that your Garmin Personal API key is active."
                )
            if not 200 <= response.status < 300:
                raise GarminError(f"{operation} failed (HTTP {response.status}).")
            return response.read()
    except socket.gaierror:
        raise GarminError(f"{operation} could not resolve {HOST} (DNS lookup failed).") from None
    except (TimeoutError, socket.timeout):
        raise GarminError(f"{operation} timed out connecting to or reading from {HOST}.") from None
    except ssl.SSLCertVerificationError as error:
        raise GarminError(
            f"{operation} could not verify the TLS certificate for {HOST} "
            f"(verification code {getattr(error, 'verify_code', 'unknown')})."
        ) from None
    except ssl.SSLError as error:
        reason = getattr(error, "reason", None)
        if not reason or not re.fullmatch(r"[A-Z0-9_]+", reason):
            reason = f"{type(error).__name__} {error.errno}"
        raise GarminError(
            f"{operation} failed during TLS communication with {HOST} ({reason}, "
            f"{ssl.OPENSSL_VERSION})."
        ) from None
    except RemoteDisconnected:
        raise GarminError(f"{HOST} closed the connection during {operation.lower()}.") from None
    except HTTPException:
        raise GarminError(f"{operation} received an invalid or incomplete HTTP response.") from None
    except OSError as error:
        detail = f" ({os.strerror(error.errno)})" if error.errno is not None else ""
        raise GarminError(f"{operation} failed while communicating with {HOST}{detail}.") from None


def obtain_token(connection, api_key):
    token = request(connection, "POST", TOKEN_PATH, f"ApiKey {api_key}", "Token exchange")
    try:
        token = token.decode("ascii").strip()
    except UnicodeDecodeError:
        raise GarminError("Garmin returned an invalid access token.") from None
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2}", token):
        raise GarminError("Garmin returned an invalid access token.")
    return token


def fetch_json(connection, token, path, operation):
    body = request(connection, "GET", path, f"Bearer {token}", operation)
    if not body:
        return None
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise GarminError(f"{operation} returned invalid JSON.") from None


def fetch_activities(connection, token, start_date, end_date):
    activities = []
    while True:
        query = urlencode({
            "start": len(activities),
            "limit": PAGE_SIZE,
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
        })
        page = fetch_json(connection, token, f"{ACTIVITIES_PATH}?{query}", "Activity fetch")
        if not isinstance(page, list) or not all(isinstance(item, dict) for item in page):
            raise GarminError("Garmin returned an unexpected activity response.")
        activities.extend(page)
        if len(page) < PAGE_SIZE:
            return activities


def daily_records(connection, token, path, operation, *, collection=None, date_field="calendarDate"):
    records = fetch_json(connection, token, path, operation)
    if records is None:
        return {}
    if collection is not None:
        if not isinstance(records, dict) or collection not in records:
            raise GarminError(f"{operation} returned an unexpected response.")
        records = records[collection]
        if records is None:
            return {}
    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        raise GarminError(f"{operation} returned an unexpected response.")
    return {item[date_field]: item for item in records if isinstance(item.get(date_field), str)}


def daily_section(record, field):
    section = record.get(field)
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise GarminError(f"Garmin returned an unexpected daily {field} response.")
    return section


def fetch_daily_metrics(connection, token, start_date, end_date):
    daily = []
    batch_start = start_date
    while True:
        days = min(DAILY_BATCH_DAYS, (end_date - batch_start).days + 1)
        batch_end = batch_start + timedelta(days=days - 1)
        query = urlencode({"startDate": batch_start.isoformat(), "endDate": batch_end.isoformat()})
        date_path = f"{batch_start.isoformat()}/{batch_end.isoformat()}"
        summaries = daily_records(
            connection, token, f"/usersummary-service/v2/dailysummaries?{query}",
            "Daily summary fetch", collection="data",
        )
        sleep = daily_records(
            connection, token, f"/sleep-service/sleep/dailySleepSummariesByDate?{query}",
            "Sleep fetch",
        )
        hrv = daily_records(
            connection, token, f"/hrv-service/hrv/daily/{date_path}",
            "HRV fetch", collection="hrvSummaries",
        )
        weights = daily_records(
            connection, token, f"/weight-service/weight/range/{date_path}",
            "Weight fetch", collection="dailyWeightSummaries", date_field="summaryDate",
        )
        for offset in range(days):
            day = (batch_start + timedelta(days=offset)).isoformat()
            summary = summaries.get(day, {})
            heart_rate = daily_section(summary, "heartRate")
            movement = daily_section(summary, "movement")
            steps = daily_section(movement, "steps")
            latest_weight = daily_section(weights.get(day, {}), "latestWeight")
            weight_grams = latest_weight.get("weight")
            if weight_grams is not None and type(weight_grams) not in (int, float):
                raise GarminError("Garmin returned an unexpected daily weight value.")
            daily.append({
                "date": day,
                "sleep": sleep.get(day),
                "resting_heart_rate_bpm": heart_rate.get("restingValue"),
                "hrv": hrv.get(day),
                "weight_kg": weight_grams / 1000 if weight_grams is not None else None,
                "steps": steps.get("value"),
                "respiration": summary.get("respiration"),
                "acute_training_load": None,  # Garmin's daily score is unavailable via Personal API.
            })
        if batch_end == end_date:
            return daily
        batch_start = batch_end + timedelta(days=1)


def strip_fields(value, fields):
    if isinstance(value, dict):
        return {
            key: strip_fields(child, fields)
            for key, child in value.items()
            if key not in fields
        }
    if isinstance(value, list):
        return [strip_fields(item, fields) for item in value]
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=parse_date, metavar="YYYY-MM-DD")
    parser.add_argument("--end-date", type=parse_date, metavar="YYYY-MM-DD")
    parser.add_argument(
        "--include-daily", action="store_true",
        help="include one daily metrics row per date (acute training load is unavailable)",
    )
    parser.add_argument(
        "--include-gps", action="store_true",
        help="retain GPS coordinates, location names, routes, and tracks",
    )
    parser.add_argument(
        "--include-identifiers", action="store_true",
        help="retain Garmin account identifiers, owner names, and profile image URLs",
    )
    parser.add_argument(
        "--include-activity-ids", action="store_true",
        help="retain activityId and activityUUID",
    )
    args = parser.parse_args(argv)
    fields_to_strip = set()
    if not args.include_gps:
        fields_to_strip.update(GPS_FIELDS)
    if not args.include_identifiers:
        fields_to_strip.update(IDENTIFIER_FIELDS)
    if not args.include_activity_ids:
        fields_to_strip.update(ACTIVITY_ID_FIELDS)

    if (args.start_date is None) != (args.end_date is None):
        parser.error("--start-date and --end-date must be supplied together")
    end_date = args.end_date or date.today()
    start_date = args.start_date or (end_date - timedelta(days=29))
    if start_date > end_date:
        parser.error("--start-date must be on or before --end-date")

    try:
        api_key = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
        if not api_key:
            raise GarminError("Set the GARMIN_PERSONAL_API_KEY environment variable.")
        if any(not "!" <= char <= "~" for char in api_key):
            raise GarminError("GARMIN_PERSONAL_API_KEY contains invalid characters.")

        with closing(HTTPSConnection(HOST, timeout=30)) as connection:
            token = obtain_token(connection, api_key)
            activities = fetch_activities(connection, token, start_date, end_date)
            output = activities
            if args.include_daily:
                output = {
                    "activities": activities,
                    "daily": fetch_daily_metrics(connection, token, start_date, end_date),
                }
        if fields_to_strip:
            output = strip_fields(output, fields_to_strip)
        print(json.dumps(output, indent=2, allow_nan=False))
    except GarminError as error:
        print(error, file=sys.stderr)
        return 1
    except (ValueError, RecursionError):
        print("Garmin returned data that could not be exported as JSON.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
