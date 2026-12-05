from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

from basicly import __version__
from basicly.loader import load_fragments, load_targets
from basicly.planner import plan_outputs
from basicly.renderers import claude, codex, copilot
from basicly.schema import Fragment

ROOT = Path(__file__).parent.parent
TARGETS = ("AGENTS.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md")
CUSTOMER_LINES = 50
CORE = ROOT / ".basicly/core"
RENDERERS = {"claude": claude, "codex": codex, "copilot": copilot}
ROUTES = {
    "falsify-first": "third-party project",
    "validate-as-consumer": "rendered page",
    "tier-injection": "specialist dispatch",
}
SECTIONS = ["Never", "Ask first", "Done", "Work", "Checks that run", "This repository: basicly"]
NEVER_GATE = "Never skip, weaken or bypass a test, lint, type check or hook to make it pass"
DELETED = "deleted: core-map row "
DISPOSITIONS = {"retained", "deduplicated", "routed", "corrected", "deleted"}


def _core_map_rows() -> set[str]:
    text = (ROOT / "docs/design/core-map.md").read_text(encoding="utf-8")
    return {
        line.split("|")[1].strip()
        for line in text.splitlines()
        if line.startswith("| ") and not line.startswith("|---")
    }


@pytest.mark.parametrize("target", TARGETS)
def test_constraint_groups_precede_commands_and_the_workflow(target: str) -> None:
    text = (ROOT / target).read_text()
    assert re.findall(r"(?m)^# (.+)$", text) == ["Working rules"]
    assert re.findall(r"(?m)^## (.+)$", text) == SECTIONS
    assert text.index(NEVER_GATE) < text.index("## Ask first")
    assert text.index("Commands:\n") > text.index("## This repository: basicly")
    assert text.count(NEVER_GATE) == 1


@pytest.mark.parametrize("target", TARGETS)
def test_specialist_triggers_reach_real_skills_without_host_scope_discovery(target: str) -> None:
    text = (ROOT / target).read_text()
    for skill, trigger in ROUTES.items():
        for root in (".agents/skills", ".claude/skills"):
            path = ROOT / root / skill / "SKILL.md"
            assert trigger in path.read_text(encoding="utf-8").lower(), path
    assert "no prose comments or docstrings in code" in text
    assert (ROOT / ".agents/skills/no-comments/SKILL.md").is_file()
    assert (ROOT / ".agents/skills/test-discipline/SKILL.md").is_file()


@pytest.mark.parametrize("target", TARGETS)
def test_absence_controls_stay_always_on_and_risk_controls_route_to_falsify_first(
    target: str,
) -> None:
    text = (ROOT / target).read_text()
    assert (
        "Before you claim that something is absent, run the same search on a case known to match."
        in text
    )
    skill = (ROOT / ".agents/skills/falsify-first/SKILL.md").read_text()
    assert "high-risk number" in skill
    assert "two paths that share no calculation step" in skill
    assert "name the list that the code reads" in skill
    assert "account for every original file" in skill


def test_prior_instruction_inventory_has_a_destination_for_every_unit() -> None:
    audit = json.loads(
        (ROOT / "docs/design/basicly-a3ab.4-instruction-accounting.json").read_text()
    )
    sources = audit["sources"]
    rows = _core_map_rows()
    assert {"16", "Ownership"} <= rows
    assert len(sources) == 24
    assert len({source["id"] for source in sources}) == len(sources)
    for source in sources:
        assert len(source["before_body_sha256"]) == 64
        assert source["before_unit_count"] == len(source["units"])
        assert [unit["unit"] for unit in source["units"]] == list(
            range(1, source["before_unit_count"] + 1)
        )
        for unit in source["units"]:
            assert unit["disposition"] in DISPOSITIONS
            assert len(unit["sha256"]) == 64 and unit["reason"]
            destination = unit["destination"]
            if unit["disposition"] == "deleted":
                assert destination.startswith(DELETED), destination
                assert destination.removeprefix(DELETED) in rows, destination
            else:
                assert (ROOT / destination.split("#", 1)[0]).is_file(), destination


def test_custom_untagged_catalog_keeps_flat_layout() -> None:
    env = Environment(loader=FileSystemLoader(ROOT / ".basicly/core/templates"))
    fragment = Fragment(
        id="custom",
        description="Custom rule",
        category="design",
        applies_to=["all"],
        title="Custom",
        body="- rule",
    )
    text = env.get_template("codex/agents_md.j2").render(header="header\n", fragments=[fragment])
    assert "## Custom\n" in text
    assert "## Always do" not in text


def test_decision_grader_rejects_missing_answers_and_wrong_actions() -> None:
    path = ROOT / ".scripts/eval_baseline_decisions.py"
    spec = importlib.util.spec_from_file_location("baseline_decisions", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases = json.loads((ROOT / "tests/fixtures/baseline-decisions.json").read_text())
    right = {case["id"]: case["expected"] for case in cases}
    assert all(module.grade(cases, json.dumps(right)).values())
    assert all(module.grade(cases, "tool progress\n" + json.dumps(right)).values())
    wrong = dict.fromkeys(right, "Z")
    assert not any(module.grade(cases, json.dumps(wrong)).values())
    with pytest.raises(ValueError, match="exactly the scenario ids"):
        module.grade(cases, "{}")
    with pytest.raises(ValueError):
        module.grade(cases, "not json")


def test_the_shipped_core_leaves_a_consumer_fifty_lines_of_the_vendor_cap() -> None:
    targets = load_targets(CORE / "targets")
    fragments = load_fragments(CORE / "fragments", {target.name for target in targets})
    lines = {
        item.output_name: len(
            RENDERERS[item.target_name].render(item, CORE / "templates", __version__).splitlines()
        )
        for item in plan_outputs(fragments, targets, ROOT)
        if item.output_name in {"claude_wrapper", "agents_baseline", "copilot_baseline"}
    }
    assert len(lines) == 3
    assert all(count <= 200 - CUSTOMER_LINES for count in lines.values()), lines
