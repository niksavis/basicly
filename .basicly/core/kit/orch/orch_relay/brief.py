from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from orch_state.goal_gate import DAILY as EXEMPT_DAILY

LIMIT = 30_000
STANDING_MAX = 10_000
STANDING_FILE = ".basicly-local/orchestrator/memory.md"
STANDING_HEADING = "## Principal's standing instructions"
NO_STANDING = f"none found in {STANDING_FILE}"
NOTE_MAX = 1_500
HANDOVER_MAX = 8_000
HANDOVER = "[handover"
OWNER = "[owner"
NO_SESSIONS = "no session has written its state yet"


@dataclass(frozen=True)
class Today:
    goals: Sequence[str] = ()
    exempt: Sequence[str] = ()
    standing: str = ""


NOTHING_TODAY = Today()


@dataclass(frozen=True)
class Note:
    at: str
    text: str


def notes(found: Sequence[dict[str, object]]) -> list[Note]:
    return [Note(str(note.get("at", "")), str(note.get("text", ""))) for note in found]


def _headings(lines: Sequence[str]) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            found.append((number, line))
    return found


def _section(lines: Sequence[str], start: int, stop: int) -> str:
    section = "\n".join(lines[start:stop]).strip()
    if len(section.encode("utf-8")) <= STANDING_MAX:
        return section
    kept = section.encode("utf-8")[:STANDING_MAX].decode("utf-8", "ignore")
    return f"{kept}\n... rest: read {STANDING_FILE}"


def standing(text: str) -> str:
    lines = text.splitlines()
    heads = _headings(lines)
    start = next((n for n, line in heads if line.startswith(STANDING_HEADING)), None)
    others = [line[3:].strip() for n, line in heads if n != start and "principal" in line.lower()]
    tail = (
        [f"other principal sections: {'; '.join(others)}; read {STANDING_FILE}"] if others else []
    )
    if start is None:
        return "\n".join([NO_STANDING, *tail]) if tail else ""
    stop = next((n for n, _ in heads if n > start), len(lines))
    return "\n".join([_section(lines, start, stop), *tail])


def _cut(text: str, room: int) -> str:
    flat = text.strip()
    return flat if len(flat) <= room else flat[: room - 3] + "..."


def _row(note: Note) -> str:
    return f"- {note.at[:16]} {_cut(note.text, NOTE_MAX)}"


def _size(lines: Sequence[str]) -> int:
    return len("\n".join(lines).encode("utf-8"))


def render(
    record: str,
    found: Sequence[Note],
    sessions: Sequence[str],
    limit: int = LIMIT,
    today: Today = NOTHING_TODAY,
) -> str:
    marks = [n for n, note in enumerate(found) if note.text.startswith(HANDOVER)]
    start = marks[-1] if marks else None
    later = list(found[start + 1 :]) if start is not None else list(found)
    owner = [note for note in later if note.text.startswith(OWNER)]
    head = [
        "standing instructions:",
        today.standing or NO_STANDING,
        "",
        f"record: {record}",
        "",
        "handover:",
        _cut(found[start].text, HANDOVER_MAX) if start is not None else "none found",
        "",
        f"goals of today ({len(today.goals)}):",
        *today.goals,
        "",
        f"exempt uses of today ({len(today.exempt)} of {EXEMPT_DAILY}):",
        *today.exempt,
        "",
        f"owner items ({len(owner)}):",
        *(_row(note) for note in owner),
        "",
        "sessions:",
        *(sessions or [NO_SESSIONS]),
        "",
    ]
    rows = [_row(note) for note in later if not note.text.startswith(OWNER)]
    total = len(rows)
    left = f"{total} older note(s) left out; read them with: tracker show {record}"
    while rows and _size([*head, f"later notes ({len(rows)} of {total}):", *rows, left]) > limit:
        rows.pop(0)
    tail = [f"{total - len(rows)} older note(s) left out; read them with: tracker show {record}"]
    return "\n".join([
        *head,
        f"later notes ({len(rows)} of {total}):",
        *rows,
        *(tail if len(rows) < total else []),
    ])


def read(state: Path | None, repo: Path) -> str:
    path = (state.parent if state is not None else repo) / STANDING_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"none found in {path}"
    except OSError, UnicodeDecodeError:
        return f"unreadable: {path}"
    return standing(text) or f"none found in {path}"
