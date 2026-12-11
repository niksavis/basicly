from __future__ import annotations

import json
from pathlib import Path

import pytest

from basicly import cli, consumer_proof, macos_gate, release_checks
from tests.release_repo_fixture import _git, seeded


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return seeded(tmp_path)


LIVE_SAID = [
    (".basicly/ledger/events.jsonl", "live-ledger tests: run, 1 path(s) of its inputs changed"),
    ("docs/other.md", "live-ledger tests: skipped, no path of its inputs changed since"),
]


def _tag_with_live_ledger(repo: Path, changed: str) -> None:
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


@pytest.mark.parametrize(("changed", "said"), LIVE_SAID)
def test_release_checks_run_the_record_checks_and_the_live_ledger_tests_only_on_changed_inputs(
    repo: Path, changed: str, said: str
) -> None:
    _tag_with_live_ledger(repo, changed)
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

    assert said.startswith("release-checks: not recorded, the working tree has changes: dirty.txt;")
    assert "uv run basicly release-checks" in said
    assert release_checks.refusal(repo) is not None


def test_a_repository_without_record_checks_is_not_refused(repo: Path) -> None:
    assert release_checks.refusal(repo) is None


@pytest.mark.parametrize(("changed", "said"), LIVE_SAID)
def test_the_result_for_a_head_holds_the_live_ledger_line_that_says_run_or_skipped(
    repo: Path, changed: str, said: str
) -> None:
    _tag_with_live_ledger(repo, changed)
    outcome = release_checks.run_checks(repo, lambda _argv, _cwd: 0)

    release_checks.record(repo, outcome)

    head = _git(repo, "rev-parse", "HEAD").strip()
    saved = json.loads(_result(repo).read_text(encoding="utf-8"))
    assert saved == {"head": head, "passed": True, "lines": list(outcome.lines)}
    assert saved["lines"][1].startswith(said)
    assert release_checks.refusal(repo) is None


def _result(repo: Path) -> Path:
    head = _git(repo, "rev-parse", "HEAD").strip()
    git_dir = Path(_git(repo, "rev-parse", "--absolute-git-dir").strip())
    return git_dir / release_checks.RESULTS / f"{head}.json"


@pytest.mark.parametrize("saved", ['{"head": "abc", "pass', "[]", '{"head": "abc"}', b"\xff\xfe"])
def test_a_broken_release_checks_result_is_refused_by_name(repo: Path, saved: str | bytes) -> None:
    _declare(repo)
    release_checks.record(repo, release_checks.run_checks(repo, lambda _argv, _cwd: 0))
    path = _result(repo)
    path.write_bytes(saved if isinstance(saved, bytes) else saved.encode("utf-8"))

    refused = str(release_checks.refusal(repo))

    assert "release-checks result for HEAD" in refused and "is unreadable" in refused
    assert "run uv run basicly release-checks, then release again" in refused


def test_a_release_with_a_broken_release_checks_result_exits_one_with_the_refusal(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _declare(repo)
    release_checks.record(repo, release_checks.run_checks(repo, lambda _argv, _cwd: 0))
    _result(repo).write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(consumer_proof, "open_issue_refusal", lambda _root: None)
    monkeypatch.setattr(macos_gate, "note", lambda *_a, **_kw: None)
    monkeypatch.chdir(repo)

    code = cli.main(["release", "0.6.0", "--issue", "basicly-test", "--dry-run"])

    err = capsys.readouterr().err
    assert code == 1
    assert "release-checks result for HEAD" in err and "is unreadable" in err
    assert "Traceback" not in err


def _live_ledger_config(repo: Path) -> None:
    config = repo / "basicly.toml"
    before = config.read_text(encoding="utf-8") if config.exists() else ""
    config.write_text(
        before + f'\n[[verify.checks]]\nname = "{release_checks.LIVE_LEDGER}"\n'
        'command = ["pytest", "-n", "{workers}", "-m", "live_ledger"]\n'
        'modes = ["full"]\nlocal_only = true\ninputs = [".basicly/ledger/**"]\n',
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare the live-ledger tests")


def _release_commit_after_a_ledger_change(repo: Path) -> None:
    _live_ledger_config(repo)
    (repo / ".basicly/ledger/extra.jsonl").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "fix: a ledger change")
    _git(repo, "tag", "-a", "v0.5.2", "-m", "v0.5.2")
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs/notes.md").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "docs: a change after the cut")


def _live_line(repo: Path) -> str:
    outcome = release_checks.run_checks(repo, lambda _argv, _cwd: 0)
    return next(line for line in outcome.lines if line.startswith("live-ledger tests"))


def test_release_checks_take_the_published_tag_as_base_and_not_an_unpushed_local_tag(
    repo: Path,
) -> None:
    _release_commit_after_a_ledger_change(repo)

    line = _live_line(repo)

    assert line.startswith("live-ledger tests: run, ") and "since v0.5.1" in line


def test_release_checks_take_a_tag_as_base_once_origin_publishes_it(repo: Path) -> None:
    _release_commit_after_a_ledger_change(repo)
    _git(repo, "push", "-q", "origin", "refs/tags/v0.5.2")

    line = _live_line(repo)

    assert line.startswith("live-ledger tests: skipped, ") and "since v0.5.2" in line


def test_release_checks_count_every_input_as_changed_when_origin_cannot_be_read(
    repo: Path, tmp_path: Path
) -> None:
    _release_commit_after_a_ledger_change(repo)
    _git(repo, "push", "-q", "origin", "refs/tags/v0.5.2")
    _git(repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))

    line = _live_line(repo)

    assert line.startswith("live-ledger tests: run, ") and "cannot read the tags of origin" in line
