from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORCHESTRATION = ROOT / ".basicly" / "core" / "skills" / "orchestration" / "skill.yaml"
RULESET = ROOT / ".basicly" / "core" / "kit" / "orch" / "orch_lessons" / "ruleset.json"
SWARM = ROOT / ".claude" / "skills" / "swarm" / "SKILL.md"
KEEP = (
    "When the agent wrote `DIR/LENS.md` itself and its file ends with a json block, "
    "`collect.py` keeps that file; only `--replace` overwrites it"
)


def _anchors() -> list[str]:
    found = json.loads(RULESET.read_text(encoding="utf-8"))
    rules = found.get("rules", found) if isinstance(found, dict) else found
    return [str(rule.get("anchor", "")) for rule in rules if isinstance(rule, dict)]


def test_orchestration_item_6_names_the_principal_script() -> None:
    text = ORCHESTRATION.read_text(encoding="utf-8")

    assert "verify-first principal script" in text
    assert "verify-first owner script" not in text


def test_the_ruleset_anchor_of_item_6_matches_the_skill_text() -> None:
    text = ORCHESTRATION.read_text(encoding="utf-8")
    anchors = [anchor for anchor in _anchors() if "verify-first" in anchor]

    assert anchors == [
        "A delete of data that git does not hold goes straight to one verify-first principal script"
    ]
    assert anchors[0] in text


def test_swarm_names_the_principal_and_not_the_user() -> None:
    text = SWARM.read_text(encoding="utf-8")
    left = re.findall(r"\bthe user\b", text.replace('"declined by the user"', ""))

    assert left == []
    assert "the principal" in text


def test_swarm_step_4_says_collect_keeps_a_file_the_agent_wrote() -> None:
    assert KEEP in SWARM.read_text(encoding="utf-8")
