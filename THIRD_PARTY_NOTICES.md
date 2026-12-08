# Third-party notices

basicly adapts some text from other projects. This file names each source, the exact basicly parts that come from it, and its licence. All other content of the basicly skills is original basicly work under basicly's LICENSE.

## cursor/plugins pstack

- Source: <https://github.com/cursor/plugins>, folder `pstack`, commit fed69df5f88e94d4915417e88d6f7c37759625b6.
- Licence: MIT, Copyright (c) 2026 Lauren Tan. The full text is at the end of this section.

### Skills adapted from pstack

These skills were adapted whole from a pstack skill of the same name. basicly changed their wording and their links.

- `blast-radius`
- `correct`
- `create-verification-skill`, with `references/formal-verification.md` from pstack `create-formal-verification-skill`
- `maintain-verification-skill`, with `references/formal-verification.md` from pstack `maintain-formal-verification-skill`

### basicly skills with parts adapted from pstack

These are basicly's own skills. Only the parts listed here are adapted from pstack. All other content of these skills is original basicly work under basicly's LICENSE.

- `best-practices-audit`: `references/prose-audit.md`, the "Prose audit" section and the description words "prunes instruction prose that a check could enforce", from pstack `no-prose`.
- `decompose-plan`: the rules "End every child in a state you can check", "Cut a sweep into checked units" and "Migrate the callers, then delete the old API, in the same wave", from pstack `principle-sequence-verifiable-units` and `principle-migrate-callers-then-delete-legacy-apis`.
- `falsify-first`: the rules "Check a number you produced before anyone acts on it" and "When two fixes that share one premise fail the same gate, test the premise", and the section "Check a number this session produced" in `references/measurement.md`, from pstack `benchmark-checklist`, `principle-explain-the-number` and `principle-attack-the-premise`.
- `hill-climb`: `references/metric-climb.md`, from the pstack `poteto-mode` playbooks `hillclimb.md` and `perf-issue.md`.
- `plain-english`: `references/ai-patterns.md`, the paragraph on the signs of machine-written text and the step that scans for them, from pstack `unslop`; the section "Pick the document mode first" and the nine word rules from "Use the real name" to "Hedge once", from pstack `technical-writing`.
- `python`: the section "Types that refuse bad states", from pstack `principle-type-system-discipline`.
- `root-cause`: from pstack `principle-fix-root-causes` and the `poteto-mode` playbook `bug-fix.md`: `references/fix-contract.md`; the definition of the root cause as the first place the system went wrong; the rules "Do not guess at program state" and "A change that 'might help' is a hypothesis, not a fix"; step 1, "Reproduce it yourself, on the surface where it was reported", with making the trigger; step 2, listing rival causes and ruling them out by runtime evidence; the chain test "Is the state that triggered the failure legitimate?"; the Covers row, "every other place with the same fault that a search found"; and the advice to recommend the cheap signal that is always on.
- `session-finish`: `references/reflect.md`, from pstack `reflect`.
- `skill-creator`: `references/controlled-experiment.md`, from the pstack `poteto-mode` playbook `eval.md`. The rest of `skill-creator` is adapted from anthropics/skills (see below).
- `swarm`: `references/interrogate.md` and the interrogate mode paragraph, from pstack `interrogate`; `references/figure-it-out.md`, and the inconclusive verdict in the skill text, `references/report-format.md` and the `check` command, from pstack `figure-it-out`; the rules that a brief names the exact commits and the measurement method, and that a reply without them is a gap that is rerun once, in step 2 "Brief", the check step and `assets/brief.md`, from pstack `swarm`.
- `test-discipline`: `references/regression-first.md`, from pstack `tdd`; `references/refactoring.md`, from the pstack `poteto-mode` playbook `refactoring.md`; `references/idempotent-operations.md`, from pstack `principle-make-operations-idempotent`; the rules "Assert on behavior, not internals", "Pin the behavior before a refactor" and "Run a state-changing operation twice in its test", from pstack `principle-test-behavior-not-implementation`, `tdd` and `principle-make-operations-idempotent`.
- `validate-as-consumer`: `references/landing-verified-work.md`, from the pstack `poteto-mode` playbooks `shipping.md` and `autopilot-full.md`; `references/visual-parity.md`, from the playbook `visual-parity.md`; the rules "Check the real artifact, not a proxy" and "Build the lever for any check that is not trivial", from pstack `principle-prove-it-works` and `principle-build-the-lever`.
- `work-tracker`: `references/decision-trail.md`, from pstack `show-me-your-work`.

### pstack licence text

```text
MIT License

Copyright (c) 2026 Lauren Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Other sources

- `find-skills` is adapted from vercel-labs/skills `skills/find-skills` at commit 3694740352eeef5cdd689af694c485f1ff62eec3 (MIT, Copyright (c) 2026 Vercel, Inc.). Its licence text is in `.basicly/core/skills/find-skills/LICENSE.txt`.
- `skill-creator`, except `references/controlled-experiment.md`, is adapted from anthropics/skills `skills/skill-creator` at commit 8a1541c4a3ffa5a20a5a91de0dcf3f0bab1d1ef4 (Apache-2.0). Its licence text is in `.basicly/core/skills/skill-creator/LICENSE.txt`, and each changed file carries its change notice.
