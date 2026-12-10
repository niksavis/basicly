from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
from typing import Any

import pytest

MODEL = "claude-sonnet-5-5"


def load_driver(monkeypatch: pytest.MonkeyPatch) -> Any:
    scripts = Path(__file__).resolve().parents[1] / ".scripts"
    monkeypatch.syspath_prepend(str(scripts))
    spec = importlib.util.spec_from_file_location(
        "eval_harness_trials", scripts / "eval_harness_trials.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.runner, "adapter_version", lambda _spec: "fixture-version")
    return module


def arguments(tmp_path: Path) -> argparse.Namespace:
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"files": {"AGENTS.md": "Follow the task."}}))
    cases = tmp_path / "cases.json"
    check = ["{python}", "-c", "pass"]
    case = {"id": "control", "prompt": "fixture", "files": {"value.txt": "x"}, "check": check}
    cases.write_text(json.dumps({"cases": [case]}))
    return argparse.Namespace(
        arm=[f"before={snapshot}", f"after={snapshot}"],
        cases=cases,
        case=None,
        seed=17,
        effort="medium",
        output=tmp_path / "output",
        timeout=10,
    )


def report(identity: dict[str, str], case: dict[str, Any], cost: float | None) -> dict[str, Any]:
    shown = {"outcome": "passed", "duration_s": 1.0, "tokens": 10, "cost": cost}
    return {**identity, "case": case["id"], **shown}


def orchestrator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str = "profile") -> Path:
    base = tmp_path / "orchestrator"
    profile = tmp_path / "console-profile"
    settings = tmp_path / "console-settings.json"
    base.mkdir()
    profile.mkdir()
    settings.write_text("{}", encoding="utf-8")
    config = {
        "settings": str(settings),
        "profile": str(profile),
        "run_cap_usd": 3,
        "month_budget_usd": 100,
        "tiers": {"sonnet": {"model": MODEL, "effort": "medium", "mode": mode}},
    }
    (base / "console.json").write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("ORCH_STATE_ROOT", str(base))
    monkeypatch.delenv("CLAUDE_CODE_EFFORT_LEVEL", raising=False)
    return base


def billed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **given: Any) -> tuple[Any, Any]:
    module = load_driver(monkeypatch)
    args = arguments(tmp_path)
    values = {"dry_run": False, "family": "claude", "model": MODEL, "repetitions": 1}
    values |= {"billing": "console", "tier": "sonnet", "record": "app-x1", **given}
    for name, value in values.items():
        setattr(args, name, value)
    return module, args


def no_dispatch(module: Any, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    calls: list[Any] = []
    monkeypatch.setattr(module, "execute_trial", lambda *a, **_k: calls.append(a))
    return calls


def test_console_billing_without_a_console_config_is_refused_before_any_arm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    (base / "console.json").unlink()
    module, args = billed(tmp_path, monkeypatch)
    calls = no_dispatch(module, monkeypatch)
    with pytest.raises(ValueError, match="no Console config at"):
        module.run_batch(args)
    assert calls == []
    assert not args.output.exists()


def test_console_billing_runs_each_arm_in_the_profile_and_settles_its_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    module, args = billed(tmp_path, monkeypatch)
    seen: list[tuple[str | None, tuple[str, ...]]] = []

    def trial(spec: Any, case: dict[str, Any], _d: Path, identity: dict[str, str], **_k: Any):
        seen.append((os.environ.get("CLAUDE_CONFIG_DIR"), spec.command))
        return report(identity, case, 0.42)

    monkeypatch.setattr(module, "execute_trial", trial)
    reports = module.run_batch(args)
    assert [place for place, _ in seen] == [str(tmp_path / "console-profile")] * 2
    assert all(command[-2:] == ("--max-budget-usd", "3") for _, command in seen)
    entries = [json.loads(line) for line in (base / "spend.jsonl").read_text().splitlines()]
    assert sorted(entry["state"] for entry in entries) == ["pending"] * 2 + ["settled"] * 2
    settled = [entry for entry in entries if entry["state"] == "settled"]
    assert [entry["cost_usd"] for entry in settled] == [0.42, 0.42]
    assert all(entry["record"] == "app-x1" and not entry["estimated"] for entry in settled)
    assert all("0.420000 USD this run (measured)" in shown["spend"] for shown in reports)
    experiment = json.loads((args.output / "experiment.json").read_text())
    assert experiment["billing"]["billing"] == "console"


def test_an_arm_without_a_cost_is_charged_the_run_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    module, args = billed(tmp_path, monkeypatch)
    monkeypatch.setattr(
        module, "execute_trial", lambda _s, case, _d, identity, **_k: report(identity, case, None)
    )
    module.run_batch(args)
    entries = [json.loads(line) for line in (base / "spend.jsonl").read_text().splitlines()]
    settled = [entry for entry in entries if entry["state"] == "settled"]
    assert [(entry["cost_usd"], entry["estimated"]) for entry in settled] == [(3, True)] * 2


@pytest.mark.parametrize(
    ("spent", "given", "message"),
    [
        (95.0, {}, "2 trials may cost up to 6.00 USD, so no trial starts"),
        (0.0, {"model": "claude-opus-5-5", "tier": None}, "is not allowed by the Console config"),
        (0.0, {"effort": "high"}, "runs claude-sonnet-5-5 at effort medium"),
        (0.0, {"record": None}, "needs --record RECORD"),
        (0.0, {"family": "codex"}, "runs Claude arms only"),
    ],
)
def test_a_console_run_past_the_budget_or_off_the_tier_is_refused_before_any_arm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    spent: float,
    given: dict[str, Any],
    message: str,
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    if spent:
        month = datetime.datetime.now(datetime.UTC).strftime("%Y-%m")
        entry = {"id": "a", "cost_usd": spent, "month": month}
        (base / "spend.jsonl").write_text(json.dumps(entry) + "\n", encoding="utf-8")
    module, args = billed(tmp_path, monkeypatch, **given)
    calls = no_dispatch(module, monkeypatch)
    with pytest.raises(ValueError, match=message):
        module.run_batch(args)
    assert calls == []
    assert not args.output.exists()


def test_a_bare_console_tier_is_refused_because_arms_need_hooks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    orchestrator(tmp_path, monkeypatch, mode="bare")
    module, args = billed(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="runs bare, which skips hooks"):
        module.run_batch(args)
    assert not args.output.exists()


def test_without_billing_the_runner_writes_no_spend_and_keeps_the_session_login(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    module, args = billed(tmp_path, monkeypatch, billing="subscription")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    seen: list[str | None] = []

    def trial(_s: Any, case: dict[str, Any], _d: Path, identity: dict[str, str], **_k: Any):
        seen.append(os.environ.get("CLAUDE_CONFIG_DIR"))
        return report(identity, case, 0.1)

    monkeypatch.setattr(module, "execute_trial", trial)
    reports = module.run_batch(args)
    assert seen == [None, None]
    assert not (base / "spend.jsonl").exists()
    assert all("spend" not in shown for shown in reports)
    experiment = json.loads((args.output / "experiment.json").read_text())
    assert experiment["billing"] == {"billing": "subscription"}


def test_an_interrupted_arm_is_settled_at_the_run_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = orchestrator(tmp_path, monkeypatch)
    module, args = billed(tmp_path, monkeypatch)

    def interrupted(*_args: Any, **_kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(module, "execute_trial", interrupted)
    with pytest.raises(KeyboardInterrupt):
        module.run_batch(args)
    entries = [json.loads(line) for line in (base / "spend.jsonl").read_text().splitlines()]
    assert [(entry["state"], entry["cost_usd"]) for entry in entries] == [
        ("pending", 3),
        ("settled", 3),
    ]
