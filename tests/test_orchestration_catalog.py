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
    for always_on in ("AGENTS.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md"):
        assert FRAGMENT_TITLE in (tmp_path / always_on).read_text(encoding="utf-8"), always_on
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
