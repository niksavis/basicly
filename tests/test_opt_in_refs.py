from __future__ import annotations

from typing import TYPE_CHECKING

from basicly import opt_in_refs
from basicly.skill_source import SKILLS_SOURCE_DIR
from tests.test_agents import _agent_yaml, _write_agent
from tests.test_skills import _write_skill

if TYPE_CHECKING:
    from pathlib import Path


def _opt_in(repo: Path, slug: str) -> None:
    path = repo / SKILLS_SOURCE_DIR / slug / "skill.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("invocation: model\n", "invocation: model\nopt_in: true\n"), "utf-8"
    )


def _repo(tmp_path: Path) -> Path:
    _write_skill(tmp_path, "hill-climb", "hill-climb", "Climbs a grade in rounds.")
    _opt_in(tmp_path, "hill-climb")
    _write_skill(tmp_path, "swarm", "swarm", "Runs fresh agents on one artifact.")
    _write_agent(tmp_path / ".basicly/core/agents", "auditor")
    _write_agent(
        tmp_path / ".basicly/core/agents", "curator", _agent_yaml("curator", extra="opt_in: true\n")
    )
    return tmp_path


def test_a_shipped_skill_reference_or_agent_that_names_an_opt_in_name_is_refused(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    assert opt_in_refs.violations(repo) == []

    swarm = repo / SKILLS_SOURCE_DIR / "swarm"
    (swarm / "references").mkdir()
    (swarm / "references" / "rounds.md").write_text("Use hill-climb for a grade.\n", "utf-8")
    auditor = repo / ".basicly/core/agents/auditor/agent.yaml"
    auditor.write_text(
        auditor.read_text(encoding="utf-8") + "# hand the plan to `curator`\n", "utf-8"
    )

    problems = opt_in_refs.violations(repo)
    assert len(problems) == 2
    assert any(
        "swarm/references/rounds.md: names 'hill-climb', which is opt-in" in p for p in problems
    )
    assert any("auditor/agent.yaml: names 'curator', which is opt-in" in p for p in problems)


def test_an_opt_in_skill_may_name_another_and_a_longer_word_is_not_a_reference(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    hill = repo / SKILLS_SOURCE_DIR / "hill-climb" / "notes.md"
    hill.write_text("Pairs with `curator`.\n", "utf-8")
    swarm = repo / SKILLS_SOURCE_DIR / "swarm" / "notes.md"
    swarm.write_text("A hill-climbing run and a curator role are plain words.\n", "utf-8")
    assert opt_in_refs.violations(repo) == []


def test_a_malformed_source_is_left_to_the_schema_lint(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    broken = repo / SKILLS_SOURCE_DIR / "broken" / "skill.yaml"
    broken.parent.mkdir()
    broken.write_text("schema_version: 1\nname: broken\n", "utf-8")
    assert opt_in_refs.violations(repo) == []


def test_a_shipped_skill_script_naming_an_opt_in_skill_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    scripts = repo / SKILLS_SOURCE_DIR / "swarm" / "scripts"
    scripts.mkdir()
    (scripts / "run.py").write_text('MESSAGE = "curator hands it to hill-climb"\n', "utf-8")
    problems = opt_in_refs.violations(repo)
    assert len(problems) == 1
    assert "swarm/scripts/run.py: names 'hill-climb', which is opt-in" in problems[0]
