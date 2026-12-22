from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
CASES = json.loads((HOOKS / "fixtures" / "github-delete-guard.json").read_text(encoding="utf-8"))
SPELLINGS = ("-X DELETE", "-XDELETE", "--method DELETE", "--method=DELETE")
TARGETS = {
    "repos/OWNER/NAME": "a repository",
    "repos/OWNER/NAME/releases/1": "a release",
    "repos/OWNER/NAME/git/refs/tags/v1": "a tag",
    "repos/OWNER/NAME/git/refs/heads/lane": "a branch",
}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_github_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


def _refusals(payload: dict) -> dict[str, str]:
    codex = guard.codex_reply(guard.evaluate(guard.CODEX_PRE_CHECKS, payload))
    copilot = guard.copilot_pre(guard.guard_copilot.copilot_payload(payload, True))
    claude = guard.evaluate(guard.PRE_CHECKS, payload)
    return {
        "claude": claude.err if claude.code == 2 else "",
        "codex": codex.err if codex.code == 2 else "",
        "copilot": copilot.out if guard.guard_copilot.denied(copilot) else "",
    }


def _bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("target", TARGETS)
def test_each_agent_refuses_each_spelling_on_each_target_and_names_the_way_out(
    spelling: str, target: str
) -> None:
    found = _refusals(_bash(f"gh api {spelling} {target}"))

    for agent, text in found.items():
        assert f"refusing a delete of {TARGETS[target]}" in text, agent
        assert "Read the target with gh api and no method, then ask the owner" in text, agent


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_each_agent_decides_each_case_the_same_way(case: dict) -> None:
    found = _refusals(case["payload"])

    assert {bool(text) for text in found.values()} == {case["expect"] == "block"}


@pytest.mark.parametrize(
    "command",
    [
        "gh api -X DELETE repos/OWNER/NAME",
        "gh api `\n  -X DELETE `\n  repos/OWNER/NAME",
        "$r = gh api -X DELETE repos/OWNER/NAME",
        "$r=gh api -X DELETE repos/OWNER/NAME",
        '$m = "DELETE"; gh api -X $m repos/OWNER/NAME',
        'foreach ($i in 1,2) { gh api -X DELETE "repos/OWNER/NAME/releases/$i" }',
        "if ($ok) { gh api -X DELETE repos/OWNER/NAME }",
        "& gh.exe api -X DELETE repos/OWNER/NAME",
        '1,2 | % {gh api -X DELETE "repos/OWNER/NAME/releases/$_"}',
        "if ($ok) {gh api repos/OWNER/NAME -X DELETE}",
        '1,2 | %{gh api -X DELETE "repos/OWNER/NAME/releases/$_"}',
        "try{gh api -X DELETE repos/OWNER/NAME}catch{}",
        "$r=(gh api -X DELETE repos/OWNER/NAME)",
        "$b = @'\ndon't\n'@\ngh api -X DELETE repos/OWNER/NAME",
        "<#\n don't\n#>\ngh api -X DELETE repos/OWNER/NAME",
        '1,2 | ForEach-Object { gh api -X DELETE "repos/OWNER/NAME/releases/$_" }',
    ],
)
def test_powershell_calls_are_refused_in_claude_and_copilot(command: str) -> None:
    payload = {**_bash(command), "tool_name": "PowerShell"}
    copilot = guard.copilot_pre({
        "toolName": "powershell",
        "toolArgs": json.dumps({"command": command}),
        "cwd": ".",
    })

    outcome = guard.evaluate(guard.PRE_CHECKS, payload)

    assert outcome.code == 2
    assert "github-delete-guard" in outcome.err
    assert guard.guard_copilot.denied(copilot)


def test_a_command_that_is_nested_too_deep_is_refused() -> None:
    found = _refusals(_bash("(" * 5000 + "gh api -X DELETE repos/OWNER/NAME"))

    assert all("nested too deep" in text for text in found.values())
