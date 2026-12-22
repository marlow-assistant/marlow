#!/usr/bin/env python3
"""Check that a pull request's description answers the four questions a merge
depends on (docs/marlow-v2-workflow.md, "What the description must say").

    git diff --name-only BASE HEAD | scripts/check_pr_description.py EVENT.json

EVENT.json is GitHub's event payload. Run by .github/workflows/pr.yml.

The description is untrusted: anyone can open a PR on a public repo. It is read
from the file, never put in a shell command, and only file names matched by
DOC_NAME are ever printed back.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LABELS = ("Task doc", "Review", "What's new", "Identity")
DOC_NAME = re.compile(r"[\w.-]+\.md\b")
NONE = re.compile(r"(?:none|n/a)\b[\W_]*", re.I)


def _docs_only(changed: list[str]) -> bool:
    """The pre-push hook's rule: docs/** and top-level *.md. identity/ is not docs."""
    return bool(changed) and all(
        f.startswith("docs/") or ("/" not in f and f.endswith(".md")) for f in changed
    )


def _answers(body: str) -> dict[str, str]:
    """The first non-empty answer to each label, with Markdown dressing ignored."""
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S).replace("\u2019", "'")
    found: dict[str, str] = {}
    for line in text.splitlines():
        for label in LABELS:
            m = re.match(rf"\s*(?:[-*]\s+)?\**{label}\**\s*:\**(.*)", line, re.I)
            if m and m[1].strip():
                found.setdefault(label, m[1].strip())
    return found


def problems(body: str, changed: list[str]) -> list[str]:
    """What is missing or wrong, one sentence each. Empty means it passes."""
    if _docs_only(changed):
        return []
    answers = _answers(body)
    out = []
    # Whether the PR changes the file each answer is about.
    touched = {
        "What's new": ("changes.json", "changes.json" in changed),
        "Identity": ("identity/", any(f.startswith("identity/") for f in changed)),
    }
    for label in LABELS:
        answer = answers.get(label, "")
        none = NONE.match(answer)
        if not answer:
            out.append(f'Add a line "{label}: ...", or "{label}: none, and why".')
        elif none and not answer[none.end():]:
            out.append(f'"{label}: none" needs a reason.')
        elif label == "Task doc" and not none:
            named = sorted(set(DOC_NAME.findall(answer)))
            if not named:
                out.append('"Task doc" must name the file, like docs/tasks/example.md.')
            for name in named:
                if f"docs/tasks/{name}" not in changed:
                    out.append(f"Task doc {name} is named but this PR doesn't change it. Update its Status line.")
        elif label in touched:
            path, changes_it = touched[label]
            if none and changes_it:
                out.append(f'"{label}" says none, but this PR changes {path}.')
            elif not none and not changes_it:
                out.append(f'"{label}" says something changed, but this PR doesn\'t change {path}.')
    return out


def main(argv: list[str]) -> int:
    event = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    changed = [line.strip() for line in sys.stdin if line.strip()]
    found = problems(event["pull_request"].get("body") or "", changed)
    for problem in found:
        print(f"::error::{problem}")
    if found:
        print('\nThe four lines are described in docs/marlow-v2-workflow.md, "What the description must say".')
        print("Editing the description runs this check again.")
        return 1
    print("The description covers the task doc, review, What's new and identity.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
