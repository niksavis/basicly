from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from tests.test_kit_vault_cli_wiring import LEDGER, _configure, cli
from tests.test_kit_vault_lifecycle import CRITERION, TRIGGER, _confirm, _review
from tests.test_kit_vault_share import bare

__all__ = ["bare"]


def _clean() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _machine_env(tmp_path: Path, name: str, holder: str) -> dict[str, str]:
    return {
        **_clean(),
        "AI_AGENT": "fixture",
        "BASICLY_TRACKER_STATE": str(tmp_path / name / "state"),
        "BASICLY_TRACKER_SESSION": f"session-{name}",
        "BASICLY_HOLDER": holder,
    }


def _clone_repo(tmp_path: Path, name: str, vault: Path) -> Path:
    root = tmp_path / name / "repo"
    (root / LEDGER).mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], env=_clean(), check=True)
    _configure(root, vault)
    return root


def _as(root: Path, env: dict[str, str], *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(cli.__file__), *argv],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _lifecycle(root: Path, env: dict[str, str], tag: str, count: int) -> list:
    runs: list = []

    def step(*argv: str) -> dict[str, Any]:
        done = _as(root, env, *argv)
        runs.append(done)
        return json.loads(done.stdout) if done.returncode == 0 and done.stdout else {}

    review = _review()
    confirm = _confirm(review)
    for n in range(count):
        made = step(
            "create",
            LEDGER,
            "--title",
            f"{tag} task {n}",
            "--field",
            "issue_type=task",
            "--description",
            TRIGGER,
            "--acceptance",
            CRITERION,
        )
        record = made.get("record", "")
        step("claim", record)
        step("comment", LEDGER, record, f"{tag} note {n}")
        step("review", LEDGER, record, "--evidence", json.dumps(review))
        step("confirm", LEDGER, record, "--evidence", json.dumps(confirm))
        step("close", LEDGER, record, "--reason", f"{tag} done {n}")
    step("sync", "--vault", str(env["BASICLY_VAULT"]))
    return runs


def _shown_problems(runs: list) -> list[str]:
    words = ("conflict", "fatal:", "Traceback", "CONFLICT")
    return [
        f"{done.args[2:]} exit {done.returncode}: {done.stdout}{done.stderr}"
        for done in runs
        if done.returncode != 0 or any(word in done.stdout + done.stderr for word in words)
    ]


def test_two_clones_write_concurrent_lifecycles_and_every_write_lands_after_both_sync(
    tmp_path: Path, bare: Path
) -> None:
    count = 3
    machines = {
        name: (_clone_repo(tmp_path, name, bare), _machine_env(tmp_path, name, f"holder {name}"))
        for name in ("alpha", "beta")
    }
    for _root, env in machines.values():
        env["BASICLY_VAULT"] = str(bare)
    start = threading.Barrier(len(machines))
    results: dict[str, list] = {}

    def work(name: str) -> None:
        root, env = machines[name]
        start.wait(timeout=30)
        results[name] = _lifecycle(root, env, name, count)

    threads = [threading.Thread(target=work, args=(name,)) for name in machines]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(240)

    assert set(results) == set(machines)
    assert _shown_problems([done for runs in results.values() for done in runs]) == []
    reader_root = _clone_repo(tmp_path, "reader", bare)
    reader = _machine_env(tmp_path, "reader", "reader")
    for root, env in [*machines.values(), (reader_root, reader)]:
        synced = _as(root, env, "sync", "--vault", str(bare))
        assert synced.returncode == 0, synced.stdout + synced.stderr
        listed = _as(root, env, "list", LEDGER, "--status", "closed")
        assert listed.returncode == 0, listed.stdout + listed.stderr
        titles = {
            row["fields"]["title"]: row["record"] for row in json.loads(listed.stdout)["records"]
        }
        expected = {f"{name} task {n}" for name in machines for n in range(count)}
        assert expected <= set(titles), titles
        for name in machines:
            for n in range(count):
                shown = json.loads(
                    _as(root, env, "show", LEDGER, titles[f"{name} task {n}"]).stdout
                )
                assert shown["status"] == "closed", shown
                assert f"{name} note {n}" in [row["text"] for row in shown["comment_log"]]
                assert shown["fields"].get("process_confirmation"), shown


def test_two_holders_race_for_one_record_and_the_second_is_refused_by_name(
    tmp_path: Path, bare: Path
) -> None:
    machines = {
        name: (_clone_repo(tmp_path, name, bare), _machine_env(tmp_path, name, f"holder {name}"))
        for name in ("alpha", "beta")
    }
    alpha_root, alpha = machines["alpha"]
    made = _as(
        alpha_root,
        alpha,
        "create",
        LEDGER,
        "--title",
        "One contested task",
        "--field",
        "issue_type=task",
        "--description",
        TRIGGER,
        "--acceptance",
        CRITERION,
    )
    record = json.loads(made.stdout)["record"]
    shared = _as(alpha_root, alpha, "sync", "--vault", str(bare))
    assert shared.returncode == 0, shared.stdout + shared.stderr
    start = threading.Barrier(len(machines))
    answers: dict[str, subprocess.CompletedProcess] = {}

    def claim(name: str) -> None:
        root, env = machines[name]
        start.wait(timeout=30)
        answers[name] = _as(root, env, "claim", record)

    threads = [threading.Thread(target=claim, args=(name,)) for name in machines]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)

    codes = {name: done.returncode for name, done in answers.items()}
    assert sorted(codes.values()) == [0, 3], {n: d.stdout + d.stderr for n, d in answers.items()}
    winner = next(name for name, code in codes.items() if code == 0)
    loser = next(name for name, code in codes.items() if code == 3)
    refused = json.loads(answers[loser].stdout)
    assert refused["record"] == record
    assert refused["holder"]["name"] == f"holder {winner}", refused
    assert refused["next"], refused


def _cut_off(vault: Path, aside: Path) -> None:
    aside.mkdir()
    for part in ("objects", "refs", "HEAD"):
        (vault / part).rename(aside / part)


def _offline_sync(tmp_path: Path, bare: Path, *, queued: bool) -> subprocess.CompletedProcess:
    root = _clone_repo(tmp_path, "alpha", bare)
    env = _machine_env(tmp_path, "alpha", "holder alpha")
    made = _as(
        root,
        env,
        "create",
        LEDGER,
        "--title",
        "An offline task",
        "--field",
        "issue_type=task",
        "--description",
        TRIGGER,
        "--acceptance",
        CRITERION,
    )
    record = json.loads(made.stdout)["record"]
    _cut_off(bare, tmp_path / "aside")
    if queued:
        noted = _as(root, env, "comment", LEDGER, record, "an offline note")
        assert noted.returncode == 0, noted.stdout + noted.stderr
    return _as(root, env, "sync", "--vault", str(bare), "--urgent", "--deadline", "5")


def test_an_offline_sync_with_an_empty_queue_names_the_failed_fetch_and_exits_1(
    tmp_path: Path, bare: Path
) -> None:
    started = time.monotonic()
    done = _offline_sync(tmp_path, bare, queued=False)

    assert time.monotonic() - started < 15
    assert done.returncode == 1, done.stdout + done.stderr
    refused = json.loads(done.stdout)["refused"]
    assert "could not fetch the vault head" in refused
    assert "0 events stay queued" in refused


def test_an_offline_sync_with_queued_writes_names_the_queue_and_exits_1(
    tmp_path: Path, bare: Path
) -> None:
    started = time.monotonic()
    done = _offline_sync(tmp_path, bare, queued=True)

    assert time.monotonic() - started < 15
    assert done.returncode == 1, done.stdout + done.stderr
    assert "1 events stay queued" in json.loads(done.stdout)["refused"]
