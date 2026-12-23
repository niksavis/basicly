from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from basicly import cli, hooks, lefthook_binary, lefthook_config
from basicly.legacy_hooks import BACKUP, lefthook_launcher
from tests.git_checks_harness import clean_env
from tests.native_hooks import repository

STAGES = ["pre-commit", "commit-msg"]
PERSON = b'#!/bin/sh\nprintf "%s" "$1" > person-output\n'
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


def test_hooks_check_names_every_hook_that_a_lefthook_run_replaced_after_a_pass(
    cli_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["hooks-build"]) == 0
    assert cli.main(["hooks-check"]) == 0
    _lefthook_run(cli_repo)
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1

    refused = capsys.readouterr().err
    assert "post-merge, post-commit, pre-commit, commit-msg, pre-push" in refused
    assert "basicly hooks-build" in refused
    assert cli.main(["hooks-build"]) == 0
    assert cli.main(["hooks-check"]) == 0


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
    assert "Run `basicly hooks-build`" in shown
    assert ("Note: " in shown) == (code == 0)


def test_hooks_check_names_one_deleted_launcher_outside_ci(
    cli_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    assert cli.main(["hooks-build"]) == 0
    (cli_repo / ".git/hooks/pre-push").unlink()
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1

    assert "in the git hooks pre-push. " in capsys.readouterr().err


def test_hooks_check_names_one_replaced_launcher_in_ci(
    cli_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CI", "true")
    assert cli.main(["hooks-build"]) == 0
    _executable(cli_repo / ".git/hooks/pre-push", PERSON)
    capsys.readouterr()

    assert cli.main(["hooks-check"]) == 1

    assert "in the git hooks pre-push. " in capsys.readouterr().err


@pytest.mark.parametrize("local", ["lefthook-local.yml", ".lefthook-local.yml"])
def test_hooks_build_names_a_private_lefthook_file_that_stops_to_run(
    repo: Path, local: str
) -> None:
    (repo / ".gitignore").write_text(f"{local}\n", encoding="utf-8")
    (repo / local).write_text("output: false\n", encoding="utf-8")
    _lefthook_run(repo)

    first = hooks.install_hooks(repo, STAGES)
    second = hooks.install_hooks(repo, STAGES)

    assert first[0] and second[0]
    assert f"no longer read {local}: " in first[1]
    assert local not in second[1]


def _own_line(stub: bytes, place: str) -> bytes:
    call = b"\ncall_lefthook run"
    inside = b"\ncall_lefthook()\n{\n"
    return {
        "start": lambda: stub.replace(b"#!/bin/sh\n", b"#!/bin/sh\nmake lint\n", 1),
        "function": lambda: stub.replace(inside, inside + b"  make lint\n", 1),
        "call": lambda: stub.replace(call, b"\nmake lint" + call, 1),
        "end": lambda: stub + b"\nmake lint\n",
    }[place]()


@pytest.mark.parametrize("place", ["start", "function", "call", "end"])
def test_a_lefthook_launcher_with_a_line_of_a_person_stays_a_hook_of_the_person(
    repo: Path, place: str
) -> None:
    _lefthook_run(repo)
    hook = repo / ".git/hooks/commit-msg"
    own = _own_line(hook.read_bytes(), place)
    assert own.count(b"make lint") == 1
    _executable(hook, own)

    assert hooks.install_hooks(repo, STAGES)[0]

    assert b"BASICLY_FOREIGN_HOOK" in hook.read_bytes()
    assert (repo / ".git/hooks/commit-msg.basicly-original").read_bytes() == own


FOLDER = b'dir="$(git rev-parse --show-toplevel)"'
MISSING = b'echo "Can\'t find lefthook in PATH"'


@pytest.mark.parametrize(
    ("line", "own"),
    [
        (FOLDER, FOLDER + b"; make lint"),
        (FOLDER, b"dir=. make lint"),
        (b'    go tool lefthook "$@"', b'    ./tools/lefthook-with-lint.sh "$@"'),
        (b'    go tool lefthook "$@"', b'    make lefthook "$@"'),
        (b"elif go tool lefthook -h", b"elif make lint lefthook -h"),
        (MISSING, b'echo "$(npm test)"'),
        (MISSING, b'echo "my own text"'),
        (b"call_lefthook()", b"[ -f a;make ] && . a;make\ncall_lefthook()"),
    ],
)
def test_a_changed_line_of_a_lefthook_launcher_makes_it_a_hook_of_the_person(
    repo: Path, line: bytes, own: bytes
) -> None:
    _lefthook_run(repo)
    stub = (repo / ".git/hooks/commit-msg").read_bytes()
    assert lefthook_launcher("commit-msg", stub)
    assert line in stub

    assert not lefthook_launcher("commit-msg", stub.replace(line, own, 1))


def test_hooks_build_prints_what_no_longer_runs(
    cli_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["hooks-build", "--no-install"]) == 0
    (cli_repo / ".gitignore").write_text("lefthook-local.yml\n", encoding="utf-8")
    (cli_repo / "lefthook-local.yml").write_text("output: false\n", encoding="utf-8")
    _lefthook_run(cli_repo)
    capsys.readouterr()

    assert cli.main(["hooks-build"]) == 0

    shown = capsys.readouterr().out
    assert "Note: the Lefthook launcher of " in shown
    assert "pre-push no longer runs" in shown
    assert "no longer read lefthook-local.yml: " in shown
    assert cli.main(["hooks-build"]) == 0
    assert "Note: " not in capsys.readouterr().out


OLD_LAUNCHER = b"""#!/bin/sh

if [ "$LEFTHOOK" = "0" ]; then
  exit 0
fi

set -a
[ -f ~/.lefthookrc ] && . ~/.lefthookrc

call_lefthook()
{
  dir="$(git rev-parse --show-toplevel)"

  if lefthook -h >/dev/null 2>&1
  then
    eval lefthook $@
  elif test -f "$dir/node_modules/lefthook/bin/index.js"
  then
    eval "\\"$dir/node_modules/lefthook/bin/index.js\\" $@"
  elif npx @evilmartians/lefthook -h >/dev/null 2>&1
  then
    npx @evilmartians/lefthook $@
  else
    echo "Can't find lefthook in PATH"
  fi
}

call_lefthook "run commit-msg $@"
"""


def test_the_launcher_of_an_older_lefthook_is_known_for_its_own_stage_only() -> None:
    assert lefthook_launcher("commit-msg", OLD_LAUNCHER)
    assert not lefthook_launcher("pre-commit", OLD_LAUNCHER)
    assert not lefthook_launcher("commit-msg", OLD_LAUNCHER.replace(b"set -a", b"make lint"))


def test_hooks_check_reads_the_shared_launchers_from_a_linked_worktree(
    repo: Path, tmp_path: Path
) -> None:
    assert hooks.install_hooks(repo, STAGES)[0]
    assert _git(repo, "commit", "-m", "chore: seed").returncode == 0
    lane = tmp_path / "lane"
    assert _git(repo, "worktree", "add", "-q", "-b", "lane", str(lane)).returncode == 0
    assert hooks.replaced_hook_installations(lane, STAGES) == []

    _executable(repo / ".git/hooks/commit-msg", PERSON)

    assert hooks.replaced_hook_installations(lane, STAGES) == ["commit-msg"]


def test_a_commit_passes_after_a_lefthook_run_and_a_new_install(repo: Path) -> None:
    assert hooks.install_hooks(repo, STAGES)[0]
    _lefthook_run(repo)
    directory = repo / ".git/hooks"
    stub = (directory / "commit-msg").read_bytes()
    assert lefthook_launcher("commit-msg", stub)

    assert hooks.install_hooks(repo, STAGES)[0]

    done = _git(repo, "commit", "-m", "chore: allowed")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not (directory / "commit-msg.basicly-original").exists()
    assert (directory / BACKUP / "commit-msg").read_bytes() == stub


def test_a_lefthook_launcher_that_an_earlier_build_kept_no_longer_runs(repo: Path) -> None:
    assert hooks.install_hooks(repo, STAGES)[0]
    _lefthook_run(repo)
    directory = repo / ".git/hooks"
    for stage in STAGES:
        (directory / stage).rename(directory / f"{stage}.basicly-original")
        (directory / f"{stage}.old").rename(directory / stage)

    assert hooks.install_hooks(repo, STAGES)[0]

    done = _git(repo, "commit", "-m", "chore: allowed")
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_consumer_lefthook_launcher_comes_back_on_uninstall_and_never_runs_twice(
    repo: Path,
) -> None:
    _lefthook_run(repo)
    hook = repo / ".git/hooks/commit-msg"
    stub = hook.read_bytes()

    assert hooks.install_hooks(repo, STAGES)[0]

    assert b"BASICLY_FOREIGN_HOOK" not in hook.read_bytes()
    assert hooks.uninstall_hooks(repo, STAGES)[0]
    assert hook.read_bytes() == stub


def test_hooks_build_refuses_a_launcher_beside_an_original_and_repair_keeps_the_original(
    cli_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = cli_repo / ".git/hooks"
    _executable(directory / "commit-msg", PERSON)
    assert cli.main(["hooks-build"]) == 0
    _lefthook_run(cli_repo)
    stub = (directory / "commit-msg").read_bytes()
    capsys.readouterr()

    assert cli.main(["hooks-build"]) == 1

    assert "run `basicly hooks-build --repair`" in capsys.readouterr().err
    assert (directory / "commit-msg").read_bytes() == stub
    for _ in range(2):
        assert cli.main(["hooks-build", "--repair"]) == 0
        assert cli.main(["hooks-check"]) == 0
        assert (directory / "commit-msg.basicly-original").read_bytes() == PERSON
        assert [path.name for path in (directory / BACKUP).glob("commit-msg*")].count(
            "commit-msg"
        ) == 1
    assert b"commit-msg.basicly-original" in (directory / "commit-msg").read_bytes()


@pytest.mark.parametrize("flag", ["--no-install", "--runtime-only"])
def test_repair_refuses_a_flag_that_leaves_the_git_hooks_alone(cli_repo: Path, flag: str) -> None:
    assert cli.main(["hooks-build", "--repair", flag]) == 2
    assert not (cli_repo / ".git/hooks/pre-commit").exists()


@pytest.mark.parametrize("own", [PERSON, None], ids=["own", "edited-lefthook"])
def test_repair_never_replaces_a_hook_that_a_person_wrote(repo: Path, own: bytes | None) -> None:
    directory = repo / ".git/hooks"
    _executable(directory / "commit-msg", b"#!/bin/sh\necho earlier\n")
    assert hooks.install_hooks(repo, STAGES)[0]
    if own is None:
        _lefthook_run(repo)
        own = (directory / "commit-msg").read_bytes() + b"\necho mine\n"
    _executable(directory / "commit-msg", own)

    done, message = hooks.install_hooks(repo, STAGES, repair=True)

    assert not done
    assert "commit-msg.basicly-original" in message
    assert "basicly hooks-build" in message
    assert (directory / "commit-msg").read_bytes() == own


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
