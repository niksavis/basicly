from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("tag", ["v0.60.0", "v0.61.0"])
def test_a_released_engine_writes_through_the_current_kit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: str
) -> None:
    scripts = Path(__file__).resolve().parents[1] / ".scripts"
    monkeypatch.syspath_prepend(str(scripts))
    proof = importlib.import_module("tracker_engine_compat")
    ledger_proof = importlib.import_module("check_tracker_ledger_compat")
    engine = tmp_path / "released-engine"
    proof._engine(tag, engine)
    env = ledger_proof.environment(tmp_path)
    repository = tmp_path / "repository"
    repository.mkdir()
    ledger_proof.checked(["git", "init", "-q", "-b", "main"], repository, env=env)
    ledger_proof.copy_kit(ledger_proof.ROOT / ledger_proof.KIT, repository / ledger_proof.KIT)

    done = ledger_proof.run(
        [sys.executable, str(scripts / "tracker_engine_compat.py"), "--worker", str(repository)],
        repository,
        dict(env, PYTHONPATH=str(engine / "src")),
    )

    assert done.returncode == 0, done.stdout + done.stderr
    report = json.loads(done.stdout)
    assert report["engine_version"] == tag.removeprefix("v")
    assert [row["argv"][0] for row in report["calls"] if not row["read"]] == [
        "create",
        "create",
        "dep",
        "dep",
        "gate",
        "comments",
        "update",
        "review",
        "update",
        "confirm",
        "close",
    ]
