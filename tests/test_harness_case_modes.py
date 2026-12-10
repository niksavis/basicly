from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.test_eval_harness_trials import arguments, load_driver

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_value_comparison_schedules_only_the_modes_a_case_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = load_driver(monkeypatch)
    args = arguments(tmp_path)
    args.family = "claude"
    payload = json.loads(args.cases.read_text())
    payload["cases"][0].update(task_setup=[], harness_setup=[], modes=["full-basicly"])
    args.cases.write_text(json.dumps(payload))
    args.arm = []
    for mode in ["plain", "full-basicly"]:
        path = tmp_path / f"{mode}.json"
        path.write_text(json.dumps({"files": {}, "mode": mode}))
        args.arm.append(f"{mode}={path}")
    module.run_batch(args)
    experiment = json.loads((args.output / "experiment.json").read_text())
    assert [entry[2] for entry in experiment["schedule"]] == ["full-basicly"] * args.repetitions
