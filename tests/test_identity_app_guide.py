"""identity/APP.md tells Marlow how its own app works, so it can say where a
button or setting is. A renamed one would leave it sending people to something
that isn't there, so every bold name in the file has to be on screen in the
clients its section covers."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "identity" / "APP.md"
SOURCES = {
    "ios": [
        p
        for d in ("Marlow", "MarlowToday", "MarlowShare", "Shared")
        for p in (ROOT / "ios" / "Marlow" / d).rglob("*.swift")
        if "DebugFixtures" not in p.parts
    ],
    "web": [p for p in (ROOT / "web" / "src").rglob("*.ts*") if ".test." not in p.name],
}
# A section under any other heading describes both clients.
ONE_CLIENT = {"iPhone and iPad only": "ios", "Web app only": "web"}


def _on_screen(client: str) -> str:
    """What the client's code could show: quoted strings and JSX text, not
    comments or identifiers, which would let a removed button keep passing."""
    out: list[str] = []
    for path in SOURCES[client]:
        text = re.sub(r"^\s*(//|/?\*).*$", "", path.read_text(), flags=re.M)
        out += re.findall(r'"([^"\n]+)"', text)
        out += re.findall(r">([^<>{}]+)<", text)
        out += re.findall(r"^\s*([A-Z][^<>{}=;()]+)$", text, flags=re.M)
    return "\n".join(" ".join(s.split()) for s in out).lower()


def _missing(guide: str) -> list[str]:
    screens = {client: _on_screen(client) for client in SOURCES}
    missing = []
    for section in re.split(r"^## ", guide, flags=re.M)[1:]:
        heading, _, body = section.partition("\n")
        only = ONE_CLIENT.get(heading.strip())
        for name in re.findall(r"\*\*(.+?)\*\*", body, flags=re.S):
            name = " ".join(name.split())
            for client in [only] if only else sorted(SOURCES):
                if name.lower() not in screens[client]:
                    missing.append(f"{name} ({client})")
    return missing


def test_every_name_in_the_app_guide_is_on_screen() -> None:
    guide = GUIDE.read_text()
    assert len(re.findall(r"\*\*(.+?)\*\*", guide, flags=re.S)) > 20
    for heading in ONE_CLIENT:
        assert f"\n## {heading}\n" in guide
    assert _missing(guide) == []


def test_a_name_no_client_shows_is_caught() -> None:
    assert _missing("## Settings\nOpen **Frobnicate**.\n") == ["Frobnicate (ios)", "Frobnicate (web)"]
    # On iOS only, so a section about both clients can't claim it.
    assert _missing("## Settings\n**Take Photo**, **Leave voice mode**\n") == []
    assert _missing("## Web app only\n**Add Widget**\n") == ["Add Widget (web)"]


def test_the_rules_point_at_the_app_guide() -> None:
    assert "APP.md" in (ROOT / "identity" / "CLAUDE.md").read_text()
