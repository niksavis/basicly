from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from basicly import runner, session
from basicly.checkout import COLOUR_ENV_FORCING, GIT_ENV_KEPT
from tests import ledger_guard, live_state
from tests.capability_fixtures import DIR_ENV, capability_file
from tests.committed_ledger import committed_ledger

pytest_plugins = ["tests.pytest_shard"]

REPO_ROOT = Path(__file__).resolve().parent.parent

LIVE_LEDGER = REPO_ROOT / ".basicly" / "ledger"

AGENT_BINARIES = frozenset({"claude", "codex", "copilot"})


def _drop_ambient_git_env() -> None:

    for name in [
        name for name in os.environ if name.startswith("GIT_") and name not in GIT_ENV_KEPT
    ]:
        del os.environ[name]


_drop_ambient_git_env()


def _drop_ambient_colour_env() -> None:

    for name in COLOUR_ENV_FORCING:
        os.environ.pop(name, None)


_drop_ambient_colour_env()

WRITER_MARKERS = ("BR_AGENT_NAME", "AI_AGENT", "CLAUDECODE", "BASICLY_HOLDER")


def _drop_ambient_writer_env() -> None:

    for name in WRITER_MARKERS:
        os.environ.pop(name, None)


_drop_ambient_writer_env()


HOME_VARIABLES = ("HOME", "USERPROFILE", "XDG_CONFIG_HOME")


@pytest.fixture(scope="session", autouse=True)
def _no_ambient_home(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:

    before = {name: os.environ.get(name) for name in (*HOME_VARIABLES, "XDG_CACHE_HOME")}
    os.environ.setdefault("XDG_CACHE_HOME", str(Path.home() / ".cache"))
    home = tmp_path_factory.mktemp("home")
    for name in HOME_VARIABLES:
        os.environ[name] = str(home)
    yield
    for name, value in before.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@pytest.fixture(autouse=True)
def _vault_state_for_the_live_ledger_only(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.node.get_closest_marker("live_ledger"):
        monkeypatch.setenv(live_state.STATE_VARIABLE, str(live_state.LIVE_STATE_ROOT))
        return
    for name in (live_state.STATE_VARIABLE, "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_ambient_capabilities(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DIR_ENV, str(tmp_path_factory.mktemp("capabilities")))


@pytest.fixture
def drawn() -> Path:
    return capability_file(Path(os.environ[DIR_ENV]))


def _shared_git_config() -> Path | None:

    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    common = Path(proc.stdout.strip())
    if not common.is_absolute():
        common = REPO_ROOT / common
    return common / "config"


@pytest.fixture(scope="session", autouse=True)
def _shared_git_config_untouched() -> Iterator[None]:

    config = _shared_git_config()
    before = config.read_text(encoding="utf-8") if config is not None else None
    yield
    if config is None:
        return
    assert config.read_text(encoding="utf-8") == before, (
        f"the suite rewrote {config}. A test reached the repository under test instead of"
        " its own fixture — see tests/test_repo_isolation.py (basicly-e2mz.15)."
    )


def _leaked_git_env() -> list[str]:
    return sorted(
        name for name in os.environ if name.startswith("GIT_") and name not in GIT_ENV_KEPT
    )


@pytest.fixture(autouse=True)
def _ambient_git_env_stays_scrubbed() -> Iterator[None]:

    assert not _leaked_git_env(), (
        f"a forbidden GIT_* survived into this test: {_leaked_git_env()}. The import-time"
        " scrub is what stops it, so this means the scrub stopped running."
    )
    yield
    assert not _leaked_git_env(), (
        f"this test left {_leaked_git_env()} in os.environ. Git resolves which repository"
        " it is talking to from the environment before cwd, so it retargets every git call"
        " the next test makes, whatever tmp path that test passes (basicly-e2mz.15)."
    )


VAULT_RUN_VARIABLES = ("CI", "BASICLY_TRACKER_EPHEMERAL", "BASICLY_TRACKER_SESSION")
VAULT_TEST_HOLDER = "vault tester"


@pytest.fixture(autouse=True)
def _vault_tests_start_the_same_on_ci_and_locally(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:

    name = Path(str(request.node.fspath)).name
    if name.startswith(("test_kit_vault", "test_claim_load")):
        for variable in VAULT_RUN_VARIABLES:
            monkeypatch.delenv(variable, raising=False)
        monkeypatch.setenv("BASICLY_HOLDER", VAULT_TEST_HOLDER)


@pytest.fixture(autouse=True)
def _hide_ambient_agent_cli(monkeypatch: pytest.MonkeyPatch) -> None:

    real_which = shutil.which

    def which(cmd: str, mode: int = os.F_OK | os.X_OK, path: str | None = None) -> str | None:
        if Path(cmd).name.removesuffix(".exe").lower() in AGENT_BINARIES:
            return None
        return real_which(cmd, mode, path)

    monkeypatch.setattr(shutil, "which", which)


@pytest.fixture(autouse=True)
def _reset_process_globals():

    runner.reset_process_budget()
    session.clear_overrides()
    yield
    runner.reset_process_budget()
    session.clear_overrides()


@pytest.fixture(autouse=True)
def _outside_the_live_repository(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> None:
    if request.node.get_closest_marker("live_ledger"):
        return
    if request.node.get_closest_marker("repository_cwd"):
        return
    if Path.cwd().resolve() == REPO_ROOT.resolve():
        request.getfixturevalue("monkeypatch").chdir(tmp_path_factory.mktemp("cwd"))


@pytest.fixture(autouse=True)
def _the_live_ledger_is_never_written(request: pytest.FixtureRequest) -> Iterator[None]:

    with ledger_guard.watching(LIVE_LEDGER, request.node.nodeid) as watch:
        if request.node.get_closest_marker("live_ledger"):
            yield
        else:
            with ledger_guard.independent_of(LIVE_LEDGER, request.node.nodeid):
                yield
    ledger_guard.report(watch)


@pytest.fixture(scope="session")
def _tracked_repo_files() -> tuple[Path, ...]:

    listing = subprocess.run(  # nosec B603 B607
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = tuple(Path(name) for name in listing.stdout.split("\0") if name)
    absent = [name for name in tracked if not (REPO_ROOT / name).exists()]
    if absent:
        shown = "\n  ".join(str(name) for name in absent[:10])
        more = f"\n  ... and {len(absent) - 10} more" if len(absent) > 10 else ""
        raise RuntimeError(
            f"{len(absent)} tracked file(s) deleted but not staged, so the work_repo "
            f"fixture cannot build a tree that matches CI.\n  "
            f"{shown}{more}\n"
            "Stage the deletions with `git add -A`, or restore them with `git restore`."
        )
    return tracked


WORK_REPO_LEFT_OUT = ("tests",)
LIVE_TRACKER_PATHS = frozenset({".basicly-tracker.toml"})
LIVE_TRACKER_DIRS = frozenset({(".basicly", "ledger"), (".basicly", "ledger-archive")})


def copy_tracked(work: Path, tracked: tuple[Path, ...], *, live: bool) -> None:
    for relative in tracked:
        source = REPO_ROOT / relative
        if relative.parts[0] in WORK_REPO_LEFT_OUT or not source.is_file():
            continue
        if not live and (
            relative.as_posix() in LIVE_TRACKER_PATHS or relative.parts[:2] in LIVE_TRACKER_DIRS
        ):
            continue
        destination = work / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


@pytest.fixture
def work_repo(
    tmp_path: Path, _tracked_repo_files: tuple[Path, ...], request: pytest.FixtureRequest
) -> Path:

    work = tmp_path / "repo"
    copy_tracked(
        work, _tracked_repo_files, live=bool(request.node.get_closest_marker("live_ledger"))
    )
    if not request.node.get_closest_marker("live_ledger"):
        shutil.copytree(REPO_ROOT / "tests/fixtures/work_repo/ledger", work / ".basicly/ledger")
    elif (REPO_ROOT / ".basicly/ledger").is_file():
        for name in LIVE_TRACKER_PATHS:
            (work / name).unlink(missing_ok=True)
        (work / ".basicly/ledger").unlink()
        shutil.rmtree(work / ".basicly/ledger-archive", ignore_errors=True)
        shutil.copytree(committed_ledger(REPO_ROOT), work / ".basicly/ledger")
    artifacts = REPO_ROOT / "build/lefthook"
    if artifacts.is_dir():
        shutil.copytree(artifacts, work / "build/lefthook")
    return work


MEASURED_PREFIX = "measured_"


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.failed:
        print(
            f"\nFAILED {report.nodeid} during {report.when}\n{report.longreprtext}",
            file=sys.stderr,
            flush=True,
        )


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:

    rows = [
        (report.nodeid, name, value)
        for outcome in ("passed", "failed")
        for report in terminalreporter.stats.get(outcome, [])
        for name, value in getattr(report, "user_properties", ())
        if str(name).startswith(MEASURED_PREFIX)
    ]
    if rows:
        terminalreporter.write_sep("-", "measured")
        for nodeid, name, value in rows:
            terminalreporter.write_line(f"{nodeid}: {name} = {value}")


@pytest.fixture
def migration_identity(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path_factory.mktemp("identity") / "gitconfig"
    config.write_text("[user]\n\tname = Migration Tester\n\temail = tester@example.invalid\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
