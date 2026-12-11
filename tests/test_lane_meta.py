from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basicly import lane_meta

NOW = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


@pytest.mark.parametrize(
    ("purpose", "expires", "said"),
    [
        ("experiment", "", "--purpose experiment needs --expires"),
        ("experiment", "4d", "at most 3 days"),
        ("experiment", "73h", "at most 3 days"),
        ("experiment", "2026-12-10T08:00:00+00:00", "after now"),
        ("experiment", "soon", "give hours or days"),
        ("deliver", "1d", "--expires applies only to --purpose experiment"),
    ],
)
def test_an_expiry_outside_three_days_is_refused(purpose: str, expires: str, said: str) -> None:
    with pytest.raises(SystemExit, match=said):
        lane_meta.make("app-1", "s", purpose, expires, now=NOW)


def test_a_bad_record_id_is_refused() -> None:
    with pytest.raises(SystemExit, match="is not a record id"):
        lane_meta.make("bad id", "s", now=NOW)


def test_a_branch_without_metadata_reads_as_none(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=CLEAN)
    assert lane_meta.read(tmp_path, "harness/legacy") is None
