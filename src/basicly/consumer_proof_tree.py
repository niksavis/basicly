from __future__ import annotations

import json
from pathlib import Path

from . import checkout, gh_cli

RUNS = "50"


def _tree(repo_root: Path, commit: str) -> str | None:
    found = checkout.git(
        ["rev-parse", "--verify", "--quiet", f"{commit}^{{tree}}"], cwd=repo_root, check=False
    )
    return found.stdout.strip() or None if found.returncode == 0 else None


def _proved(listed: str) -> list[str] | None:
    try:
        runs = json.loads(listed)
    except ValueError:
        return None
    if not isinstance(runs, list):
        return None
    found = [run.get("headSha") for run in runs if isinstance(run, dict)]
    return [sha for sha in found if isinstance(sha, str) and sha]


def refusal(repo_root: Path, workflow: Path, tag: str) -> str | None:
    if not (repo_root / workflow).is_file():
        return None
    argv = ["run", "list", "--workflow", workflow.name, "--status", "success"]
    listed = gh_cli.run([*argv, "--json", "headSha", "--limit", RUNS])
    proved = None if listed is None else _proved(listed)
    if proved is None:
        return (
            f"cannot read the runs of {workflow.name} with gh, so no consumer proof of HEAD is "
            "known; check `gh auth status`, then run this command again"
        )
    head = _tree(repo_root, "HEAD")
    if head is not None and any(_tree(repo_root, sha) == head for sha in proved):
        return None
    latest = f"the newest green run tested {proved[0][:12]}" if proved else "no run is green"
    branch = f"release-{tag}"
    start = f"gh workflow run {workflow.name} --ref"
    return (
        f"no green consumer proof has the files of HEAD ({latest}); run `{start} main` when HEAD "
        f"is the head of main, or else `git push origin HEAD:refs/heads/{branch}` and `{start} "
        f"{branch}`; wait for a green run, then run this command again"
    )
