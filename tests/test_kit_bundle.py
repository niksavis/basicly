from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
import time
import zipfile
from pathlib import Path

import pytest

from tests.tracker_process_fixture import INVEST

pytestmark = pytest.mark.fresh_runtime


PACKAGE = Path(__file__).parent.parent / "packages" / "basicly-tracker"


@pytest.fixture(scope="module")
def pyz(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("bundle")
    subprocess.run(  # nosec B603 B607
        ["uv", "build", "--wheel", str(PACKAGE), "--out-dir", str(root / "wheel")],
        check=True,
        capture_output=True,
    )
    with zipfile.ZipFile(next((root / "wheel").glob("*.whl"))) as wheel:
        wheel.extractall(root / "site")
    out = root / "tracker.pyz"
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import basicly_tracker; "
        "sys.exit(basicly_tracker.main(['bundle', '--out', sys.argv[2]]))"
    )
    subprocess.run(  # nosec B603
        [sys.executable, "-c", code, str(root / "site"), str(out)], check=True, capture_output=True
    )
    return out


def _run(pyz: Path, cwd: Path, cache: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache)}
    return subprocess.run(  # nosec B603
        [sys.executable, str(pyz), *args],
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_archive_installs_and_runs_the_tracker(pyz: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)  # nosec B603 B607
    cache = tmp_path / "cache"

    installed = _run(pyz, repo, cache, "init", "--sandbox")
    assert installed.returncode == 0, installed.stderr
    assert (repo / ".basicly" / "tracker.pyz").is_file()
    assert "merge=union" in (repo / ".gitattributes").read_text(encoding="utf-8")

    ledger = str(Path(".basicly") / "ledger")
    shaped = ("--description", "When a user runs it, I want it done, so I can go on.")
    shaped += ("--acceptance", "- it runs", "--requirements", "- stdlib")
    created = _run(pyz, repo, cache, "create", ledger, "--prefix", "acme", "--title", "a", *shaped)
    assert created.returncode == 0, created.stderr
    record = json.loads(created.stdout)["record"]

    agreed = _run(
        pyz,
        repo,
        cache,
        "comment",
        ledger,
        record,
        "Agree that the packaged tracker shows the saved title.",
    )
    assert agreed.returncode == 0, agreed.stdout + agreed.stderr
    shown = _run(pyz, repo, cache, "show", ledger, record)
    assert shown.returncode == 0, shown.stdout + shown.stderr
    check = {
        "criterion": "it runs",
        "command": [Path(sys.executable).name, str(pyz), "show", ledger, record],
        "expected": "a",
    }
    evidence = {
        "invest": dict(INVEST),
        "conversation": [json.loads(shown.stdout)["comment_log"][-1]["seq"]],
        "checks": [check],
    }
    reviewed = _run(pyz, repo, cache, "review", ledger, record, "--evidence", json.dumps(evidence))
    assert reviewed.returncode == 0, reviewed.stdout + reviewed.stderr

    ready = _run(pyz, repo, cache, "ready", ledger)
    assert [row["record"] for row in json.loads(ready.stdout)["records"]] == [record]


def test_the_archive_unpacks_once_per_content(pyz: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"

    for _ in range(2):
        assert _run(pyz, tmp_path, cache, "--help").returncode == 0

    assert len(list((cache / "basicly-kits").iterdir())) == 1


def test_bundle_refuses_the_source_tree(tmp_path: Path) -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import basicly_tracker; "
        "sys.exit(basicly_tracker.main(['bundle', '--out', sys.argv[2]]))"
    )
    done = subprocess.run(  # nosec B603
        [sys.executable, "-c", code, str(PACKAGE), str(tmp_path / "x.pyz")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode != 0
    assert "bundle runs from the built package" in done.stderr
    assert not (tmp_path / "x.pyz").exists()


def test_the_read_only_fold_reminder_is_wired_only_on_request(pyz: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)  # nosec B603 B607
    cache = tmp_path / "cache"
    hook = repo / ".git" / "hooks" / "post-merge"

    plain = _run(pyz, repo, cache, "init", "--sandbox")
    assert plain.returncode == 0, plain.stderr
    assert "no post-merge reminder is wired" in plain.stdout
    assert not hook.exists()

    folding = _run(pyz, repo, cache, "update", "--sandbox", "--fold-on-merge")
    assert folding.returncode == 0, folding.stderr
    written = hook.read_text(encoding="utf-8")
    assert ".basicly/tracker.pyz compact" in written
    assert "outside Git hooks" in written
    assert "git commit" not in written


def _aged(folder: Path, hours: float) -> None:
    (folder / "inner").mkdir(parents=True, exist_ok=True)
    then = time.time() - hours * 3600
    os.utime(folder, (then, then))


def _digest(pyz: Path) -> str:
    with zipfile.ZipFile(pyz) as archive:
        main = archive.read("__main__.py").decode("utf-8")
    return main.split('DIGEST = "', 1)[1].split('"', 1)[0]


def test_an_unpack_removes_only_its_own_digests_unused_for_a_day(pyz: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    kits = cache / "basicly-kits"
    gone = ["basicly_tracker-0000000000000000", "basicly_tracker-ffffffffffffffff"]
    kept = ["basicly_board-0000000000000000", "basicly_tracker-notes", "tmpabc123"]
    for name in gone + kept:
        _aged(kits / name, hours=25)
    recent = "basicly_tracker-1111111111111111"
    _aged(kits / recent, hours=23)

    ran = _run(pyz, tmp_path, cache, "--help")

    assert ran.returncode == 0, ran.stderr
    assert sorted(path.name for path in kits.iterdir()) == sorted([
        *kept,
        recent,
        f"basicly_tracker-{_digest(pyz)}",
    ])


def test_each_load_marks_its_folder_as_used(pyz: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    current = cache / "basicly-kits" / f"basicly_tracker-{_digest(pyz)}"
    assert _run(pyz, tmp_path, cache, "--help").returncode == 0
    _aged(current, hours=25)

    assert _run(pyz, tmp_path, cache, "--help").returncode == 0

    assert time.time() - current.stat().st_mtime < 3600
