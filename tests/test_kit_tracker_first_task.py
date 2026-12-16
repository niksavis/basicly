from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

CORE = Path(__file__).resolve().parents[1] / ".basicly" / "core"
CLI = CORE / "kit" / "tracker" / "cli.py"
LEDGER = ".basicly/ledger"
CHECK = "When the value is above the range, clamp shall return the upper bound."
START = (
    "start",
    LEDGER,
    "--type=bug",
    "--title=Fix clamp: use v1.2 bounds.",
    "--why=clamp returns the wrong bound.",
    f"--check={CHECK}",
)


def _git(root: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(  # nosec B603 B607
        ["git", *args], cwd=root, env=env, capture_output=True, text=True, check=False
    )
    return done.stdout.strip()


def _module(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(
        f"basicly_tracker_kit_{name}", CLI.with_name(f"{name}.py")
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("BASICLY_HOLDER", "BASICLY_TRACKER_SESSION", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = tmp_path / "demo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    return root


def _run(root: Path, *args: str) -> tuple[int, dict, str]:
    done = subprocess.run(  # nosec B603
        [sys.executable, str(CLI), *args], cwd=root, capture_output=True, text=True, check=False
    )
    return done.returncode, json.loads(done.stdout), done.stderr


def _finish(root: Path, record: str, result: str) -> tuple[int, dict, str]:
    return _run(
        *(root, "finish", LEDGER, record, f"--result={result}"),
        *("--", "python3", "-m", "unittest", "test_clamp"),
    )


def _events(root: Path) -> str:
    return "".join(
        one.read_text("utf-8") for one in sorted((root / LEDGER).glob("pending-*.jsonl"))
    )


def test_start_says_its_plan_then_makes_a_claimed_task(repo: Path) -> None:
    code, report, told = _run(repo, *START)

    assert code == 0, report
    holder = _git(repo, "config", "basicly.holder")
    assert told == (
        f"start: will set the id prefix demo, set git config basicly.holder {holder}, "
        "create the task, claim it\n"
    )
    shown = _run(repo, "show", LEDGER, report["record"])[1]
    assert (shown["status"], shown["fields"]["assignee"]) == ("in_progress", holder)
    assert shown["fields"]["acceptance_criteria"] == CHECK
    assert f"finish {LEDGER} {report['record']} --result" in report["next"]


def test_start_keeps_a_chosen_holder_and_prefix(repo: Path) -> None:
    _git(repo, "config", "basicly.holder", "alex")
    (repo / LEDGER).mkdir(parents=True)
    _run(repo, "config", LEDGER, "set", "prefix", "acme")

    code, report, told = _run(repo, *START)

    assert code == 0
    assert report["record"].startswith("acme-")
    assert told == "start: will create the task, claim it\n"
    assert _git(repo, "config", "basicly.holder") == "alex"


def test_start_writes_nothing_for_a_criterion_with_a_placeholder(repo: Path) -> None:
    code, report, _ = _run(repo, *START[:-1], "--check=When <x>, y")

    assert code == 1
    assert "'<x>' as an unfilled placeholder" in report["refused"]
    assert not (repo / LEDGER).exists()
    assert _git(repo, "config", "basicly.holder") == ""


def test_start_refuses_a_repository_with_another_tracker(repo: Path) -> None:
    (repo / ".beads").mkdir()

    code, report, _ = _run(repo, *START)

    assert code == 1
    assert f"config {LEDGER} set prefix demo" in report["refused"]
    assert not (repo / LEDGER).exists()
    assert _git(repo, "config", "basicly.holder") == ""


@pytest.mark.parametrize(
    "result",
    ["", "   ", "---", "TODO", "<paste the output>", "not yet run\nline\nline\nline\nOK"],
)
def test_finish_writes_nothing_without_an_observed_result(repo: Path, result: str) -> None:
    record = _run(repo, *START)[1]["record"]
    before = _events(repo)

    ended, report, _ = _finish(repo, record, result)

    assert ended == 1
    assert report["refused"].startswith("nothing is written: check 0 ")
    assert _events(repo) == before


@pytest.mark.parametrize("check", [(), ("--",), ("python3", "test_clamp.py")])
def test_finish_writes_nothing_without_a_check_after_the_dashes(
    repo: Path, check: tuple[str, ...]
) -> None:
    record = _run(repo, *START)[1]["record"]
    before = _events(repo)

    code, report, _ = _run(repo, "finish", LEDGER, record, "--result=1 test OK", *check)

    assert code == 1
    assert "after --" in report["refused"]
    assert _events(repo) == before


def test_finish_never_starts_the_check(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]

    code, report, _ = _run(*(
        repo,
        "finish",
        LEDGER,
        record,
        "--result=1 test OK",
        "--",
        "touch",
        "started",
    ))

    assert code == 0, report
    assert not (repo / "started").exists()


def test_finish_records_the_evidence_closes_and_stages(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]

    code, report, _ = _finish(repo, record, "7 tests OK")

    assert code == 0, report
    fields = _run(repo, "show", LEDGER, record)[1]["fields"]
    saved = json.loads(fields["process_confirmation"])["checks"]
    assert saved == [
        {
            "criterion": CHECK,
            "command": ["python3", "-m", "unittest", "test_clamp"],
            "result": "7 tests OK",
            "exit_code": 0,
        }
    ]
    assert json.loads(fields["process_review"])["checks"][0]["criterion"] == CHECK
    assert _run(repo, "show", LEDGER, record)[1]["status"] == "closed"
    assert LEDGER in _git(repo, "diff", "--cached", "--name-only")
    assert f'"fix: fix clamp use v1 2 bounds ({record})"' in report["next"]


def test_finish_refuses_a_record_that_another_person_holds(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]
    _git(repo, "config", "basicly.holder", "alex")

    code, report, _ = _finish(repo, record, "1 test OK")

    assert code == 1
    assert "not by alex" in report["refused"]


def test_finish_refuses_a_record_with_two_criteria(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]
    _run(repo, "update", LEDGER, record, "--acceptance=One holds.", "--acceptance=Two holds.")

    code, report, _ = _finish(repo, record, "1 test OK")

    assert code == 1
    assert f"{record} holds 2" in report["refused"]


def test_a_claim_of_a_record_without_a_type_names_the_command(repo: Path) -> None:
    _git(repo, "config", "basicly.holder", "alex")
    record = _run(repo, "create", LEDGER, "--prefix=demo", "--title=Idea")[1]["record"]

    code, report, _ = _run(repo, "claim", LEDGER, record)

    assert code == 1
    assert f"update <ledger> {record} --field issue_type=task" in report["refused"]


def test_finish_can_run_again_when_close_is_refused_after_confirm(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = _run(repo, *START)[1]["record"]
    first_task = _module("first_task")
    monkeypatch.chdir(repo)
    args = argparse.Namespace(
        command="finish",
        directory=LEDGER,
        record=record,
        check=[],
        result="1 test OK",
        after_dashes=["python3", "-m", "unittest", "test_clamp"],
    )

    def refused_at_close(argv: list[str]) -> tuple[int, dict[str, Any]]:
        return (1, {"refused": "not now"}) if argv[0] == "close" else _run(repo, *argv)[:2]

    code, report = first_task.run(args, refused_at_close)

    assert code == 1
    assert report["refused"] == "not now"
    assert "run the same finish again" in report["next"]
    assert _run(repo, "show", LEDGER, record)[1]["status"] == "in_progress"
    assert first_task.run(args, lambda argv: _run(repo, *argv)[:2])[0] == 0
    assert _run(repo, "show", LEDGER, record)[1]["status"] == "closed"


def test_finish_keeps_a_saved_plan_for_another_command(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]
    planned = {"criterion": CHECK, "command": ["python3", "other.py"], "expected": "it passes"}
    made = _run(repo, "review", LEDGER, record, f"--evidence={json.dumps({'checks': [planned]})}")
    assert made[0] == 0, made
    before = _events(repo)

    code, report, _ = _finish(repo, record, "1 test OK")

    assert code == 1
    assert "['python3', 'other.py']" in report["refused"]
    assert _events(repo) == before


def test_finish_uses_a_saved_plan_for_the_same_command(repo: Path) -> None:
    record = _run(repo, *START)[1]["record"]
    command = ["python3", "-m", "unittest", "test_clamp"]
    planned = {"criterion": CHECK, "command": command, "expected": "five tests pass"}
    made = _run(repo, "review", LEDGER, record, f"--evidence={json.dumps({'checks': [planned]})}")
    assert made[0] == 0, made

    assert _finish(repo, record, "5 tests OK")[0] == 0

    kept = _run(repo, "show", LEDGER, record)[1]["fields"]["process_review"]
    assert json.loads(kept)["checks"] == [planned]


def test_start_names_the_record_when_git_config_fails_after_create(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_task = _module("first_task")
    monkeypatch.chdir(repo)
    args = argparse.Namespace(
        command="start", directory=LEDGER, title="Fix clamp", why="It is wrong.", check=CHECK
    )
    args.type = "bug"
    runner = first_task.commands.closing.git_runner

    def refused(*_args: object, **_kwargs: object) -> str:
        raise runner.GitRunnerError("config is locked")

    monkeypatch.setattr(runner, "run", refused)

    code, report = first_task.run(args, lambda argv: _run(repo, *argv)[:2])

    assert (code, report["refused"]) == (1, "config is locked")
    assert "do not run start again" in report["next"]


def test_start_keeps_the_record_when_the_claim_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_task = _module("first_task")
    monkeypatch.chdir(repo)
    args = argparse.Namespace(
        command="start", directory=LEDGER, title="Fix clamp", why="It is wrong.", check=CHECK
    )
    args.type = "bug"

    def refused_at_claim(argv: list[str]) -> tuple[int, dict[str, Any]]:
        return (1, {"refused": "not now"}) if argv[0] == "claim" else _run(repo, *argv)[:2]

    code, report = first_task.run(args, refused_at_claim)

    assert code == 1
    assert report["next"].endswith(f"claim {LEDGER} {report['record']}")
    assert _run(repo, "claim", LEDGER, report["record"])[0] == 0


def test_start_sets_nothing_when_create_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_task = _module("first_task")
    monkeypatch.chdir(repo)
    args = argparse.Namespace(
        command="start", directory=LEDGER, title="Fix clamp", why="It is wrong.", check=CHECK
    )
    args.type = "bug"

    code, _ = first_task.run(args, lambda _argv: (1, {"refused": "not now"}))

    assert code == 1
    assert not (repo / LEDGER).exists()
    assert _git(repo, "config", "basicly.holder") == ""


def test_start_sees_another_tracker_from_a_subfolder(repo: Path) -> None:
    (repo / ".beads").mkdir()
    (repo / "src").mkdir()

    code, report, _ = _run(repo / "src", "start", f"../{LEDGER}", *START[2:])

    assert code == 1
    assert "set prefix demo" in report["refused"]


def test_finish_reports_a_closed_task_when_git_cannot_stage(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = _run(repo, *START)[1]["record"]
    first_task = _module("first_task")
    monkeypatch.chdir(repo)
    args = argparse.Namespace(
        command="finish", directory=LEDGER, record=record, check=[], result="1 test OK"
    )
    args.after_dashes = ["python3", "-m", "unittest", "test_clamp"]

    def refused(_directory: str) -> bool:
        raise first_task.commands.closing.git_runner.GitRunnerError("no")

    monkeypatch.setattr(first_task, "_stage", refused)

    code, report = first_task.run(args, lambda argv: _run(repo, *argv)[:2])

    assert (code, report["staged"]) == (0, False)
    assert f"git add {LEDGER}" in report["next"]
