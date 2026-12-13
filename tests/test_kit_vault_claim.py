from __future__ import annotations

import importlib.util
import itertools
import json
import os
import shlex
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.conftest import VAULT_TEST_HOLDER as HOLDER
from tests.test_kit_vault_share import _machine, _share, bare

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"
__all__ = ["bare"]


def _load(name: str, file_name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, KIT / file_name)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


vault_claim = _load("basicly_tracker_kit_vault_claim", "vault_claim.py")
cli = _load("tracker_cli_vault_claim", "cli.py")
vault_queue = vault_claim.vault_queue
git_runner = vault_claim.git_runner


def _ask(clone: Any, state: Path, session: str, record: str = "acme-a1b2", **kw: Any) -> Any:
    return vault_claim.Ask(clone, state, record, session, time.time, **{"name": HOLDER, **kw})


def _queued(clone: Any) -> list[dict]:
    return vault_queue.pending(clone.folder / vault_queue.QUEUE_NAME)


def test_a_claim_lands_with_exit_0_and_the_same_session_again_gets_7(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    first = vault_claim.claim(_ask(clone, state, "s1"))
    again = vault_claim.claim(_ask(clone, state, "s1"))

    assert first["exit"] == vault_claim.LANDED
    assert again["exit"] == vault_claim.YOURS
    assert _queued(clone) == []


def test_a_record_held_elsewhere_exits_3_with_no_push_and_names_the_take_command(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    vault_claim.claim(_ask(clone, state, "s1"))
    before = git_runner.run(["rev-parse", "main"], bare).strip()

    shown = vault_claim.claim(_ask(clone, state, "s2"))

    assert shown["exit"] == vault_claim.LOST
    assert "--take" in shown["next"]
    assert git_runner.run(["rev-parse", "main"], bare).strip() == before


@pytest.mark.parametrize(("session", "record"), [("", "acme-a1b2"), ("s1", ""), ("s1", "--x")])
def test_a_missing_session_or_record_exits_1_with_the_fix(
    tmp_path: Path, bare: Path, session: str, record: str
) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    shown = vault_claim.claim(_ask(clone, state, session, record))

    assert shown["exit"] == vault_claim.FIX
    assert shown["fix"]


def test_an_unanswered_fetch_exits_5_queues_nothing_and_prints_the_command(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    def silent(args: list[str], cwd: Path, **options: Any) -> str:
        if args[0] == "fetch":
            raise git_runner.GitTimeoutError("git fetch did not finish within 5 s")
        return git_runner.run(args, cwd, **options)

    shown = vault_claim.claim(_ask(clone, state, "s1", runner=silent))

    assert shown["exit"] == vault_claim.UNREACHABLE
    assert shown["check"].startswith("git fetch ")
    assert _queued(clone) == []


def test_an_internal_error_exits_6_with_a_log_and_no_traceback(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    def broken(args: list[str], cwd: Path, **options: Any) -> str:
        if args[0] == "fetch":
            raise RuntimeError("boom")
        return git_runner.run(args, cwd, **options)

    shown = vault_claim.claim(_ask(clone, state, "s1", runner=broken))

    assert shown["exit"] == vault_claim.INTERNAL
    assert "Traceback" not in json.dumps(shown)
    assert "RuntimeError: boom" in Path(str(shown["log"])).read_text(encoding="utf-8")
    assert "sync" in shown["next"]


def test_every_git_call_gets_only_the_time_that_remains(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    timeouts: list[tuple[str, float]] = []
    elapsed = [0.0]

    def slow(args: list[str], cwd: Path, **options: Any) -> str:
        verb = "push" if "push" in args else args[0]
        timeouts.append((verb, float(options.get("timeout", 0))))
        if args[0] == "fetch":
            elapsed[0] += 0.5
        return git_runner.run(args, cwd, **options)

    shown = vault_claim.claim(
        _ask(clone, state, "s1", runner=slow), deadline=4.0, ticks=lambda: elapsed[0]
    )

    assert shown["exit"] == vault_claim.LANDED
    probe = next(t for name, t in timeouts if name == "fetch")
    later = [t for name, t in timeouts if name == "push"]
    assert probe <= vault_claim.PROBE
    assert all(t <= 4.0 for _name, t in timeouts)
    assert later and all(t < 3.6 for t in later)


def test_a_claim_out_of_time_before_the_fetch_exits_5_and_does_not_fetch(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    verbs: list[str] = []
    elapsed = [0.0]

    def stalled(args: list[str], cwd: Path, **options: Any) -> str:
        verbs.append(args[0])
        out = git_runner.run(args, cwd, **options)
        elapsed[0] = 5.0
        return out

    shown = vault_claim.claim(
        _ask(clone, state, "s1", runner=stalled), deadline=4.0, ticks=lambda: elapsed[0]
    )

    assert shown["exit"] == vault_claim.UNREACHABLE
    assert verbs == ["init"]
    assert _queued(clone) == []


@pytest.mark.parametrize("fetch_s", [0.0, 1.2], ids=["fast-runner", "slow-runner"])
def test_a_claim_past_its_deadline_exits_4_and_names_the_share_and_the_claim(
    tmp_path: Path, bare: Path, fetch_s: float
) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    def refusing(args: list[str], cwd: Path, **options: Any) -> str:
        if "push" in args:
            raise git_runner.GitCommandError("push", 1, "rejected")
        options["timeout"] = git_runner.DEFAULT_TIMEOUT
        if args[0] == "fetch" and fetch_s > options["timeout"]:
            raise git_runner.GitTimeoutError("the fetch outlived its timeout")
        return git_runner.run(args, cwd, **options)

    reads = itertools.count()

    def stepping() -> float:
        return next(reads) * 0.05

    shown = vault_claim.claim(
        _ask(clone, state, "s1", runner=refusing), ticks=stepping, deadline=1.0
    )

    assert shown["exit"] == vault_claim.UNSETTLED
    assert shown["next"] == [
        f"sync --vault {clone.url}",
        f"claim acme-a1b2 --vault {clone.url}",
    ]
    assert len(_queued(clone)) == 1


def test_claim_vault_through_the_cli_exits_0_then_3_naming_take(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["claim", "demo-a1b2", "--vault", str(bare), "--state", str(tmp_path / "s")]

    first = cli.main([*base, "--session", "s1"])
    capsys.readouterr()
    second = cli.main([*base, "--session", "s2"])
    shown = json.loads(capsys.readouterr().out)

    steps = [shlex.split(step) for step in shown["next"].split(", then ")]
    ran = []
    for argv in steps:
        ran.append(cli.main([*argv, "--state", str(tmp_path / "s"), "--session", "s2"]))
        capsys.readouterr()
    clone = vault_claim.vault_clone.locate(tmp_path / "s", str(bare))

    assert (first, second) == (0, 3)
    assert [argv[:3] for argv in steps] == [
        ["unassign", "demo-a1b2", "--take"],
        ["claim", "demo-a1b2", "--vault"],
    ]
    assert shown["next"] in shown["refused"]
    assert ran == [0, 0]
    assert vault_claim.holder(clone, "demo-a1b2")[1] == "s2"


def test_proof_t_exclusive_ten_sessions_claim_one_record_and_exactly_one_wins(
    tmp_path: Path, bare: Path
) -> None:
    states = [tmp_path / "machines" / "big"] * 8 + [tmp_path / "machines" / f"m{n}" for n in (1, 2)]
    procs = [
        subprocess.Popen(
            [
                sys.executable,
                str(KIT / "cli.py"),
                "claim",
                "acme-a1b2",
                "--vault",
                str(bare),
                "--state",
                str(state),
                "--session",
                f"s{n}",
            ],
            stdout=subprocess.PIPE,
            text=True,
            env={**os.environ},
        )
        for n, state in enumerate(states)
    ]
    for proc in procs:
        proc.communicate(timeout=120)

    codes = Counter(proc.returncode for proc in procs)
    assert codes == Counter({0: 1, 3: 9})


def test_proof_t_urgent_retry_no_claim_gives_up_before_13_attempts_while_time_remains(
    tmp_path: Path, bare: Path
) -> None:
    machines = [_machine(tmp_path, bare, f"m{n:02d}") for n in range(13)]
    results: list[tuple[int, int, float]] = []

    def run(n: int) -> None:
        clone, state = machines[n]
        pushes: list[int] = []

        def latent(args: list[str], cwd: Path, **options: Any) -> str:
            if "push" in args:
                pushes.append(1)
                time.sleep(0.15)
            return git_runner.run(args, cwd, **options)

        started = time.monotonic()
        shown = vault_claim.claim(_ask(clone, state, f"s{n}", f"r-{n}", runner=latent), deadline=30)
        results.append((int(shown["exit"]), len(pushes), time.monotonic() - started))

    threads = [threading.Thread(target=run, args=(n,)) for n in range(13)]
    for thread in threads:
        thread.start()
        time.sleep(1 / 13)
    for thread in threads:
        thread.join(120)

    assert len(results) == 13
    assert all(code == 0 or attempts >= 13 or spent >= 30 for code, attempts, spent in results)
    assert Counter(code for code, _a, _s in results) == Counter({0: 13})


def test_proof_t_claim_burst_at_one_tenth_scale_answers_in_time_and_settles(
    tmp_path: Path, bare: Path
) -> None:
    deadline, stall = 3.0, 4.0
    machines = [_machine(tmp_path, bare, f"m{n:02d}") for n in range(13)]
    answers: list[tuple[int, float]] = []
    stalled = threading.Event()

    def run(n: int) -> None:
        clone, state = machines[n]

        def maybe_stalled(args: list[str], cwd: Path, **options: Any) -> str:
            if n == 0 and args[0] == "fetch" and not stalled.is_set():
                stalled.set()
                time.sleep(min(stall, float(options.get("timeout", stall))))
                raise git_runner.GitTimeoutError("git fetch did not finish")
            return git_runner.run(args, cwd, **options)

        started = time.monotonic()
        ask = _ask(clone, state, f"s{n}", runner=maybe_stalled)
        shown = vault_claim.claim(ask, deadline=deadline)
        answers.append((int(shown["exit"]), time.monotonic() - started))

    threads = [threading.Thread(target=run, args=(n,)) for n in range(13)]
    for thread in threads:
        thread.start()
        time.sleep(1 / 13)
    for thread in threads:
        thread.join(60)
    for clone, state in machines:
        if _queued(clone):
            _share(clone, state)
    holders = {vault_claim.holder(clone, "acme-a1b2") for clone, _state in machines}

    assert len(answers) == 13
    assert all(spent <= deadline + 1.0 for _code, spent in answers)
    assert len(holders) == 1
    assert None not in holders
    assert all(code in (0, 3, 4) for code, _spent in answers)
    assert sum(1 for code, _spent in answers if code == 0) <= 1


def test_an_uncontended_claim_fetches_once_and_never_probes_with_ls_remote(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    verbs: list[str] = []

    def counting(args: list[str], cwd: Path, **options: Any) -> str:
        verbs.append("push" if "push" in args else args[0])
        return git_runner.run(args, cwd, **options)

    shown = vault_claim.claim(_ask(clone, state, "s1", runner=counting))

    assert shown["exit"] == vault_claim.LANDED
    assert verbs.count("fetch") == 1
    assert "ls-remote" not in verbs
    assert verbs.count("push") == 1


_HOLDER = (
    "import importlib.util, sys, time; "
    "spec = importlib.util.spec_from_file_location('ev', sys.argv[1]); "
    "ev = importlib.util.module_from_spec(spec); sys.modules['ev'] = ev; "
    "spec.loader.exec_module(ev); "
    "ev.LedgerLock(sys.argv[2]).acquire(); print('held', flush=True); time.sleep(120)"
)


def _hold_share_lock(clone: Any) -> subprocess.Popen[str]:
    clone.folder.mkdir(parents=True, exist_ok=True)
    lock = clone.folder / vault_claim.vault_share.SHARE_LOCK
    proc = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, str(KIT / "events.py"), str(lock)],
        stdout=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    assert proc.stdout.readline().strip() == "held"
    return proc


def test_a_lone_claim_never_waits_for_a_window(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "m")

    shown = vault_claim.claim(_ask(clone, state, "s1"))

    assert shown["exit"] == vault_claim.LANDED
    assert shown["joined"] is False


def test_a_joined_claim_takes_over_when_the_sharing_process_dies(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    vault_claim.vault_clone.fetch(clone, clock=time.time)
    holder = _hold_share_lock(clone)
    answers: list[tuple[dict, float]] = []

    def claim() -> None:
        started = time.monotonic()
        answers.append((
            vault_claim.claim(_ask(clone, state, "s2", "r-joined"), deadline=10),
            time.monotonic() - started,
        ))

    thread = threading.Thread(target=claim)
    thread.start()
    time.sleep(1.0)
    holder.kill()
    holder.wait(10)
    thread.join(20)

    shown, spent = answers[0]
    landed = Counter(_ids_of(bare, "r-joined"))
    assert shown["exit"] == vault_claim.LANDED
    assert shown["joined"] is True
    assert spent < 10
    assert sum(landed.values()) == 1


def test_a_joined_claim_takes_over_without_the_lock_when_the_holder_stalls(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    vault_claim.vault_clone.fetch(clone, clock=time.time)
    holder = _hold_share_lock(clone)
    try:
        started = time.monotonic()
        shown = vault_claim.claim(_ask(clone, state, "s2", "r-stalled"), deadline=12)
        spent = time.monotonic() - started
    finally:
        holder.kill()
        holder.wait(10)

    assert shown["exit"] == vault_claim.LANDED
    assert vault_claim.STALL <= spent < 12
    assert sum(Counter(_ids_of(bare, "r-stalled")).values()) == 1


def test_the_takeover_reserve_is_the_floor_until_a_takeover_is_recorded(tmp_path: Path) -> None:
    folder = tmp_path / "clone"
    folder.mkdir()
    recorded = folder / vault_claim.TAKEOVER_NAME

    floor = vault_claim.takeover_reserve(folder)
    recorded.write_text("2.0\n", encoding="utf-8")
    measured = vault_claim.takeover_reserve(folder)
    recorded.write_text("not a number\n", encoding="utf-8")
    unreadable = vault_claim.takeover_reserve(folder)

    assert floor == vault_claim.TAKEOVER_FLOOR
    assert measured == vault_claim.TAKEOVER_MARGIN * 2.0
    assert unreadable == vault_claim.TAKEOVER_FLOOR


def _ids_of(bare: Path, record: str) -> list[str]:
    shapes = vault_claim.vault_clone.vault_shapes
    events = shapes.valid_events(shapes.check(bare, "main"))
    return [str(e["id"]) for e in events if e.get("kind") == "claim" and e.get("record") == record]
