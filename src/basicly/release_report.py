from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from . import checkout, merge, release, run_record

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping, Sequence

UNKNOWN = "unknown"
_TOKEN_KEYS = ("cache_read_tokens", "cache_write_tokens", "output_tokens")


@dataclass(frozen=True)
class Span:
    tag: str
    previous: str
    tagged_at: datetime
    since: datetime
    records: tuple[str, ...]


def span_of(repo_root: Path, tag: str) -> Span:
    def git(*args: str) -> str:
        return checkout.git(list(args), cwd=repo_root).stdout.strip()

    previous = git("describe", "--tags", "--abbrev=0", f"{tag}^")
    messages = git("log", "--format=%B", f"{previous}..{tag}")
    pattern = release.id_pattern(merge.known_bead_ids(repo_root) or ())
    records = tuple(sorted(release.cited_records(messages, pattern)))

    def when(ref: str) -> datetime:
        return datetime.fromisoformat(git("log", "-1", "--format=%cI", ref)).astimezone(UTC)

    return Span(tag, previous, when(tag), when(previous), records)


def _load(path: Path) -> dict[str, list[dict]]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except OSError, ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _seconds(value: float) -> str:
    minutes, seconds = divmod(round(value), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m" if hours else f"{minutes}m{seconds:02d}s"


def _landing_lines(entries: Sequence[Mapping[str, object]]) -> list[str]:
    landings = [entry for entry in entries if "stages" in entry]
    if not landings:
        return [f"  landings: {UNKNOWN}"]
    merged = [entry for entry in landings if entry.get("status") == "merged"]
    lines = [f"  landings: {len(merged)} merged, {len(landings) - len(merged)} not merged"]
    for entry in merged:
        stages = entry.get("stages")
        named = (
            ", ".join(
                f"{name} {float(seconds):.1f}s" for name, seconds in stages if isinstance(name, str)
            )
            if isinstance(stages, list)
            else UNKNOWN
        )
        lines.append(f"  stages: {named}; the merge stage includes the CI wait")
    return lines


def _token_line(dispatches: Sequence[Mapping[str, object]]) -> str:
    if not dispatches:
        return f"  tokens: {UNKNOWN} (no dispatch record; an interactive session writes none)"
    totals = dict.fromkeys(("input_tokens", *_TOKEN_KEYS), 0)
    for entry in dispatches:
        for key in totals:
            value = entry.get(key)
            if not isinstance(value, int):
                return f"  tokens: {UNKNOWN} (a dispatch record lacks {key})"
            totals[key] += value
    uncached = totals["input_tokens"] - totals["cache_read_tokens"] - totals["cache_write_tokens"]
    shown = str(uncached) if uncached >= 0 else UNKNOWN
    return (
        f"  tokens: uncached input {shown}, cached read {totals['cache_read_tokens']}, "
        f"cached write {totals['cache_write_tokens']}, output {totals['output_tokens']} "
        f"(token counts, not cost)"
    )


def _implementation_line(dispatches: Sequence[Mapping[str, object]]) -> str:
    spent = [entry.get("duration_s") for entry in dispatches]
    if not spent or not all(isinstance(value, int | float) for value in spent):
        return f"  implementation: {UNKNOWN}"
    total = sum(float(value) for value in spent if isinstance(value, int | float))
    return f"  implementation: {len(spent)} dispatch(es), {_seconds(total)} agent time"


def _started(entry: Mapping[str, object]) -> datetime | None:
    try:
        ended = datetime.fromisoformat(str(entry.get("recorded_at")))
        return ended - timedelta(seconds=float(str(entry.get("total_s"))))
    except ValueError:
        return None


def _in_span(entry: Mapping[str, object], span: Span) -> bool:
    try:
        recorded = datetime.fromisoformat(str(entry.get("recorded_at")))
    except ValueError:
        return False
    return span.since < recorded <= span.tagged_at


def report(repo_root: Path, span: Span) -> list[str]:
    loaded = _load(repo_root / merge.LANDING_TIMINGS_FILE)
    landings = {
        record: [entry for entry in entries if _in_span(entry, span)]
        for record, entries in loaded.items()
        if isinstance(entries, list)
    }
    dispatches = run_record.load_run_records(repo_root) or {}
    lines = [f"release {span.tag}: {len(span.records)} record(s) since {span.previous}"]
    starts = [
        start
        for record in span.records
        for entry in landings.get(record, [])
        if (start := _started(entry)) is not None
    ]
    lane_s = sum(
        float(str(entry.get("total_s") or 0))
        for record in span.records
        for entry in landings.get(record, [])
        if "stages" in entry
    )
    if starts:
        window = span.tagged_at - min(starts)
        first, tagged = min(starts).isoformat(timespec="seconds"), span.tagged_at.isoformat()
        lines.append(
            f"window: {first} to {tagged} "
            f"({_seconds(window.total_seconds())}); landing time of all lanes {_seconds(lane_s)}, "
            f"shown beside the window and not summed into it"
        )
    else:
        lines.append(f"window: {UNKNOWN} (no landing recorded for these records)")
    for record in span.records:
        recorded = dispatches.get(record, [])
        lines += [
            f"record {record}",
            *_landing_lines(landings.get(record, [])),
            _implementation_line(recorded),
            _token_line(recorded),
        ]
    return lines


def cmd_release(args: argparse.Namespace) -> int:
    root = Path(checkout.git(["rev-parse", "--show-toplevel"], cwd=Path.cwd()).stdout.strip())
    found = checkout.git(
        ["rev-parse", "--verify", "-q", f"{args.tag}^{{commit}}"], cwd=root, check=False
    )
    if found.returncode != 0:
        print(
            f"usage release: no tag {args.tag!r} here; name a release tag, for example "
            f"basicly usage release v0.57.0",
            file=sys.stderr,
        )
        return 1
    for line in report(root, span_of(root, args.tag)):
        print(line)
    return 0
