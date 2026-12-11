from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from . import gh_cli

WORKFLOW = Path(".github") / "workflows" / "compatibility.yml"
SOURCES = (("compatibility.yml", ("schedule", "workflow_dispatch")), ("release.yml", ("push",)))
LIMIT = "10"
NOT_CHECKED = "macOS was not checked for this release"
NOT_DECLARED = "macOS not declared"

Query = Callable[[list[str]], str | None]
Older = Callable[[str], bool]


def _undeclared(repo_root: Path) -> str | None:
    path = repo_root / WORKFLOW
    if not path.is_file():
        return ""
    if "macos" in path.read_text(encoding="utf-8").lower():
        return None
    return f"{NOT_DECLARED} in {WORKFLOW.as_posix()}"


def _runs(query: Query) -> list[dict] | None:
    found: list[dict] = []
    for workflow, events in SOURCES:
        fields = "databaseId,event,createdAt,url,headSha"
        listed = query(["run", "list", "--workflow", workflow, "--limit", LIMIT, "--json", fields])
        if listed is None:
            return None
        found.extend(run for run in json.loads(listed or "[]") if run.get("event") in events)
    return sorted(found, key=lambda run: str(run.get("createdAt", "")), reverse=True)


def _macos_jobs(query: Query, run: dict) -> list[dict]:
    viewed = query(["run", "view", str(run["databaseId"]), "--json", "jobs"])
    if viewed is None:
        return []
    jobs = json.loads(viewed or "{}").get("jobs", [])
    mac = [job for job in jobs if "macos" in str(job.get("name", "")).lower()]
    return [job for job in mac if job.get("status") == "completed"]


def _age(sha: str, commit: str, older: Older | None) -> str:
    if not sha or sha == commit:
        return ""
    if older is not None and older(sha):
        return f", older than the release commit {commit[:12]}"
    return f", not the release commit {commit[:12]}"


def note(
    repo_root: Path, commit: str, query: Query | None = None, older: Older | None = None
) -> str | None:
    if (missing := _undeclared(repo_root)) is not None:
        return missing or None
    ask = query or gh_cli.run
    runs = _runs(ask)
    if runs is None:
        return f"{NOT_CHECKED}: gh could not read the macOS compatibility runs"
    for run in runs:
        jobs = _macos_jobs(ask, run)
        if not jobs:
            continue
        sha = str(run.get("headSha", ""))
        red = [job for job in jobs if job.get("conclusion") != "success"]
        if not red:
            if sha == commit:
                return None
            if not sha:
                which = "an unknown commit"
            elif older is not None and older(sha):
                which = f"the older commit {sha[:12]}"
            else:
                which = f"the commit {sha[:12]}"
            return (
                f"macOS passed on {which}, not on the release commit {commit[:12]} "
                f"(<{run.get('url')}>)"
            )
        job = red[0]
        return (
            f"macOS is optional and did not pass: the latest macOS compatibility job ended "
            f"{job.get('conclusion')} in <{run.get('url')}> on commit {sha[:12]}"
            f"{_age(sha, commit, older)}"
        )
    return f"{NOT_CHECKED}: no completed macOS compatibility job in the last {LIMIT} runs"


def with_note(lines: list[str], at: int, text: str) -> list[str]:
    head = lines[:at]
    while head and not head[-1].strip():
        head.pop()
    tail = lines[at:]
    gap = [""] if tail else []
    return [*head, "", "### Platform checks", "", f"- {text}", *gap, *tail]
