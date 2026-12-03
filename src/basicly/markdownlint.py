from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from . import agents, checkout, output_styles, skills
from .catalog import bundled_catalog_root
from .hooks import load_hook_specs, selected_hook_specs

CONFIG = ".markdownlint-cli2.jsonc"
CONFIG_FILE = "basicly.toml"
LOCAL_CONFIG_FILE = "basicly.local.toml"
SETTING = "[hooks.markdownlint]\nenabled = false\n"
OFF_SETTING = "# [hooks.markdownlint]\n# enabled = false\n"
PACKAGE = Path("node_modules") / "markdownlint-cli2"
OFF_NOTE = (
    f"markdownlint: off in the new {CONFIG_FILE}, because this repository has no package.json. "
    "To turn it on, run `npm install --save-dev markdownlint-cli2` and set "
    f"[hooks.markdownlint] enabled = true in {CONFIG_FILE}"
)


@dataclass(frozen=True)
class FirstInstall:
    off: bool = False
    unconfigured: bool = False


def _starts_without_node(repo_root: Path) -> bool:
    settings = (CONFIG_FILE, LOCAL_CONFIG_FILE, "basicly.d", "package.json", PACKAGE)
    return not any((repo_root / name).exists() for name in settings)


def require_prerequisites(
    repo_root: Path, selection: frozenset[str] | None, core_root: Path
) -> FirstInstall:
    selected = selected_hook_specs(load_hook_specs(), selection)
    if not any(spec.id == "markdownlint" for spec in selected):
        return FirstInstall()
    unconfigured = _unconfigured(repo_root, core_root)
    if _starts_without_node(repo_root):
        print(OFF_NOTE)
        return FirstInstall(off=True, unconfigured=unconfigured)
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
    return FirstInstall(unconfigured=unconfigured)


def record_setting(repo_root: Path, first: FirstInstall, *, dry_run: bool) -> None:
    if dry_run or not first.off:
        return
    path = repo_root / CONFIG_FILE
    text = path.read_text(encoding="utf-8")
    if OFF_SETTING not in text:
        raise ValueError(f"{CONFIG_FILE} lacks the hooks.markdownlint setting to switch off")
    path.write_text(text.replace(OFF_SETTING, SETTING), encoding="utf-8")


def _document(path: Path) -> dict[str, object]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _unconfigured(repo_root: Path, core_root: Path) -> bool:
    return not (
        (repo_root / core_root).exists()
        or any(repo_root.glob(".markdownlint*"))
        or "markdownlint-cli2" in _document(repo_root / "package.json")
    )


def generated_markdown(repo_root: Path, core_root: Path, manifest: Path) -> list[str]:
    outputs = _document(repo_root / manifest).get("outputs")
    files = [repo_root / name for name in (outputs if isinstance(outputs, dict) else ())]
    files += [
        root.target(repo_root, agent.slug)
        for agent in agents.discover_agents(agents.default_agent_roots(repo_root))
        for root in agents.output_roots(agent)
    ]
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
    return sorted(found)


def ignore_generated(repo_root: Path, first: FirstInstall, core_root: Path, manifest: Path) -> None:
    if not first.unconfigured:
        return
    ignores = generated_markdown(repo_root, core_root, manifest)
    text = json.dumps({"ignores": ignores}, indent=2) + "\n"
    (repo_root / CONFIG).write_text(text, encoding="utf-8")
    print(f"Wrote {CONFIG}: markdownlint skips the files that basicly generates")
