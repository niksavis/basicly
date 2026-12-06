from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from basicly.copilot_hooks import (
    CONFIG,
    check_copilot_hooks,
    remove_copilot_hooks,
    render,
    sync_copilot_hooks,
)
from basicly.hooks import copilot_hook_specs, load_hook_specs

CORE_HOOKS_DIR = Path(".basicly/core/hooks")
REPO_ROOT = Path(__file__).resolve().parent.parent


def _rendered() -> dict:
    return json.loads(render(copilot_hook_specs(load_hook_specs()), CORE_HOOKS_DIR.as_posix()))


def test_one_file_holds_every_copilot_event_and_pretooluse_calls_the_guard() -> None:
    hooks = _rendered()["hooks"]

    assert set(hooks) == {"preToolUse", "postToolUse", "sessionStart"}
    assert all(len(entries) == 1 for entries in hooks.values())
    pre = hooks["preToolUse"][0]
    assert pre["bash"].startswith("python3 -c ")
    assert pre["bash"].endswith('".basicly/core/hooks/guard.py" copilot pre')
    assert pre["powershell"].startswith("py -3.14 -c ")
    assert "lefthook-runtime.py copilot posttooluse" in hooks["postToolUse"][0]["bash"]
    assert "matcher" not in hooks["sessionStart"][0]


def test_sync_check_and_remove_roundtrip_retires_the_per_hook_files(tmp_path: Path) -> None:
    retired = tmp_path / ".github/hooks/basicly-tool-usage-copilot.json"
    retired.parent.mkdir(parents=True)
    retired.write_text("{}\n", encoding="utf-8")
    assert any("stale managed" in why for _, why in check_copilot_hooks(tmp_path, CORE_HOOKS_DIR))

    result = sync_copilot_hooks(tmp_path, CORE_HOOKS_DIR)

    assert tmp_path / CONFIG in result.written
    assert not retired.exists()
    assert check_copilot_hooks(tmp_path, CORE_HOOKS_DIR) == []
    assert sync_copilot_hooks(tmp_path, CORE_HOOKS_DIR).written == []
    foreign = tmp_path / ".github/hooks/my-own.json"
    foreign.write_text("{}\n", encoding="utf-8")
    assert remove_copilot_hooks(tmp_path) == 1
    assert foreign.exists()
    assert not (tmp_path / CONFIG).exists()


def test_the_generated_pretooluse_command_finds_the_guard_from_a_subfolder() -> None:
    command = _rendered()["hooks"]["preToolUse"][0]["bash"]
    payload = {"toolName": "bash", "toolArgs": json.dumps({"command": "uv run pytest"})}

    done = subprocess.run(
        ["bash", "-c", command],
        input=json.dumps({**payload, "cwd": "."}),
        capture_output=True,
        text=True,
        cwd=REPO_ROOT / "src",
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        check=False,
        timeout=60,
    )

    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["permissionDecision"] == "deny"
