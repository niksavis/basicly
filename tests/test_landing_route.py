from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

from basicly import cli, loop, merge

if TYPE_CHECKING:
    import pytest


def test_worktree_merge_refuses_and_names_the_pull_request_route(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli.main(["worktree", "merge", "lane", "--bead", "basicly-1", "--delivery", "pr"])

    said = capsys.readouterr()
    assert code == 1
    assert "gh pr merge" in said.out + said.err
    assert "pull request" in said.out + said.err


def test_the_loop_land_step_refuses_with_the_same_route(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop, "_build_evidence_block", lambda *_a: None)
    monkeypatch.setattr(loop, "_scope_block", lambda *_a: None)
    monkeypatch.setattr(loop, "_blocked", lambda _ctx, reason, **_k: reason)

    assert loop._verify_and_land(cast("Any", SimpleNamespace()), "lane") == merge.LANDING_ROUTE
