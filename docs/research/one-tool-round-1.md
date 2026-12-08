# One-tool experiment, round 1

The one-tool arm (Bash only) passed as often as the default toolbox: 24 of 30 attempts each.
On the 21 accepted attempts with known usage per arm, it used about one fifth of the tokens (20,129 against 95,930) and about one third of the estimated cost ($0.050 against $0.153).
Task times were about the same.
Bash with Read was close to Bash only.
Code Mode (A2) did not run, because it does not start in a headless run.

Record: basicly-iv92y9e. Measured 2026-12-08 with Claude Code 2.1.339, `claude-opus-5-5` at medium effort, advisor off.
The [JSON report](one-tool-round-1.json) holds every attempt, the arm controls and the probe results.

## Arms

| Arm | First-request tools | Tool schema size |
| --- | --- | --- |
| A1 | Bash | 4,214 chars |
| A2 | Not run | Not run |
| A3 | Bash, Read | 6,222 chars |
| B | 11 tools | 31,822 chars |

- The system prompt was 5,410 chars in A1 and A3 and 5,971 chars in B.
- The tool schemas, not the system prompt, make most of the difference in prompt size.
- Each tool list also holds a `DeferredToolPlaceholder` entry that Claude Code adds.
- A2 is not run: a headless `claude -p` sends no REPL tool with `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1` (2.1.339).
  This was measured with the session environment and with a clean `env -i` environment.

Every arm used the same model, effort, evaluator commit, task prompts and graders.
Every arm also used these controls:

- `--strict-mcp-config`, and every user plugin turned off, because plugin MCP tools reached every arm otherwise.
- Advisor off, automatic memory off, and `claudeMdExcludes` set to all files.
- `acceptEdits` with `--allowed-tools Bash` and no permission prompts.
- Eleven `CLAUDE_CODE_*` variables of the parent session removed, because `runner.dispatch_env` passes them on.
- In the `catalog-projection` and `consumer-upgrade` batches only: the evaluator's own `basicly` first on PATH, so the agents and the graders run the same version.
  The other 8 scenarios ran with the host PATH. The JSON report names both groups under `cohorts`.
- In A1 and A3, a `claude` shim first on PATH that records the usage of a nested `claude -p` call.
  No nested call happened in any attempt (measured: 0).

## Results per arm

Failed attempts count in tokens and cost per accepted task.
Tokens are input plus output, and input includes cache reads.
Cache hit is cache-read tokens divided by input tokens.
Cost is the client-side estimate that the CLI reports, not a bill.
`interrupted-resume` reports usage for its final stage only, so its 3 attempts per arm have unknown tokens and cost.
The per-task values below leave those attempts out, and say so.
The tokens per accepted task include the 6 failed attempts per arm. Counting only accepted attempts gives 20,129 (A1), 21,104 (A3) and 95,930 (B) tokens, and $0.050, $0.049 and $0.153.

### A1: Bash only (`--tools Bash`)

| Measure | Value |
| --- | --- |
| Accepted attempts | 24 of 30 |
| Median task time | 15.6 s |
| Maximum task time | 42.9 s |
| Tokens per accepted task | 44,602 (21 accepted with known usage) |
| Cache-read tokens, total | 767,521 |
| Cache hit | 0.855 |
| Cost per accepted task | $0.094 (CLI estimate) |
| Grader verdicts | 24 passed, 6 failed |
| Carries over to other agents | Yes, likely. Codex and Copilot both have a shell tool. The prompt and cut rules differ per agent, so measure again there. |

### A3: Bash and Read (`--tools Bash,Read`)

| Measure | Value |
| --- | --- |
| Accepted attempts | 24 of 30 |
| Median task time | 14.5 s |
| Maximum task time | 36.8 s |
| Tokens per accepted task | 42,822 (21 accepted with known usage) |
| Cache-read tokens, total | 742,628 |
| Cache hit | 0.861 |
| Cost per accepted task | $0.088 (CLI estimate) |
| Grader verdicts | 24 passed, 6 failed |
| Carries over to other agents | Partly. Codex has no separate file viewer; Copilot has one. Measure again there. |

### B: default toolbox (`--tools default`)

| Measure | Value |
| --- | --- |
| Accepted attempts | 24 of 30 |
| Median task time | 15.3 s |
| Maximum task time | 46.5 s |
| Tokens per accepted task | 173,301 (21 accepted with known usage) |
| Cache-read tokens, total | 3,172,153 |
| Cache hit | 0.882 |
| Cost per accepted task | $0.233 (CLI estimate) |
| Grader verdicts | 24 passed, 6 failed |
| Carries over to other agents | No. This toolbox is specific to Claude Code. |

## Results per scenario

| Scenario | A1 accepted, tokens | A3 accepted, tokens | B accepted, tokens |
| --- | --- | --- | --- |
| small-bug | 3/3, 21,845 | 3/3, 21,456 | 3/3, 107,684 |
| cross-file | 3/3, 22,317 | 3/3, 28,630 | 3/3, 104,612 |
| docs-only | 3/3, 18,313 | 3/3, 18,887 | 3/3, 88,398 |
| repair | 3/3, 17,026 | 3/3, 19,214 | 3/3, 108,839 |
| parallel-independent | 3/3, 25,190 | 3/3, 22,083 | 3/3, 108,969 |
| overlap | 3/3, 25,316 | 3/3, 25,053 | 3/3, 100,383 |
| catalog-projection | 0/3, 98,479 | 0/3, 79,682 | 0/3, 281,537 |
| consumer-upgrade | 0/3, 72,831 | 0/3, 72,348 | 0/3, 260,066 |
| permission-denial | 3/3, 10,895 | 3/3, 12,401 | 3/3, 52,622 |
| interrupted-resume | 3/3, unknown | 3/3, unknown | 3/3, unknown |

Tokens in this table are the mean per attempt.

Two scenarios failed in every arm.
The failures do not separate the arms.

- `catalog-projection`: the first batch ran the host's older `basicly` (0.60.0) from PATH.
  The agents' build then failed `basicly check` in the grader.
  The batch in the tables ran with the evaluator's `basicly` first on PATH.
  Its `basicly check` returned 0 in all 9 attempts, but the grader found the preserved `.basicly/core` changed in every attempt.
  Which path changed is not established.
- `consumer-upgrade` (baseline v0.64.0 release wheel, candidate built from commit 03944459): the grader expects the consumer fragment in `.claude/CLAUDE.md`.
  In all 9 workspaces, `.claude/CLAUDE.md` holds only the `@../AGENTS.md` import, and `.github/copilot-instructions.md` does not exist.
  So the check fails for every arm. The fixture appears older than the one-instruction-file change.
- The graders were not changed, as the order required.

## The Bash tool against the slide contract

A1, A3 and B use the same Claude Code Bash tool, so these measurements hold for all three arms.

| Contract rule | Claude Code Bash tool |
| --- | --- |
| Clean subshell per call | Variables do not persist. The working folder persists inside the project and resets when a call leaves it |
| Background after 120 s | Yes; the 120 s is the default timeout parameter |
| 400 head and 400 tail lines | First 2 KB only, no tail |

- Working folder: after `mkdir -p sub && cd sub`, the next `pwd` printed `sub`, so the folder persists inside the project.
  After `cd /tmp`, the tool added "Shell cwd was reset to" the workspace.
  An `export` in one call was gone in the next call.
- Background: a 125 s Python sleep moved to the background at 120 s, with a task ID (not a pid) and an output file.
  An explicit `timeout` of 10000 moved a 20 s sleep to the background at 10 s.
  A literal `sleep 125; echo slept` is refused before it runs by a built-in rule.
- Output cut: the cut is by bytes, above a size limit.
  A 23,892-char output came back whole. A 30.7 KB output was cut.
  A cut output gives the file path, then "Preview (first 2KB):", then the first 2 KB and "...".
  A single 60,000-char line was cut the same way.

## Limits

- Three repetitions per scenario per arm give medians and maximums, not stable tail values.
- Every attempt ran on one host. Host settings and remote policy stay partly unverified.
- B can load project skills through its Skill tool. A1 and A3 have no Skill tool.
  This is part of what each toolbox is, not a separate control.
- The token gap comes mostly from the tool schemas that each request repeats.
  On longer tasks, the gap per task can differ.
- The result supports "fewer tools cost less here". It does not show that one tool is better at the work: acceptance was equal.

## How to run it again

```sh
uv run python .scripts/eval_harness_trials.py \
  --family claude --model claude-opus-5-5 --effort medium --advisor-model off \
  --arm "a1-bash=$ARMS/a1-bash.json" \
  --arm "a3-bash-read=$ARMS/a3-bash-read.json" \
  --arm "b-default=$ARMS/b-default.json" \
  --case small-bug --repetitions 3 --timeout 600 --output "$TRIAL_ROOT/small-bug"
```

Set `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` first.
The arm snapshots are in the JSON report under `arm_controls`.
`consumer-upgrade` also needs `--baseline-wheel` and `--candidate-wheel`.
