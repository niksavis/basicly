from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CASES = Path("evals") / "skills"
SKILLS = Path(".basicly") / "core" / "skills"
PROJECTED = Path(".claude") / "skills"
PROMPT_HEAD = "---\nmax_turns: 10\nallowed_tools: [Read, Glob, Grep, Skill]\n---\n\n"
GRADER_HEAD = "---\ntype: llm\nweight: 1\n---\n\n"
SKILL_FOLDERS = ("references", "scripts", "assets")


def _fired(skill: str) -> str:
    return (
        f"---\ntype: tool_used\ntool: Skill\ninput_match: {skill}\n---\n\n"
        f"The agent loads the {skill} skill.\n"
    )


def cases(root: Path = ROOT) -> dict[str, str]:
    files: dict[str, str] = {}
    for source in sorted((root / SKILLS).glob("*/evals.yaml")):
        skill = source.parent.name
        tasks = (yaml.safe_load(source.read_text(encoding="utf-8")) or {}).get("tasks") or []
        for number, task in enumerate(tasks, start=1):
            case = (CASES / skill / f"task-{number}").as_posix()
            files[f"{case}/prompt.md"] = PROMPT_HEAD + str(task["query"]).strip() + "\n"
            for index, behavior in enumerate(task.get("expected_behavior") or [], start=1):
                files[f"{case}/graders/behavior-{index}.md"] = GRADER_HEAD + str(behavior) + "\n"
            files[f"{case}/graders/skill-fired.md"] = _fired(skill)
    return files


def committed(root: Path = ROOT) -> dict[str, str]:
    folder = root / CASES
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def drift(root: Path = ROOT) -> list[str]:
    want, have = cases(root), committed(root)
    return sorted(
        "/".join(Path(path).parts[2:4])
        + (
            ": missing"
            if path not in have
            else ": not in evals.yaml"
            if path not in want
            else ": differs"
        )
        for path in want.keys() | have.keys()
        if want.get(path) != have.get(path)
    )


def write(root: Path = ROOT) -> int:
    want = cases(root)
    for path in committed(root).keys() - want.keys():
        (root / path).unlink()
    for path, text in want.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return len({str(Path(path).parent.parent) for path in want if path.endswith("prompt.md")})


def _skill_md(root: Path, skill: str) -> str:
    source = yaml.safe_load((root / SKILLS / skill / "skill.yaml").read_text(encoding="utf-8"))
    head = f"---\nname: {skill}\ndescription: {json.dumps(source['description'])}\n---\n\n"
    return head + source["instructions"]


def plugin(root: Path, skill: str, out: Path) -> Path:
    target = out / f"basicly-{skill}"
    if target.exists():
        shutil.rmtree(target)
    manifest = {"name": f"basicly-{skill}", "version": "0.0.0", "description": f"basicly {skill}"}
    (target / ".claude-plugin").mkdir(parents=True)
    (target / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    projected = root / PROJECTED / skill
    if (projected / "SKILL.md").is_file():
        shutil.copytree(projected, target / "skills" / skill)
    else:
        (target / "skills" / skill).mkdir(parents=True)
        (target / "skills" / skill / "SKILL.md").write_text(
            _skill_md(root, skill), encoding="utf-8"
        )
        for name in SKILL_FOLDERS:
            if (root / SKILLS / skill / name).is_dir():
                shutil.copytree(root / SKILLS / skill / name, target / "skills" / skill / name)
    shutil.copytree(root / CASES / skill, target / "evals")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eval_cases.py")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    action.add_argument("--plugin", nargs=2, metavar=("SKILL", "OUT"))
    options = parser.parse_args(argv)
    if options.write:
        sys.stdout.write(f"wrote the cases of {write()} skills under {CASES.as_posix()}\n")
        return 0
    if options.plugin:
        skill, out = options.plugin
        sys.stdout.write(f"{plugin(ROOT, skill, Path(out))}\n")
        return 0
    found = drift()
    for line in found:
        sys.stderr.write(f"eval case drift: {line}\n")
    if found:
        sys.stderr.write("regenerate with: uv run python .scripts/eval_cases.py --write\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
