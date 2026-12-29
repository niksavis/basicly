from __future__ import annotations

import copy
import functools
import io
import os
import statistics
import subprocess  # nosec B404
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bulk_load
import claim_speed
import tracker_speed

OLD = "v0.81.8"
OPEN = 400
MANY = 50
say = functools.partial(print, flush=True)


def older(folder: Path) -> Path:
    git = ["git", "-C", str(bulk_load.KIT_CLI.parents[4])]
    if subprocess.run(
        [*git, "rev-parse", "-q", "--verify", f"refs/tags/{OLD}"], check=False
    ).returncode:  # nosec B603
        if not (bulk_load.KIT_CLI.parents[4] / ".git" / "shallow").is_file():
            sys.exit(f"{OLD} is not here: get it with git fetch origin tag {OLD}")
        subprocess.run([*git, "fetch", "--quiet", "--depth", "1", "origin", "tag", OLD], check=True)  # nosec B603
    packed = subprocess.run(  # nosec B603
        [*git, "archive", OLD, ".basicly/core/kit"], check=True, stdout=subprocess.PIPE
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")
    return folder / ".basicly/core/kit/tracker/cli.py"


def open_records(plain):
    def made(events, rng, number):
        drafts = plain(events, rng, number)
        if not 100 <= number < OPEN:
            return drafts
        closed = ("status", "edge")
        return [
            one
            for one in drafts
            if not (one.kind in closed and one.payload.get("status", "closed") == "closed")
        ]

    return made


class Proof:
    def __init__(self, bench: tracker_speed.Bench, old: Path) -> None:
        self.new, self.old = bench, copy.copy(bench)
        self.old.cli = old
        self.next = OPEN - 1

    def calls(self, count: int) -> list[tuple[str, ...]]:
        numbers = range(self.next, self.next - count, -1)
        self.next -= count
        return [("claim", f"load-{n:05d}", "--session", f"s-{n}") for n in numbers]

    def report(self, title: str, ended: list) -> None:
        took = sorted(one.seconds for one in ended)
        made = [
            str(claim_speed._said(one).get("claim")) for one in ended if claim_speed._landed(one)
        ]
        lost = claim_speed.lost(ended, self.new._landed(made))
        say(
            f"## {title}: longest {took[-1]} s, median {statistics.median(took):.2f} s, "
            f"claims {len(ended)}, refused {claim_speed.refused(ended)}, lost {lost}"
        )
        for one in ended:
            if not claim_speed._landed(one):
                say("   ", one.code, one.answer[:300].replace("\n", " "))
                break

    def one(self, title: str, bench: tracker_speed.Bench) -> None:
        self.report(title, [bench.kit(*self.calls(1)[0])])

    def many(self, title: str, bench: tracker_speed.Bench, *, writer: bool = False) -> None:
        stop, wrote = threading.Event(), []

        def write() -> None:
            while not stop.is_set():
                wrote.append(self.old.kit("comment", "load-00000", "--text", f"w {len(wrote)}"))

        thread = threading.Thread(target=write)
        if writer:
            thread.start()
            time.sleep(1)
        ended = bench.at_once(self.calls(MANY))
        stop.set()
        if writer:
            thread.join()
            codes = sorted({one.code for one in wrote})
            say(f"    writes of {OLD} in between: {len(wrote)}, exits {codes}")
        self.report(title, ended)


def main() -> int:
    began = time.monotonic()
    tracker_speed._record = open_records(tracker_speed._record)
    with tempfile.TemporaryDirectory(prefix="tracker-stored-") as name:
        root = Path(name)
        old = older(root / "old")
        size = int(os.environ.get("PROOF_RECORDS", "10000"))
        bench = tracker_speed.Bench(root, tracker_speed.Size(size, MANY))
        proof = Proof(bench, old)
        say(
            f"cores {os.process_cpu_count()}, records {size}, seed {time.monotonic() - began:.0f} s"
        )
        proof.one(f"one claim of {OLD}, first use", proof.old)
        proof.one(f"one claim of {OLD}", proof.old)
        proof.one("first claim after the upgrade", proof.new)
        proof.one("second claim after the upgrade", proof.new)
        proof.one(f"one claim of {OLD} again", proof.old)
        proof.many("50 first claims at once after the upgrade", proof.new)
        proof.many("50 claims with a stored result", proof.new)
        proof.many(f"50 claims while {OLD} writes", proof.new, writer=True)
        proof.many(f"50 claims of {OLD}", proof.old)
        proof.many(f"50 claims of {OLD} while {OLD} writes", proof.old, writer=True)
        say(f"all {time.monotonic() - began:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
