from __future__ import annotations

import json
import shlex
from collections import defaultdict
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

import yaml
from ruamel.yaml import YAML

from . import checkout, hook_python, lefthook_artifacts
from .legacy_hooks import foreign_git_hook
from .projection import SyncResult, sync_file
from .scaffolds import UVX_COMMAND

CONFIG = "lefthook.yml"
MANAGED_CONFIG = ".basicly/lefthook.yml"
RUNTIME = "lefthook-runtime.py"
GIT_CHECKS = "git_checks.py"
RUN_PYTHON = "run-python.sh"
HOOK_KIT = ".basicly/core/hooks"
INSTALLED = (
    ".agents/skills",
    ".basicly",
    ".basicly-local",
    ".basicly-tracker.toml",
    ".claude/CLAUDE.md",
    ".claude/agents",
    ".claude/output-styles",
    ".claude/settings.json",
    ".claude/skills",
    ".codex/hooks.json",
    ".gitattributes",
    ".github/agents",
    ".github/copilot-instructions.md",
    ".github/hooks",
    ".github/workflows/basicly-gates.yml",
    ".gitignore",
    ".markdownlint-cli2.jsonc",
    ".vscode/tasks.json",
    "AGENTS.md",
    "basicly.toml",
    CONFIG,
)
INTERPRETER = hook_python.COMMAND
GUARD_DISPATCH = "guard"
GUARD_PROJECT_DISPATCH = "guard-project"
GIT_MANAGER = "git"
CLAUDE_MANAGER = "claude"
COPILOT_MANAGER = "copilot"
CODEX_MANAGER = "codex"
HOOK_MANAGERS = (GIT_MANAGER, CLAUDE_MANAGER, CODEX_MANAGER, COPILOT_MANAGER)
GUARD_STAGES = (
    "pretooluse",
    "posttooluse",
    "posttoolusefailure",
    "sessionstart",
    "userpromptsubmit",
    "stop",
)
CODEX_GUARD_STAGES = ("pretooluse", "sessionstart")
COPILOT_GUARD_STAGES = ("pretooluse",)


@dataclass(frozen=True)
class HookSpec:
    id: str
    script: str
    stage: str
    pass_filenames: bool = False
    always_run: bool = False
    files: str = ""
    manager: str = "git"
    technologies: tuple[str, ...] = ()
    matcher: str = ""
    setting: str = ""
    dispatch: str = ""


def hook_dispatch(entry: dict, manager: str, manifest: Path) -> str:
    dispatch = str(entry.get("dispatch", ""))
    if dispatch and (dispatch, manager, entry["stage"]) not in {
        *((GUARD_DISPATCH, CLAUDE_MANAGER, stage) for stage in GUARD_STAGES),
        (GUARD_PROJECT_DISPATCH, CLAUDE_MANAGER, "pretooluse"),
        *((GUARD_DISPATCH, CODEX_MANAGER, stage) for stage in CODEX_GUARD_STAGES),
        *((GUARD_DISPATCH, COPILOT_MANAGER, stage) for stage in COPILOT_GUARD_STAGES),
    }:
        raise ValueError(
            f"{manifest}: hook '{entry['id']}' has dispatch {dispatch!r}; "
            f"allowed: {GUARD_DISPATCH!r} on a {CLAUDE_MANAGER} hook or a {CODEX_MANAGER} "
            f"pretooluse or sessionstart hook or a {COPILOT_MANAGER} pretooluse hook, "
            f"or {GUARD_PROJECT_DISPATCH!r} on a {CLAUDE_MANAGER} pretooluse hook"
        )
    return dispatch


TRACKER_SETTINGS = Path(".basicly-tracker-settings.json")


def enabled_hook_specs(repo_root: Path, specs: list[HookSpec]) -> list[HookSpec]:
    try:
        held = json.loads((repo_root / TRACKER_SETTINGS).read_text(encoding="utf-8"))
    except OSError, ValueError:
        held = None
    settings = held if isinstance(held, dict) else {}
    return [spec for spec in specs if not spec.setting or settings.get(spec.setting) is True]


def git_run_line(stage: str, hooks_relpath: str) -> str:
    return f'sh "{hooks_relpath}/{RUN_PYTHON}" "{hooks_relpath}/{GIT_CHECKS}" dispatch {stage}'


def managed_config(specs: list[HookSpec], hooks_relpath: str, secret_exclude: str = "") -> str:
    groups: dict[str, list[dict]] = defaultdict(list)
    for spec in specs:
        name = spec.stage if spec.manager == "git" else f"basicly-{spec.manager}-{spec.stage}"
        entry = {
            "id": spec.id,
            "script": f"{hooks_relpath}/{spec.script}",
            "stage": spec.stage,
            "pass_filenames": spec.pass_filenames,
            "always_run": spec.always_run,
            "files": spec.files,
            "manager": spec.manager,
            "technologies": spec.technologies,
            "matcher": spec.matcher,
            **({"dispatch": spec.dispatch} if spec.dispatch else {}),
        }
        groups[name].append(entry)
    data: dict = {}
    for name, entries in groups.items():
        data[name] = {
            "commands": {
                "basicly-dispatch": {
                    "run": git_run_line(name, hooks_relpath)
                    if entries[0]["manager"] == "git"
                    else f'{hook_python.DISPATCH_COMMAND} "{hooks_relpath}/{RUNTIME}" dispatch',
                    "use_stdin": entries[0]["manager"] != "git",
                    "env": {
                        **hook_python.ENVIRONMENT,
                        "BASICLY_HOOK_SPECS": json.dumps(entries),
                        **({"BASICLY_SECRET_EXCLUDE": secret_exclude} if secret_exclude else {}),
                        "BASICLY_FOLD_COMMAND": json.dumps([
                            *shlex.split(UVX_COMMAND),
                            "tracker",
                            "fold",
                        ]),
                    },
                }
            }
        }
        if entries[0]["manager"] == "git":
            data[name]["follow"] = True
    header = "# Generated by basicly hooks-build. Do not edit manually.\n"
    return header + lefthook_artifacts.pin_line() + yaml.safe_dump(data, sort_keys=False)


def root_config(text: str, secret_exclude: str | None = None) -> str:
    parser = YAML()
    parser.preserve_quotes = True
    data = parser.load(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError("lefthook.yml must contain a mapping")
    for name, hook in data.items():
        if isinstance(hook, dict) and "basicly-dispatch" in hook.get("commands", {}):
            override = hook["commands"]["basicly-dispatch"]
            if (
                name != "pre-commit"
                or not isinstance(override, dict)
                or set(override) != {"env"}
                or not isinstance(override["env"], dict)
                or set(override["env"]) != {"BASICLY_SECRET_EXCLUDE"}
                or not isinstance(override["env"]["BASICLY_SECRET_EXCLUDE"], str)
            ):
                raise ValueError(
                    f"consumer configuration overrides managed {name}/basicly-dispatch"
                )
    extends = data.get("extends", [])
    if not isinstance(extends, list):
        raise ValueError("lefthook.yml extends must be a list")
    changed = False
    if secret_exclude:
        env = (
            data
            .setdefault("pre-commit", {})
            .setdefault("commands", {})
            .setdefault("basicly-dispatch", {})
            .setdefault("env", {})
        )
        if "BASICLY_SECRET_EXCLUDE" not in env:
            env["BASICLY_SECRET_EXCLUDE"] = secret_exclude
            changed = True
    if MANAGED_CONFIG in extends and not changed:
        return text
    if MANAGED_CONFIG not in extends:
        data["extends"] = [*extends, MANAGED_CONFIG]
    output = StringIO()
    parser.dump(data, output)
    return output.getvalue()


def sync_config(
    repo_root: Path, specs: list[HookSpec], hooks_relpath: str, secret_exclude: str | None = None
) -> SyncResult:
    result = SyncResult()
    alternatives = [
        "lefthook.yaml",
        ".lefthook.yml",
        ".lefthook.yaml",
        "lefthook.toml",
        ".lefthook.toml",
        "lefthook.json",
        ".lefthook.json",
        "lefthook.jsonc",
        ".lefthook.jsonc",
        ".config/lefthook.yml",
        ".config/lefthook.yaml",
        ".config/lefthook.toml",
        ".config/lefthook.json",
        ".config/lefthook.jsonc",
    ]
    present = [name for name in alternatives if (repo_root / name).exists()]
    if present:
        raise ValueError(
            f"existing Lefthook configuration {present} needs consolidation into lefthook.yml; "
            "refusing to create competing configurations"
        )
    path = repo_root / CONFIG
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    rendered = root_config(current, secret_exclude)
    if path.is_file() and rendered == current:
        result.unchanged.append(path)
    else:
        sync_file(path, rendered.encode(), result)
    sync_file(repo_root / MANAGED_CONFIG, managed_config(specs, hooks_relpath).encode(), result)
    return result


def config_mismatches(
    repo_root: Path, specs: list[HookSpec], hooks_relpath: str
) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    root = repo_root / CONFIG
    current = root.read_text(encoding="utf-8") if root.exists() else ""
    if root_config(current) != current:
        found.append((root, "missing managed Lefthook configuration"))
    path = repo_root / MANAGED_CONFIG
    expected = managed_config(specs, hooks_relpath)
    if not path.exists() or path.read_text(encoding="utf-8") != expected:
        found.append((path, "managed Lefthook configuration out of sync"))
    return found


GIT_HOOK_MARKER = "basicly Lefthook launcher"
HOOK_NOTE = "BASICLY_RUNNING_HOOKS"
SAVED_NOTE = "BASICLY_SAVED_HOOKS"
GIT_CHECKS_LAUNCH = "git_checks_launch.py"
OLD_LAUNCHER = (
    "It is an older launcher and the checks in this checkout are older. "
    "Run 'basicly install' in this checkout."
)
STALE_KIT = (
    "basicly hook: .basicly/lefthook.yml or run-python.sh is out of date; "
    "run `basicly hooks-build`, or `basicly install` when run-python.sh is missing"
)


def render_git_launcher(stage: str, core_hooks_dir: Path, saved_body: bytes) -> bytes:
    checks = (core_hooks_dir / GIT_CHECKS).as_posix()
    launch = (core_hooks_dir / GIT_CHECKS_LAUNCH).as_posix()
    run_python = (core_hooks_dir / RUN_PYTHON).as_posix()
    runtime = (core_hooks_dir / RUNTIME).as_posix()
    original = f"$(git rev-parse --git-path hooks)/{stage}.basicly-original"
    legacy = f"$(git rev-parse --git-path hooks)/{stage}.legacy"
    from_pre_commit = b"# File generated by pre-commit" in saved_body
    not_renamed = '[ "${0%.legacy}" = "$0" ]'
    note_call = f'export {SAVED_NOTE}="${SAVED_NOTE}|$basicly_call"'
    noted = f'case "|${SAVED_NOTE}|" in *"|$basicly_call|"*)'
    may_call = f" && {not_renamed}" if from_pre_commit else ""
    lines = [
        "#!/bin/sh",
        f"# {GIT_HOOK_MARKER}",
        "unset BASICLY_FOREIGN_HOOK",
        f'basicly_original="{original}"',
        f'basicly_legacy="{legacy}"',
        f'if [ ! -f "{checks}" ] && [ ! -f "{runtime}" ]; then',
        f'  if [ -x "$basicly_original" ]{may_call}; then',
        '    basicly_call="$PWD|$basicly_original"',
        f"    {noted} exit 0 ;; esac",
        f"    {note_call}",
        '    exec "$basicly_original" "$@"',
        "  fi",
        "  exit 0",
        "fi",
    ]
    if saved_body and not from_pre_commit:
        suffix = "original" if foreign_git_hook(stage, saved_body) == saved_body else "foreign"
        lines.extend([
            f'basicly_saved="$(git rev-parse --git-path hooks)/{stage}.basicly-{suffix}"',
            f"if ! {not_renamed} &&",
            "  grep -q '# File generated by pre-commit' \"$basicly_saved\" 2>/dev/null; then",
            "  basicly_saved=",
            "fi",
        ])
    if from_pre_commit:
        lines.extend([
            "basicly_saved=",
            f'if [ -x "$basicly_legacy" ] && {not_renamed}; then',
            '  basicly_saved="$basicly_legacy"',
            "fi",
        ])
    if saved_body:
        lines.extend([
            f'if [ -n "$basicly_saved" ] && ! grep -q {HOOK_NOTE} "{launch}" 2>/dev/null; then',
            f'  if grep -q "{GIT_HOOK_MARKER}" "$basicly_saved" 2>/dev/null &&',
            f'    ! grep -q {SAVED_NOTE} "$basicly_saved"; then',
            f'    echo "basicly hook: $basicly_saved did not run. {OLD_LAUNCHER}" >&2',
            "    basicly_saved=",
            "  else",
            '    basicly_call="$PWD|$basicly_saved"',
            f"    {noted} basicly_saved= ;; *) {note_call} ;; esac",
            "  fi",
            "fi",
            'if [ -n "$basicly_saved" ]; then',
            '  export BASICLY_FOREIGN_HOOK="$basicly_saved"',
            "fi",
        ])
    wired = f'grep -q -F \'{GIT_CHECKS}"\' "{MANAGED_CONFIG}" 2>/dev/null'
    lines.extend([
        f'if [ ! -f "{run_python}" ] || ! {wired}; then',
        f"  echo '{STALE_KIT}' >&2",
        "  exit 1",
        "fi",
        f'exec sh "{run_python}" "{checks}" launch {stage} "$@"',
    ])
    return ("\n".join(lines) + "\n").encode("utf-8")


def unstaged_hook_remedy(root: Path) -> str | None:
    listed = checkout.git(
        ["ls-files", "--others", "--exclude-standard", "--", CONFIG, MANAGED_CONFIG, HOOK_KIT],
        cwd=root,
        check=False,
    )
    if listed.returncode != 0 or not listed.stdout.strip():
        return None
    changed = checkout.git(["status", "--porcelain", "-z", "-uall", "--", *INSTALLED], cwd=root)
    paths = [entry[3:] for entry in changed.stdout.split("\0") if entry]
    names = [
        name for name in INSTALLED if any(p == name or p.startswith(f"{name}/") for p in paths)
    ]
    listed_names = " ".join(names)
    return (
        "The hook files are not committed yet; the pre-commit hook refuses every commit "
        "that lacks them. Commit the install first with these two commands:\n"
        f"git add {listed_names}\n"
        f'git commit -m "chore: install basicly" -m "Record: none" -- {listed_names}'
    )
