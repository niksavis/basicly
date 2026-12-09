from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SKILLS = _REPO_ROOT / ".basicly" / "core" / "skills"
_SCRIPTS = _SKILLS / "skill-creator" / "scripts"
_ADAPTED_SKILLS = (_SKILLS / "skill-creator", _SKILLS / "find-skills")
_TRIGGER = "trigger_check.py"
_BENCHMARK = "benchmark.py"

_NETWORK_AT_RUNTIME = re.compile(
    r"fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.sheetjs\.com|cdn\.jsdelivr\.net|unpkg\.com"
    r"|\.claude/commands"
)

_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake claude is a shebang script"
)


def _env(path: str | None = None) -> dict[str, str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if path is not None:
        env["PATH"] = path
    return env


def _run_script(
    name: str, *args: str, cwd: Path, path: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-S", str(_SCRIPTS / name), *args],
        cwd=cwd,
        env=_env(path),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


@pytest.mark.parametrize("name", (_TRIGGER, _BENCHMARK))
def test_each_script_prints_usage_with_the_standard_library_alone(
    name: str, tmp_path: Path
) -> None:
    completed = _run_script(name, "--help", cwd=tmp_path)

    assert completed.returncode == 0, completed.stderr
    assert "usage:" in completed.stdout


def _fake_claude(bin_dir: Path, log: Path, mode: str) -> None:
    bin_dir.mkdir()
    script = bin_dir / "claude"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys, time\n"
        "from pathlib import Path\n"
        "root = Path('.claude')\n"
        "probes = sorted(p.name for p in (root / 'skills').iterdir())\n"
        "heads = [(root / 'skills' / p / 'SKILL.md').read_text().splitlines()[1] for p in probes]\n"
        "seen = {'probes': probes, 'heads': heads, 'argv': sys.argv[1:]}\n"
        f"Path({str(log)!r}).write_text(json.dumps(seen))\n"
        f"mode = {mode!r}\n"
        "if mode == 'fail':\n"
        "    sys.exit(3)\n"
        "if mode == 'hang':\n"
        "    time.sleep(30)\n"
        "name = probes[0] if mode == 'trigger' else 'some-other-skill'\n"
        "text = json.dumps({'skill': name})\n"
        "cut = len(text) // 2\n"
        "events = [\n"
        "    {'type': 'content_block_start', 'index': 1,"
        " 'content_block': {'type': 'tool_use', 'name': 'Skill', 'input': {}}},\n"
        "    {'type': 'content_block_delta', 'index': 1,"
        " 'delta': {'type': 'input_json_delta', 'partial_json': text[:cut]}},\n"
        "    {'type': 'content_block_delta', 'index': 1,"
        " 'delta': {'type': 'input_json_delta', 'partial_json': text[cut:]}},\n"
        "    {'type': 'content_block_stop', 'index': 1},\n"
        "]\n"
        "for event in events:\n"
        "    print(json.dumps({'type': 'stream_event', 'event': event}), flush=True)\n",
        encoding="utf-8",
    )
    script.chmod(0o755)


def _project(tmp_path: Path, should_trigger: bool = True) -> Path:
    project = tmp_path / "project"
    (project / "skill").mkdir(parents=True)
    (project / "skill" / "SKILL.md").write_text(
        "---\nname: charts\ndescription: Draws charts from tables.\n---\n\n# Charts\n",
        encoding="utf-8",
    )
    (project / "prompts.json").write_text(
        json.dumps([{"prompt": "chart the quarterly sales", "should_trigger": should_trigger}]),
        encoding="utf-8",
    )
    return project


def _trigger(project: Path, path: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return _run_script(
        _TRIGGER,
        "skill",
        "prompts.json",
        "--runs",
        "1",
        "--timeout",
        "5",
        *extra,
        cwd=project,
        path=path,
    )


def _leftovers(project: Path) -> list[str]:
    skills = project / ".claude" / "skills"
    return sorted(p.name for p in skills.iterdir()) if skills.is_dir() else []


@_POSIX_ONLY
def test_trigger_check_counts_a_skill_call_split_across_deltas_and_removes_the_probe(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path)
    log = tmp_path / "log.json"
    _fake_claude(tmp_path / "bin", log, "trigger")

    completed = _trigger(project, str(tmp_path / "bin"), "--model", "some-model")

    assert completed.returncode == 0, completed.stderr
    seen = json.loads(log.read_text(encoding="utf-8"))
    assert len(seen["probes"]) == 1
    assert seen["probes"][0].startswith("charts-probe-")
    assert seen["heads"] == [f"name: {seen['probes'][0]}"]
    assert seen["argv"][:2] == ["-p", "chart the quarterly sales"]
    assert {"stream-json", "--include-partial-messages"} <= set(seen["argv"])
    assert seen["argv"][-2:] == ["--model", "some-model"]
    report = json.loads(completed.stdout)
    assert report["summary"] == {"total": 1, "passed": 1, "failed": 0}
    assert report["results"][0]["triggers"] == 1
    assert _leftovers(project) == []
    assert not (project / ".claude" / "commands").exists()


@_POSIX_ONLY
def test_trigger_check_passes_a_negative_prompt_when_another_skill_is_called(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, should_trigger=False)
    _fake_claude(tmp_path / "bin", tmp_path / "log.json", "other")

    completed = _trigger(project, str(tmp_path / "bin"))

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["summary"] == {"total": 1, "passed": 1, "failed": 0}
    assert _leftovers(project) == []


@_POSIX_ONLY
@pytest.mark.parametrize("mode", ["fail", "hang"])
def test_trigger_check_counts_a_failed_or_timed_out_run_as_failed_and_removes_the_probe(
    tmp_path: Path, mode: str
) -> None:
    project = _project(tmp_path, should_trigger=False)
    _fake_claude(tmp_path / "bin", tmp_path / "log.json", mode)

    completed = _run_script(
        _TRIGGER, "skill", "prompts.json", "--timeout", "2", cwd=project, path=str(tmp_path / "bin")
    )

    assert completed.returncode == 0, completed.stderr
    assert "warning: run failed" in completed.stderr
    assert json.loads(completed.stdout)["summary"] == {"total": 1, "passed": 0, "failed": 1}
    assert _leftovers(project) == []


def test_trigger_check_counts_a_missing_claude_as_failed_and_removes_the_probe(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path)
    empty = tmp_path / "no-claude-here"
    empty.mkdir()

    completed = _trigger(project, str(empty))

    assert completed.returncode == 0, completed.stderr
    assert "warning: run failed" in completed.stderr
    assert json.loads(completed.stdout)["summary"]["failed"] == 1
    assert _leftovers(project) == []


def test_trigger_check_refuses_a_case_without_a_prompt_key(tmp_path: Path) -> None:
    project = _project(tmp_path)
    (project / "prompts.json").write_text(
        json.dumps([{"query": "chart it", "should_trigger": True}]), encoding="utf-8"
    )

    completed = _trigger(project, str(tmp_path))

    assert completed.returncode == 2
    assert '"prompt"' in completed.stderr
    assert _leftovers(project) == []


def _write_run(root: Path, case: str, arm: str, run: str, data: object) -> Path:
    path = root / case / arm / f"{run}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _table_row(text: str, case: str, arm: str) -> list[str]:
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells[:2] == [case, arm]:
            return cells
    raise AssertionError(f"no row for {case} {arm}")


def test_benchmark_prints_mean_spread_runs_and_the_arm_difference(tmp_path: Path) -> None:
    results = tmp_path / "results"
    _write_run(
        results, "task-1", "with", "1", {"passed": 4, "total": 4, "seconds": 10, "tokens": 100}
    )
    _write_run(
        results, "task-1", "with", "2", {"passed": 2, "total": 4, "seconds": 20, "tokens": 300}
    )
    _write_run(results, "task-1", "without", "1", {"passed": 1, "total": 4, "seconds": 5})
    _write_run(results, "task-1", "without", "2", {"passed": 1, "total": 4})
    markdown = tmp_path / "out" / "benchmark.md"

    completed = _run_script(_BENCHMARK, str(results), "--markdown", str(markdown), cwd=tmp_path)

    assert completed.returncode == 0, completed.stderr
    assert _table_row(completed.stdout, "task-1", "with") == [
        "task-1",
        "with",
        "0.75",
        "0.50",
        "1.00",
        "2",
        "15.0",
        "200.0",
    ]
    assert _table_row(completed.stdout, "task-1", "without") == [
        "task-1",
        "without",
        "0.25",
        "0.25",
        "0.25",
        "2",
        "unknown",
        "unknown",
    ]
    assert "| task-1 | +0.50 |" in completed.stdout
    assert markdown.read_text(encoding="utf-8") == completed.stdout


def test_benchmark_compares_two_arms_named_by_flags(tmp_path: Path) -> None:
    results = tmp_path / "results"
    _write_run(results, "task-1", "new", "1", {"passed": 3, "total": 3})
    _write_run(results, "task-1", "old", "1", {"passed": 1, "total": 3})

    completed = _run_script(
        _BENCHMARK, str(results), "--with-arm", "new", "--without-arm", "old", cwd=tmp_path
    )

    assert completed.returncode == 0, completed.stderr
    assert "new minus old" in completed.stdout
    assert "| task-1 | +0.67 |" in completed.stdout


def test_benchmark_marks_the_difference_unknown_when_an_arm_is_missing(tmp_path: Path) -> None:
    results = tmp_path / "results"
    _write_run(results, "task-1", "with", "1", {"passed": 1, "total": 1})

    completed = _run_script(_BENCHMARK, str(results), cwd=tmp_path)

    assert completed.returncode == 0, completed.stderr
    assert "| task-1 | unknown |" in completed.stdout


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        json.dumps({"total": 2}),
        json.dumps({"passed": 1}),
        json.dumps({"passed": 1, "total": 0}),
    ],
    ids=["invalid-json", "no-passed", "no-total", "zero-total"],
)
def test_benchmark_refuses_a_bad_run_file_by_name(tmp_path: Path, content: str) -> None:
    results = tmp_path / "results"
    _write_run(results, "task-1", "with", "1", {"passed": 1, "total": 1})
    bad = results / "task-1" / "without" / "1.json"
    bad.parent.mkdir(parents=True)
    bad.write_text(content, encoding="utf-8")

    completed = _run_script(_BENCHMARK, str(results), cwd=tmp_path)

    assert completed.returncode != 0
    assert str(bad) in completed.stderr
    assert completed.stdout == ""


def _offending_lines(root: Path) -> list[str]:
    return [
        f"{path.relative_to(_REPO_ROOT)}:{number}"
        for path in sorted(root.rglob("*"))
        if path.is_file()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if _NETWORK_AT_RUNTIME.search(line)
    ]


def test_the_runtime_network_pattern_matches_what_it_must_refuse() -> None:
    sample = '<link href="https://fonts.googleapis.com/css2?family=Lora">'

    assert _NETWORK_AT_RUNTIME.search(sample)
    assert _NETWORK_AT_RUNTIME.search("project_root / .claude/commands / name")


@pytest.mark.parametrize("skill_dir", _ADAPTED_SKILLS, ids=lambda path: path.name)
def test_no_skill_file_loads_a_cdn_or_writes_claude_commands(skill_dir: Path) -> None:
    assert any(skill_dir.rglob("*.yaml"))

    assert _offending_lines(skill_dir) == []
