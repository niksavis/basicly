from __future__ import annotations

import ast
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from types import ModuleType

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE = Path("src/basicly")
CORE = Path(".basicly/core")
HOOKS = CORE / "hooks"
TRACKER_KIT = CORE / "kit/tracker"
RULESET = CORE / "kit/orch/orch_lessons/ruleset.json"
ARCHITECTURE = Path("docs/architecture/architecture.md")
TUTORIAL = Path("docs/tutorial/first-loop.md")
ROLES_HEADING = "## 30. Roles at dispatch"

SEAM_ONLY = (
    "tracker.owned_record(",
    "tracker.tracker_mode(",
    "tracker.ledger_dir(",
    "tracker.kit(",
)
WALL_CLOCK_EXEMPT = {
    "base_lock.py": "lock staleness subtracts a filesystem mtime, not a reading of ours",
    "supervise.py": "lock staleness subtracts a filesystem mtime, not a reading of ours",
    "policy.py": "the confirm-code TTL is persisted to disk and read back by another process",
}
STAMP_COMPARISON_EXEMPT = {"board_sections.py": 1, "board_wall.py": 1}
KIT_CLOCKS = frozenset({"time.time", "time.time_ns", "datetime.now", "datetime.utcnow"})
PERMITTED_KIT_CLOCKS = [("wall_clock", "time.time")]
FORWARD_INPUTS = frozenset({
    ".basicly/fragments/**",
    ".codex/rules/**",
    ".config/lefthook.*",
    ".github/skills/**",
    ".lefthook.*",
})
TECHNOLOGY_GLOB = re.compile(r"\*\*/\*\.[a-z0-9]+")
ONE_FILE_CHANGE = "src/basicly/tuning.py"
SECONDS_LONG = frozenset({
    "ruff",
    "ruff-format",
    "kit-deployment",
    "test-naming",
    "spend-accuracy",
    "no-comments",
    "docs-claims",
    "waivers",
    "release-notes",
    "corpus-drift",
    "lint-imports",
    "docs-citations",
    "invariants",
    "noqa-debt",
    "wired-or-deleted",
})


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _check_runner(root: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "invariant_check_runner", root / HOOKS / "check_runner.py"
    )
    if spec is None or spec.loader is None:
        raise FileNotFoundError("check_runner.py is missing; run basicly install")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def ruleset_places(root: Path) -> list[str]:
    rules = json.loads(_text(root / RULESET))["rules"]
    return [
        f"{rule['id']} lost its place in {rule['file']}"
        for rule in rules
        if rule["place"] != "local"
        and _flat(rule["anchor"]) not in _flat(_text(root / rule["file"]))
    ]


def seam_reads(root: Path) -> list[str]:
    return [
        f"{path.name}: {name}...) belongs in tracker.py"
        for path in sorted((root / ENGINE).glob("*.py"))
        if path.name != "tracker.py"
        for name in SEAM_ONLY
        if name in _text(path)
    ]


def _clock_fault(name: str, lines: list[str], number: int) -> str:
    if name not in WALL_CLOCK_EXEMPT:
        return lines[number - 1].strip()
    seam = "def _now(" in "\n".join(lines[max(0, number - 4) : number])
    return "" if seam else "outside the exempt _now() seam"


def engine_clocks(root: Path) -> list[str]:
    found: list[str] = []
    stamped: Counter[str] = Counter()
    exempt: set[str] = set()
    for path in sorted((root / ENGINE).glob("*.py")):
        lines = _text(path).splitlines()
        for number, line in enumerate(lines, 1):
            fault = None
            if ".total_seconds()" in line:
                stamped[path.name] += 1
                if path.name not in STAMP_COMPARISON_EXEMPT:
                    fault = "duration from a datetime difference"
            elif "time.time()" in line:
                fault = _clock_fault(path.name, lines, number)
                if not fault:
                    exempt.add(path.name)
            if fault:
                found.append(f"{path.name}:{number}: {fault}")
    held = {name: stamped[name] for name in STAMP_COMPARISON_EXEMPT}
    if held != STAMP_COMPARISON_EXEMPT:
        found.append(f"stamp comparisons moved: {STAMP_COMPARISON_EXEMPT} recorded, {held} found")
    found += [f"stale wall-clock exemption: {n}" for n in sorted(WALL_CLOCK_EXEMPT.keys() - exempt)]
    return found


def _dotted(node: ast.expr) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join(reversed([*parts, node.id])) if isinstance(node, ast.Name) else ""


def kit_clocks(root: Path) -> list[str]:
    found: list[tuple[str, str]] = []
    for path in sorted((root / TRACKER_KIT).glob("*.py")):
        tree = ast.parse(_text(path))
        owners = {
            line: node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                dotted = _dotted(node)
                if dotted in KIT_CLOCKS or node.attr == "total_seconds":
                    owner = owners.get(node.lineno, f"{path.name}:module")
                    found.append((owner, dotted or node.attr))
    if sorted(found) == sorted(PERMITTED_KIT_CLOCKS):
        return []
    return [f"wall-clock reads in the tracker kit: {sorted(found)}"]


def write_contexts(root: Path) -> list[str]:
    return [
        f"{path.name}:{node.lineno} builds a WriteContext, which only cli.py may do"
        for path in sorted((root / TRACKER_KIT).glob("*.py"))
        if path.name != "cli.py"
        for node in ast.walk(ast.parse(_text(path)))
        if isinstance(node, ast.Call)
        and (getattr(node.func, "attr", "") or getattr(node.func, "id", "")) == "WriteContext"
    ]


def hook_counts(root: Path) -> list[str]:
    entries = yaml.safe_load(_text(root / HOOKS / "hooks.yaml"))["hooks"]
    counts = Counter(str(entry.get("manager", "git")) for entry in entries)
    rows = re.findall(r"│ (git|claude|copilot)\s+│ (\d+)\s+│", _text(root / TUTORIAL))
    told = {manager: int(count) for manager, count in rows}
    held = {manager: counts[manager] for manager in ("git", "claude", "copilot")}
    return [] if told == held else [f"{TUTORIAL} counts the hooks {told}, hooks.yaml has {held}"]


def agent_counts(root: Path) -> list[str]:
    folder = root / CORE / "agents"
    sources = len(list(folder.glob("*/agent.yaml")))
    blocks = len(list((folder / "blocks").glob("*.block.yaml")))
    section = _text(root / ARCHITECTURE).partition(ROLES_HEADING)[2].partition("\n## ")[0]
    wanted = (f"{sources} agent.yaml sources", f"plus {blocks} shared blocks")
    return [f"{ARCHITECTURE} section 30 must say: {one}" for one in wanted if one not in section]


def input_globs(root: Path) -> list[str]:
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, text=True, check=True
    )
    paths = [PurePosixPath(name) for name in listed.stdout.split("\0") if name]
    runner = _check_runner(root)
    declared = {
        (name, glob)
        for mode in ("fast", "full")
        for name, globs in runner.load_inputs(root, mode).items()
        for glob in globs
    }
    found = [
        f"check {name!r} declares the input {glob!r}, which matches no tracked file"
        for name, glob in sorted(declared)
        if glob not in FORWARD_INPUTS
        and not TECHNOLOGY_GLOB.fullmatch(glob)
        and not any(path.full_match(glob) for path in paths)
    ]
    stale = FORWARD_INPUTS - {glob for _, glob in declared}
    return found + [f"stale forward input: {glob}" for glob in sorted(stale)]


def local_checks(root: Path) -> list[str]:
    runner = _check_runner(root)
    checks = [
        check
        for path in (root / "basicly.toml", *sorted((root / "basicly.d").glob("*.toml")))
        for check in tomllib.loads(_text(path)).get("verify", {}).get("checks", [])
    ]
    local = {check["name"] for check in checks if "fast" in (check.get("modes") or [])}
    chosen = local - set(runner.scoped_skips(root, "fast", [ONE_FILE_CHANGE]))
    return [
        f"check {name!r} runs before each push but is not listed as seconds long"
        for name in sorted(chosen - SECONDS_LONG)
    ]


RULES: tuple[Callable[[Path], list[str]], ...] = (
    ruleset_places,
    seam_reads,
    engine_clocks,
    kit_clocks,
    write_contexts,
    hook_counts,
    agent_counts,
    input_globs,
    local_checks,
)


def main() -> int:
    found = [(rule.__name__, fault) for rule in RULES for fault in rule(REPO_ROOT)]
    for name, fault in found:
        print(f"invariants: {name}: {fault}")
    if not found:
        print(f"invariants: {len(RULES)} repository rules hold")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
