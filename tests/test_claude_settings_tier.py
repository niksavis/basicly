from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType

from basicly import claude_settings
from basicly.hooks import HookSpec

SETTINGS = Path(".claude/settings.json")
REPO_ROOT = Path(__file__).parent.parent
HOOKS_RELPATH = ".basicly/core/hooks"


def _write_settings(repo_root: Path, data: dict) -> None:
    path = repo_root / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _read_settings(repo_root: Path) -> dict:
    return json.loads((repo_root / SETTINGS).read_text(encoding="utf-8"))


TIER = HookSpec(
    id="tier-injection",
    script="../kit/tier/claude_tier_hook.py",
    stage="pretooluse",
    manager="claude",
    matcher="Agent",
    dispatch="guard",
)


def _tier_installer(repo_root: Path) -> ModuleType:
    kit_dir = repo_root / ".basicly/core/kit/tier"
    kit_dir.mkdir(parents=True, exist_ok=True)
    source = REPO_ROOT / ".basicly/core/kit/tier"
    for name in ("install_hook.py", "claude_tier_hook.py"):
        shutil.copy2(source / name, kit_dir / name)
    path = kit_dir / "install_hook.py"
    spec = importlib.util.spec_from_file_location("tier_installer_settings", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_tier_installer_adds_no_entry_after_hooks_build_and_hooks_check_flags_one(
    tmp_path: Path,
) -> None:
    claude_settings.sync_agent_hooks(tmp_path, [TIER], HOOKS_RELPATH)
    built = _read_settings(tmp_path)
    installer = _tier_installer(tmp_path)

    ok, wrote, _ = installer.install_claude(tmp_path, user=False, dry_run=False)

    assert ok and not wrote
    assert _read_settings(tmp_path) == built
    assert claude_settings.sync_agent_hooks(tmp_path, [TIER], HOOKS_RELPATH) is False
    assert claude_settings.agent_hook_mismatches(tmp_path, [TIER], HOOKS_RELPATH) == []
    hook = tmp_path / ".basicly/core/kit/tier/claude_tier_hook.py"
    _write_settings(
        tmp_path, installer.merge_hook(built, installer.hook_command(hook, root=tmp_path))
    )
    assert any(
        "direct tier hook" in mismatch
        for mismatch in claude_settings.agent_hook_mismatches(tmp_path, [TIER], HOOKS_RELPATH)
    )


def test_a_guard_that_does_not_dispatch_agent_spawns_still_gets_the_direct_entry(
    tmp_path: Path,
) -> None:
    command = 'python3 "/repo/.basicly/core/hooks/guard.py" claude pre'
    guard = {"matcher": "Bash|Edit", "hooks": [{"type": "command", "command": command}]}
    _write_settings(tmp_path, {"hooks": {"PreToolUse": [guard]}})
    installer = _tier_installer(tmp_path)

    ok, wrote, _ = installer.install_claude(tmp_path, user=False, dry_run=False)

    groups = _read_settings(tmp_path)["hooks"]["PreToolUse"]
    assert ok and wrote
    assert groups[0] == guard
    assert [group["matcher"] for group in groups[1:]] == ["Agent"]
