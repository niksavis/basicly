from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from basicly import checkout, cli, hooks, lefthook_artifacts, lefthook_binary, release
from basicly.hooks import HookSpec
from basicly.lefthook_config import managed_config, root_config, sync_config, unstaged_hook_remedy

RUNTIME = Path(__file__).resolve().parent.parent / ".basicly/core/hooks/lefthook-runtime.py"


def test_merge_preserves_foreign_hooks_and_is_idempotent() -> None:
    current = "pre-commit:\n  commands:\n    consumer:\n      run: echo hi\n"
    result = root_config(current)
    assert yaml.safe_load(result)["pre-commit"]["commands"]["consumer"] == {"run": "echo hi"}
    assert root_config(result) == result


def test_only_git_hook_groups_follow_child_output() -> None:
    specs = [
        HookSpec("check", "check.py", "pre-push"),
        HookSpec("guard", "guard.py", "PreToolUse", manager="claude"),
        HookSpec("guard", "guard.py", "pretooluse", manager="codex"),
        HookSpec("guard", "guard.py", "preToolUse", manager="copilot"),
    ]
    config = yaml.safe_load(managed_config(specs, ".basicly/core/hooks"))
    assert config["pre-push"]["follow"] is True
    assert all(
        "follow" not in group for name, group in config.items() if name.startswith("basicly-")
    )


def test_only_guard_dispatched_agent_entries_carry_the_dispatch_key() -> None:
    specs = hooks.load_hook_specs()
    marked = {spec.id for spec in specs if spec.dispatch}
    config = yaml.safe_load(managed_config(specs, ".basicly/core/hooks"))

    carried = {
        (name, entry["id"])
        for name, group in config.items()
        if isinstance(group, dict)
        for entry in json.loads(group["commands"]["basicly-dispatch"]["env"]["BASICLY_HOOK_SPECS"])
        if "dispatch" in entry
    }

    assert len(marked) == 33
    assert carried == {
        (f"basicly-{spec.manager}-{spec.stage}", spec.id) for spec in specs if spec.dispatch
    }
    assert {spec.manager for spec in specs if spec.dispatch} == {"claude", "codex", "copilot"}


@pytest.mark.parametrize(
    ("manager", "stage", "dispatch"),
    [
        ("codex", "posttooluse", "guard"),
        ("copilot", "posttooluse", "guard"),
        ("copilot", "sessionstart", "guard"),
        ("codex", "pretooluse", "guard-project"),
        ("claude", "posttooluse", "guard-project"),
        ("claude", "pretooluse", "x"),
    ],
)
def test_load_rejects_a_dispatch_outside_the_claude_pretooluse_guard(
    tmp_path: Path, manager: str, stage: str, dispatch: str
) -> None:
    hooks_dir = tmp_path / "hooks"
    hooks_dir.mkdir()
    (hooks_dir / "hooks.yaml").write_text(
        f"hooks:\n  - id: x\n    script: x.py\n    stage: {stage}\n"
        f"    manager: {manager}\n    dispatch: {dispatch}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="has dispatch"):
        hooks.load_hook_specs(hooks_dir)


def _runtime_dispatch(tmp_path: Path, manager: str, stage: str) -> dict:
    (tmp_path / ".git").mkdir()
    (tmp_path / "hooks").mkdir()
    runtime = tmp_path / "hooks" / "lefthook-runtime.py"
    runtime.write_bytes(RUNTIME.read_bytes())
    (tmp_path / "hooks" / "refuse.py").write_text("raise SystemExit(2)\n", encoding="utf-8")
    entry = {"script": "hooks/refuse.py", "files": "", "pass_filenames": False, "matcher": "Bash"}
    spec = {**entry, "id": "marked", "manager": manager, "stage": stage, "dispatch": "guard"}
    result = tmp_path / "result.json"
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update({"BASICLY_HOOK_SPECS": json.dumps([spec]), "BASICLY_HOOK_RESULT": str(result)})
    subprocess.run(
        [sys.executable, str(runtime), "dispatch"],
        input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "true"}}),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=120,
    )
    return json.loads(result.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("manager", "stage", "code"),
    [
        ("claude", "pretooluse", 0),
        ("codex", "pretooluse", 0),
        ("copilot", "pretooluse", 0),
        ("copilot", "posttooluse", 2),
    ],
)
def test_runtime_skips_only_the_specs_guard_runs(
    tmp_path: Path, manager: str, stage: str, code: int
) -> None:
    assert _runtime_dispatch(tmp_path, manager, stage)["code"] == code


def test_hook_entry_quotes_paths_with_spaces() -> None:
    spec = HookSpec("check", "check.py", "pre-commit")
    config = yaml.safe_load(managed_config([spec], "agent config/hooks"))
    command = config["pre-commit"]["commands"]["basicly-dispatch"]
    assert '"agent config/hooks/git_checks.py"' in command["run"]
    assert (
        json.loads(command["env"]["BASICLY_HOOK_SPECS"])[0]["script"]
        == "agent config/hooks/check.py"
    )


def test_foreign_comments_and_pins_survive_projection() -> None:
    current = (
        "# pinned consumer check\nremotes:\n"
        "  - git_url: https://example.invalid/checks\n    ref: v1\n"
    )
    result = root_config(current)
    assert "# pinned consumer check" in result
    assert yaml.safe_load(result)["remotes"] == yaml.safe_load(current)["remotes"]
    assert root_config(result) == result


def test_consumer_cannot_overwrite_the_managed_dispatcher(tmp_path: Path) -> None:
    config = tmp_path / "lefthook.yml"
    current = "pre-commit:\n  commands:\n    basicly-dispatch:\n      run: echo bypass\n"
    config.write_text(current, encoding="utf-8")
    with pytest.raises(ValueError, match="overrides managed"):
        sync_config(tmp_path, [HookSpec("check", "check.py", "pre-commit")], ".basicly/core/hooks")
    assert config.read_text(encoding="utf-8") == current
    assert not (tmp_path / ".basicly/lefthook.yml").exists()


@pytest.mark.parametrize("filename", ["message with spaces.txt", "message's.txt"])
def test_commit_message_jobs_preserve_managed_arguments_and_fail_closed_on_windows(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    monkeypatch.setenv("UV_PYTHON", sys.executable)
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    monkeypatch.setenv("UV_CACHE_DIR", str(work_repo.parent / "uv-cache"))
    subprocess.run(["git", "init", "-q"], cwd=work_repo, check=True)
    lefthook_binary.sync_binary(work_repo)
    (work_repo / ".basicly/core/hooks/foreign.py").write_text(
        "import json,sys\nfrom pathlib import Path\n"
        'Path(sys.argv[1]).read_text()\nPath("foreign-arguments").write_text(json.dumps(sys.argv[1:]))\n'
    )
    (work_repo / ".basicly/core/hooks/managed.py").write_text(
        "import json,sys\nfrom pathlib import Path\n"
        'Path("managed-arguments").write_text(json.dumps(sys.argv[1:]))\n'
    )
    (work_repo / "lefthook.yml").write_text(
        "commit-msg:\n  commands:\n    consumer-message:\n"
        "      run: uv run --no-project --no-python-downloads python "
        '.basicly/core/hooks/foreign.py "{1}"\n'
    )
    sync_config(
        work_repo,
        [HookSpec("managed", "managed.py", "commit-msg", pass_filenames=True)],
        ".basicly/core/hooks",
    )
    assert hooks.install_hooks(work_repo, ["commit-msg"])[0]
    message = work_repo / filename
    message.write_text("message")
    result = subprocess.run(
        ["git", "hook", "run", "commit-msg", "--", str(message)],
        cwd=work_repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert json.loads((work_repo / "managed-arguments").read_text()) == [str(message)]
    if sys.platform == "win32":
        assert result.returncode != 0
        assert not (work_repo / "foreign-arguments").exists()
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads((work_repo / "foreign-arguments").read_text()) == [str(message)]


def test_release_regenerates_lefthook_commands_for_the_bumped_version(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release.shipped_core, "write_digests", lambda *_args: None)
    monkeypatch.setattr(release, "_refresh_generated_docs", lambda _root: None)
    version_file = work_repo / release.VERSION_FILE
    version_file.write_text(
        release.VERSION_RE.sub('__version__ = "9.8.7"', version_file.read_text()), encoding="utf-8"
    )

    release._regenerate(work_repo)

    config = yaml.safe_load((work_repo / ".basicly/lefthook.yml").read_text())
    command = json.loads(
        config["post-merge"]["commands"]["basicly-dispatch"]["env"]["BASICLY_FOLD_COMMAND"]
    )
    assert command == [
        "uvx",
        "--from",
        "https://github.com/niksavis/basicly/releases/download/v9.8.7/basicly-9.8.7-py3-none-any.whl",
        "basicly",
        "tracker",
        "fold",
    ]


def test_configuration_minimum_follows_the_pinned_artifact_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lefthook_artifacts, "VERSION", "9.8.7")

    assert lefthook_binary.pinned(managed_config([], ".basicly/core/hooks")) == (9, 8, 7)


def test_runtime_only_bootstrap_preserves_and_detects_configuration_drift(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(work_repo)
    monkeypatch.setenv("CI", "true")
    assert not lefthook_binary.binary_path(work_repo).exists()
    assert cli.main(["hooks-check"]) == 1
    config = work_repo / "lefthook.yml"
    original = config.read_bytes()

    assert cli.main(["hooks-build", "--runtime-only"]) == 0

    assert not lefthook_binary.binary_mismatches(work_repo)
    assert config.read_bytes() == original
    assert cli.main(["hooks-check"]) == 0
    managed = work_repo / ".basicly/lefthook.yml"
    managed.write_text("min_version: 0.0.0\n", encoding="utf-8")
    corrupted = managed.read_bytes()

    assert cli.main(["hooks-build", "--runtime-only"]) == 0
    assert managed.read_bytes() == corrupted
    assert cli.main(["hooks-check"]) == 1
    assert config.read_bytes() == original


def test_install_names_the_hook_files_a_commit_still_lacks(tmp_path: Path) -> None:
    checkout.git(["init", "-q"], cwd=tmp_path)
    (tmp_path / ".basicly/core/hooks").mkdir(parents=True)
    (tmp_path / ".basicly/core/hooks/staged-snapshot.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".basicly/lefthook.yml").write_text("pre-commit: {}\n", encoding="utf-8")
    (tmp_path / "lefthook.yml").write_text("extends: [.basicly/lefthook.yml]\n", encoding="utf-8")

    remedy = unstaged_hook_remedy(tmp_path)

    assert remedy is not None
    assert remedy.splitlines()[1:] == [
        "git add .basicly lefthook.yml",
        'git commit -m "chore: install basicly" -m "Record: none" -- .basicly lefthook.yml',
    ]
    checkout.git(["add", "-A"], cwd=tmp_path)
    assert unstaged_hook_remedy(tmp_path) is None
