from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from basicly import decompose, tracker
from basicly.config import load_sizing_config
from basicly.working_set import WorkingSetAdmission, admit_working_set

if TYPE_CHECKING:
    import pytest


def unsized(issue_id: str, absence: str = decompose.SCOPE_UNDECLARED) -> WorkingSetAdmission:
    return WorkingSetAdmission(
        issue_id=issue_id, sizing=None, violation=None, refused=False, absence=absence
    )


def test_a_lane_with_no_estimate_is_not_checked() -> None:

    assert unsized("basicly-a").checked is False


_OWNS = "".join(f"- `src/{name}.py`\n" for name in "abcde")
_READS = "## Working Set\n\n- `src/a.py`\n"


def _tree(repo: Path) -> None:
    (repo / "src").mkdir()
    for name in "abcde":
        (repo / "src" / f"{name}.py").write_text("x" * 16_000, encoding="utf-8")


def _admit(
    monkeypatch: pytest.MonkeyPatch, repo: Path, body: str, ceiling: int
) -> WorkingSetAdmission:
    record = {"issue_type": "task", "description": body}
    monkeypatch.setattr(tracker, "read_record", lambda _r, _b: record)
    sizing = replace(load_sizing_config(repo), working_set_max=ceiling)
    return admit_working_set(repo, "basicly-a", sizing)


def test_completing_a_scope_leaves_the_band_verdict_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _tree(tmp_path)
    ceiling = decompose.instruction_overhead(tmp_path) + 16_000
    narrow = _admit(monkeypatch, tmp_path, f"## Scope\n\n- `src/a.py`\n\n{_READS}", ceiling)
    complete = _admit(monkeypatch, tmp_path, f"## Scope\n\n{_OWNS}\n{_READS}", ceiling)

    assert narrow.sizing is not None and complete.sizing is not None
    assert narrow.sizing.estimate.total == complete.sizing.estimate.total
    assert (narrow.violation, complete.violation, complete.refused) == (None, None, False)


def test_the_same_completion_still_refuses_when_nothing_declares_a_working_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    _tree(tmp_path)
    ceiling = decompose.instruction_overhead(tmp_path) + 16_000
    refused = _admit(monkeypatch, tmp_path, f"## Scope\n\n{_OWNS}", ceiling)

    assert refused.refused is True
    assert refused.violation is not None
    assert decompose.WORKING_SET_HEADING in refused.violation
