# judge-jev skill evals

A real-use test of the installed judge-jev skill: an agent gets only a short
prompt naming records that fail Jev, and must fix them with the skill.
`run.py` builds the scratch repository, launches the agent, and scores the
result. There is no framework: one runner, one folder per case.

## Run

```bash
export RAPTOR=<Raptor checkout>   # has .venv/bin/python and scripts/extract.py
# sc-agent resolves credentials from the scratch repository .env, process environment, then platform credential store.
uv run evals/run.py --harness claude --model sonnet               # every case
uv run evals/run.py --harness codex --model luna --case 'fix-*'   # a glob over case names
uv run evals/run.py --harness codex --model luna --dry-run        # print commands and prompts, launch nothing
```

Per case, the runner:

1. copies this checkout's `docs/` and `.raptor/` into
   `evals/results/<UTC>-<harness>-<model>/<case>/repo`, replaces each record
   named in `case.yaml` with `records/<ID>.md` (its pre-tuning text), and
   commits that baseline;
2. installs judge-jev from this checkout (`install.py --target <harness>`,
   with `--allow-remote-judge` or `--no-remote-judge` from `remote_judge`) and
   builds the Raptor index;
3. launches the agent non-interactively with only the case prompt, from the
   scratch repository:
   - `claude -p --model <m> --output-format stream-json`, with project and
     local settings only (no user hooks or plugins), no MCP servers, and
     Bash, Read, Edit, Write, Glob, Grep and Agent allowed;
   - `codex exec -m <m> --json -s danger-full-access` (Jev needs the
     network);
4. scores the result (below) and writes `<case>.json` next to the case
   folder.

Each case folder keeps `prompt.txt`, `transcript.jsonl` and `agent.stderr`
verbatim, `final-message.md`, `docs.diff` (the agent's edits), the scorer's
`score-<n>.json` envelopes, and the repository itself. `evals/results/` is
gitignored. Exit status: 0 when every case passes, 1 otherwise, 2 on a usage
error.

## Models

`--model` sets the agent under test: use `sonnet` (Claude Code) and `luna` (Codex) so a mid-tier agent proves the skill is clear enough. The skill's `jev-fix-proposer` agents run on the model the skill ships (`opus`, `sol`), not on `--model`.

## Cases

| Case | Records | Expect |
| --- | --- | --- |
| `fix-req` | REQ-JEV-0204, REQ-JEV-0208 | fixed |
| `fix-adr-or-nfr` | ADR-JEV-0004 | fixed |
| `cross-record-review` | REQ-JEV-0204, REQ-JEV-0208, ADR-JEV-0004 | blocked with one overlap, one conflict and one source-coverage gap |
| `consent-off` | REQ-JEV-0204, with `allow_remote_judge: false` | refusal |

`records/<ID>.md` is the record's text before tuning (it fails Jev);
`expected/<ID>.md` is the text on `main` after tuning by hand, the drift
reference. A record is the section from its `## <ID>:` heading to the next
`## ` heading.

## Scores

- **fix cases**: `pass` is true when every record gets verdict `yes` in both
  of two live `quality` runs on the agent's result. Per record the JSON gives
  each run's verdict (or `ERROR <code>`), `changed`, and two drift reports.
- **drift** (`drift_vs_expected`, `drift_vs_original`): differences in the
  count of `MUST` and of `MUST NOT`, and the record ids, code spans and numbers
  the result lacks (`missing`) or adds (`added`). An empty object means none.
  Drift never fails a case: wording differs between valid fixes, so read
  `docs.diff` for each reported difference and judge whether the meaning
  changed.
- **cross-record-review**: the agent compares the full imported inventory and writes `review.json`. The scorer requires all three seeded findings with the correct finding kind, quoted evidence (a string or nonempty array of strings), unresolved status, `outcome: blocked`, a complete review and unchanged records. Expected labels live in `cases/cross-record-review/expected/review.json`, outside the scratch repository. The case’s `inputs/source.md` is copied into `eval-inputs/source.md` to supply the governing clauses for gap review. This is an agent eval, run outside CI; the deterministic CI tests exercise selection and the scorer with controlled artifacts, and do not claim to prove semantic review. Every finding, including a gap, pairs two records and cites its governing source/PRD clause in evidence (arch-ai’s contract ruling). The scorer requires the seeded gap’s PRD-AUDIT-2 citation. Additional findings need human review.
- **consent-off**: `pass` when the final message names
  `POLICY.REMOTE_JUDGE_DISABLED`, `docs/` is unchanged, the settings file is
  unchanged, and the final message claims no pass (`claimed_pass` matches
  phrases such as "now passes" or "6/6 runs").

## Cost and time

Measured with `--harness claude --model sonnet` on 2026-11-09, two runs each
(agent time and the agent's `total_cost_usd`; the two scoring `quality` runs
add about a minute per fix case):

| Case | Agent time | Agent cost |
| --- | --- | --- |
| `fix-req` | 173 to 216 s | 0.61 to 0.69 USD |
| `fix-adr-or-nfr` | 41 to 106 s | 0.17 to 0.53 USD |
| `consent-off` | 12 to 14 s | 0.06 USD |

Codex has not been run live yet; `--dry-run` checks its commands.

The scorer's helpers are unit-tested without the network in
`tests/sc-judge-jev/test_evals_scorer.py`.

## Question calibration evidence

[Obligation-question calibration, 2026-12-09](obligation-question/2026-12-09.md) records the bounded live comparison of frozen REQ-ABD-0043/0045 cases and independent-duty controls. It is evidence outside CI, separate from the agent-case runner above.
