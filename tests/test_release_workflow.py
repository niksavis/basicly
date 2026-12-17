from __future__ import annotations

from pathlib import Path

import yaml

_RELEASE_WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"


def _upload_files_glob() -> str:
    workflow = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if str(step.get("uses", "")).startswith("softprops/action-gh-release"):
                return step["with"]["files"]
    raise AssertionError("no softprops/action-gh-release step found in release.yml")


def test_upload_glob_is_not_a_bare_wildcard() -> None:
    globs = _upload_files_glob().split()
    assert "dist/*" not in globs


def test_upload_glob_names_the_real_artifacts() -> None:
    globs = _upload_files_glob().split()
    assert "dist/*.whl" in globs
    assert "dist/*.tar.gz" in globs


def test_ci_prepares_pinned_artifacts_and_runtime_before_hook_verification() -> None:
    workflows = _RELEASE_WORKFLOW.parent
    for name, job_name in (("release.yml", "verify"), ("quality-gates.yml", "quality-gates")):
        jobs = yaml.safe_load((workflows / name).read_text(encoding="utf-8"))["jobs"]
        commands = [step.get("run", "") for step in jobs[job_name]["steps"]]
        preparation = next(
            (
                index
                for index, value in enumerate(commands)
                if "lefthook_artifacts.py --download" in value
            ),
            None,
        )
        runtime = next(
            (index for index, value in enumerate(commands) if "sync_binary(Path.cwd())" in value),
            None,
        )
        verification = next(
            index for index, value in enumerate(commands) if "verify --mode full --ci" in value
        )
        assert preparation is not None and runtime is not None, name
        assert preparation <= runtime < verification, name


def test_release_smoke_installs_the_prepared_wheel_before_publication() -> None:
    jobs = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    smoke = "\n".join(step.get("run", "") for step in jobs["smoke-install"]["steps"])
    assert "lefthook_artifacts.py --download" in smoke
    assert "uv build" in smoke
    assert 'uvx --from "$wheel" basicly install' in smoke
    assert 'uvx --from "$wheel" basicly hooks-check' in smoke
    assert 'uvx --from "git+' not in smoke
    assert "smoke-install" in jobs["release"]["needs"]


def test_release_smoke_prepares_locked_node_tools_before_build_and_install() -> None:
    jobs = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    steps = jobs["smoke-install"]["steps"]
    node = next(
        (index for index, step in enumerate(steps) if step.get("uses") == "actions/setup-node@v7"),
        None,
    )
    locked = next(
        (
            index
            for index, step in enumerate(steps)
            if step.get("run") == "npm ci --no-fund --no-audit"
        ),
        None,
    )
    build = next(index for index, step in enumerate(steps) if step.get("run") == "uv build")
    smoke = next(
        index
        for index, step in enumerate(steps)
        if 'uvx --from "$wheel" basicly install' in step.get("run", "")
    )

    assert node is not None and locked is not None
    assert node < locked < build < smoke
    assert steps[node]["with"]["node-version"] == 22
    assert not steps[locked].get("if")
    assert not steps[locked].get("continue-on-error")


def test_release_smoke_copies_tools_before_the_enabled_default_wheel_journey() -> None:
    jobs = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    step = next(
        step
        for step in jobs["smoke-install"]["steps"]
        if 'uvx --from "$wheel" basicly install' in step.get("run", "")
    )
    commands = [line.strip() for line in step["run"].splitlines() if line.strip()]
    journey = [
        'uvx --from "$wheel" basicly install',
        'uvx --from "$wheel" basicly check',
        'uvx --from "$wheel" basicly hooks-check',
        'uvx --from "$wheel" basicly uninstall',
    ]

    assert [line for line in commands if line.startswith("uvx ")] == journey
    assert commands.index("mkdir smoke") < commands.index("cp -R node_modules smoke/node_modules")
    assert commands.index("cp -R node_modules smoke/node_modules") < commands.index("cd smoke")
    assert commands.index("cd smoke") < commands.index(journey[0])
    assert "hooks.markdownlint" not in step["run"]
    assert not step.get("continue-on-error")


def test_publication_requires_quality_gates_and_a_successful_default_smoke() -> None:
    jobs = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))["jobs"]

    assert {"verify", "smoke-install"} <= set(jobs["release"]["needs"])
    assert not jobs["verify"].get("continue-on-error")
    assert not jobs["smoke-install"].get("continue-on-error")
    assert "always()" not in jobs["release"].get("if", "")


def test_permanent_installers_are_published_assets_and_pages_uses_releases() -> None:
    release = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    commands = "\n".join(step.get("run", "") for step in release["jobs"]["release"]["steps"])
    assert "cp .scripts/bootstrap.sh dist/install.sh" in commands
    assert "cp .scripts/bootstrap.ps1 dist/install.ps1" in commands
    assert {"dist/install.sh", "dist/install.ps1"} <= set(_upload_files_glob().split())
    pages = yaml.safe_load((_RELEASE_WORKFLOW.parent / "pages.yml").read_text(encoding="utf-8"))
    assert pages["on"]["workflow_run"] == {"workflows": ["release"], "types": ["completed"]}
    deploy = pages["jobs"]["deploy"]
    assert "github.event.workflow_run.conclusion == 'success'" in deploy["if"]
    commands = "\n".join(step.get("run", "") for step in deploy["steps"])
    assert "gh release download" in commands
    assert "--pattern 'install.*' --dir site" in commands
    assert "bootstrap.sh" not in commands


def test_a_failed_pages_deploy_gets_one_more_try_that_decides_the_job() -> None:
    pages = yaml.safe_load((_RELEASE_WORKFLOW.parent / "pages.yml").read_text(encoding="utf-8"))
    job = pages["jobs"]["deploy"]
    steps = job["steps"]
    first, second = (
        next(step for step in steps if step.get("id") == name) for name in ("deploy", "again")
    )
    listed = next(step for step in steps if "artifacts?name=github-pages" in step.get("run", ""))

    assert first["uses"] == second["uses"]
    assert second["if"] == "steps.deploy.outcome == 'failure'"
    assert [step.get("id") for step in steps if step.get("continue-on-error")] == ["deploy"]
    assert "exit 1" in listed["run"]
    assert steps.index(listed) < steps.index(first) < steps.index(second)
    assert "steps.again.outputs.page_url" in job["environment"]["url"]


def test_full_checks_run_unless_the_reuse_step_proves_a_green_main_run() -> None:
    workflow = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["verify"]["steps"]
    names = [step.get("name") for step in steps]
    reuse = steps[names.index("Reuse a green main run")]
    full = steps[names.index("Run full checks")]

    assert names.index("Reuse a green main run") < names.index("Run full checks")
    assert ".scripts/release_reuse.py" in reuse["run"]
    assert '>> "$GITHUB_OUTPUT"' in reuse["run"]
    assert full["if"] == f"steps.{reuse['id']}.outputs.reuse != 'true'"
    assert workflow["permissions"]["actions"] == "read"


def test_the_tutorial_walk_passes_before_the_release_is_published() -> None:
    jobs = yaml.safe_load(_RELEASE_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    walk_needs = jobs["tutorial-walk"].get("needs", [])
    assert "release" not in ([walk_needs] if isinstance(walk_needs, str) else walk_needs)
    assert "tutorial-walk" in jobs["release"]["needs"]
