from __future__ import annotations

import argparse
import json
import re
import subprocess  # nosec B404 - starts this repository's own tracker cli.py
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRACKER = Path(".basicly") / "core" / "kit" / "tracker" / "cli.py"
NUDGE = "Stop hook feedback:"
NUDGE_STEP = "start the reviewer agent"
STAT = re.compile(r"\d+ files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?")
LOG = re.compile(
    r"review-log: run (\w+), lines (\d+), cost_k (\d+), seconds (\d+), "
    r"true medium or higher defects (\d+)"
)
CLASSES = ((50, "up to 50"), (200, "51 to 200"), (500, "201 to 500"))
LARGEST = "over 500"


@dataclass(frozen=True)
class Run:
    name: str
    started: str
    lines: int | None
    cost_k: int
    seconds: int

    def text(self) -> str:
        lines = "unknown" if self.lines is None else self.lines
        return (
            f"review-log: run {self.name}, lines {lines}, cost_k {self.cost_k}, "
            f"seconds {self.seconds}, true medium or higher defects N"
        )


def events(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                yield event


def cost(usage: dict) -> float:
    written = usage.get("cache_creation_input_tokens") or 0
    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return (
        (usage.get("input_tokens") or 0)
        + 1.25 * (written - hour)
        + 2 * hour
        + 0.1 * (usage.get("cache_read_input_tokens") or 0)
        + 5 * (usage.get("output_tokens") or 0)
    )


def changed_lines(message: dict) -> int | None:
    content = message.get("content")
    for item in content if isinstance(content, list) else []:
        if isinstance(item, dict) and item.get("type") == "tool_result":
            found = STAT.search(json.dumps(item.get("content")))
            if found:
                return int(found[1] or 0) + int(found[2] or 0)
    return None


def read_run(path: Path) -> Run:
    usages: dict[str, dict] = {}
    stamps: list[str] = []
    lines: int | None = None
    for event in events(path):
        if event.get("timestamp"):
            stamps.append(str(event["timestamp"]))
        raw = event.get("message")
        message: dict = raw if isinstance(raw, dict) else {}
        if message.get("usage"):
            usages[str(message.get("id"))] = message["usage"]
        if lines is None:
            lines = changed_lines(message)
    if not stamps:
        raise ValueError(f"{path.name} holds no timed event")
    first, last = (datetime.fromisoformat(stamp) for stamp in (min(stamps), max(stamps)))
    return Run(
        path.stem.removeprefix("agent-"),
        min(stamps),
        lines,
        round(sum(cost(usage) for usage in usages.values()) / 1000),
        round((last - first).total_seconds()),
    )


def find_run(projects: Path, name: str) -> Path:
    found = sorted(projects.glob(f"*/*/subagents/**/agent-{name}.jsonl"))
    if not found:
        raise ValueError(f"no reviewer run {name}; give the id from its agent-ID.jsonl file name")
    return found[0]


def first_nudge(session: Path) -> str | None:
    for event in events(session):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if (
            event.get("type") == "user"
            and isinstance(content, str)
            and content.startswith(NUDGE)
            and NUDGE_STEP in content
        ):
            return str(event.get("timestamp"))
    return None


def nudged_runs(projects: Path, root: Path, since: datetime) -> list[Run]:
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(root.resolve()))
    runs = []
    for session in sorted(projects.glob(f"{slug}*/*.jsonl")):
        if session.stat().st_mtime < since.timestamp():
            continue
        metas = [
            meta
            for meta in session.with_suffix("").glob("subagents/**/agent-*.meta.json")
            if json.loads(meta.read_text(encoding="utf-8")).get("agentType") == "reviewer"
        ]
        nudge = first_nudge(session) if metas else None
        if nudge is None:
            continue
        for meta in metas:
            try:
                run = read_run(meta.with_name(meta.name.replace(".meta.json", ".jsonl")))
            except (OSError, ValueError) as error:
                print(f"review_log: skipped {meta.name}: {error}", file=sys.stderr)
                continue
            if run.started > nudge:
                runs.append(run)
    return sorted(runs, key=lambda run: run.started)


def log_rows(listing: dict) -> dict[str, tuple[str, ...]]:
    rows: dict[str, tuple[str, ...]] = {}
    for record in listing["records"]:
        for text in record.get("comments") or []:
            for run, *numbers in LOG.findall(str(text)):
                rows[run] = (str(record["record"]), *numbers)
    return rows


def table(rows: dict[str, tuple[str, ...]]) -> str:
    names = [*(name for _, name in CLASSES), LARGEST]
    counts = dict.fromkeys(names, 0)
    defective = dict.fromkeys(names, 0)
    lines = ["| Record | Run | Lines | Cost k | Seconds | True defects |", "|" + " --- |" * 6]
    for run, (record, size, cost_k, seconds, defects) in sorted(rows.items(), key=lambda r: r[1]):
        name = next((name for limit, name in CLASSES if int(size) <= limit), LARGEST)
        counts[name] += 1
        defective[name] += int(defects) > 0
        lines.append(f"| {record} | {run} | {size} | {cost_k} | {seconds} | {defects} |")
    lines += ["", "| Size class | Reviews | With a true defect |", "|" + " --- |" * 3]
    lines += [f"| {name} | {counts[name]} | {defective[name]} |" for name in names]
    return "\n".join(lines)


def listing(root: Path) -> dict:
    done = subprocess.run(  # nosec B603 - argv is fixed, no shell
        [sys.executable, str(root / TRACKER), "list", str(root / ".basicly" / "ledger")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if done.returncode:
        raise ValueError(f"tracker list failed: {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="review_log.py")
    parser.add_argument("action", choices=("run", "missing", "table"))
    parser.add_argument("name", nargs="?", help="the reviewer run id, for run")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
    options = parser.parse_args(argv)
    if (options.action == "run") != bool(options.name):
        parser.error("run needs one run id; missing and table take none")
    try:
        if options.action == "run":
            print(read_run(find_run(options.projects, options.name)).text())
            return 0
        rows = log_rows(listing(options.root))
        if options.action == "table":
            print(table(rows))
            return 0
        since = datetime.now(UTC) - timedelta(days=options.days)
        runs = nudged_runs(options.projects, options.root, since)
    except ValueError as error:
        print(f"review_log: {error}", file=sys.stderr)
        return 1
    print("\n".join(run.text() for run in runs if run.name not in rows) or "no review lacks a log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
