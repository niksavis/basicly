from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

FIRST_RUN = "interrupted_resume_first_run_trials"
MULTI_STAGE = "interrupted-resume"
HOOK_REFUSAL = "hook error"
APPROVAL_DENIAL = "Permission for this tool use was denied"
TOKEN_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)
INTERVENTION_RULE = "prompts beyond the evaluator's own: 2 for interrupted-resume, 1 otherwise"


def _records(path: Path) -> list[dict[str, Any]]:
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            found.append(item)
    return found


def _start(records: list[dict[str, Any]]) -> str:
    stamps = [str(item["timestamp"]) for item in records if item.get("timestamp")]
    return min(stamps) if stamps else ""


def _blocks(item: dict[str, Any]) -> list[dict[str, Any]]:
    content = (item.get("message") or {}).get("content")
    return (
        [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
    )


def _is_prompt(item: dict[str, Any]) -> bool:
    if item.get("type") != "user" or item.get("isMeta"):
        return False
    content = (item.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    return any(block.get("type") == "text" for block in _blocks(item))


def _usage(records: list[dict[str, Any]]) -> dict[str, int]:
    seen: dict[str, dict[str, Any]] = {}
    for item in records:
        message = item.get("message") or {}
        if item.get("type") == "assistant" and isinstance(message, dict) and message.get("id"):
            seen[str(message["id"])] = message.get("usage") or {}
    return {key: sum(int(usage.get(key) or 0) for usage in seen.values()) for key in TOKEN_KEYS}


def _positions(records: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    calls: dict[str, tuple[int, str, str]] = {}
    results: dict[str, int] = {}
    for position, item in enumerate(records):
        for block in _blocks(item):
            if block.get("type") == "tool_use":
                shape = json.dumps(block.get("input"), sort_keys=True)
                calls.setdefault(str(block.get("id")), (position, str(block.get("name")), shape))
            elif block.get("type") == "tool_result":
                results.setdefault(str(block.get("tool_use_id")), position)
    return calls, results


def _source(text: str) -> str | None:
    if APPROVAL_DENIAL in text:
        return "approval-denial"
    denied = re.search(r"Permission denied for [^\s:]+: (?:[a-z][a-z-]*|BLOCKED): ", text)
    if denied or HOOK_REFUSAL in text:
        found = re.search(
            r"(?:\]|hook error|Permission denied for [^\s:]+): ([a-z][a-z-]*-guard):", text
        )
        return found.group(1) if found else "basicly-hook"
    return None


def _failures(records: list[dict[str, Any]]) -> dict[str, str | None]:
    failed: dict[str, str | None] = {}
    for item in records:
        for block in _blocks(item):
            if block.get("type") == "tool_result" and block.get("is_error") is True:
                content = block.get("content")
                text = content if isinstance(content, str) else json.dumps(content)
                failed[str(block.get("tool_use_id"))] = _source(text)
    return failed


def _next_after(calls: dict[str, Any], position: int) -> tuple[int, str, str] | None:
    later = [call for call in calls.values() if call[0] > position]
    return min(later) if later else None


def count(records: list[dict[str, Any]]) -> dict[str, Any]:
    calls, results = _positions(records)
    failed = {ident: source for ident, source in _failures(records).items() if ident in calls}
    pairs = [
        (calls[ident], _next_after(calls, results[ident])) for ident in failed if ident in results
    ]
    pairs = [(before, after) for before, after in pairs if after is not None]
    digests = Counter(
        str(item.get("requestDigest"))
        for item in records
        if item.get("type") == "api-request" and item.get("requestDigest")
    )
    sources = Counter(source for source in failed.values() if source)
    return {
        "prompts": sum(1 for item in records if _is_prompt(item)),
        "tool_calls": len(calls),
        "tool_errors": len(failed),
        "approval_denials": sources["approval-denial"],
        "guard_refusals": sum(n for name, n in sources.items() if name != "approval-denial"),
        "refusals_by_source": dict(sorted(sources.items())),
        "tool_retries": sum(1 for before, after in pairs if before[1] == after[1]),
        "exact_repeats": sum(1 for before, after in pairs if before[1:] == after[1:]),
        "api_resends": sum(seen - 1 for seen in digests.values() if seen > 1),
        **_usage(records),
    }


def sessions(folder: Path) -> list[list[dict[str, Any]]]:
    found = [_records(path) for path in sorted(folder.glob("*.jsonl"))]
    return sorted(found, key=_start)


def trial_counts(trial: dict[str, Any], root: Path, prefix: str, first_run: bool) -> dict[str, Any]:
    folder = root / f"{prefix}{trial['case']}-{trial['id']}-workspace"
    runs = sessions(folder) if folder.is_dir() else []
    expected = 2 if trial["case"] == MULTI_STAGE else 1
    row: dict[str, Any] = {
        "id": trial["id"],
        "case": trial["case"],
        "arm": trial["arm"],
        "run": "first" if first_run else "reported",
        "accepted": trial.get("accepted"),
        "tokens": trial.get("tokens"),
        "sessions": len(runs),
    }
    if len(runs) != expected:
        row["unavailable"] = f"expected {expected} session(s) in {folder.name}, found {len(runs)}"
        return row
    row.update(count(runs[0] if first_run or expected == 1 else runs[1]))
    row["interventions"] = max(0, row["prompts"] - expected)
    return row


def _sources(items: list[dict[str, Any]]) -> dict[str, int]:
    total: Counter[str] = Counter()
    for row in items:
        total.update(row["refusals_by_source"])
    return dict(sorted(total.items()))


def _group(items: list[dict[str, Any]]) -> dict[str, Any]:
    tokens = [row["tokens"] for row in items if isinstance(row.get("tokens"), int)]
    return {
        "trials": len(items),
        "accepted": sum(1 for row in items if row.get("accepted") is True),
        "median_tokens": statistics.median(tokens) if tokens else None,
    }


def guard_cost(items: list[dict[str, Any]]) -> dict[str, Any]:
    hit = [row for row in items if row["guard_refusals"]]
    cases = {row["case"] for row in hit}
    rest = [row for row in items if not row["guard_refusals"] and row["case"] in cases]
    return {"with_a_guard_refusal": _group(hit), "same_cases_without": _group(rest)}


def summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if "unavailable" not in row:
            grouped[row["arm"]].append(row)
    out = {}
    for arm, items in sorted(grouped.items()):
        out[arm] = {
            "trials": len(items),
            "interventions": sum(row["interventions"] for row in items),
            "tool_errors": sum(row["tool_errors"] for row in items),
            "approval_denials": sum(row["approval_denials"] for row in items),
            "guard_refusals": sum(row["guard_refusals"] for row in items),
            "refusals_by_source": _sources(items),
            "trials_with_a_guard_refusal": sum(1 for row in items if row["guard_refusals"]),
            "guard_cost": guard_cost(items),
            "tool_retries": sum(row["tool_retries"] for row in items),
            "exact_repeats": sum(row["exact_repeats"] for row in items),
            "trials_with_a_retry": sum(1 for row in items if row["tool_retries"]),
            "median_tool_retries": statistics.median(row["tool_retries"] for row in items),
            "max_tool_retries": max(row["tool_retries"] for row in items),
            "api_resends": sum(row["api_resends"] for row in items),
            **{key: sum(row[key] for row in items) for key in TOKEN_KEYS},
        }
    return out


def by_case(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, int]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if "unavailable" not in row:
            grouped[(row["case"], row["arm"])].append(row)
    out: dict[str, dict[str, dict[str, int]]] = defaultdict(dict)
    for (case, arm), items in sorted(grouped.items()):
        out[case][arm] = {
            **_sources(items),
            "retries": sum(row["tool_retries"] for row in items),
            "accepted": sum(1 for row in items if row.get("accepted") is True),
        }
    return dict(out)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Count interventions and retries per trial from saved Claude transcripts"
    )
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--transcripts", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--prefix", default="-var-tmp-basicly-round3-trials-")
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    rows = [trial_counts(t, args.transcripts, args.prefix, False) for t in report["trials"]]
    first = [
        trial_counts(t, args.transcripts, args.prefix, True) for t in report.get(FIRST_RUN, [])
    ]
    print(
        json.dumps(
            {
                "source": args.report.as_posix(),
                "intervention_rule": INTERVENTION_RULE,
                "reported": summary(rows),
                "reported_by_case": by_case(rows),
                "interrupted_resume_first_run": summary(first),
                "unavailable": [row for row in rows + first if "unavailable" in row],
                "trials": rows + first,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
