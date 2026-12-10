from __future__ import annotations

import argparse
import dataclasses
import importlib
import json
import os
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harness_trial_arms import arm_environment

KIT = Path(__file__).resolve().parent.parent / ".basicly/core/kit/orch"
BILLINGS = ("subscription", "console")
PROFILE = "CLAUDE_CONFIG_DIR"


def _kit(name: str) -> Any:
    if str(KIT) not in sys.path:
        sys.path.insert(0, str(KIT))
    return importlib.import_module(name)


@dataclass(frozen=True)
class Console:
    base: Path
    plan: Any
    record: str


def _refused(action: Any, *values: Any) -> Any:
    refusal = _kit("orch_lessons.log").RefusedError
    try:
        return action(*values)
    except refusal as error:
        raise ValueError(str(error)) from error


def console_billing(
    args: argparse.Namespace, trials: int, cwd: Path, environ: Mapping[str, str]
) -> Console:
    family, model, effort = args.family, args.model, args.effort
    tier, record = getattr(args, "tier", None), getattr(args, "record", None)
    if family != "claude":
        raise ValueError(f"--billing console runs Claude arms only; --family is {family}")
    if not record:
        raise ValueError("--billing console needs --record RECORD, the record the spend belongs to")
    console = _kit("orch_relay.console")
    base = _kit("orch_state.store").find(cwd, dict(environ))
    if base is None:
        raise ValueError(
            f"--billing console found no Orchestrator folder above {cwd}; run it inside the "
            "workspace that holds .orchestrator"
        )
    plan = _refused(console.plan, base, tier, None if tier else model, False)
    if (plan.model, plan.effort) != (model, effort):
        raise ValueError(
            f"the Console tier {plan.tier!r} runs {plan.model} at effort {plan.effort}, but the "
            f"trials ask for {model} at effort {effort}; pass the tier's --model and --effort"
        )
    used = _refused(console.spent, base, console.month())
    if used + plan.cap * trials > plan.budget:
        raise ValueError(
            f"console budget: {used:.4f} USD spent in {console.month()} of the "
            f"{plan.budget:.2f} USD month budget; {trials} trials may cost up to "
            f"{plan.cap * trials:.2f} USD, so no trial starts"
        )
    return Console(base, plan, record)


def refuse_profile_overrides(environments: Iterable[Mapping[str, Any]]) -> None:
    if any(PROFILE in environment for environment in environments):
        raise ValueError(f"--billing console sets {PROFILE}; an arm environment cannot set it")


def budget_arguments(billing: Console) -> tuple[str, ...]:
    return ("--max-budget-usd", f"{billing.plan.cap:g}")


def environment(billing: Console | None) -> dict[str, str | None]:
    return {PROFILE: billing.plan.place} if billing else {}


def manifest(billing: Console | None) -> dict[str, Any]:
    if billing is None:
        return {"billing": "subscription"}
    plan = billing.plan
    return {
        "billing": "console",
        "tier": plan.tier,
        "mode": plan.mode,
        "run_cap_usd": plan.cap,
        "month_budget_usd": plan.budget,
    }


def reserve(billing: Console, session: str) -> Any:
    return _refused(
        _kit("orch_relay.console").reserve, billing.base, billing.plan, billing.record, session
    )


def settle(billing: Console, held: Any, cost: Any) -> str:
    measured = not isinstance(cost, bool) and isinstance(cost, int | float)
    shown = json.dumps({"total_cost_usd": cost}) if measured else ""
    done = _kit("runner").Done(0 if measured else 1, shown, "")
    return _refused(_kit("orch_relay.console").settle, billing.base, held, done)


def bill(
    args: argparse.Namespace, spec: Any, environments: Iterable[Mapping[str, Any]], trials: int
) -> tuple[Console | None, Any]:
    if getattr(args, "billing", "subscription") != "console":
        return None, spec
    refuse_profile_overrides(environments)
    billing = console_billing(args, trials, Path.cwd(), os.environ)
    return billing, dataclasses.replace(spec, command=(*spec.command, *budget_arguments(billing)))


def run_billed(
    billing: Console | None, session: str, run: Callable[[], dict[str, Any]]
) -> dict[str, Any]:
    if billing is None:
        return run()
    held = reserve(billing, session)
    try:
        with arm_environment(environment(billing)):
            report = run()
    except BaseException:
        settle(billing, held, None)
        raise
    report["spend"] = settle(billing, held, report.get("cost"))
    return report
