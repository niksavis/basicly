from __future__ import annotations

import os
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

from . import __version__

if TYPE_CHECKING:
    from collections.abc import Callable


def wheel_url(version: str) -> str:
    return (
        f"https://github.com/niksavis/basicly/releases/download/v{version}/"
        f"basicly-{version}-py3-none-any.whl"
    )


DIST_SOURCE = wheel_url(__version__)
_RELEASE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def pinned_build(version: str) -> str | None:
    if _RELEASE.fullmatch(version) is None:
        return None
    return f"uvx --from {wheel_url(version)} basicly build"


def engine_gap(pinned: str | None, running: str = __version__) -> str | None:
    have, want = _RELEASE.fullmatch(running), _RELEASE.fullmatch(pinned or "")
    if have is None or want is None:
        return None
    if tuple(map(int, have.groups())) >= tuple(map(int, want.groups())):
        return None
    return (
        f"engine: this basicly is {running} and the repository pins {want.group()} in "
        ".basicly/state/install.json; upgrade it with: "
        f"uv tool install --force {wheel_url(want.group())}"
    )


def path_remedy() -> str:
    own = Path(sys.executable).parent
    places = [one for one in os.environ.get("PATH", "").split(os.pathsep) if Path(one) != own]
    if shutil.which("basicly", path=os.pathsep.join(places)):
        return ""
    return (
        "This shell has no `basicly` command yet. To add it, run: "
        f"uv tool install --python '>=3.14' {DIST_SOURCE}"
    )


UVX_COMMAND = f"uvx --from {DIST_SOURCE} basicly"

GENERATED_IGNORES: tuple[tuple[str, str], ...] = (
    (
        "basicly.local.toml",
        "Per-machine basicly overrides; harness keys win over basicly.toml.",
    ),
    (
        ".basicly/ledger/snapshot.jsonl",
        "Derived folds of the committed event log. The log is the truth; never commit a fold.",
    ),
    (".basicly/ledger/checkpoint-*.jsonl", ""),
    (".basicly/ledger/.events.lock", ""),
    (
        "*.basicly-bak",
        "Your copy of a file basicly replaced; delete it once you have merged what you want.",
    ),
    (
        "__pycache__/",
        "Bytecode the vendored hooks and kits write when they run. Untracked dirt here "
        "is not a tracker path, so it refuses the commit that folds the ledger.",
    ),
)


_PIN_PATTERN = re.compile(
    r"https://github\.com/niksavis/basicly/releases/download/v(?P<release>\d+\.\d+\.\d+)/"
    r"basicly-(?P=release)-py3-none-any\.whl"
    r"|git\+https://github\.com/niksavis/basicly@v\d+\.\d+\.\d+(?![#\w.])"
)


def repin(text: str) -> tuple[str, int]:

    repinned = _PIN_PATTERN.sub(DIST_SOURCE, text)
    if repinned == text:
        return text, 0
    moved = sum(1 for found in _PIN_PATTERN.finditer(text) if found.group() != DIST_SOURCE)
    return repinned, moved


def prepare_ci_runtime(text: str) -> str:
    command = re.compile(
        r"^(?P<indent> +)run: " + re.escape(UVX_COMMAND) + r" hooks-check$", re.MULTILINE
    )
    return (
        command.sub(
            lambda match: (
                f"{match['indent']}run: |\n"
                f"{match['indent']}  {UVX_COMMAND} hooks-build --runtime-only\n"
                f"{match['indent']}  {UVX_COMMAND} hooks-check"
            ),
            text,
        )
        if "hooks-build --runtime-only" not in text
        else text
    )


VSCODE_TASKS_JSON = """\
{
  // Scaffolded by `basicly install`; yours to edit — install never overwrites it.
  "version": "2.0.0",
  "tasks": [
    {
      "label": "basicly: build",
      "detail": "Regenerate agent instruction files after editing overlay fragments",
      "type": "shell",
      "command": "@UVX@ build",
      "problemMatcher": []
    },
    {
      "label": "basicly: skills-build",
      "detail": "Re-project skills into every agent root",
      "type": "shell",
      "command": "@UVX@ skills-build",
      "problemMatcher": []
    },
    {
      "label": "basicly: hooks-build",
      "detail": "Re-project and activate the git hooks",
      "type": "shell",
      "command": "@UVX@ hooks-build",
      "problemMatcher": []
    },
    {
      "label": "basicly: update",
      "detail": "Install or upgrade: converge core, projections, skills, and hooks",
      "type": "shell",
      "command": "@UVX@ install",
      "problemMatcher": []
    },
    {
      "label": "basicly: uninstall",
      "detail": "Remove everything basicly manages (overlay and config survive)",
      "type": "shell",
      "command": "@UVX@ uninstall",
      "problemMatcher": []
    }
  ]
}
""".replace("@UVX@", UVX_COMMAND)

CONSUMER_CI_WORKFLOW = """\
# Scaffolded by `basicly install`; yours to edit — install never overwrites it.
name: basicly-gates

# Tracker-only pushes skip CI: the harness loop necessarily commits tracker state
# separately from the work, and the local commit-msg hooks are the deterministic
# floor for those commits. Both stores are named while both exist.
"on":
  push:
    branches: [main]
    paths-ignore:
      - ".basicly/ledger/**"
  pull_request:
    branches: [main]
    paths-ignore:
      - ".basicly/ledger/**"
  workflow_dispatch:
    inputs:
      base:
        description: Full ancestor commit SHA for bounded manual validation
        required: false
        type: string
      all_history:
        description: Explicitly audit all commits reachable from this revision
        required: false
        default: false
        type: boolean

permissions:
  contents: read

jobs:
  commit-messages:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: Validate commit messages
        shell: bash
        env:
          BASICLY_CI_EVENT: ${{ github.event_name }}
          BASICLY_CI_HEAD: ${{ github.event.pull_request.head.sha || github.sha }}
          BASICLY_CI_BASE: ${{ github.event.pull_request.base.sha || inputs.base }}
          BASICLY_CI_BEFORE: ${{ github.event.before }}
          BASICLY_CI_ALL_HISTORY: ${{ inputs.all_history }}
        run: |
          range="$(python3 .basicly/core/hooks/commit-range.py)"
          echo "Checking commit messages in range: ${range}"
          commits_file="$(mktemp)"
          git log --format='%H' "$range" > "$commits_file"
          failed=0
          while IFS= read -r sha; do
            [ -z "${sha}" ] && continue
            msg_file="$(mktemp)"
            git log -1 --format='%B' "${sha}" > "${msg_file}"
            python3 .basicly/core/hooks/commit-msg.py "${msg_file}" || failed=1
            rm -f "${msg_file}"
          done < "$commits_file"
          rm -f "$commits_file"
          exit "${failed}"

  gates:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - name: Catalog lint
        run: @UVX@ catalog lint
      - name: Projection drift check
        run: @UVX@ check
      - name: Skill projection drift check
        run: @UVX@ skills-check
      - name: Prepare bundled Lefthook runtime
        run: @UVX@ hooks-build --runtime-only
      - name: Hook wiring drift check
        run: @UVX@ hooks-check
      - name: Configured verify checks
        run: @UVX@ verify --mode full --ci
""".replace("@UVX@", UVX_COMMAND)

OVERLAY_FRAGMENT_STUBS: dict[str, str] = {
    "project/project-overview.fragment.yaml": """\
schema_version: 1
id: project-overview
description: What this project is - purpose, stack, entry points.
category: project
priority: critical
applies_to: [all]
tags: [overview, priming]
# Draft until you fill it in: set `status: active` and run `basicly build`.
status: draft
title: Project Overview
body: |
  - Purpose: TODO - what this project does and who uses it, in 1-2 lines.
  - Stack: TODO - the languages, frameworks, and versions that matter (e.g. Python 3.14 + uv).
  - Entry points: TODO - the main binary/module/service and where it lives.
  - Architecture docs: TODO - pointer to the authoritative doc; do not embed a directory map here.
""",
    "commands/commands.fragment.yaml": """\
schema_version: 1
id: commands
description: Verbatim-runnable commands for everyday development.
category: commands
priority: high
applies_to: [all]
tags: [commands, build, test]
# Draft until you fill it in: set `status: active` and run `basicly build`.
status: draft
title: Commands
body: |
  Commands in code fences are exact - run them verbatim instead of improvising variants.

  Setup:

  ```sh
  # TODO: dependency install (e.g. uv sync --group dev)
  ```

  Test:

  ```sh
  # TODO: full test suite (e.g. uv run pytest -q)
  ```

  Single test:

  ```sh
  # TODO: one test file or case (e.g. uv run pytest tests/test_x.py -q)
  ```

  Lint / format:

  ```sh
  # TODO: linter and formatter (e.g. uv run ruff check)
  ```
""",
}


FOREIGN_TOOLING: tuple[tuple[str, str], ...] = (
    (
        ".pre-commit-config.yaml",
        "add `exclude: ^\\.basicly/core/` to each hook of your own that scans the repo; "
        "basicly's own hooks lint the core on purpose and must not carry it",
    ),
    ("ruff.toml", 'add `extend-exclude = [".basicly/core"]`'),
    (".ruff.toml", 'add `extend-exclude = [".basicly/core"]`'),
    (".prettierignore", "add a `.basicly/core/` line"),
    (".eslintignore", "add a `.basicly/core/` line"),
)

CORE_EXCLUDE_HEADING = (
    "Your repo drives its own linters or formatters. The managed core is tracked, so "
    "tooling scoped to the repo root will lint and rewrite it. Exclude `.basicly/core/`:"
)

CLAUDE_SHADOW_NOTE = (
    "You have a root CLAUDE.md and install just wrote .claude/CLAUDE.md. Claude Code "
    "loads both, so they are now two always-on instruction files. Nothing overwrote "
    "yours — decide what belongs in each, or move yours into the overlay."
)


SECRET_SCANNERS: tuple[tuple[str, str], ...] = (
    (".secrets.baseline", "detect-secrets"),
    (".gitleaks.toml", "gitleaks"),
    ("gitleaks.toml", "gitleaks"),
    (".trufflehogignore", "trufflehog"),
)

LEDGER_EXCLUDE_HEADING = (
    "Your repo runs a secret scanner. The tracker ledger carries a sha256 provenance "
    "digest on every imported record, which any scanner flags as high-entropy hex — one "
    "hit per record. Exclude `.basicly/ledger/` rather than baselining it; the digests "
    "are rewritten on every import. Detected:"
)


def _secret_scanners(repo_root: Path) -> list[str]:
    found = {name: path for path, name in SECRET_SCANNERS if (repo_root / path).is_file()}
    precommit = repo_root / ".pre-commit-config.yaml"
    if precommit.is_file():
        text = precommit.read_text(encoding="utf-8")
        for name in ("detect-secrets", "gitleaks", "trufflehog"):
            if name in text:
                found.setdefault(name, ".pre-commit-config.yaml")
    return [f"  {path}: {name}" for name, path in sorted(found.items())]


CORE_PATH_MARKER = ".basicly/core"
RUFF_EXCLUDE_KEYS = ("exclude", "extend-exclude")
_YAML_EXCLUDE = re.compile(r"^\s*(?:-\s+)?exclude\s*:(?P<value>.*)$")
_YAML_ENTRY = re.compile(r"^\s*(?:-\s+)?entry\s*:(?P<value>.*)$")
MANAGED_HOOK_DIR = ".basicly/core/hooks/"


def _ruff_excludes_core(table: object) -> bool:

    if not isinstance(table, dict):
        return False
    for key in RUFF_EXCLUDE_KEYS:
        entries = table.get(key)
        if isinstance(entries, list) and any(
            isinstance(entry, str) and CORE_PATH_MARKER in entry for entry in entries
        ):
            return True
    return False


def _toml_excludes_core(path: Path, *, section: str = "") -> bool:

    try:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError, tomllib.TOMLDecodeError:
        return False
    table: object = parsed
    for name in filter(None, section.split(".")):
        if not isinstance(table, dict):
            return False
        table = table.get(name, {})
    return _ruff_excludes_core(table)


def _yaml_excludes_core(path: Path) -> bool:

    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    if not _scans_beyond_the_managed_core(text):
        return True
    return any(
        CORE_PATH_MARKER in found.group("value")
        for line in text.splitlines()
        if (found := _YAML_EXCLUDE.match(line)) is not None
    )


def _scans_beyond_the_managed_core(text: str) -> bool:

    entries = [
        found.group("value")
        for line in text.splitlines()
        if (found := _YAML_ENTRY.match(line)) is not None
    ]
    return any(MANAGED_HOOK_DIR not in entry for entry in entries) if entries else True


def _ignore_file_excludes_core(path: Path) -> bool:

    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    return any(
        CORE_PATH_MARKER in line
        for raw in text.splitlines()
        if (line := raw.strip()) and not line.startswith("#")
    )


CORE_EXCLUSION_READERS: dict[str, Callable[[Path], bool]] = {
    ".pre-commit-config.yaml": _yaml_excludes_core,
    "ruff.toml": _toml_excludes_core,
    ".ruff.toml": _toml_excludes_core,
    ".prettierignore": _ignore_file_excludes_core,
    ".eslintignore": _ignore_file_excludes_core,
}


def _needs_core_exclusion(name: str, path: Path) -> bool:

    return not CORE_EXCLUSION_READERS[name](path)


DOCSTRING_CODE = re.compile(r"^D\d*$")
DOCSTRING_HEADING = (
    "Your ruff config requires docstrings, and basicly's no-comments hook refuses them, so "
    "the first commit that touches a .py file is refused by one gate or the other. Drop the "
    "D rules from the ruff selection, then strip each file you touch with "
    "`python .basicly/core/kit/comments/cli.py fix <path>`:"
)


def _ruff_tables(repo_root: Path) -> list[tuple[str, dict]]:

    found = []
    for name in ("ruff.toml", ".ruff.toml", "pyproject.toml"):
        path = repo_root / name
        if not path.is_file():
            continue
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except OSError, tomllib.TOMLDecodeError:
            continue
        table = data.get("tool", {}).get("ruff") if name == "pyproject.toml" else data
        if isinstance(table, dict):
            lint = table.get("lint")
            found.append((name, {**table, **(lint if isinstance(lint, dict) else {})}))
    return found


def docstring_contradictions(repo_root: Path) -> list[str]:

    lines = []
    for name, table in _ruff_tables(repo_root):
        chosen = [*table.get("select", []), *table.get("extend-select", [])]
        dropped = {*table.get("ignore", []), *table.get("extend-ignore", [])}
        codes = [str(code) for code in chosen if DOCSTRING_CODE.match(str(code)) or code == "ALL"]
        if codes and "D" not in dropped:
            lines.append(f"  {name}: selects {', '.join(codes)}")
    return [DOCSTRING_HEADING, *lines] if lines else []


def install_notes(repo_root: Path) -> list[str]:
    notes: list[str] = list(docstring_contradictions(repo_root))
    found = [
        (name, advice)
        for name, advice in FOREIGN_TOOLING
        if (repo_root / name).is_file() and _needs_core_exclusion(name, repo_root / name)
    ]
    pyproject = repo_root / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8")
        if "[tool.ruff]" in text and not _toml_excludes_core(pyproject, section="tool.ruff"):
            found.append((
                "pyproject.toml",
                'add `extend-exclude = [".basicly/core"]` under [tool.ruff]',
            ))
    if found:
        notes.append(CORE_EXCLUDE_HEADING)
        notes.extend(f"  {name}: {advice}" for name, advice in found)
    if scanners := _secret_scanners(repo_root):
        notes.append(LEDGER_EXCLUDE_HEADING)
        notes.extend(scanners)
    if (repo_root / "CLAUDE.md").is_file():
        notes.append(CLAUDE_SHADOW_NOTE)
    return notes
