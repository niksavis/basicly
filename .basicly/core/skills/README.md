# basicly skill collection

This directory is the source-of-truth skill catalog for coding-agent enablement.

- Source shape: `.basicly/core/skills/<skill-name>/skill.yaml`
- Projection command: `PYTHONPATH=src uv run python -m basicly.cli skills-build`
- Default projection root: `.claude/skills`

## Catalog skills

Every source in this directory, with its own routing fields — generated and gated by
`.scripts/docs_claims.py`. A technologies-tagged source ships only to a repo that
selects that tag (`[catalog] technologies` in `basicly.toml`), so this is the catalog,
not the projection of any one consumer. A user-invoked source carries no description
field: every skill root advertises its first body paragraph instead.

<!-- docs-claims:begin catalog-skills -->

| Skill | Invocation | Technologies | Description |
| --- | --- | --- | --- |
| `agent-mail` | `model` | any | Lets local coding agents exchange messages and take locks through a shared mailbox folder. Use for a Codex session and another session that cannot message each other directly. |
| `best-practices-audit` | `model` | any | Audits skills, instructions, hooks and agents against the latest vendor guidance, and prunes prose a check enforces. Use after a Claude Code release, or to check the harness follows Anthropic guidance. |
| `blast-radius` | `model` | any | Finds what a written change can break outside its diff and proves it safe by running real code. Use when asked what a diff could break or for its blast radius. |
| `catalog-authoring` | `model` | any | Authors catalog sources in YAML (fragments, output styles, skill.yaml) and projects them. Use before editing a generated SKILL.md, CLAUDE.md or AGENTS.md, or to add an always-on fragment or output style. |
| `cli-tools` | `model` | any | Picks the shell tool and flags: rg, fd, jq, yq, curl, shellcheck, git or uv. Use to find files that mention a word, list files, read a JSON or YAML field, call an HTTP endpoint or replace text. |
| `conventional-commits` | `model` | any | Writes a commit subject that passes the hooks: type, scope, breaking marker, record id. Use for a commit message or after a hook refused one. |
| `correct` | `model` | any | Makes a mistake agents keep repeating impossible, by architecture, types, a lint that names the fix, or a check. Use when the principal corrects the same mistake again, or to stop repeated agent mistakes. |
| `council` | `model` | any | Decides one closed question by independent votes of fresh agents and reports majority and dissent. Use to let a council, a panel or several agents vote on a choice. |
| `create-verification-skill` | `model` | any | Writes a project verify skill that launches, drives and proves the app end to end. Use when a repository has no scripted proof of its UI, CLI or service, or retry logic needs a model check. |
| `decompose-plan` | `model` | any | Splits an epic or feature into child tasks a build can check: EARS criteria, scope, dependencies and a demo command. Use to split work into tasks, or when the plan gate refuses a child. |
| `falsify-first` | `model` | any | Tries to break a claim, invariant, root cause, coverage claim or measured number with a concrete counterexample. Use before one enters a plan, design, gate or report, or after two fixes on one premise failed. |
| `find-skills` | `model` | any | Searches the catalog, then skills.sh, for an existing community skill out there, and installs one after the user agrees. Use when asking: is there a skill for this? |
| `harness-client` | `model` | any | Attaches to a running supervisor: shows what the factory does and records answers to its decisions. Use while a supervisor runs or a lane waits on a human judgment. |
| `harness-loop` | `model` | any | Drives tracked development through the basicly loop. Use to intake, decompose, start, resume or advance a loop-managed issue through its next phase, checkpoint or gate. |
| `hill-climb` | `model` | any | Improves a plan, design, code or skill in rounds graded by fresh graders until a script says stop, or code against one metric. Use to hill-climb or iterate in rounds. |
| `interface-facts` | `model` | any | Establishes a third-party CLI flag, API field, model, price or limit from the tool and live vendor docs. Use before code depends on it. |
| `maintain-verification-skill` | `model` | any | Audits a project verify skill and its feature map against the current app and corrects what drifted. Use to audit or refresh the verify skill after the app changed, or a TLA+ model after a refactor. |
| `no-comments` | `model` | any | Keeps prose comments and docstrings out of code, and says where a fact goes instead. Use when writing a comment or docstring, or when the no-comments gate refuses a commit. |
| `node` | `model` | `node` | Runs Node and npm for the markdownlint hook and other tools. Use when npm or npx fails or resolves the wrong node binary, often on WSL. |
| `orchestration` | `model` | any | Checklists for the orchestrator session: a design proposal, a relayed decision or approval, a rehearsal order and a question to a session. Use when the orchestrator proposes, decides, relays or orders. |
| `plain-english` | `model` | any | Writes plain prose for readers of any language: READMEs, docs pages, release notes, design docs, pull request bodies, records. Use when writing or editing text for a person, or to remove the signs of AI writing. |
| `python` | `model` | `python` | Writes typed Python with pathlib and Windows-safe subprocesses, and judges if an abstraction earns its keep. Use for .py edits, pyright types for swapped strings, an except clause, a size gate or a silenced warning. |
| `release-process` | `model` | any | Cuts a release with basicly release, pushes it and confirms it published. Use when cutting, tagging or checking a release. |
| `repair-in-place` | `model` | any | Fixes a named defect in the lane's own worktree from its findings, with no new plan. Use at REPAIR after verify or validate failed. |
| `retention-probe` | `model` | any | Tests suspected loss of repository instructions. Use when a rule seems missing, including after compaction or in a new subagent. |
| `root-cause` | `model` | any | Finds the cause of a failure, a bug that came back or a flaky test, link by link, to the earliest point the system went wrong. Use when asked why something broke, keeps breaking or fails, or before a null check, guard or retry goes in where it crashed. |
| `session-finish` | `model` | any | Summarizes what changed and what is still open. Use to wrap up a session, run a retro, or turn the session's lessons into skill edits. |
| `skill-creator` | `model` | any | Writes or improves a skill with evals, a benchmark, graded versions and description tuning. Use when adding a new skill to the catalog, turning a workflow into a skill, comparing runs with and without a skill, or when a skill never gets picked up. |
| `swarm` | `model` | any | Runs fresh agents on one artifact, one lens each, and merges their evidence into a verdict table; teardown mode also fixes each finding. Use for an agent swarm, several independent reviewers, a multi-agent review, to tear down or find everything wrong with a pull request, plan or design doc, or to interrogate a branch with adversaries that try to break it. |
| `test-discipline` | `model` | any | Rules for tests: isolated, order-independent, asserting what the caller sees, a failing test before a bug fix, and a pin before a restructure. Use whenever a task writes, fixes or judges a test. |
| `tier-injection` | `model` | any | Chooses the model tier for an owner, subagent, advisor or orchestrator, and installs the kit that pins it. Use when deciding which model a subagent gets, or when it ignores its tier. |
| `validate-as-consumer` | `model` | any | Runs a verified change the way a consumer or user does, against its requirement, on the real artifact. Use before a README claims support, when a PASS predates a rebase onto a new head, or to prove a component looks pixel for pixel the same. |
| `work-tracker` | `model` | any | Reads, files, claims and closes records in the work tracker and notes each decision. Use to see what is ready, file a bug, or claim a record before work starts. |
| `worktree-isolation` | `model` | any | Isolates work in a sibling git worktree, then merges and cleans up. Use to keep a change out of the main checkout or when parallel tracks collide. |
| `wsl` | `model` | `wsl` | Operates WSL: wsl.exe, interop, PATH, slow /mnt/c. Use when crossing Windows and Linux, or when a tool works in a terminal but not from a script. |

<!-- docs-claims:end catalog-skills -->
