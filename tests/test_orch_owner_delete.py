from __future__ import annotations

import importlib
import subprocess  # nosec B404
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

owner_delete = importlib.import_module("orch_relay.owner_delete")
log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")


def _run(script: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603 B607
        ["sh", str(script)], capture_output=True, text=True, check=False
    )


def test_the_script_deletes_nothing_when_an_archive_is_missing(tmp_path: Path) -> None:
    kept, gone = tmp_path / "kept", tmp_path / "gone"
    for folder in (kept, gone):
        folder.mkdir()
    archive = tmp_path / "archive" / "gone.tar"
    archive.parent.mkdir()
    with tarfile.open(archive, "w") as packed:
        packed.add(gone, arcname="gone")
    script = tmp_path / "delete.sh"
    pairs = [f"--pair={gone}={archive}", f"--pair={kept}={tmp_path / 'archive' / 'none.tar'}"]

    assert cli.run(["owner-delete", *pairs, "--out", str(script)], tmp_path, {}) == 0
    done = _run(script)

    assert done.returncode == 1 and "archive missing or empty:" in done.stderr
    assert gone.is_dir() and kept.is_dir()
    (tmp_path / "archive" / "none.tar").write_bytes(archive.read_bytes())
    assert _run(script).returncode == 0
    assert not gone.exists() and not kept.exists()


@pytest.mark.parametrize(
    ("pair", "refusal"),
    [
        ("/data/a", "write it as --pair TARGET=ARCHIVE"),
        ("data/a=/archive/a.tar", "give absolute paths"),
        ("/data/a=/data/a/a.tar", "the archive must lie outside the target"),
        ("/=/archive/a.tar", "cannot be a file system root"),
    ],
)
def test_a_wrong_pair_is_refused_before_any_script_is_written(pair: str, refusal: str) -> None:
    with pytest.raises(log.RefusedError, match=refusal):
        owner_delete._pair(pair)
