from __future__ import annotations

import json
from pathlib import Path

from . import checkout, consumer_proof, gh_cli

WORKFLOW = consumer_proof.NIGHTLY.name
RUNS = "50"
START = f"gh workflow run {WORKFLOW} --ref main"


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


def refusal(repo_root: Path, query: consumer_proof.Query | None = None) -> str | None:
    if not (repo_root / consumer_proof.NIGHTLY).is_file():
        return None
    query = query or gh_cli.run
    argv = ["run", "list", "--workflow", WORKFLOW, "--status", "success"]
    listed = query([*argv, "--json", "headSha", "--limit", RUNS])
    proved = None if listed is None else _proved(listed)
    if proved is None:
        return (
            f"cannot read the runs of {WORKFLOW} with gh, so no consumer proof of HEAD is "
            "known; check `gh auth status`, then run this command again"
        )
    head = _tree(repo_root, "HEAD")
    if head is not None and any(_tree(repo_root, sha) == head for sha in proved):
        return None
    latest = f"the newest green run tested {proved[0][:12]}" if proved else "no run is green"
    return (
        f"no green consumer proof has the files of HEAD ({latest}); run `{START}`, wait for a "
        "green run, then run this command again"
    )
