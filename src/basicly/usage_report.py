from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from . import (
    run_record,
    skill_coverage,
    skill_source,
    tuning,
    ui,
    usage,
)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence


def _census_text(counts: dict[str, int]) -> str:
    return ", ".join(f"{count} {name}" for name, count in counts.items()) or "-"


def _recommendation_cell(parameter: tuning.ParameterTuning) -> str:

    if parameter.recommendation is None:
        return f"- ({parameter.status})"
    advised = tuning.render_value(parameter.recommendation)
    return f"{advised} ({parameter.status}, n={parameter.samples})"


def _advice_line(parameter: tuning.ParameterTuning) -> str:

    unit = parameter.unit
    if parameter.recommendation is None:
        advice = f"no recommendation ({parameter.status})"
    else:
        values = sorted(item.value for item in parameter.observations)
        advice = (
            f"advised {tuning.render_value(parameter.recommendation)} {unit} from "
            f"{parameter.samples} sample(s) ({parameter.status}), observed "
            f"{tuning.render_value(values[0])}-{tuning.render_value(values[-1])} {unit}"
        )
    return (
        f"  {parameter.key}: {_shown(parameter.in_force, unit)} in force, "
        f"{advice} — {parameter.basis}."
    )


def _shown(value: float | str | None, unit: str) -> str:
    shown = value if isinstance(value, str) else tuning.render_value(value)
    return shown if shown == "off" else f"{shown} {unit}"


def cmd_tuning(_args: argparse.Namespace) -> int:

    report = tuning.tuning_report(Path.cwd())
    if report.refused:
        ui.say(
            f"tracker dispatches: unknown - the ledger was not read: {report.refused}",
            style="warn",
        )
    ui.table(
        f"Advisory parameter tuning ({report.dispatches_read} dispatch(es) read: "
        f"{_census_text(report.sources)})",
        ["parameter", "in force", "samples", "source", "outcomes", "recommendation"],
        [
            [
                parameter.key,
                _shown(parameter.in_force, parameter.unit),
                str(parameter.samples),
                _census_text(parameter.sources),
                _census_text(parameter.outcomes),
                _recommendation_cell(parameter),
            ]
            for parameter in report.parameters
        ],
    )
    ui.say(
        f"Measured past {report.min_samples} sample(s) (`[policy.sizing] "
        f"calibration_min_samples`), over the newest {report.window}.",
        style="muted",
    )
    for parameter in report.parameters:
        ui.say(_advice_line(parameter), style="muted")
        for cohort in parameter.cohorts:
            ui.say(
                f"      under {_shown(cohort.in_force, parameter.unit)}: "
                f"{cohort.samples} sample(s), "
                f"{_census_text(cohort.outcomes)} ({_census_text(cohort.sources)})",
                style="muted",
            )
        if parameter.status == tuning.SEEDED:
            ui.say(
                f"      seeded: {parameter.samples} sample(s) is under {parameter.min_samples}, "
                f"so the declared prior {tuning.render_value(parameter.prior)} "
                f"{parameter.unit} stands — it would displace the value in force "
                f"{_shown(parameter.in_force, parameter.unit)}.",
                style="warn",
            )
    ui.say(
        "This report changed nothing. A tuner proposes and a human or a gate disposes: "
        "apply a recommendation by editing basicly.toml yourself.",
        style="ok",
    )
    return 0


_UNRESOLVED_ROWS = 15


def cmd_report(_args: argparse.Namespace) -> int:
    repo_root = Path.cwd()
    skills = skill_source.discover_skills(repo_root)
    slugs = [skill.slug for skill in skills]
    commands = usage.catalog_commands(skill.instructions for skill in skills)
    report = usage.build_report(repo_root, slugs, commands)
    if report is None:
        ui.say(
            f"No usage data at {usage.USAGE_FILE} — the tool-usage hook has not "
            "recorded anything in this repo yet.",
            style="warn",
        )
        return 0

    if report.tools:
        ui.table(
            f"Terminal tools ({len(report.tools)})",
            ["tool", "count", "last used"],
            [[e.name, str(e.count), e.last_used] for e in report.tools],
        )
    if report.unresolved:
        shown = report.unresolved[:_UNRESOLVED_ROWS]
        dropped = len(report.unresolved) - len(shown)
        suffix = f", {dropped} lower-count rows not shown" if dropped else ""
        ui.table(
            f"Unresolved heads ({len(report.unresolved)}, "
            f"{sum(e.count for e in report.unresolved)} recorded{suffix}) — no command "
            "of this name resolves here: parser misses, or tools absent from this "
            "checkout. Neither used nor unused",
            ["head", "count", "last used"],
            [[e.name, str(e.count), e.last_used] for e in shown],
        )
    if report.skills:
        ui.table(
            f"Skills ({len(report.skills)})",
            ["skill", "count", "last used"],
            [[e.name, str(e.count), e.last_used] for e in report.skills],
        )
    if report.never_used_skills:
        _say_never_invoked(repo_root, report.never_used_skills)
    else:
        ui.say("Every catalog skill has recorded usage.", style="ok")
    return 0


def _say_never_invoked(repo_root: Path, names: Sequence[str]) -> None:

    split = skill_coverage.partition_never_invoked(repo_root, names)
    ui.say(
        f"Never invoked through the Skill tool ({len(names)}). Not a culling list: the "
        "counter cannot see a body the dispatch brief injects.",
        style="muted",
    )
    for label, group in (
        ("delivered by a dispatch, never self-invoked", split.delivered),
        ("unreachable - no role declares them and no `covers:` block matches", split.unreachable),
    ):
        if group:
            ui.say(f"  {label} ({len(group)}): " + ", ".join(group), style="muted")


UNLABELLED = "unlabelled"


def cmd_outcomes(_args: argparse.Namespace) -> int:

    records = run_record.load_run_records(Path.cwd()) or {}
    counts = Counter(
        entry.get("outcome") or UNLABELLED for runs in records.values() for entry in runs
    )
    total = sum(counts.values())
    if not total:
        ui.say(
            f"No run records at {run_record.RUN_RECORDS_FILE} — no dispatch has been "
            "recorded in this repo yet.",
            style="warn",
        )
        return 0

    ui.table(
        f"Dispatch outcomes ({total} records over {sum(1 for r in records.values() if r)} beads)",
        ["outcome", "count", "share"],
        [[name, str(n), f"{n / total:.0%}"] for name, n in counts.most_common()],
    )
    failed = counts.get(run_record.FAILED, 0)
    ui.say(f"failure rate {failed}/{total} = {failed / total:.1%}")
    ui.say("dispatch outcomes only: no record here says whether a lane reached a result")
    return 0
