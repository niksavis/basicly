from __future__ import annotations

from tests.kit_modules import KIT, load

evidence = load(KIT / "evidence_checks.py", "basicly_tracker_kit_evidence_placeholder")
KEYS = set(evidence.PLANNED_CHECK_KEYS)


def _check(criterion: str) -> dict[str, object]:
    return {"criterion": criterion, "command": ["uv", "run", "pytest", "-q"], "expected": "passed"}


def test_a_criterion_with_an_angle_bracket_word_names_the_word_and_the_backticks() -> None:
    fault = evidence.entry_fault(
        _check("each line ends with send --file <relay file path>"), KEYS, False
    )

    assert fault is not None
    assert "'<relay file path>'" in fault
    assert "backticks" in fault


def test_the_same_criterion_in_backticks_is_accepted() -> None:
    assert (
        evidence.entry_fault(
            _check("each line ends with `send --file <relay file path>`"), KEYS, False
        )
        is None
    )


def test_an_empty_criterion_still_has_no_criterion_text() -> None:
    assert evidence.entry_fault(_check("  "), KEYS, False) == "has no criterion text"


def test_a_todo_criterion_is_told_to_reword_it() -> None:
    fault = evidence.entry_fault(_check("fix the TODO later"), KEYS, False)

    assert fault is not None
    assert "'TODO'" in fault
    assert "reword it" in fault
