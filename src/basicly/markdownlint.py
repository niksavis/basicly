from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

import yaml

from . import agents, checkout, output_styles, skills, third_party_notices
from .catalog import bundled_catalog_root
from .hooks import load_hook_specs, selected_hook_specs

CONFIG = ".markdownlint-cli2.jsonc"
CONFIG_FILE = "basicly.toml"
SETTINGS = (
    CONFIG_FILE,
    "basicly.local.toml",
    "basicly.d",
    "package.json",
    "node_modules/markdownlint-cli2",
)
SETTING = "[hooks.markdownlint]\nenabled = false\n"
OFF_SETTING = "# [hooks.markdownlint]\n# enabled = false\n"
OFF_NOTE = (
    f"markdownlint: off in the new {CONFIG_FILE}, because this repository has no package.json. "
    "To turn it on, run `npm install --save-dev markdownlint-cli2` and set "
    f"[hooks.markdownlint] enabled = true in {CONFIG_FILE}"
)
CLI2_CONFIGS = (CONFIG, ".markdownlint-cli2.yaml")
SCRIPTED_CONFIGS = (".markdownlint-cli2.cjs", ".markdownlint-cli2.mjs")
RULE_CONFIGS = (".markdownlint.jsonc", ".markdownlint.json", ".markdownlint.yaml")
JSONC_NOISE = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/|,(?=\s*[}\]])', re.DOTALL)


def _selected(selection: frozenset[str] | None) -> bool:
    specs = selected_hook_specs(load_hook_specs(), selection)
    return any(spec.id == "markdownlint" for spec in specs)


def require_prerequisites(repo_root: Path, selection: frozenset[str] | None) -> None:
    if not _selected(selection):
        return
    result = checkout.run(
        [
            sys.executable,
            str(bundled_catalog_root() / "hooks" / "markdownlint.py"),
            "--check-prerequisites",
        ],
        cwd=repo_root,
        check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or "markdownlint prerequisite check failed")


def first_install(
    repo_root: Path, selection: frozenset[str] | None, core_root: Path
) -> tuple[bool, bool]:
    fresh = not (repo_root / core_root).exists()
    off = (
        fresh and _selected(selection) and not any((repo_root / name).exists() for name in SETTINGS)
    )
    if off:
        print(OFF_NOTE)
    else:
        require_prerequisites(repo_root, selection)
    configured = any(repo_root.glob(".markdownlint*")) or "markdownlint-cli2" in _document(
        repo_root / "package.json"
    )
    return off, fresh and not configured


def switch_off(repo_root: Path, config: str, *, write: bool) -> None:
    if not write:
        return
    if OFF_SETTING not in config:
        raise ValueError(f"{CONFIG_FILE} lacks the hooks.markdownlint setting to switch off")
    (repo_root / CONFIG_FILE).write_text(config.replace(OFF_SETTING, SETTING), encoding="utf-8")
    print(f"Wrote {CONFIG_FILE}")


def _document(path: Path) -> dict[str, object]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def config_text(repo_root: Path, core_root: Path, manifest: Path) -> str:
    outputs = _document(repo_root / manifest).get("outputs")
    files = [repo_root / name for name in (outputs if isinstance(outputs, dict) else ())]
    files += [
        root.target(repo_root, agent.slug)
        for agent in agents.discover_agents(agents.default_agent_roots(repo_root))
        for root in agents.output_roots(agent)
    ]
    files.append(repo_root / third_party_notices.CONSUMER_NOTICES)
    files += [
        root / f"{style.slug}.md"
        for style in output_styles.discover_styles(repo_root)
        for root in output_styles.resolve_style_roots(repo_root, None)
    ]
    folders = [repo_root / core_root] + [
        root / skill.slug
        for skill in skills.discover_skills(repo_root)
        for root in skills.resolve_skill_roots(repo_root, None)
    ]
    found = {path.relative_to(repo_root).as_posix() for path in files if path.is_file()}
    found |= {f"{path.relative_to(repo_root).as_posix()}/**" for path in folders if path.is_dir()}
    return json.dumps({"ignores": sorted(found)}, indent=2) + "\n"


def _settings(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".yaml":
        found = yaml.safe_load(text)
    else:
        found = json.loads(JSONC_NOISE.sub(lambda match: match.group(1) or "", text))
    return found if isinstance(found, dict) else {}


def _line_length_off(rules: object) -> bool:
    if not isinstance(rules, dict):
        return False
    named = [rules[key] for key in ("MD013", "line-length") if key in rules]
    return False in named or (not named and rules.get("default") is False)


def _own_ignores(repo_root: Path) -> list[str] | None:
    if any((repo_root / name).exists() for name in SCRIPTED_CONFIGS):
        return None
    runs = [_settings(repo_root / name) for name in CLI2_CONFIGS if (repo_root / name).is_file()]
    packaged = _document(repo_root / "package.json").get("markdownlint-cli2")
    if isinstance(packaged, dict):
        runs.append(packaged)
    rules = [_settings(repo_root / name) for name in RULE_CONFIGS if (repo_root / name).is_file()]
    if not runs and not rules:
        return None
    if any(map(_line_length_off, [*(run.get("config") for run in runs), *rules])):
        return None
    listed = [run.get("ignores") for run in runs]
    return [str(entry) for entries in listed if isinstance(entries, list) for entry in entries]


def _ignored(entry: str, patterns: list[str]) -> bool:
    sample = entry.replace("**", "references/sample.md")
    return any(
        re.match(glob.translate(one + below, recursive=True, include_hidden=True), sample)
        for one in (pattern.removeprefix("./").rstrip("/") for pattern in patterns)
        for below in ("", "/**")
    )


def report_missing_ignores(repo_root: Path, core_root: Path, manifest: Path) -> None:
    try:
        ignores = _own_ignores(repo_root)
    except OSError, ValueError, yaml.YAMLError:
        return
    if ignores is None:
        return
    wanted = json.loads(config_text(repo_root, core_root, manifest))["ignores"]
    missing = [entry for entry in wanted if not _ignored(entry, ignores)]
    if not missing:
        return
    print(
        f"markdownlint: your config does not ignore {len(missing)} generated path(s), so MD013 "
        'line length can fail on them. Add them to "ignores" in your markdownlint-cli2 config; '
        "basicly does not edit it:"
    )
    for entry in missing:
        print(f'  "{entry}",')
