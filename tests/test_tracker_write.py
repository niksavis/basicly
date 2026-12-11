from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from basicly import cli, lane_sweep, owned_store, policy, tracker, tracker_write
from tests import flipped_tracker
from tests.tracker_process_fixture import recorded_review

ROOT = "tw-1"


@pytest.fixture(autouse=True)
def no_spawn(monkeypatch: pytest.MonkeyPatch) -> None:

    def refuse(cmd: list[str], **_kwargs: object) -> None:
        pytest.fail(f"a tracker write spawned a process: {cmd}")

    monkeypatch.setattr(subprocess, "run", refuse)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = flipped_tracker.flipped_repo(tmp_path)
    (root / "basicly.toml").write_text(
        '[tracker]\nmode = "owned"\nprefix = "tw"\n', encoding="utf-8"
    )
    flipped_tracker.seed(root, ROOT, title="the root")
    monkeypatch.chdir(root)
    return root


def test_a_field_write_lands_and_is_readable_back(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["tracker", "write", "--", "update", ROOT, "-p", "1"]) == 0

    assert "recorded" in capsys.readouterr().out
    assert (tracker.read_record(repo, ROOT) or {})["priority"] == 1


@pytest.mark.usefixtures("repo")
def test_a_create_prints_json_only_when_the_caller_asked_for_it(
    capsys: pytest.CaptureFixture[str],
) -> None:

    argv = ["tracker", "write", "--", "create", "a child", "-t", "task", "--parent", ROOT]

    assert cli.main([*argv, "--json"]) == 0
    minted = json.loads(capsys.readouterr().out)["id"]
    assert minted.rpartition(".")[0] == ROOT

    assert cli.main(argv) == 0
    prose = capsys.readouterr().out
    assert prose.startswith("created: ")
    assert not prose.lstrip().startswith("{")


@pytest.mark.usefixtures("repo")
def test_a_create_that_owes_a_section_says_so_and_still_creates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    body = "## Trigger\n\nWhen X, I want the ledger folded, so the ledger compacts again."
    argv = ["tracker", "write", "--", "create", "owes", "-t", "task", "-d", body]
    argv += ["--acceptance", "- [ ] it exists", "--requirements", "It exists."]

    assert cli.main(argv) == 0

    out = capsys.readouterr()
    assert out.out.startswith("created: tw-")
    assert "owes ## Context" in out.err
    assert "so I can" in out.err


@pytest.mark.usefixtures("repo")
def test_a_shaped_capture_reports_process_evidence_it_still_owes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    body = "## Trigger\n\nWhen X happens, I want a record, so I can track it."
    argv = ["tracker", "write", "--", "create", "shaped", "-t", "feature", "-d", body]
    argv += ["--acceptance", "- [ ] it exists", "--requirements", "It exists."]

    assert cli.main(argv) == 0

    assert "Confirmation Plan" in capsys.readouterr().err


def test_a_close_prints_what_the_record_asked_for_before_claiming_it(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    cli.main([
        "tracker",
        "write",
        "--",
        "update",
        ROOT,
        "--acceptance-criteria",
        "Given a backlog when it is read then it is ordered",
    ])
    capsys.readouterr()

    tracker.write(
        repo,
        [
            "update",
            ROOT,
            "--description",
            "When a backlog is read, I want it ordered, so I can choose the next task.",
            "--requirements",
            "Use existing ordering.",
        ],
    )
    recorded_review(
        owned_store.kit(repo, "commands"), tracker.ledger_dir(repo), ROOT, completed=True
    )
    assert cli.main(["tracker", "write", "--", "close", ROOT, "--reason", "shipped"]) == 0

    out = capsys.readouterr().out
    assert "which asked for" in out
    assert "then it is ordered" in out
    assert (tracker.read_record(repo, ROOT) or {})["status"] == "closed"


def test_a_label_write_accumulates_and_the_lane_query_finds_it(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["tracker", "write", "--", "update", ROOT, "--add-label", "cut-a"]) == 0
    assert cli.main(["tracker", "write", "--", "update", ROOT, "--add-label", "cut-b"]) == 0
    capsys.readouterr()

    assert (tracker.read_record(repo, ROOT) or {})["labels"] == ["cut-a", "cut-b"]

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--remove-label", "cut-a"]) == 0

    assert (tracker.read_record(repo, ROOT) or {})["labels"] == ["cut-b"]


@pytest.mark.usefixtures("repo")
def test_naming_no_subcommand_refuses_and_says_what_one_looks_like(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["tracker", "write", "--"]) == 2

    assert "name a subcommand" in capsys.readouterr().out


@pytest.mark.usefixtures("repo")
def test_a_write_with_no_translation_stops_rather_than_landing_half(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["tracker", "write", "--", "reopen", ROOT]) != 0

    refusal = capsys.readouterr().err
    assert "'reopen'" in refusal
    assert "comments add" in refusal


def test_the_read_only_guard_binds_this_surface_too(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    with policy.preflight_gate(policy.DOR_GATE):
        assert cli.main(["tracker", "write", "--", "close", ROOT, "--reason", "no"]) != 0

    err = capsys.readouterr().err
    assert policy.DOR_GATE in err
    assert "close writes" in err
    assert (tracker.read_record(repo, ROOT) or {})["status"] == "open"


def test_a_field_driven_a_then_b_then_a_records_the_third_write(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--add-label", "live-demo"]) == 0
    assert cli.main(["tracker", "write", "--", "update", ROOT, "--remove-label", "live-demo"]) == 0
    capsys.readouterr()

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--add-label", "live-demo"]) == 0

    assert "recorded:" in capsys.readouterr().out
    assert (tracker.read_record(repo, ROOT) or {})["labels"] == ["live-demo"]


def test_a_status_the_record_left_is_written_again_and_reads_back(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    argv = ["tracker", "write", "--", "create", "a child", "-t", "task", "--parent", ROOT]
    assert cli.main([*argv, "--json"]) == 0
    minted = json.loads(capsys.readouterr().out)["id"]

    assert cli.main(["tracker", "write", "--", "update", minted, "--status", "deferred"]) == 0
    assert (tracker.read_record(repo, minted) or {})["status"] == "deferred"
    capsys.readouterr()

    assert cli.main(["tracker", "write", "--", "update", minted, "--status", "open"]) == 0

    assert "recorded:" in capsys.readouterr().out
    assert (tracker.read_record(repo, minted) or {})["status"] == "open"


def test_replaying_a_verb_that_writes_two_events_is_still_one_replay(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    argv = [
        "tracker",
        "write",
        "--",
        "close",
        ROOT,
        "--reason",
        "No longer needed.",
        "--resolution",
        "cancelled",
    ]
    assert cli.main(argv) == 0
    capsys.readouterr()
    before = len(flipped_tracker.ledger_events(repo))

    assert cli.main(argv) == 1

    assert "already recorded" in capsys.readouterr().out
    assert len(flipped_tracker.ledger_events(repo)) == before


def test_a_write_stating_two_facts_the_record_already_reads_appends_nothing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--status", "open"]) == 0
    assert cli.main(["tracker", "write", "--", "update", ROOT, "-p", "2"]) == 0
    capsys.readouterr()
    before = len(flipped_tracker.ledger_events(repo))

    argv = ["tracker", "write", "--", "update", ROOT, "-p", "2", "--status", "open"]
    assert cli.main(argv) == 1

    assert "already recorded" in capsys.readouterr().out
    assert len(flipped_tracker.ledger_events(repo)) == before


def test_replaying_one_identical_write_is_reported_and_exits_non_zero(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    assert cli.main(["tracker", "write", "--", "update", ROOT, "-p", "2"]) == 0
    assert "recorded:" in capsys.readouterr().out

    assert cli.main(["tracker", "write", "--", "update", ROOT, "-p", "2"]) == 1

    assert "already recorded" in capsys.readouterr().out
    assert (tracker.read_record(repo, ROOT) or {})["priority"] == 2


def _hold_the_ledger_lock(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    kit = tracker.kit(repo)
    real = kit.events.LedgerLock
    owner = real(tracker.ledger_dir(repo)).acquire()

    def _no_wait(directory: Path, **_kwargs: object) -> object:
        return real(directory, timeout_s=0.0)

    monkeypatch.setattr(kit.events, "LedgerLock", _no_wait)
    return owner


def test_a_landed_write_names_the_fact_it_appended_rather_than_the_argv(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    assert cli.main(["tracker", "write", "--", "update", ROOT, "-p", "1"]) == 0

    out = capsys.readouterr().out
    assert f"recorded: {ROOT} --priority=1" in out
    assert (tracker.read_record(repo, ROOT) or {})["priority"] == 1


def test_a_write_the_store_does_not_keep_is_reported_as_not_recorded(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:

    kit = tracker.kit(repo)
    log = kit.events.append_target(tracker.ledger_dir(repo))
    appended = kit.events.append

    def _append_then_lose_it(*args: object, **kwargs: object) -> object:
        held = log.read_bytes()
        landed = appended(*args, **kwargs)
        log.write_bytes(held)
        return landed

    monkeypatch.setattr(kit.events, "append", _append_then_lose_it)

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--assignee", "probe"]) != 0

    err = capsys.readouterr().err
    assert "not recorded" in err
    assert f"{ROOT} --assignee=probe" in err
    assert (tracker.read_record(repo, ROOT) or {}).get("assignee") is None


def test_a_write_that_cannot_take_the_lock_says_so_and_that_it_may_be_retried(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:

    owner = _hold_the_ledger_lock(repo, monkeypatch)
    try:
        assert cli.main(["tracker", "write", "--", "update", ROOT, "--assignee", "probe"]) == 1
    finally:
        owner.release()

    err = capsys.readouterr().err
    assert "not recorded" in err
    assert "running it again is safe" in err
    assert (tracker.read_record(repo, ROOT) or {}).get("assignee") is None


def test_a_write_landing_beside_a_fact_the_ledger_held_reports_both(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    assert cli.main(["tracker", "write", "--", "update", ROOT, "--title", "one"]) == 0
    capsys.readouterr()

    argv = ["tracker", "write", "--", "update", ROOT, "--title", "one", "--assignee", "n"]
    assert cli.main(argv) == 0

    out = capsys.readouterr().out
    assert f"recorded: {ROOT} --assignee=n" in out
    assert "and 1 fact(s) the ledger already held" in out
    assert (tracker.read_record(repo, ROOT) or {})["assignee"] == "n"


def test_a_close_in_a_git_checkout_sweeps_the_lanes_of_its_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    swept: list[str] = []

    def sweep(_cwd: Path, record: str, _environ: object) -> list[str]:
        swept.append(record)
        return [f"lane sweep: removed harness/{record}"]

    monkeypatch.setattr(lane_sweep, "after_close", sweep)

    tracker_write._sweep_after_close([ROOT])

    assert swept == [ROOT]
    assert f"lane sweep: removed harness/{ROOT}" in capsys.readouterr().out


def test_a_close_outside_a_git_checkout_sweeps_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def sweep(*_a: object) -> list[str]:
        pytest.fail("the sweep ran outside a git checkout")

    monkeypatch.setattr(lane_sweep, "after_close", sweep)

    tracker_write._sweep_after_close([ROOT])

    assert not (repo / ".git").exists()


@pytest.mark.usefixtures("repo")
def test_a_recorded_close_asks_for_the_sweep_of_its_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[list[str]] = []
    monkeypatch.setattr(tracker, "write", lambda _root, _argv: tracker.WriteReceipt(("closed",), 0))
    monkeypatch.setattr(tracker_write, "_sweep_after_close", asked.append)

    assert cli.main(["tracker", "write", "--", "close", ROOT, "--reason", "done"]) == 0

    assert asked == [[ROOT]]


@pytest.mark.usefixtures("repo")
def test_a_close_with_its_reason_first_still_sweeps_its_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[list[str]] = []
    monkeypatch.setattr(tracker, "write", lambda _root, _argv: tracker.WriteReceipt(("closed",), 0))
    monkeypatch.setattr(tracker_write, "_sweep_after_close", asked.append)

    assert cli.main(["tracker", "write", "--", "close", "--reason", "done", ROOT]) == 0

    assert asked == [[ROOT]]
