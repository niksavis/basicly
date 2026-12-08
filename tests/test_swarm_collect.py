from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from tests.swarm_fixtures import SCRIPT, swarm

_spec = importlib.util.spec_from_file_location("swarm_collect", SCRIPT.parent / "collect.py")
assert _spec is not None and _spec.loader is not None
collect = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = collect
with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(SCRIPT.parent))
    _spec.loader.exec_module(collect)


def _output(path: Path, lens: str) -> Path:
    reply = {"lens": lens, "verdict": "pass", "findings": []}
    events = [
        {"type": "user", "message": {"role": "user", "content": "review it"}},
        {
            "type": "assistant",
            "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Read"}]},
        },
        {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": f"Done.\n```json\n{json.dumps(reply)}\n```"}],
            },
        },
    ]
    path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")
    return path


def test_collected_replies_pass_the_swarm_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replies = tmp_path / "swarm-run"
    for lens in ("usage", "safety", "tests"):
        output = _output(tmp_path / f"{lens}.output.jsonl", lens)
        assert collect.main(["--lens", lens, "--dir", str(replies), "--output", str(output)]) == 0

    assert swarm.main(["check", "--lenses", "usage,safety,tests", "--dir", str(replies)]) == 0
    assert "| usage | ok | pass |" in capsys.readouterr().out


def test_an_output_without_reply_text_leaves_the_lens_unwritten(tmp_path: Path) -> None:
    output = tmp_path / "busy.output.jsonl"
    output.write_text(json.dumps({"type": "user", "message": {"role": "user"}}) + "\n")

    with pytest.raises(SystemExit, match="has not returned"):
        collect.main(["--lens", "usage", "--dir", str(tmp_path / "run"), "--output", str(output)])

    assert not (tmp_path / "run" / "usage.md").exists()


def test_collect_keeps_a_vote_file_the_agent_wrote_unless_replace_is_given(tmp_path: Path) -> None:
    replies = tmp_path / "council"
    replies.mkdir()
    vote = replies / "user.md"
    vote_json = '{"vote": "a", "reason": "r", "strongest_counter": "s", "findings": []}'
    written = f"My vote.\n```json\n{vote_json}\n```\n"
    vote.write_text(written, encoding="utf-8")
    output = _output(tmp_path / "user.output.jsonl", "user")

    assert collect.main(["--lens", "user", "--dir", str(replies), "--output", str(output)]) == 0
    assert vote.read_text(encoding="utf-8") == written

    assert (
        collect.main([
            "--lens",
            "user",
            "--dir",
            str(replies),
            "--output",
            str(output),
            "--replace",
        ])
        == 0
    )
    assert vote.read_text(encoding="utf-8") != written
