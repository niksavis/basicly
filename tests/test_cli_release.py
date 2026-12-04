from __future__ import annotations

from pathlib import Path

import pytest

from basicly import cli, release, release_delivery, release_resume


@pytest.fixture
def stub_release(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)
    plan = release.ReleasePlan(current_version="0.5.1", version="0.6.0", date="2026-07-26", pins=())
    seen: dict = {}
    monkeypatch.setattr(release, "plan_release", lambda *_a, **_k: plan)

    def fake_run(_repo, _plan, **kwargs):
        seen.update(kwargs)
        return release.ReleaseResult(
            plan=plan, steps=("did a thing",), dry_run=bool(kwargs.get("dry_run")), tagged=False
        )

    monkeypatch.setattr(release, "run_release", fake_run)
    return seen


@pytest.mark.usefixtures("stub_release")
def test_a_successful_release_exits_zero_and_reports_each_step(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli.main(["release", "0.6.0", "--issue", "x-1"])

    out = capsys.readouterr().out
    assert code == 0
    assert "release:  v0.5.1 -> v0.6.0 on 2026-07-26" in out
    assert "step:     did a thing" in out


@pytest.mark.parametrize("flags", [[], ["--dry-run"]])
@pytest.mark.usefixtures("stub_release")
def test_a_release_and_its_dry_run_print_the_install_commands_of_the_new_version(
    flags: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["release", "0.6.0", "--issue", "x-1", *flags]) == 0

    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("install:")]
    assert lines == [
        "install:  uv tool install --force https://github.com/niksavis/basicly/releases/"
        "download/v0.6.0/basicly-0.6.0-py3-none-any.whl",
        "install:  uv tool install --force "
        "'git+https://github.com/niksavis/basicly@v0.6.0#subdirectory=packages/basicly-orch'",
        "install:  orch install --release 0.6.0 --repo NAME=RECORD",
    ]


@pytest.mark.usefixtures("stub_release")
def test_a_refusal_exits_one_and_goes_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = release.plan_release(Path(), "0.6.0")
    monkeypatch.setattr(
        release,
        "run_release",
        lambda *_a, **_k: release.ReleaseResult(
            plan=plan, steps=(), dry_run=False, tagged=False, refusals=("tree is not clean",)
        ),
    )

    code = cli.main(["release", "0.6.0", "--issue", "x-1"])

    captured = capsys.readouterr()
    assert code == 1
    assert "refused:  tree is not clean" in captured.err
    assert "refused" not in captured.out


def test_the_autonomy_flags_reach_the_engine(stub_release: dict) -> None:
    assert (
        cli.main([
            "release",
            "0.6.0",
            "--issue",
            "x-1",
            "--autonomous",
            "--root",
            "epic",
            "--shipping",
            "epic.3",
            "--dry-run",
        ])
        == 0
    )

    assert stub_release["autonomous"] is True
    assert stub_release["root_issue"] == "epic"
    assert stub_release["shipping"] == "epic.3"
    assert stub_release["dry_run"] is True
    assert stub_release["issue_id"] == "x-1"


@pytest.mark.usefixtures("stub_release")
def test_root_without_autonomous_is_refused_rather_than_ignored(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli.main(["release", "0.6.0", "--issue", "x-1", "--root", "epic"])

    assert code == 1
    assert "--root only applies with --autonomous" in capsys.readouterr().err


def test_the_issue_flag_is_required() -> None:
    with pytest.raises(SystemExit):
        cli.main(["release", "0.6.0"])


def test_a_pr_delivery_leaves_the_tag_to_the_pull_request_merge(
    stub_release: dict,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "basicly.toml").write_text('[delivery]\nadapter = "pr"\n', encoding="utf-8")
    delivered: list[tuple] = []
    monkeypatch.setattr(
        release_delivery,
        "deliver",
        lambda *a: delivered.append(a) or ["pull/5 merged as abc; tagged v0.6.0 on it"],
    )

    assert cli.main(["release", "0.6.0", "--issue", "x-1"]) == 0

    assert stub_release["tag"] is False
    assert "install:  orch install --release 0.6.0" in capsys.readouterr().out
    assert delivered == [(tmp_path, release_delivery.Release("v0.6.0", "2026-07-26", "x-1"))]

    monkeypatch.setattr(release_delivery, "awaited", lambda *_a: "waits for q.yml")
    assert cli.main(["release", "0.6.0", "--issue", "x-1", "--dry-run"]) == 0
    assert "tag:      waits for q.yml" in capsys.readouterr().out
    assert len(delivered) == 1


def test_a_resumed_pr_release_returns_its_code_and_cuts_nothing(
    stub_release: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "basicly.toml").write_text('[delivery]\nadapter = "pr"\n', encoding="utf-8")
    monkeypatch.setattr(release_resume, "attempt", lambda *_a: 7)

    assert cli.main(["release", "0.6.0", "--issue", "x-1"]) == 7
    assert stub_release == {}


def test_the_lander_release_tags_locally_and_delivers_nothing(
    stub_release: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release_delivery, "deliver", lambda *_a: pytest.fail("delivered"))
    monkeypatch.setattr(release_resume, "attempt", lambda *_a: pytest.fail("resumed"))

    assert cli.main(["release", "0.6.0", "--issue", "x-1"]) == 0

    assert "tag" not in stub_release
