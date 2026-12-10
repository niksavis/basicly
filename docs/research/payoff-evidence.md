# Payoff evidence: Copilot, latency, interventions and retries

Result: Copilot cannot run the value trials yet, because the trial harness has no Copilot adapter. The Copilot CLI itself has the headless and pinning options a trial needs.
On the real basicly ledger of 2843 records, a warm tracker HTTP read takes 124 ms to 341 ms at the median, and a CLI read takes 848 ms to 803 ms.
Every round-3 trial now has counts of interventions, approval denials, guard refusals and retries, in [value-round-3.md](value-round-3.md#interventions-denials-and-retries).

Record: basicly-q64tj6q, for criterion 1 of basicly-gtb19bg.2. Measured 2026-12-10.

## Copilot coverage

Copilot ran no trial. The harness refuses it before any model runs:

```sh
uv run python .scripts/eval_harness_trials.py --family copilot --model x --effort medium --arm x --output /var/tmp/none
```

```text
eval_harness_trials.py: error: argument --family: invalid choice: 'copilot' (choose from 'codex', 'claude')
```

- `.scripts/eval_harness_trials.py` accepts `--family codex` or `--family claude` only. `load_arms` refuses any other family with "value comparisons require a native Codex or Claude family".
- `.scripts/harness_trial_arms.py`, `harness_trial_permission.py` and `harness_trial_runner.py` hold Codex and Claude cases only: where the instruction file and the skills go, which permission arguments apply, how a resume works and where the transcript is.
- The product runner already starts Copilot headless: the `copilot` entry of `BUILTIN_RUNNERS` in `src/basicly/runner.py` runs `copilot -p`.
- GitHub Copilot CLI 1.0.124 is installed here. Its `copilot --help` lists what a trial needs: `-p` for a headless run, `--model` and `--reasoning-effort` for the pin, `--allow-tool` and `--deny-tool` for permissions, `--session-id` and `--resume` for the interrupted case, `--output-format json`, and `--usage-output-file` for tokens per model.
- Copilot reports cost as AI credits and premium requests, not dollars. So its cost per accepted task would not compare with the Claude and Codex estimates. Its tokens would.

To run Copilot trials, those four harness files need a Copilot adapter, and the agent runs need a pace decision. No agent trial ran for this record.

## Tracker and board latency

Measured on private copies of the local basicly vault view (2843 records, a 31 MB event log). The source was unchanged after the run.
The [latency report](tracker-latency.json) holds every sample.

```sh
uv run python .scripts/eval_tracker_latency.py --ledger <vault-folder>/view-basicly --samples 30 --out docs/research/tracker-latency.json
```

`<vault-folder>` is the `folder` that `python3 .basicly/core/kit/tracker/cli.py status` prints.

| Read | Cold | Warm median | Warm p95 | Proposed warm budget |
| --- | --- | --- | --- | --- |
| HTTP stats | 734 ms | 341 ms | 438 ms | 876 ms |
| HTTP record | | 124 ms | 194 ms | 388 ms |
| HTTP ready | | 273 ms | 360 ms | 721 ms |
| CLI show | 817 ms | 848 ms | 916 ms | 1832 ms |
| CLI ready | 758 ms | 803 ms | 951 ms | 1902 ms |

- A cold read runs on its own fresh copy, with no derived snapshot. The operating system file cache stays warm.
- The CLI rows time the tracker kit CLI in ledger mode, one Python process per call, interpreter start included. They do not time `basicly tracker show` through the vault, which also resolves the vault view. That path was not measured.
- A CLI cold read is not faster than a warm one, so the derived snapshot gives the CLI no measured gain at this size.
- A write through the HTTP API took 421 ms. The new record was visible 317 ms after the write returned. That is the data freshness of one server. It excludes the board page's polling and rendering.
- Freshness across clones, through the vault fetch and share, was not measured.
- Each budget is twice the warm p95 of one run. It stays proposed until a baseline of several runs exists.

## Interventions, denials and retries

See [value-round-3.md](value-round-3.md#interventions-denials-and-retries). No trial had an intervention, because the runs were headless.

- Approval denials stand in for the prompts a person would have seen: P had 67, O 86, N 93 and N-bash 145 in 45 trials each. With 5 repetitions per cell, small differences are within the noise.
- basicly's guards refused 51 calls in the basicly arms. In O and N no trial with a guard refusal failed. The 4 N-bash `masked-bug` failures stopped on approval denials of file writes, not on a guard.
- `local-test-guard` refused 12 test runs in trial workspaces, where the task asks for that test run.
