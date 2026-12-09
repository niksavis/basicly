from __future__ import annotations

import re
import subprocess
from pathlib import Path

import yaml

from tests.markdownlint_runtime_fixture import provision_markdownlint_double
from tests.test_install_baseline import _install

FRAGMENT_TITLE = "Orchestrated Session"
SKILL_SOURCE = Path(__file__).parent.parent / ".basicly/core/skills/orchestration/skill.yaml"
SKILL_FILES = (".claude/skills/orchestration/SKILL.md", ".agents/skills/orchestration/SKILL.md")


def test_the_orchestration_catalog_reaches_a_consumer_only_when_enabled(tmp_path: Path) -> None:
    provision_markdownlint_double(tmp_path)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)  # nosec B603 B607

    off = _install(tmp_path)

    assert off.returncode == 0, off.stdout + off.stderr
    assert FRAGMENT_TITLE not in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert not (tmp_path / ".claude/agents/orchestrator.md").exists()
    assert not any((tmp_path / skill).exists() for skill in SKILL_FILES)

    config = tmp_path / "basicly.toml"
    config.write_text(
        config.read_text(encoding="utf-8") + "\n[orchestration]\nenabled = true\n", encoding="utf-8"
    )
    on = _install(tmp_path)

    assert on.returncode == 0, on.stdout + on.stderr
    assert FRAGMENT_TITLE in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert (tmp_path / ".claude/CLAUDE.md").read_text(encoding="utf-8").endswith("@../AGENTS.md\n")
    assert (tmp_path / ".claude/agents/orchestrator.md").is_file()
    assert all((tmp_path / skill).is_file() for skill in SKILL_FILES)


def test_the_orchestration_skill_asks_for_citations_an_inventory_a_model_and_a_cwd_reset() -> None:
    text = yaml.safe_load(SKILL_SOURCE.read_text(encoding="utf-8"))["instructions"]

    assert "cite its file:line" in text
    assert "inventory of the existing code" in text
    assert "reset the working folder" in text
    calls = re.findall(r"Agent\([^)]*\)", text)
    assert calls, "the skill shows no Agent call"
    assert all("model=" in call for call in calls), calls


def _section(title: str) -> str:
    text = yaml.safe_load(SKILL_SOURCE.read_text(encoding="utf-8"))["instructions"]
    found = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return found.group(1) if found else ""


def test_each_cleanup_step_runs_alone_in_its_own_tool_call() -> None:
    cleanup = _section("Cleanup after a merge")

    assert "Run each cleanup step alone in its own tool call" in cleanup
    for step in ("tracker close", "local branch delete", "basicly worktree cleanup LANE"):
        assert step in cleanup
    assert "Never put two cleanup steps in one call or one script" in cleanup


def test_a_gone_remote_branch_is_reported_and_not_deleted() -> None:
    cleanup = _section("Cleanup after a merge")

    assert "`git ls-remote --heads origin BRANCH` alone" in cleanup
    assert "report it as gone and run no delete" in cleanup


def test_an_existing_remote_branch_and_a_refused_step_go_to_the_principal() -> None:
    cleanup = _section("Cleanup after a merge")

    assert "List it for the principal" in cleanup
    assert "A refused step goes to the principal" in cleanup


def test_the_start_prompt_names_the_cleanup_steps() -> None:
    assert "the cleanup steps after a merge" in _section("Sessions")
