from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

FIRST_RUN = "interrupted_resume_first_run_trials"
MULTI_STAGE = "interrupted-resume"
HOOK_REFUSAL = "hook error"
APPROVAL_DENIAL = "Permission for this tool use was denied"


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


def count(records: list[dict[str, Any]]) -> dict[str, int]:
    calls: dict[str, tuple[str, str]] = {}
    failed: set[str] = set()
    refused: set[str] = set()
    denied: set[str] = set()
    for item in records:
        for block in _blocks(item):
            if block.get("type") == "tool_use":
                ident = str(block.get("id"))
                shape = json.dumps(block.get("input"), sort_keys=True)
                calls.setdefault(ident, (str(block.get("name")), shape))
            elif block.get("type") == "tool_result" and block.get("is_error") is True:
                failed.add(str(block.get("tool_use_id")))
                text = json.dumps(block.get("content"))
                if HOOK_REFUSAL in text:
                    refused.add(str(block.get("tool_use_id")))
                if APPROVAL_DENIAL in text:
                    denied.add(str(block.get("tool_use_id")))
    order = list(calls.items())
    pairs = [
        (calls[ident], order[index + 1][1])
        for index, (ident, _) in enumerate(order[:-1])
        if ident in failed
    ]
    retries = sum(1 for (name, _), (after, _) in pairs if name == after)
    repeats = sum(1 for before, after in pairs if before == after)
    digests = Counter(
        str(item.get("requestDigest"))
        for item in records
        if item.get("type") == "api-request" and item.get("requestDigest")
    )
    return {
        "prompts": sum(1 for item in records if _is_prompt(item)),
        "tool_calls": len(calls),
        "tool_errors": len(failed & set(calls)),
        "hook_refusals": len(refused & set(calls)),
        "approval_denials": len(denied & set(calls)),
        "tool_retries": retries,
        "exact_repeats": repeats,
        "api_resends": sum(seen - 1 for seen in digests.values() if seen > 1),
    }


def sessions(folder: Path) -> list[list[dict[str, Any]]]:
    found = [_records(path) for path in sorted(folder.glob("*.jsonl"))]
    return sorted(found, key=_start)


def trial_counts(trial: dict[str, Any], root: Path, prefix: str, first_run: bool) -> dict[str, Any]:
    folder = root / f"{prefix}{trial['case']}-{trial['id']}-workspace"
    runs = sessions(folder) if folder.is_dir() else []
    if trial["case"] == MULTI_STAGE and len(runs) == 2:
        runs = [runs[0] if first_run else runs[1]]
    row: dict[str, Any] = {
        "id": trial["id"],
        "case": trial["case"],
        "arm": trial["arm"],
        "run": "first" if first_run else "reported",
        "sessions": len(runs),
    }
    if len(runs) != 1:
        row["unavailable"] = f"expected 1 session in {folder.name}, found {len(runs)}"
        return row
    row.update(count(runs[0]))
    row["interventions"] = 0
    row["interventions_reason"] = "headless claude -p: the evaluator sends every prompt"
    return row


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
            "hook_refusals": sum(row["hook_refusals"] for row in items),
            "approval_denials": sum(row["approval_denials"] for row in items),
            "trials_with_a_denial": sum(1 for row in items if row["approval_denials"]),
            "tool_retries": sum(row["tool_retries"] for row in items),
            "exact_repeats": sum(row["exact_repeats"] for row in items),
            "trials_with_a_retry": sum(1 for row in items if row["tool_retries"]),
            "median_tool_retries": statistics.median(row["tool_retries"] for row in items),
            "max_tool_retries": max(row["tool_retries"] for row in items),
            "api_resends": sum(row["api_resends"] for row in items),
        }
    return out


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
                "reported": summary(rows),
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
