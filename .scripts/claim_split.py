from __future__ import annotations

import importlib
import json
import os
import statistics
import subprocess  # nosec B404
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bulk_load
import tracker_speed

MIXED = False
SPLIT = """
import time
awake = time.time()
import importlib.util, json, os, resource, sys, types
from collections import defaultdict
hz = os.sysconf("SC_CLK_TCK")
born = int(open("/proc/self/stat").read().rpartition(")")[2].split()[19]) / hz
up = float(open("/proc/uptime").read().split()[0])
boot_wall = max(0.0, up - born)
wall, cpu, calls = defaultdict(float), defaultdict(float), defaultdict(int)
stack = ["start"]
def used():
    kids = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + kids.ru_utime + kids.ru_stime
last = [time.monotonic(), 0.0]
def turn():
    now, spent = time.monotonic(), used()
    wall[stack[-1]] += now - last[0]
    cpu[stack[-1]] += spent - last[1]
    last[:] = now, spent
def traced(call, label):
    def run(*args, **options):
        name = label(*args, **options) if callable(label) else label
        turn(); stack.append(name); calls[name] += 1
        try:
            return call(*args, **options)
        finally:
            turn(); stack.pop()
    return run
cli = sys.argv[1]
sys.argv = sys.argv[1:]
spec = importlib.util.spec_from_file_location("split_kit", cli)
kit = importlib.util.module_from_spec(spec)
sys.modules["split_kit"] = kit
spec.loader.exec_module(kit)
def inside(module, name, label):
    held = sys.modules.get("basicly_tracker_kit_" + module)
    call = getattr(held, name, None)
    if not isinstance(call, types.FunctionType):
        missing.append(module + "." + name)
        return
    given = call.__defaults__
    same = types.FunctionType(call.__code__, call.__globals__, name, given, call.__closure__)
    same.__kwdefaults__ = call.__kwdefaults__
    key = "_split_" + name
    call.__globals__[key] = traced(same, label)
    shell = {}
    exec("def shell(*args, **options): return " + key + "(*args, **options)", shell)
    call.__defaults__ = None
    call.__kwdefaults__ = None
    call.__code__ = shell["shell"].__code__
missing = []
if len(sys.argv) > 1 and sys.argv[1] == "claim":
    where = os.path.join(os.path.dirname(cli), "vault_record.py")
    held = importlib.util.spec_from_file_location("basicly_tracker_kit_vault_record", where)
    if held.name not in sys.modules:
        sys.modules[held.name] = importlib.util.module_from_spec(held)
        held.loader.exec_module(sys.modules[held.name])
runner = sys.modules["basicly_tracker_kit_git_runner"]
verb = runner._verb
inside("git_runner", "run", lambda args, *a, **k: "git " + verb(args))
for module, name, label in (
    ("vault_record", "_lines", "read the whole shared file and its sum"),
    ("vault_record", "_check", "check the form of the whole shared file"),
    ("vault_record", "_read", "find the record"),
    ("vault_clone", "valid_events", "parse the whole shared file"),
    ("vault_clone", "valid_ids", "read the id list"),
    ("vault_clone", "_verdicts", "check new commits"),
    ("vault_clone", "durable", "write to disk"),
    ("vault_shapes", "first_parent_entries", "list the commits"),
    ("vault_share", "prune", "shorten the queue"),
    ("vault_queue", "write", "queue the event"),
    ("vault_fold", "fold", "fold"),
):
    inside(module, name, label)
lock = sys.modules["basicly_tracker_kit_events"].LedgerLock
def lock_name(self, *a):
    text = " ".join(str(v) for v in vars(self).values())
    which = "fetch" if "fetch" in text else "share" if "share" in text else "other"
    return "wait " + which + " lock"
lock.acquire = traced(lock.acquire, lock_name)
time.sleep = traced(time.sleep, "sleep")
turn(); stack[-1] = "command"
code = 1
try:
    code = kit.main()
except SystemExit as done:
    code = done.code
finally:
    turn()
    note = {"boot": boot_wall, "wall": wall, "cpu": cpu, "calls": calls, "missing": missing,
            "cpu_all": used(), "code": code, "argv": sys.argv[1:2]}
    with open(os.path.join(os.environ["SPLIT_OUT"], str(os.getpid()) + ".json"), "w") as out:
        json.dump(note, out)
sys.stdout.flush()
sys.exit(code)
"""


class SplitBench(tracker_speed.Bench):
    split = False

    def kit(self, verb, *argv, starter=()):
        if self.split and not starter:
            starter = [sys.executable, "-c", SPLIT]
            command = [*starter, str(self.cli), verb, ".basicly/ledger", *argv]
            return self._start(command)
        return super().kit(verb, *argv, starter=starter)

    def _start(self, command):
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
            said = child.stdout.read()
            code = child.wait()
        return tracker_speed.Ended(code, round(time.monotonic() - started, 3), said)


def table(folder: Path, title: str, took: list[float]) -> None:
    notes = [json.loads(path.read_text()) for path in folder.glob("*.json")]
    walls, cpus, calls = defaultdict(list), defaultdict(float), defaultdict(int)
    for note in notes:
        for name, value in note["wall"].items():
            walls[name].append(value)
            cpus[name] += note["cpu"].get(name, 0.0)
            calls[name] += note["calls"].get(name, 0)
    print(
        f"\n## {title}: {len(notes)} commands, longest {max(took)} s, "
        f"median {statistics.median(took):.2f} s, exits {sorted({n['code'] for n in notes})}, "
        f"processor {sum(n['cpu_all'] for n in notes):.1f} s, missing {notes[0]['missing']}"
    )
    print(f"{'part':44}{'wall mean':>10}{'cpu sum':>9}{'calls':>7}")
    for name in sorted(walls, key=lambda n: -sum(walls[n])):
        mean = sum(walls[name]) / len(notes)
        if mean >= 0.002:
            print(f"{name:44}{mean:10.3f}{cpus[name]:9.2f}{calls[name]:7}")
    for path in folder.glob("*.json"):
        path.unlink()


def plain(title: str, ended: list[tracker_speed.Ended]) -> None:
    took = sorted(one.seconds for one in ended)
    codes = sorted({one.code for one in ended})
    lists = len({one.answer.partition("the tracker view is")[0] for one in ended})
    print(
        f"\n## plain, {title}: longest {took[-1]} s, median {statistics.median(took):.2f} s, "
        f"exits {codes}, different answers {lists}"
    )


def stored_lists(bench: SplitBench, many: int) -> None:
    calls = [("ready", "--limit", "20")] * many
    bench.split = False
    bench.kit("ready", "--limit", "20")
    plain("one stored ready", [bench.kit("ready", "--limit", "20")])
    plain("stored ready at once", bench.at_once(calls))
    bench.kit("comment", "load-00004", "--text", "a change")
    plain("ready at once directly after a change", bench.at_once(calls))
    bench.split = True


def floor(bench: SplitBench, count: int, title: str, argv: list[str]) -> None:
    started = time.monotonic()
    many = [
        subprocess.Popen(argv, env=bench.env, stdout=subprocess.DEVNULL)  # nosec B603
        for _ in range(count)
    ]
    for one in many:
        one.wait()
    print(f"floor, {count} at once, {title}: {time.monotonic() - started:.3f} s")


def main() -> int:
    if MIXED:
        os.environ |= {"PROOF_PART": "two computers", "PROOF_RECORDS": "10000", "PROOF_PLAIN": "1"}
        return importlib.import_module("release_claim_proof").main()
    records = int(os.environ.get("SPLIT_RECORDS", "10000"))
    many = int(os.environ.get("SPLIT_SESSIONS", "50"))
    with tempfile.TemporaryDirectory(prefix="tracker-split-") as name:
        root = Path(name)
        bench = SplitBench(root, tracker_speed.Size(records, many))
        out = root / "split"
        out.mkdir()
        bench.env["SPLIT_OUT"] = str(out)
        print(f"cores {os.process_cpu_count()}, records {records}")
        bench.kit("ready", "--limit", "20")
        bench.kit("comment", "load-00000", "--text", "warm")
        bench.split = True

        def alone(title, *argv):
            ended = bench.kit(*argv)
            print(ended.answer[-300:] if ended.code else "", end="")
            table(out, title, [ended.seconds])

        def together(title, calls):
            ended = bench.at_once(calls)
            table(out, title, [one.seconds for one in ended])

        alone("one claim", "claim", "load-00098", "--session", "alone")
        alone("one slow write", "update", "load-00001", "--field", "external_ref=gh-1")
        for path in bench.state.rglob("shared.at"):
            path.unlink()
        alone("one write with push", "comment", "load-00002", "--text", "push")
        alone("one write without push", "comment", "load-00003", "--text", "no push")
        bench.kit("ready", "--limit", "20")
        for path in out.glob("*.json"):
            path.unlink()
        alone("one ready", "ready", "--limit", "20")
        together("ready at once", [("ready", "--limit", "20")] * many)
        stored_lists(bench, many)
        for turn in range(2):
            base = 96 - turn * (many if many <= 40 else 46)
            calls = [
                ("claim", f"load-{base - n:05d}", "--session", f"s{turn}-{n}")
                for n in range(min(many, base + 1))
            ]
            together(f"different claims at once, round {turn + 1}", calls)
        python = sys.executable
        floor(bench, many, "python that does nothing", [python, "-c", "pass"])
        floor(bench, many, "python -S -E that does nothing", [python, "-S", "-E", "-c", "pass"])
        floor(
            bench,
            many,
            "the tracker program, help only",
            [python, str(bulk_load.KIT_CLI), "--help"],
        )
        shared = next(iter(bench.state.rglob("valid.jsonl")))
        query = root / "q.db"
        fill = (
            "import sqlite3,sys;d=sqlite3.connect(sys.argv[1]);"
            "d.execute('create table e(id text primary key,line text)');"
            "d.executemany('insert or ignore into e values(?,?)',"
            "((str(n),l) for n,l in enumerate(open(sys.argv[2]))));d.commit()"
        )
        subprocess.run([python, "-c", fill, str(query), str(shared)], check=True)  # nosec B603
        ask = (
            "import sqlite3,sys;d=sqlite3.connect(sys.argv[1]);"
            "d.execute('select line from e where id=?',('77',)).fetchall()"
        )
        floor(bench, many, "python with one database read", [python, "-c", ask, str(query)])
        floor(
            bench,
            many,
            "python that reads the shared file once",
            [python, "-c", "import sys;open(sys.argv[1],'rb').read()", str(shared)],
        )
        floor(bench, many, "git --version", ["git", "--version"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
