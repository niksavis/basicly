from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.kit_deployment_helpers import (
    CLOCK,
    KIT_RELATIVE,
    REPO_ROOT,
    _load,
    events,
    fsck,
    snapshot,
)
from tests.tracker_process_fixture import recorded_review

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_merged_branches_test_cli")

WRITER = "lane-one"
OTHER = "lane-two"
TRIGGER = "When two people share a ledger, I want to merge, so I can see the work of both."


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@t")
    _git(root, "config", "user.name", "t")
    (root / "seed").write_text("seed\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed")
    return root


def _append(ledger: Path, record: str, *, writer: str | None = None) -> None:
    events.append(
        ledger,
        [events.Draft(record, events.KIND_CREATED, {"title": f"record {record}"})],
        actor="test",
        clock=lambda: CLOCK,
        writer=writer,
    )


def _merged(
    repo: Path, tmp_path: Path, write: Callable[[Path, str, str], Any]
) -> tuple[Path, str, list[Any]]:
    parent = "demo-ab12"
    ledger = repo / "ledger"
    _append(ledger, parent)
    shaped = {"description": f"## Context\n\n{TRIGGER}", "acceptance_criteria": "- It is seen"}
    cli.commands.update(ledger, parent, fields=shaped)
    recorded_review(cli, ledger, parent)
    (repo / ".gitattributes").write_text("pending-*.jsonl -text merge=union\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "parent")
    made = []
    for lane in (WRITER, OTHER):
        copy = tmp_path / lane
        _git(repo, "worktree", "add", "-q", "-b", lane, str(copy))
        made.append(write(copy / "ledger", parent, lane))
        _git(copy, "add", "-A")
        _git(copy, "commit", "-qm", lane)
    for lane in (WRITER, OTHER):
        _git(repo, "merge", "-q", "--no-edit", lane)
    return ledger, parent, made


def _merged_children(repo: Path, tmp_path: Path) -> tuple[Path, str, list[str]]:
    return _merged(
        repo,
        tmp_path,
        lambda ledger, parent, lane: (
            cli.commands.create_child(ledger, parent, {"title": f"child of {lane}"})[0].record
        ),
    )


@pytest.mark.parametrize("verb", ["comment", "claim"])
def test_resolve_repairs_the_equal_events_of_two_branches_and_names_both_writers(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    def write(ledger: Path, record: str, lane: str) -> None:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", f"session-{lane}")
        if verb == "comment":
            cli.commands.comment(ledger, record, "Tests pass.")
        else:
            cli.commands.claim(ledger, record, lane)

    ledger, record, _made = _merged(repo, tmp_path, write)
    command = f"basicly-tracker resolve {ledger.as_posix()} {record}"
    before = cli.record_view.read_record(ledger, record)
    with pytest.raises(events.LedgerError, match="different stored content") as refused:
        snapshot.compact(ledger)
    broken = [one for one in fsck.check(ledger).findings if one.kind == fsck.DUPLICATE_ID]
    assert command in str(refused.value)
    assert command in broken[0].detail

    cli.commands.resolve(ledger, record)

    shown = cli.record_view.read_record(ledger, record)
    note = shown["comments"][-1]
    assert all(f"session-{lane}" in note for lane in (WRITER, OTHER))
    assert verb == "comment" or f"set {WRITER} and {OTHER}" in note
    assert shown["comments"].count("Tests pass.") == (2 if verb == "comment" else 0)
    assert shown["status"] == before["status"]
    assert fsck.check(ledger).exit_code == fsck.EXIT_CLEAN
    snapshot.compact(ledger)
    assert fsck.check(ledger).exit_code == fsck.EXIT_CLEAN
    with pytest.raises(events.LedgerError, match="no unresolved conflict"):
        cli.commands.resolve(ledger, record)


def test_resolve_keeps_the_current_status_when_a_hidden_copy_becomes_visible(
    repo: Path, tmp_path: Path
) -> None:
    def write(ledger: Path, record: str, lane: str) -> None:
        if lane == OTHER:
            for text in ("one", "two", "three"):
                cli.commands.comment(ledger, record, text)
        cli.commands.claim(ledger, record, "sam")
        if lane == WRITER:
            cli.commands.update(ledger, record, status="open")

    ledger, record, _made = _merged(repo, tmp_path, write)
    assert cli.record_view.read_record(ledger, record)["status"] == "open"

    cli.commands.resolve(ledger, record)

    assert cli.record_view.read_record(ledger, record)["status"] == "open"
    snapshot.compact(ledger)


def test_children_of_two_branches_are_both_found_in_order_under_their_parent(
    repo: Path, tmp_path: Path
) -> None:
    ledger, parent, made = _merged_children(repo, tmp_path)

    rows = [str(row["record"]) for row in cli.commands.queries.query_records(ledger)]
    shown = cli.record_view.read_record(ledger, parent)

    assert len(set(made)) == 2
    assert rows == [parent, *sorted(made)]
    assert {row["id"] for row in shown["dependents"]} == set(made)


def test_two_children_that_got_one_id_are_named_with_both_titles(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli.commands.ids, "next_child_id", lambda parent, _minted: f"{parent}.7")
    ledger, _parent, (record, _same) = _merged_children(repo, tmp_path)
    titles = [f"child of {WRITER}", f"child of {OTHER}"]

    found = [one for one in fsck.check(ledger).findings if one.kind == fsck.CONFLICTING_FORK]
    shown = cli.record_view.read_record(ledger, record)

    assert [one.subject for one in found] == [record]
    assert all(title in found[0].detail for title in titles)
    assert [one["values"] for one in shown["conflicts"]] == [sorted(titles)]

    cli.commands.update(ledger, record, fields={"title": titles[0]})
    assert cli.record_view.read_record(ledger, record)["conflicts"] == []
