from __future__ import annotations

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from basicly import cli, hooks, lefthook_binary, lefthook_config
from basicly.git_launchers import Choice
from basicly.legacy_hooks import BACKUP
from tests.git_checks_harness import clean_env
from tests.native_hooks import repository

STAGES = ["pre-commit", "commit-msg"]
PERSON = b'#!/bin/sh\nprintf "%s" "$1" > person-output\n'
EVERY = ["post-merge", "post-commit", "pre-commit", "commit-msg", "pre-push"]
CALLS = b"#!/bin/sh\nprintf called >> person-output\nexit 0\nlefthook run commit-msg\n"
CORE_HOOKS = Path(".basicly/core/hooks")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _lefthook_run(repo: Path) -> None:
    held = _git(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    assert Path(held.stdout.strip()).resolve() == (repo / ".git/hooks").resolve()
    (repo / ".git/info/lefthook.checksum").unlink(missing_ok=True)
    subprocess.run(
        [str(lefthook_binary.binary_path(repo)), "run", "pre-commit"],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        check=False,
    )


def _executable(path: Path, body: bytes) -> None:
    path.write_bytes(body)
    path.chmod(0o755)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = repository(tmp_path / "repo")
    (root / CORE_HOOKS / "allow.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    (root / CORE_HOOKS / "message.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        'assert Path(sys.argv[1]).read_text(encoding="utf-8").startswith("chore: ")\n',
        encoding="utf-8",
    )
    specs = [
        hooks.HookSpec("allow", "allow.py", "pre-commit", always_run=True),
        hooks.HookSpec("message", "message.py", "commit-msg", pass_filenames=True),
    ]
    lefthook_config.sync_config(root, specs, CORE_HOOKS.as_posix())
    assert _git(root, "add", ".").returncode == 0
    return root


@pytest.fixture
def cli_repo(work_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    assert _git(work_repo, "init", "-qb", "main").returncode == 0
    monkeypatch.chdir(work_repo)
    return work_repo


def _held(repo: Path) -> dict[str, bytes]:
    folder = repo / ".git/hooks"
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def _printed(shown: str, flag: str) -> list[str]:
    words = next(shlex.split(line) for line in shown.splitlines() if f" {flag} " in line)
    return words[words.index("hooks-build") :]


def test_hooks_build_leaves_replaced_launchers_until_a_person_decides(
    cli_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["hooks-build"]) == 0
    assert cli.main(["hooks-check"]) == 0
    _lefthook_run(cli_repo)
    before = _held(cli_repo)
    tracked = _git(cli_repo, "status", "--porcelain").stdout
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1
    assert ", ".join(EVERY) in capsys.readouterr().err
    assert cli.main(["hooks-build"]) == 1

    shown = capsys.readouterr().err
    assert ", ".join(EVERY) in shown
    assert _held(cli_repo) == before
    assert _git(cli_repo, "status", "--porcelain").stdout == tracked
    assert _printed(shown, "--keep") == ["hooks-build", "--keep", *EVERY]
    command = _printed(shown, "--back-up")
    assert command == ["hooks-build", "--back-up", *EVERY]
    assert cli.main(command) == 0
    assert cli.main(["hooks-check"]) == 0
    assert cli.main(["hooks-build"]) == 0
    assert _held(cli_repo)[f"{BACKUP}/pre-push"] == before["pre-push"]


def test_hooks_check_passes_when_the_launcher_runs_a_hook_that_a_person_keeps(
    cli_repo: Path,
) -> None:
    hook = cli_repo / ".git/hooks/pre-commit"
    _executable(hook, PERSON)
    assert cli.main(["hooks-build"]) == 0

    assert cli.main(["hooks-check"]) == 0

    _executable(hook, PERSON)
    assert cli.main(["hooks-check"]) == 1


@pytest.mark.parametrize("own", [None, PERSON], ids=["no-hook", "own-hook"])
@pytest.mark.parametrize("ci", ["", "true"], ids=["local", "ci"])
def test_a_clone_that_never_had_a_launcher_fails_outside_ci_only(
    cli_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    own: bytes | None,
    ci: str,
) -> None:
    code = 0 if ci else 1
    monkeypatch.setenv("CI", ci)
    assert cli.main(["hooks-build", "--runtime-only"]) == 0
    if own is not None:
        _executable(cli_repo / ".git/hooks/pre-push", own)
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == code

    shown = capsys.readouterr().err
    assert "post-merge, post-commit, pre-commit, commit-msg, pre-push" in shown
    assert "basicly hooks-build`" in shown
    assert ("Note: " in shown) == (code == 0)


def test_hooks_check_names_one_deleted_launcher_outside_ci(
    cli_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    assert cli.main(["hooks-build"]) == 0
    (cli_repo / ".git/hooks/pre-push").unlink()
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1

    assert "in these git hooks: pre-push. " in capsys.readouterr().err


def test_hooks_check_names_one_replaced_launcher_in_ci(
    cli_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CI", "true")
    assert cli.main(["hooks-build"]) == 0
    _executable(cli_repo / ".git/hooks/pre-push", PERSON)
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1

    assert "in these git hooks: pre-push. " in capsys.readouterr().err


@pytest.mark.parametrize(
    "own",
    [
        b"#!/bin/sh\n# lefthook ran here before\nprintf called >> person-output\n",
        b"#!/bin/sh\n# basicly Lefthook launcher, not used\nprintf called >> person-output\n",
        b"#!/bin/sh\n\n# basicly Lefthook launcher\nprintf called >> person-output\n",
        b"#!/bin/sh -e\n# basicly Lefthook launcher\nprintf called >> person-output\n",
    ],
    ids=["comment", "marker-in-a-comment", "marker-on-line-three", "own-first-line"],
)
def test_a_hook_that_only_names_a_launcher_is_a_hook_of_the_person(repo: Path, own: bytes) -> None:
    _executable(repo / ".git/hooks/commit-msg", own)

    assert hooks.install_hooks(repo, STAGES)[0]

    assert (repo / ".git/hooks/commit-msg.basicly-original").read_bytes() == own
    done = _git(repo, "commit", "-m", "chore: allowed")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (repo / "person-output").read_text(encoding="utf-8") == "called"


def test_a_kept_hook_that_calls_lefthook_runs_once_before_the_checks(repo: Path) -> None:
    _executable(repo / ".git/hooks/commit-msg", CALLS)
    done, message = hooks.install_hooks(repo, STAGES)
    assert not done
    assert "--keep commit-msg" in message
    assert _held(repo).get("pre-commit") is None

    assert hooks.install_hooks(repo, STAGES, choice=Choice(keep=["commit-msg"]))[0]
    assert hooks.install_hooks(repo, STAGES)[0]

    assert _git(repo, "commit", "-m", "refused").returncode != 0
    (repo / "person-output").unlink()
    assert _git(repo, "commit", "-m", "chore: allowed").returncode == 0
    assert (repo / "person-output").read_text(encoding="utf-8") == "called"


def test_a_backup_of_a_lefthook_launcher_keeps_the_hook_that_a_person_wrote(repo: Path) -> None:
    folder = repo / ".git/hooks"
    _executable(folder / "commit-msg", PERSON)
    assert hooks.install_hooks(repo, STAGES)[0]
    _lefthook_run(repo)
    stub = (folder / "commit-msg").read_bytes()

    assert hooks.install_hooks(repo, STAGES, choice=Choice(back_up=STAGES))[0]

    assert (folder / BACKUP / "commit-msg").read_bytes() == stub
    assert (folder / "commit-msg.basicly-original").read_bytes() == PERSON
    done = _git(repo, "commit", "-m", "chore: allowed")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (repo / "person-output").is_file()


def test_a_backup_moves_a_saved_hook_that_calls_lefthook_too(repo: Path) -> None:
    folder = repo / ".git/hooks"
    _executable(folder / "commit-msg.basicly-original", CALLS)
    _executable(folder / "commit-msg", CALLS + b"echo later\n")

    assert hooks.install_hooks(repo, STAGES, choice=Choice(back_up=["commit-msg"]))[0]

    assert (folder / BACKUP / "commit-msg.basicly-original").read_bytes() == CALLS
    assert (folder / BACKUP / "commit-msg").read_bytes() == CALLS + b"echo later\n"
    assert _git(repo, "commit", "-m", "chore: allowed").returncode == 0
    assert not (repo / "person-output").exists()


def test_only_a_renamed_launcher_of_basicly_leaves_the_hooks_folder(repo: Path) -> None:
    folder = repo / ".git/hooks"
    assert hooks.install_hooks(repo, STAGES)[0]
    launcher = (folder / "pre-commit").read_bytes()
    (folder / "pre-commit.old").write_bytes(launcher)
    (folder / "commit-msg.old").write_bytes(PERSON)

    assert hooks.install_hooks(repo, STAGES)[0]

    assert not (folder / "pre-commit.old").exists()
    assert (folder / BACKUP / "pre-commit.old").read_bytes() == launcher
    assert (folder / "commit-msg.old").read_bytes() == PERSON


@pytest.mark.parametrize(
    "words",
    [
        ["--back-up", "commit-msg", "--no-install"],
        ["--keep", "commit-msg", "--runtime-only"],
        ["--back-up", "commit-msg", "--keep", "commit-msg"],
        ["--back-up", "update"],
    ],
)
def test_a_choice_that_cannot_be_done_is_a_usage_error(cli_repo: Path, words: list[str]) -> None:
    assert cli.main(["hooks-build", *words]) == 2
    assert not (cli_repo / ".git/hooks/pre-commit").exists()


def test_hooks_check_reads_the_shared_launchers_from_a_linked_worktree(
    repo: Path, tmp_path: Path
) -> None:
    assert hooks.install_hooks(repo, STAGES)[0]
    assert _git(repo, "commit", "-m", "chore: seed").returncode == 0
    lane = tmp_path / "lane"
    assert _git(repo, "worktree", "add", "-q", "-b", "lane", str(lane)).returncode == 0
    assert hooks.missing_hook_installations(lane, STAGES) == []

    _executable(repo / ".git/hooks/commit-msg", PERSON)

    assert hooks.missing_hook_installations(lane, STAGES) == ["commit-msg"]


@pytest.mark.skipif(shutil.which("sh") is None, reason="the person hook is a shell script")
def test_a_kept_commit_msg_hook_receives_the_message_file_from_git(repo: Path) -> None:
    _executable(repo / ".git/hooks/commit-msg", PERSON)
    assert hooks.install_hooks(repo, STAGES)[0]

    done = _git(repo, "commit", "-m", "chore: allowed")

    assert done.returncode == 0, done.stdout + done.stderr
    assert (repo / "person-output").read_text(encoding="utf-8").endswith("COMMIT_EDITMSG")


def _kit_module(name: str) -> ModuleType:
    source = Path(__file__).resolve().parents[1] / CORE_HOOKS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"replaced_hooks_{name}", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("inputs", ["", 'inputs = ["*.txt"]\n'], ids=["tree", "declared-inputs"])
def test_a_passed_check_runs_again_when_a_git_hook_changes(
    repo: Path, monkeypatch: pytest.MonkeyPatch, inputs: str
) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    counted = repo.parent / "runs"
    command = json.dumps([sys.executable, "-c", f"open({str(counted)!r}, 'a').write('x')"])
    (repo / "basicly.toml").write_text(
        f'[[verify.checks]]\nname = "count"\nmodes = ["fast"]\ncommand = {command}\n{inputs}',
        encoding="utf-8",
    )
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".basicly/\n__pycache__/\n", encoding="utf-8")
    assert hooks.install_hooks(repo, STAGES)[0]
    assert _git(repo, "add", ".").returncode == 0
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("BASICLY_SNAPSHOT_TREE", "tree")
    runner = _kit_module("check_runner")
    runs = []
    for replaced in (False, False, True):
        if replaced:
            _executable(repo / ".git/hooks/commit-msg", PERSON)
        assert runner.run_checks(repo, "fast") == 0
        runs.append(len(counted.read_text(encoding="utf-8")))

    assert runs == [1, 1, 2]
