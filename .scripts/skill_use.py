from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

SKILL_CALL = re.compile(r"Skill\(\s*\{\s*[\"']?skill[\"']?\s*:\s*[\"']([\w:.-]+)")
AGENT_TYPE = re.compile(r"[\"']?(?:subagent_type|agent_type)[\"']?\s*:\s*[\"']([\w:.-]+)")
SKILL_FILE = re.compile(r"skills/([\w.-]+)/SKILL\.md")
COMMAND = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")
OTHER = "other"


class Tally:
    def __init__(self) -> None:
        self.skills: Counter[str] = Counter()
        self.agents: Counter[str] = Counter()
        self.files = 0


def catalog(root: Path) -> tuple[list[str], list[str]]:
    core = root / ".basicly" / "core"
    skills = sorted(path.parent.name for path in core.glob("skills/*/skill.yaml"))
    agents = sorted(
        path.name.split(".")[0]
        for path in (core / "agents").iterdir()
        if path.name.split(".")[0] != "blocks"
    )
    return skills, sorted(set(agents))


def events(folder: Path, since: datetime, tally: Tally) -> Iterator[dict]:
    floor = since.timestamp()
    seen: set[str] = set()
    for path in sorted(folder.rglob("*.jsonl")):
        if path.stat().st_mtime < floor:
            continue
        tally.files += 1
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict):
                    continue
                key = str(event.get("uuid") or "")
                if key and key in seen:
                    continue
                seen.add(key)
                stamp = str(event.get("timestamp", ""))
                if not stamp or stamp >= since.isoformat()[:19]:
                    yield event


def claude(folder: Path, since: datetime) -> Tally:
    tally = Tally()
    for event in events(folder, since, tally):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str) and event.get("type") == "user":
            tally.skills.update(COMMAND.findall(content))
        for item in content if isinstance(content, list) else []:
            if not isinstance(item, dict) or item.get("type") != "tool_use":
                continue
            raw = item.get("input")
            given: dict = raw if isinstance(raw, dict) else {}
            if item.get("name") == "Skill":
                tally.skills[str(given.get("skill", ""))] += 1
            elif item.get("name") in {"Agent", "Task"}:
                tally.agents[str(given.get("subagent_type") or "general-purpose")] += 1
            elif item.get("name") == "REPL":
                code = str(given.get("code", ""))
                tally.skills.update(SKILL_CALL.findall(code))
                if "Agent(" in code:
                    tally.agents.update(AGENT_TYPE.findall(code))
    return tally


def codex(folder: Path, since: datetime) -> Tally:
    tally = Tally()
    for event in events(folder, since, tally):
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue
        if payload.get("type") not in {"function_call", "custom_tool_call"}:
            continue
        given = str(payload.get("arguments") or payload.get("input") or "")
        tally.skills.update(set(SKILL_FILE.findall(given)))
        if payload.get("name") == "spawn_agent":
            tally.agents.update(AGENT_TYPE.findall(given) or ["default"])
    return tally


def rows(names: list[str], hosts: dict[str, Counter[str]]) -> list[str]:
    known = set(names)
    lines = [
        f"| {name} | " + " | ".join(str(count[name]) for count in hosts.values()) + " |"
        for name in names
    ]
    other = [sum(n for key, n in count.items() if key not in known) for count in hosts.values()]
    return [*lines, f"| {OTHER} | " + " | ".join(str(n) for n in other) + " |"]


def report(root: Path, tallies: dict[str, Tally], days: int, today: str) -> str:
    skills, agents = catalog(root)
    head = "| Name | " + " | ".join(tallies) + " |\n|" + " --- |" * (len(tallies) + 1)
    files = ", ".join(f"{host} {tally.files}" for host, tally in tallies.items())
    return "\n".join([
        f"Window: the {days} days before {today}. Session files read: {files}.",
        "",
        "### Skills",
        "",
        head,
        *rows(skills, {host: tally.skills for host, tally in tallies.items()}),
        "",
        "### Agents",
        "",
        head,
        *rows(agents, {host: tally.agents for host, tally in tallies.items()}),
        "",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill_use.py")
    parser.add_argument("--days", type=int, default=28)
    parser.add_argument("--claude", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--codex", type=Path, default=Path.home() / ".codex" / "sessions")
    options = parser.parse_args(argv)
    now = datetime.now(UTC)
    since = now - timedelta(days=options.days)
    tallies = {"Claude": claude(options.claude, since), "Codex": codex(options.codex, since)}
    sys.stdout.write(report(Path.cwd(), tallies, options.days, now.date().isoformat()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
