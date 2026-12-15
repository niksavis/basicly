# .scripts

Cross-platform scripts for this repository.

## Conventions

- Prefer Python scripts for portability across Windows, Linux, and macOS.
- Use `uv` to run scripts and tools (for example: `uv run python .scripts/<script>.py`).
- Keep scripts idempotent and non-interactive when intended for CI.
- Avoid hardcoded absolute paths and shell-specific behavior.

## Available scripts

- `python src/basicly/lefthook_artifacts.py --download` prepares the pinned,
  checksum-verified Lefthook release for source development and packaging.
  A failed or timed-out download is tried up to 3 times, with a 60 s read
  timeout each and no new try after 240 s for all downloads; an HTTP 4xx
  answer is not retried.
  Use `--from-dir <directory>` for supplied local artifacts. Assets stay in
  ignored `build/lefthook/`; builds and consumer installs never download them.
  Every entry names the official upstream release URL, so the repository holds no
  binary, archive or patch.
  To bump Lefthook, update `src/basicly/lefthook_assets/manifest.json` with the
  chosen version, official release URLs and the SHA-256 hashes that upstream
  publishes in `lefthook_checksums.txt`, for all six binaries and the checksum
  file. Review the new license, prepare with
  `--download`, and test the built distributions before releasing basicly.
  The manifest also sets the generated configuration's minimum version.
  Consumers receive and replace the old executable when they rerun install with
  that basicly release; their Lefthook version follows basicly's pin.
- [`setup_git_identity.py`](setup_git_identity.py) — scaffold per-remote git identities
  via conditional includes, so the right name/email is selected by a repo's remote URL
  without setting a global `user.email`. Carries no identities of its own; pair it with
  the `identity-guard` hook. Run `uv run python .scripts/setup_git_identity.py --help`.
- [`generate_release_changelog.py`](generate_release_changelog.py) — release changelog
  helper (see the release-process skill).
- [`docs_claims.py`](docs_claims.py) — generate the documentation blocks this repo can
  derive from its own tree (always-on character counts, catalog inventories) and assert
  the claims it can only check (every shipped subcommand appears in the architecture
  command tables). Wired as the `docs-claims` [`[[verify.checks]]`](../basicly.toml)
  entry, so `--check` gates every commit and `--fix` is the mechanical repair.
- [`headroom.py`](headroom.py) — report how many tokens a module may still add before
  `module-size` refuses it, against its cap or its frozen baseline. Not a gate — the ratchet
  already binds at commit time; this is the read that sizes a change before it is written. Run
  `uv run python .scripts/headroom.py <path>`, or with no path for every module an ordinary
  edit would take past a bound.
- [`generate_model_map.py`](generate_model_map.py) — resolve each model tier's anchor
  against models.dev into the committed [`model-map.json`](../.basicly/core/models/README.md),
  and `--check` it for upstream drift. Needs the network, so it runs at authoring and
  check time only — never in the dispatch path and not as a commit-time gate.

## Native Claude permission probe

On POSIX with Claude Code installed, run `uv run python .scripts/probe_claude_permissions.py --group <group>` for `git_options`, `remote_deletes`, `readonly_allow` and `tracker_allow`. Each group reads `tests/fixtures/permissions_native.json` and the catalog, uses a local Messages API fixture to supply exact Bash calls, and substitutes harmless Git, GitHub and basicly executables. No real destructive command or vendor API request runs. JSON reports and transcripts stay in the printed temporary directory.

Deny groups grant their command families so a missing deny fails; allow groups grant only the catalog. Each has positive and negative controls. `--catalog <permissions-directory>` reruns the same matrix against a previous catalog. The probe uses native `dontAsk` permission matching, not an imitation glob matcher or an auto-mode classifier. Validate classifier policy separately with the real service; fixture API usage counters are synthetic. Recheck after Claude upgrades.

## Model comparisons

The evaluator prepares guidance comparisons without a model request when you pass `--dry-run`.
Use a scratch directory outside repositories and instruction trees.
Set `BASICLY_PROJECT` to the checkout path.
Prepare the before and after snapshots described in [the trial design](../docs/design/harness-baseline-trials.md).

Prepare an Opus owner comparison with the advisor disabled.

```sh
CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1 uv run --project "$BASICLY_PROJECT" python "$BASICLY_PROJECT/.scripts/eval_harness_trials.py" --family claude --model claude-opus-5-5 --effort high --advisor-model off --case small-bug --arm before=before.json --arm after=after.json --output opus --dry-run
```

Prepare the same comparison with a Fable advisor.

```sh
CLAUDE_CODE_DISABLE_ADVISOR_TOOL=0 uv run --project "$BASICLY_PROJECT" python "$BASICLY_PROJECT/.scripts/eval_harness_trials.py" --family claude --model claude-opus-5-5 --effort high --advisor-model claude-fable-5-2 --case small-bug --arm before=before.json --arm after=after.json --output advised-opus --dry-run
```

Prepare a Fable owner comparison with the advisor disabled.

```sh
CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1 uv run --project "$BASICLY_PROJECT" python "$BASICLY_PROJECT/.scripts/eval_harness_trials.py" --family claude --model claude-fable-5-2 --effort high --advisor-model off --case small-bug --arm before=before.json --arm after=after.json --output fable --dry-run
```

An inherited effort override must match the requested effort.
Advisor arrangements remain separate in summaries.
Completed trials record observed models and reject mismatched model results.
Missing model evidence remains unverified.
Managed effort caps and advisor availability still need live verification.
Claude value comparisons support `plain`, `gates-only`, and `full-basicly` snapshots.
These comparisons require separate task and harness setup commands.
Follow [the value comparison procedure](../docs/design/harness-baseline-trials.md) to prepare those inputs.
The evaluator requires native evidence for instruction discovery, skill discovery, model, effort, and permissions.
Unsupported evidence invalidates the attempt.
Local API fixtures verify the comparison controls and token accounting.
Live model trials must establish any improvement in cost or task completion.

Codex effort follows [the configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference#model_reasoning_effort) and [current model capabilities](https://developers.openai.com/api/docs/guides/deployment-checklist).
The Claude effort policy follows [Claude's model configuration](https://code.claude.com/docs/en/model-config#adjust-effort-level).
Advisor configuration follows [Claude's advisor documentation](https://code.claude.com/docs/en/advisor).
The general evaluation method follows [Anthropic's Fable prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2).

## Review log

After the fixes, the author of a change writes one comment on its record for each review: `review-log: run ID, lines N, cost_k N, seconds N, true medium or higher defects N`. The last number counts the findings of this review that proved true. A later line for the same run replaces the earlier one.

- `uv run python .scripts/review_log.py run ID` prints the line from the transcript of one reviewer run. `lines` comes from the first git summary ("3 files changed, ...") in any tool result, or is `unknown`. Check it against the reviewed range and correct it by hand. Replace the last `N`.
- `uv run python .scripts/review_log.py missing --root CHECKOUT` lists each review that started after the Stop hook asked for one and has no line. CHECKOUT is the main checkout, where the sessions ran.
- `uv run python .scripts/review_log.py table` prints all lines and a count per size class.

Cost is in thousands of input tokens: a cache write counts 1.25 (2 for one hour), a cache read 0.1, an output token 5. The script reads Claude Code transcripts only.

## Git hooks

Git hook scripts moved to [`.basicly/core/hooks/`](../.basicly/core/hooks/) — they
are now a first-class, catalog-distributed artifact type alongside fragments and
skills (see [`docs/architecture/architecture.md`](../docs/architecture/architecture.md)), not repo-private
scripts. See that directory's README for the hook table and
[`.basicly/lefthook.yml`](../.basicly/lefthook.yml) for how they are wired.
