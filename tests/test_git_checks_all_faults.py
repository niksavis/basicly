from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from tests.git_checks_harness import ROOT, commit_all, git_checks, repository, spec, stage_file

FAULTS = {"one": 3, "two": 4, "three": 5}


def refusing(repo: Path) -> None:
    for name, code in FAULTS.items():
        text = f"import sys\nprint('fault {name}: repair it', file=sys.stderr)\nsys.exit({code})\n"
        stage_file(repo, f"checks/{name}.py", text)
    commit_all(repo, "chore: add checks")


@pytest.mark.parametrize("stage", ["pre-commit", "commit-msg"])
def test_a_refused_commit_names_every_fault_in_one_run(tmp_path: Path, stage: str) -> None:
    repo = repository(tmp_path)
    refusing(repo)

    done = git_checks(repo, stage, [spec(name, stage) for name in FAULTS])

    shown = done.stdout + done.stderr
    assert done.returncode == 3
    assert all(f"fault {name}: repair it" in shown for name in FAULTS)
    assert "commit refused by 3 checks: one, two, three" in shown
    assert "then run the same git commit again" in shown


def test_a_refused_push_still_stops_at_the_first_fault(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    refusing(repo)
    head = commit_all(repo, "chore: add work")
    refs = f"refs/heads/main {head} refs/heads/main {'0' * 40}\n"

    done = git_checks(repo, "pre-push", [spec(name, "pre-push") for name in FAULTS], refs=refs)

    shown = done.stdout + done.stderr
    assert done.returncode == 3
    assert "fault one: repair it" in shown
    assert "fault two" not in shown
    assert "commit refused by" not in shown


def check_runner() -> ModuleType:
    path = ROOT / ".basicly/core/hooks/check_runner.py"
    found = importlib.util.spec_from_file_location("check_runner_all_faults", path)
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


def fail_fast_config(repo: Path) -> None:
    checks = "".join(
        f'[[verify.checks]]\nname = "{name}"\ncommand = ["false"]\nmodes = ["fast", "staged"]\n'
        for name in ("first", "second")
    )
    (repo / "basicly.toml").write_text(f"[verify]\nfail_fast = true\n{checks}", encoding="utf-8")


def test_the_commit_checks_run_every_check_under_fail_fast(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fail_fast_config(tmp_path)

    assert check_runner().run_checks(tmp_path, "fast") == 1

    shown = capsys.readouterr()
    assert "failed: first, second" in shown.err
    assert "NOT RUN" not in shown.out


def test_the_staged_checks_still_stop_at_the_first_failure_under_fail_fast(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fail_fast_config(tmp_path)

    assert check_runner().run_checks(tmp_path, "staged") == 1

    assert "second NOT RUN: not run after failed check first" in capsys.readouterr().out
