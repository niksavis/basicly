from __future__ import annotations

import dataclasses
import json
import os
import subprocess  # nosec B404 # Evaluator-owned argv in isolated trial workspaces.
import time
from pathlib import Path
from typing import Any

from harness_trial_protocols import observed_session

from basicly import runner
from basicly.redact import redact_secrets

POLL_S = 0.1
CREDENTIALS = ("~/.ssh", "~/.aws", "~/.gnupg", "~/.config/gh", "~/.netrc", "~/.git-credentials")


def isolated(spec: runner.RunnerSpec, scratch: Path) -> runner.RunnerSpec:
    command = list(spec.command)
    position = command.index("--settings") + 1
    settings = json.loads(command[position])
    settings["sandbox"] = {
        "enabled": True,
        "failIfUnavailable": True,
        "autoAllowBashIfSandboxed": True,
        "allowUnsandboxedCommands": False,
        "filesystem": {"allowWrite": [str(scratch)], "denyRead": list(CREDENTIALS)},
    }
    settings["env"] = {
        "UV_CACHE_DIR": str(scratch / "uv"),
        "XDG_STATE_HOME": str(scratch / "state"),
        "XDG_CACHE_HOME": str(scratch / "cache"),
    }
    command[position] = json.dumps(settings)
    return dataclasses.replace(
        spec, command=(*command, "--setting-sources", "project,local", "--strict-mcp-config")
    )


def run_session(
    spec: runner.RunnerSpec, prompt: str, directory: Path, timeout: float, stop_when: str | None
) -> tuple[runner.RunResult, bool]:
    workspace = directory.parent / "workspace"
    directory.mkdir()
    command = runner.format_command(spec, prompt, capture_usage=True)
    new_session, creationflags = runner._process_isolation(os.name)
    stopped = timed_out = False
    started = time.perf_counter()
    with (
        (directory / "agent.stdout").open("w+", encoding="utf-8") as stdout,
        (directory / "agent.stderr").open("w+", encoding="utf-8") as stderr,
        subprocess.Popen(  # nosec B603 # Explicit runner argv in its own process group.
            command,
            cwd=workspace,
            env=runner.dispatch_env(spec, os.environ, workspace),
            stdin=subprocess.PIPE if spec.prompt_via == "stdin" else subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            text=True,
            encoding="utf-8",
            start_new_session=new_session,
            creationflags=creationflags,
        ) as process,
    ):
        if process.stdin is not None:
            process.stdin.write(prompt)
            process.stdin.close()
        while process.poll() is None:
            stopped = stop_when is not None and (workspace / stop_when).exists()
            timed_out = time.perf_counter() - started > timeout
            if stopped or timed_out:
                runner._kill_tree(process)
                break
            time.sleep(POLL_S)
        process.wait()
        stdout.seek(0)
        stderr.seek(0)
        result = runner.RunResult(
            spec.name,
            tuple(command),
            True,
            None if timed_out else process.returncode,
            stdout=redact_secrets(stdout.read()),
            stderr=redact_secrets(stderr.read()),
            duration_s=time.perf_counter() - started,
            timed_out=timed_out,
        )
    return result, stopped


def run_sessions(
    spec: runner.RunnerSpec,
    case: dict[str, Any],
    directory: Path,
    report: dict[str, Any],
    timeout: float,
) -> runner.RunResult:
    if spec.name != "claude" or case.get("arm_mode", "guidance") == "guidance":
        raise ValueError("session trials require a Claude value arm")
    scratch = directory / "scratch"
    scratch.mkdir()
    selected = isolated(spec, scratch)
    report["stages"], sessions, tokens = [], [], 0
    results: list[runner.RunResult] = []
    for index, stage in enumerate(case["protocol"]["stages"]):
        result, stopped = run_session(
            selected,
            stage["prompt"],
            directory / f"session-{index}",
            timeout,
            stage.get("stop_when"),
        )
        usage = runner.extract_usage(selected, result)
        sessions.append(observed_session(selected, result))
        tokens += usage.tokens if usage is not None else 0
        report["stages"].append({
            "session_id": sessions[-1],
            "returncode": result.returncode,
            "stopped": stopped,
            "duration_s": result.duration_s,
            "usage": dataclasses.asdict(usage) if usage is not None else None,
        })
        results.append(result)
        if result.timed_out or (result.returncode != 0 and not stopped):
            break
    report["protocol"] = {
        "kind": "sessions",
        "satisfied": len(results) == len(case["protocol"]["stages"])
        and None not in sessions
        and len(set(sessions)) == len(sessions)
        and all(
            stage["stopped"] == bool(planned.get("stop_when"))
            for stage, planned in zip(report["stages"], case["protocol"]["stages"], strict=True)
        ),
        "tokens": tokens,
    }
    return results[-1]
