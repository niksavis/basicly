from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_checks_launch import (
    Published,
    adds_commits,
    changed_core,
    common_config,
    core_settings,
    described,
    orch_note,
    orch_refuse,
    project_root,
    run_foreign_hook,
    snapshot,
    with_project_venv,
)
from git_checks_run import run_specs
from git_checks_selftest import self_test
from git_checks_specs import DispatcherMissingError, load

STAGES = ("pre-commit", "commit-msg", "pre-push", "post-commit", "post-merge")
USAGE = (
    "use: git_checks.py <pre-commit|commit-msg|pre-push|post-commit|post-merge> [git hook "
    "arguments], or git_checks.py <stage> --self-test"
)
DISPATCHER_MISSING = "managed Git dispatcher did not run; run `basicly hooks-build`"
PUSH_SKIPPED = "basicly hook: pre-push skipped: the push only deletes refs or adds no commit"
FAILURES = (OSError, ValueError, KeyError, subprocess.SubprocessError)


def finish(stage: str, root: Path, outcome: tuple[int, str], published: Published | None) -> int:
    code, failed = outcome
    if published is not None and code == 0:
        module, state = published
        module.publish(state)
    if code == 0 and stage == "pre-push":
        orch_note(root, last="pushing: the pre-push checks passed")
    if code != 0:
        orch_refuse(root, f"{stage} hook {failed or 'check'} refused")
    return code


def launch(stage: str, arguments: list[str], root: Path) -> int:
    env = {**os.environ, "BASICLY_HOOK_ARGS": json.dumps(arguments)}
    raw = sys.stdin.buffer.read() if stage == "pre-push" else None
    if raw is not None:
        env["BASICLY_PUSH_REFS"] = raw.decode("utf-8", "replace")
        if not adds_commits(root, env["BASICLY_PUSH_REFS"]):
            print(PUSH_SKIPPED, file=sys.stderr)
            return 0
    foreign = run_foreign_hook(root, arguments, raw)
    if foreign:
        return foreign
    with tempfile.TemporaryDirectory(prefix="basicly-hook-") as directory:
        published, run_root = snapshot(stage, root, Path(directory), env)
        try:
            specs, command_env = load(run_root, stage, env)
        except DispatcherMissingError:
            print(DISPATCHER_MISSING, file=sys.stderr)
            return 2
        job_env = with_project_venv(run_root, {**env, **command_env})
        outcome = run_specs(specs, run_root, job_env, arguments)
        return finish(stage, root, outcome, published)


def run_stage(stage: str, arguments: list[str]) -> int:
    root = project_root()
    config = common_config(root)
    before = core_settings(config)
    code = launch(stage, arguments, root)
    return changed_core(stage, config, before) or code


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in STAGES:
        print(USAGE, file=sys.stderr)
        return 2
    if argv[1:] == ["--self-test"]:
        return self_test(argv[0])
    try:
        return run_stage(argv[0], argv[1:])
    except FAILURES as exc:
        print(f"basicly hook failed: {described(exc)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
