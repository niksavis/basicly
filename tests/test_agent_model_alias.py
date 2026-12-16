from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from basicly.agents import (
    ALL_OUTPUT_ROOTS,
    CLAUDE_AGENTS_ROOT,
    AgentDefinition,
    AgentOutputRoot,
    default_agent_roots,
    discover_agents,
    discover_blocks,
    render_agent_md,
)
from basicly.schema import CLAUDE_TIER_ALIASES

REPO = Path(__file__).resolve().parents[1]
TIER_KIT = REPO / ".basicly" / "core" / "kit" / "tier"
MODEL_MAP = Path(".basicly/core/models/model-map.json")
ROOTS = [(path, source) for path, source in default_agent_roots(REPO) if source == "core"]
SHIPPED = discover_agents(ROOTS)
BLOCKS = discover_blocks(ROOTS)
WORKERS = [agent for agent in SHIPPED if not agent.codex_role]
MAIN_SESSIONS = [agent for agent in SHIPPED if agent.codex_role]
OTHER_ROOTS = [root for root in ALL_OUTPUT_ROOTS if root is not CLAUDE_AGENTS_ROOT]


def _tier_hook() -> ModuleType:
    sys.path.insert(0, str(TIER_KIT))
    spec = importlib.util.spec_from_file_location(
        "claude_tier_hook_for_aliases", TIER_KIT / "claude_tier_hook.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _front(agent: AgentDefinition, root: AgentOutputRoot) -> dict:
    return yaml.safe_load(render_agent_md(agent, BLOCKS, root).split("---\n")[1])


def _consumer(tmp_path: Path, agent: AgentDefinition) -> Path:
    model_map = tmp_path / MODEL_MAP
    model_map.parent.mkdir(parents=True)
    model_map.write_text((REPO / MODEL_MAP).read_text(encoding="utf-8"), encoding="utf-8")
    target = CLAUDE_AGENTS_ROOT.target(tmp_path, agent.slug)
    target.parent.mkdir(parents=True)
    target.write_text(render_agent_md(agent, BLOCKS, CLAUDE_AGENTS_ROOT), encoding="utf-8")
    return tmp_path


def test_the_engine_and_the_kit_name_the_same_alias_for_each_tier() -> None:
    assert _tier_hook().tier_resolver.HOST_MODEL_ALIASES["claude"] == CLAUDE_TIER_ALIASES


@pytest.mark.parametrize("agent", WORKERS, ids=lambda agent: agent.slug)
def test_a_first_call_of_a_shipped_agent_without_a_model_is_not_refused(
    tmp_path: Path, agent: AgentDefinition
) -> None:
    payload = {
        "tool_name": "Agent",
        "tool_input": {"subagent_type": agent.slug, "prompt": "x"},
        "cwd": str(_consumer(tmp_path, agent)),
    }

    assert _tier_hook().rewrite(payload) is None
    assert _front(agent, CLAUDE_AGENTS_ROOT)["model"] == CLAUDE_TIER_ALIASES[agent.tier]


@pytest.mark.parametrize("agent", MAIN_SESSIONS, ids=lambda agent: agent.slug)
def test_a_main_session_agent_leaves_the_model_to_the_person(agent: AgentDefinition) -> None:
    assert "model" not in _front(agent, CLAUDE_AGENTS_ROOT)


@pytest.mark.parametrize("root", OTHER_ROOTS, ids=lambda root: root.family)
def test_the_other_hosts_get_no_model_line(root: AgentOutputRoot) -> None:
    assert [agent.slug for agent in SHIPPED if "model" in _front(agent, root)] == []
