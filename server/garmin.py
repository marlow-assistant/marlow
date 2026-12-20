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

NEVER RETRIED. A 401 means the key was deleted or has expired: the sync
stops and the user is told to make a new one. A 429 means Garmin's rate limit:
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


class GarminError(Exception):
    """A reason to show the user or the model."""


class KeyRejected(GarminError):
    """The key is deleted or expired: the user must make a new one."""


class RateLimited(GarminError):
    """Garmin's rate limit: stop for the day."""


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

    def _get(self, path: str, params: dict | None, accept: str) -> bytes:
        if not any(p.fullmatch(path) for p in ALLOWED):
            raise NotAllowed(f"{path} is not on the safe list")
        query = f"?{urlencode(params)}" if params else ""
        status, body = _send("GET", path + query, {"Accept": accept, "Authorization": f"Bearer {self._bearer()}"})
        if status in (401, 403):
            self._token = None
        _check(status)
        return body

    def get_json(self, path: str, params: dict | None = None) -> Any:
        body = self._get(path, params, "application/json")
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
