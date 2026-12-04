from __future__ import annotations

from pathlib import Path

import pytest

from basicly import workflow_triggers


@pytest.mark.parametrize(
    ("push", "starts"),
    [
        ("{branches: [main]}", True),
        ("{branches: ['harness/**']}", False),
        ("{branches-ignore: [main]}", False),
        ("{branches-ignore: [next]}", True),
        ("{tags: ['v*']}", False),
        ("{tags-ignore: ['v*']}", False),
        ("{branches: [main], tags: ['v*']}", True),
        ("{paths: ['site/**']}", False),
        ("{paths-ignore: ['src/**']}", False),
    ],
)
def test_a_push_to_the_base_starts_only_the_workflows_that_github_would_start(
    tmp_path: Path, push: str, starts: bool
) -> None:
    flow = tmp_path / "flow.yml"
    flow.write_text(f"name: f\non:\n  push: {push}\n", encoding="utf-8")

    trigger = workflow_triggers.read(flow, "push")

    assert trigger is not None
    assert workflow_triggers.applies(trigger, "main", ["src/app.py"]) is starts
    assert workflow_triggers.read(flow, "pull_request") is None
