"""Jobs whose early run was held today, so their late run knows to come
(docs/tasks/later-start.md).

The settings can't answer that by themselves: they can change between the two
runs. Asked again at the later time, a briefing that came at 7:30 came a second
time if the later start was turned on after it, and one being held never came
if the region changed meanwhile (/code-review, 2026-12-26). On disk because an
update can restart the server in between.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import date
from pathlib import Path

from server.config import settings
from server.log import get_logger

logger = get_logger(__name__)


class HeldJobs:
    def __init__(self, path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._path = path

    def _file(self) -> Path:
        return self._path if self._path is not None else settings.held_jobs_path

    def _read(self) -> dict[str, str]:
        """Job key -> the date it was held. A damaged file reads as empty."""
        try:
            data = json.loads(self._file().read_text())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            logger.warning("could not read the held jobs: %s", e)
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict[str, str]) -> None:
        path = self._file()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data))
        tmp.chmod(0o600)
        os.replace(tmp, path)

    def hold(self, key: str, day: date) -> None:
        """Raises OSError if it can't be kept: the caller then runs the job
        now, because no late run would come for it."""
        with self._lock:
            # Only today's: older ones can never be released.
            held = {k: v for k, v in self._read().items() if v == day.isoformat()}
            self._write({**held, key: day.isoformat()})

    def release(self, key: str, day: date) -> bool:
        """Whether `key` was held on `day`. It no longer is afterwards."""
        with self._lock:
            held = self._read()
            if key not in held:
                return False
            was_today = held.pop(key) == day.isoformat()
            try:
                self._write(held)
            except OSError as e:
                logger.error("could not clear held job %r: %s", key, e)
            return was_today

    def _reset_for_tests(self) -> None:
        with self._lock:
            self._file().unlink(missing_ok=True)


held_jobs = HeldJobs()
