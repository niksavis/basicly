from __future__ import annotations

import re
import subprocess  # nosec B404
from pathlib import Path

import pytest

from tests.test_kit_tracker_claims import SHAPED, _git, _use_gate, repo
from tests.tracker_claims_fixture import _kit, _review

__all__ = ["repo"]

LEDGER = ".basicly/ledger"
GATES = pytest.mark.parametrize("gate", ("standalone", "engine"))


def _filed(repo: Path, gate: str, *, staged: bool = True) -> str:
    _git(repo, "add", "-A")
    assert _git(repo, "commit", "-q", "-m", "chore: install tracker").returncode == 0
    _use_gate(repo, gate)
    record = _kit(repo, "create", LEDGER, "--prefix", "acme", "--title", "x", *SHAPED)["record"]
    _review(repo, record)
    if staged:
        _git(repo, "add", LEDGER)
        assert _git(repo, "commit", "-q", "-m", f"chore: file {record}").returncode == 0
    (repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    return record


def _refused(repo: Path, record: str) -> str:
    done = _git(repo, "commit", "-q", "-m", f"feat: value {record}")
    assert done.returncode != 0
    return " ".join(done.stderr.split())


def _run_what_it_prints(repo: Path, refusal: str) -> None:
    printed = re.search(r"Claim the record first: (.+?), then commit|Run `([^`]+)`", refusal)
    assert printed is not None, refusal
    for command in (printed.group(1) or printed.group(2)).split(" && "):
        done = subprocess.run(  # nosec B603
            command.split(), cwd=repo, capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, (command, done.stdout, done.stderr)


@GATES
def test_a_claim_that_is_not_staged_is_named_with_the_git_add_command(
    repo: Path, gate: str
) -> None:
    record = _filed(repo, gate)
    _kit(repo, "claim", LEDGER, record)

    refusal = _refused(repo, record)

    assert f"The claim is in {LEDGER} but it is not staged. Run `git add {LEDGER}`" in refusal
    assert "cli.py claim" not in refusal


@GATES
@pytest.mark.parametrize("claimed", (True, False))
@pytest.mark.parametrize("staged", (True, False))
def test_the_commands_of_one_refusal_lead_to_a_commit(
    repo: Path, gate: str, claimed: bool, staged: bool
) -> None:
    record = _filed(repo, gate, staged=staged)
    if claimed:
        _kit(repo, "claim", LEDGER, record)

    _run_what_it_prints(repo, _refused(repo, record))

    committed = _git(repo, "commit", "-q", "-m", f"feat: value {record}")
    assert committed.returncode == 0, committed.stderr


@GATES
def test_staging_a_ledger_without_a_claim_stays_refused(repo: Path, gate: str) -> None:
    record = _filed(repo, gate)
    _git(repo, "add", LEDGER)

    refusal = _refused(repo, record)

    assert f"claim {LEDGER} {record} && git add {LEDGER}" in refusal


@GATES
def test_a_claim_of_another_holder_stays_refused(repo: Path, gate: str) -> None:
    record = _filed(repo, gate)
    _kit(repo, "claim", LEDGER, record)
    _git(repo, "add", LEDGER)
    _git(repo, "config", "basicly.holder", "Dev B")

    refusal = _refused(repo, record)

    assert "held by Dev A" in refusal
    assert f"claim {LEDGER} {record}" not in refusal
    assert f"start {LEDGER} --type task" in refusal


@pytest.mark.parametrize("damage", ("unreadable", "corrupt"))
def test_a_damaged_working_ledger_gives_a_plain_refusal(repo: Path, damage: str) -> None:
    record = _filed(repo, "engine")
    log = next((repo / LEDGER).glob("pending-*.jsonl"))
    if damage == "corrupt":
        log.write_text(log.read_text(encoding="utf-8") + "<<<<<<< HEAD\n", encoding="utf-8")
    else:
        log.unlink()
        log.mkdir()

    refusal = _refused(repo, record)

    assert "Traceback" not in refusal
    assert f"The ledger {LEDGER} cannot be read. Run `" in refusal
    assert f"fsck {LEDGER}`" in refusal


def test_a_commit_with_a_path_is_told_to_drop_the_path(repo: Path) -> None:
    record = _filed(repo, "standalone")
    _kit(repo, "claim", LEDGER, record)
    _git(repo, "add", LEDGER)

    refused = _git(repo, "commit", "-q", "-m", f"feat: value {record}", "--", "app.py")

    assert refused.returncode != 0
    assert "without a path argument" in refused.stderr


def test_the_remedy_names_the_open_record_before_one_that_is_held(repo: Path) -> None:
    held = _filed(repo, "engine")
    _kit(repo, "claim", LEDGER, held)
    others = [
        _kit(repo, "create", LEDGER, "--prefix", "acme", "--title", f"y{number}", *SHAPED)["record"]
        for number in range(3)
    ]
    _git(repo, "add", LEDGER)
    _git(repo, "config", "basicly.holder", "Dev B")

    for free in others:
        assert f"claim {LEDGER} {free} && git add" in _refused(repo, f"{held} {free}")


def test_a_redirected_lane_is_told_to_commit_the_ledger_where_it_lives(
    repo: Path, tmp_path: Path
) -> None:
    record = _filed(repo, "engine")
    lane = tmp_path / "lane"
    assert _git(repo, "worktree", "add", "-b", "lane", str(lane)).returncode == 0
    (lane / LEDGER / "redirect").write_text(str(repo), encoding="utf-8")
    (lane / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(lane, "add", "app.py")

    refusal = _refused(lane, record)
    _kit(lane, "claim", LEDGER, record)
    _git(repo, "add", LEDGER)
    assert _git(repo, "commit", "-q", "-m", f"chore: claim {record}").returncode == 0

    assert f"commit the ledger in the checkout that {LEDGER}/redirect names" in refusal
    assert "git add" not in refusal
    assert _git(lane, "commit", "-q", "-m", f"feat: value {record}").returncode == 0
