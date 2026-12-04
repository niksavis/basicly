from __future__ import annotations

import argparse
import json
import shlex
from collections.abc import Iterator
from itertools import takewhile
from pathlib import Path

import runner
from orch_lessons.log import RefusedError
from orch_state import store

from orch_relay.install import NAME

CONFIG = "landing.json"
KEY = "tool_repos"
BARE = "gh pr merge"
TOOL = "basicly worktree merge"
LANES = Path(".git") / "basicly-worktrees"
SEPARATORS = frozenset("();<>|&")
WARNING = (
    "orch decide warns: the push action for {repo} names a bare gh pr merge, but {repo} lands "
    "through its landing tool ({config} in the orch store); a gh pr merge writes no "
    "landing-verification artifact, so the tracker close refuses --landed. Name the tool "
    "instead: basicly worktree merge LANE --bead ID --delivery pr"
)
EXAMPLE = 'for example {"tool_repos": ["niksavis/basicly"]}'


def tool_repos(root: Path | None) -> frozenset[str]:
    path = root / CONFIG if root is not None else None
    if path is None or not path.is_file():
        return frozenset()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RefusedError(f"{path} is not readable JSON; {EXAMPLE}") from error
    found = value.get(KEY) if isinstance(value, dict) else None
    if not isinstance(found, list) or not all(isinstance(r, str) and r for r in found):
        raise RefusedError(f"{path} needs {KEY} as a list of repository names; {EXAMPLE}")
    return frozenset(found)


def warning(root: Path | None, item: str, repo: str, action: str) -> str | None:
    if item != "push" or BARE not in action or TOOL in action:
        return None
    return WARNING.format(repo=repo, config=CONFIG) if repo in tool_repos(root) else None


def _words(line: str) -> list[str]:
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return line.split()


def _merge_flags() -> argparse.ArgumentParser:
    flags = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    flags.add_argument("lane", nargs="?", default="")
    for name in ("--bead", "--mode", "--delivery", "--wait"):
        flags.add_argument(name, default="")
    flags.add_argument("--close", action="store_true")
    return flags


def _merges(action: str) -> Iterator[argparse.Namespace]:
    tool = TOOL.split()
    for line in action.replace("\\\n", " ").splitlines():
        words = _words(line)
        for at in range(len(words)):
            if words[at : at + len(tool)] != tool:
                continue
            given = takewhile(lambda word: not SEPARATORS.issuperset(word), words[at + len(tool) :])
            try:
                yield _merge_flags().parse_known_args(list(given))[0]
            except argparse.ArgumentError as error:
                raise RefusedError(f"orch decide refuses the {TOOL} action: {error}") from None


def _git(folder: Path, *args: str) -> runner.Done:
    return runner.git_read(["rev-list", *args], str(folder))


def _check_lane(folder: Path, lane: str) -> None:
    held = store.read(folder / LANES / f"{lane}.json") if NAME.fullmatch(lane) else {}
    base, branch = held.get("base"), held.get("branch")
    if not isinstance(base, str) or not isinstance(branch, str):
        return
    head = _git(folder, "-n", "1", f"refs/heads/{branch}", "--")
    if head.code != 0:
        raise RefusedError(
            f"orch decide refuses the landing of lane {lane}: git cannot read its branch "
            f"{branch}: {head.err.strip()}"
        )
    if _git(folder, "-n", "1", f"refs/heads/{base}", "--").code != 0:
        raise RefusedError(
            f"orch decide refuses the landing of lane {lane}: its lane record names the base "
            f"branch {base}, which does not exist; rebuild the lane on an existing base branch"
        )
    above = ["--merges", f"refs/heads/{branch}", "--not", f"refs/heads/{base}"]
    merges = _git(folder, *above, f"--remotes=*/{base}").out.split()
    if merges:
        raise RefusedError(
            f"orch decide refuses the landing of lane {lane}: {branch} holds {len(merges)} merge "
            f"commit(s) above {base}, which the landing tool cannot replay; check with "
            f"git rev-list --merges {base}..{branch} and rebuild the lane without them"
        )


def check(root: Path | None, item: str, repo: str, action: str) -> None:
    if item != "push":
        return
    for merge in _merges(action):
        if merge.close and merge.delivery != "pr" and merge.mode != "ci":
            raise RefusedError(
                f"orch decide refuses {TOOL} {merge.lane} --close without --delivery pr or "
                "--mode ci: --close confirms the record from the landing workflows; "
                "add --delivery pr"
            )
        if root is not None:
            workspace, name = root.resolve().parent, repo.rstrip("/").rsplit("/", 1)[-1]
            _check_lane(workspace if name == workspace.name else workspace / name, merge.lane)
