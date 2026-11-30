from __future__ import annotations

import itertools
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from . import checkout, merge, release, run_record

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping, Sequence

UNKNOWN = "unknown"
_TOKEN_KEYS = ("cache_read_tokens", "cache_write_tokens", "output_tokens")


def _span(repo_root: Path, tag: str) -> tuple[str, datetime, datetime, tuple[str, ...]]:
    def git(*args: str) -> str:
        return checkout.git(list(args), cwd=repo_root).stdout.strip()

    def when(ref: str) -> datetime:
        return datetime.fromisoformat(git("log", "-1", "--format=%cI", ref)).astimezone(UTC)

    previous = git("describe", "--tags", "--abbrev=0", f"{tag}^")
    messages = git("log", "--format=%B", f"{previous}..{tag}")
    pattern = release.id_pattern(merge.known_bead_ids(repo_root) or ())
    records = tuple(sorted(release.cited_records(messages, pattern)))
    return previous, when(previous), when(tag), records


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
        lines.append(f"  stages: {named}; {_stage_note(stages)}")
        lines.append(f"  queue wait: {_queue_wait(entry)}")
    return lines + _repair_lines(landings)


def _stage_note(stages: object) -> str:
    names = {span[0] for span in stages if span} if isinstance(stages, list) else set()
    if "verify" in names:
        return "verify is the verification and merge the publication"
    return "the merge stage includes the CI wait"


def _queue_wait(entry: Mapping[str, object]) -> str:
    waited = entry.get("queue_wait_s")
    return f"{float(waited):.1f}s" if isinstance(waited, int | float) else UNKNOWN


def _repair_lines(landings: Sequence[Mapping[str, object]]) -> list[str]:
    ordered = sorted(landings, key=lambda entry: str(entry.get("recorded_at")))
    lines = []
    for failed, after in itertools.pairwise(ordered):
        if failed.get("status") == "merged":
            continue
        start = _started(after)
        next_start = start.isoformat(timespec="seconds") if start else UNKNOWN
        lines.append(
            f"  repair: landing {failed.get('status')} at {failed.get('recorded_at')}, "
            f"next landing started {next_start}"
        )
        lines += _rerun_lines(failed, after)
    return lines


def _rerun_lines(failed: Mapping[str, object], after: Mapping[str, object]) -> list[str]:
    reasons = after.get("check_reasons")
    if isinstance(reasons, dict) and reasons:
        return [f"  rerun: {name}: {why}" for name, why in sorted(reasons.items())]
    detail = failed.get("detail")
    if isinstance(detail, str) and detail:
        return [f"  rerun: after landing {failed.get('status')}: {detail}"]
    return [f"  rerun: reason {UNKNOWN}"]


def _token_line(runs: Sequence[Mapping[str, object]]) -> str:
    if not runs:
        return f"  tokens: {UNKNOWN} (no dispatch record; an interactive session writes none)"
    totals = dict.fromkeys(("input_tokens", *_TOKEN_KEYS), 0)
    for entry in runs:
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


def _implementation_line(runs: Sequence[Mapping[str, object]]) -> str:
    spent = [entry.get("duration_s") for entry in runs]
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


def _in_span(entry: Mapping[str, object], since: datetime, until: datetime) -> bool:
    try:
        recorded = datetime.fromisoformat(str(entry.get("recorded_at")))
    except ValueError:
        return False
    return since < recorded <= until


def report(repo_root: Path, tag: str) -> list[str]:
    previous, since, until, records = _span(repo_root, tag)
    loaded = _load(repo_root / merge.LANDING_TIMINGS_FILE)
    landings = {
        record: [entry for entry in entries if _in_span(entry, since, until)]
        for record, entries in loaded.items()
        if isinstance(entries, list)
    }
    runs_by_record = run_record.load_run_records(repo_root) or {}
    lines = [f"release {tag}: {len(records)} record(s) since {previous}"]
    starts = [
        start
        for record in records
        for entry in landings.get(record, [])
        if (start := _started(entry)) is not None
    ]
    lane_s = sum(
        float(str(entry.get("total_s") or 0))
        for record in records
        for entry in landings.get(record, [])
        if "stages" in entry
    )
    if starts:
        lines.append(
            f"window: {min(starts).isoformat(timespec='seconds')} to {until.isoformat()}; "
            f"landing time of all lanes {_seconds(lane_s)}, shown beside the window and "
            f"not summed into it"
        )
    else:
        lines.append(f"window: {UNKNOWN} (no landing recorded for these records)")
    for record in records:
        recorded = runs_by_record.get(record, [])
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
    for line in report(root, args.tag):
        print(line)
    return 0
