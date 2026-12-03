from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.invariant_script import invariants

ROLES = "## 30. Roles at dispatch\n\n3 agent.yaml sources plus 0 shared blocks\n"
HOOKS = "hooks:\n  - id: one\n"
RULE = {"id": "lost-rule", "place": "agent", "file": "rule.md", "anchor": "the rule"}
CHECK = '[[verify.checks]]\nname = "{}"\ncommand = ["true"]\nmodes = ["fast"]\ninputs = ["{}"]\n'
PLANTED = {
    "ruleset_places": (
        {str(invariants.RULESET): json.dumps({"rules": [RULE]}), "rule.md": "other text\n"},
        "lost-rule",
    ),
    "seam_reads": ({"src/basicly/rogue.py": "tracker.kit(root)\n"}, "rogue.py"),
    "engine_clocks": ({"src/basicly/rogue.py": "start = time.time()\n"}, "rogue.py:1"),
    "kit_clocks": ({str(invariants.TRACKER_KIT / "rogue.py"): "time.time()\n"}, "rogue.py"),
    "write_contexts": (
        {str(invariants.TRACKER_KIT / "rogue.py"): "WriteContext(None)\n"},
        "rogue.py:1",
    ),
    "hook_counts": (
        {
            str(invariants.HOOKS / "hooks.yaml"): HOOKS,
            str(invariants.TUTORIAL): "│ git │ 5 │\n",
        },
        "'git': 5",
    ),
    "agent_counts": (
        {
            str(invariants.CORE / "agents/one/agent.yaml"): "",
            str(invariants.ARCHITECTURE): ROLES,
        },
        "1 agent.yaml sources",
    ),
    "input_globs": ({"basicly.toml": CHECK.format("planted", "gone/**")}, "'gone/**'"),
    "local_checks": ({"basicly.toml": CHECK.format("slow-suite", "src/**")}, "'slow-suite'"),
}


@pytest.mark.parametrize("rule", invariants.RULES, ids=lambda rule: rule.__name__)
def test_each_invariant_names_a_planted_violation(
    rule: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    name = rule.__name__
    files, expected = PLANTED[name]
    shutil.copytree(
        invariants.REPO_ROOT / invariants.HOOKS,
        tmp_path / invariants.HOOKS,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=env)
    monkeypatch.setattr(invariants, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(invariants, "RULES", (rule,))

    assert invariants.main() == 1
    told = capsys.readouterr().out
    assert f"invariants: {name}: " in told
    assert expected in told
