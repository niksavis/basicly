from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_orch_delegate import _args, _calls, _session, world

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".basicly" / "core" / "kit" / "orch"))

adapters = importlib.import_module("orch_relay.adapters")
delegate = importlib.import_module("orch_relay.delegate")
log = importlib.import_module("orch_lessons.log")

__all__ = ["world"]


def test_an_approvals_turn_routes_claude_prompts_to_the_orchestrator_tool(
    world: SimpleNamespace,
) -> None:
    given = _args(vendor="claude", record="app-x1", prompt="write", approvals="orchestrator")
    first = delegate.run(given, world.repo, world.base, world.ports)
    again = delegate.run(
        _args(resume=_session(first), prompt="more"), world.repo, world.base, world.ports
    )

    lane = adapters.lane_path(world.repo, "delegate-app-x1-claude")
    for argv in [call["argv"] for call in _calls(world, "claude")]:
        assert argv[argv.index("--permission-mode") + 1] == "default"
        assert argv[argv.index("--permission-prompt-tool") + 1] == "mcp__orch_approvals__approve"
        asked = json.loads(argv[argv.index("--settings") + 1])["permissions"]["ask"]
        assert asked == ["Write", "Edit", "Bash", "NotebookEdit", "WebFetch"]
        server = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["orch_approvals"]
        assert server["args"][server["args"].index("--workdir") + 1] == str(lane)
        assert server["env"]["ORCH_STATE_ROOT"] == str(world.base)
        assert server["args"][server["args"].index("--repo") + 1] == str(world.repo)
    assert "approvals: none asked" in first
    assert "approvals: none asked" in again
    assert world.tracker.comments[0][1].endswith("approvals: none asked")


def test_a_turn_without_approvals_keeps_accept_edits_and_no_prompt_tool(
    world: SimpleNamespace,
) -> None:
    given = _args(vendor="claude", record="app-x1", prompt="hi")
    delegate.run(given, world.repo, world.base, world.ports)

    argv = _calls(world, "claude")[0]["argv"]
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert "--permission-prompt-tool" not in argv
    assert "--mcp-config" not in argv
    assert "--settings" not in argv


@pytest.mark.parametrize(
    ("given", "named"),
    [
        ({"vendor": "claude", "read_only": True}, "without --read-only"),
        ({"vendor": "claude", "billing": "console"}, "--billing console"),
        ({"vendor": "codex"}, "asks_approvals"),
        ({"vendor": "copilot"}, "asks_approvals"),
    ],
)
def test_an_approvals_turn_the_agent_cannot_take_is_refused_before_any_process(
    world: SimpleNamespace, given: dict[str, Any], named: str
) -> None:
    args = _args(record="app-x1", prompt="write", approvals="orchestrator", **given)

    with pytest.raises(log.RefusedError, match=named):
        delegate.run(args, world.repo, world.base, world.ports)
    assert not world.calls.exists()
