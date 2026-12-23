#!/usr/bin/env python3
"""Rerun a CI run that failed only because GitHub never found it a runner.

    GH_TOKEN=... scripts/rerun_unstarted_ci.py OWNER/REPO RUN_ID

Run by .github/workflows/ios-retry.yml. After about 15 minutes without a macOS
runner GitHub fails the run with "The job was not acquired by Runner", having
run no steps. That was half of all the red iOS runs up to 2026-12-23. A run
that did start is never rerun, so a real failure stays red.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

MAX_RERUNS = 3
POLL_SECONDS = 60
READ_TRIES = 5


def should_rerun(run: dict, jobs: list[dict], newest_run_id: int) -> bool:
    return (
        # A run a newer push cancelled in the queue also has no steps, but its
        # conclusion is "cancelled".
        run["conclusion"] == "failure"
        and bool(jobs)
        and not any(job["steps"] for job in jobs)
        # ios.yml cancels a branch's in-progress run when another starts, so
        # rerunning an old one would kill the newer.
        and run["id"] == newest_run_id
    )


class GitHub:
    def __init__(self, repo: str):
        self.base = f"repos/{repo}/actions"

    def _api(self, path: str, *args: str, tries: int = READ_TRIES) -> dict:
        """Reads are retried: one 502 in an hour of polling must not end it."""
        command = ["gh", "api", f"{self.base}/{path}", *args]
        for left in reversed(range(tries)):
            try:
                done = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True)
                return json.loads(done.stdout or "{}")
            except subprocess.CalledProcessError:
                if not left:
                    raise
                time.sleep(10)
        raise AssertionError("unreachable")

    def run(self, run_id: int) -> dict:
        return self._api(f"runs/{run_id}")

    def jobs(self, run_id: int) -> list[dict]:
        return self._api(f"runs/{run_id}/jobs")["jobs"]

    def newest_run_id(self, run: dict) -> int:
        found = self._api(
            f"workflows/{run['workflow_id']}/runs",
            "--method", "GET", "-f", f"branch={run['head_branch']}", "-f", "per_page=1",
        )
        return found["workflow_runs"][0]["id"]

    def rerun(self, run_id: int) -> None:
        # Once: it may have worked despite an error, and a second is refused.
        self._api(f"runs/{run_id}/rerun", "--method", "POST", tries=1)


def retry(gh, run_id: int, sleep) -> int:
    """Reruns until the job starts or the limit; returns how many it took."""
    for reruns in range(MAX_RERUNS + 1):
        run = gh.run(run_id)
        if not should_rerun(run, gh.jobs(run_id), gh.newest_run_id(run)):
            print(f"Nothing to rerun: the run is {run['conclusion']}, or a newer one replaced it.", flush=True)
            return reruns
        if reruns == MAX_RERUNS:
            break
        gh.rerun(run_id)
        print(f"No runner took the job. Rerun {reruns + 1} of {MAX_RERUNS}.", flush=True)
        while True:
            sleep(POLL_SECONDS)  # first, so the old attempt's "completed" isn't read back
            if gh.run(run_id)["status"] == "completed":
                break
    print(f"::warning::Still no runner after {MAX_RERUNS} reruns.", flush=True)
    return MAX_RERUNS


if __name__ == "__main__":
    retry(GitHub(sys.argv[1]), int(sys.argv[2]), time.sleep)
