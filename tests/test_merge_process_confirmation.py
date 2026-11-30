from __future__ import annotations

from pathlib import Path

import pytest

from basicly import cli, merge, process_confirmation, verify
from tests.test_merge import _HAS_WORK, _FakeGit, _patch_git, _Proc, _session


def test_a_landing_never_reads_tracker_confirmation_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bead = "demo-1"
    fake = _patch_git(
        monkeypatch,
        _FakeGit({
            **_HAS_WORK,
            "status": _Proc(0, ""),
            "rebase": _Proc(0),
            "merge": _Proc(0),
            "rev-parse": _Proc(0, "landed"),
            "merge-base": _Proc(0),
        }),
    )
    monkeypatch.setattr(merge, "load_session", lambda *_: _session())
    monkeypatch.setattr(merge, "current_branch", lambda *_: "main")
    monkeypatch.setattr(merge, "known_bead_ids", lambda *_: {bead})
    report = verify.VerifyReport(
        "full",
        (verify.CheckResult("actual", "pass", 0, output="observed result", command=("check",)),),
    )
    monkeypatch.setattr(verify, "run_verify", lambda *_a, **_k: report)
    read: list[str] = []

    def evidence(*_args: object) -> tuple[dict[str, object], bool]:
        read.append("confirmation_evidence")
        return {"owed": ["missing-check"]}, True

    monkeypatch.setattr(process_confirmation.tracker, "confirmation_evidence", evidence)

    result = merge.merge_worktree(tmp_path, "feat", bead=bead)

    assert result.merged is True
    assert fake.ran("merge") is True
    assert read == []


def test_close_resumes_a_landed_lane_without_landing_it_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "load_delivery_adapter", lambda *_: "pr")
    monkeypatch.setattr(cli.worktree, "load_session", lambda *_: None)
    monkeypatch.setattr(merge, "merge_worktree", lambda *_a, **_k: pytest.fail("landed twice"))
    closed: list[str] = []
    monkeypatch.setattr(
        cli.process_confirmation,
        "land_close",
        lambda _root, record, lane, _recover: (
            closed.append(f"{record}@{lane}") or (True, f"{record} is closed")
        ),
    )

    code = cli.main(["worktree", "merge", "feat", "--bead", "demo-1", "--close"])

    assert code == 0
    assert closed == ["demo-1@feat"]
    assert "demo-1 is closed" in capsys.readouterr().out


def test_close_is_refused_by_name_for_a_landing_that_writes_no_ci_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "load_delivery_adapter", lambda *_: "lander")
    monkeypatch.setattr(merge, "merge_worktree", lambda *_a, **_k: pytest.fail("landed"))

    code = cli.main(["worktree", "merge", "feat", "--bead", "demo-1", "--mode", "full", "--close"])

    assert code == 1
    assert "--mode ci or --delivery pr" in capsys.readouterr().err


def test_close_runs_after_a_landing_that_finds_the_lane_already_landed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "load_delivery_adapter", lambda *_: "pr")
    monkeypatch.setattr(cli.worktree, "load_session", lambda *_: object())
    monkeypatch.setattr(
        merge,
        "merge_worktree",
        lambda *_a, **_k: merge.MergeResult("feat", merge.ALREADY_LANDED, "landed before"),
    )
    monkeypatch.setattr(cli.checkout, "current_branch", lambda *_: "main")
    closed: list[bool] = []
    monkeypatch.setattr(
        cli.process_confirmation,
        "land_close",
        lambda _root, _record, _lane, recover: closed.append(recover is not None) or (True, ""),
    )

    assert cli.main(["worktree", "merge", "feat", "--bead", "demo-1", "--close"]) == 0
    assert closed == [True]
