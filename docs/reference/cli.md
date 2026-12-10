# The `basicly` CLI

Every command the engine ships, one row per command or per command *group*, with the
behaviour a caller gets. This is the reference; the **why** stays in the specification.
[`architecture.md` §22](../architecture/architecture.md#22-the-cli-surface) holds the two
properties of this surface that are decisions, and this page holds the surface itself.

**Five gates read the tables below, against `cli._build_parser()` and in both directions.**
Two `docs_claims` assertions — `cli-commands` and `cli-subcommands` — refuse a shipped
subcommand that has no row, at pre-commit. Three `tests/test_docs_drift.py` tripwires refuse
the reverse at pre-push: a row naming a command nobody registers, and a `board serve` row
missing one of that command's flags.
[`conventions.md` §7](../architecture/conventions.md#7-which-gates-bind-on-which-document)
records which gate binds where.

**The whole file is the gated region**, unlike the section it replaced: a script reads every
table row here, takes the command from the first cell and nothing from the second. So a
command belongs in the first cell, and prose about it in the second.

**29 top-level commands. Ten of them are subcommand groups** [measured 2026-08-28, count
`subparsers(cli._build_parser()).choices`].

They fall into three surfaces.

| Surface | For | Commands |
| --- | --- | --- |
| lifecycle | a consumer repository | install, uninstall, status, health, brief |
| catalog | an author of catalog sources | build, check, the four build/check pairs, usage, catalog, rubric |
| harness | the development loop, in either repository | session, worktree, cleanup, verify, policy, decompose, loop, commit, runner, tracker, board, release |

**Lifecycle.**

| Command | Behaviour |
| --- | --- |
| `basicly install [--dry-run] [--lane NAME] [--profile full\|gates-only]` | Idempotent converge: materialize or sync the core, migrate legacy layouts, scaffold overlay and config without overwriting, then build, skills-build across all default roots, styles-build, agents-build, hooks-build with activation. First install and every upgrade. `--dry-run` names every path the run would create, overwrite or delete, and every hand-edited core file it would keep, then writes nothing and exits 0. `--profile NAME` records the profile in `basicly.toml` and projects only its catalog families; `gates-only` keeps hooks and permissions and projects no instructions, skills, agents or output styles. `--lane NAME --dry-run` first refuses a lane worktree that holds uncommitted changes, naming the lane and the command to inspect it, then names the lane path and the release wheel URL before the dry run; without `--dry-run` it refuses and names `orch install --release X.Y.Z --repo NAME=RECORD`, which installs and commits in a lane from the workspace |
| `basicly uninstall [--purge]` | Remove everything managed, preserve the overlay and config unless purging, refuse in the authoring repo |
| `basicly status [--json] [--fleet]` | Read-only snapshot: installed catalog version against running engine version, drift summary, per-manager hook state, technology selection, overlay counts. Never writes, always exits zero. The fleet flag rolls it across the housed repositories as one JSON payload |
| `basicly health [--json] [--window N] [--fleet]` | Deprecated. Read-only per-agent health scoring and behavioural drift from the run-record log: dispatch failure rate, a rework signal, a bounded score, and a rolling-baseline drift flag. Never writes, always exits zero |
| `basicly brief <issue-id>` | Print one task's instructions, requirements, acceptance criteria, source locations, completion condition and valid recorded artifacts without dispatching. Uses the dispatch brief renderer. |

**Catalog.**

| Command | Behaviour |
| --- | --- |
| `basicly build [--target NAME] [--verify]` | Render enabled targets, write only changed bytes, update the manifest, warn on cap overrun. The verify flag runs the content checks first and writes nothing on failure |
| `basicly check` | Byte-for-byte staleness check of generated files and the manifest; exit 1 on mismatch, no auto-fix. CI never reads tracker records: `verify --ci` arms a guard that refuses each read at run time |
| `basicly skills-user <names> [--home DIR] [--dry-run]` | Project the named catalog skills (patterns allowed, for example `python*`) into `~/.claude/skills` so every repo sees them. It writes the generated marker, prunes only marked skills, never overwrites an unmarked one, writes a user-invoked skill's first body paragraph as its description, refuses a `tool-` name with the `cli-tools` command, and refuses a selection whose written descriptions exceed the 900-token user listing budget |
| `basicly claude-user [--advisor MODEL] [--home DIR] [--dry-run]` | Set `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1` in `~/.claude/settings.json`, and `advisorModel` when `--advisor` names one. Claude Code ignores the Code Mode variable in project and local settings, so a repository cannot carry it; each machine runs this command once. It sets a key only when the key is absent, so a value the user set, `0` included, stays. It refuses a settings file that is not valid JSON and writes nothing |
| `basicly skills-build [--root ...]` / `skills-check` | The same build and check contract for the skill catalog, mirrored per root. With no `--root` it covers every default root ([14. Skills](../architecture/architecture.md#14-skills)); `--all-default-roots` is a deprecated no-op |
| `basicly skill-read <path> --sha256 <digest>` | Read a projected skill at its recorded digest; refuse changed or unavailable guidance |
| `basicly styles-build [--root ...]` / `styles-check` | The same build and check contract for the output-style catalog. An output style rewrites the host's system prompt for every session, so the catalog owns it; only Claude Code reads one, so it projects to `.claude/output-styles/<slug>.md` and nowhere else |
| `basicly retention [response] [--baseline ...] [--verbose] [--strict]` | Score a recall answer against an always-on instruction file and report whether that file is in the session's context. It answers presence, not adherence: reciting a rule is not obeying it, and while the file is in context the answer is read from it rather than recalled. The `retention-probe` skill is the runbook |
| `basicly agents-build` / `agents-check` | The same contract for the agent catalog, always both roots, with no root-selection flag |
| `basicly hooks-build [--no-install]` / `hooks-check` | Materialize hook scripts, merge a managed block into the hook config preserving foreign hooks, then install the git hooks so the gates are active. The check reports projection drift and warns when the git hooks are not installed |
| `basicly permissions-build` / `permissions-check` | Project the agent-permissions allow and deny lists into the co-owned settings file, and remove the Codex permission policy that an earlier version generated. `--codex-user` extends that removal to `$CODEX_HOME/config.toml`, after a private backup. It adds each missing managed pattern and removes nothing, so every entry the repository wrote itself stays, a blanket `Bash` allow included. It also sets `promptCacheTtl` (the main conversation) and `subagentPromptCacheTtl` (subagents, forks and compaction) to `1h` when a key is absent, and keeps a value you set; both need Claude Code v2.1.242 or later. The check reports a missing managed pattern. It also reads `~/.claude/settings.json` and warns when `autoMode.environment` has no `"$defaults"` and its trusted repo or source control entry names one repository, because auto mode then reads every other repository as external. The warning prints the fix. The check never writes that file |
| `basicly usage report` | The tool and skill counts the telemetry hook recorded, and the catalog skills never used: the culling input |
| `basicly usage forecast` | Deprecated; use `basicly usage outcomes`. Forecast error per dispatch, over local run records and committed markers. Refuses to compute an error for a record missing either half and reports those as unpaired, so an empty report explains itself |
| `basicly usage tuning` | Advise every governed factory parameter from the recorded dispatches: the value in force, the outcome distribution under it, and a recommendation labelled measured or seeded. Advisory only; it writes nothing |
| `basicly usage lane-split` | Split each persisted lane transcript into a context-acquisition share and an implementation share |
| `basicly usage outcomes` | How every recorded dispatch ended, with the failure share as an explicit rate |
| `basicly usage release <tag>` | For each record cited between the previous tag and `<tag>`: its dispatch time, and its tokens as uncached input, cached read, cached write and output, never as cost. The release window runs from the previous tag to `<tag>`. A source with nothing for a record prints `unknown`, not zero. Read-only |
| `basicly usage tracker [--promote] [--refresh-surface] [--as-json]` | The measured external-tracker surface the replacement scope is frozen from |
| `basicly catalog list [fragment\|skill\|agent]` | Table of catalog sources of the given kind |
| `basicly catalog new <fragment\|skill\|agent> NAME [--category C] [--description D]` | Scaffold a new source in the correct format |
| `basicly catalog lint` | Source-format and composition gate; wired as a pre-commit hook and a CI step |
| `basicly catalog verify` | Deterministic content checks beyond the load path: duplicate bodies, contradictions, ambiguity, scope overlaps |
| `basicly catalog review [--runner NAME] [--dry-run]` | Deprecated; use `basicly catalog verify`. Advisory agent-assisted semantic review; always exits zero |
| `basicly catalog dump` | The composed selection the build would make: the technology axis and every fragment root in load order, each overlay-over-core override beside the core source it shadows, then every planned output with the axes it declares and every item it selected with that item's own origin |
| `basicly rubric eval <issue> [--runner NAME] [--dry-run]` | Deprecated with no replacement. Evaluate the issue's work-type behavioural rubric: deterministic checks through the verify runner, judged checks through one agent prompt. Reports an advisory gate, promotable by naming it in the required set |

The names above are the whole authoring surface. Of the two planned reporting views, the conflict
one was cut from scope and the `basicly catalog verify` output covers that need; the override one
is `basicly catalog dump`.

**Harness.**

| Command | Behaviour |
| --- | --- |
| `basicly session start [--json] [--full] [--rows N]` | Establish persistent tracker memory, then provide orientation for a session, with every line derived and none authored: the newest note tagged `[session handover <date>]` on whichever record carries it (where the last session stopped, or that no session said), the ranked ready set carrying the ranking policy that produced it, what is blocked and by what, historical grant data and explicit spending limits where this checkout can see the spend, and the decision records whose status in [38. Decision records](../architecture/architecture.md#38-decision-records) is not `accepted`. By default the grants and the decision records print one summary line each; `--full` prints their tables. An empty ledger says so rather than drawing an empty frame. When the running basicly is older than the version in `.basicly/state/install.json`, its first line names both versions and the `uv tool install --force` command for the pinned release wheel. Refreshes machine-local vault state and refuses startup when tracker memory or credentials are unavailable |
| `basicly worktree create\|list\|cleanup\|prune-merged\|scratch` | Sibling worktree lifecycle: create provisions dependencies and installs the gates; cleanup removes the worktree and its merged branch; prune-merged removes every lane that is merged into origin's default branch, clean, not live, held by no open record and has commits of its own, local only and never forced, and then each registered scratch folder whose record the ledger shows closed and each preserved archive of a merged lane older than 7 days. scratch RECORD makes a registered scratch folder under the git common dir. The post-merge hook and `basicly session start` run the whole cleanup. `basicly tracker write -- close` removes the registered scratch folders of closed records, in any worktree. Each lane or folder that prune-merged, cleanup, `basicly cleanup` or a close removes adds one JSON line to `basicly-removals.jsonl` in the git common dir, with the path, the branch, the last commit, the UTC time and the remover (the command and the session id); prune-merged prints that file after a removal |
| `basicly cleanup [--dry-run] [--record RECORD] [--discard LANE] [--backups] [--end]` | Remove the calling session's own worktree lanes and scratch folders. It deletes a lane only when the session made it (the owner file that `basicly worktree create` writes), `git rev-list --cherry-pick --right-only` against origin's default branch lists no commit (a merge commit counts as unlanded), `git status --porcelain` prints nothing, no live session works in it and no open record binds it or names it in its text. It removes a worktree with `git worktree remove` and no force flag, and deletes the branch only at the commit it checked; a branch that moved is kept. Each kept artifact names the failed condition; harness branches without a lane and unpushed tags are kept with "no creation log". `--dry-run` changes nothing but a fetch. A delete needs `--record`, which lists each delete with its last commit. `--end` also removes the session's own scratch folders. `--discard LANE` bundles an unmerged lane branch under `~/.local/share/basicly/bundles` and names the bundle on the record first. `--backups --dry-run` also lists the session's own older lane versions and backups of a merged, closed `--record`; without `--dry-run` it refuses |
| `basicly worktree merge\|bg-isolation` | `merge` refuses and names the route that replaced it: push the branch, open a pull request and merge it with `gh pr merge` once CI is green on its head; `bg-isolation` turns off the host's own background isolation so the loop isolates itself |
| `basicly verify [--mode fast\|full\|staged] [--issue ID] [--gate NAME] [--fix]` | Run the consumer's configured checks for a mode and optionally record a tracker gate; the fix flag applies mechanical repairs first |
| `basicly policy dor\|scaffold\|gate\|rework` | Report the definition-of-ready, emit a body with every required heading, and read or record gate and rework state |
| `basicly policy checkpoint` | Inspect phase checkpoints. Set a token limit with `policy budget` and read past grants with `session start --full`. Normal task transitions use the user request without another grant ceremony |
| `basicly policy budget <issue> [--tokens N\|--clear]` | Record an explicit user token limit, show it, or clear it when the user withdraws it. A task needs no default budget |
| `basicly decompose` | Turn a feature into child issues plus a computed dependency graph |
| `basicly loop status\|advance\|run <issue>` | Drive one issue through the loop; a blocked step exits nonzero and names the input it needs |
| `basicly loop preflight\|supervise\|stop` | The multi-lane path: preflight is read-only and reports clean base, live worktrees, runner, optional spending limits and a per-lane band table; supervise dispatches ready lanes, routes their outcomes and lands green work; stop asks a running supervisor to finish the round it is in |
| `basicly loop session\|watch\|decisions\|answer\|decide\|kill` | A second session observes a live run and clears what a lane is blocked on. Answer records a human answer, decide invokes the confined decider agent, and kill closes a lane with a recorded reason behind a one-time confirm code that no grant and no terminal substitutes for |
| `basicly loop improve [--dry-run]` | The second loop shape, taking no issue: run the repository's improvement controller, which measures one declared property, selects one target deterministically and files at most one lane |
| `basicly commit <description>` | Assemble the conventional-commit envelope from engine state and commit the staged change. Only the description is authored; the commit-message hooks stay the gate |
| `basicly runner list\|dry-run\|run` | `run` is deprecated; use `basicly loop run <id>`. Agent-agnostic headless runner adapters; the dry run prints the exact command an adapter would execute before any live invocation |
| `basicly tracker ready\|blocked\|stats\|show\|list` | The backlog, read out of the owned ledger: ready is the ranked set that can be worked now, blocked names what holds each record that is not ready, stats totals the graph by status, and show and list read one record and the set. The engine resolves the ledger's location, so a consumer never retypes it. A read loads only the tracker kit inside the installed basicly and runs no Python from the repository, so it is safe in an untrusted clone |
| `basicly tracker items --json [--status S]...` | Print each record that is not tombstoned as one item of the adapter contract v1: `id`, `title`, `status` (`open`, `in_progress`, `blocked`, `deferred`, `closed` or `other`), `rawStatus`, `priority`, `type`, `assignee`, `updatedAt` and `source`. `--status` repeats; the default is every status except `closed` and `other`. It exits 1 when the repository has no ledger. It runs no repository code |
| `basicly tracker describe --json [--vault-folder]` | Print the adapter description of contract v1: `name`, `version`, `contract`, the `watch` globs, the `writes` argv prefixes and the `statusMap`. `--vault-folder` adds the folder of the repository's vault on this machine as `folder`, and refuses where no vault is named. It runs no repository code |
| `basicly tracker write` | One human tracker write through the engine seam, so it lands on the store the engine reads rather than beside it. It runs the repository's tracker kit, and it refuses a kit that another basicly version installed: run `basicly install` to update the kit |
| `basicly tracker fold` | Fold every pending writer shard into the trunk log and commit the result, so a merged branch's events reach the log the readers read. The commit carries a record id taken from the shard's own events, so the commit-msg gate admits it. It refuses while the tree carries a change outside the ledger, and `basicly install` wires it to a `post-merge` hook so a consumer never has to remember it. It runs the repository's tracker kit |
| `basicly tracker sync` | Fetch the vault now and refresh the local tracker view |
| `basicly tracker verdict ID --pr N --verdict PASS\|PASS+NOTES\|FAIL [--notes TEXT]` | Record a verdict on the sha256 of the pull request's exact `git diff BASE...HEAD`, with the reviewer's holder name, as a `[verdict]` comment on the record |
| `basicly tracker merge ID --pr N` | Merge the pull request with `gh pr merge --merge --match-head-commit` only when the latest verdict passes on the same diff sha256, its reviewer is not the record's holder, and every CI run on the head succeeded. Any other flag is refused. Writes a `[merge decision]` comment |
| `basicly tracker agent [--session ID] -- CLIENT [ARGS]` | Launch a foreground client with a distinct tracker session. Its MCP tools and Git hooks inherit that identity. Use an explicit session for an intentional resume. Codex registration must forward the tracker environment. |
| `basicly tracker bootstrap [--repository DIR]` | Establish machine-local tracker memory before implementation. Refresh vault access and read the canonical view, or refuse with a setup or credential remedy. |
| `basicly tracker serve` | Serve the backlog as a web page and an HTTP API on `127.0.0.1:8765`, through the board kit. Each API endpoint runs the tracker kit command of the same name and returns its JSON. Writes remove machine paths the way the engine write seam does. `--web DIR` serves your own page. It runs the repository's tracker kit |
| `basicly tracker scrub` | Rewrite the committed ledger without machine-specific paths or usernames, and print how many events changed. The named surface for the repair `tracker-path-scan` demands: an import necessarily carries the source's `created_by` and `source_repo_path`, and before this verb the only working repair was a `python -c` into a library function. It runs the repository's tracker kit |
| `basicly release <version> --issue ID [--date D] [--dry-run] [--autonomous --root ID]` | Audit published tags on origin, refresh the committed release history and shipped-file inventory, bump the single-sourced version, regenerate version-stamped projections in a fresh interpreter, leave the install pins on the published version, fold the per-lane changelog fragments into a dated section and commit, with no tag. **Never pushes**: deliver the release commit by pull request. After the merge, the same command on main tags the merge commit and prints `git push origin vX.Y.Z`; it names, and never runs, `git tag -d` for a local tag of that version that origin does not hold. It and its dry run end with three `install:` lines for the new version: the global `basicly` install, the global `orch` install and the `orch install --release` line. Refuses while an open `consumer-proof` issue of the nightly `consumer-proof.yml` workflow exists, and when gh cannot read the issues |
| `basicly consumer-proof [--only NAME] [--throwaway-vault]` | Build a wheel of HEAD and, in a fresh clone of each `[[release.consumers]]` entry (a sibling folder, or `$BASICLY_CONSUMERS_ROOT/<name>`), run `basicly install`, a real commit through the consumer's own hooks and its own CI commands; record the result for that commit in the git folder. `--only` proves only the named consumers and refuses an unknown name. `--throwaway-vault` installs the wheel and runs each consumer's own CI commands only: it skips the vault record and the commit through the consumer's hooks, so it reads and writes no vault, and it does not prove that commit. The nightly `consumer-proof.yml` workflow runs it for the public consumers |
| `basicly release-checks` | Run each `local_only` record check alone and print its time, then run the live-ledger tests only when one of their inputs changed since the last release tag, printing whether they ran or were skipped. When `.scripts/tutorial_walk.py` exists, it builds the wheel and runs the tutorial walk on it, and fails when the walk fails. It runs no full suite. On a clean tree it records the result for HEAD, and `basicly release` refuses a cut while no pass is recorded for HEAD |
| `basicly release-pins <version> --issue ID` | Move every install pin on the consumer surfaces (README, site, package READMEs, how-to and tutorial pages, tracker bootstrap) to the given version and commit on the current branch. Refuses unless the engine is at that version, the tree is clean, the pins name one other version and `gh release view` shows the release published and not a draft. **Never pushes**: deliver the commit by pull request |

The release dry run assembles the candidate in a temporary checkout and runs the actual commit
hooks. It reports gate failures or the verify runner's gate count without changing this checkout.

Release preparation checks origin before it writes. `--dry-run` reports newly published earlier
versions without changing files. A missing or moved published tag, an unavailable origin, or
a missing or moved local canonical tag refuses the release. Fetch the published tags with
`git fetch origin --tags`, then verify their commits before retrying.

`src/basicly/release_history.json` records published version tags and their peeled commits.
Ordinary builds, tests and `uv run python -m basicly.shipped_core` use this committed input
offline. They ignore unlisted local tags and refuse missing or moved canonical refs. Release
preparation commits both the refreshed input and the complete inventory. A failed preparation
restores the previous input with the other tracked release files.
