"""Garmin's Personal API: the key, the client, and the endpoints the box may
call (docs/tasks/garmin-sync.md).

Each user makes their own key in Garmin Connect (web, Settings, Personal API
token) and adds it on the box from the instance user's shell with
`python -m server.garmin add`. The key never passes through a turn: it lives
in the data dir, which every turn's sandbox replaces with an empty tmpfs
(boundaries.SECRET_PATHS), and only this process reads it. The key is traded
for a 24-hour bearer token; there is no password and no sign-in flow.

ONE KEY READS EVERYTHING ON THE ACCOUNT, nutrition and menstrual cycle
included: Garmin offers no narrower key. So `ALLOWED` is the scope, checked
before every request, and a test pins it. Widening it is a decision with its
own changes.json entry.

NEVER RETRIED. A 401 from the token exchange means the key was deleted or has
expired: the sync stops and the user is told to make a new one. A data call
refused (401 or 403) fails that call only and drops the token: it can be a
stale token or an endpoint this watch has nothing for, and only the token
exchange speaks for the key. A 429 means Garmin's rate limit:
the sync stops for the day. Neither is retried here or by the caller, because
hammering a refusal is how an account gets locked.
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode

from server.config import settings

HOST = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
TIMEOUT_SECONDS = 30.0
# Replace a token this long before it expires (Garmin's own client does the
# same), so a sync never starts on one that lapses mid-pass.
TOKEN_MARGIN_SECONDS = 3600
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
# `backfill` stops after this many passes of BACKFILL_BUDGET calls.
BACKFILL_PASSES = 10

_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
# The safe list (docs/tasks/garmin-sync.md, "Scope"). Matched against the whole
# path, so `..` or a suffix can't reach a neighbour.
ALLOWED: tuple[re.Pattern, ...] = tuple(re.compile(p) for p in (
    r"/activitylist-service/activities/search/activities",
    r"/download-service/files/activity/[0-9]{1,20}",
    r"/usersummary-service/v2/dailysummaries",
    r"/sleep-service/sleep/dailySleep",
    rf"/hrv-service/hrv/daily/{_DATE}/{_DATE}",
    r"/wellness-service/wellness/dailyHeartRate",
    rf"/metrics-service/metrics/maxmet/daily/{_DATE}/{_DATE}",
))


# Asked only by `python -m server.garmin probe`, run by hand, which prints
# field names and stores nothing: training readiness and status, an
# activity's own summary (recovery time?), and overnight SpO2 (2026-12-20).
# Moving one into ALLOWED is the decision ALLOWED's test describes.
PROBE_ONLY: tuple[re.Pattern, ...] = tuple(re.compile(p) for p in (
    r"/activity-service/activity/[0-9]{1,20}",
    rf"/metrics-service/metrics/trainingreadiness/{_DATE}",
    rf"/metrics-service/metrics/trainingstatus/aggregated/{_DATE}",
    rf"/wellness-service/wellness/daily/spo2/{_DATE}",
))


class GarminError(Exception):
    """A reason to show the user or the model."""


class KeyRejected(GarminError):
    """The key is deleted or expired: the user must make a new one."""


class RateLimited(GarminError):
    """Garmin's rate limit: stop for the day."""


class Refused(GarminError):
    """Garmin refused one data call (401 or 403). Not a verdict on the key."""


class NotFound(GarminError):
    """Garmin has nothing at that address (404): a workout imported from
    another app has no original file, for good."""


class NotAllowed(GarminError):
    """An endpoint off the safe list. A bug, never a user's doing."""


# --- the key ------------------------------------------------------------------

def key_path() -> Path:
    return settings.data_dir / "garmin_key.json"


def save_key(key: str) -> None:
    key = key.strip()
    if not key or len(key) > 4096 or any(c.isspace() for c in key):
        raise GarminError("that doesn't look like a Personal API key")
    path = key_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"key": key}, f)
        f.write("\n")
    os.replace(tmp, path)


def load_key() -> str | None:
    try:
        raw = json.loads(key_path().read_text())
    except (FileNotFoundError, ValueError):
        return None
    key = raw.get("key") if isinstance(raw, dict) else None
    return key if isinstance(key, str) and key else None


def remove_key() -> None:
    key_path().unlink(missing_ok=True)


# --- HTTP ---------------------------------------------------------------------

class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """The key and the token go only to Garmin's host: urllib would carry the
    Authorization header across a redirect."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


# Garmin's API host accepts TLS 1.3 only (found 2026-12-19: macOS's
# LibreSSL 2.8 Python couldn't connect at all). Say so up front.
_TLS = ssl.create_default_context()
_TLS.minimum_version = ssl.TLSVersion.TLSv1_3
_OPENER = urllib.request.build_opener(_NoRedirects, urllib.request.HTTPSHandler(context=_TLS))


def _urllib_transport(method: str, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, method=method, headers=headers)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, b""


TRANSPORT: Callable[[str, str, dict, float], tuple[int, bytes]] = _urllib_transport


def _now() -> float:
    return time.time()


def _send(method: str, path: str, headers: dict) -> tuple[int, bytes]:
    try:
        status, body = TRANSPORT(method, HOST + path, headers, TIMEOUT_SECONDS)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise GarminError(f"couldn't reach Garmin ({type(e).__name__})") from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise GarminError("Garmin's answer was too large")
    return status, body


def _expiry(token: str) -> float:
    """The JWT's `exp`, unverified: only to know when to ask again."""
    try:
        payload = token.split(".")[1]
        return float(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["exp"])
    except (IndexError, KeyError, TypeError, ValueError):
        raise GarminError("Garmin's token answer wasn't a token") from None


def _check(status: int) -> None:
    if status in (401, 403):
        raise KeyRejected("Garmin no longer accepts the key: it was deleted or has expired")
    if status == 429:
        raise RateLimited("Garmin's rate limit was reached")
    if status == 404:
        raise NotFound("Garmin answered 404")
    if not 200 <= status < 300:
        raise GarminError(f"Garmin answered {status}")


class Client:
    """One user's key. Holds the token in memory only."""

    def __init__(self, key: str) -> None:
        self._key = key
        self._token: str | None = None
        self._expires = 0.0

    def _bearer(self) -> str:
        if self._token is None or self._expires - _now() < TOKEN_MARGIN_SECONDS:
            self._token = None
            status, body = _send("POST", TOKEN_PATH, {"Accept": "*/*", "Authorization": f"ApiKey {self._key}"})
            _check(status)
            token = body.decode("ascii", "replace").strip()
            self._expires = _expiry(token)
            self._token = token
        return self._token

    def _get(self, path: str, params: dict | None, accept: str,
             allowed: tuple[re.Pattern, ...] = ALLOWED) -> bytes:
        if not any(p.fullmatch(path) for p in allowed):
            raise NotAllowed(f"{path} is not on the safe list")
        query = f"?{urlencode(params)}" if params else ""
        status, body = _send("GET", path + query, {"Accept": accept, "Authorization": f"Bearer {self._bearer()}"})
        if status in (401, 403):
            self._token = None
            raise Refused(f"Garmin refused {path.split('/')[1]} ({status})")
        _check(status)
        return body

    def get_json(self, path: str, params: dict | None = None) -> Any:
        return self._json(self._get(path, params, "application/json"))

    def probe_json(self, path: str, params: dict | None = None) -> Any:
        """For `probe` only: the safe list plus PROBE_ONLY."""
        return self._json(self._get(path, params, "application/json", ALLOWED + PROBE_ONLY))

    @staticmethod
    def _json(body: bytes) -> Any:
        if not body.strip():
            return None
        try:
            return json.loads(body)
        except ValueError:
            raise GarminError("Garmin's answer wasn't JSON") from None

    def download(self, activity_id: int) -> bytes:
        """The activity's original file: a ZIP holding its FIT file."""
        return self._get(f"/download-service/files/activity/{int(activity_id)}", None,
                         "application/zip, application/x-zip-compressed, application/octet-stream")


# --- the command line -------------------------------------------------------------

def _shape(value: Any, depth: int = 0) -> str:
    """Keys and types only, never values: safe to paste into a builder
    session when Garmin's answers need reading."""
    if isinstance(value, dict):
        if depth >= 4:
            return f"object({len(value)} keys)"
        inner = ", ".join(f"{k}: {_shape(v, depth + 1)}" for k, v in sorted(value.items()))
        return "{" + inner + "}"
    if isinstance(value, list):
        # A list doesn't use up a level: the records in it are what's wanted.
        return f"list[{len(value)}] of {_shape(value[0], depth)}" if value else "list[0]"
    return "null" if value is None else type(value).__name__


def _try_key(key: str) -> None:
    """One cheap call: the token exchange and the activity list for today."""
    from datetime import date

    today = date.today().isoformat()
    Client(key).get_json("/activitylist-service/activities/search/activities",
                         {"start": 0, "limit": 1, "startDate": today, "endDate": today})


def _lift_rejection() -> None:
    """Garmin accepts the key: a rejection recorded against it is over. A
    rate-limit pause is Garmin's, so it stays."""
    from server import garmin_store

    if garmin_store.store.state().get("error") == "key_rejected":
        garmin_store.store.update_state(error=None)


def _main(argv: list[str]) -> int:
    """`python -m server.garmin add | check | remove | shapes | probe | backfill [YYYY-MM-DD]`,
    run as the instance's user from its checkout (docs/tasks/garmin-sync.md)."""
    import getpass
    import sys
    from datetime import date, datetime, timedelta, timezone

    command = argv[0] if argv else ""
    try:
        if command == "add" and len(argv) == 1:
            print("Make a key in Garmin Connect on the web: Settings, Personal API token. Garmin shows it once.")
            key = getpass.getpass("Personal API key (not shown): ").strip()
            _try_key(key)
            save_key(key)
            _lift_rejection()
            print("Garmin accepted the key and it is saved. The sync starts within a few minutes, "
                  "inside the user's day.")
            return 0
        if command == "check" and len(argv) == 1:
            key = load_key()
            if key is None:
                raise GarminError("no key is set up on this box; add one with `python -m server.garmin add`")
            _try_key(key)
            _lift_rejection()
            print("Garmin accepts the key.")
            return 0
        if command == "remove" and len(argv) == 1:
            remove_key()
            print("Removed the key. Stored Garmin data stays until it is deleted from the app's Settings.")
            return 0
        if command == "shapes" and len(argv) == 1:
            key = load_key()
            if key is None:
                raise GarminError("no key is set up on this box")
            client = Client(key)
            day = date.today() - timedelta(days=1)
            week = (day - timedelta(days=6)).isoformat()
            yesterday = day.isoformat()
            from server.garmin_store import KEEP_DAYS
            kept = (day - timedelta(days=KEEP_DAYS - 1)).isoformat()
            for label, path, params in (
                ("activities", "/activitylist-service/activities/search/activities",
                 {"start": 0, "limit": 5, "startDate": week, "endDate": yesterday}),
                ("daily summaries", "/usersummary-service/v2/dailysummaries",
                 {"startDate": yesterday, "endDate": yesterday}),
                ("sleep", "/sleep-service/sleep/dailySleep", {"date": yesterday}),
                ("HRV", f"/hrv-service/hrv/daily/{week}/{yesterday}", None),
                ("heart rate", "/wellness-service/wellness/dailyHeartRate", {"date": yesterday}),
                # VO2 max has a date only when Garmin updated it: a week can be empty.
                ("VO2 max", f"/metrics-service/metrics/maxmet/daily/{kept}/{yesterday}", None),
            ):
                print(f"{label}: {_shape(client.get_json(path, params))}")
            return 0
        if command == "probe" and len(argv) == 1:
            # Field names only, stored nowhere: what else Garmin offers for
            # this watch, before deciding to fetch it (2026-12-20).
            key = load_key()
            if key is None:
                raise GarminError("no key is set up on this box")
            client = Client(key)
            yesterday = (date.today() - timedelta(days=1)).isoformat()
            latest = client.get_json("/activitylist-service/activities/search/activities", {"start": 0, "limit": 1})
            print(f"latest activity, as listed: {_shape(latest)}")
            probes = []
            if isinstance(latest, list) and latest and isinstance(latest[0], dict):
                activity_id = latest[0].get("activityId")
                if isinstance(activity_id, int):
                    probes.append(("latest activity, its own summary", f"/activity-service/activity/{activity_id}"))
            probes += [
                ("training readiness", f"/metrics-service/metrics/trainingreadiness/{yesterday}"),
                ("training status", f"/metrics-service/metrics/trainingstatus/aggregated/{yesterday}"),
                ("SpO2", f"/wellness-service/wellness/daily/spo2/{yesterday}"),
            ]
            for label, path in probes:
                try:
                    print(f"{label}: {_shape(client.probe_json(path))}")
                except (KeyRejected, RateLimited):
                    raise
                except GarminError as e:
                    print(f"{label}: not offered ({e})")
            if isinstance(latest, list) and latest and isinstance(latest[0], dict) \
                    and isinstance(latest[0].get("activityId"), int):
                # Message 140 in the activity file is undocumented (VO2 max,
                # recovery time), so its fields print by number beside what
                # the list says for the same activity: the only values this
                # prints, matched by hand, then only a field number goes into
                # the code (2026-12-20).
                from server import garmin_fit

                listed = latest[0]
                print("to match, the list says: "
                      f"VO2 max {listed.get('vO2MaxValue')}, aerobic {listed.get('aerobicTrainingEffect')}, "
                      f"anaerobic {listed.get('anaerobicTrainingEffect')}, load {listed.get('activityTrainingLoad')}")
                try:
                    for fields in garmin_fit.raw_fields(client.download(listed["activityId"]), 140):
                        print(f"message 140: {{{', '.join(f'{k}: {v}' for k, v in sorted(fields.items()))}}}")
                except garmin_fit.FitError as e:
                    print(f"message 140: file unreadable ({e})")
            return 0
        if command == "backfill" and len(argv) in (1, 2):
            from server import garmin_store, garmin_sync
            from server.todos import user_zone

            # No date: wellness only, for a refill after a fix to how a day is
            # read. Heart rate and sleep already stored aren't asked again, so
            # it is a few range calls, not the activity history.
            try:
                since = date.fromisoformat(argv[1]).isoformat() if len(argv) == 2 else None
            except ValueError:
                print("usage: python -m server.garmin backfill [YYYY-MM-DD]", file=sys.stderr)
                return 2
            key = load_key()
            if key is None:
                raise GarminError("no key is set up on this box")
            client, store = Client(key), garmin_store.store
            now = datetime.now(timezone.utc)
            zone = user_zone(now)
            today = now.astimezone(zone).date()
            wellness = (today - timedelta(days=garmin_store.KEEP_DAYS)).isoformat()
            print((f"Activities since {since}, and wellness" if since else "Wellness")
                  + f" for the last {garmin_store.KEEP_DAYS} days, one call every "
                  f"{garmin_sync.BACKFILL_PACE_SECONDS:g} seconds.")
            # Each pass stops at its budget and the next carries on: the
            # activity list where it got to, wellness MAX_RANGE_DAYS at a time.
            yesterday = (today - timedelta(days=1)).isoformat()
            # The apps show "syncing older data" while this mark is set. A
            # closed terminal (SIGHUP) or a kill (SIGTERM) still clears it.
            import signal

            for sig in (signal.SIGHUP, signal.SIGTERM):
                signal.signal(sig, lambda *_: sys.exit(1))
            store.update_state(backfilling=now.isoformat())
            try:
                for n in range(BACKFILL_PASSES):
                    garmin_sync.run_pass(client, store, datetime.now(timezone.utc), zone,
                                         activities_since=since if n == 0 else None,
                                         wellness_since=wellness if n == 0 else None,
                                         budget=garmin_sync.BACKFILL_BUDGET,
                                         pace=garmin_sync.BACKFILL_PACE_SECONDS)
                    state = store.state()
                    if state.get("error"):
                        raise GarminError(f"stopped: {state['error']}")
                    if "activities_resume" not in state and state.get("wellness_through", "") >= yesterday:
                        print(f"Done: {store.counts()}")
                        return 0
            finally:
                store.update_state(backfilling=None)
            print(f"Not finished after {BACKFILL_PASSES} passes; run the same command again to carry on. "
                  f"So far: {store.counts()}", file=sys.stderr)
            return 1
    except KeyRejected as e:
        print(f"Garmin rejected the key: {e}", file=sys.stderr)
        return 1
    except RateLimited:
        # By hand or not, a 429 pauses the server's sync until midnight too.
        from server import garmin_store, garmin_sync
        from server.todos import user_zone

        now = datetime.now(timezone.utc)
        garmin_store.store.update_state(error="rate_limited",
                                        paused_until=garmin_sync._next_midnight(now, user_zone(now)).isoformat())
        print("Garmin's rate limit was reached: nothing more until midnight, the sync included.", file=sys.stderr)
        return 1
    except GarminError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print("usage: python -m server.garmin add | check | remove | shapes | probe | backfill [YYYY-MM-DD]\n"
          "(add asks for the key at a hidden prompt; never put it on the command line)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    import sys

    sys.exit(_main(sys.argv[1:]))
