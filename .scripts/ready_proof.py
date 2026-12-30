from __future__ import annotations

import copy
import functools
import io
import json
import os
import statistics
import subprocess  # nosec B404
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bulk_load
import tracker_speed

OLD = "v0.81.11"
ASK = ("ready", "--limit", "20")
ROUNDS = 5
say = functools.partial(print, flush=True)


def older(folder: Path) -> Path:
    root = bulk_load.KIT_CLI.parents[4]
    git = ["git", "-C", str(root)]
    if (root / ".git" / "shallow").is_file():
        subprocess.run([*git, "fetch", "--quiet", "--depth", "1", "origin", "tag", OLD], check=True)  # nosec B603
    packed = subprocess.run(  # nosec B603
        [*git, "archive", OLD, ".basicly/core/kit"], check=True, stdout=subprocess.PIPE
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")
    return folder / ".basicly/core/kit/tracker/cli.py"


def main() -> int:
    began = time.monotonic()
    many = int(os.environ.get("PROOF_MANY", "50"))
    size = tracker_speed.Size(int(os.environ.get("PROOF_RECORDS", "10000")), many)
    longest: dict[tuple[str, str], list[float]] = {}
    with tempfile.TemporaryDirectory(prefix="tracker-ready-") as name:
        root = Path(name)
        new = tracker_speed.Bench(root, size)
        old = copy.copy(new)
        old.cli = older(root / "old")
        say(f"cores {os.process_cpu_count()}, seed {time.monotonic() - began:.0f} s, {size}")
        first = new.kit(*ASK).answer
        found = json.JSONDecoder().raw_decode(first[first.index("{") :])[0]["records"]
        record, turn = found[0]["record"], 0

        def change(label: str, bench: tracker_speed.Bench) -> str:
            nonlocal turn
            turn += 1
            word = f"changed-{turn}-end"
            wrote = bench.kit("update", record, "--field", f"title={word}")
            longest.setdefault((label, "the change"), []).append(wrote.seconds)
            if wrote.code:
                say("change refused", wrote.answer[-300:])
            return word

        def told(label: str, case: str, ended: list, word: str) -> None:
            took = sorted(one.seconds for one in ended)
            none = [one for one in ended if one.code]
            stale = [one for one in ended if not one.code and word not in one.answer]
            longest.setdefault((label, case), []).append(took[-1])
            say(
                f"## {label}, {case}: longest {took[-1]:.3f} s, median "
                f"{statistics.median(took):.3f} s, no list {len(none)}, old list {len(stale)}"
            )
            for one in [*none[:1], *stale[:1]]:
                say("   ", one.code, one.answer[-300:].replace("\n", " "))

        calls = [ASK] * many
        for turns in range(ROUNDS):
            sides = [(OLD, old), ("this change", new)]
            for label, bench in sides if turns % 2 == 0 else sides[::-1]:
                word = change(label, bench)
                told(label, f"{many} lists directly after a change", bench.at_once(calls), word)
                told(label, f"{many} stored lists", bench.at_once(calls), word)
                word = change(label, bench)
                told(label, "one list after a change", [bench.kit(*ASK)], word)
        for (label, case), took in sorted(longest.items(), key=lambda one: one[0][1]):
            low, high = min(took), max(took)
            say(
                f"== {case}, {label}: median {statistics.median(took):.3f}, {low:.3f} to {high:.3f}"
            )
        say(f"all {time.monotonic() - began:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
