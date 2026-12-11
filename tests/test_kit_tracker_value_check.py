from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_init import _code_repo, _empty, _run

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


CANCELLED = (
    "## Cancelled\nDecided by: the principal\nDecided at: 2026-12-10T21:44:29Z\n"
    "Record: {record}\nNo change was built."
)
NEEDS_CANCELLED = (
    "closing {record} as cancelled needs a '## Cancelled' section with 3 parts, each on its own "
    "line: 'Decided by: WHO', 'Decided at: UTC TIME like 2026-01-31T09:30:00Z' and "
    "'Record: {record}', then the sentence 'No change was built.'"
)


def _cancel(ledger: Path, section: str | None) -> str:
    record = _create(ledger, body())
    if section is not None:
        text = body() + "\n\n" + section.format(record=record)
        commands.update(ledger, record, fields={"description": text})
    return record


def test_a_cancelled_close_with_its_cancelled_section_needs_no_after_measurement(
    tmp_path: Path,
) -> None:
    ledger = tmp_path / "ledger"
    record = _cancel(ledger, CANCELLED)

    commands.close(ledger, [record], reason="not built", resolution="cancelled")

    assert queries.folded(ledger)[record].status == "closed"


@pytest.mark.parametrize(
    "section",
    [
        None,
        "## Cancelled",
        "## Cancelled\nDecided by: WHO\nDecided at: UTC TIME\nRecord: {record}",
        CANCELLED.replace("No change was built.", "Some change was built."),
        CANCELLED.replace("2026-12-10T21:44:29Z", "yesterday"),
        CANCELLED.replace("Record: {record}", "Record: other-1"),
    ],
)
def test_a_cancelled_close_without_a_valid_cancelled_section_is_refused(
    tmp_path: Path, section: str | None
) -> None:
    ledger = tmp_path / "ledger"
    record = _cancel(ledger, section)

    with pytest.raises(Refused) as refused:
        commands.close(ledger, [record], reason="not built", resolution="cancelled")

    assert str(refused.value) == NEEDS_CANCELLED.format(record=record)
    assert queries.folded(ledger)[record].status != "closed"


def test_a_completed_close_still_needs_the_after_measurement_whole_message(
    tmp_path: Path,
) -> None:
    ledger = tmp_path / "ledger"
    record = _cancel(ledger, CANCELLED)

    with pytest.raises(Refused) as refused:
        commands.close(ledger, [record], reason="shipped")

    assert str(refused.value) == (
        f"closing {record} needs its after-measurement: a '## After measurement' section "
        "with the script output and the full 40-character commit that recorded it"
    )


LEDGER = ".basicly/ledger"


@pytest.fixture
def vaulted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Path:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    repo = _code_repo(tmp_path)
    monkeypatch.chdir(repo)
    argv = ["vault-init", "--vault", str(_empty(tmp_path)), "--prefix", "acme", "--yes"]
    assert _run(argv, capsys)[0] == 0
    return repo


def _create_in_vault(description: str, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    fields = ["--field", "labels=overseer", "--field", "issue_type=task"]
    argv = ["create", LEDGER, "--title", "speed it up", "--description", description, *fields]
    return _run(argv, capsys)


def test_a_repository_with_a_vault_switches_the_value_check_on(
    vaulted: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _create_in_vault("## Context\nanything", capsys)[0] == 0

    code, shown = _run(["config", LEDGER, "set", "overseer_check", "true"], capsys)

    assert code == 0, shown
    assert (vaulted / shown["set"]["source"]).is_file()
    code, refused = _create_in_vault("## Context\nanything", capsys)
    assert code != 0
    assert "misses its value sections ## Failure" in refused["refused"]
    assert _create_in_vault(body(), capsys)[0] == 0
    rows = {row["name"]: row for row in _run(["config", LEDGER], capsys)[1]["settings"]}
    assert rows["overseer_check"]["value"] is True
    assert (rows["prefix"]["value"], rows["prefix"]["home"]) == ("acme", ".basicly-tracker.toml")
    assert _run(["config", LEDGER, "set", "overseer_check", "false"], capsys)[0] == 0
    assert _create_in_vault("## Context\nanything", capsys)[0] == 0


def test_writing_the_switch_keeps_the_session_brief_setting(
    vaulted: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = vaulted / ".basicly-tracker-settings.json"
    assert _run(["config", LEDGER, "set", "session_brief", "true"], capsys)[0] == 0
    rows = {row["name"]: row for row in _run(["config", LEDGER], capsys)[1]["settings"]}
    assert rows["session_brief"]["value"] is True

    code, shown = _run(["config", LEDGER, "set", "overseer_check", "true"], capsys)

    assert code == 0, shown
    held = json.loads(path.read_text(encoding="utf-8"))
    assert held == {"overseer_check": True, "session_brief": True}


@pytest.mark.parametrize(
    ("name", "value", "home"),
    [("prefix", "other", ".basicly-tracker.toml"), ("stale_days", "3", "stored in the vault")],
)
def test_a_setting_that_a_vault_project_cannot_write_names_its_home(
    vaulted: Path, capsys: pytest.CaptureFixture[str], name: str, value: str, home: str
) -> None:
    before = sorted(vaulted.rglob("*"))

    code, shown = _run(["config", LEDGER, "set", name, value], capsys)

    assert code == 1
    assert home in shown["refused"]
    assert f"`config {LEDGER}`" in shown["refused"]
    assert sorted(vaulted.rglob("*")) == before


def test_the_switch_in_the_vault_file_is_refused_with_the_command_that_sets_it(
    vaulted: Path,
) -> None:
    path = vaulted / ".basicly-tracker.toml"
    path.write_text(path.read_text(encoding="utf-8") + "overseer_check = true\n", encoding="utf-8")

    with pytest.raises(ValueError, match=r"run `config \.basicly/ledger set overseer_check true`"):
        settings.vault_config.load(vaulted)
