from __future__ import annotations

import subprocess  # nosec B404
import tarfile
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
NOTICES = "THIRD_PARTY_NOTICES.md"


@pytest.fixture(scope="module")
def dist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(  # nosec B603 B607
        ["uv", "build", "--sdist", "--wheel", str(REPO_ROOT), "--out-dir", str(out)],
        capture_output=True,
        check=True,
    )
    return out


def test_the_wheel_carries_the_third_party_notices(dist: Path) -> None:
    names = zipfile.ZipFile(next(dist.glob("*.whl"))).namelist()

    assert [name for name in names if name.endswith(f".dist-info/licenses/{NOTICES}")], (
        "MIT asks for the notice with every copy; list it in license-files"
    )


def test_the_sdist_carries_the_third_party_notices(dist: Path) -> None:
    with tarfile.open(next(dist.glob("*.tar.gz"))) as archive:
        names = archive.getnames()

    assert [name for name in names if name.endswith(f"/{NOTICES}")]
