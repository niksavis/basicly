from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

KIT_DIR = Path(__file__).parent.parent / ".basicly" / "core" / "kit" / "tracker"
TRIGGER = "When a person drafts a story, I want an agent to review it, so I can trust it."
SHAPED = ("--description", TRIGGER, "--acceptance", "- it is reviewed", "--requirements", "- none")


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = _load(KIT_DIR / "cli.py", "tracker_cli_close_by_landing")
closing = cli.commands.closing
events = cli.events


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    capsys.readouterr()
    cli.main(list(argv))
    return json.loads(capsys.readouterr().out)


def _create(capsys: pytest.CaptureFixture[str], ledger: Path, *extra: str) -> str:
    made = _run(capsys, "create", str(ledger), "--prefix", "acme", "--title", "draft", *extra)
    return made["record"]


def _git(args: Sequence[str], cwd: Path) -> str:
    words = list(args)
    if words[:2] == ["rev-parse", "--show-toplevel"]:
        return str(cwd) + "\n"
    if words[:3] == ["rev-parse", "-q", "--verify"] and words[3] != "refs/tags/v1.0.0":
        raise closing.SupersededError("no tag")
    return ""


def _task(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> tuple[Path, str]:
    ledger = tmp_path / "ledger"
    return ledger, _create(capsys, ledger, *SHAPED, "--field", "issue_type=task")


def test_close_no_longer_offers_the_landing_close(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger, record = _task(capsys, tmp_path)

    with pytest.raises(SystemExit):
        cli.main(["close", str(ledger), record, "--reason", "x", "--landed", "a" * 40])
    with pytest.raises(SystemExit):
        cli.main(["close", "--help"])

    assert "--landed" not in capsys.readouterr().out
    assert _run(capsys, "show", str(ledger), record)["status"] != "closed"


def test_a_task_without_evidence_still_owes_its_confirmation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger, record = _task(capsys, tmp_path)

    closed = _run(capsys, "close", str(ledger), record, "--reason", "done")

    assert "cannot complete" in closed["refused"], closed


def test_an_open_follow_up_of_an_earlier_landing_close_still_holds_the_parent_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger, record = _task(capsys, tmp_path)
    epic = _create(capsys, ledger, "--field", "issue_type=epic")
    _run(capsys, "dep", str(ledger), record, epic, "--type", "parent-child")
    followup = _create(capsys, ledger, "--field", f"followup_of={record}")

    held = _run(capsys, "close", str(ledger), epic, "--reason", "done", "--resolution", "cancelled")

    assert _run(capsys, "show", str(ledger), followup)["fields"]["followup_of"] == record
    assert "open follow-up" in held["refused"], held


def test_a_task_starts_without_a_review_but_not_without_criteria(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_AGENT", "owner")
    ledger, record = _task(capsys, tmp_path)
    bare = _create(capsys, ledger, "--description", TRIGGER, "--field", "issue_type=task")

    started = _run(capsys, "claim", str(ledger), record, "--to", "sam")
    refused = _run(capsys, "claim", str(ledger), bare, "--to", "sam")

    assert "refused" not in started, started
    assert "refused" in refused, refused


def test_superseded_by_names_an_existing_record_or_tag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(closing, "_git", _git)
    ledger, record = _task(capsys, tmp_path)
    _, other = _task(capsys, tmp_path)

    missing = _run(
        capsys, "close", str(ledger), record, "--reason", "old", "--superseded-by", "v9.9.9"
    )
    by_tag = _run(
        capsys, "close", str(ledger), record, "--reason", "old", "--superseded-by", "v1.0.0"
    )
    by_record = _run(
        capsys, "close", str(ledger), other, "--reason", "old", "--superseded-by", record
    )

    assert "names no record and no tag" in missing["refused"], missing
    assert "refused" not in by_tag, by_tag
    assert "refused" not in by_record, by_record
    assert _run(capsys, "show", str(ledger), record)["fields"]["superseded_by"] == "v1.0.0"
