from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from tests.test_kit_vault_cli_wiring import _kit
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_write import _cli, _environment, _seeded
from tests.test_vault_harness_hooks import _frozen, _run

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["_environment", "bare"]
RECORD = "acme-a1b2"


def _shown(repo: Any) -> dict[str, Any]:
    shown = _cli(repo.root, "show", ".basicly/ledger", repo.record)
    assert shown.returncode == 0, shown.stdout + shown.stderr
    return json.loads(shown.stdout)


def _ran(repo: Any, *argv: str) -> None:
    done = _cli(repo.root, *argv)
    assert done.returncode == 0, done.stdout + done.stderr


def _comment(repo: Any) -> None:
    _ran(repo, "comment", ".basicly/ledger", repo.record, "a note from this session")


def test_a_comment_leaves_the_holder_of_the_record_unchanged(tmp_path: Path, bare: Path) -> None:
    repo = _seeded(tmp_path, bare)
    _ran(repo, "claim", ".basicly/ledger", repo.record, "--session", "s1")
    before = _shown(repo)

    _comment(repo)
    after = _shown(repo)

    assert before["holder"] is not None
    assert after["holder"] == before["holder"]
    assert after["dates"]["assigned"] == before["dates"]["assigned"]
    assert after["dates"]["updated"] > before["dates"]["updated"]


def test_a_comment_on_a_record_nobody_holds_sets_no_holder(tmp_path: Path, bare: Path) -> None:
    repo = _seeded(tmp_path, bare)

    _comment(repo)

    assert _shown(repo)["holder"] is None


def test_a_comment_after_a_release_sets_no_holder(tmp_path: Path, bare: Path) -> None:
    repo = _seeded(tmp_path, bare)
    _ran(repo, "claim", ".basicly/ledger", repo.record, "--session", "s1")
    _ran(repo, "unassign", ".basicly/ledger", repo.record, "--session", "s1")

    _comment(repo)

    assert _shown(repo)["holder"] is None


def test_after_unassign_take_show_reports_no_holder(tmp_path: Path, bare: Path) -> None:
    repo = _seeded(tmp_path, bare)
    _ran(repo, "claim", ".basicly/ledger", repo.record, "--session", "s1")

    _ran(repo, "unassign", ".basicly/ledger", repo.record, "--take", "--session", "s2")

    assert _shown(repo)["holder"] is None


@pytest.mark.parametrize("entry", ["kit", "harness"])
def test_after_unassign_take_the_commit_check_passes_for_a_foreign_session(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    root = _frozen(tmp_path, bare)
    claimed = _kit(root, "claim", RECORD, "--session", "s1")
    assert claimed.returncode == 0, claimed.stdout + claimed.stderr
    taken = _kit(root, "unassign", RECORD, "--take", "--session", "s2")
    assert taken.returncode == 0, taken.stdout + taken.stderr

    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "s3")
    checked = _run(root, entry, f"fix: preserve the queue ({RECORD})\n")

    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "held by another session" not in checked.stdout + checked.stderr
