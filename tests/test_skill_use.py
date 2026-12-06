from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parent.parent / ".scripts" / "skill_use.py"
NOW = datetime.now(UTC)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("skill_use", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["skill_use"] = module
    spec.loader.exec_module(module)
    return module


use = _load()


def _log(path: Path, events: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


def _tool(name: str, given: dict, uuid: str) -> dict:
    content = [{"type": "tool_use", "name": name, "input": given}]
    return {"uuid": uuid, "timestamp": NOW.isoformat(), "message": {"content": content}}


def test_claude_counts_skill_calls_repl_calls_commands_and_agents_once(tmp_path: Path) -> None:
    events = [
        _tool("Skill", {"skill": "council"}, "a"),
        _tool("REPL", {"code": "await tools.Skill({skill: 'python'})"}, "b"),
        _tool("REPL", {"code": "tools.Agent({prompt: 'x', subagent_type: 'reviewer'})"}, "c"),
        _tool("Agent", {"subagent_type": "researcher"}, "d"),
        {
            "uuid": "e",
            "type": "user",
            "message": {"content": "<command-name>/swarm</command-name>"},
        },
    ]
    _log(tmp_path / "p" / "one.jsonl", events)
    _log(tmp_path / "p" / "resumed.jsonl", events[:2])

    tally = use.claude(tmp_path, NOW - timedelta(days=1))

    assert tally.skills == {"council": 1, "python": 1, "swarm": 1}
    assert tally.agents == {"reviewer": 1, "researcher": 1}


def test_claude_skips_events_before_the_window(tmp_path: Path) -> None:
    old = _tool("Skill", {"skill": "council"}, "a")
    old["timestamp"] = (NOW - timedelta(days=40)).isoformat()
    _log(tmp_path / "p" / "one.jsonl", [old])

    assert not use.claude(tmp_path, NOW - timedelta(days=28)).skills


def test_codex_counts_each_skill_file_a_call_reads_and_each_spawned_agent(tmp_path: Path) -> None:
    read = (
        "cat .agents/skills/python/SKILL.md .agents/skills/wsl/SKILL.md .agents/skills/wsl/SKILL.md"
    )
    events = [
        {
            "timestamp": NOW.isoformat(),
            "payload": {"type": "custom_tool_call", "name": "exec", "input": read},
        },
        {
            "timestamp": NOW.isoformat(),
            "payload": {"type": "function_call", "name": "spawn_agent", "arguments": "{}"},
        },
        {
            "timestamp": NOW.isoformat(),
            "payload": {"type": "message", "content": "skills/council/SKILL.md"},
        },
    ]
    _log(tmp_path / "2026" / "s.jsonl", events)

    tally = use.codex(tmp_path, NOW - timedelta(days=1))

    assert tally.skills == {"python": 1, "wsl": 1}
    assert tally.agents == {"default": 1}


def test_report_names_only_catalog_entries_and_folds_the_rest_into_other(tmp_path: Path) -> None:
    core = tmp_path / ".basicly" / "core"
    (core / "skills" / "council").mkdir(parents=True)
    (core / "skills" / "council" / "skill.yaml").write_text("name: council\n", encoding="utf-8")
    (core / "agents").mkdir()
    (core / "agents" / "reviewer.yaml").write_text("name: reviewer\n", encoding="utf-8")
    tally = use.Tally()
    tally.skills.update({"council": 2, "private-skill": 3})
    tally.agents.update({"general-purpose": 4})

    text = use.report(tmp_path, {"Claude": tally}, 28, "2026-12-06")

    assert "| council | 2 |" in text
    assert "| other | 3 |" in text
    assert "| reviewer | 0 |" in text
    assert "| other | 4 |" in text
    assert "private-skill" not in text
    assert "general-purpose" not in text
