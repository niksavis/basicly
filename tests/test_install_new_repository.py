from __future__ import annotations

import glob
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from tests.markdownlint_runtime_fixture import copy_locked_markdownlint_runtime
from tests.test_cli import REPO_ROOT, run_basicly_consumer


def _environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> str:
    done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def _share_vault(root: Path, repo: Path, env: dict[str, str]) -> None:
    vault = root / "vault.git"
    _run(["git", "init", "-q", "--bare", str(vault)], root, env=env)
    kit = REPO_ROOT / ".basicly/core/kit/tracker/cli.py"
    _run(
        [sys.executable, str(kit), "vault-init", "--vault", vault.as_posix(), "--yes"],
        root,
        env=env,
    )
    (repo / ".basicly-tracker.toml").write_text(
        f'vault = "{vault.as_posix()}"\nprefix = "steer"\n', encoding="utf-8"
    )


@pytest.mark.parametrize("case", ["empty", "vault", "node"])
def test_a_new_repository_installs_and_passes_the_printed_first_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    env = _environment()
    repo = tmp_path / "repo"
    _run(["git", "init", "-q", str(repo)], tmp_path, env=env)
    _run(["git", "config", "user.name", "New User"], repo, env=env)
    _run(["git", "config", "user.email", "new@example.invalid"], repo, env=env)
    private = repo / ".claude/settings.local.json"
    private.parent.mkdir()
    private.write_text("{}\n", encoding="utf-8")
    (repo / "draft.txt").write_text("mine\n", encoding="utf-8")
    _run(["git", "add", "draft.txt"], repo, env=env)
    if case == "vault":
        _share_vault(tmp_path, repo, env=env)
    if case == "node":
        copy_locked_markdownlint_runtime(repo)
        (repo / "package.json").write_text("{}\n", encoding="utf-8")

    installed = run_basicly_consumer(repo, "install")

    assert installed.returncode == 0, installed.stdout + installed.stderr
    assert ("markdownlint: off" in installed.stdout) is (case != "node")
    add, commit = installed.stdout.splitlines()[-2:]
    _run(shlex.split(add), repo, env=env)
    _run(shlex.split(commit), repo, env=env)
    ignores = json.loads((repo / ".markdownlint-cli2.jsonc").read_text("utf-8"))["ignores"]
    patterns = [glob.translate(one, recursive=True, include_hidden=True) for one in ignores]
    generated = _run(["git", "ls-files", "*.md"], repo, env=env).splitlines()
    assert len(generated) > 100
    assert [one for one in generated if not any(re.match(p, one) for p in patterns)] == []
    left = _run(["git", "status", "--porcelain", "-uall"], repo, env=env).splitlines()
    left = [line for line in left if "node_modules/" not in line and "package" not in line]
    assert left == ["A  draft.txt", "?? .claude/settings.local.json"]
    if case != "node":
        return
    for own in ("OWN.md", ".claude/skills/own/SKILL.md"):
        (repo / own).parent.mkdir(exist_ok=True)
        (repo / own).write_text("# Own\n\nBad trailing spaces.   \n", encoding="utf-8")
        _run(["git", "add", own], repo, env=env)
    own_commit = ["git", "commit", "-m", "docs: add own notes"]
    refused = subprocess.run(
        own_commit, cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    assert refused.returncode != 0
    reported = refused.stdout + refused.stderr
    assert re.search(r"(?m)^OWN\.md:.*MD009", reported)
    assert re.search(r"(?m)^\.claude/skills/own/SKILL\.md:.*MD009", reported)
    owned = '{"ignores": ["vendor/**"]}\n'
    (repo / ".markdownlint-cli2.jsonc").write_text(owned, encoding="utf-8")
    assert run_basicly_consumer(repo, "install").returncode == 0
    assert (repo / ".markdownlint-cli2.jsonc").read_text("utf-8") == owned


def test_an_interrupted_first_install_completes_on_the_next_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    repo = tmp_path / "repo"
    _run(["git", "init", "-q", str(repo)], tmp_path, env=_environment())
    own = repo / ".claude/agents/reviewer.md"
    own.parent.mkdir(parents=True)
    own.write_text("# My reviewer\n", encoding="utf-8")
    assert run_basicly_consumer(repo, "install").returncode == 1
    first = json.loads((repo / ".markdownlint-cli2.jsonc").read_text("utf-8"))["ignores"]
    own.rename(own.with_name("mine.md"))

    done = run_basicly_consumer(repo, "install")

    assert done.returncode == 0, done.stdout + done.stderr
    later = json.loads((repo / ".markdownlint-cli2.jsonc").read_text("utf-8"))["ignores"]
    assert ".claude/skills/cli-tools/**" in set(later) - set(first)
    assert ".claude/agents/mine.md" not in later
    settings = repo / "basicly.toml"
    settings.write_text(
        settings.read_text("utf-8") + "\n[orchestration]\nenabled = true\n", "utf-8"
    )
    assert run_basicly_consumer(repo, "agents-build").returncode == 0
    assert (repo / ".claude/agents/orchestrator.md").is_file()
    assert "does not ignore" not in run_basicly_consumer(repo, "check").stdout


def test_install_and_check_name_the_ignores_that_an_own_markdownlint_config_lacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    repo = tmp_path / "repo"
    _run(["git", "init", "-q", str(repo)], tmp_path, env=_environment())
    copy_locked_markdownlint_runtime(repo)
    (repo / "package.json").write_text("{}\n", encoding="utf-8")
    config = repo / ".markdownlint-cli2.jsonc"
    owned = '{"globs": ["README.md", "AGENTS.md"]}\n'
    config.write_text(owned, encoding="utf-8")

    def named(command: str) -> list[str]:
        done = run_basicly_consumer(repo, command)
        assert done.returncode == 0, done.stdout + done.stderr
        return re.findall(r'(?m)^  "(.+)",$', done.stdout)

    def configured(settings: dict[str, object]) -> list[str]:
        config.write_text(json.dumps(settings), encoding="utf-8")
        return named("check")

    installed = named("install")

    assert {".basicly/core/**", ".claude/skills/cli-tools/**", "AGENTS.md"} <= set(installed)
    assert config.read_text(encoding="utf-8") == owned
    assert named("check") == installed
    assert configured({"ignores": installed[1:]}) == installed[:1]
    broad = [".claude/**", ".agents/**", ".github/", ".basicly/**", "AGENTS.md"]
    assert configured({"ignores": broad}) == []
    assert configured({"config": {"MD013": False}}) == []
    assert configured({"ignores": [*installed, "node_modules/**"]}) == []
    _run(
        ["node", "node_modules/markdownlint-cli2/markdownlint-cli2-bin.mjs", "**/*.md"],
        repo,
        env=_environment(),
    )
    config.unlink()
    package = repo / "package.json"
    package.write_text(json.dumps({"markdownlint-cli2": {"ignores": installed[1:]}}), "utf-8")
    assert named("check") == installed[:1]
