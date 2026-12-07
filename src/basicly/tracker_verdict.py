from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import checkout, gh_cli, owned_store, tracker, ui

if TYPE_CHECKING:
    import argparse

KIT_MODULE = "verdict_merge"


class GhError(RuntimeError):
    pass


def gh(*argv: str) -> str:
    out = gh_cli.run(list(argv))
    if out is None:
        raise GhError(f"gh {' '.join(argv[:2])} failed; check gh auth status and the pull request")
    return out


def _view(pr: str) -> dict[str, Any]:
    fields = "headRefOid,baseRefOid,baseRefName,commits"
    return dict(json.loads(gh("pr", "view", pr, "--json", fields)))


def git_diff(pr: str, view: dict[str, Any]) -> str:
    base = str(view["baseRefName"])
    checkout.run([
        "git",
        "fetch",
        "--no-tags",
        "origin",
        f"refs/heads/{base}",
        f"refs/pull/{pr}/head",
    ])
    return checkout.run(["git", "diff", f"{view['baseRefOid']}...{view['headRefOid']}"]).stdout


def pinned_change(rules: Any, pr: str) -> tuple[str, str, list[dict[str, Any]]]:
    before = _view(pr)
    fingerprint = rules.fingerprint(git_diff(pr, before))
    after = _view(pr)
    if after["headRefOid"] != before["headRefOid"]:
        raise GhError(f"pull request {pr} moved while its diff was read; run it again")
    return before["headRefOid"], fingerprint, list(after.get("commits") or [])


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
    return tracker.kit(repo_root, KIT_MODULE)


def _writer(repo_root: Path) -> str:
    return str(tracker.kit(repo_root, "writers").writer_class(os.environ))


def verdict(repo_root: Path, record: str, pr: str, given: str, notes: str) -> dict[str, Any]:
    rules = _rules(repo_root)
    head, diff_sha256, _ = pinned_change(rules, pr)
    entry = rules.verdict_entry({
        "verdict": given,
        "pr": pr,
        "head": head,
        "diff_sha256": diff_sha256,
        "reviewer": tracker.holder_name(repo_root),
        "writer": _writer(repo_root),
        "notes": notes,
    })
    _comment(repo_root, record, rules.comment_text(rules.VERDICT_TAG, entry))
    return {"record": record, "verdict": entry}


def merge(repo_root: Path, record: str, pr: str) -> dict[str, Any]:
    rules = _rules(repo_root)
    head, diff_sha256, commits = pinned_change(rules, pr)
    shown = _record(repo_root, record)
    runs = json.loads(
        gh("run", "list", "--commit", head, "--json", "databaseId,name,status,conclusion")
    )
    decision = rules.decide(
        rules.Change(pr, head, diff_sha256, commits, runs),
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
    given = tracker_sub.add_parser(
        "verdict", help="Record a verdict on the sha256 of a pull request's diff"
    )
    given.add_argument("record", help="The record id")
    given.add_argument("--pr", required=True, help="The pull request number")
    given.add_argument("--verdict", required=True, help="PASS, PASS+NOTES or FAIL")
    given.add_argument("--notes", default="", help="The notes of a PASS+NOTES verdict")
    merging = tracker_sub.add_parser(
        "merge", help="Merge a pull request on a passing verdict with green CI on its head"
    )
    merging.add_argument("record", help="The record id")
    merging.add_argument("--pr", required=True, help="The pull request number")
