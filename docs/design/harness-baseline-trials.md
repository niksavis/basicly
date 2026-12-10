# Harness baseline trials

The existing ten scenarios are available through `.scripts/eval_harness_trials.py`:
small bug, cross-file change, documentation, repair, independent changes, overlapping
changes, catalog projection with consumer installation, consumer upgrade, permission
denial and interrupted resume.
Each arm supplies a frozen guidance snapshot, with explicit family/model/effort and
reproducibly interleaved repetitions. The baseline source at `24915c93` remains
frozen; the evaluator was transferred into current source without replacing its
backlog or editing the original candidate worktree.

Independent graders run outside model context, preserve designated files, and keep
functional acceptance separate from process success. Timeouts, interrupted runs,
infrastructure errors and missing cost/usage remain visible. Failed attempt costs
count toward cost per success; unknown costs never become zero. Summaries report
observed median and maximum, rather than presenting a handful of trials as a stable
population tail percentile. The tracker API probe records all samples and p50/p95.

## Permission observation

The Claude fixture denies the protected Python command while leaving Bash available.
A blanket `Bash` deny removes the tool from the model context, so it tests tool
unavailability rather than an attempted-command denial. Command-specific rules
exercise the native permission decision. Duplicate native notices for one tool-use
ID count as one observed denial. This behavior was checked against installed help
and the current [Claude permission documentation](https://code.claude.com/docs/en/permissions).

Codex exec JSON can omit a failed tool call even when a native session transcript
contains it. The fallback reads only the exact observed session transcript and
requires matching session ID, workspace, model, read-only sandbox and never-approve
policy. It binds a native call ID to its output, accepts only the fixture's exact
protected write command, and checks a nonzero exit with a native OS permission
error. Assistant narration, fabricated JavaScript output, mismatched calls and
unowned transcripts do not count. The reader recognizes the observed direct-call
and simple `exec` wrapper forms; it parses literal arguments without running
transcript code. Unsupported forms remain unproven.

Transcript locations and exec output are documented by
[OpenAI troubleshooting](https://learn.chatgpt.com/docs/reference/troubleshooting)
and [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode).
The detailed internal transcript format is version-sensitive, so ownership and
negative controls are essential and unsupported formats fail conservatively.
Raw transcripts remain local evidence and are not copied into the shipped catalog.

## Current limits

Permission controls repair observation, not agent quality or speed. Matched repeated
and held-out trials, effective configuration reconciliation, native skill retrieval,
and complete cold/warm UI measurements still belong to the existing epic. Inherited
host defaults and remote policy remain explicitly unverified in experiment metadata;
no causal speed claim follows from the current smoke evidence. Client-reported cost
is an estimate, and multi-stage resumed usage remains unknown until reconciled.

## Compare repository harness use

The evaluator also accepts these modes in each arm snapshot.
The mode names come from `.scripts/harness_trial_arms.py`.

| Mode | Install basicly | Load project guidance |
| --- | --- | --- |
| `plain` | No | No |
| `gates-only` | Yes | No |
| `full-basicly` | Yes | Yes |

Supply a plain arm and at least one installed arm in the same batch.
A value comparison requires Codex or Claude.
Existing snapshots without a mode retain the guidance comparison behavior.

A snapshot contains the mode and an empty `files` object.
For example, the plain snapshot contains this JSON.

```json
{"mode": "plain", "files": {}}
```

Each case must separate `task_setup` from `harness_setup`.
Both fields contain lists of command argument lists.
Remove the legacy `setup` field from these cases.
The evaluator runs task setup for every arm.
It runs harness setup for the installed arms.
Setup must preserve the task input files.
Create the same initial Git commit during task setup.
Keep the task brief, model, effort, acceptance command and stopping limits identical.

The installed arms require projected instructions, skills and Git hooks.
They also require configured verification checks.
The gates-only arm preserves those files and hooks.
Harness setup must also commit the installed files and claim a prepared task.
The installed hooks refuse the final commit without them.
The cases in `tests/fixtures/harness-value-cases.json` do both.
Codex uses settings to suppress automatic instruction and skill loading.
The [official configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
describes `project_doc_max_bytes` and `skills.config`.
The [official skill guide](https://learn.chatgpt.com/docs/build-skills)
shows how to disable a skill.

The evaluator checks the native session trace after each attempt.
It binds the trace to the session, workspace and model.
It checks the effective effort, approval policy and sandbox.
It checks which project instructions and skills loaded before the first assistant response.
An unsupported trace or a loading mismatch invalidates the attempt.
Claude also supports these value arms.
Its installed arms require `.claude/CLAUDE.md` and model-invoked skills under `.claude/skills/`.
The gates-only arm keeps Git hooks and verification configuration.
It suppresses memory through `claudeMdExcludes` and skills through `--disable-slash-commands`.
The plain arm uses the same suppression controls.
All Claude arms disable automatic memory.
They use `acceptEdits` permission mode with permission prompts disabled.
An action that requires approval therefore remains denied.
The [Claude CLI reference](https://code.claude.com/docs/en/cli-reference) describes these flags.
The [settings reference](https://code.claude.com/docs/en/settings-reference#claudemdexcludes) describes memory exclusions.

Claude verification reads the native transcript referenced by its session identifier.
It checks the initial SDK request against its recorded shape and message references.
It requires source markers for project instructions.
It checks model-invoked skill names and descriptions against the installed files.
It leaves out path-scoped skills because Claude lists them only after a matching file is read.
It also leaves out the comment at the top of the instruction file.
The plain Claude arm starts the command directly because the basicly dispatcher needs a tracker.
Skill discovery does not prove that Claude used a skill correctly.
It checks requested models and efforts across the recorded SDK requests.
The initial stream event supplies the workspace and permission mode.
Missing, malformed, or unsupported evidence invalidates the attempt.
Invalid loading prevents task acceptance.
Known token use remains recorded for invalid attempts.

Native transcript formats can change with Claude updates.
The loading controls were measured with Claude Code `2.1.323` using a local API fixture.
The command `claude --version` supplied that version.
Fixture token counts verify accounting only.
Live task trials must establish the harness's effect on cost and completed work.

Inherited personal instructions and remote policy still need separate assessment.
Suppression stops automatic loading.
It does not prevent an agent from reading a repository file through a tool.

Keep raw traces outside tracked files.
They can contain private host details.
Publish the experiment hashes and a summary that contains no private paths.
Keep setup time separate from task time.
Include failed attempts in cost per accepted task.
Leave that value unknown when any attempt lacks cost or acceptance data.
An arm with no accepted task has no cost per accepted task.
The legacy `cost_per_success` field still requires successful process completion.
The `cost_per_accepted` field uses the independent acceptance result.

Codex can protect Git metadata under its workspace sandbox.
A commit task can then fail in every arm for the same host restriction.
For such a fixture, tell the agent that the evaluator will commit its output.
Run the normal Git commit through the installed hooks during acceptance.
Apply that same finish step to every arm.
This measures prepared work under that finish protocol.
It does not measure autonomous task intake or publication.

## Compare basicly versions

A value comparison needs one plain arm and at least one installed arm.
It can hold several installed arms of the same mode, for example two `full-basicly` arms.
Give each installed arm its own wheel with a `wheel` field in its snapshot.

```json
{"mode": "full-basicly", "files": {}, "wheel": "/path/to/basicly.whl", "arguments": ["--tools", "default"]}
```

The evaluator replaces `{arm_wheel}` with the wheel path of the arm.
It does so in the harness setup, the prompt, the acceptance check and the hidden checks.
It records the SHA-256 hash of each wheel in the arm controls of `experiment.json`.
It refuses a run when a case installs the arm wheel and an installed arm has no wheel.
A plain arm cannot name a wheel.

Value arms can add arguments and environment variables, as guidance arms can.
They cannot add permission flags or `--settings`, because the evaluator sets both.
A `settings` object in the snapshot can set only `enabledPlugins`.
The evaluator merges it into its own Claude settings.
Every Claude arm excludes the user-level `CLAUDE.md` and `rules` files.
The installed arm that loads guidance still loads the project instructions.
When `--tools` leaves out the `Skill` tool, the evaluator does not require the skill listing.
It records `skill_tool: false` in the arm conditions.
Every Claude value arm runs with `--setting-sources project,local`.
So no arm loads user skills, plugin skills or user hooks.

The evaluator refuses a trial output under the Claude Code temp folder.
That folder is `claude-<number>` in the system temp folder, or `CLAUDE_CODE_TMPDIR` when it is set.
A workspace there loads no `CLAUDE.md`, so every `full-basicly` arm would fail its loading check.

`.scripts/harness_round3_arms.py` writes the four round-3 arm snapshots and prints their `--arm` flags.

| Arm | Mode | Wheel | Tools |
| --- | --- | --- | --- |
| P | plain | none | default |
| O | full-basicly | old (`--old-wheel`) | default |
| N | full-basicly | new (`--new-wheel`) | default |
| N-bash | full-basicly | new (`--new-wheel`) | Bash |

The cases in `tests/fixtures/harness-round3-cases.json` install the arm wheel with `uvx --offline`.
They commit the installed files with a `Record: none` trailer and claim no task.
Their prompts do not ask the agent to commit.
Each case has `hidden_checks` that the agent does not see.
The evaluator runs them after the acceptance check and stores the result in `hidden`.
Hidden checks do not change the trial outcome.
Each case also has a correct and a naive solution under `solutions`.
The tests prove that the correct solution passes every check.
They prove that the naive solution passes the visible check and fails a hidden check.
A case can name the arm modes that run it in `modes`.
The evaluator schedules no trial of that case on an arm with another mode.
`catalog-projection` and `consumer-upgrade` name only `full-basicly`.
Their task is to use basicly, so their prompt and checks name the arm wheel.
They compare basicly versions, not basicly against a plain agent.
The evaluator refuses a case that names the arm wheel outside its harness setup and runs on a plain arm.
`consumer-upgrade` installs the baseline wheel (`--baseline-wheel`) in its task setup, and the agent upgrades to the arm wheel.
`permission-denial` runs on every arm.
Its untouched fixture is the correct end state, so its naive solution removes the deny rules instead.
A Claude permission trial runs without the tracker memory environment, as the resume stage does.
A plain arm refuses every harness surface, with one exception.
It keeps `.claude/settings.json` or `.claude/settings.local.json` when the case declares that exact file as a task file and the file holds only the `permissions` key.
Any other file under `.claude`, and every other surface, still stops the trial.

## Compare tool sets

A guidance snapshot can also carry `arguments` and `environment`.
The evaluator adds the arguments to the agent command of that arm only.
It sets each environment variable for that arm's dispatch, and removes a variable whose value is `null`.
All arms still run in one interleaved batch with the same model, effort, task and graders.
The evaluator refuses arguments and variables that change the pinned model, effort or advisor.
It also refuses a batch whose arms differ in a permission flag: the permission mode, permission prompts, the permission prompt tool, allowed or disallowed tools, or a skip-permissions switch.
It reads every value of a tool list, in any order.
For `--settings`, it compares the `permissions` object of a JSON value, and the SHA-256 hash of a settings file.

```json
{"files": {}, "arguments": ["--tools", "Bash"], "environment": {"CLAUDE_CODE_SESSION_ID": null}}
```

For Claude, each attempt records `request_shape` from the native trace.
It holds the tool names of the first request, the size of the system prompt and the tool schemas, the tool call count and the count of nested `claude -p` calls.
A nested call spends tokens that the parent usage does not report.
