from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from basicly import __version__, owned_store, redact, tracker_board_json, tracker_search, ui

QUERIES_KIT_MODULE = "queries"
VAULT_SHARE_KIT_MODULE = "vault_share"
URGENT_DEADLINE_S = 10.0
BOARD_KIT = "board"
BOARD_ENTRY = "server.py"
SERVE_COMMAND = "basicly tracker serve"
CONTRACT_VERSION = 1
ITEM_SOURCE = "basicly"
OTHER_STATUS = "other"
OPEN_STATUSES = ("open", "in_progress", "blocked", "deferred")
ITEM_STATUSES = (*OPEN_STATUSES, "closed", OTHER_STATUS)
WATCH = (owned_store.LEDGER_DIR / "*.jsonl").as_posix()
WRITES = (("tracker", "write"),)
VAULT_FOLDER_FLAG = "--vault-folder"
RUNS_REPOSITORY_KIT = " (runs this repository's tracker kit code)"


class BoardKitMissingError(LookupError):
    pass


class SyncShareError(ValueError):
    pass


def _queries() -> Any:

    return owned_store.packaged_kit(QUERIES_KIT_MODULE)


def _report(payload: object) -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _vault_ledger(repo_root: Path, all_projects: bool) -> Path:

    if all_projects:
        owned_store.packaged_kit("vault_cli").configured(repo_root, "--all-projects")
    return owned_store.present_ledger(repo_root, all_projects=all_projects)


def ready_report(
    repo_root: Path, limit: int | None = None, *, all_projects: bool = False
) -> dict[str, Any]:

    ledger = _vault_ledger(repo_root, all_projects)
    marker = owned_store.packaged_kit("vault_pending").KEY_NAME
    return owned_store.packaged_kit("ready_store").stored(
        ledger, marker, [limit, ""], lambda: _queries().ready(ledger, limit=limit)
    )


def blocked_report(repo_root: Path) -> dict[str, Any]:
    return _queries().blocked(owned_store.present_ledger(repo_root))


def cmd_ready(args: argparse.Namespace) -> int:
    try:
        report = ready_report(
            Path.cwd(),
            getattr(args, "limit", None),
            all_projects=getattr(args, "all_projects", False),
        )
    except ValueError as error:
        ui.fail(str(error))
        return 1
    for note in (owned_store.share_note(Path.cwd()), owned_store.view_age_note(Path.cwd())):
        if note:
            print(note, file=sys.stderr)
    if getattr(args, "json", False):
        _report(report)
        return 0
    sharing = any(row.get("sharing") == "pending" for row in report["records"])
    ui.table(
        f"Ready ({report['count']}, {report['sort']})",
        ["rank", "score", "record", "title", *(["sharing"] if sharing else [])],
        [
            [
                str(row["rank"]),
                str(row["score"]),
                str(row["record"]),
                str(row["title"]),
                *([str(row.get("sharing", ""))] if sharing else []),
            ]
            for row in report["records"]
        ],
    )
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    return tracker_search.cmd_search(args, owned_store.ledger_dir(Path.cwd()))


def cmd_blocked(args: argparse.Namespace) -> int:
    report = blocked_report(Path.cwd())
    if getattr(args, "json", False):
        _report(report)
        return 0
    sharing = any(row.get("sharing") == "pending" for row in report["records"])
    ui.table(
        f"Blocked ({report['count']})",
        ["record", "status", "blocked by", "children", *(["sharing"] if sharing else [])],
        [
            [
                str(row["record"]),
                str(row["status"]),
                ", ".join(f"{held['record']} ({held['status']})" for held in row["blocked_by"]),
                str(len(row["children"])) if row["children"] else "",
                *([str(row.get("sharing", ""))] if sharing else []),
            ]
            for row in report["records"]
        ],
    )
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    repo_root = Path.cwd()
    report = _queries().stats(owned_store.present_ledger(repo_root))
    if getattr(args, "json", False):
        _report(report)
        return 0
    rows = [[name, str(count)] for name, count in report["by_status"].items()]
    rows += [
        ["", ""],
        ["ready", str(report["ready"])],
        ["blocked", str(report["blocked"])],
        ["tombstoned", str(report["tombstoned"])],
    ]
    if report.get("sharing") == "pending":
        rows.append(["sharing", "pending"])
    ui.table(f"Backlog ({report['records']} records)", ["status", "count"], rows)
    return 0


def _vault_shown(repo_root: Path, record: str) -> int:

    vault_cli = owned_store.packaged_kit("vault_cli")
    shown = vault_cli.shown(owned_store.ledger_dir(repo_root), [record], time.time)
    _report(shown)
    return 0 if all(one.get("found", True) for one in shown) else 1


def cmd_show(args: argparse.Namespace) -> int:

    repo_root = Path.cwd()
    try:
        if getattr(args, "json", False):
            return _vault_shown(repo_root, args.record)
        found = owned_store.packaged_kit("record_view").read_view(
            owned_store.present_ledger(repo_root),
            args.record,
            view=getattr(args, "view", "full"),
            snapshot=getattr(args, "snapshot", None),
        )
    except ValueError as error:
        ui.fail(str(error))
        return 1
    if found is None:
        _report({"record": args.record, "found": False})
        return 1
    _report(found)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    try:
        if getattr(args, "json", False) and getattr(args, "all_projects", False):
            _report(
                tracker_board_json.report(
                    Path.cwd(),
                    status=getattr(args, "status", None),
                    limit=getattr(args, "limit", None),
                    query=getattr(args, "query", ""),
                )
            )
            return 0
        ledger = _vault_ledger(Path.cwd(), getattr(args, "all_projects", False))
    except ValueError as error:
        ui.fail(str(error))
        return 1
    records = _queries().query_records(
        ledger,
        status=getattr(args, "status", None),
        limit=getattr(args, "limit", None),
        query=getattr(args, "query", ""),
        summary=getattr(args, "summary", False),
    )
    _report({"count": len(records), "records": records})
    return 1 if getattr(args, "query", "") and not records else 0


def status_map() -> dict[str, str]:

    return {
        status: status if status in ITEM_STATUSES else OTHER_STATUS
        for status in owned_store.packaged_kit("values").WRITABLE_STATUSES
    }


def _priority(value: object) -> int | None:
    if isinstance(value, int):
        return value
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


def _item(state: Any, statuses: Mapping[str, str]) -> dict[str, object]:
    fields = state.fields
    return {
        "id": state.record,
        "title": str(fields.get("title") or ""),
        "status": statuses.get(str(state.status), OTHER_STATUS),
        "rawStatus": state.status,
        "priority": _priority(fields.get("priority")),
        "type": fields.get("issue_type") or None,
        "assignee": fields.get("assignee") or None,
        "updatedAt": state.dates.get("updated") or None,
        "source": ITEM_SOURCE,
    }


def items_report(repo_root: Path, statuses: Sequence[str]) -> list[dict[str, object]]:

    mapping = status_map()
    ledger = owned_store.present_ledger(repo_root)
    states = owned_store.packaged_kit("snapshot").load(ledger).records
    items = [_item(states[key], mapping) for key in sorted(states) if not states[key].tombstoned]
    return owned_store.packaged_kit("vault_pending").annotate(
        ledger, [item for item in items if item["status"] in statuses]
    )


def cmd_items(args: argparse.Namespace) -> int:
    items = items_report(Path.cwd(), args.status or OPEN_STATUSES)
    print(json.dumps(items, ensure_ascii=False, separators=(",", ":")))
    return 0


def describe_report() -> dict[str, object]:
    return {
        "name": ITEM_SOURCE,
        "version": __version__,
        "contract": CONTRACT_VERSION,
        "watch": [WATCH],
        "writes": [list(prefix) for prefix in WRITES],
        "statusMap": status_map(),
    }


def vault_folder(repo_root: Path) -> str:
    reach = owned_store.vault_context(repo_root)
    if reach is None:
        raise owned_store.VaultViewError(
            f"{VAULT_FOLDER_FLAG} prints the folder of the vault that .basicly-tracker.toml names, "
            "and none names one here; run it in a repository that names a vault"
        )
    _view, clone, _config = reach
    return str(clone.folder)


def cmd_describe(args: argparse.Namespace) -> int:
    report = describe_report()
    if args.vault_folder:
        report["folder"] = vault_folder(Path.cwd())
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return 0


def board_kit(repo_root: Path) -> Any:

    source = repo_root / owned_store.KIT_TRACKER_DIR.parent / BOARD_KIT / BOARD_ENTRY
    spec = importlib.util.spec_from_file_location("basicly_board_kit_server", source)
    if not source.is_file() or spec is None or spec.loader is None:
        raise BoardKitMissingError(f"the board kit is not installed at {source.parent}")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    return server


def cmd_serve(args: argparse.Namespace) -> int:

    repo_root = Path.cwd()
    args.directory = str(owned_store.ledger_dir(repo_root))
    try:
        server = board_kit(repo_root)
    except BoardKitMissingError as missing:
        print(f"Error: {missing}", file=sys.stderr)
        return 1
    return int(server.run(args, redact.redact_committed))


def _share_now(view: Any, clone: Any, deadline: float) -> dict[str, object]:
    share = owned_store.packaged_kit(VAULT_SHARE_KIT_MODULE)
    state = view.vault_clone.state_root(os.environ, Path.home(), windows=os.name == "nt")
    plan = share.Plan(time.time, urgent=True, deadline_s=deadline)
    try:
        return dict(share.share(clone, state, plan=plan))
    except share.ShareError as error:
        left = len(share.prune(clone))
        raise SyncShareError(f"{error}; {left} events stay queued") from None


def cmd_sync(args: argparse.Namespace) -> int:
    reach = owned_store.vault_context(Path.cwd())
    if reach is None:
        ui.fail(
            "basicly tracker sync refreshes a vault view, and .basicly-tracker.toml names no "
            "vault here; a ledger in the repository needs no sync"
        )
        return 1
    view, clone, _config = reach
    queue = owned_store.packaged_kit(VAULT_SHARE_KIT_MODULE).vault_queue
    queue.rows(clone.folder / queue.QUEUE_NAME)
    return _sync(args, view, clone)


def _sync(args: argparse.Namespace, view: Any, clone: Any) -> int:
    shared: dict[str, object] = {}
    if getattr(args, "urgent", False):
        try:
            shared = _share_now(view, clone, float(getattr(args, "deadline", URGENT_DEADLINE_S)))
        except SyncShareError as error:
            ui.fail(f"basicly tracker sync --urgent could not share the queued writes: {error}")
            return 1
    try:
        fetched = view.sync(clone, clock=time.time)
    except (ValueError, view.git_runner.GitRunnerError, view.events.LedgerError) as error:
        ui.fail(f"basicly tracker sync could not fetch the vault: {error}")
        return 1
    _report({**shared, **fetched})
    return 0


HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "ready": cmd_ready,
    "search": cmd_search,
    "blocked": cmd_blocked,
    "stats": cmd_stats,
    "show": cmd_show,
    "list": cmd_list,
    "items": cmd_items,
    "describe": cmd_describe,
    "serve": cmd_serve,
}


def add_parsers(tracker_sub: Any) -> None:
    for name, helping in (
        ("ready", "The ranked ready set: what can be worked on now"),
        ("blocked", "Each dispatchable record that is not ready, and what holds it"),
        ("stats", "The backlog's totals: records by status, ready and blocked"),
    ):
        view = tracker_sub.add_parser(name, help=helping)
        view.add_argument("--json", action="store_true", help="Print JSON instead of a table")
        if name == "ready":
            view.add_argument("--limit", type=int, default=None, help="At most this many")
            owned_store.packaged_kit("arguments").all_projects_argument(view)

    tracker_search.add_parser(tracker_sub)

    sync = tracker_sub.add_parser(
        "sync", help="Fetch the vault now and refresh the local tracker view"
    )
    sync.add_argument(
        "--urgent",
        action="store_true",
        help="Share this clone's queued writes now, retrying until --deadline, then fetch",
    )
    sync.add_argument(
        "--deadline",
        type=float,
        default=URGENT_DEADLINE_S,
        help="Seconds for an urgent share",
    )

    show = tracker_sub.add_parser("show", help="Print one record's folded state")
    show.add_argument("record", help="The record id")
    owned_store.packaged_kit("arguments").record_view_arguments(show)

    listing = tracker_sub.add_parser("list", help="Print the records the ledger holds")
    listing.add_argument(
        "--json", action="store_true", help="Print the board JSON contract with --all-projects"
    )
    listing.add_argument(
        "--status", action="append", default=None, help="Only records at this status; repeat it"
    )
    listing.add_argument("--limit", type=int, default=None, help="At most this many records")
    listing.add_argument(
        "--query",
        default="",
        help=(
            "Only records that hold every word, in any order; "
            "exits 1 when none matches (the kit list exits 0)"
        ),
    )
    listing.add_argument(
        "--summary", action="store_true", help="Fetch prose and history only with show"
    )
    owned_store.packaged_kit("arguments").all_projects_argument(listing)

    items = tracker_sub.add_parser(
        "items",
        help=f"Print each record as one work item (adapter contract v{CONTRACT_VERSION})",
    )
    items.add_argument("--json", action="store_true", required=True, help="Print JSON")
    items.add_argument(
        "--status",
        action="append",
        choices=ITEM_STATUSES,
        default=None,
        help=f"Only items at this status; repeat it for more (default: {', '.join(OPEN_STATUSES)})",
    )

    described = tracker_sub.add_parser(
        "describe", help=f"Print this tracker's adapter description (contract v{CONTRACT_VERSION})"
    )
    described.add_argument("--json", action="store_true", required=True, help="Print JSON")
    described.add_argument(
        VAULT_FOLDER_FLAG,
        action="store_true",
        help="Add the folder of this repository's vault on this machine as the field folder",
    )

    served = tracker_sub.add_parser(
        "serve", help="Serve the HTTP API and the board page" + RUNS_REPOSITORY_KIT
    )
    served.add_argument("--host", default="127.0.0.1", help="The address to bind")
    served.add_argument("--port", type=int, default=8765, help="The port to bind")
    served.add_argument("--web", default="", help="Serve your own page directory instead")
    served.set_defaults(relaunch=SERVE_COMMAND)
