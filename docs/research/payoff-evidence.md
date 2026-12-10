# Payoff evidence: Copilot, latency, interventions and retries

Result: Copilot cannot run the value trials yet, because the trial harness has no Copilot adapter; the Copilot CLI itself can run them headless with a pinned model.
On the real basicly ledger of 2842 records, the tracker HTTP API answers a warm read in 110 ms to 316 ms at the median, and the CLI answers in 709 ms to 742 ms.
Every round-3 trial now has an intervention and retry count, in [value-round-3.md](value-round-3.md#interventions-and-retries).

Record: basicly-q64tj6q, for criterion 1 of basicly-gtb19bg.2. Measured 2026-12-10.

## Copilot coverage

Copilot ran no trial. The reason is the harness, not the CLI.

- `.scripts/eval_harness_trials.py` accepts `--family codex` or `--family claude` only, and `load_arms` refuses any other family with "value comparisons require a native Codex or Claude family".
- `.scripts/harness_trial_arms.py`, `harness_trial_permission.py` and `harness_trial_runner.py` hold Codex and Claude cases only: where the instruction file and skills go, which permission arguments apply, how a resume works and where the transcript is.
- GitHub Copilot CLI 1.0.124 is installed here and, by its `copilot --help`, offers what a trial needs: `-p` for a headless run, `--model` and `--reasoning-effort` for the pin, `--allow-tool` and `--deny-tool` for permissions, `--session-id` and `--resume` for the interrupted case, `--output-format json`, and `--usage-output-file` for tokens per model.
- Copilot reports cost as AI credits and premium requests, not dollars. Its cost per accepted task would not compare with the Claude and Codex estimates. Tokens would.

To run Copilot trials, the harness needs a Copilot adapter in those four files, and a pace decision for the agent runs. No agent trial ran for this record.

## Tracker and board latency

Measured on a private copy of the basicly vault view (2842 records, a 31 MB event log). The source was unchanged after the run (source digest `f1f07054a5cf`).
The [latency report](tracker-latency.json) holds every sample.

```sh
uv run python .scripts/eval_tracker_latency.py --ledger <vault-folder>/view-basicly --samples 30 --out docs/research/tracker-latency.json
```

`<vault-folder>` is the `folder` that `python3 .basicly/core/kit/tracker/cli.py status` prints.

| Read | Cold | Warm median | Warm p95 | Proposed warm budget |
| --- | --- | --- | --- | --- |
| HTTP stats | 659 ms | 316 ms | 352 ms | 704 ms |
| HTTP record | | 110 ms | 162 ms | 325 ms |
| HTTP ready | | 235 ms | 283 ms | 567 ms |
| CLI show | 744 ms | 709 ms | 753 ms | 1506 ms |
| CLI ready | 720 ms | 742 ms | 835 ms | 1670 ms |

- Cold is the first read against a copy with no derived snapshot. The operating system cache stays warm.
- A CLI read starts one Python process, so its time includes the interpreter start.
- A write through the HTTP API took 421 ms. The new record was visible 289 ms after the write returned. That is the data-freshness figure of one server. It excludes the board page's polling and rendering.
- Freshness across clones is not measured here. It depends on the vault fetch and share. One claim in this session took 4.3 s to settle (single sample).
- Each budget is twice the warm p95, labelled proposed until a baseline of several runs exists.

## Interventions and retries

See [value-round-3.md](value-round-3.md#interventions-and-retries). Interventions are 0 in every trial, because the runs were headless. Approval denials stand in for the prompts a person would have seen, and P has the fewest (67 in 45 trials, against 86 for O and 93 for N).
