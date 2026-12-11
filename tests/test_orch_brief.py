from __future__ import annotations

import importlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

brief = importlib.import_module("orch_relay.brief")


def _notes(*texts: str) -> list:
    return [brief.Note(f"2026-11-21T10:{n:02d}:00Z", text) for n, text in enumerate(texts)]


def test_the_brief_starts_at_the_newest_handover_and_lists_owner_items_first() -> None:
    found = _notes(
        "[handover old] goal A",
        "[state] before the new handover",
        "[handover new] goal B",
        "[decision] go on lane A",
        "[owner 2026-11-21] finish the kit",
    )

    shown = brief.render("dev-x", found, ["worker  working  5m lane A"])

    assert "goal B" in shown and "goal A" not in shown
    assert "before the new handover" not in shown
    owner, later = shown.index("owner items (1):"), shown.index("later notes (1 of 1):")
    assert owner < shown.index("finish the kit") < shown.index("sessions:") < later
    assert shown.index("go on lane A") > later
    assert "worker  working  5m lane A" in shown


def test_a_brief_over_the_limit_drops_the_oldest_later_notes_and_says_so() -> None:
    found = _notes("[handover] goal", *(f"[state] note {n} " + "x" * 900 for n in range(40)))

    shown = brief.render("dev-x", found, [], limit=20_000)

    assert len(shown.encode("utf-8")) <= 20_000
    assert "note 39" in shown and "note 0 " not in shown
    assert "older note(s) left out; read them with: tracker show dev-x" in shown
    assert brief.NO_SESSIONS in shown


def test_a_record_with_no_handover_shows_every_note_and_says_none_found() -> None:
    shown = brief.render("dev-x", _notes("[state] only note"), [])

    assert "handover:\nnone found" in shown
    assert "later notes (1 of 1):" in shown and "left out" not in shown


def test_the_goals_of_today_stand_before_the_owner_items() -> None:
    today = brief.Today(goals=["- proj: ship it"])
    shown = brief.render("dev-x", _notes("[handover] goal B"), [], today=today)

    assert "goals of today (1):\n- proj: ship it" in shown
    assert shown.index("goals of today") < shown.index("owner items (0):")


MEMORY = """# memory

## Lessons
- not standing

## Principal's standing instructions for the test (permanent)
- rule one
- rule two

## Later section
- not standing either
"""


def test_the_standing_instructions_print_first_and_stop_at_the_next_heading() -> None:
    rules = brief.standing(MEMORY)

    shown = brief.render("dev-x", _notes("[handover] goal"), [], today=brief.Today(standing=rules))

    assert shown.startswith("standing instructions:\n## Principal's standing instructions")
    assert "rule two" in shown
    assert "not standing" not in shown
    assert shown.index("rule two") < shown.index("record: dev-x") < shown.index("handover:")


def test_a_memory_without_the_section_says_none_found() -> None:
    assert brief.standing("# memory\n\n## Lessons\n- x\n") == ""

    shown = brief.render("dev-x", _notes("[handover] goal"), [])

    assert "standing instructions:\nnone found in .basicly-local/orchestrator/memory.md" in shown


def test_a_long_section_is_cut_and_names_the_file() -> None:
    long = "## Principal's standing instructions\n" + "- rule\n" * 3_000

    rules = brief.standing(long)

    assert len(rules.encode("utf-8")) <= brief.STANDING_MAX + 100
    assert rules.endswith("... rest: read .basicly-local/orchestrator/memory.md")


def test_another_principal_section_is_named_so_it_is_never_silent() -> None:
    text = MEMORY + "\n## Budget stop rule (principal, 2026-12-10)\n- stop\n"

    rules = brief.standing(text)

    assert "rule two" in rules
    assert rules.splitlines()[-1] == (
        "other principal sections: Budget stop rule (principal, 2026-12-10); "
        "read .basicly-local/orchestrator/memory.md"
    )


def test_a_heading_inside_a_fence_does_not_end_the_section() -> None:
    text = "## Principal's standing instructions\n- a\n```\n## not a heading\n```\n- b\n## Next\n"

    rules = brief.standing(text)

    assert "- b" in rules and "Next" not in rules


def test_the_brief_reads_the_workspace_memory_from_a_housed_project(tmp_path: Path) -> None:
    state = tmp_path / ".orchestrator"
    project = tmp_path / "project"
    memory = tmp_path / brief.STANDING_FILE
    both = "workspace root, repository root"

    shown = [brief.read(state, project)]
    assert shown[-1] == f"none found in {brief.STANDING_FILE} ({both})"
    memory.parent.mkdir(parents=True)
    memory.write_bytes(b"\xff\xfe not utf-8")
    shown.append(brief.read(state, project))
    assert shown[-1] == f"unreadable: {brief.STANDING_FILE} (workspace root)"
    memory.write_text(MEMORY, encoding="utf-8")
    shown.append(brief.read(state, project))
    assert "rule one" in shown[-1]
    shown.append(brief.read(None, project))
    assert shown[-1] == f"none found in {brief.STANDING_FILE} (repository root)"
    assert not any(str(tmp_path) in text for text in shown)


def test_the_repository_root_is_read_when_the_state_root_has_no_memory(tmp_path: Path) -> None:
    project = tmp_path / "project"
    memory = project / brief.STANDING_FILE
    memory.parent.mkdir(parents=True)
    memory.write_text(MEMORY, encoding="utf-8")

    assert "rule one" in brief.read(tmp_path / "elsewhere" / "state", project)


def test_a_tilde_line_inside_a_backtick_fence_does_not_close_it() -> None:
    text = (
        "## Principal's standing instructions\n- a\n```\n~~~\n## not a heading\n```\n"
        "- b\n## Next principal rule\n"
    )

    rules = brief.standing(text)

    assert "- b" in rules
    assert rules.splitlines()[-1].startswith("other principal sections: Next principal rule")


def test_the_other_sections_line_counts_within_the_cap() -> None:
    long = "## Principal's standing instructions\n" + "- rule\n" * 3_000
    others = "".join(f"## Principal note {n} " + "x" * 80 + "\n" for n in range(200))

    rules = brief.standing(long + others)

    assert len(rules.encode("utf-8")) <= brief.STANDING_MAX
    assert "other principal sections: Principal note 0" in rules
