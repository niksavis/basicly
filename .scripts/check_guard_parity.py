from __future__ import annotations

import fnmatch
import importlib.util
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD = REPO_ROOT / ".basicly" / "core" / "hooks" / "guard.py"
AGENTS: tuple[str, ...] = ("claude", "codex", "copilot")
BLOCK_EXIT_CODE = 2
RERUN = "uv run python .scripts/check_guard_parity.py"

Case = tuple[str, dict[str, dict | None]]


def load_guard(path: Path = GUARD) -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_parity", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"guard-parity: cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def claude_blocks(guard: ModuleType, payload: dict) -> bool:
    outcome = guard.evaluate(guard.PRE_CHECKS, payload)
    return outcome.code == BLOCK_EXIT_CODE and bool(outcome.err.strip())


def codex_blocks(guard: ModuleType, payload: dict) -> bool:
    code, out, err = guard.codex_reply(guard.evaluate(guard.CODEX_PRE_CHECKS, payload))
    return code == BLOCK_EXIT_CODE and bool(err.strip()) and not out


def copilot_blocks(guard: ModuleType, payload: dict) -> bool:
    return guard.guard_copilot.denied(guard.copilot_pre(payload))


DECIDERS: dict[str, Callable[[ModuleType, dict], bool]] = {
    "claude": claude_blocks,
    "codex": codex_blocks,
    "copilot": copilot_blocks,
}


def shaped(guard: ModuleType, claude: dict | None) -> dict[str, dict | None]:
    if claude is None:
        return {"claude": None, "codex": None, "copilot": None}
    bash = claude.get("tool_name") == "Bash"
    return {
        "claude": claude,
        "codex": {**claude, **guard.CODEX_FIELDS} if bash else None,
        "copilot": guard.guard_copilot.copilot_payload(claude, True),
    }


def bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}


def table_samples() -> Iterator[tuple[str, str]]:
    rules = sys.modules["guard_shell"].RULES
    for store in rules["credential_read"]["stores"]:
        yield "credential_read", f"cat ~/{store}"
    for family in ("force_push", "discard"):
        for command in rules[family]["refused"]:
            yield family, command


def block_cases(guard: ModuleType) -> Iterator[Case]:
    for check in guard.PRE_CHECKS:
        for fixture in guard.load_fixtures(check.check_id):
            if fixture["expect"] == "block":
                yield f"{check.check_id} {fixture['name']!r}", shaped(guard, fixture["payload"])
    for fixture in guard.load_fixtures("codex"):
        if fixture["expect"] == "block":
            payload = fixture["payload"]
            claude = payload if payload.get("tool_name") == "Bash" else None
            found = shaped(guard, claude)
            found["codex"] = {**payload, **guard.CODEX_FIELDS}
            yield f"codex {fixture['check']} {fixture['name']!r}", found
    for fixture in guard.load_fixtures("copilot"):
        if fixture["expect"] == "block":
            found = shaped(guard, guard.guard_copilot.claude_payload(fixture["payload"]))
            found["copilot"] = fixture["payload"]
            yield f"copilot {fixture['check']} {fixture['name']!r}", found
    for family, command in table_samples():
        yield f"guard_rules {family} {command!r}", shaped(guard, bash(command))


def unmatched_samples() -> list[str]:
    rules = sys.modules["guard_shell"].RULES
    findings = []
    for family in ("force_push", "discard"):
        globs = [
            pattern[5:-1] for pattern in rules[family]["claude"] if pattern.startswith("Bash(")
        ]
        findings.extend(
            f"guard-parity: guard_rules {family} {command!r} matches no Claude deny pattern"
            for command in rules[family]["refused"]
            if not any(fnmatch.fnmatchcase(command, glob) for glob in globs)
        )
    return findings


def parity(guard: ModuleType) -> tuple[list[str], dict[str, int], list[str]]:
    findings: list[str] = []
    skipped: list[str] = []
    counts = dict.fromkeys(AGENTS, 0)
    for label, payloads in block_cases(guard):
        ran = {
            agent: DECIDERS[agent](guard, payload)
            for agent, payload in payloads.items()
            if payload is not None
        }
        skipped.extend(f"{label} ({agent})" for agent in AGENTS if agent not in ran)
        for agent in ran:
            counts[agent] += 1
        allowing = sorted(agent for agent, blocked in ran.items() if not blocked)
        if allowing:
            refusing = sorted(agent for agent, blocked in ran.items() if blocked)
            findings.append(
                f"guard-parity: {label}: {', '.join(allowing)} allow what "
                f"{', '.join(refusing) or 'the fixture'} refuses"
            )
    return findings + unmatched_samples(), counts, skipped


def main() -> int:
    os.chdir(REPO_ROOT)
    findings, counts, skipped = parity(load_guard())
    for line in skipped:
        print(f"guard-parity: not applicable, the agent has no such tool: {line}")
    for finding in findings:
        print(finding)
    if findings:
        print(f"guard-parity: make every agent refuse each refusal fixture, then rerun `{RERUN}`")
        return 1
    shown = ", ".join(f"{agent} {n}" for agent, n in counts.items())
    print(f"guard-parity: every refusal is refused by every agent that has its tool ({shown})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
