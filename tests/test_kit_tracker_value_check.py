from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


commands = _load(KIT_DIR / "commands.py", "tracker_commands_value_check")
queries = commands.queries
value_check = _load(KIT_DIR / "value_check.py", "tracker_value_check")
settings = _load(KIT_DIR / "settings.py", "tracker_settings_value_check")
Refused = commands.values.RefusedValueError
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def body(failure: str = "orch brief takes 40 s per start", after: str = "") -> str:
    parts = {
        "## Failure": failure,
        "## Evidence": "time orch brief printed 40.2 s",
        "## Metric": "seconds per orch brief",
        "## Baseline": "40 s over the last 7 days",
        "## Target": "10 s",
        "## Build cost": "2 five_hour points, 0 USD",
        "## Revert plan": "revert commit ordered by the orchestrator",
        "## Check date": "2026-12-09",
    }
    if after:
        parts["## After measurement"] = after
    return "\n\n".join(f"{heading}\n{text}" for heading, text in parts.items())


def _create(
    ledger: Path, description: str, labels: list[str] | None = None, checked: bool = True
) -> str:
    if not ledger.exists():
        ledger.mkdir(parents=True)
        if checked:
            settings.write(ledger, "overseer_check", "true")
    before = set(queries.folded(ledger))
    found: dict[str, object] = {
        "title": "speed up orch brief",
        "issue_type": "task",
        "description": description,
    }
    found["labels"] = ["overseer"] if labels is None else labels
    commands.create_root(ledger, found, prefix="acme")
    (record,) = set(queries.folded(ledger)) - before
    return record


def test_an_overseer_record_without_its_value_sections_is_refused(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger"

    with pytest.raises(Refused, match="misses its value sections ## Failure, ## Evidence"):
        _create(ledger, "## Context\nmake it faster")
    assert _create(ledger, body())


def test_a_ledger_without_overseer_check_accepts_an_incomplete_overseer_record(
    tmp_path: Path,
) -> None:
    ledger = tmp_path / "ledger"

    record = _create(ledger, "## Context\nanything", checked=False)

    assert queries.folded(ledger)[record].fields["labels"]
    with pytest.raises(
        settings.templates.TemplateError, match="overseer_check must be true or false"
    ):
        settings.write(ledger, "overseer_check", '"yes"')


def test_a_record_without_the_overseer_label_is_not_checked(tmp_path: Path) -> None:
    assert _create(tmp_path / "ledger", "## Context\nanything", labels=["harness"])


def test_adding_the_overseer_label_to_an_incomplete_record_is_refused(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger"
    record = _create(ledger, "## Context\nanything", labels=[])

    with pytest.raises(Refused, match="misses its value sections"):
        commands.update(ledger, record, add_labels=["overseer"])


def test_a_classifier_refusal_is_no_improvement_defect(tmp_path: Path) -> None:
    with pytest.raises(Refused, match="item for the person"):
        _create(tmp_path / "ledger", body(failure="a classifier refusal stopped git push"))


def test_a_third_overseer_record_in_progress_is_refused() -> None:
    events = commands.events
    held = {"labels": "overseer", "description": body()}
    states = {
        key: events.RecordState(key, status="in_progress", fields=dict(held))
        for key in ("acme-1", "acme-2")
    }
    states["acme-3"] = events.RecordState("acme-3", status="open", fields=dict(held))
    start = [events.Draft("acme-3", events.KIND_STATUS, {"status": "in_progress"})]
    shaping = commands.values.fields.shaping

    with pytest.raises(Refused, match=r"at most 2 run at once \(acme-1, acme-2\)"):
        value_check.refuse(events, states, start, shaping, Refused)
    del states["acme-2"]
    value_check.refuse(events, states, start, shaping, Refused)


def test_a_comment_on_an_incomplete_overseer_record_is_not_refused() -> None:
    events = commands.events
    held = {"labels": "overseer", "description": "## Context\nold"}
    states = {"acme-1": events.RecordState("acme-1", status="open", fields=held)}
    note = [events.Draft("acme-1", events.KIND_COMMENT, {"text": "progress"})]
    shaping = commands.values.fields.shaping

    value_check.refuse(events, states, note, shaping, Refused)


def test_closing_needs_a_script_made_after_measurement_with_its_commit(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger"
    record = _create(ledger, body(after="brief took 9.8 s"))

    with pytest.raises(Refused, match="needs its after-measurement"):
        commands.close(ledger, [record], reason="faster brief shipped")

    view = {"description": body(after=f"9.8 s, commit {COMMIT}"), "moved": "closed"}
    shaping = commands.values.fields.shaping
    assert not value_check.problem(record, view, {}, shaping.section_text, shaping.states_something)
