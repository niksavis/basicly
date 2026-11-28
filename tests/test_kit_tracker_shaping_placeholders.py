from __future__ import annotations

from typing import TYPE_CHECKING

from tests.test_kit_tracker_shaping import TRIGGER, _create, ledger, shaping

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

__all__ = ["ledger"]


def test_a_create_whose_context_holds_a_placeholder_names_it_in_the_remedy(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, report = _create(
        capsys,
        ledger,
        "--description",
        "## Context\n\nThe hint names <risk> and nothing else.",
        "--acceptance",
        "When a hint is shown, the tool shall name the risk.",
    )

    assert record.startswith("demo-")
    assert shaping.CONTEXT_HEADING in report["owed"]
    assert "the description reads '<risk>' as an unfilled placeholder" in report["remedy"]


def test_a_criterion_with_a_placeholder_names_it_in_the_remedy(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(
        capsys,
        ledger,
        "--description",
        TRIGGER,
        "--acceptance",
        "When a landing runs, it shall print <name> not run.",
    )

    assert "the acceptance criteria reads '<name>'" in report["remedy"]


def test_a_placeholder_in_backticks_is_text_and_names_nothing(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(
        capsys,
        ledger,
        "--description",
        "## Context\n\nThe hint names `<risk>` and the outcome is a clear hint.",
        "--acceptance",
        "When a hint is shown, the tool shall name the risk.",
    )

    assert shaping.CONTEXT_HEADING not in report["owed"]
    assert "placeholder" not in report["remedy"]
