from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bulk_load
import tracker_speed

REPO = Path(os.environ.get("PROOF_REPO") or Path(__file__).resolve().parent.parent)
SESSIONS = int(os.environ.get("PROOF_SESSIONS", "50"))
RECORDS = int(os.environ.get("PROOF_RECORDS", "2000"))
PLAIN = bool(os.environ.get("PROOF_PLAIN"))
PART = os.environ.get("PROOF_PART", "all")
OLD_TAG = "v0.81.6"
LEDGER = ".basicly/ledger"
PROBLEMS: list[str] = []


def run(argv, cwd, env=None, check=True):
    done = subprocess.run(
        [str(one) for one in argv],
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if check and done.returncode:
        raise SystemExit(f"{argv} exit {done.returncode}: {done.stdout[-1500:]}")
    return done.stdout


@dataclass
class Release:
    name: str
    source: Path
    bin: Path

    @property
    def command(self):
        return [str(self.bin / "basicly-tracker")]


@dataclass
class Caller:
    name: str
    argv: list
    cwd: Path
    state: Path
    env: dict = field(repr=False, default_factory=dict)

    def call(self, verb, *rest):
        env = {**self.env, "BASICLY_TRACKER_STATE": str(self.state)}
        if "--session" in rest:
            env["BASICLY_HOLDER"] = rest[rest.index("--session") + 1]
        where = [] if verb == "sync" else [LEDGER]
        started = time.monotonic()
        done = subprocess.run(
            [*self.argv, verb, *where, *rest],
            cwd=self.cwd,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        text = done.stdout
        try:
            said = json.loads(text[text.index("{") :])
        except ValueError:
            said = {}
        return done.returncode, said, round(time.monotonic() - started, 2), text


def release(root, name, source):
    home = root / f"env-{name}"
    run(["uv", "venv", "-q", "--python", "3.14", home], root)
    if not PLAIN:
        run([sys.executable, "src/basicly/lefthook_artifacts.py", "--download"], source)
    target = ["uv", "pip", "install", "-q", "--python", home / "bin/python"]
    run([*target, source / "packages/basicly-tracker", *([] if PLAIN else [source])], root)
    return Release(name, source, home / "bin")


def base_env(root):
    env = bulk_load.child_env(os.environ)
    env |= {"HOME": str(root / "home"), "BASICLY_HOLDER": "Proof"}
    (root / "home").mkdir(exist_ok=True)
    return env


def install(rel, code, env):
    if PLAIN:
        shutil.copytree(
            rel.source / ".basicly/core/kit", code / ".basicly/core/kit", dirs_exist_ok=True
        )
        return
    path = f"{rel.bin}:{env['PATH']}"
    said = run([rel.bin / "basicly", "install"], code, {**env, "PATH": path})
    print(f"  basicly install of {rel.name}: {said.strip().splitlines()[-1][:160]}")


def same_kit(rel, code):
    left, right = rel.source / ".basicly/core/kit/tracker", code / ".basicly/core/kit/tracker"
    names = [one.name for one in left.glob("*.py")]
    return bool(names) and all(
        (right / one).is_file() and (right / one).read_bytes() == (left / one).read_bytes()
        for one in names
    )


def repository(root, name, rel, vault, env):
    code = root / name
    code.mkdir()
    run(["git", "init", "-q", "-b", "main"], code)
    run(["git", "config", "user.name", "proof"], code)
    run(["git", "config", "user.email", "proof@example.invalid"], code)
    (code / "README.md").write_text("# Proof\n", encoding="utf-8")
    run(["git", "add", "README.md"], code)
    run(["git", "commit", "-q", "-m", "start"], code)
    link = f'vault = "{vault.as_posix()}"\nprefix = "load"\n'
    (code / ".basicly-tracker.toml").write_text(link, encoding="utf-8")
    install(rel, code, env)
    if not same_kit(rel, code):
        PROBLEMS.append(f"{name}: the installed kit is not the kit of {rel.name}")
    return code


def kit(code):
    return [sys.executable, str(code / ".basicly/core/kit/tracker/cli.py")]


def landed(vault, events):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    text = run(["git", "grep", "-h", "-o", "-E", '"id": ?"[^"]+"', "main", "--"], vault, env)
    ids = [line.split('"')[3] for line in text.splitlines()]
    count = {}
    for one in ids:
        count[one] = count.get(one, 0) + 1
    return {event: count.get(event, 0) for event in events}


def stored(vault, text):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    found = subprocess.run(
        ["git", "grep", "-q", "-F", f'"{text}"', "main", "--"], cwd=vault, env=env, check=False
    )
    return found.returncode == 0


def burst(calls):
    gate = threading.Barrier(len(calls))

    def one(item):
        caller, argv = item
        gate.wait()
        return (caller, argv, *caller.call(*argv))

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(one, calls))


def holder_of(said):
    holder = said.get("holder")
    return holder.get("name") if isinstance(holder, dict) else None


def summary(ended):
    text = []
    for name in sorted({one[0].name for one in ended}):
        mine = [one for one in ended if one[0].name == name]
        codes = {}
        for one in mine:
            codes[one[2]] = codes.get(one[2], 0) + 1
        text.append(f"{name}: exits {codes}, longest {max(one[4] for one in mine)} s")
    return "; ".join(text)


def scenario(label, vault, callers, readers):
    print(f"== {label}")
    bad = []
    turn = [callers[n % len(callers)] for n in range(SESSIONS)]
    wrote = burst([
        (one, ("comment", f"load-{n:05d}", "--text", f"{label} {n}")) for n, one in enumerate(turn)
    ])
    print("  writes at once:", summary(wrote))
    tired = [
        one
        for one in wrote
        if one[2] and one[0].name == "0.81.6" and "another writer holds" in one[5]
    ]
    print(f"  writes that 0.81.6 refused after its wait of 5 s: {len(tired)}")
    bad += [
        f"write refused ({one[0].name}): {one[5][-300:]}"
        for one in wrote
        if one[2] and one not in tired
    ]

    many = burst([
        (one, ("claim", f"load-{98 - n:05d}", "--session", f"many-{n}"))
        for n, one in enumerate(turn)
    ])
    print("  different tasks:", summary(many))
    bad += [
        f"claim refused ({one[0].name}): {one[5][-300:]}"
        for one in many
        if one[2] or not one[3].get("claim")
    ]

    same = burst([
        (one, ("claim", "load-00099", "--session", f"same-{n}")) for n, one in enumerate(turn)
    ])
    print("  one task:", summary(same))
    won = [one for one in same if one[2] == 0 and one[3].get("claim")]
    if len(won) != 1:
        bad.append(f"one task has {len(won)} winners: {[one[1][3] for one in won]}")
    winner = won[0][1][3] if won else None
    print(f"  winner of the one task: {winner} with {won[0][0].name if won else None}")
    for one in same:
        if one not in won and (one[2] != 3 or holder_of(one[3]) != winner):
            bad.append(f"loser without the holder ({one[0].name}, exit {one[2]}): {one[5][-300:]}")

    for one in callers:
        code, said, _, text = one.call(
            "sync", "--vault", str(vault), "--state", str(one.state), "--urgent"
        )
        if code or said.get("pending") != 0 or said.get("quarantined"):
            bad.append(f"sync of {one.name}: {text[-300:]}")
    events = [str(e) for one in wrote if not one[2] for e in one[3].get("events", [])]
    claims = [str(one[3]["claim"]) for one in [*many, *won] if one[3].get("claim")]
    kept = [one[1][3] for one in tired if stored(vault, one[1][3])]
    if kept:
        bad.append(f"refused and stored all the same: {kept}")
    if len(set(claims)) != len(claims):
        bad.append("two answers name one claim")
    count = landed(vault, [*events, *claims])
    off = {key: value for key, value in count.items() if value != 1}
    print(f"  in the shared store exactly once: {len(count) - len(off)} of {len(count)}")
    if off:
        bad.append(f"not exactly once: {off}")

    wanted = {one[1][1]: one[1][3] for one in many if not one[2]} | {"load-00099": winner}
    for reader in readers:
        with ThreadPoolExecutor(4) as pool:
            shown = list(pool.map(lambda task, by=reader: (task, by.call("show", task)), wanted))
        wrong = {t: got[3][-200:] for t, got in shown if holder_of(got[1]) != wanted[t]}
        print(f"  {reader.name} reads the right holder: {len(shown) - len(wrong)} of {len(shown)}")
        if wrong:
            bad.append(f"{reader.name} reads another holder: {dict(list(wrong.items())[:3])}")
    PROBLEMS.extend(f"{label}: {one}" for one in bad)


def talk(old, new):
    print("== one after the other, 0.81.6 and 0.81.8")

    def step(what, caller, call, code, holder=None):
        verb, task, session = call
        got, said, _, text = caller.call(verb, task, "--session", session)
        good = got == code and (holder is None or holder_of(said) == holder)
        print(
            f"  {what}: exit {got}, holder {holder_of(said)}, {'as expected' if good else 'WRONG'}"
        )
        if not good:
            PROBLEMS.append(f"{what}: {text[-400:]}")

    for first, second, task in ((old, new, "load-00010"), (new, old, "load-00011")):
        one, two = f"a-{first.name}", f"b-{second.name}"
        step(f"{first.name} claims", first, ("claim", task, one), 0)
        step(f"{second.name} wants the held task", second, ("claim", task, two), 3, one)
        step(f"{first.name} gives it back", first, ("unassign", task, one), 0)
        step(f"{second.name} claims the free task", second, ("claim", task, two), 0)
        step(f"{first.name} wants it again", first, ("claim", task, one), 3, two)


@dataclass
class Stage:
    root: Path
    first: Path
    old: Release
    new: Release
    env: dict

    def store(self, name):
        return Path(shutil.copytree(self.first, self.root / f"vault-{name}"))

    def view(self, name, vault):
        made = []
        for rel in (self.old, self.new):
            code = self.root / "readers" / f"{name}-{rel.name}"
            shutil.copytree(rel.source / ".basicly/core/kit", code / ".basicly/core/kit")
            link = f'vault = "{vault.as_posix()}"\nprefix = "load"\n'
            (code / ".basicly-tracker.toml").write_text(link, encoding="utf-8")
            state = self.root / f"read-{name}-{rel.name}"
            made.append(
                Caller(f"a third computer with {rel.name}", kit(code), code, state, self.env)
            )
        return made

    def older_claims(self, name, code, state):
        before = Caller("0.81.6", kit(code), code, state, self.env)
        for n in range(3):
            got = before.call("claim", f"load-{n + 20:05d}", "--session", f"before-{n}")
            if got[0]:
                PROBLEMS.append(f"{name}: claim before the update: {got[3][-300:]}")

    def still_held(self, name, caller):
        for n in range(3):
            got = caller.call("claim", f"load-{n + 20:05d}", "--session", "later")
            good = got[0] == 3 and holder_of(got[1]) == f"before-{n}"
            print(f"  a claim from before the update holds: {good}")
            if not good:
                PROBLEMS.append(f"{name}: lost a claim of 0.81.6: {got[3][-300:]}")

    def alone(self, kind, entry):
        name = f"{kind}-{entry}"
        vault, state = self.store(name), self.root / f"state-{name}"
        updated = kind == "updated"
        code = repository(self.root, name, self.old if updated else self.new, vault, self.env)
        if updated:
            self.older_claims(name, code, state)
            install(self.new, code, self.env)
            if not same_kit(self.new, code):
                PROBLEMS.append(f"{name}: the update left another kit")
        argv = kit(code) if entry == "kit" else self.new.command
        caller = Caller("0.81.8", argv, code, state, self.env)
        if updated:
            self.still_held(name, caller)
        scenario(f"{kind} repository, {entry}", vault, [caller], self.view(name, vault)[1:])

    def before(self):
        vault = self.store("before")
        code = repository(self.root, "before", self.old, vault, self.env)
        caller = Caller("0.81.6", kit(code), code, self.root / "state-before", self.env)
        scenario("control: 0.81.6 alone", vault, [caller], self.view("before", vault))

    def mixed(self, where):
        name = where.replace(" ", "-")
        vault = self.store(name)
        sides = []
        for rel in (self.old, self.new):
            code = repository(self.root, f"{name}-{rel.name}", rel, vault, self.env)
            state = self.root / f"state-{name}" / (rel.name if where == "two computers" else "all")
            argv = kit(code) if where == "one computer" else rel.command
            sides.append(Caller(rel.name, argv, code, state, self.env))
        scenario(f"0.81.6 and 0.81.8 on {where}", vault, sides, self.view(name, vault))
        talk(*sides)


def prepare(root):
    source, packed = root / "source-old", root / "old.tar"
    source.mkdir()
    run(["git", "archive", "-o", packed, OLD_TAG], REPO)
    run(["tar", "-xf", packed, "-C", source], root)
    old, new = release(root, "0.81.6", source), release(root, "0.81.8", REPO)
    for rel in (old, new):
        if not PLAIN:
            print(rel.name, "installed:", run([rel.bin / "basicly", "--version"], root).strip())
    seeded = root / "seed"
    seeded.mkdir()
    first = bulk_load.make_vault(seeded)
    tracker_speed.seed(seeded, first, RECORDS)
    return Stage(root, first, old, new, base_env(root))


def main():
    sys.stdout.reconfigure(line_buffering=True)
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="claim-proof-", dir=os.environ.get("PROOF_TMP")) as t:
        stage = prepare(Path(t))
        took = time.monotonic() - began
        print(f"{RECORDS} records, {SESSIONS} processes, ready after {took:.0f} s")
        if PART.endswith(("computer", "computers")):
            stage.mixed(PART)
        if PART in ("all", "alone"):
            for kind in ("fresh", "updated"):
                for entry in ("kit", "command"):
                    stage.alone(kind, entry)
        if PART in ("all", "mixed"):
            stage.before()
            stage.mixed("one computer")
            stage.mixed("two computers")
    print(f"all in {time.monotonic() - began:.0f} s")
    print(f"PROBLEMS: {len(PROBLEMS)}")
    for one in PROBLEMS[:40]:
        print("-", one)
    return 1 if PROBLEMS else 0


if __name__ == "__main__":
    sys.exit(main())
