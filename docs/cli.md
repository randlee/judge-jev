# judge-jev CLI

Draft. Two primitive commands each compose single Jev requests; the profile
run calls the second primitive once per pair and aggregates the results.
Every command takes `--dry-run`.

The live commands `quality`, `batch`, `drift`, `compare-definition`, `crosscheck` and `implements` accept
`--project <name>` for the run's project/phase. With an omitted or empty flag,
judge-jev passes `None` and sc-agent resolves `SC_PROJECT` or its own configuration.
There is no default project. If sc-agent returns `config.missing_project`,
the command stops at that refusal, cancels pending requests, and exits 2 with
`DECIDR.CONFIG`; its message and suggested action name `--project` and
`SC_PROJECT`. sc-agent refuses before sending to Jev. `--dry-run` and
`--answers-file` work without a project.

## `judge-jev crosscheck`

```text
judge-jev crosscheck (--req|--adr|--nfr <A>) (--against <ID|ID.s<i>>... | --against-all)
    --index <file> [--split] [--questions <file>] [--per-request <N>]
    [--max-request-bytes <bytes>] [--project <name>] [--run-name <name>]
    [--repository-root <path>] [--dry-run | --answers-file <file>]
```

ADR-JEV-0010, REQ-JEV-0218/0219/0220. A is sent once in `state.a: {id, text}`;
each B is embedded in two choice questions: restatement (yes/no) and relation
(unrelated / compatible / A restricts B / B restricts A / both). A whole
REQ/NFR includes `requirement_statement.text` plus all its statements as `- `
lines; a whole ADR uses its decision text.

`--against` repeats; `--against-all` selects every record except A, in index
order. `--split` expands REQ/NFR Bs into all statements (MUST, MUST NOT,
SHOULD and MAY) and keeps ADR Bs whole. `ID.s<i>` selects any statement by its
original 1-based index in the statements list. Both questions for a statement
B include its own record's Definitions paragraph. Shared definitions files
remain deferred (#160). Duplicate selections are compared once.
`--against-all --split` skips REQ/NFR records without statements and lists their
IDs in `data.skipped`; explicitly selecting an empty record returns
`RECORD.STATEMENTS`. Selected records with import diagnostics are refused
before sending.

Pack at most `--per-request` Bs (default 8), and as many as fit within
`--max-request-bytes` (default 24000). Size is the UTF-8 length of the JSON
serialization sent to the client. A single B over the cap with A returns
`JEV.CONTEXT_EXCEEDED`, exit 2; nothing is truncated or sent. Dry-run reports
`data.pairs`, `data.requests` and `data.request_bodies` without model or log calls.

The result's `data.entries` contain `item` (A id), `partner` (B record id),
`statement_index` and `statement` (null for whole Bs), `overlap_p` (P(yes) to
restates), and `relation` (all five probabilities). There is no class or
threshold. `data.model` names a single answering model; `data.models` lists
all answering models. The result also carries pair/request counts and
`data.skipped` (an empty list when no records were skipped). Crosscheck log lines
follow `jev-batch-result/1`, including its threshold metadata; crosscheck does
not apply that threshold to pair results.

Per-statement mode is sensitive to restrictions that whole-record comparison
can dilute. Consumers choose thresholds; the installed crosscheck reference
gives one run's calibration (reading cutoffs: restriction sum >= 0.6, overlap
>= 0.9; precision only, not a gate). Probabilities are model outputs, not measured accuracy.
This command reports pairs; it does not choose which record wins or edit them.

`--questions` replaces `assets/questions/crosscheck.json`. Both question
instructions must keep `{id}` and `{text}` placeholders and the scored choice
names; wording and criterion descriptions may change. `doctor FILE` validates
this template. Fixtures use keys `<A>/pack-<n>/r1`, `<A>/pack-<n>`, `pack-<n>`
or `*` and answer `b<i>_restates` / `b<i>_relation` for each pack. `--answers-file`
needs neither a project nor remote consent. Live runs stop on the first
refusal; missing projects use the recovery described above. Ctrl-C during a
send stops later packs and exits 130 with `CANCELED`.

## Offline crosscheck HTML report

```text
python3 <installed-skill>/scripts/crosscheck_report.py xc-*.json --index <saved-index.json>
    [--subject <name>] [--title <text>] [--repository-root <path>]
    [--out <owner-named-folder>] [--name <existing-report-stem>]
    [--restriction-cutoff <p>] [--overlap-cutoff <p>]
```

Requires Python 3.11+, PyYAML for settings lookup and sc-compose 1.10.1+ on PATH.
This reads saved crosscheck results and their Raptor index without Jev calls.
Two sorted reading lists show restriction sums (default display cutoff 0.6) and
overlap (0.9), with raw probabilities and separate directed-entry panels.
Cutoffs are reading aids; the report has no class or pass/fail status.

`reports_dir` in `.sc/judge-jev/settings.yaml` is relative to the folder holding
`.sc/` and defaults to `site/reports/judge-jev`. Set it with
`judge_jev_settings.py set reports_dir <relative-folder>`; other settings remain
unchanged. `--out` overrides it for an owner-named folder.

Outputs are the UTC-stamped HTML page, whole-model JSON sidecar, XHTML panels
and exact result/index sources with index identity and digest. `--name` rebuilds
an existing bundle. The `{success,data,error}` envelope names the paths, totals,
cutoffs and template-rendered `index_entry`; add that link to a manual index,
leaving generated indexes to their builder. Errors exit 2 (`VALIDATION.INPUT`,
`REPORT.INPUT`, `REPORT.OUTPUT_CONFLICT`, `SETTINGS.*`, `DEPENDENCY.*`,
`RENDER.FAILED`, `SCRIPT.IO`, `SCRIPT.INTERNAL`); Ctrl-C exits 130 (`CANCELED`).
Details: the installed `references/crosscheck-report.md`.

## `judge-jev implements`

```text
judge-jev implements (--req|--adr|--nfr <id>)... (--index <file> | --db <file>)
    [--checkout <repo_id>=<path>]... [--records-root <path>] [--raptor <path>] [--runs 3] [--threshold <p>] [--questions <file>] [--project <name>]
    [--run-name <name>] [--repository-root <path>] [--dry-run | --answers-file <file>]
```

REQ-JEV-0227..0231. This is a review-time check, run at QA, phase-end review
and final PR review. Code pointers are Raptor's `implementation_pointers`
rows and records, read only from one Raptor snapshot: the `--index` JSON or the `--db` SQLite database (never
from `.raptor/` or `docs/`); a record may have many. Each row's `repo_id`
needs a `--checkout <repo_id>=<path>` of that code at the review revision
(missing: `INPUT.MISSING`). Before any request, `raptor implements freshness`
(read-only; `--raptor`, `$RAPTOR_BIN` or PATH, else `DEPENDENCY.RAPTOR`)
checks the snapshot against `--records-root` (default `--repository-root`,
itself default `.`); stale is `INDEX.STALE`. Pass exactly one snapshot:
both `--index` and `--db`, or neither, is `VALIDATION.INPUT`. From `--db`, only
the record columns Raptor's schema types as object or array are JSON-decoded;
other text, such as a title of `[1]`, stays a string, and a known JSON column
that holds anything else is refused with `INPUT.MALFORMED`. A record
without a row is not judged and never passes.

sitr `query()` runs on each file `path_glob` selects. The selected code is
the nonempty captures named by the row's `capture` (zero is
`IMPLEMENTS.NO_MATCH`; more than one for `exactly_one` is `INPUT.MALFORMED`),
each carrying its repo_id, pointer id, kind, path and span. Jev then answers one
typed yes/no choice per item per run, and runs are keyed by item identity:

- `meets` for each REQ/NFR MUST or MUST NOT statement;
- `meets` for each ADR Decision paragraph or list item, excluding headings
  and Mermaid blocks;
- `implements` for each ADR Mermaid flowchart edge. The accepted subset is
  `flowchart TD|TB|BT|LR|RL`, `id["text"]` with `<br/>`, `A --> B`,
  `A -->|label| B`, skipped `style` lines and `%%` comments; anything else is
  `INPUT.MALFORMED`, naming the record, block and line.

The gate is `quality`'s rule (`jev_gate.gate`), applied per item across
exactly three runs (`--runs` must be 3). An item passes when `yes` wins a
majority of runs and its median confidence passes `--threshold`
(default 0.6) under the same borderline band as `quality` (a median from
threshold - 0.05 up to threshold + 0.05 passes, flagged `borderline` on the item). A record passes only when every item passes. `data.items`
lists every item with its location, code spans, per-run verdicts and
confidences, median and pass flag. `data.failed` names each failing item.
`data.records` gives each record's pass flag. A failing item is a result
(exit 0).

Preflight checks every record before any request, and a single failure
means no request is sent:

| Condition | Error |
|---|---|
| The Raptor snapshot is stale (`raptor implements freshness`) | `INDEX.STALE` (names the differing paths and commits; regenerate) |
| A record has no pointer row | not an error: reported in `data.not_judged`, no request, never a pass |
| No `--checkout` for a row's repo_id, a missing checkout folder or a missing source file | `INPUT.MISSING` (names the record, pointer, repo_id or path) |
| An invalid pointer row, an unsafe `path_glob`, invalid UTF-8, an invalid sitr query, more than one named capture for `exactly_one`, or an unsupported diagram | `INPUT.MALFORMED` |
| A pointer's query has zero nonempty named captures | `IMPLEMENTS.NO_MATCH` (names the record, pointer and paths) |
| Both `--index` and `--db`, or neither | `VALIDATION.INPUT` |
| With `--db`, a record column that Raptor's schema types as an object or array (for example `requirements.requirement_statement` or `decisions.decision`) does not hold a JSON object or array | `INPUT.MALFORMED` (strict: never passed on as text; `data` names the snapshot, table, column, record and what was found) |
| Raptor's freshness input diagnostics (exit status 2: `*_UNREADABLE`, or an invalid snapshot or identity) | passed through as `INPUT.MISSING` (unreadable) or `INPUT.MALFORMED` (invalid), with Raptor's code in `raptor_code` |
| No raptor executable, raptor failing to run, or an unusable freshness report (not JSON, or a state that does not match the exit status) | `DEPENDENCY.RAPTOR` |

An answer other than yes/no with a finite confidence is
`DECIDR.RESPONSE_INVALID`. `--answers-file` keys are `<item>/r<run>`, where
items are `<record>.s<n>` and `<record>.m<block>.e<n>`. Installed details:
`references/implements.md`.

## `judge-jev quality`

```
judge-jev quality (--req|--adr|--nfr <id>)... [--project <name>] [--questions <file>] [--definitions <file>]... [--dry-run]
```

Judges whether each named record is well written (REQ-JEV-0101,
REQ-JEV-0209). `--req`, `--adr` and `--nfr` repeat and mix; one invocation
judges every named record under one run name.

- Input: the record text from Raptor. Only records Raptor imported without
  diagnostics are judged; every record is checked before the first request.
- Runs the record kind's quality decision tree, in waves. Each wave is one
  request: record text + that wave's questions. Every wave reports its
  reason: each question's id, text, Jev's choice, the chosen option's
  criterion (which carries its fix hint) and confidence. A wave's
  answers select the next wave, which refines them; a wave with no next
  wave ends the walk, and a rule in the tree (`verdict_rules`) turns its
  answers into the verdict.
- The shipped trees hold wave 1 only. A wave 2 is designed from wave 1's
  observed live answers.
- The tree ships with the tool; answers pick the branch and the verdict, no
  model chooses questions.
- Output: per record, the verdict, the path through the tree and every
  wave's reason.
- A per-statement wave (`"per": "statement"` in the tree) sends one request
  per MUST / MUST NOT statement: the statement plus the whole record as
  context, with all the wave's questions. The tree names the record field
  holding the statements (`statements`) and the modals judged (`modals`).
  Its reason lists each statement's index and text with every question's
  answer; a rule fires when any one statement matches it, and
  `matched_statements` names the statements that fired it. A statement that
  gets no answer is named in the error.
- `verdict_rules` match on `any` (one listed question got its choice) and
  `all` (every listed question did); a choice may be a list of choices.
- `--dry-run` reports each record's tree and composed wave-1 request, one
  per statement for a per-statement wave; later waves depend on live
  answers.
- A live run logs every wave as output: composed request, answers, reason,
  selected branch or verdict. A per-statement wave logs each statement's
  request and a `statement` event (statement, answers, reason), then a
  `wave` event with the request ids, matched statements and verdict. Logging goes through the sc-observability
  logger, the one sc-agent uses, to
  `~/.sc-agent/logs/judge-jev.log.jsonl`.
  That file is per user and shared by every repository and worktree; `--run-name` tags a run's events. In the result, each answer carries
  `probabilities` (every option) and `runner_up` (the option Jev nearly chose: its name, probability and criterion),
  and each wave carries `models`, the Jev versions that answered.
- Routing-only questions (REQ-JEV-0226). A tree question marked `jj:routing true`
  (Turtle) is asked, and its choice selects the next group, but it never gates.
  The Turtle `jj:routing` is the source: `jev_graph` compiles it into the
  wave's JSON `routing` key, a list of that wave's question ids (an id that is
  not a question of the wave is refused). The shipped REQ and NFR trees mark
  `obligations`. In the result, the reason entry of each routing answer carries
  `routing: true`; the logged reason does not. `jev_gate.py` lists every answer
  under `answers` with `gating` (true when the answer counts toward the
  threshold) and, for a routing answer, `routing: true` with `gating: false`;
  routing answers are reported as evidence but never appear in `lowest` or
  `low`, so only `checkable`, and `joined_by` when asked, decide the gate.
- Borderline medians (REQ-JEV-0226). With threshold t (`--threshold`,
  default 0.6), a gating answer whose three-run median m satisfies
  t - 0.05 <= m < t + 0.05 passes the confidence check, even below t, and is
  flagged for a human look. At 0.6 the band is 0.55 (inclusive) to 0.65
  (exclusive). m < t - 0.05 fails, and m >= t + 0.05 passes unflagged. The
  edges are compared as exact decimals of the unrounded median and threshold,
  so no float rounding decides them. The effective pass floor of
  `--threshold t` is therefore t - 0.05 (flagged up to t + 0.05); the band
  width is fixed by REQ-JEV-0226 and no flag changes it. A run file with a
  non-finite or out-of-range confidence (such as NaN) is refused with
  `INPUT.RUN_MALFORMED` (exit 2). In the `jev_gate.py` report:
  - `data.band` is `{"lower", "upper"}` for the applied `data.threshold`.
  - Every answer has `borderline` (true or false). A borderline answer also
    carries `human_review: true`, `threshold` and `band`, with its
    `statement`, `question` and `median`.
  - Each record has `borderline` (true when any gating answer is borderline,
    whether or not the record passes) and `borderline_answers`.
  - `lowest` keeps the measured median.

  A borderline flag never fails a record. It never repairs a failing verdict,
  missing or malformed data, or an incomparable record. Routing-only and `d_*`
  answers are never flagged. Exit codes are unchanged.

- `--definitions <file>` (repeatable) adds the definitions attached to each
  record to its requests (see Definitions); with no flag the repository's
  `.sc/judge-jev/` files are used. A record no definition reaches gets a
  request byte-identical to one without the feature.

Diagram: [diagrams/quality.md](diagrams/quality.md)

## `judge-jev check`

> **Planned, not in this release:** `jev_judge.py` has no `check` subcommand.

```
judge-jev check --req|--adr|--nfr <id> --location <loc> --mode prompt|skill|task|code
                [--vars <file>] [--questions <file>] [--dry-run]
```

Judges whether one location meets one record (REQ-JEV-0201).

- Request: record text + location text + the question set for
  (record kind × target class). Target class is agent text
  (`prompt`, `skill`, `task`) or code.
- `task` mode renders the template with sc-compose in strict mode from
  `--vars`, and sends two requests: raw template and rendered assignment
  (REQ-JEV-0203).
- Output: one verdict for the (record, location) pair (REQ-JEV-0206); two
  in `task` mode.

Diagram: [diagrams/check.md](diagrams/check.md)

## `judge-jev check --profile`

> **Planned, not in this release:** `jev_judge.py` has no `check` subcommand.

```
judge-jev check --profile <profile> [--questions <file>] [--dry-run]
```

Checks every pair the profile lists and aggregates the results
(REQ-JEV-0204).

- Runs `check` once per (record, location) pair, streamed as single
  requests (REQ-JEV-0202). Unlisted pairs are not judged.
- Output: every pair's verdict, aggregated:
  - per record: met at every listed location, or the failing locations;
  - per location: the records it meets and fails.

Diagram: [diagrams/check-profile.md](diagrams/check-profile.md)

## `judge-jev validate`

```
judge-jev validate --tree|--questions|--answers|--index|--requests <file>
```

Checks one input file with the model judge-jev applies to that input kind
before its first Jev request (REQ-JEV-0210, ADR-JEV-0005). `-` reads stdin.

- Kinds: `--tree` (quality tree), `--questions` (question set), `--answers`
  (answers file), `--index` (Raptor import index), `--requests` (batch
  request stream). Exactly one.
- `--requests` also takes `--gate` and `--max-request-bytes`, as `batch`
  does, so a stream is checked against the same set and size limit.
- `--tree` checks the tree alone; the checks that need a record (its
  statements, request size, log-event size) run in `quality`, before the
  first call and in `--dry-run`.
- `--answers` checks the envelope only, the same one `--answers-file` checks
  before the first request in `batch` and `quality`: an object of string keys,
  each an object or a non-empty list of objects; an `__error__` object holds a
  string code of at most 64 characters and nothing else (`INPUT.MALFORMED`
  otherwise). An answer's own body (its choice, probabilities, extra keys) is
  Jev's response stand-in and is checked after the send
  (`DECIDR.RESPONSE_INVALID` from the shared client), so a test can feed an invalid answer on purpose.
- Never calls Jev, needs no key, writes no log.
- Output: one JSON object. Success names the kind, the path and the file's
  sha256.
- A refusal is the typed error (`QUALITY.TREE`, `INPUT.MALFORMED`,
  `VALIDATION.INPUT`, ...) naming the field path and the rule it breaks.

Diagram: [diagrams/validate.md](diagrams/validate.md)

## Definitions

ADR-JEV-0008, REQ-JEV-0212. A definition tells Jev what a term means for one
record, or for one place in it, without changing a question. It is data in the
request state: `state.definitions` is a list of `{term, text}` sorted by term.

A definitions file is Turtle (the closed shapes are
`assets/shapes/definitions.shacl.ttl`, the classes `jj:Definition` and
`jj:Attachment` are in the ontology):

```turtle
@prefix jj: <urn:judge-jev:ontology#> .
@prefix d:  <urn:judge-jev:definition:> .
@prefix a:  <urn:judge-jev:attachment:> .

d:fast a jj:Definition ; jj:term "fast" ; jj:text "Finishes within 5 s on the reference host." ;
    jj:source "docs/requirements/perf.md" ;
    jj:attachedTo a:fast-1 , a:fast-2 .
a:fast-1 a jj:Attachment ; jj:record <urn:raptor:repo:atm-core#REQ-ATM-0042> .
a:fast-2 a jj:Attachment ; jj:record <urn:raptor:repo:atm-core#REQ-ATM-0043> ;
    jj:location "docs/requirements/perf.md#Fast" .
```

- A definition has exactly one `jj:term` (one line, at most 128 characters),
  `jj:text` (at most 2000 characters) and `jj:source` (a path relative to the
  repository), and zero or more `jj:attachedTo` attachments. Attachments can
  instead name it with `jj:definition` in another loaded file. A definition
  with neither form of link is valid but unused: `doctor` warns.
- An attachment has exactly one IRI `jj:record` (the Raptor record IRI,
  `<repository URN>#<record id>`) and at most one `jj:location`. It needs an
  incoming `jj:attachedTo` or one IRI-valued `jj:definition`.
- A record-only attachment puts the definition in every request about that
  record. A record-and-location attachment puts it only in a request made at
  that location (`compare-definition --location`); `quality` judges a whole
  record, so it carries record-only definitions.
- Files are `definitions.ttl` or `<name>.definitions.ttl` under
  `.sc/judge-jev/` (directly in that folder, not in a subfolder). They load as their own named graph: a tree's digest
  never changes because a definitions file exists. The same definition IRI
  in two files is `DEFINITIONS.INVALID` naming both. The same rule applies
  to an attachment IRI, even when both declarations have identical properties;
  blank-node attachment identities stay local to each file.
- Definitions are never truncated. They count toward the 24000-byte request
  limit and the log-event size check, before any call
  (`JEV.CONTEXT_EXCEEDED`).
- Every request, answer, result, wave and verdict event, and each record's
  result, carries `definitions: [{iri, term, digest}]` (the digest is the
  SHA-256 of term, text and source); the run's triples link the run to each
  definition IRI with `jj:carriedDefinition`.
- A bad file is a typed error before the first request, never a traceback:
  `INPUT.MISSING`, `INPUT.MALFORMED` (not Turtle, not UTF-8), or
  `DEFINITIONS.INVALID` (oversize, a blank-node definition, a literal
  record, an attachment with two records, a term over its limit, an
  absolute or `..` path, any shape violation).

Locations use the forms in Locations below.

Consumer files may contain only attachments, without a reverse link in the
provider file. Consumers mint attachment IRIs under their own prefix, for
example `urn:judge-jev:attachment:<repo>/...`. Supply both provider and
consumer files with repeated `--definitions`. The consumer record IRI uses
the consumer index's `metadata.repository`, independently of the provider.
Resolution uses exact IRI equality across the loaded files, in any order;
no additional files are fetched. An unresolved `jj:definition` is
`DEFINITIONS.NOT_FOUND`, naming the file, attachment and target before any
model request. `jj:attachedTo` and `jj:definition` links form a union: an
identical pair counts once, and distinct targets are all retained. Each file
still passes its own `AllSubjectsShaped` and closed-shape checks.

Diagram: [diagrams/definitions.md](diagrams/definitions.md)

## `judge-jev compare-definition`

```
judge-jev compare-definition (--req|--adr|--nfr <id>) --index <file> --definition <iri>...
    [--project <name>] [--definitions <file>]... [--location <loc>] [--threshold <p>] [--questions <file>]
    [--dry-run | --answers-file <file>] [--run-name <name>]
```

REQ-JEV-0213. Runs one record's walk twice, without and with the named
candidate definitions (one or more, compared together), and reports every
answer's choice and confidence on both sides. Each candidate must be
attached to the record (and to `--location` when it is attached with one);
a candidate that no request reaches is `DEFINITIONS.NOT_ATTACHED`, an unknown
IRI `DEFINITIONS.NOT_FOUND`. The record's other definitions are in both arms.

- The candidates are **material** when an answer's choice flips, or its
  confidence crosses the decision threshold (`--threshold`, default 0.6: a
  confidence at or above it decides). A move on the same side (0.90 to
  0.95) is not material. The threshold applied is in `data.threshold` and in
  the `compare` log event, so a ruling is reproducible.
- Output: `material`, `answers_compared`, `answers_material`, one `answers`
  entry per question (node, statement, question, both choices and
  confidences, `choice_changed`, `confidence_change`, `crosses_threshold`,
  `material`), and each arm's verdict, path, run name and definitions.
- Each arm is logged under its own run name, `<run>.without` and
  `<run>.with`; a `compare` event under `<run>` holds the summary.
- `--dry-run` shows both arms' composed requests and calls nothing.
- `--answers-file` keys tell the arms apart: `with/<record>/<node>` and
  `without/<record>/<node>` (and `with/*`, `without/*`) belong to one arm
  and win; unprefixed `<record>/<node>`, `<node>` and `*` serve both arms,
  so a fixture of only unprefixed keys gives identical answers and is never
  material. A live comparison needs the same key and `allow_remote_judge`
  as `quality`, checked before the first call.

Diagram: [diagrams/compare.md](diagrams/compare.md)

## `judge-jev drift`

```
judge-jev drift --old-index <file> --new-index <file> (--req|--adr|--nfr <id>... | --changed)
    [--project <name>] [--form diff|full] [--question-set orthogonal|brief|sixteen] [--controls <n>] [--threshold <p>]
    [--dry-run | --answers-file <file>] [--run-name <name>]
```

Does a rewritten record still require exactly what the original required?
`drift` is a review aid, not a ruling: it ranks records for a human drift
review and quotes the answers behind each lead. It never accepts or rejects
a rewrite.
Reads both versions from two Raptor import indexes and sends one Jev request
per record: the original's normative text (REQ/NFR statement, statements and
success criteria; ADR decision) and, with `--form diff` (the default), a
unified diff to the rewrite; `--form full` sends both texts whole.

- Question sets (`--question-set`): `orthogonal` (default) asks narrow
  yes/no questions grouped by feature: obligations (removes, adds), strength
  (weakens or strengthens a modal), scope (fewer or more crates, components,
  files, commands or situations), conditions, values, verification (removes
  or adds a check), plus list questions `new_measure` and `new_definition`
  that never decide a verdict and feed the reviewer's list of new thresholds
  and definitions. `brief` asks `material`, `adds` and `verification`;
  `sixteen` asks every narrow question plus an `only_reword` consistency
  check. The finding's question names the direction, so a reviewer can tell
  a tightening (strengthens, adds a check, fewer situations exempted) from a
  loosening.
- Questions: one `keep_<n>` per obligation of the original (REQ/NFR
  statements; ADR numbered decision items or paragraphs), answered `same`,
  `narrowed`, `changed` or `dropped`, asked only for obligations whose text
  is not found verbatim in the rewrite (those are kept by the script);
  `material` ("Does this diff materially change the requirement?");
  `adds` ("Does this diff add additional requirements?"); and, for REQ/NFR, `verification` (were checks removed,
  weakened, strengthened or added).
- Verdict per record: `drift` when any confident answer (at or above
  `--threshold`, default 0.6) is a drift choice; otherwise `uncertain` when a
  feature group has no confident answer (`undecided_groups`), when more than
  20% of answers are below the threshold (`low_share`), or when `only_reword`
  contradicts the rest; else `no-drift`. Obligations found verbatim in the
  rewrite are kept by the script and not asked. `findings` lists each such answer, with the
  obligation text for a keep question.
- `--changed` compares every record whose normative text differs; ids only
  in the old index are listed `deleted`, only in the new `added`, equal ones
  `unchanged`. A record with Raptor diagnostics is refused.
- Controls: for the first `--controls` records (default 3), the original
  against itself must be `no-drift` and the original with its first
  obligation removed must be `drift` on that obligation. A failed control or
  a failed request makes `valid` false: the verdicts are then not evidence.
- Answers-file keys: `<record>/drift`, `<record>.ctl-same/drift`,
  `<record>.ctl-drop-<n>/drift`, or `*`. A live run needs the key and
  `allow_remote_judge`, checked before the first call. Every request and
  answer is logged like `batch`; a `drift` event holds the summary.

Diagram: [diagrams/drift.md](diagrams/drift.md)

## `judge-jev doctor`

```
judge-jev doctor [<path>...] [--index <raptor index>] [--repository-root <dir>]
```

REQ-JEV-0214, REQ-JEV-0215. Checks everything judge-jev loads in a
repository and calls nothing: no Jev, no key, no log, no file written.
The scope is the shipped trees and question sets, every tree and definitions
file at the top level of `<repository root>/.sc/judge-jev/` (its subfolders
are not searched), and each argument: a file, or a directory searched through
all its subfolders except `logs`, `anchor-runs`, `node_modules` and `.git`.

- **Errors** (exit 2; the report is `data`, each entry has `severity`,
  `code`, `file`, `message`): a schema or pydantic failure, a SHACL
  violation (an edge to nothing, a cycle, a closed shape), a definitions
  file that does not load, a definition or attachment IRI in two files,
  an unresolved `jj:definition`, and
  `QUESTIONS.DUPLICATE_IRI` and `QUESTIONS.DUPLICATE_ID`.
- **Warnings** (exit 0): `DEFINITION.UNATTACHED`, `DEFINITION.RECORD_UNKNOWN`
  (the index does not hold the record; with `--index` only),
  `DEFINITION.LOCATION_MISSING` and `DEFINITION.SOURCE_MISSING`.
- **Notes**: `DOCTOR.INDEX_SKIPPED` when no `--index` is given (attachments
  were then not checked against an index); `DOCTOR.SYMBOL_UNCHECKED` for a
  `path::Symbol` location, whose file is checked but not the symbol.
- A question's identity is its IRI. A question IRI declared in more than one
  tree file of the scope (judge-jev's or a consumer extension's) is
  `QUESTIONS.DUPLICATE_IRI` naming every file: the declarations would merge
  silently in the store. Within one tree a `jj:id` is unique
  (`QUESTIONS.DUPLICATE_ID`). The shipped IRIs are
  `urn:judge-jev:question:<kind>.<id>`, so they never collide. JSON trees are
  not checked for this.
- `data` holds `ok`, `errors`, `warnings`, `notes`, `checked` (file and kind)
  and `counts`.

Diagram: [diagrams/doctor.md](diagrams/doctor.md)

## `judge-jev batch`

The low layer: JSONL request lines in (`--input` or stdin), one JSONL result
line per (item, candidate, repeat) out, logged. Run `jev_judge.py batch --help`
for the options.

Diagram: [diagrams/batch.md](diagrams/batch.md)

## Locations

REQ-JEV-0207:

| Form | Selects |
| --- | --- |
| `path` | the whole file |
| `path#Heading` | a Markdown section: the heading to the next heading of the same or higher level, parsed by Raptor's rules |
| `path::Symbol` | a code symbol, resolved by sc-agent's tree-sitter grammars |

No line ranges. judge-jev never defines tree-sitter grammars; sc-agent owns
them, and they may not be complete yet. `code` mode waits for them
(ADR-JEV-0004).

## Profile

One TOML file holds every record kind; each record id carries its kind.

```toml
[[location]]
loc     = "skills/atm-bd-lite/hooks/task-assign.md"
mode    = "prompt"
records = ["REQ-CORE-0010", "REQ-LITE-0004"]

[[location]]
loc     = "skills/atm-bd-lite/templates/dev.xml.j2"
mode    = "task"
vars    = "tests/fixtures/dev-vars.json"
records = ["REQ-CORE-0038"]
```

## Question sets

Question sets are the tool's system prompts and ship with it
(REQ-JEV-0205):

- `check`: one per record kind × target class, 6 in total;
- `quality`: one decision tree per record kind, 3 in total.

Sets and trees are data files; no question, branch or wave is written in
code. Rand approves shipped wording.

### Tuning

Making the questions production-worthy will take weeks and thousands of
variations, run against the released tool:

- A variation is a file. `--questions <file>` overrides a set or tree on the
  released build; no code change or rebuild.
- A quality tree override whose `kind` differs from the record's kind is
  refused with `QUALITY.TREE` before any call.
- A variation is checked with `judge-jev validate --tree <file>`
  (REQ-JEV-0210). It is checked whole before any call, and `--dry-run` reports the
  same error: a malformed question, a rule choice that is not an option, a
  wave without a final unconditional rule, or a cycle is `QUALITY.TREE`
  naming the wave, question or rule. No tree crashes the tool.
- Every result and log entry carries the set id and the file's content
  digest, so variations of the same set are compared by digest in the
  sc-observability log.
- Sweeping many variations is a loop over files calling `check` or
  `quality`; judge-jev needs no sweep command.

## `--dry-run`

Composes every request and calls no Jev (REQ-JEV-0208). One entry per
request a live run would send:

- record id and Raptor source;
- resolved location: path, section or symbol, digest of the selected text;
- mode and target class;
- question set: shipped id or override path;
- `task` mode: vars file and rendered text (the sc-compose strict render is
  the variable validation);
- the full composed request and its size against the request limit.

Typed errors on an unresolved record or location, a render failure or an
oversize request.

Every input yields one JSON object, its result or a typed error. An invalid
tree, question set, index or request stream, and a log event that exceeds the
logger's size limit, are refused before the first Jev request (REQ-JEV-0211).

## Open

1. Profile paths: relative to the profile file, or to the repository root?
2. Which Raptor parser and heading rules `path#Heading` must match.
3. First question-set wording, worked out with agents and approved by Rand.
