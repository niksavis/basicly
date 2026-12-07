from __future__ import annotations

import json
import os
import shutil
import subprocess  # nosec B404
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import owned_store, tracker, ui

if TYPE_CHECKING:
    import argparse

KIT_MODULE = "verdict_merge"


class GhError(RuntimeError):
    pass


def _run(tool: str, argv: list[str], stdin: str | None = None) -> str:
    found = shutil.which(tool)
    if found is None:
        raise GhError(f"{tool} is not on PATH")
    done = subprocess.run(  # noqa: S603  # nosec B603
        [found, *argv], input=stdin, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if done.returncode != 0:
        raise GhError(f"{tool} {' '.join(argv[:2])} failed: {done.stderr.strip()}")
    return done.stdout


def gh(*argv: str) -> str:
    return _run("gh", list(argv))


def patch_id(diff: str) -> str:
    found = _run("git", ["patch-id", "--stable"], stdin=diff).split()
    if not found:
        raise GhError("git patch-id found no change in the pull request diff")
    return found[0]


def pinned_change(pr: str) -> tuple[str, str, list[dict[str, Any]]]:
    before = json.loads(gh("pr", "view", pr, "--json", "headRefOid,commits"))
    patch = patch_id(gh("pr", "diff", pr))
    after = json.loads(gh("pr", "view", pr, "--json", "headRefOid,commits"))
    if after["headRefOid"] != before["headRefOid"]:
        raise GhError(f"pull request {pr} moved while its patch-id was read; run it again")
    return before["headRefOid"], patch, list(after.get("commits") or [])


def _record(repo_root: Path, record: str) -> dict[str, Any]:
    found = owned_store.packaged_kit("record_view").read_view(
        owned_store.present_ledger(repo_root), record, view="full"
    )
    if found is None:
        raise GhError(f"the tracker holds no record {record}")
    return dict(found)


def _comment(repo_root: Path, record: str, text: str) -> None:
    tracker.write(repo_root, ["comments", "add", record, text])


def _rules(repo_root: Path) -> Any:
    return owned_store.kit(repo_root, KIT_MODULE)


def _writer(repo_root: Path) -> str:
    return str(owned_store.kit(repo_root, "writers").writer_class(os.environ))


def verdict(repo_root: Path, record: str, pr: str, given: str, notes: str) -> dict[str, Any]:
    rules = _rules(repo_root)
    head, patch, _ = pinned_change(pr)
    entry = rules.verdict_entry({
        "verdict": given,
        "pr": pr,
        "head": head,
        "patch_id": patch,
        "reviewer": tracker.holder_name(repo_root),
        "writer": _writer(repo_root),
        "notes": notes,
    })
    _comment(repo_root, record, rules.comment_text(rules.VERDICT_TAG, entry))
    return {"record": record, "verdict": entry}


def merge(repo_root: Path, record: str, pr: str) -> dict[str, Any]:
    rules = _rules(repo_root)
    head, patch, commits = pinned_change(pr)
    shown = _record(repo_root, record)
    runs = json.loads(
        gh("run", "list", "--commit", head, "--json", "databaseId,name,status,conclusion")
    )
    decision = rules.decide(
        rules.Change(pr, head, patch, commits, runs),
        shown.get("comment_log") or [],
        str((shown.get("holder") or {}).get("name", "")),
    )
    gh(*decision["command"][1:])
    decision["command"] = " ".join(decision["command"])
    _comment(repo_root, record, rules.comment_text(rules.DECISION_TAG, decision))
    return {"record": record, "decision": decision, "summary": rules.summary(decision)}


def _report(run: Any) -> int:
    try:
        report = run()
    except (GhError, ValueError, RuntimeError) as exc:
        ui.fail(f"refused: {exc}")
        return 1
    ui.say(json.dumps(report, sort_keys=True, indent=2))
    return 0


def cmd_verdict(args: argparse.Namespace) -> int:
    return _report(lambda: verdict(Path.cwd(), args.record, args.pr, args.verdict, args.notes))


def cmd_merge(args: argparse.Namespace) -> int:
    return _report(lambda: merge(Path.cwd(), args.record, args.pr))


HANDLERS = {"verdict": cmd_verdict, "merge": cmd_merge}


def add_parsers(tracker_sub: Any) -> None:
    given = tracker_sub.add_parser("verdict", help="Record a verdict on a pull request's patch-id")
    given.add_argument("record", help="The record id")
    given.add_argument("--pr", required=True, help="The pull request number")
    given.add_argument("--verdict", required=True, help="PASS, PASS+NOTES or FAIL")
    given.add_argument("--notes", default="", help="The notes of a PASS+NOTES verdict")
    merging = tracker_sub.add_parser(
        "merge", help="Merge a pull request on a passing verdict with green CI on its head"
    )
    merging.add_argument("record", help="The record id")
    merging.add_argument("--pr", required=True, help="The pull request number")
