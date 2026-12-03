from __future__ import annotations

from pathlib import Path

import pytest

from basicly import installed_files
from tests.test_kit_tracker_claims import SHAPED, _git, _use_gate, repo
from tests.tracker_claims_fixture import _kit

__all__ = ["repo"]


def _upgrade(repo: Path, change: str) -> str:
    _use_gate(repo, "engine")
    (repo / ".basicly/ledger").mkdir(parents=True, exist_ok=True)
    managed = repo / "AGENTS.md"
    managed.write_text("old rules\n", encoding="utf-8")
    (repo / "old.md").write_text("old\n", encoding="utf-8")
    _git(repo, "add", "-A")
    assert _git(repo, "commit", "-q", "-m", "chore: install basicly").returncode == 0
    if change == "edited before":
        managed.write_text("old rules and mine\n", encoding="utf-8")
    with installed_files.recorded(repo, write=True):
        managed.write_text(managed.read_text("utf-8") + "new rules\n", encoding="utf-8")
        (repo / "new.md").write_text("new\n", encoding="utf-8")
        (repo / "old.md").unlink()
    with installed_files.recorded(repo, write=True):
        pass
    if change == "edited after":
        managed.write_text("my rules\n", encoding="utf-8")
    if change == "extra file":
        (repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    if change == "record":
        _kit(repo, "create", ".basicly/ledger", "--prefix", "acme", "--title", "x", *SHAPED)
    _git(repo, "add", "-A")
    done = _git(repo, "commit", "-q", "-m", "chore: upgrade basicly")
    return "" if done.returncode == 0 else done.stderr


def test_an_upgrade_commit_needs_no_claim_in_a_repository_with_no_record(repo: Path) -> None:
    assert _upgrade(repo, "none") == ""


@pytest.mark.parametrize("change", ["edited before", "edited after", "extra file", "record"])
def test_an_upgrade_commit_with_anything_else_still_needs_a_claim(repo: Path, change: str) -> None:
    assert "tracker-claim: " in _upgrade(repo, change)
