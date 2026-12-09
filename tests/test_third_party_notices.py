from __future__ import annotations

import subprocess  # nosec B404
import tarfile
import zipfile
from pathlib import Path

import pytest

from basicly import markdownlint, skills, third_party_notices
from tests.markdownlint_runtime_fixture import CLI_ENTRY, copy_locked_markdownlint_runtime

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


MIT_TEXT = "MIT License\n\nCopyright (c) 2026 Example Author\n\nPermission is granted.\n"


def _catalog(root: Path, skills: dict[str, str], upstreams: str | None = None) -> Path:
    core = root / ".basicly" / "core"
    for slug, body in skills.items():
        folder = core / "skills" / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "skill.yaml").write_text(body, encoding="utf-8")
    (core / "upstreams.yaml").write_text(
        upstreams
        if upstreams is not None
        else (
            "schema_version: 1\n"
            "upstreams:\n"
            "  example:\n"
            "    name: example/plugins kit\n"
            "    short: kit\n"
            "    url: https://example.invalid/plugins\n"
            "    folder: kit\n"
            "    commit: 0123456789abcdef0123456789abcdef01234567\n"
            "    license: MIT\n"
            "    copyright: Copyright (c) 2026 Example Author\n"
            "    license_text: |\n"
            + "".join(f"      {line}\n" if line else "\n" for line in MIT_TEXT.splitlines())
            + "  apache:\n"
            "    name: example/skills\n"
            "    short: example skills\n"
            "    url: https://example.invalid/skills\n"
            "    commit: fedcba9876543210fedcba9876543210fedcba98\n"
            "    license: Apache-2.0\n"
            "    copyright: Copyright 2026 Example Inc.\n"
            "    license_text: |\n"
            "      Apache License text.\n"
        ),
        encoding="utf-8",
    )
    return root


def _skill(slug: str, instructions: str = "# Title\n\nDo the work.\n", extra: str = "") -> str:
    body = "".join(f"  {line}\n" if line else "\n" for line in instructions.splitlines())
    return (
        "schema_version: 1\n"
        f"name: {slug}\n"
        "invocation: model\n"
        f"description: Does {slug} work. Use when asked for {slug}.\n"
        f"{extra}"
        f"instructions: |\n{body}"
    )


WHOLE = "upstream:\n  - source: example\n    whole: widget\n"
PARTS = (
    "upstream:\n"
    "  - source: example\n"
    "    parts:\n"
    "      - section: Check the result\n"
    "        from: checker\n"
    "      - text: Never guess the state\n"
    "        from: [principle-state, checker]\n"
)


def _violations(root: Path) -> list[str]:
    return third_party_notices.violations(root)


def test_a_licence_file_in_a_skill_folder_is_refused(tmp_path: Path) -> None:
    _catalog(tmp_path, {"widget": _skill("widget", extra=WHOLE)})
    (tmp_path / ".basicly/core/skills/widget/LICENSE.txt").write_text(MIT_TEXT, encoding="utf-8")

    assert any("LICENSE.txt" in line and "notices" in line for line in _violations(tmp_path))


def test_an_attribution_line_in_a_skill_folder_is_refused(tmp_path: Path) -> None:
    text = (
        "# Widget\n\n> Modified by basicly on 2026-12-08 from kit widget "
        "(MIT, Copyright (c) 2026 Example Author).\n"
    )
    _catalog(tmp_path, {"widget": _skill("widget", text, extra=WHOLE)})
    (tmp_path / ".basicly/core/skills/widget/references").mkdir()
    (tmp_path / ".basicly/core/skills/widget/references/a.md").write_text(
        "# A\n\nAdapted from kit at 0123456.\n", encoding="utf-8"
    )

    found = _violations(tmp_path)

    assert any("skill.yaml" in line and "attribution" in line for line in found)
    assert any("references/a.md" in line and "attribution" in line for line in found)


def test_the_apache_change_notice_is_allowed_only_under_an_apache_upstream(tmp_path: Path) -> None:
    notice = "# Gadget\n\n> Modified by basicly on 2026-12-08: shorter steps.\n"
    apache = "upstream:\n  - source: apache\n    whole: gadget\n"
    _catalog(
        tmp_path,
        {
            "gadget": _skill("gadget", notice, extra=apache),
            "widget": _skill("widget", notice, extra=WHOLE),
        },
    )

    found = _violations(tmp_path)

    assert not [line for line in found if "skills/gadget/" in line and "attribution" in line]
    assert [line for line in found if "skills/widget/" in line and "attribution" in line]


def test_licence_and_source_frontmatter_keys_are_refused(tmp_path: Path) -> None:
    keys = "license: MIT\nmetadata:\n  source: kit/widget\n  source-commit: 0123456\n"
    _catalog(tmp_path, {"widget": _skill("widget", extra=keys + WHOLE)})

    found = [line for line in _violations(tmp_path) if "skills/widget/skill.yaml" in line]

    assert any("'license'" in line for line in found)
    assert any("'metadata.source'" in line for line in found)
    assert any("'metadata.source-commit'" in line for line in found)


def test_an_upstream_entry_must_list_parts_that_exist(tmp_path: Path) -> None:
    empty = "upstream:\n  - source: example\n"
    missing = (
        "upstream:\n"
        "  - source: example\n"
        "    parts:\n"
        "      - file: references/gone.md\n"
        "        from: checker\n"
        "      - section: No such heading\n"
        "        from: checker\n"
        "      - text: words that are not there\n"
        "        from: checker\n"
    )
    unknown = "upstream:\n  - source: nowhere\n    whole: thing\n"
    _catalog(
        tmp_path,
        {
            "empty": _skill("empty", extra=empty),
            "missing": _skill("missing", extra=missing),
            "unknown": _skill("unknown", extra=unknown),
        },
    )

    found = _violations(tmp_path)

    assert any("skills/empty/" in line and "lists no parts" in line for line in found)
    assert any("skills/missing/" in line and "references/gone.md" in line for line in found)
    assert any("skills/missing/" in line and "No such heading" in line for line in found)
    assert any("skills/missing/" in line and "words that are not there" in line for line in found)
    assert any("skills/unknown/" in line and "'nowhere'" in line for line in found)


def test_listed_parts_that_exist_pass(tmp_path: Path) -> None:
    text = "# Own\n\n## Check the result\n\nNever guess the\nstate of the program.\n"
    _catalog(
        tmp_path, {"own": _skill("own", text, extra=PARTS), "widget": _skill("widget", extra=WHOLE)}
    )

    assert _violations(tmp_path) == []


def test_the_notices_name_each_part_and_hold_each_licence_once(tmp_path: Path) -> None:
    text = "# Own\n\n## Check the result\n\nNever guess the state.\n"
    _catalog(
        tmp_path, {"own": _skill("own", text, extra=PARTS), "widget": _skill("widget", extra=WHOLE)}
    )

    notices = third_party_notices.render(tmp_path)

    assert notices.count("Permission is granted.") == 1
    assert "Apache License text." not in notices
    expected = (
        '- `own`: the section "Check the result", from kit `checker`; '
        'the words "Never guess the state", from kit `principle-state` and `checker`.'
    )
    assert expected in " ".join(notices.split())
    assert "- `widget`, from kit `widget`" in notices
    assert all(line.count("- `") <= 1 for line in notices.splitlines())


def test_a_projection_lists_only_the_selected_skills(tmp_path: Path) -> None:
    _catalog(tmp_path, {"own": _skill("own", extra=""), "widget": _skill("widget", extra=WHOLE)})

    assert "`widget`" not in third_party_notices.render(tmp_path, {"own"})
    assert third_party_notices.render(tmp_path, {"own"}) == ""


def test_a_stale_notices_file_is_refused(tmp_path: Path) -> None:
    text = "# Own\n\n## Check the result\n\nNever guess the state.\n"
    _catalog(
        tmp_path, {"own": _skill("own", text, extra=PARTS), "widget": _skill("widget", extra=WHOLE)}
    )
    (tmp_path / "src/basicly").mkdir(parents=True)
    (tmp_path / "src/basicly/catalog.py").write_text("", encoding="utf-8")
    notices = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices.write_text(third_party_notices.render(tmp_path), encoding="utf-8")
    assert _violations(tmp_path) == []

    notices.write_text(third_party_notices.render(tmp_path) + "\nHand edit.\n", encoding="utf-8")

    assert any(
        "THIRD_PARTY_NOTICES.md" in line and "stale" in line for line in _violations(tmp_path)
    )


def test_a_notices_line_that_holds_two_bullets_is_refused(tmp_path: Path) -> None:
    _catalog(tmp_path, {"widget": _skill("widget", extra=WHOLE)})
    (tmp_path / "src/basicly").mkdir(parents=True)
    (tmp_path / "src/basicly/catalog.py").write_text("", encoding="utf-8")
    joined = (
        "- `skill-creator`: `references/controlled-experiment.md`, from the pstack "
        "`poteto-mode` playbook `eval.md`.- `swarm`: `references/interrogate.md`\n"
    )
    (tmp_path / "THIRD_PARTY_NOTICES.md").write_text(
        third_party_notices.render(tmp_path) + joined, encoding="utf-8"
    )

    assert any("two bullets" in line for line in _violations(tmp_path))


def test_skills_build_writes_the_consumer_notices_for_projected_skills(tmp_path: Path) -> None:
    _catalog(tmp_path, {"own": _skill("own"), "widget": _skill("widget", extra=WHOLE)})
    roots = [tmp_path / ".claude/skills"]
    consumer = tmp_path / ".basicly" / "THIRD_PARTY_NOTICES.md"

    skills.sync_skills(tmp_path, roots)

    assert "`widget`" in consumer.read_text(encoding="utf-8")
    assert skills.check_synced_skills(tmp_path, roots) == []
    consumer.write_text("edited\n", encoding="utf-8")
    assert (consumer, "content mismatch") in skills.check_synced_skills(tmp_path, roots)


def test_markdownlint_leaves_the_generated_consumer_notices_alone(tmp_path: Path) -> None:
    _catalog(tmp_path, {"widget": _skill("widget", extra=WHOLE)})
    skills.sync_skills(tmp_path, [tmp_path / ".claude/skills"])

    config = markdownlint.config_text(tmp_path, Path(".basicly/core"), Path("manifest.json"))

    assert ".basicly/THIRD_PARTY_NOTICES.md" in config


def test_every_notices_line_fits_the_markdownlint_line_length(tmp_path: Path) -> None:
    long = "Never guess the state " * 8
    parts = PARTS.replace("Never guess the state", long.strip())
    text = f"# Own\n\n## Check the result\n\n{long}\n"
    _catalog(
        tmp_path, {"own": _skill("own", text, extra=parts), "widget": _skill("widget", extra=WHOLE)}
    )

    notices = third_party_notices.render(tmp_path)

    assert notices and max(len(line) for line in notices.splitlines()) <= 80
    assert third_party_notices.is_generated_text(notices)


def _markdownlint(repo: Path, name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603 B607
        ["node", str(CLI_ENTRY), name],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_generated_notices_pass_markdownlint_in_a_new_consumer(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    copy_locked_markdownlint_runtime(consumer)
    notices = consumer / ".basicly" / "THIRD_PARTY_NOTICES.md"
    notices.parent.mkdir()
    notices.write_text(third_party_notices.render(REPO_ROOT), encoding="utf-8")
    long = consumer / "long.md"
    long.write_text("# Long\n\n" + "word " * 30 + "\n", encoding="utf-8")

    linted = _markdownlint(consumer, ".basicly/THIRD_PARTY_NOTICES.md")

    assert linted.returncode == 0, linted.stdout + linted.stderr
    assert "MD013" in _markdownlint(consumer, "long.md").stderr
