from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROUND_ONE = [
    "--permission-mode",
    "acceptEdits",
    "--permission-prompts",
    "none",
    "--allowed-tools",
    "Bash",
]
SETTINGS = {"autoMemoryEnabled": False, "permissions": {"allow": ["Bash"], "deny": []}}


def load() -> Any:
    path = Path(__file__).resolve().parents[1] / ".scripts/harness_trial_permissions.py"
    spec = importlib.util.spec_from_file_location("harness_trial_permissions", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("other", "accepted"),
    [
        (["--tools", "Bash,Read", *ROUND_ONE], True),
        (
            ["--allowedTools=Bash", "--permission-prompts=none", "--permission-mode=acceptEdits"],
            True,
        ),
        ([*ROUND_ONE, "--settings", json.dumps({**SETTINGS, "autoMemoryEnabled": True})], True),
        (["--permission-mode", "bypassPermissions", *ROUND_ONE[2:]], False),
        ([*ROUND_ONE[:2], "--permission-prompts", "tool", *ROUND_ONE[4:]], False),
        ([*ROUND_ONE[:2], *ROUND_ONE[4:]], False),
        (ROUND_ONE[:4], False),
        ([*ROUND_ONE, "--dangerously-skip-permissions"], False),
        ([*ROUND_ONE, "--allow-dangerously-skip-permissions"], False),
        ([*ROUND_ONE, "--permission-prompt-tool", "mcp__gate__approve"], False),
        ([*ROUND_ONE, "--disallowed-tools", "Write"], False),
        ([*ROUND_ONE[:5], "Bash,Read"], False),
        ([*ROUND_ONE, "Read"], False),
        (
            [*ROUND_ONE, "--settings", json.dumps({"permissions": {"allow": ["Bash", "Write"]}})],
            False,
        ),
    ],
)
def test_permission_parity_refuses_arms_that_differ_in_any_permission_flag(
    other: list[str], accepted: bool
) -> None:
    module = load()
    base = ["--tools", "Bash", *ROUND_ONE]
    if any(argument.startswith("--settings") for argument in other):
        base = [*base, "--settings", json.dumps(SETTINGS)]
    controls = {"a1": {"arguments": base}, "b": {"arguments": other}}
    if accepted:
        module.require_permission_parity(controls)
    else:
        with pytest.raises(ValueError, match="same permission flags"):
            module.require_permission_parity(controls)


def test_permission_parity_reads_every_value_of_a_tool_list() -> None:
    flags = load().permission_flags(["--allowed-tools", "Bash", "Read", "Bash(git log:*)", "-p"])
    assert flags == [("--allowed-tools", "Bash,Bash(git log:*),Read")]
    later = load().permission_flags(["--allowed-tools", "Bash", "Write"])
    assert flags != later


def test_permission_parity_compares_a_settings_file_by_hash(tmp_path: Path) -> None:
    module = load()
    first, second = tmp_path / "one.json", tmp_path / "two.json"
    first.write_text("{}")
    second.write_text('{"permissions": {"allow": ["Write"]}}')
    controls = {"a": {"arguments": ["--settings", str(first)]}}
    module.require_permission_parity({**controls, "b": {"arguments": ["--settings", str(first)]}})
    with pytest.raises(ValueError, match="same permission flags"):
        module.require_permission_parity({
            **controls,
            "b": {"arguments": ["--settings", str(second)]},
        })
