from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import re
import subprocess  # nosec B404
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bulk_load
import claim_speed
from claim_speed import Ended

ONE_WRITE_S = 0.5
MANY_WRITES_S = 10.0
READY_S = 1.0
MEMORY_MB = 4096.0
ONE_MEMORY_MB = 80.0
LIMITS: Mapping[str, float] = {
    "one_write_s": ONE_WRITE_S,
    "one_write_no_push_s": ONE_WRITE_S,
    "slow_write_s": ONE_WRITE_S,
    "one_write_mb": ONE_MEMORY_MB,
    "many_writes_s": MANY_WRITES_S,
    "ready_s": READY_S,
    "memory_mb": MEMORY_MB,
    "refused": 0,
    "events_missing": 0,
    "events_twice": 0,
    "reads_failed": 0,
    **claim_speed.LIMITS,
}
PUSHES = ("none", "sent", "tried")
SAMPLE_EVERY_S = 0.05
CHUNK = 20_000
WORDS = [
    "lease",
    "queue",
    "vault",
    "worker",
    "panel",
    "record",
    "branch",
    "merge",
    "budget",
    "claim",
    "window",
    "parser",
]


WEIGH = """
import os, subprocess, sys
child = subprocess.Popen(sys.argv[1:])
_, status, used = os.wait4(child.pid, 0)
child.returncode = os.waitstatus_to_exitcode(status)
print()
print(used.ru_maxrss)
sys.exit(child.returncode)
"""

HOLD = """
import importlib.util, sys, time
cli = sys.argv[2]
sys.argv = sys.argv[2:]
spec = importlib.util.spec_from_file_location("held_kit", cli)
kit = importlib.util.module_from_spec(spec)
sys.modules["held_kit"] = kit
spec.loader.exec_module(kit)
lock = sys.modules["basicly_tracker_kit_events"].LedgerLock
enter, leave = lock.__enter__, lock.__exit__
since, held = {}, [0.0]
def entered(self):
    got = enter(self)
    since[id(self)] = time.monotonic()
    return got
def left(self, *why):
    done = leave(self, *why)
    held.append(time.monotonic() - since.pop(id(self)))
    return done
lock.__enter__, lock.__exit__ = entered, left
code = kit.main()
print()
print(round(max(held), 3))
sys.exit(code)
"""


@dataclass(frozen=True)
class Size:
    records: int = 10_000
    sessions: int = 50
    alone: int = 5
    weighed: int = 2
    slow: int = 3


def without_push(writes: Sequence[Ended]) -> float | None:
    told = [_told(one) for one in writes]
    if any(push not in PUSHES for push, _took in told):
        return None
    kept = [one.seconds for one, (push, _took) in zip(writes, told, strict=True) if push == "none"]
    return max(kept, default=None)


def _longest(ended: Sequence[Ended]) -> float | None:
    if any(one.code for one in ended):
        return None
    return max((one.seconds for one in ended), default=None)


def _told(one: Ended) -> tuple[str, object]:
    try:
        said = json.loads(one.answer)
        return str(said["push"]), said["push_s"]
    except ValueError, KeyError, TypeError:
        return "not told", None


def _each(writes: Sequence[Ended]) -> list[str]:
    told = [(one.seconds, *_told(one)) for one in writes]
    return [f"{seconds} s, push {push}, {took} s" for seconds, push, took in told]


def failures(report: Mapping[str, object], names: Iterable[str] = LIMITS) -> list[str]:
    found = []
    for name in names:
        limit = LIMITS[name]
        value = report.get(name)
        if not isinstance(value, (int, float)):
            found.append(f"{name} was not measured")
        elif value > limit:
            found.append(f"{name} is {value}, the limit is {limit}")
    return found


def verdict(
    report: Mapping[str, object], gate: Sequence[str] | None, later: str
) -> tuple[list[str], int]:
    kept = list(LIMITS) if gate == [] else list(gate or ())
    missed = failures(report, kept)
    waiting = failures(report, [name for name in LIMITS if name not in kept])
    lines = [f"refused: {one}" for one in missed]
    lines += [f"not reached: {one}; {later or 'no record'} repairs it" for one in waiting]
    reached = [name for name in LIMITS if not failures(report, [name])]
    return [*lines, f"reached: {', '.join(reached) or 'none'}"], 1 if missed else 0


def _tracker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("tracker_speed_kit", bulk_load.KIT_CLI)
    if spec is None or spec.loader is None:
        raise ValueError("the speed test needs the standalone tracker cli")
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    return cli


def _record(events: ModuleType, rng: random.Random, number: int) -> list:
    name = f"load-{number:05d}"

    def text(count: int) -> str:
        return " ".join(rng.choices(WORDS, k=count))

    def draft(kind: str, **payload: str) -> object:
        return events.Draft(name, kind, payload)

    made = [
        draft("created", title=f"Task {number} {text(6)}", issue_type="task"),
        draft("status", status="open"),
        draft("field", name="description", value=f"## Context\n\n{text(35)}"),
        draft("field", name="acceptance_criteria", value=f"- {text(15)}"),
        draft("note", text=text(25)),
    ]
    if number and rng.random() < 0.2:
        target = f"load-{rng.randrange(number):05d}"
        made.append(events.Draft(name, "edge", {"from": name, "to": target, "type": "blocks"}))
    if rng.random() < 0.75 and number >= 100:
        made += [
            draft("note", text=text(25)),
            draft("field", name="close_resolution", value="completed"),
            draft("status", status="closed"),
        ]
    return made


def seed(root: Path, vault: Path, records: int) -> int:
    cli = _tracker()
    rng = random.Random(7)  # nosec B311
    drafts = [one for number in range(records) for one in _record(cli.events, rng, number)]
    made = cli.events.append(root / "source-ledger", drafts)
    native, state = cli.vault_cli, root / "publisher"
    clone = native.vault_clone.locate(state, str(vault))
    origin = native.vault_queue.Origin("fixture", False, time.time)
    for start in range(0, len(made), CHUNK):
        lines = [
            {"kind": "ledger", "record": one.record, "ledger": json.loads(cli.events.to_json(one))}
            for one in made[start : start + CHUNK]
        ]
        native.vault_queue.write(clone, lines, state=state, origin=origin)
        shared = native.vault_share.share(clone, state, plan=native.vault_share.Plan(time.time))
        if shared.get("pending") != 0:
            raise ValueError(f"the seed could not share its events: {shared}")
    return len(made)


def _memory_kb(sessions: set[int]) -> int:
    total = 0
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text(encoding="utf-8").rpartition(")")[2].split()
            if int(fields[3]) in sessions:
                shares = stat.with_name("smaps_rollup").read_text(encoding="utf-8")
                total += int(shares.partition("\nPss:")[2].split()[0])
        except OSError, ValueError, IndexError:
            continue
    return total


def _megabytes(peak_kb: int) -> float | None:
    return round(peak_kb / 1024, 1) if peak_kb else None


class Bench:
    def __init__(self, root: Path, size: Size, before: Path | None = None) -> None:
        self.root, self.size, self.before = root, size, before
        self.cli = bulk_load.KIT_CLI
        self.vault = bulk_load.make_vault(root)
        self.events = seed(root, self.vault, size.records)
        self.state = root / "machine"
        self.code = root / "code"
        self.code.mkdir()
        link = f'vault = "{self.vault.as_posix()}"\nprefix = "load"\n'
        (self.code / ".basicly-tracker.toml").write_text(link, encoding="utf-8")
        self.env = {
            **bulk_load.child_env(os.environ),
            "HOME": str(root / "home"),
            "BASICLY_HOLDER": "Bench",
            "BASICLY_TRACKER_STATE": str(self.state),
        }
        self.running: set[int] = set()
        self.peak_kb = 0

    def kit(self, verb: str, *argv: str, starter: Sequence[str] = ()) -> Ended:
        kit = [sys.executable, str(self.cli), verb, ".basicly/ledger"]
        command = [*starter, *kit, *argv]
        started = time.monotonic()
        with subprocess.Popen(  # nosec B603
            command,
            cwd=self.code,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        ) as child:
            self.running.add(child.pid)
            said = child.stdout.read() if child.stdout else ""
            code = child.wait()
        self.running.discard(child.pid)
        return Ended(code, round(time.monotonic() - started, 3), said)

    def weighed(self, verb: str, *argv: str) -> tuple[Ended, float]:
        starter = [sys.executable, "-c", WEIGH]
        ended = self.kit(verb, *argv, starter=starter)
        answer, _, peak_kb = ended.answer.rstrip().rpartition("\n")
        return replace(ended, answer=answer), round(int(peak_kb) / 1024, 1)

    def slow(self, cli: Path) -> tuple[list[Ended], float | None]:
        self.cli = cli
        self.kit("comment", "load-00000", "--text", "before the slow writes")
        change = ("update", "load-00001", "--field")
        ended = [
            self.kit(*change, f"external_ref=gh-{time.time_ns()}") for _ in range(self.size.slow)
        ]
        starter = [sys.executable, "-c", HOLD]
        held = self.kit(*change, f"external_ref=gh-{time.time_ns()}", starter=starter)
        self.cli = bulk_load.KIT_CLI
        lock = None if held.code else float(held.answer.rstrip().rpartition("\n")[2])
        return [*ended, held], lock

    def slow_report(self) -> tuple[dict[str, object], list[Ended]]:
        now, lock = self.slow(bulk_load.KIT_CLI)
        old, old_lock = self.slow(self.before) if self.before else ([], None)
        report = {
            "slow_write_s": _longest(now[:-1]),
            "slow_write_lock_s": lock,
            "slow_write_before_s": _longest(old[:-1]),
            "slow_write_before_lock_s": old_lock,
            "each_slow_write": [one.seconds for one in now[:-1]],
            "each_slow_write_before": [one.seconds for one in old[:-1]],
        }
        return report, [*now, *old]

    def claims(self) -> tuple[dict[str, object], list[Ended]]:
        def older(argv: Sequence[str]) -> Ended:
            self.cli = self.before or self.cli
            ended = self.kit(*argv)
            self.cli = bulk_load.KIT_CLI
            return ended

        runs = claim_speed.Runs(
            lambda argv: self.kit(*argv), older if self.before else None, self.at_once, self._landed
        )
        return claim_speed.report(runs, self.size.records, self.size.sessions)

    def at_once(self, calls: Sequence[tuple[str, ...]]) -> list[Ended]:
        gate, stop = threading.Barrier(len(calls)), threading.Event()

        def one(argv: tuple[str, ...]) -> Ended:
            gate.wait()
            return self.kit(*argv)

        def sample() -> None:
            while not stop.wait(SAMPLE_EVERY_S):
                self.peak_kb = max(self.peak_kb, _memory_kb(set(self.running)))

        watcher = threading.Thread(target=sample)
        watcher.start()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            ended = list(pool.map(one, calls))
        stop.set()
        watcher.join()
        return ended

    def run(self) -> dict[str, object]:
        size = self.size
        first = self.kit("ready", "--limit", "20")
        alone = [
            self.kit("comment", f"load-{n:05d}", "--text", f"alone {n}") for n in range(size.alone)
        ]
        weighed = [
            self.weighed("comment", f"load-{n:05d}", "--text", f"weighed {n}")
            for n in range(size.weighed)
        ]
        many = self.at_once([
            ("comment", f"load-{n + size.alone:05d}", "--text", f"at once {n}")
            for n in range(size.sessions)
        ])
        self.kit("ready", "--limit", "20")
        reads = self.at_once([("ready", "--limit", "20")] * size.sessions)
        writes = [*alone, *(one for one, _peak in weighed), *many]
        told = [event for one in writes if one.code == 0 for event in _events(one.answer)]
        stored = self._stored(told)
        slow, slow_writes = self.slow_report()
        claims, claimed = self.claims()
        asked = (first, *writes, *reads, *slow_writes, *claimed)
        bad = next((one.answer[-400:] for one in asked if one.code), "")
        return {
            **asdict(size),
            **slow,
            **claims,
            "events": self.events,
            "first_ready_s": first.seconds,
            "one_write_s": max(one.seconds for one in alone),
            "one_write_no_push_s": without_push(alone),
            "each_write_alone": _each(alone),
            "each_write_weighed": _each([one for one, _peak in weighed]),
            "each_write_at_once": _each(many),
            "one_write_mb": max(peak for _one, peak in weighed),
            "many_writes_s": max(one.seconds for one in many),
            "refused": sum(one.code != 0 for one in writes),
            "events_missing": len(writes) - len(set(told) & stored.keys()),
            "events_twice": sum(count > 1 for count in stored.values()),
            "ready_s": max(one.seconds for one in reads),
            "each_ready_s": sorted(one.seconds for one in reads),
            "reads_failed": sum(one.code != 0 for one in reads),
            "memory_mb": _megabytes(self.peak_kb),
            "first_failure": bad,
        }

    def _landed(self, told: Sequence[str]) -> dict[str, int]:
        shown = subprocess.run(  # nosec B603 B607
            ["git", "grep", "-h", "-o", "-E", '"id": ?"[0-9a-f]+"', "main", "--"],
            cwd=self.vault,
            env=self.env,
            stdout=subprocess.PIPE,
            text=True,
            check=True,
        ).stdout
        count = Counter(line.split('"')[3] for line in shown.splitlines())
        return {event: count[event] for event in told if count[event]}

    def _stored(self, told: Sequence[str]) -> dict[str, int]:
        found = dict.fromkeys(told, 0)
        folder = self.state / "vaults"
        text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in folder.glob("*/**/*.jsonl")
            if path.name in {"valid.jsonl", "queue.jsonl"}
        )
        for event in found:
            found[event] = len(re.findall(rf'"id": ?"{re.escape(event)}"', text))
        return {event: count for event, count in found.items() if count}


def _events(answer: str) -> list[str]:
    try:
        return [str(one) for one in json.loads(answer).get("events", [])]
    except ValueError, AttributeError:
        return []


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="measure the limits of the tracker kit")
    parser.add_argument("--records", type=int, default=Size.records)
    parser.add_argument("--sessions", type=int, default=Size.sessions)
    parser.add_argument(
        "--gate",
        nargs="*",
        choices=list(LIMITS),
        help="exit 1 when one of these limits is not reached; no name means all of them",
    )
    parser.add_argument(
        "--later", default="", help="the record that repairs the limits outside the gate"
    )
    parser.add_argument("--before", type=Path, help="the cli.py of an older kit to compare with")
    args = parser.parse_args(argv)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tracker-speed-") as folder:
        bench = Bench(Path(folder), Size(args.records, args.sessions), args.before)
        seeded = round(time.monotonic() - started, 1)
        report = bench.run()
    report |= {"seed_s": seeded, "all_s": round(time.monotonic() - started, 1)}
    report["failures"] = failures(report)
    print(json.dumps(report, indent=2))
    lines, code = verdict(report, args.gate, args.later)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    where = os.environ.get("GITHUB_REF_NAME", "")
    if where.endswith(("-mixed", "-alone")):
        os.environ["PROOF_PART"] = where.rsplit("-", 1)[-1]
        os.environ["PROOF_RECORDS"] = "10000"
        os.environ["PROOF_PLAIN"] = "1"
    program = "release_claim_proof" if "PROOF_PART" in os.environ else "claim_split"
    sys.exit(importlib.import_module(program).main())
