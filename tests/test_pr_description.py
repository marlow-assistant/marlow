"""scripts/check_pr_description.py: the description answers four questions, and
the answers match the files the PR changes.

Why it exists (2026-12-22): a PR shipped the photo viewer and left its task doc
saying "not started, ready to build" for five weeks, against a written rule.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_pr_description.py"
sys.path.insert(0, str(SCRIPT.parent))
from check_pr_description import problems  # noqa: E402

CODE = ["server/queue.py", "tests/test_queue.py"]
FULL = CODE + ["docs/tasks/image-viewer.md", "changes.json", "identity/CLAUDE.md"]


def body(**over):
    lines = {
        "Task doc": "none: a small fix",
        "Review": "`/code-review high`, two findings, both fixed",
        "What's new": "none: nothing a user would notice",
        "Identity": "none: Marlow's tools are unchanged",
    }
    lines.update(over)
    return "Fixes a thing.\n\n" + "\n".join(f"{k}: {v}" for k, v in lines.items() if v is not None)


def test_a_full_description_passes():
    assert problems(body(), CODE) == []
    said = body(**{"Task doc": "docs/tasks/image-viewer.md", "What's new": "entry 48", "Identity": "updated"})
    assert problems(said, FULL) == []


@pytest.mark.parametrize("label", ["Task doc", "Review", "What's new", "Identity"])
def test_each_line_is_required(label):
    (problem,) = problems(body(**{label: None}), CODE)
    assert label in problem


@pytest.mark.parametrize("value", ["", "   ", "<!-- which doc? -->", "none", "None.", "n/a", "none:"])
def test_an_empty_answer_or_a_bare_none_is_not_an_answer(value):
    (problem,) = problems(body(Review=value), CODE)
    assert "Review" in problem


def test_an_empty_description_names_every_line():
    assert len(problems("", CODE)) == 4


def test_a_named_task_doc_must_be_in_the_pr():
    # The image viewer's case: the doc was named and never touched.
    (problem,) = problems(body(**{"Task doc": "`docs/tasks/image-viewer.md`"}), CODE)
    assert "image-viewer.md" in problem
    (problem,) = problems(body(**{"Task doc": "image-viewer.md"}), CODE)
    assert "image-viewer.md" in problem


def test_every_named_task_doc_must_be_in_the_pr():
    said = body(**{"Task doc": "image-viewer.md and share-and-files.md"})
    (problem,) = problems(said, CODE + ["docs/tasks/image-viewer.md"])
    assert "share-and-files.md" in problem and "image-viewer.md" not in problem


def test_a_task_doc_answer_has_to_name_a_file():
    (problem,) = problems(body(**{"Task doc": "updated"}), CODE)
    assert "Task doc" in problem


@pytest.mark.parametrize(("label", "path"), [("What's new", "changes.json"), ("Identity", "identity/CLAUDE.md")])
def test_the_answer_matches_the_files(label, path):
    (problem,) = problems(body(**{label: "updated"}), CODE)
    assert label in problem
    (problem,) = problems(body(), CODE + [path])
    assert label in problem


def test_formatting_a_person_would_use_is_fine():
    said = (
        "- **Task doc:** none, a small fix\r\n"
        "* **Review**: `/code-review high`: no findings\r\n"
        "what’s new: None (nothing visible)\r\n"
        "  Identity: n/a, no affordance moved\r\n"
    )
    assert problems(said, CODE) == []


def test_a_docs_only_pr_is_exempt_but_identity_is_not_docs():
    assert problems("", ["docs/tasks/backlog.md", "README.md"]) == []
    assert problems("", ["docs/tasks/backlog.md", "identity/CLAUDE.md"])


def test_an_unknown_file_list_is_not_docs_only():
    assert problems("", [])


def run(tmp_path, event, changed):
    (tmp_path / "event.json").write_text(json.dumps(event))
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "event.json")],
        input="\n".join(changed), capture_output=True, text=True,
    )


def test_the_command_reads_the_event_and_fails_with_reasons(tmp_path):
    good = run(tmp_path, {"pull_request": {"body": body()}}, CODE)
    assert good.returncode == 0, good.stdout + good.stderr
    bad = run(tmp_path, {"pull_request": {"body": None}}, CODE)
    assert bad.returncode == 1
    assert "Task doc" in bad.stdout and "Identity" in bad.stdout


def test_the_description_cannot_inject_a_workflow_command(tmp_path):
    # Anyone can open a PR here, and the runner acts on stdout lines that start "::".
    sneaky = body(**{"Task doc": "x.md\n::add-mask::a\n::set-output name=a::b.md"})
    out = run(tmp_path, {"pull_request": {"body": sneaky}}, CODE)
    assert not [l for l in out.stdout.splitlines() if l.startswith("::") and not l.startswith("::error::")]


def test_the_template_asks_for_every_line_and_does_not_pass_unfilled():
    template = (SCRIPT.parent.parent / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    assert len(problems(template, CODE)) == 4
    for label in ("Task doc", "Review", "What's new", "Identity"):
        template = template.replace(f"- {label}:", f"- {label}: none, because")
    assert problems(template, CODE) == []
