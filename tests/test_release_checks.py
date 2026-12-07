from __future__ import annotations

from pathlib import Path

import pytest

from basicly import release_checks
from tests.release_repo_fixture import _git, seeded


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return seeded(tmp_path)


@pytest.mark.parametrize(
    ("changed", "said"),
    [
        (".basicly/ledger/events.jsonl", "live-ledger tests: run, 1 path(s) of its inputs changed"),
        ("docs/other.md", "live-ledger tests: skipped, no path of its inputs changed since"),
    ],
)
def test_release_checks_run_the_record_checks_and_the_live_ledger_tests_only_on_changed_inputs(
    repo: Path, changed: str, said: str
) -> None:
    config = repo / "basicly.toml"
    before = config.read_text(encoding="utf-8") if config.exists() else ""
    config.write_text(
        before + '\n[[verify.checks]]\nname = "ledger-fsck"\ncommand = ["true"]\n'
        'modes = ["fast", "full"]\nlocal_only = true\n'
        '\n[[verify.checks]]\nname = "ruff"\ncommand = ["true"]\nmodes = ["full"]\n'
        f'\n[[verify.checks]]\nname = "{release_checks.LIVE_LEDGER}"\n'
        'command = ["pytest", "-n", "{workers}", "-m", "live_ledger"]\n'
        'modes = ["fast", "full"]\nlocal_only = true\ninputs = [".basicly/ledger/**"]\n',
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare the record checks")
    _git(repo, "tag", "-a", "v0.5.2", "-m", "v0.5.2")
    (repo / changed).parent.mkdir(parents=True, exist_ok=True)
    (repo / changed).write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "fix: a later change")
    ran: list[list[str]] = []

    outcome = release_checks.run_checks(repo, lambda argv, _cwd: ran.append(list(argv)) or 0)

    assert outcome.passed
    assert outcome.lines[0].startswith("record check ledger-fsck: pass in ")
    assert len(outcome.lines) == 3 and outcome.lines[1].startswith(said)
    assert outcome.lines[2].startswith("tutorial walk: not run, no .scripts/tutorial_walk.py")
    assert ran[0] == ["true"]
    live = [argv for argv in ran if "live_ledger" in argv]
    assert live == (
        [["uv", "run", "pytest", "-n", "4", "-m", "live_ledger"]] if "run" in said else []
    )


def test_release_checks_run_no_pytest_check_but_the_live_ledger_tests_on_four_workers(
    repo: Path,
) -> None:
    config = repo / "basicly.toml"
    before = config.read_text(encoding="utf-8") if config.exists() else ""
    config.write_text(
        before + '\n[[verify.checks]]\nname = "pytest-records"\n'
        'command = ["pytest", "-q", "-m", "records"]\nmodes = ["full"]\nlocal_only = true\n'
        f'\n[[verify.checks]]\nname = "{release_checks.LIVE_LEDGER}"\n'
        'command = ["pytest", "-n", "{workers}", "-m", "live_ledger"]\n'
        'modes = ["full"]\nlocal_only = true\n',
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare a second local pytest check")
    ran: list[list[str]] = []

    outcome = release_checks.run_checks(repo, lambda argv, _cwd: ran.append(list(argv)) or 0)

    assert "pytest checks: not run, CI runs them: pytest-records" in outcome.lines
    assert ran == [["uv", "run", "pytest", "-n", "4", "-m", "live_ledger"]]


def _walking(code: int, wheels: int = 1):
    ran: list[list[str]] = []

    def run(argv, _cwd: Path) -> int:
        ran.append(list(argv))
        if argv[:3] == ["uv", "build", "--wheel"]:
            for index in range(wheels):
                (Path(argv[-1]) / f"basicly-{index}-py3-none-any.whl").write_text("", "utf-8")
            return 0
        return code

    return ran, run


@pytest.mark.parametrize(("code", "passed"), [(0, True), (1, False)])
def test_release_checks_build_the_wheel_and_fail_when_the_tutorial_walk_fails(
    repo: Path, code: int, passed: bool
) -> None:
    script = repo / release_checks.TUTORIAL_WALK
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("", encoding="utf-8")
    ran, run = _walking(code)

    outcome = release_checks.run_checks(repo, run)

    assert outcome.passed is passed
    assert outcome.lines[-1].startswith(f"tutorial walk: {'pass' if passed else 'FAIL'} in ")
    walk = ran[-1]
    assert walk[1:3] == [str(script), "--wheel"]
    assert walk[3].endswith("basicly-0-py3-none-any.whl")


def test_release_checks_refuse_a_build_that_makes_no_single_wheel(repo: Path) -> None:
    script = repo / release_checks.TUTORIAL_WALK
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("", encoding="utf-8")
    _, run = _walking(0, wheels=0)

    outcome = release_checks.run_checks(repo, run)

    assert not outcome.passed
    assert outcome.lines[-1] == "tutorial walk: FAIL, uv build made 0 wheels, not 1"


def _declare(repo: Path) -> None:
    config = repo / "basicly.toml"
    before = config.read_text(encoding="utf-8") if config.exists() else ""
    config.write_text(
        before + '\n[[verify.checks]]\nname = "ledger-fsck"\ncommand = ["true"]\n'
        'modes = ["full"]\nlocal_only = true\n',
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare a record check")


def test_a_cut_without_a_release_checks_run_on_head_is_refused(repo: Path) -> None:
    _declare(repo)

    refused = release_checks.refusal(repo)

    assert refused is not None
    assert "no release-checks run is recorded for HEAD" in refused
    assert "uv run basicly release-checks" in refused


@pytest.mark.parametrize(("code", "passed"), [(0, True), (1, False)])
def test_a_cut_proceeds_only_after_release_checks_passed_on_head(
    repo: Path, code: int, passed: bool
) -> None:
    _declare(repo)
    outcome = release_checks.run_checks(repo, lambda _argv, _cwd: code)

    said = release_checks.record(repo, outcome)

    assert said.startswith("release-checks: recorded for ")
    refused = release_checks.refusal(repo)
    assert (refused is None) is passed
    if not passed:
        assert "release-checks failed on HEAD" in str(refused)


def test_a_release_checks_pass_on_an_older_head_does_not_cover_a_new_commit(repo: Path) -> None:
    _declare(repo)
    release_checks.record(repo, release_checks.run_checks(repo, lambda _argv, _cwd: 0))
    (repo / "later.txt").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "fix: a later change")

    assert "no release-checks run is recorded" in str(release_checks.refusal(repo))


def test_release_checks_on_a_dirty_tree_records_nothing(repo: Path) -> None:
    _declare(repo)
    (repo / "dirty.txt").write_text("x\n", encoding="utf-8")

    said = release_checks.record(repo, release_checks.run_checks(repo, lambda _argv, _cwd: 0))

    assert "not recorded" in said
    assert release_checks.refusal(repo) is not None


def test_a_repository_without_record_checks_is_not_refused(repo: Path) -> None:
    assert release_checks.refusal(repo) is None
