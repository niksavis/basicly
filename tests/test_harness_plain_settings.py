from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, Any

import pytest

from basicly import runner
from tests.test_harness_trial_runner import load_trial_runner

if TYPE_CHECKING:
    from pathlib import Path

DENY = json.dumps({"permissions": {"deny": ["Edit(./protected.txt)"]}})
LOCAL = ".claude/settings.local.json"


def configure(
    workspace: Path, files: dict[str, str], declared: list[str]
) -> tuple[runner.RunnerSpec, dict[str, Any]]:
    load_trial_runner()
    arms = sys.modules["harness_trial_arms"]
    for name, text in files.items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    spec = runner.RunnerSpec("claude", command=("claude", "-p", "{prompt}"), model="claude-fixture")
    return arms.configure_value_arm(spec, "plain", workspace, {}, task_files=declared)


def test_a_plain_arm_keeps_a_declared_settings_file_that_holds_only_permissions(
    tmp_path: Path,
) -> None:
    _, conditions = configure(
        tmp_path, {LOCAL: DENY, "protected.txt": "x"}, [LOCAL, "protected.txt"]
    )
    assert conditions["mode"] == "plain"
    assert conditions["installed"] is False


@pytest.mark.parametrize(
    ("files", "declared"),
    [
        ({LOCAL: DENY}, []),
        ({LOCAL: json.dumps({"permissions": {}, "hooks": {}})}, [LOCAL]),
        ({LOCAL: "not json"}, [LOCAL]),
        ({LOCAL: json.dumps(["permissions"])}, [LOCAL]),
        ({".claude/settings.json": DENY}, []),
        ({LOCAL: DENY, ".claude/settings.json": DENY}, [LOCAL]),
        ({LOCAL: DENY, ".claude/skills/example/SKILL.md": "x"}, [LOCAL]),
        ({".claude/skills/example/SKILL.md": "x"}, [".claude/skills/example/SKILL.md"]),
        ({".claude/CLAUDE.md": "x"}, [".claude/CLAUDE.md"]),
        ({"CLAUDE.md": "x"}, ["CLAUDE.md"]),
        ({"AGENTS.md": "x"}, ["AGENTS.md"]),
        ({"AGENTS.override.md": "x"}, ["AGENTS.override.md"]),
        ({".basicly/core/policy.txt": "x"}, [".basicly/core/policy.txt"]),
        ({".agents/skills/example/SKILL.md": "x"}, [".agents/skills/example/SKILL.md"]),
    ],
)
def test_a_plain_arm_still_refuses_every_other_harness_surface(
    tmp_path: Path, files: dict[str, str], declared: list[str]
) -> None:
    with pytest.raises(ValueError, match="plain arm contains harness files"):
        configure(tmp_path, files, declared)
