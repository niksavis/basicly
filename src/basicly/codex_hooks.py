from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import TYPE_CHECKING

from . import hook_python
from .projection import atomic_write_text

if TYPE_CHECKING:
    from .lefthook_config import HookSpec

CONFIG = Path(".codex/hooks.json")
EVENTS = {"pretooluse": "PreToolUse", "posttooluse": "PostToolUse", "sessionstart": "SessionStart"}
GUARD_EVENTS = {"pretooluse": "pre", "sessionstart": "start"}
GUARD_SCRIPT = "guard.py"
LAUNCHER = (
    "import sys,runpy,pathlib;h=pathlib.Path.cwd();r=sys.argv[1];"
    "stop=lambda m:(sys.stderr.write('guard: '+m),sys.exit(2 if sys.argv[-1]=='pre' else 1));"
    "(3,14).__le__(sys.version_info[:2]) or "
    "stop('python3 is '+sys.version.split()[0]+'; put Python 3.14 or later first on PATH');"
    "g=next((p/r for p in (h,*h.parents) if (p/r).is_file()),None);"
    "g or stop(r+' not found in '+str(h)+' or above; run basicly install');"
    "sys.argv[:]=[str(g),*sys.argv[2:]];runpy.run_path(str(g),run_name='__main__')"
)


def guard_hook(hooks_relpath: str, stage: str) -> dict:
    tail = f'-c "{LAUNCHER}" "{hooks_relpath}/{GUARD_SCRIPT}" codex {GUARD_EVENTS[stage]}'
    block = {"onFailure": "block"} if stage == "pretooluse" else {}
    return {
        "type": "command",
        "command": f"python3 {tail}",
        "commandWindows": f"py -3.14 {tail}",
        **block,
    }


def guarded(spec: HookSpec) -> bool:
    return spec.dispatch == "guard" and spec.stage in GUARD_EVENTS


def windows_command(runtime: str, stage: str) -> str:
    relative = runtime.replace("'", "''")
    script = (
        "$ErrorActionPreference = 'Stop'; try { "
        "$root = (git rev-parse --show-toplevel); "
        "if ($LASTEXITCODE -ne 0) { throw 'Git root unavailable' }; "
        "$start = New-Object System.Diagnostics.ProcessStartInfo; "
        "$start.FileName = 'uv'; "
        "$start.UseShellExecute = $false; "
        "$start.Arguments = 'run --no-project --no-python-downloads "
        f'--python "{hook_python.REQUEST}" python -X utf8 "\' + '
        f"$root + '/{relative}\" codex {stage}'; "
        "$process = [System.Diagnostics.Process]::Start($start); "
        "$process.WaitForExit(); exit $process.ExitCode "
        "} catch { [Console]::Error.WriteLine('basicly hook launcher failed'); exit 2 }"
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return f"powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand {encoded}"


def merge_hooks(settings: dict, specs: list[HookSpec], hooks_relpath: str) -> dict:
    output = dict(settings)
    section = dict(output.get("hooks") or {})
    runtime = f"{hooks_relpath}/lefthook-runtime.py"
    managed = (runtime, f"{hooks_relpath}/{GUARD_SCRIPT}")
    for event in EVENTS.values():
        kept = []
        for group in section.get(event, []):
            entries = [
                hook
                for hook in group.get("hooks", [])
                if not any(path in hook.get("command", "") for path in managed)
            ]
            if entries:
                kept.append({**group, "hooks": entries})
        if kept:
            section[event] = kept
        else:
            section.pop(event, None)
    for stage in dict.fromkeys(spec.stage for spec in specs if guarded(spec)):
        matchers = [spec.matcher for spec in specs if guarded(spec) and spec.stage == stage]
        matcher = (
            "*" if stage != "pretooluse" or not all(matchers) else "|".join(dict.fromkeys(matchers))
        )
        section.setdefault(EVENTS[stage], []).append({
            "matcher": matcher,
            "hooks": [guard_hook(hooks_relpath, stage)],
        })
    runtime_specs = [spec for spec in specs if not guarded(spec)]
    for stage in dict.fromkeys(spec.stage for spec in runtime_specs):
        matchers = [spec.matcher for spec in runtime_specs if spec.stage == stage]
        matcher = (
            "*"
            if any(value in {"", "*"} for value in matchers)
            else "|".join(dict.fromkeys(matchers))
        )
        script = f'"$(git rev-parse --show-toplevel)/{runtime}"'
        command = f"{hook_python.COMMAND} {script} codex {stage}"
        section.setdefault(EVENTS[stage], []).append({
            "matcher": matcher,
            "hooks": [
                {
                    "type": "command",
                    "command": command,
                    "commandWindows": windows_command(runtime, stage),
                }
            ],
        })
    if section:
        output["hooks"] = section
    else:
        output.pop("hooks", None)
    return output


def sync_hooks(repo_root: Path, specs: list[HookSpec], hooks_relpath: str) -> bool:
    path = repo_root / CONFIG
    current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    updated = merge_hooks(current, specs, hooks_relpath)
    if updated == current:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(updated, indent=2) + "\n")
    return True


def mismatches(
    repo_root: Path, specs: list[HookSpec], hooks_relpath: str
) -> list[tuple[Path, str]]:
    path = repo_root / CONFIG
    current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return (
        [(path, "managed Codex hooks out of sync")]
        if merge_hooks(current, specs, hooks_relpath) != current
        else []
    )
