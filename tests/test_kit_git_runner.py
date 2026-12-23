from __future__ import annotations

import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker" / "git_runner.py"


def _load() -> ModuleType:
    name = "basicly_tracker_kit_git_runner_under_test"
    spec = importlib.util.spec_from_file_location(name, KIT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = _load()


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


@pytest.mark.parametrize("value", ["a" * 40, "0123456789abcdef" * 4])
def test_a_full_commit_id_passes(value: str) -> None:
    assert runner.commit_id(value) == value


@pytest.mark.parametrize(
    "value",
    ["", "HEAD", "a" * 39, "A" * 40, "a" * 41, "a" * 40 + "\n", "-" + "a" * 39, "main", 7],
)
def test_a_bad_commit_id_is_refused(value: object) -> None:
    with pytest.raises(runner.GitValueError, match="commit id"):
        runner.commit_id(value)


def test_a_new_writer_id_passes_its_own_check() -> None:
    made = runner.new_writer_id()

    assert runner.writer_id(made) == made
    assert made != runner.new_writer_id()


@pytest.mark.parametrize(
    "value", ["", "a" * 31, "a" * 33, "G" * 32, "../" + "a" * 29, "a" * 31 + "/", "a" * 32 + " "]
)
def test_a_bad_writer_id_is_refused(value: str) -> None:
    with pytest.raises(runner.GitValueError, match="writer id"):
        runner.writer_id(value)


@pytest.mark.parametrize(
    "value",
    [
        "https://github.com/owner/repo-backlog.git",
        "https://bitbucket.org/owner/repo-backlog",
        "ssh://git@github.com/owner/repo-backlog.git",
        "ssh://git@example.com:2222/team/repo-backlog.git",
        "git@github.com:owner/repo-backlog.git",
    ],
)
def test_a_forge_url_passes(value: str) -> None:
    assert runner.remote_url(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "http://github.com/owner/repo.git",
        "ext::sh -c touch% /tmp/pwned",
        "fd::17",
        "-uevil",
        "--upload-pack=touch /tmp/pwned",
        "git@-oProxyCommand=evil:repo",
        "-oProxyCommand=evil@host:repo",
        "git@github.com:-repo",
        "https://github.com/owner/repo git",
        "https://github.com/owner/repo\n",
        "ssh://-oProxyCommand=evil/repo",
        "/srv/git/repo.git",
        "file:///srv/git/repo.git",
    ],
)
def test_a_bad_url_is_refused(value: str) -> None:
    with pytest.raises(runner.GitValueError, match="backlog URL"):
        runner.remote_url(value)


def test_a_file_url_passes_only_when_allowed() -> None:
    value = "file:///srv/git/repo.git"

    assert runner.remote_url(value, allow_file=True) == value


def test_git_output_is_returned(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")

    assert runner.run(["rev-parse", "--is-inside-work-tree"], repo).strip() == "true"


def test_a_failed_git_command_raises_with_its_exit_code(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")

    with pytest.raises(runner.GitCommandError) as caught:
        runner.run(["rev-parse", "--verify", "--quiet", "no-such-ref"], repo)

    assert caught.value.returncode == 1
    assert str(caught.value) == "git rev-parse failed with exit code 1"


def test_the_ext_transport_is_refused_by_git(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")
    marker = tmp_path / "pwned"

    with pytest.raises(runner.GitCommandError):
        runner.run(
            ["ls-remote", runner.END_OF_OPTIONS, f"ext::sh -c touch% {marker.as_posix()}"],
            repo,
        )

    assert not marker.exists()


def test_a_local_remote_is_refused_unless_file_is_allowed(tmp_path: Path) -> None:
    source = _init_repo(tmp_path / "source")
    subprocess.run(
        ["git", "-C", str(source), "commit", "-q", "--allow-empty", "-m", "seed"],
        check=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        },
    )
    url = source.resolve().as_uri()

    with pytest.raises(runner.GitCommandError):
        runner.run(["ls-remote", runner.END_OF_OPTIONS, url], tmp_path)

    assert "HEAD" in runner.run(
        ["ls-remote", runner.END_OF_OPTIONS, url], tmp_path, allow_file=True
    )


def test_the_callers_repository_variables_do_not_reach_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path / "repo")
    other = _init_repo(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))

    found = runner.run(["rev-parse", "--absolute-git-dir"], repo).strip()

    assert Path(found).resolve() == (repo / ".git").resolve()


def test_git_opens_only_the_trackers_own_bare_repository_when_git_refuses_bare_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own, other = tmp_path / "own.git", tmp_path / "other.git"
    for bare in (own, other):
        runner.run(["init", "-q", "--bare", str(bare)], tmp_path)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "safe.bareRepository")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "explicit")

    runner.own_bare(own)

    assert runner.run(["rev-parse", "--is-bare-repository"], own).strip() == "true"
    with pytest.raises(runner.GitCommandError):
        runner.run(["rev-parse", "--is-bare-repository"], other)


def test_git_missing_from_path_raises_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    with pytest.raises(runner.GitMissingError, match="install git"):
        runner.run(["--version"], tmp_path)


@pytest.mark.parametrize("args", [[], ["status", 3]])
def test_arguments_that_are_not_strings_are_refused(tmp_path: Path, args: list[object]) -> None:
    with pytest.raises(runner.GitValueError):
        runner.run(args, tmp_path)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    if not Path("/proc").is_dir():
        return True
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1]
    except FileNotFoundError, ProcessLookupError:
        return False
    return not state.startswith("Z")


@pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX; Windows kills git")
def test_a_timeout_stops_git_and_its_children_and_raises_by_name(tmp_path: Path) -> None:
    pid_file = tmp_path / "ssh.pid"
    hang = f"echo $$ > '{pid_file.as_posix()}'; exec sleep 30 #"

    started = time.monotonic()
    with pytest.raises(runner.GitTimeoutError, match="git ls-remote did not finish within 1 s"):
        runner.run(
            ["ls-remote", runner.END_OF_OPTIONS, "ssh://git@example.invalid/owner/repo.git"],
            tmp_path,
            timeout=1.0,
            env={"GIT_SSH_COMMAND": hang},
        )
    elapsed = time.monotonic() - started

    assert elapsed < 10
    deadline = time.monotonic() + 5
    pid = int(pid_file.read_text().strip())
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(pid)


def _slow_ref_hook(repo: Path, body: str) -> None:
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\n[ "$1" = prepared ] || exit 0\n{body}\n', encoding="utf-8")
    hook.chmod(0o755)


def _commit(repo: Path) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(
        ["git", *identity, "commit", "-q", "--allow-empty", "-m", "one"],
        cwd=repo,
        env=clean,
        check=True,
    )
    return runner.run(["rev-parse", "HEAD"], repo).strip()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM for a group")
def test_a_stopped_git_removes_the_ref_lock_that_it_holds(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")
    head = _commit(repo)
    lock = repo / ".git" / "refs" / "heads" / "other.lock"
    seen = tmp_path / "seen"
    _slow_ref_hook(repo, f"[ -e '{lock.as_posix()}' ] && : > '{seen.as_posix()}'\nsleep 30")

    with pytest.raises(runner.GitTimeoutError):
        runner.run(["update-ref", "refs/heads/other", head], repo, timeout=1.0)

    assert seen.exists()
    assert not lock.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM for a group")
def test_a_git_child_that_ignores_the_soft_stop_is_killed(tmp_path: Path) -> None:
    pid_file = tmp_path / "ssh.pid"
    stubborn = f"trap '' TERM; echo $$ > '{pid_file.as_posix()}'; while :; do sleep 1; done #"

    started = time.monotonic()
    with pytest.raises(runner.GitTimeoutError):
        runner.run(
            ["ls-remote", runner.END_OF_OPTIONS, "ssh://git@example.invalid/owner/repo.git"],
            tmp_path,
            timeout=1.0,
            env={"GIT_SSH_COMMAND": stubborn, "GIT_SSH_VARIANT": "ssh"},
        )

    assert 1.9 < time.monotonic() - started < 10
    deadline = time.monotonic() + 5
    pid = int(pid_file.read_text().strip())
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(pid)


def test_a_kill_that_macos_refuses_for_an_ended_group_still_raises_the_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if sys.platform == "win32":
        pytest.skip("Windows has no SIGTERM for a group")
    real, hard = os.killpg, signal.SIGKILL

    def killpg(group: int, sent: int) -> None:
        real(group, sent)
        if sent == hard:
            raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "killpg", killpg)
    with pytest.raises(runner.GitTimeoutError):
        runner.run(
            ["ls-remote", runner.END_OF_OPTIONS, "ssh://git@example.invalid/owner/repo.git"],
            tmp_path,
            timeout=0.5,
            env={"GIT_SSH_COMMAND": "trap '' TERM; sleep 5 #", "GIT_SSH_VARIANT": "ssh"},
        )


def test_a_refused_url_never_echoes_a_credential() -> None:
    token = "ghp" + "_" + "A" * 20

    with pytest.raises(runner.GitValueError) as caught:
        runner.remote_url(f"https://user:{token}@github.com/owner/repo.git")

    assert token not in str(caught.value)


@pytest.mark.parametrize("override", ["environment", "global-config"])
def test_an_inherited_protocol_override_cannot_enable_ext(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, override: str
) -> None:
    repo = _init_repo(tmp_path / "repo")
    marker = tmp_path / "pwned"
    if override == "environment":
        monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "ext:file:https:ssh")
    else:
        config = tmp_path / "gitconfig"
        config.write_text('[protocol "ext"]\n\tallow = always\n', encoding="utf-8")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))

    with pytest.raises(runner.GitCommandError):
        runner.run(
            ["ls-remote", runner.END_OF_OPTIONS, f"ext::sh -c touch% {marker.as_posix()}"],
            repo,
        )

    assert not marker.exists()


@pytest.mark.parametrize(
    "template",
    [
        "https://{token}@github.com/owner/repo.git",
        "https://git@github.com/owner/repo.git",
        "ssh://{token}@github.com/owner/repo.git",
        "{token}@github.com:owner/repo.git",
        "ssh://{long}@github.com/owner/repo.git",
    ],
)
def test_a_url_whose_user_part_can_carry_a_token_is_refused(template: str) -> None:
    token = "ghp" + "_" + "A" * 36
    value = template.format(token=token, long="a" * 33)

    with pytest.raises(runner.GitValueError) as caught:
        runner.remote_url(value)

    assert token not in str(caught.value)


@pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX; Windows kills git")
def test_a_timeout_names_the_command_behind_the_settings_of_git(tmp_path: Path) -> None:
    with pytest.raises(
        runner.GitTimeoutError, match=r"git ls-remote did not finish within 0\.12 s"
    ):
        runner.run(
            [
                "-c",
                "gc.auto=0",
                "ls-remote",
                runner.END_OF_OPTIONS,
                "ssh://git@example.invalid/a.git",
            ],
            tmp_path,
            timeout=0.1234,
            env={"GIT_SSH_COMMAND": "exec sleep 30 #"},
        )
