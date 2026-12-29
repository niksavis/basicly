from __future__ import annotations

import copy
import functools
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tracker_speed
from stored_proof import OLD, older

MANY = 50
ASK = ("ready", "--limit", "20")
say = functools.partial(print, flush=True)


def report(title: str, ended: list, word: str) -> None:
    took = sorted(one.seconds for one in ended)
    codes = sorted({one.code for one in ended})
    stale = sum(word not in one.answer for one in ended)
    say(
        f"## {title}: longest {took[-1]} s, median {statistics.median(took):.2f} s, "
        f"exits {codes}, without the last change {stale}"
    )
    for one in ended:
        if one.code or word not in one.answer:
            say("   ", one.code, one.answer[-300:].replace("\n", " "))
            break


def main() -> int:
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tracker-ready-") as name:
        root = Path(name)
        old_cli = older(root / "old")
        size = int(os.environ.get("PROOF_RECORDS", "10000"))
        new = tracker_speed.Bench(root, tracker_speed.Size(size, MANY))
        old = copy.copy(new)
        old.cli = old_cli
        say(
            f"cores {os.process_cpu_count()}, records {size}, seed {time.monotonic() - began:.0f} s"
        )
        first = new.kit(*ASK)
        record = json.JSONDecoder().raw_decode(first.answer[first.answer.index("{") :])[0][
            "records"
        ][0]["record"]
        turn = 0

        def change(bench: tracker_speed.Bench) -> str:
            nonlocal turn
            turn += 1
            word = f"changed-{turn}-end"
            wrote = bench.kit("update", record, "--field", f"title={word}")
            say(f"    change {turn}: exit {wrote.code}, {wrote.seconds} s")
            return word

        calls = [ASK] * MANY
        for bench, label in ((old, OLD), (new, "this change"), (old, OLD), (new, "this change")):
            word = change(bench)
            report(f"{label}, one list after a change", [bench.kit(*ASK)], word)
            time.sleep(1)
            report(f"{label}, second list", [bench.kit(*ASK)], word)
            report(f"{label}, third list", [bench.kit(*ASK)], word)
            report(f"{label}, one stored list", [bench.kit(*ASK)], word)
            report(f"{label}, 50 stored lists", bench.at_once(calls), word)
            word = change(bench)
            report(f"{label}, 50 lists directly after a change", bench.at_once(calls), word)
        say(f"all {time.monotonic() - began:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
