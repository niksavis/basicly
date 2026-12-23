from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from basicly import owned_store, ui


def add_parser(tracker_sub: Any) -> None:
    search = owned_store.packaged_kit("search")
    finding = tracker_sub.add_parser("search", help=search.HELP)
    finding.add_argument("--json", action="store_true", help="Print JSON instead of lines")
    search.add_words(finding)


def _hit_line(hit: Mapping[str, Any]) -> str:
    pending = "  (not shared yet)" if hit.get("sharing") == "pending" else ""
    return (
        f"{hit['id']}  {hit['state'] or 'no state'}  {hit['date'][:10]}  {hit['title']}{pending}\n"
        f"    {hit['in']}, {hit['time'][:16]}: {hit['line']}"
    )


def cmd_search(args: argparse.Namespace) -> int:
    args.directory = owned_store.ledger_dir(Path.cwd())
    search = owned_store.packaged_kit("search")
    try:
        _code, report = search.run(args, time.time)
    except (search.events.LedgerError, ValueError) as error:
        ui.fail(str(error))
        return 1
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    if "age" in report:
        print(report["age"], file=sys.stderr)
    if not report["found"]:
        print(report["nothing"])
        return 0
    if "instead" in report:
        print(report["instead"])
    print("\n".join(map(_hit_line, report["hits"])))
    print(f"{report['more']} more; searched {report['searched']}")
    if "try" in report:
        print(report["try"])
    return 0
