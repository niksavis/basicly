from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from . import hook_python
from .lefthook_config import GUARD_DISPATCH, GUARD_PROJECT_DISPATCH
from .projection import atomic_write_text

if TYPE_CHECKING:
    from .lefthook_config import HookSpec
    from .permissions import ClaudePermissions

CLAUDE_SETTINGS_PATH = Path(".claude/settings.json")
WORKTREE_KEY = "worktree"
BG_ISOLATION_KEY = "bgIsolation"
BG_ISOLATION_NONE = "none"

PERMISSIONS_KEY = "permissions"
ALLOW_KEY = "allow"
DENY_KEY = "deny"
PERMISSION_KEYS = (ALLOW_KEY, DENY_KEY)
PROJECTED_NAME = "permissions.json"

HOOKS_KEY = "hooks"
SUBAGENT_CACHE_TTL_KEY = "subagentPromptCacheTtl"
SUBAGENT_CACHE_TTL = "1h"
PROMPT_CACHE_TTL_KEY = "promptCacheTtl"
PROMPT_CACHE_TTL = "1h"
SKILL_LISTING_BUDGET_KEY = "skillListingBudgetFraction"
SKILL_LISTING_BUDGET = 0.02
PROJECT_DIR_PLACEHOLDER = "${CLAUDE_PROJECT_DIR}"
HOOK_INTERPRETER = hook_python.COMMAND
RUNTIME_SCRIPT = "lefthook-runtime.py"
GUARD_SCRIPT = "guard.py"
GUARD_MATCHER = "Bash|PowerShell|Edit|Write|MultiEdit|NotebookEdit|Read|Grep|Agent"
DEFAULT_WRITE_MATCHER = "Edit|Write|NotebookEdit"
AGENT_HOOK_EVENTS = {
    "pretooluse": "PreToolUse",
    "posttooluse": "PostToolUse",
    "sessionstart": "SessionStart",
    "userpromptsubmit": "UserPromptSubmit",
}
GUARD_EVENTS = {
    "pretooluse": "pre",
    "posttooluse": "post",
    "sessionstart": "start",
    "userpromptsubmit": "prompt",
}


def _load_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def current_bg_isolation(repo_root: Path) -> str | None:
    settings = _load_settings(repo_root / CLAUDE_SETTINGS_PATH)
    section = settings.get(WORKTREE_KEY)
    if isinstance(section, dict):
        value = section.get(BG_ISOLATION_KEY)
        if isinstance(value, str):
            return value
    return None


def set_bg_isolation_none(repo_root: Path) -> bool:

    if current_bg_isolation(repo_root) == BG_ISOLATION_NONE:
        return False

    path = repo_root / CLAUDE_SETTINGS_PATH
    settings = _load_settings(path)
    section = settings.get(WORKTREE_KEY)
    if not isinstance(section, dict):
        section = {}
    section[BG_ISOLATION_KEY] = BG_ISOLATION_NONE
    settings[WORKTREE_KEY] = section

    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(settings, indent=2) + "\n")
    return True


def _default_key(repo_root: Path, key: str, value: object) -> bool:

    path = repo_root / CLAUDE_SETTINGS_PATH
    settings = _load_settings(path)
    if key in settings:
        return False
    settings[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(settings, indent=2) + "\n")
    return True


def default_subagent_cache_ttl(repo_root: Path) -> bool:
    return _default_key(repo_root, SUBAGENT_CACHE_TTL_KEY, SUBAGENT_CACHE_TTL)


def default_prompt_cache_ttl(repo_root: Path) -> bool:
    return _default_key(repo_root, PROMPT_CACHE_TTL_KEY, PROMPT_CACHE_TTL)


def default_skill_listing_budget(repo_root: Path) -> bool:
    return _default_key(repo_root, SKILL_LISTING_BUDGET_KEY, SKILL_LISTING_BUDGET)


def skill_listing_budget(repo_root: Path) -> float:

    value = _load_settings(repo_root / CLAUDE_SETTINGS_PATH).get(SKILL_LISTING_BUDGET_KEY)
    if isinstance(value, int | float) and not isinstance(value, bool) and 0 < value <= 1:
        return float(value)
    return SKILL_LISTING_BUDGET


def _rule_list(perms: dict, key: str) -> list[str]:
    rules = perms.get(key)
    return list(rules) if isinstance(rules, list) else []


def _with_missing(rules: list[str], managed: tuple[str, ...]) -> list[str]:
    return rules + [pattern for pattern in dict.fromkeys(managed) if pattern not in rules]


def _managed_patterns(managed: ClaudePermissions, key: str) -> tuple[str, ...]:
    return managed.allow if key == ALLOW_KEY else managed.deny


def _permission_lists(settings: dict) -> dict:
    perms = settings.get(PERMISSIONS_KEY)
    return perms if isinstance(perms, dict) else {}


def read_projected(record: Path | None) -> dict[str, list[str]]:
    if record is None:
        return {}
    try:
        found = json.loads(record.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    if not isinstance(found, dict):
        return {}
    return {
        key: [pattern for pattern in found[key] if isinstance(pattern, str)]
        for key in PERMISSION_KEYS
        if isinstance(found.get(key), list)
    }


def stale_projected(
    settings: dict, managed: ClaudePermissions, held: dict[str, list[str]]
) -> dict[str, list[str]]:
    perms = _permission_lists(settings)
    return {
        key: [
            pattern
            for pattern in held.get(key, [])
            if pattern not in _managed_patterns(managed, key) and pattern in _rule_list(perms, key)
        ]
        for key in PERMISSION_KEYS
    }


def merge_permissions(
    settings: dict, managed: ClaudePermissions, stale: dict[str, list[str]] | None = None
) -> dict:

    merged = dict(settings)
    perms = dict(_permission_lists(merged))
    drop = stale or {}

    def kept(key: str) -> list[str]:
        return [rule for rule in _rule_list(perms, key) if rule not in drop.get(key, [])]

    allow = _with_missing(kept(ALLOW_KEY), managed.allow)
    if allow or ALLOW_KEY in perms:
        perms[ALLOW_KEY] = allow
    perms[DENY_KEY] = _with_missing(kept(DENY_KEY), managed.deny)

    merged[PERMISSIONS_KEY] = perms
    return merged


def permission_mismatches(
    repo_root: Path, managed: ClaudePermissions, record: Path | None = None
) -> list[str]:
    settings = _load_settings(repo_root / CLAUDE_SETTINGS_PATH)
    perms = _permission_lists(settings)
    allow = set(_rule_list(perms, ALLOW_KEY))
    deny = set(_rule_list(perms, DENY_KEY))
    stale = stale_projected(settings, managed, read_projected(record))
    return (
        [f"managed allow pattern {rule!r} missing" for rule in managed.allow if rule not in allow]
        + [f"managed deny pattern {rule!r} missing" for rule in managed.deny if rule not in deny]
        + [
            f"projected {key} pattern {rule!r} is no longer managed"
            for key in PERMISSION_KEYS
            for rule in stale[key]
        ]
    )


def _remember_projected(record: Path | None, held: dict[str, list[str]]) -> None:
    if record is None or not record.parent.is_dir() or read_projected(record) == held:
        return
    atomic_write_text(record, json.dumps(held, indent=2, sort_keys=True) + "\n")


def sync_permissions(
    repo_root: Path, managed: ClaudePermissions, record: Path | None = None
) -> bool:

    path = repo_root / CLAUDE_SETTINGS_PATH
    settings = _load_settings(path)
    perms = _permission_lists(settings)
    held = read_projected(record)
    stale = stale_projected(settings, managed, held)
    added = {
        key: [
            rule
            for rule in dict.fromkeys(_managed_patterns(managed, key))
            if rule not in _rule_list(perms, key)
        ]
        for key in PERMISSION_KEYS
    }
    projected = {
        key: list(
            dict.fromkeys(
                [rule for rule in held.get(key, []) if rule in _managed_patterns(managed, key)]
                + added[key]
            )
        )
        for key in PERMISSION_KEYS
    }
    changed = any(stale.values()) or any(added.values())
    if changed:
        merged = merge_permissions(settings, managed, stale)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(merged, indent=2) + "\n")
    _remember_projected(record, projected)
    return changed


def _agent_hook_command(stage: str, hooks_relpath: str) -> str:
    script = f"{PROJECT_DIR_PLACEHOLDER}/{hooks_relpath}/{RUNTIME_SCRIPT}"
    return f'{HOOK_INTERPRETER} "{script}" claude {stage}'


def guard_command(hooks_relpath: str, event: str = "pre") -> str:
    script = f"{PROJECT_DIR_PLACEHOLDER}/{hooks_relpath}/{GUARD_SCRIPT}"
    return (
        f'g="{script}"; '
        'if [ ! -f "$g" ]; then echo "guard: $g is missing; run basicly install" >&2; exit 1; fi; '
        'if [ "$OS" = Windows_NT ] && command -v py >/dev/null 2>&1; then set -- py -3.14; '
        "elif command -v python3 >/dev/null 2>&1; then set -- python3; "
        "elif command -v python >/dev/null 2>&1; then set -- python; "
        'else echo "guard: no Python found (tried py -3.14, python3, python); '
        'install Python 3.14 or later" >&2; exit 1; fi; '
        f'"$@" "$g" claude {event}; c=$?; '
        'if [ "$c" -ne 0 ] && [ "$c" -ne 2 ]; then '
        'echo "guard: $* exited $c; guard.py needs Python 3.14 or later" >&2; fi; '
        'exit "$c"'
    )


def _guard_hook(hooks_relpath: str, event: str) -> dict:
    block = {"onFailure": "block"} if event == "pre" else {}
    return {
        "type": "command",
        "shell": "bash",
        **block,
        "command": guard_command(hooks_relpath, event),
    }


def _runtime_hook(stage: str, hooks_relpath: str) -> dict:
    return {"type": "command", "command": _agent_hook_command(stage, hooks_relpath)}


def guard_dispatched(spec: HookSpec) -> bool:
    return spec.dispatch in {GUARD_DISPATCH, GUARD_PROJECT_DISPATCH}


def guard_event(spec: HookSpec) -> str:
    return "project" if spec.dispatch == GUARD_PROJECT_DISPATCH else GUARD_EVENTS[spec.stage]


def tool_matcher(specs: list[HookSpec]) -> str:
    tools: list[str] = []
    for spec in specs:
        matcher = spec.matcher or DEFAULT_WRITE_MATCHER
        if matcher == "*":
            return "*"
        tools.extend(matcher.split("|"))
    return "|".join(dict.fromkeys(tools))


def _event_groups(specs: list[HookSpec], hooks_relpath: str) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    guarded = [spec for spec in specs if guard_dispatched(spec)]
    for event in dict.fromkeys(guard_event(spec) for spec in guarded):
        staged = [spec for spec in guarded if guard_event(spec) == event]
        matcher = {"pre": GUARD_MATCHER, "project": tool_matcher(staged)}.get(event, "*")
        groups.setdefault(AGENT_HOOK_EVENTS[staged[0].stage], []).append({
            "matcher": matcher,
            "hooks": [_guard_hook(hooks_relpath, event)],
        })
    runtime = [spec for spec in specs if not guard_dispatched(spec)]
    for stage in dict.fromkeys(spec.stage for spec in runtime):
        staged = [spec for spec in runtime if spec.stage == stage]
        matcher = tool_matcher(staged) if stage == "pretooluse" else "*"
        groups.setdefault(AGENT_HOOK_EVENTS[stage], []).append({
            "matcher": matcher,
            "hooks": [_runtime_hook(stage, hooks_relpath)],
        })
    return groups


def _references_managed_script(group: object, script_paths: set[str]) -> bool:
    if not isinstance(group, dict):
        return False
    return any(
        isinstance(hook, dict)
        and isinstance(hook.get("command"), str)
        and any(path in hook["command"] for path in script_paths)
        for hook in group.get("hooks", [])
    )


def missing_scripts(repo_root: Path, settings: dict, hooks_relpath: str) -> set[str]:
    named = re.compile(re.escape(hooks_relpath) + r"/[\w.-]+\.py")
    commands = [
        hook["command"]
        for groups in (settings.get(HOOKS_KEY) or {}).values()
        if isinstance(groups, list)
        for group in groups
        if isinstance(group, dict)
        for hook in group.get("hooks", [])
        if isinstance(hook, dict) and isinstance(hook.get("command"), str)
    ]
    return {
        script
        for command in commands
        for script in named.findall(command)
        if not (repo_root / script).is_file()
    }


def merge_agent_hooks(
    settings: dict,
    specs: list[HookSpec],
    hooks_relpath: str,
    strip_scripts: set[str] | None = None,
) -> dict:
    merged = dict(settings)
    section = dict(merged.get(HOOKS_KEY) or {})
    paths = (strip_scripts or {f"{hooks_relpath}/{spec.script}" for spec in specs}) | {
        f"{hooks_relpath}/{RUNTIME_SCRIPT}",
        f"{hooks_relpath}/{GUARD_SCRIPT}",
        ".basicly/core/kit/tier/claude_tier_hook.py",
        (PurePosixPath(hooks_relpath).parent / "kit/tier/claude_tier_hook.py").as_posix(),
    }
    for event in AGENT_HOOK_EVENTS.values():
        kept = []
        for group in section.get(event, []):
            if not _references_managed_script(group, paths):
                kept.append(group)
                continue
            foreign = [
                hook
                for hook in group.get("hooks", [])
                if not _references_managed_script({"hooks": [hook]}, paths)
            ]
            if foreign:
                kept.append({**group, "hooks": foreign})
        if kept:
            section[event] = kept
        else:
            section.pop(event, None)
    for event, groups in _event_groups(specs, hooks_relpath).items():
        section.setdefault(event, []).extend(groups)
    if section:
        merged[HOOKS_KEY] = section
    else:
        merged.pop(HOOKS_KEY, None)
    return merged


TIER_SCRIPT = "kit/tier/claude_tier_hook.py"


def _direct_tier_entries(section: dict, specs: list[HookSpec]) -> list[str]:
    if not any(guard_dispatched(s) and s.script.endswith(TIER_SCRIPT) for s in specs):
        return []
    groups = section.get("PreToolUse", [])
    found = any(_references_managed_script(g, {TIER_SCRIPT}) for g in groups)
    return ["direct tier hook duplicates the guard; run basicly hooks-build"] if found else []


def agent_hook_mismatches(repo_root: Path, specs: list[HookSpec], hooks_relpath: str) -> list[str]:
    settings = _load_settings(repo_root / CLAUDE_SETTINGS_PATH)
    section = settings.get(HOOKS_KEY, {})
    current = {
        f"{hooks_relpath}/{RUNTIME_SCRIPT}",
        f"{hooks_relpath}/{GUARD_SCRIPT}",
        *(f"{hooks_relpath}/{s.script}" for s in specs),
    }
    return [
        *(
            f"managed agent event {event!r} group {group['matcher']!r} missing or out of sync"
            for event, groups in _event_groups(specs, hooks_relpath).items()
            for group in groups
            if group not in section.get(event, [])
        ),
        *(
            f"hook script {script} is missing"
            for script in sorted(missing_scripts(repo_root, settings, hooks_relpath) - current)
        ),
        *_direct_tier_entries(section, specs),
    ]


def excluded_agent_hooks_present(
    repo_root: Path, excluded_specs: list[HookSpec], hooks_relpath: str
) -> list[str]:
    section = _load_settings(repo_root / CLAUDE_SETTINGS_PATH).get(HOOKS_KEY, {})
    return [
        f"retired direct agent hook {spec.id!r} remains"
        for spec in excluded_specs
        if any(
            _references_managed_script(group, {f"{hooks_relpath}/{spec.script}"})
            for groups in section.values()
            for group in groups
        )
    ]


def sync_agent_hooks(
    repo_root: Path,
    specs: list[HookSpec],
    hooks_relpath: str,
    excluded_specs: list[HookSpec] | None = None,
) -> bool:
    path = repo_root / CLAUDE_SETTINGS_PATH
    settings = _load_settings(path)
    scripts = {f"{hooks_relpath}/{spec.script}" for spec in (*specs, *(excluded_specs or []))}
    scripts |= missing_scripts(repo_root, settings, hooks_relpath)
    merged = merge_agent_hooks(settings, specs, hooks_relpath, scripts)
    if settings == merged:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(merged, indent=2) + "\n")
    return True


def remove_agent_hooks(repo_root: Path, specs: list[HookSpec], hooks_relpath: str) -> bool:
    path = repo_root / CLAUDE_SETTINGS_PATH
    if not path.exists():
        return False
    settings = _load_settings(path)
    scripts = {f"{hooks_relpath}/{spec.script}" for spec in specs}
    updated = merge_agent_hooks(settings, [], hooks_relpath, scripts)
    if updated == settings:
        return False
    atomic_write_text(path, json.dumps(updated, indent=2) + "\n")
    return True
