# Crosscheck: two reading lists from real sc-agent results

Open [report.html](report.html). The adjacent [report.json](report.json) holds
the whole report model, including entries below the display cutoffs. Each
entry is directed; reversing A and B gives a separate panel and its own
probabilities. The cutoffs (restriction 0.6, overlap 0.9) are reading aids,
not a class or a pass/fail gate.

## Where the data came from

The real Jev 1.14.0 run on 2026-11-28 used sc-agent revision
`863d4eb06e7d414d569cec03ffc86f96d46db445`. The original supplied audit at
`~/.config/atm/share/sc-ai/crosscheck/` has 42 records, 6,437 entries and
916 requests. No answers here were invented or rerun.

This example keeps four complete `xc-*.json` files in [inputs/](inputs/):

- `ADR-SAG-0005` and `REQ-SAG-0303`: both directions of a restriction, with
  different probabilities (0.77 and 0.89).
- `ADR-SAG-0019`: restrictions and high-overlap entries.
- `REQ-SAG-0016`: high overlap, including a whole-record ADR as B.

All entries in each chosen file are retained. The full original 42-record
[index snapshot](inputs/index.json) supplies A and whole-B text, so the header
still counts 42 distinct record ids across this subset's entries.
[inputs/source.json](inputs/source.json) records the repository, revision,
selection rationale and SHA-256 digests. The report copies its exact inputs
and index identity into [report/sources/](report/sources/).

## Rebuild offline

Requires Python 3.11+, PyYAML, the sc-decidr and sc-compose Python packages and
the sc-compose CLI 1.7.0+ on PATH. From the repository root, one command rebuilds with the
current installed renderer:

```bash
uv run --python 3.11 --with 'sc-decidr>=0.5.2,<0.6' --with 'sc-compose>=1.7.0,<2' --with pyyaml python site/examples/crosscheck-report/run.py
```

This makes a temporary judge-jev install, renders the saved data with
`crosscheck_report.py`, and writes `report.html`, `report.json` and `report/`
here. The rebuild reuses the Generated time in the committed `report.json`, so
all report artifacts are byte-identical to the committed bundle. It calls no model and needs no credential, project or remote consent.
Add `--output /tmp/crosscheck-example` to write elsewhere. Dependencies must
already be installed or cached for a network-disconnected rebuild.

Commit the HTML, JSON and report folder together when rebuilding the example.
Judge-jev publishes the committed page; the site's generated diagrams index
links it automatically, including at
[the public diagrams index](https://randlee.github.io/judge-jev/diagrams/index.html)
after this change reaches main.
