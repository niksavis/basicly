from __future__ import annotations

from pathlib import Path

import pytest

from basicly import lane_meta
from tests.lane_prune_fixture import Repo, git, make_repo
from tests.test_lane_sweep import Ledger, _has_branch, _lane, _one, _sweep


def _moved(tmp_path: Path) -> Repo:
    repo = make_repo(tmp_path)
    repo.lane("landed")
    repo.land("landed")
    repo.pull()
    return repo


@pytest.mark.parametrize("name", ["kit-0710", "o3u-cleanup"])
def test_a_fresh_lane_without_metadata_is_kept_even_when_approved(
    tmp_path: Path, name: str
) -> None:
    repo = _moved(tmp_path)
    path = repo.lane(name, commits=0, push=False)
    ledger = Ledger(app_o3u="closed")

    found = _one(_sweep(repo, ledger, approve={f"harness/{name}"}), f"harness/{name}")

    assert (found.kind, found.action) == ("fresh", "keep")
    assert "no commits of its own" in found.reason
    assert path.exists() and _has_branch(repo, f"harness/{name}")


def test_a_fresh_lane_at_the_tip_of_main_is_not_merged(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("tip", commits=0, push=False)

    found = _one(_sweep(repo, Ledger(), approve={"harness/tip"}), "harness/tip")

    assert (found.kind, found.action) == ("fresh", "keep")
    assert path.exists()


def test_a_fresh_lane_of_an_open_record_is_kept(tmp_path: Path) -> None:
    repo = _moved(tmp_path)
    path = _lane(repo, "f1", "app-31")
    repo.pull()
    found = _one(_sweep(repo, Ledger(app_31="open")), "harness/f1")

    assert found.action == "keep"
    assert path.exists()


def test_an_own_fresh_lane_of_a_closed_record_is_removed(tmp_path: Path) -> None:
    repo = _moved(tmp_path)
    path = repo.lane("f2", commits=0, push=False)
    _lane_meta(repo, "f2", "app-32")

    found = _one(_sweep(repo, Ledger(app_32="closed")), "harness/f2")

    assert (found.kind, found.action) == ("merged", "removed")
    assert not path.exists()


def test_a_pre_metadata_lane_with_work_main_lacks_is_never_acted_on_unasked(
    tmp_path: Path,
) -> None:
    repo = _moved(tmp_path)
    path = repo.lane("p07-local")
    ledger = Ledger(app_p07="closed")

    found = _one(_sweep(repo, ledger), "harness/p07-local")

    assert (found.kind, found.action) == ("closed", "would-bundle-remove")
    assert path.exists() and _has_branch(repo, "harness/p07-local")


def _lane_meta(repo: Repo, name: str, record: str) -> None:
    lane_meta.write(repo.main, f"harness/{name}", lane_meta.make(record, "me", "deliver", ""))


def _fast_forward(repo: Repo, name: str) -> None:
    git(repo.other, "fetch", "-q", "origin")
    git(repo.other, "push", "-q", "origin", f"origin/harness/{name}:refs/heads/main")
    repo.pull()


@pytest.mark.parametrize(
    ("status", "kind", "action"),
    [("closed", "merged", "removed"), ("open", "open", "keep")],
)
def test_a_fast_forward_landed_lane_goes_only_when_its_metadata_record_is_closed(
    tmp_path: Path, status: str, kind: str, action: str
) -> None:
    repo = _moved(tmp_path)
    path = repo.lane("ff1")
    _lane_meta(repo, "ff1", "app-33")
    _fast_forward(repo, "ff1")

    found = _one(_sweep(repo, Ledger(app_33=status)), "harness/ff1")

    assert (found.kind, found.action) == (kind, action)
    assert path.exists() is (action == "keep")


def test_a_fast_forward_landed_lane_without_metadata_is_kept(tmp_path: Path) -> None:
    repo = _moved(tmp_path)
    path = repo.lane("ff2-handily")
    _fast_forward(repo, "ff2-handily")

    found = _one(_sweep(repo, Ledger(), approve={"harness/ff2-handily"}), "harness/ff2-handily")

    assert (found.kind, found.action) == ("fresh", "keep")
    assert path.exists()
