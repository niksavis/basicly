from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".scripts" / "review_log.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("review_log", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["review_log"] = module
    spec.loader.exec_module(module)
    return module


review = _load()


def _write(path: Path, events: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


def _reviewer(session: Path, name: str, minute: int, stat: str) -> None:
    usage = {
        "input_tokens": 1000,
        "cache_creation_input_tokens": 4000,
        "cache_creation": {"ephemeral_1h_input_tokens": 2000},
        "cache_read_input_tokens": 100_000,
        "output_tokens": 3000,
    }
    answer = {"id": "m1", "usage": usage, "content": [{"type": "text", "text": "x"}]}
    result = {"content": [{"type": "tool_result", "content": stat}]}
    folder = session.with_suffix("") / "subagents"
    _write(
        folder / f"agent-{name}.jsonl",
        [
            {"timestamp": f"2026-12-15T10:{minute:02}:00.000Z", "message": answer},
            {"timestamp": f"2026-12-15T10:{minute:02}:20.000Z", "message": answer},
            {"timestamp": f"2026-12-15T10:{minute:02}:30.000Z", "message": result},
        ],
    )
    meta = {"agentType": "reviewer"}
    (folder / f"agent-{name}.meta.json").write_text(json.dumps(meta), encoding="utf-8")


def _nudge(minute: int) -> dict:
    return {
        "type": "user",
        "timestamp": f"2026-12-15T10:{minute:02}:00.000Z",
        "message": {
            "content": "Stop hook feedback:\nbasicly: before you finish, start the reviewer agent."
        },
    }


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    root, projects = tmp_path / "repo", tmp_path / "projects"
    slug = "".join(c if c.isalnum() and c.isascii() else "-" for c in str(root))
    session = projects / slug / "s1.jsonl"
    _write(session, [_nudge(10)])
    _reviewer(session, "before", 5, "1 file changed, 1 insertion(+)")
    _reviewer(session, "logged", 11, "2 files changed, 60 insertions(+), 10 deletions(-)")
    _reviewer(session, "bare", 12, "1 file changed, 7 deletions(-)")
    plain = projects / slug / "s2.jsonl"
    _write(plain, [{"type": "assistant", "message": {"content": "start the reviewer agent"}}])
    _reviewer(plain, "unasked", 13, "no stat")
    comment = (
        "review-log: run logged, lines 70, cost_k 33, seconds 30, true medium or higher defects 1"
    )
    records = [{"record": "demo-1", "comments": ["other", comment]}, {"record": "demo-2"}]
    monkeypatch.setattr(review, "listing", lambda _: {"records": records})
    return ["--root", str(root), "--projects", str(projects), "--days", "100000"]


def test_a_named_run_prints_its_lines_cost_and_seconds(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert review.main(["run", "logged", *world]) == 0
    assert "run logged, lines 70, cost_k 32, seconds 30" in capsys.readouterr().out


def test_a_run_without_a_diff_count_says_unknown(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert review.main(["run", "unasked", *world]) == 0
    assert "lines unknown" in capsys.readouterr().out


def test_an_unknown_run_is_refused_with_its_name(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert review.main(["run", "absent", *world]) == 1
    assert "no reviewer run absent" in capsys.readouterr().err


def test_missing_lists_only_a_nudged_review_without_a_log_line(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert review.main(["missing", *world]) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line.split(",")[0] for line in out] == ["review-log: run bare"]


def test_missing_reads_a_relative_root_as_the_checkout_it_names(
    world: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = Path(world[1])
    root.mkdir()
    monkeypatch.chdir(root.parent)
    assert review.main(["missing", "--root", "repo", *world[2:]]) == 0
    assert "run bare," in capsys.readouterr().out


def test_missing_skips_a_reviewer_without_a_readable_transcript_and_names_it(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    folder = next(Path(world[3]).glob("*/s1/subagents"))
    for name in ("absent", "empty"):
        meta = folder / f"agent-{name}.meta.json"
        meta.write_text('{"agentType": "reviewer"}', encoding="utf-8")
    (folder / "agent-empty.jsonl").touch()
    assert review.main(["missing", *world]) == 0
    captured = capsys.readouterr()
    assert "run bare," in captured.out
    assert "agent-absent" in captured.err
    assert "agent-empty" in captured.err


def test_table_shows_each_log_line_and_a_count_per_size_class(
    world: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert review.main(["table", *world]) == 0
    out = capsys.readouterr().out
    assert "| demo-1 | logged | 70 | 33 | 30 | 1 |" in out
    assert "| up to 50 | 0 | 0 |" in out
    assert "| 51 to 200 | 1 | 1 |" in out
