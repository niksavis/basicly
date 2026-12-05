from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from basicly import claude_settings, hook_python, lefthook_binary, lefthook_config
from basicly.hooks import HookSpec, load_hook_specs
from tests.git_wiring_harness import (
    GIT_CHECKS,
    HOOKS,
    ROOT,
    SPEC,
    STUB,
    TIMEOUT,
    head_of,
    hook_env,
    marks,
    pushed_from_terminal,
    run_git,
    stub,
    wired,
)

STAGES = ("pre-commit", "commit-msg", "pre-push", "post-commit", "post-merge")
TEMPLATES = re.compile(r"\{(staged_files|files|push_files|all_files|\d+)\}")
EXCLUDE_ALL = (
    "pre-commit:\n  commands:\n    basicly-dispatch:\n      env:\n"
    "        BASICLY_SECRET_EXCLUDE: '.*'\n"
)
UV_STUB = '#!/bin/sh\necho "$0 $*" >> "$WIRING_UV"\nexit 1\n'


def test_shared_config_git_groups_run_git_checks_through_run_python_without_uv() -> None:
    text = lefthook_config.managed_config(load_hook_specs(), HOOKS)
    data = yaml.safe_load(text)

    assert "min_version" not in data
    assert lefthook_binary.pinned(text) == lefthook_binary.version_of(lefthook_binary.VERSION)
    for stage in STAGES:
        job = data[stage]["commands"]["basicly-dispatch"]
        assert set(data[stage]) == {"commands", "follow"}
        assert job["run"] == f'sh "{HOOKS}/run-python.sh" "{HOOKS}/git_checks.py" dispatch {stage}'
        assert not re.search(r"\buvx?\b", job["run"])
        assert not TEMPLATES.search(job["run"])
        assert job["use_stdin"] is False
        assert json.loads(job["env"]["BASICLY_HOOK_SPECS"])
        assert job["env"]["PYTHONUTF8"] == "1"


def test_shared_config_launcher_starts_git_checks_through_run_python() -> None:
    for stage in STAGES:
        launcher = lefthook_config.render_git_launcher(stage, Path(HOOKS), b"").decode()
        last = launcher.rstrip().splitlines()[-1]

        assert (
            last == f'exec sh "{HOOKS}/run-python.sh" "{HOOKS}/git_checks.py" launch {stage} "$@"'
        )


def test_shared_config_launcher_finds_git_checks_in_a_folded_run_line() -> None:
    hooks = "a long hooks folder with spaces/that yaml folds/hooks"
    text = lefthook_config.managed_config([stub("pre-commit", "a")], hooks)
    launcher = lefthook_config.render_git_launcher("pre-commit", Path(hooks), b"").decode()
    found = re.search(r"grep -q -F '([^']+)'", launcher)

    assert found is not None
    assert any(found[1] in line for line in text.splitlines())


def test_shared_config_claude_guard_command_is_unchanged() -> None:
    settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    commands = [
        hook["command"]
        for groups in settings["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]

    for event in ("pre", "post", "start", "project"):
        assert claude_settings.guard_command(HOOKS, event) in commands


def test_shared_config_agent_groups_keep_the_runtime_dispatch() -> None:
    spec = HookSpec("agent", "agent.py", "posttooluse", manager="claude")
    job = yaml.safe_load(lefthook_config.managed_config([spec], HOOKS))[
        "basicly-claude-posttooluse"
    ]["commands"]["basicly-dispatch"]

    assert job["run"] == f'{hook_python.DISPATCH_COMMAND} "{HOOKS}/lefthook-runtime.py" dispatch'
    assert job["use_stdin"] is True


def test_empty_or_delete_an_empty_commit_runs_the_always_run_checks(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "always")])

    done = run_git(repo, "commit", "--allow-empty", "-m", "chore: empty", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert marks(tmp_path) == ["always "]


def test_empty_or_delete_a_delete_only_commit_runs_the_always_run_checks(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "always")])
    run_git(repo, "rm", "-q", ".gitignore")

    done = run_git(repo, "commit", "-m", "chore: remove", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert marks(tmp_path) == ["always "]


def test_empty_or_delete_a_refusing_check_blocks_an_empty_commit(tmp_path: Path) -> None:
    refuse = HookSpec("refuse", "refuse.py", "pre-commit", always_run=True)
    repo = wired(tmp_path, [refuse], scripts={"refuse.py": "raise SystemExit('refused')\n"})
    before = head_of(repo)

    done = run_git(repo, "commit", "--allow-empty", "-m", "chore: empty", env=hook_env(tmp_path))

    assert done.returncode != 0
    assert "refused" in done.stdout + done.stderr
    assert head_of(repo) == before


def test_empty_or_delete_a_lefthook_skip_refuses_the_commit(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "always")])
    before = head_of(repo)

    done = run_git(
        repo, "commit", "--allow-empty", "-m", "chore: empty", env=hook_env(tmp_path, LEFTHOOK="0")
    )

    assert done.returncode != 0
    assert "managed Git dispatcher did not run" in done.stdout + done.stderr
    assert head_of(repo) == before


def test_wiring_names_the_remedy_when_the_bundled_lefthook_is_missing(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "always")])
    for binary in (repo / ".basicly/bin").glob("lefthook*"):
        binary.unlink()

    done = run_git(repo, "commit", "--allow-empty", "-m", "chore: empty", env=hook_env(tmp_path))

    assert done.returncode != 0
    assert "Lefthook runtime is missing" in done.stderr
    assert "hooks-build --runtime-only" in done.stderr
    assert marks(tmp_path) == []


def test_wiring_keeps_consumer_lefthook_commands_reading_staged_bytes(tmp_path: Path) -> None:
    consumer = 'pre-commit:\n  commands:\n    consumer:\n      run: cat a.txt >> "$WIRING_MARKER"\n'
    repo = wired(tmp_path, [stub("pre-commit", "always")], consumer)
    (repo / "a.txt").write_text("staged\n", encoding="utf-8")
    run_git(repo, "add", "a.txt")
    (repo / "a.txt").write_text("working\n", encoding="utf-8")

    done = run_git(repo, "commit", "-m", "chore: add a", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert sorted(marks(tmp_path)) == ["always ", "staged"]


@pytest.mark.parametrize("code", [1, 2, 5])
def test_wiring_the_launcher_exits_with_the_refusing_check_code(tmp_path: Path, code: int) -> None:
    refuse = HookSpec("refuse", "refuse.py", "pre-commit", always_run=True)
    repo = wired(tmp_path, [refuse], scripts={"refuse.py": f"raise SystemExit({code})\n"})

    done = subprocess.run(
        ["sh", ".git/hooks/pre-commit"],
        cwd=repo,
        env=hook_env(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        check=False,
    )

    assert done.returncode == code, done.stdout + done.stderr
    assert "needs Python" not in done.stderr


def test_wiring_reads_the_checks_from_the_index_not_an_unstaged_edit(tmp_path: Path) -> None:
    other = STUB.replace("{tag}", "other")
    repo = wired(tmp_path, [stub("pre-commit", "always")], scripts={"other.py": other})
    managed = repo / lefthook_config.MANAGED_CONFIG
    managed.write_text(lefthook_config.managed_config([stub("pre-commit", "other")], HOOKS))
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    run_git(repo, "add", "a.txt")

    done = run_git(repo, "commit", "-m", "chore: add a", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert marks(tmp_path) == ["always "]


def test_wiring_hands_a_hook_argument_to_git_checks_without_shell_expansion(
    tmp_path: Path,
) -> None:
    recorder = (
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['WIRING_MARKER']).write_text(json.dumps(sys.argv[1:]), encoding='utf-8')\n"
    )
    spec = HookSpec("recorder", "recorder.py", "commit-msg", pass_filenames=True)
    repo = wired(tmp_path, [spec], scripts={"recorder.py": recorder})
    message = tmp_path / 'it\'s $(touch expanded) "quoted".txt'
    message.write_text("chore: message\n", encoding="utf-8")

    done = run_git(repo, "hook", "run", "commit-msg", "--", str(message), env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads((tmp_path / "marker").read_text(encoding="utf-8")) == [str(message)]
    assert not (repo / "expanded").exists()


def test_wiring_reads_the_secret_exclusion_from_the_index_not_an_unstaged_edit(
    tmp_path: Path,
) -> None:
    refuse = HookSpec("refuse", "refuse.py", "pre-commit", files=r"\.py$")
    repo = wired(tmp_path, [refuse], scripts={"refuse.py": "raise SystemExit('refused')\n"})
    with (repo / "lefthook.yml").open("a", encoding="utf-8") as config:
        config.write(EXCLUDE_ALL)
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    run_git(repo, "add", "a.py")

    done = run_git(repo, "commit", "-m", "chore: add a", env=hook_env(tmp_path))

    assert done.returncode != 0
    assert "refused" in done.stdout + done.stderr


def test_wiring_keeps_an_unstaged_edit_when_a_check_restages_a_fix(tmp_path: Path) -> None:
    fixer = (
        "import subprocess\nfrom pathlib import Path\n"
        "Path('file.txt').write_text('fixed')\n"
        "subprocess.run(['git', 'add', 'file.txt'], check=True)\n"
    )
    repo = wired(tmp_path, [stub("pre-commit", "fix")], scripts={"fix.py": fixer})
    target = repo / "file.txt"
    target.write_text("staged", encoding="utf-8")
    run_git(repo, "add", "file.txt")
    target.write_text("working-only", encoding="utf-8")

    done = run_git(repo, "commit", "-m", "chore: add the file", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert run_git(repo, "show", "HEAD:file.txt").stdout == "fixed"
    assert target.read_text(encoding="utf-8") == "working-only"
    assert run_git(repo, "stash", "list").stdout == ""


@pytest.mark.parametrize("without_git_checks", [False, True])
def test_wiring_hands_an_older_kit_to_its_own_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, without_git_checks: bool
) -> None:
    monkeypatch.setenv("UV_PYTHON", sys.executable)
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    repo = wired(tmp_path, [stub("pre-commit", "older")])
    for name in GIT_CHECKS if without_git_checks else ():
        (repo / HOOKS / name).unlink()
    runtime = (repo / HOOKS / "lefthook-runtime.py").read_text(encoding="utf-8")
    (repo / lefthook_config.MANAGED_CONFIG).write_text(
        "pre-commit:\n  commands:\n    basicly-dispatch:\n"
        + f"      run: {sys.executable} {HOOKS}/lefthook-runtime.py dispatch\n"
        + "      env:\n        BASICLY_HOOK_SPECS: '"
        + json.dumps([{**SPEC, "id": "older", "script": f"{HOOKS}/older.py"}])
        + "'\n"
    )
    assert "def dispatch" in runtime
    run_git(repo, "add", "-A")

    done = run_git(repo, "commit", "-m", "chore: older kit", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert marks(tmp_path) == ["older "]


@pytest.mark.skipif(sys.platform == "win32", reason="the pty module needs a POSIX terminal")
def test_push_from_terminal_finishes_and_hands_the_refs_to_git_checks(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-push", "pushed")])
    remote = tmp_path / "remote.git"
    run_git(tmp_path, "init", "-q", "--bare", str(remote))
    run_git(repo, "remote", "add", "origin", str(remote))
    head = head_of(repo)

    code, said = pushed_from_terminal(repo, hook_env(tmp_path))

    assert code == 0, said
    assert marks(tmp_path) == [f"pushed refs/heads/main {head} refs/heads/main {'0' * 40}"]
    assert run_git(remote, "rev-parse", "main").stdout.strip() == head


def test_fast_verify_basicly_own_pre_commit_runs_pre_commit_script() -> None:
    root = yaml.safe_load((ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    specs = {spec.id: spec for spec in load_hook_specs()}
    data = yaml.safe_load(lefthook_config.managed_config(list(specs.values()), HOOKS))

    assert lefthook_config.MANAGED_CONFIG in root["extends"]
    for stage, check, script in (
        ("pre-commit", "pre-commit-script", "pre-commit.py"),
        ("pre-push", "pre-push-script", "pre-push.py"),
    ):
        job = data[stage]["commands"]["basicly-dispatch"]
        listed = {entry["id"]: entry for entry in json.loads(job["env"]["BASICLY_HOOK_SPECS"])}
        assert listed[check]["script"] == f"{HOOKS}/{script}"
        assert listed[check]["always_run"] is True
        assert "git_checks.py" in job["run"]


def test_fast_verify_pre_commit_script_runs_the_fast_set_through_the_launcher(
    tmp_path: Path,
) -> None:
    script = next(spec for spec in load_hook_specs() if spec.id == "pre-commit-script")
    repo = wired(tmp_path, [script])
    probe = (
        "from pathlib import Path; import os; "
        "Path(os.environ['WIRING_MARKER']).write_text('fast set ran', encoding='utf-8')"
    )
    (repo / "basicly.toml").write_text(
        "[[verify.checks]]\n"
        'name = "probe"\n'
        f'command = [{json.dumps(sys.executable)}, "-c", {json.dumps(probe)}]\n'
        'modes = ["fast"]\n',
        encoding="utf-8",
    )
    run_git(repo, "add", "basicly.toml")

    done = run_git(repo, "commit", "-m", "chore: add the fast set", env=hook_env(tmp_path))

    assert done.returncode == 0, done.stdout + done.stderr
    assert marks(tmp_path) == ["fast set ran"]


def test_no_uv_a_full_commit_through_the_launcher_starts_no_uv(tmp_path: Path) -> None:
    specs = [spec for spec in load_hook_specs() if spec.manager == "git"]
    repo = wired(tmp_path, specs)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name in ("uv", "uvx"):
        (stubs / name).write_text(UV_STUB, encoding="utf-8")
        (stubs / name).chmod(0o755)
    used = tmp_path / "uv-used"
    env = hook_env(tmp_path, WIRING_UV=str(used))
    env["PATH"] = os.pathsep.join((str(stubs), env.get("PATH", "")))
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    run_git(repo, "add", "a.txt")

    done = run_git(repo, "commit", "-m", "chore: add a", env=env)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "git identity OK" in done.stdout + done.stderr
    assert "Commit message format is valid" in done.stdout + done.stderr
    assert not used.exists(), used.read_text(encoding="utf-8")
