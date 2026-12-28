# Changelog

## 0.14.4 — 2026-12-28

- Reject separated prerelease suffixes at the sc-decidr floor, keep no-wheel redaction shape intact, and verify migration from a real 0.13.0 database.

## 0.14.3 — 2026-12-27

- Pin live Raptor instructions and examples to 866b1be7787c7d89b2bddfb35e18d481c2ceb17f; the three shipped record templates are unchanged at that revision.

## 0.14.2 — 2026-12-27

- Record that installer dependency errors now use the settings script's shared message.

## 0.14.1 — 2026-12-27

- Send quality and definition-comparison waves with four workers, and batch crosscheck packs and implementation checks while preserving request bodies, ordered results and session references. Up to three requests already in flight may finish after a failure; crosscheck and implements cancel queued work after any failure.
- Read each Raptor index once per command, reuse prepared requests and implementation preflight, and render report entries in one sc-compose CLI process without adding a wheel dependency.

## 0.14.0 — 2026-12-27

- Move result storage to sc-agent's common result tables and adopt its shared judging, JSON and redaction helpers. Existing 0.13.0 installs do not see runs written by this version.
- Require sc-decidr >=0.6.4 for common-table writes; the new run records are not readable by older installs.

## 0.13.3 — 2026-12-27

- Retire the unused Transport/GraphStore adapters, run-triple projection/rebuild modules and their exclusive graph helpers. Keep stored rule ranks, record IRIs and definition/session references unchanged.
- Remove the run vocabulary from the ontology while preserving tree, question and attachment domains; remove the Run triples diagram node. Preserve all shipped tree requests and digests.
- Keep the unknown-repository record-IRI fallback in its existing caller and remove the obsolete module hint from the invalid-record-IRI message.

## 0.13.2 — 2026-12-27

- Share record selection, replay/live dispatch, crosscheck text and relation names, CLI usage parsing, and model/threshold defaults across judge-jev's scripts. Keep `--anchors` accepted.
- Share diagram list/condition helpers, pin example/runtime rule-selection equivalence, and drive batch ordering and auth-cancellation tests with explicit completions instead of clocks. Retain boundary checks where injected or legacy error contracts differ.
- Point the `QUESTIONS.ROLES` and `SCRIPT.INTERNAL` recovery actions to shipped input documentation; retain their error codes, messages and exit codes.
- Correct the command help to state that every subcommand prints JSON to stdout.

## 0.13.1 — 2026-12-27

- Remove unused installer legacy ownership data and migration history; retain current-render matching for unlocked installs.
- Load installer settings rules from the packaged settings script and reject reports paths with `..` segments.
- Bound Git discovery and ignore checks, reject pre-release dependency wheels below the floor, and enforce version bumps for shipped pull-request changes.

## 0.13.0 — 2026-12-26

- Send through one sc-decidr Run per command, with the client rendered at install time from the template inside the installed wheel (sc-decidr >=0.6.3, <0.7). Every command needs the wheel, except for `--help`.
- Store results in three append-only tables of sc-agent's session database (`sessions.sqlite3` in `$SC_AGENT_HOME`) instead of the judge-jev log. `jev_gate.py` and `crosscheck_report.py` take run ids instead of files.
- `quality`, `drift`, `compare-definition`, `crosscheck` and a `batch` without repeats may be answered from sc-agent's reply cache; `quality --no-cache` asks again. A request made more than once in one command is always sent. `jev_gate.py` refuses runs that share an answer (`INPUT.RUN_REPEATED`).
- A missing project stops a live command before its first request.
- `quality`, `drift` and `compare-definition` show progress on stderr when it is a terminal.
- `drift --dry-run` shows the full composed request of each entry, with its model and state (it showed only the batch line the request is made from).
- A run whose stored rows and sessions disagree is refused with `INPUT.RUN_MISMATCH`. When ending a run fails after another error, the first error is reported and the later one is in its `data.causes`.
- Extend the offline test guard to native Run calls and require `SC_AGENT_HOME` and any explicit `config_dir` to point into temporary storage before a Run opens its database or configuration. Tests use explicit loopback endpoints and never fall through to the operator's keychain.
- Remove `--run-name`, `--max-request-bytes`, the request size limit (`JEV.CONTEXT_EXCEEDED`), the committed client and the batch result schema.

## 0.12.18 — 2026-12-26

- Pin the generated Decidr client and runtime launcher to sc-decidr 0.6.0.

## 0.12.16 — 2026-12-25

- Run CI's unit suites through an early offline bootstrap. Reject non-loopback TCP, datagrams and DNS before access, carry the guard into ordinary and isolated Python children, and fail closed when child startup cannot install it. Loopback and Unix sockets remain usable for local fixtures.
- Guard the pinned native sc-agent `send` and `send_batch` entry points as well: require an explicit loopback base URL before native dispatch, including refusal of malformed or ambiguous URLs. Network failures escape broad provider exception handlers so accidental real requests fail the suite.
- Add deterministic enforcement tests, a CI guard-proof step and contributor instructions. Tests cover blocked operations without external probes, native dispatch sentinels, child environments, isolated interpreters and missing bootstrap failures.

## 0.12.15 — 2026-12-25

- Require sc-compose >=1.10.1 without an upper bound, remove legacy 1.9 exception handling, pin the Python wheel and CI CLI to 1.10.1, and verify that 2.0.0 is accepted. The quality-panel renderer reports a clear error for an older wheel or CLI.

## 0.12.14 — 2026-12-21

- Sum crosscheck restriction probabilities with decimal arithmetic so Python's float summation differences cannot leak into embedded report JSON or cutoff decisions. Preserve the saved component probabilities and exact inputs; refresh only the example's derived sums and affected output panels.
- Require the public-example rebuild's rendering dependencies in the CI installer jobs, with an explicit crosscheck report test step. Deterministic regressions cover decimal sums, exact/adjacent cutoff values and missing-dependency behavior.

## 0.12.13 — 2026-12-21

- Support both sc-compose 1.9 and 1.10 rendering APIs in the installer and quality-panel renderer, with deterministic 1.10-shaped tests and the real 1.9 wheel pinned in CI.

`VERSION` is the single source of truth: every version in shipped metadata (plugin and marketplace manifests, `SKILL.md`, each reference, each agent, each registry) and every template's own header `version:` equals it exactly. Every PR raises it by at least a patch and adds its entry here. Integer versions (question sets, trees, `schema_version`) stay `1`. `scripts/check_version_sync.py` and `tests/sc-judge-jev/test_version_ssot.py` check that every declaration agrees (see CONTRIBUTING.md).

## 0.12.12 — 2026-12-09

- Clarify REQ/NFR obligation counting: the required content, source clauses and conditions of one output duty are its parts; independently required actions remain separate duties. Keep the existing choices, routing, verdict rules and confidence gates. Align the JSON, Turtle, diagnostic trees, req-author's quoted question and record-write guidance.
- Record a bounded live before/after calibration on frozen Raptor snapshots of REQ-ABD-0043/0045, including the earlier miscount and two-/three-duty controls. The real two-duty control still counts two, but its median confidence falls from 0.80 to 0.63; this tradeoff remains for review. See `evals/obligation-question/2026-12-09.md` for the full results and limits. Live results are evidence outside CI; CI remains deterministic.

## 0.12.11 — 2026-12-09

- Accept the live Decidr client’s typed `ChoiceAnswer` values in implements checks, with deterministic regression coverage.

## 0.12.10 — 2026-12-09

- Put the record-access and scratch-file rules directly in req-author: take record text for context, judging and review only from Raptor’s fresh import index or SQLite DB; open only the repair target and a supplied template draft directly, solely to copy or edit them; keep every scratch artifact inside the working repository under the author’s workspace, never `/tmp` or another outside path. Deterministic tests render the installed agent for Claude, Codex and Cursor and verify both rules are present.

## 0.12.9 — 2026-12-09

- Replace the absolute two-statement authoring cap with the tiered rule: target one or two (`statement_limit` defaults to 2); admit three or four only after checking each against the requester’s one named concern; block mixed concerns or more than four with a proposed division by concern, without an override. An explicit caller limit of one remains a hard limit of one; the three-or-four-statement exception applies to the default target of two, and other explicit limits remain ceilings up to four. Missing concern data returns a typed blocked reply, and both runtime templates require the requester’s concern. Keep the single-obligation statement rules, req-author routing and cross-record review. Deterministic fixtures cover a written three-statement single-concern source, a divided three-statement mixed source, and a blocked five-statement source.

## 0.12.8 — 2026-12-09

- Consume a caller-rendered template draft without rendering it again. Bound record authoring to one concern and at most two tenets/MUST or MUST NOT statements, including blocked fallbacks. Oversized sources return a proposed division; req-author refuses a statement_limit above two. Acceptance requires a complete cross-record review and resolved conflict, overlap and gap findings, with the review table included in the PR description. Deterministic fixtures cover division and comparison selection; the separate agent eval seeds overlap, conflict and a source-coverage gap.

## 0.12.7 — 2026-12-09

- Route REQ, NFR and ADR writing, revision and quality fixes through req-author after rendering a working draft with sc-compose and Raptor’s template. The fix-strategy/jev-fix-proposer and write-records manual loops are limited to a req-author blocking question. New records route before index building.

## 0.12.6 — 2026-12-03

- Borderline gate (REQ-JEV-0226). `jev_gate` passes a gating median m with t - 0.05 <= m < t + 0.05 (0.55 inclusive to 0.65 exclusive at 0.6), even below t, and flags it for a human look. Below t - 0.05 fails, so `--threshold t` now passes from t - 0.05 (flagged up to t + 0.05); no flag is added and the band width is fixed. A run file with a NaN or out-of-range confidence is refused with `INPUT.RUN_MALFORMED`. The band is decided on exact decimals of the unrounded median and threshold. The report adds `data.band`, a `borderline` flag on every answer (borderline ones also carry `human_review`, `threshold` and `band`), and record-level `borderline` and `borderline_answers`. The flag never fails a record, and never repairs a failing verdict or an incomparable record. Routing and `d_*` answers are never flagged. `implements` uses the same gate (REQ-JEV-0230), so its items pass in the band too and carry `borderline`.
- Tests: `test_borderline_gate.py` uses fixed medians 0.549, 0.55, 0.60, 0.649 and 0.65 at 0.6, the same band at 0.8, and covers a failing verdict, a below-band answer alongside a borderline one, routing and diagnostic answers, and an incomparable record. Old boundary fixtures inside the new band were moved below it.

## 0.12.5 — 2026-12-03

- Routing questions no longer gate (REQ-JEV-0226). A question marked routing-only (Turtle `jj:routing true`, compiled to the wave's `routing: [ids]` in JSON; the SHACL shape allows at most one boolean) is still asked, and its choice still selects the next group, but `jev_gate` leaves it out of the gate. The shipped REQ and NFR trees (and their `diag-*` copies) mark `obligations`, so only `checkable`, and `joined_by` when asked, count toward the 0.6 gate. Each routing answer's result reason entry carries `routing: true`; the gate still lists it under `answers` (with `gating: false` and `routing: true`) as evidence, but leaves it out of `lowest` and `low`. A `routing` id that is not a question of its wave is refused. Question wording is unchanged.
- Tests: `test_routing_not_gated.py` uses fixed fixture answers to run both trees three times through `quality` and the gate. It covers a routing answer at 0.0 and at 0.4 still selecting its group (1 → verdict, 2/3/4+ → `joined_by`) and passing, and a low `checkable` or `joined_by` still failing. It also checks the JSON/Turtle marker parity and the model check.

## 0.12.4 — 2026-12-03

- `implements --db`: record values are JSON-decoded only for the columns Raptor's schema types as object or array (`requirements`: dependencies, implementation_notes, product_applicability, related_documents, requirement_statement, success_criteria, test_strategy; `decisions`: alternatives, consequences, context, decision, impact_analysis, implementation, rationale, related_documents). Other text, such as a title of `[1]`, stays a string. A known column that does not hold a JSON object or array is `INPUT.MALFORMED`. The error names the snapshot, table, column, record and what was found, and its action says to upgrade judge-jev on Raptor schema skew rather than regenerate in a loop (PQA-F003, EXT-002). `docs/cli.md` documents this strict rule (AQA-F002, EXT-003).
- `docs/cli.md`: the `implements` error table now covers raptor failing to run or returning an unusable freshness report (`DEPENDENCY.RAPTOR`), Raptor's input diagnostics passed through as `INPUT.MISSING`/`INPUT.MALFORMED`, and the `VALIDATION.INPUT` refusal for both or neither of `--index`/`--db`. It also gives the `--records-root` default (`--repository-root`) (RQA-F005, RQA-F006).

## 0.12.3 — 2026-12-03

- `implements` reads code pointers only from Raptor (REQ-JEV-0227, REQ-JEV-0230, REQ-JEV-0231): the `implementation_pointers` rows and records of one Raptor snapshot, the `--index` JSON or (new) the SQLite `--db` (pass exactly one); never `.raptor/` or `docs/`. Each row (`path_glob`, `language`, `query`, `capture`, `expect`, `kind`) is resolved in the code checkout given by a repeated `--checkout <repo_id>=<path>` (a missing mapping or path is `INPUT.MISSING`), expanded as Raptor expands `path_glob`, and run through sitr; only the named `capture` is judged. Many rows per record, from several repositories, are allowed; the selected code keeps repo_id, pointer id, kind, path and span. Zero captures is `IMPLEMENTS.NO_MATCH`, more than one for `exactly_one` is `INPUT.MALFORMED`, and a record with no row is reported as not judged (`data.not_judged`), makes no request and never passes; with no judged record `data.pass` is false.
- Before any request (dry runs too) `implements` runs Raptor's read-only `raptor implements freshness --records-root <path> --index|--db <file>`: stale (exit 1) is `INDEX.STALE` naming the differing paths and commits and the regenerate remedy; exit 2 is forwarded as `INPUT.MISSING`/`INPUT.MALFORMED`. The executable comes from `--raptor`, `$RAPTOR_BIN` or PATH; absent, it is `DEPENDENCY.RAPTOR`. New `--records-root` (default `--repository-root`).
- Removed the interim `--pointers` flag, its JSON loader, docs and tests (bead agt-gw3wj).
- Tests: the close-hook replay now takes its pointers from fixture rows in `fixtures/implements/index.json` (code fixtures moved to `fixtures/implements/checkouts/`), with a helper capture in the query; an equivalent SQLite snapshot, two checkouts, missing/malformed rows, unsafe paths, invalid UTF-8 and the freshness fresh/stale/error cases are driven by a controlled stub script, with a sentinel that fails any judge-jev read under the records repository's `docs/` or `.raptor/`.

## 0.12.2 — 2026-12-02

- Run JSON no longer records machine paths. The `tree.path` and `record.source.raptor_index` of every run result are written relative to the working root (the nearest judge-jev install from `--repository-root`, else that directory) with POSIX separators; a file outside that root is written as `<outside-root>/<file name>`, never a user-home path (`judge_jev_paths.portable_path`). The committed author runs under `.sc/judge-jev/author/` (`REQ-JEV-0225`, `REQ-JEV-0227`, `REQ-JEV-0232`, `no-size-limits`) were rewritten the same way (tree paths to the install-relative `.codex/...`, Raptor indexes to repo-relative `.sc/...`) (no model was re-run). `drift` logs `old_index` and `new_index` the same way. `test_portable_run_paths.py` scans every committed file under `.sc/` and `site/examples/` for `/Users/`, `/home/`, `/private/`, `/var/folders`, `/root/`, `/Volumes/`, `/mnt/` and Windows drive paths, and runs `quality` and `drift` end to end with absolute index and tree paths to check that the logged events hold only relative paths.

## 0.12.1 — 2026-12-02

- `SKILL.md` and `jev-api.md`: records are read only through Raptor's output (the SQLite DB and the JSON `--index` from its import), never from `docs/`, so the planned move of records to Dolt (checked out to a same-schema SQLite DB) changes nothing for judge-jev. The index and DB are derived data, regenerated after records change and never edited or judged stale; Sitr code pointers are Raptor data keyed by record ID that judge-jev only consumes (Rand Lee, 2026-12-02).

## 0.12.0 — 2026-12-02

- New `implements` command (REQ-JEV-0228..0231): a review-time check for QA, phase-end review and final PR review.
  - Each selected record's code pointer is run through sitr's existing `query()`, and the nonempty captures, with their paths and spans, are the selected code.
  - Jev answers a typed yes/no `meets` question for each REQ/NFR MUST or MUST NOT statement and each ADR Decision paragraph or list item.
  - Jev answers an `implements` question for each edge of an ADR Mermaid flowchart.
  - The `quality` three-run median gate (`jev_gate`, threshold 0.6) decides each item, and a record passes only when every item passes.
  - The Mermaid parser accepts a bounded flowchart subset and refuses every other form with `INPUT.MALFORMED`, naming the record, block and line.
  - Preflight checks pointers, sources, extraction, diagram parsing and the new `IMPLEMENTS.NO_MATCH` (zero captures) for every record before any request.
  - The question set ships as `assets/questions/implements.json`, and `doctor` validates it.
- Code pointers come from an interim `--pointers` JSON file. The REQ-JEV-0227 pointer loader follows separately and plugs into the same `jev_implements.check` seam.
- `tests/sc-judge-jev/test_implements.py` replays the pinned ADR-ABD-0003 close-hook fixture set (atm-bd PR #39, commit e67952b) through sitr with keyed three-run answer maps and a live-call sentinel. The missing-inbox variant fails on closed->inbox alone.

## 0.11.8 — 2026-12-02

- `fix-strategy.md`: own diagnostic questions offer plausible alternatives, including `none` or `other`; a question whose choices supply the suspected answer confirms a hypothesis but is not independent evidence (kept from the dropped `docs/quality-diagnostics-repeats` branch).

## 0.11.7 — 2026-12-02

- #170: remove `term` from the REQ and NFR quality gate (Rand Lee's ruling, 2026-12-02; REQ-JEV-0226). Jev answered it near 0.63 P(yes) for a statement with project terms whatever the author supplied, so a well-defined record could not pass it reliably. `quality-req` and `quality-nfr` (JSON and Turtle) now gate on `obligations` and `checkable`, then `joined_by`; `diag-req` and `diag-nfr` follow. `d_term_kind` and the `d_term_*` diagnostics, including `d_term_why`, stay and gate nothing. Runs recorded before this change carry `term` answers, and consumer `--questions` overrides that still ask `term` keep gating on it.
- `fix-strategy.md`: "When `term` is weak or `no`" becomes "Terms are not gated"; the same definition steps run when a `d_term_*` or `d_which_part` answer blames a term, and the stop step now hands over to the other strategies. `req-author`, `quality-workflow.md`, `record-write.md` and `definitions.md` drop `term` from the gate lists.

## 0.11.6 — 2026-12-02

- Quality panels return under REQ-JEV-0225 (from #152): `scripts/render_quality_panels.py` draws the three quality trees and record-change panels with sc-compose into one XHTML page, with no model call. A bad `--changes` file exits 2 with `INPUT.MISSING` or `INPUT.MALFORMED` naming the file and field, before anything renders. The render of the three sc-agent examples is committed in `site/examples/quality-panels/`; `test_committed_panels_match_fresh_render` fails when it is stale.
- The quality panels are maintainer tooling, not installed. The committed panels are byte-pinned to sc-compose 1.9.0; raising that pin means re-rendering them.

## 0.11.5 — 2026-12-01

- Merge main (0.11.4: sc-compose 1.9.0 floor, #173) into develop. develop's own 0.11.4 (the #152 revert, #175) and main's 0.11.4 were different releases; 0.11.5 carries both.
- Raise the sc-compose floor to 1.9.0 (`sc-compose>=1.9.0,<2`), the latest release, in `install.py`, the CI installer job, the CI binary pin (with 1.9.0 SHA-256 per platform) and the crosscheck report's dependency message. Repositories with sc-compose 1.7 or 1.8 must upgrade before installing.

## 0.11.4 — 2026-12-01

- Revert #152 (quality panels). It merged after failing QA: no approved REQ or ADR covers the panels or the `--changes` input format, and it had no version bump. It can return once those records are approved.

## 0.11.3 — 2026-12-01

- Installation and troubleshooting: the keyring account comes from `USER` (or `USERNAME` on Windows). Environments without either variable (launchd agents, cron jobs, `env -i`, some containers) skip the platform credential store without an error; set `USER` there or use `.env` or `TYPESAFE_API_KEY`. Docs only.

## 0.11.2 — 2026-12-01

- Allow consumer-side definition attachments with `jj:definition`, resolved by exact IRI across all loaded files without provider reverse links. Combine both link directions once; refuse dangling targets and attachment IRI collisions before model requests. Keep per-file closed-shape validation and resolve doctor attachments before unused-definition warnings. Document consumer-owned prefixes and cover the hexide-bd index/provider-file dry run with deterministic offline fixtures.
- Compatibility: two files reusing an attachment IRI (for example `a:a0`) previously loaded; they now fail with `DEFINITIONS.INVALID` naming both files, even when their properties agree. Use a separate consumer-owned attachment prefix in each repository.

## 0.11.1 — 2026-12-01

- Merge main (0.11.0, #171) into develop so develop carries the 0.10.1/0.10.2 crosscheck work and the #170 term-gate skill changes together; no behaviour change.

## 0.11.0 — 2026-12-01

- #170: every project term a statement uses, record-only terms included, goes in a definitions file attached to the record, spelled as the statement uses it. Jev under-credits a prose `Definitions:` paragraph: REQ-HXB-0004's `term` confidence was 0.26 with its record-only terms in the paragraph and 0.58 with the same terms attached. `definitions.md`, `write-records.md` (new step 1b), `record-write.md`, and `req-author` say so.
- Add the `d_term_why` diagnostic question to `diag-req.json` and `diag-nfr.json`. A new decision tree in `fix-strategy.md`, "When `term` is weak or `no`", routes each `d_term_why` answer to one edit and ends in a stop rule. The `term` gate and its threshold are unchanged: on a frozen set it passed 47 of 50 good statements and 1 of 50 with an inserted undefined term.

## 0.10.2 — 2026-11-28

- Add offline crosscheck HTML reports from saved result files and their Raptor index, using strict sc-compose panels and page templates. Reports follow `reports_dir` in `.sc/judge-jev/settings.yaml`, retain rebuild sources and raw probabilities, and show separate directed restriction/overlap reading lists. Include a real sc-agent example with one offline rebuild command.

## 0.10.1 — 2026-11-28

- Crosscheck reference: replace the provisional 0.4 conflict suggestion with sc-agent calibration on 60 labelled pairs. Reading cutoffs are restriction sum >= 0.6 and overlap >= 0.9; they measure precision only, are not a gate, and leave recall unmeasured.

## 0.10.0 — 2026-11-28

- Add `crosscheck` (#38, ADR-JEV-0010): compare one record with whole records or any individual statements, packing two calibrated questions per partner under count and byte limits. Statement questions carry their own record's Definitions paragraph. Report overlap and directional relation probabilities without a class or threshold; list empty records skipped by `--against-all --split` and stop on Ctrl-C with exit 130.
- Support dry-run counts and requests, question-template overrides, offline answer fixtures, and project forwarding. Approve ADR-JEV-0010 and REQ-JEV-0218/0219/0220 as directed by the owner.

## 0.9.1 — 2026-11-27

- Fix #133: every live subcommand accepts `--project` and carries it to decidr. An omitted or empty flag leaves resolution to sc-agent. Stop on its first `config.missing_project` refusal with an actionable `DECIDR.CONFIG` error and exit 2; cancel pending requests for that id without treating all config errors as fatal. Offline dry runs and answers files remain usable without a project.
- Document `--project` and `SC_PROJECT` in the CLI reference, installed skill and troubleshooting reference. No default project or consumer-side config loader is added.

## 0.9.0 — 2026-11-25

- Jev requests ask for `jev-latest` and are never pinned to a version; sc-decidr pin raised to 0.4.1, which accepts it (0.4.0 asked for `jev-1.14.0` by name, which TypeSafe now rejects).
- New agent `req-author`: writes one REQ, NFR or ADR record from a PRD clause, or repairs one, so it passes judge-jev. It renders with Raptor's template, judges once (three runs only when a gating answer is between 0.50 and 0.70), asks Jev which part of a weak statement is the cause, and edits only that part. Returns `pass` or `blocked` with one question.
- Definitions have one source of truth (ADR-JEV-0009, REQ-JEV-0216, REQ-JEV-0217): new `references/definitions.md` says where a term is defined and how to look one up, add one and test one; every other skill, agent and reference links to it. A shared term is defined exactly once, in a definitions file, not in a record's paragraph. `jev-fix-proposer` returns a shared term as a need instead of a candidate; `req-author` reads defined terms from the definitions file plus the record's own paragraph (its `defined_terms` input is removed).
- Assets: `assets/templates/raptor-{req,nfr,adr}-record.md.j2`, copied verbatim from randlee/raptor `integration/judge-jev` at 8ce2be8 (to be managed centrally later). `check_version_sync.py` leaves their Raptor template version alone.
- Docs: a diagram for every `jev_judge.py` subcommand (`batch`, `drift`, `doctor` added) and for the gate, fix and write workflows; `docs/diagrams/README.md` indexes them.
- Docs: tree diagrams under `docs/diagrams/trees/` generated from the shipped quality and diagnostic trees by `scripts/gen_tree_diagrams.py`; `test_tree_diagrams.py` fails when they disagree.
- Docs: `quality.md` no longer says the shipped trees hold wave 1 only, and shows the 0.7.0 to 0.8.0 tree change; `check` and `check --profile` are marked planned (no such subcommand).

- Add the published `walking-decidr-trees` skill for one-wave-per-call decidr and jq pipelines, including deterministic early-stop, error, and which-part routing; which-part choices are phrases between stopwords, backticked names kept whole.
- Add runnable REQ/ADR/NFR examples under `site/examples/`, with recorded live responses, offline replay, D2 diagrams, Mermaid output and sc-compose XHTML reports linked from the Pages diagrams index.
- Make the second-stage project and agent role configurable, handle newline-free input, report ties with `none`, and omit stopwords from diagnostic term choices.
- Normalize local execution paths in published recordings and reports; explain that an example `review` calls for follow-up and is not a quality failure.

## 0.8.0 — 2026-11-25

- Gate questions (issue #137). REQ and NFR trees: `check` is replaced by `checkable` (yes / needs a measure / no); `term` becomes a yes/no question (common usage, defined in this record, or defined in a linked record); `joined_by` is asked in a second wave only of statements whose `obligations` is 2 or more. The old five-way questions stay as non-gating diagnostics `d_check_method` and `d_term_kind`. Verdicts: `checkable` needs a measure or no, or `term` no, gives no; `obligations` 2+ with `joined_by` and-list, alternatives or obligation+rationale gives no.
- Trees: a per-statement wave may set `only_matched` (TTL `jj:onlyMatched`) to ask only the statements the branch rule that led to it matched.
- `jev_gate.py`: an answer only some runs asked (wave-2 `joined_by`) is scored over the runs that asked it, carries `asked`, and gates only when more than half of the runs asked it; a flipping `obligations` answer no longer makes a record incomparable.
- The failing gate choices (`term` no, `checkable` needs a measure / no) carry no `Fix:` line; the fix hint is in the same wave's `d_term_kind` and `d_check_method` answers.
- Diagnostic trees and `fix-strategy.md` triggers follow the new names. Evidence and prototype files: `docs/evidence/issue-137-gate-fix/`.

## 0.7.0 — 2026-11-23

- Pin sc-decidr and regenerate the shared consumer for the 0.4.0 release.

## 0.6.0 — 2026-11-21

- Remove `--run-dir` and the Python RunLog wrapper. Use one native Logger at `~/.sc-agent/logs/judge-jev.log.jsonl`; preserve `--run-name` on events.
- Adopt sc-decidr's shared client, returned failures, native cancellation and indexed batch callbacks; the runtime template holds the wheel pin.
- Use the sitr API included in that wheel and remove the separate sitr dependency.
- Remove the Python batch executor; keep shared fixture and record helpers in the generated client.
- Add an unattended live integration runner for the migrated consumer, including real-provider, credential-failure, keychain and sitr checks.
- Pin sc-decidr and the generated consumer to the 0.3.6 prerelease.

- Preserve per-run gate reasons and clarify candidate selection, stopping, and reporting.
- Fix loop: keep a candidate when its own statement's weak answer rises and no other answer drops more than 0.05 or newly below the threshold (not when the record's lowest answer rises); run rounds until the record passes or two rounds in a row keep nothing, instead of stopping at three.
- Never report a judge-jev failure without Jev's reasons: for each answer below the threshold, the chosen and runner-up options with their criteria (and any `Fix:` line) and the `d_*` answers, verbatim (SKILL.md hard stops; fix-strategy.md Report).

## 0.5.2 — 2026-11-18

- Document how to uninstall an installed copy and clean up generated folders.
- Correct the README command list and state that compliance checking is not available in this release.
- Pin the Raptor checkout used to build record indexes.
- Document the per-user quality log location, daily folders, contents and safe pruning.
- Suggest `--run-dir` first when a batch run has no log directory.
- Report a fresh install as a non-migration; set migration only when legacy files are found.
- Reject quality, drift and definition-comparison runs when their script copy is not trusted by the nearest install lock.
- Pin sc-decidr and sitr in the contributor test command.
- Pin installed jev_judge.py to published sc-decidr and sitr 0.2.9 from PyPI, and install them from PyPI in CI.
- Bound CI helper subprocesses, report timeouts, and remove an unused settings import.

## 0.5.1 — 2026-11-18

- Render the shared client from sc-decidr 0.2.8 and update the matched sitr pin.

## 0.5.0 — 2026-11-18

- Complete drift integration and guard interruption, offline tests, and matched sitr CI coverage.

## 0.4.1 — 2026-11-17

- Merge drift from develop into the shared-client integration.

## 0.4.0

- Adopt the shared typed answers, batch records, consent and error implementations; remove the consumer copies. Batch records use the common `jev-batch-result/1` schema and expose observed `sends`.

## 0.3.8

- Persist and flush failed batch results to the run log as their callbacks arrive, just like successful results.

## 0.3.7

- Report the causing batch error unchanged instead of a canceled request; stderr retains the unanswered count and request id as metadata.

## 0.3.6 — 2026-11-16

- Document the matched sc-decidr and sitr release versions without enforcing equality in the installer.

## 0.3.5

- Make judge-jev's sitr-enabled client explicit and remove the unused install-time switch; wheel pins and lazy imports are unchanged.


## 0.3.4

- Remove the last obsolete render-variable argument from CLI test support.

## 0.3.3

- Remove the unused install-time general_log input from the client template; runtime logger forwarding is unchanged.
- Adopt the sc-decidr 0.2.4 shared error type. The client was generated with
  `sc-compose render --root /tmp --file /tmp/d-owner-consumer-staged.j2 --var-file /tmp/d-owner-client-vars.json --strict --output /tmp/d-owner-client-render.py`.
  The var-file was `{"general_log":true,"models":["jev"],"sitr":true,"sc_decidr_version":"{{ sc_decidr_version }}","sitr_version":"{{ sitr_version }}"}`.
  The staged file wraps the wheel template's sitr blocks in Jinja raw tags to preserve them for installation. The generated client and the published wheel template produce byte-identical rendered output with sitr enabled and disabled.

## 0.3.2

- Restore two blank lines between top-level judge script definitions; executable Python is unchanged.

## Phase-d unreleased changes based on 0.3.1

- Share live batch-result validation and line construction between single-job and streamed batch paths.

## 0.3.1 — 2026-11-16

- New command `drift`: compares records between two Raptor indexes and reports, per
  record, whether the rewrite still requires exactly what the original required
  (`keep_<n>` per obligation not kept verbatim, `material`, `adds`, `verification`), with identity and
  removed-obligation controls that invalidate the run when Jev misreads them.
  `--form diff` (default) sends the original plus a unified diff; `--form full`
  sends both texts. `--question-set orthogonal` (default) groups narrow yes/no
  questions by feature and decides per group; `brief` and `sixteen` are kept
  for comparison. A review aid: it flags records for a human drift review and
  never accepts or rejects one. Tests: `tests/sc-judge-jev/test_drift.py`.

## 0.3.0 — 2026-11-13

A second way to make a failing record pass: have it written from a list of what it requires, in place of editing its text. Reinstall with the `judge-jev-installer` skill.

- `references/write-records.md` (new) says when to use it and how. Use it when
  a statement holds two or more joined obligations, when three or more
  statements of a record are weak, when three fix rounds left a record
  unresolved, or when the record is new. One or two weak answers on one
  statement still go to `references/fix-strategy.md`, which now points here
  for the other cases.
- `assets/templates/record-tenets.md.j2` (new) asks one writer who knows the
  PRD to list what a record requires, one tenet per obligation, with the PRD
  clauses each serves, the terms it uses, what the PRD forbids the record to
  say, and any conflict with the PRD. This step is the split of a statement
  that holds several obligations.
- `assets/templates/record-write.md.j2` (new) asks each record writer for N
  complete candidate texts (default 3) that require exactly those tenets. It
  lists the questions Jev asks and the passing and failing choices of each,
  copied from the shipped tree and checked against it by a test, the PRD
  clauses, and the record format. The writer never sees the old text.
- Both are runtime sc-compose templates: the installer copies them unchanged,
  and the coordinator renders them with `sc-compose render --root <dir>
  --file <template> --var-file <json> --strict`.
- The page gives the coordinator three commands that need no judgement: a
  check that every tenet is covered by its own statement, a script that
  replaces only the sections a candidate wrote, and the existing `verify`.
  The candidate with the highest lowest median among those that pass is kept.

## 0.2.0 — 2026-11-13

The fix procedure is replaced. Fixing a record now starts by asking Jev why: the result shows the option Jev nearly chose for every weak answer, the gate is the median of three runs, and every run logs to one folder per repository outside the repository. Reinstall with the `judge-jev-installer` skill; an install made by 0.1.0 is upgraded in place.

- The fix strategy says which model does what: the fast model (Claude Code
  `haiku`, Codex `luna`) for mechanical steps that rewrite nothing, the
  proposer's own model for writing a candidate, the frontier model for the
  lead and for meaning review. The proposer's model is unchanged.
- `quality` and `compare-definition` now log to one per-user folder,
  `~/.judge-jev/<repository name>/<UTC date>/logs/judge-jev.log.jsonl`, in
  place of `.sc/judge-jev/logs/` inside the working directory. Every worktree
  and scratch copy of a repository logs under the name of its main checkout,
  so logs no longer vanish with a worktree or a temp folder. `--run-dir` still
  chooses another root; with no home directory the root is `.sc/judge-jev`.
- A `quality` result now reveals what Jev's answer held and the result
  dropped: every answer carries `probabilities` (each option) and `runner_up`
  (the option Jev nearly chose, its probability and its criterion), and every
  wave carries `models` (the Jev versions that answered). `jev_gate.py` lists
  the median runner-up of each answer below the gate, and the fix strategy's
  `verify` step prints it as `nearly:`. Logged events are unchanged.
- `references/fix-strategy.md` is rewritten around asking Jev why. It replaces
  the nine-step loop (mandatory proposers, 3 and 6 repeated runs, noise
  routing) with: diagnose once with `assets/questions/diag-<kind>.json` (the
  shipped tree plus appended `d_*` questions, same verdict rules), pick
  strategies from a trigger table, launch one `jev-fix-proposer` per statement
  and strategy in parallel, verify each candidate on the median of three runs
  and freeze accepted records in `.sc/judge-jev/accepted.jsonl`. It states the
  confidence gate, the one-record unit of work, a state file in place of
  memory, five rules, and the commit and report format. `jev-fix-proposer`
  now takes one `strategy` and returns one candidate. SKILL.md hard stops and
  `quality-workflow.md` follow. Closes #40 and #41.
- New `scripts/jev_gate.py`: the confidence gate over repeated `quality` runs
  of identical text. It takes the median confidence of every gate answer
  across the run files and passes a record when the verdict is `yes` in most
  runs and every median is at or above `--threshold` (default 0.6). `d_*`
  answers never gate; runs of different text are not comparable. Offline,
  standard library only. The fix strategy's `verify` step uses it.

## 0.1.0 — 2026-11-10

First release. The `sc-judge-jev` plugin (Claude Code, Codex, Cursor) exposes one skill, `judge-jev-installer`, which installs the `judge-jev` skill and the `jev-fix-proposer` agent into a repository with `install.py`, the way plan-anchor installs. The skill's quality mode judges whether REQ, NFR and ADR records read from a Raptor import index are well written (`quality`), and fixes failing records; compliance mode (does a prompt, skill, template or code meet its record) is not in this release. Also: `validate`, `doctor`, `compare-definition` and `batch`, and the `evals/` real-use test. The entries below record how 0.1.0 was built.

- The installed `judge-jev` skill routes two modes: quality (is a REQ, NFR or
  ADR well written; `references/quality-workflow.md`) and compliance (does a
  prompt, skill, template or code meet its record; not in this release, the
  skill says so and stops). `references/fix-strategy.md` holds the fix loop:
  route each failing answer to its cause, edit tactics ranked by measured
  yield, noise and repeat rules, measuring and combining candidates, a token
  guard and drift review against the author's text, known Jev misreads, stop
  rules and the report. It was a stub with no description.
- New agent `jev-fix-proposer` (Claude Code, Codex, Cursor): proposes candidate
  edits for one failing record as fenced JSON, each naming the failing answer
  it targets; run several in parallel on different models. Listed in each
  harness registry.
- `evals/`: a real-use test of the skill. `evals/run.py --harness claude|codex
  --model <m>` builds a scratch repository per case with pre-tuning records,
  installs judge-jev from the checkout, launches the agent with only the case
  prompt, and scores two live `quality` runs plus a token drift report against
  the hand-tuned text. Cases: `fix-req`, `fix-adr-or-nfr`, `consent-off`.
- README: install section with the marketplace commands for Claude Code, Codex
  and Cursor, the installer command, and a requirements table.
- `quality` logs the rank of the rule that fired (`rule_rank` on the wave and
  verdict events) and the record's Raptor IRI (`record_iri` on every event);
  the run triples carry the fired rule's `jj:rank` beside `jj:fired`.
  For a TTL tree that rank is the rule's own `jj:rank` (ranks are unique, not
  consecutive), not its position among the wave's rules.
- `doctor` docs: a directory argument is searched through its subfolders
  (except `logs`, `anchor-runs`, `node_modules` and `.git`); `.sc/judge-jev/`
  is read at the top level only.
- One `JudgeError`, defined in `jev_errors.py` and imported by `jev_judge` and
  `jev_graph`: graph errors reach the CLI envelope as built, with no rewrapping;
  codes and the envelope are unchanged.
- Fixes in definitions and doctor: `compare-definition` tests no longer read the
  real key or settings; a source path too long for the file system is a
  `DEFINITION.SOURCE_MISSING` warning, not `SCRIPT.INTERNAL`; doctor warns
  (`DEFINITION.REPOSITORY_UNKNOWN`) when definitions exist and the index names no
  repository; `.sc/judge-jev/` is read directly, not in subfolders, by doctor,
  `quality` and `compare-definition` alike.
- The shipped quality trees (`quality-adr`, `quality-req`, `quality-nfr`, JSON
  and `quality-adr.ttl`) carry `approved: true`: Rand Lee approved the wave-1
  wording on 2026-11-08.
- `quality-req.ttl` and `quality-nfr.ttl` join `quality-adr.ttl`: the same
  trees as the JSON files (kept), wording byte-identical, validated by the
  SHACL shapes and compiled back to the same JSON in tests.
- `quality --questions <file>` and `validate --tree <file>` accept a `.ttl`
  tree as well as `.json` (by extension): it is loaded and SHACL-checked by
  `jev_graph`, so a refusal is `QUALITY.TREE` (with the violations) or
  `INPUT.MALFORMED` as before; the tree digest is that of the file's bytes.
- Definitions (ADR-JEV-0008, REQ-JEV-0212): `jj:Definition` and `jj:Attachment`
  in the ontology, closed shapes in `assets/shapes/definitions.shacl.ttl`
  (a definition with no attachment is a warning), a pydantic body model,
  `jev_definitions.py`. `.sc/judge-jev/*.definitions.ttl` loads as its own
  named graph, so a tree's digest never changes. `quality --definitions`
  puts `{term, text}` (sorted by term, never truncated) in the request state;
  a request no definition reaches is byte-identical. Request, answer,
  result, wave and verdict events carry each definition's digest, and run
  triples link a run to its definitions (`jj:carriedDefinition`).
- `compare-definition` (REQ-JEV-0213): one record's walk without and with one
  or more candidate definitions, material when an answer's choice flips or
  its confidence crosses the decision threshold; the threshold applied is
  recorded. Works with `--answers-file` (arm-prefixed keys) and `--dry-run`.
- `doctor` (REQ-JEV-0214, REQ-JEV-0215): checks trees, question sets and
  definitions without calling Jev; errors for invalid files and duplicate
  question IRIs declared in more than one tree file and duplicate `jj:id` within a tree, warnings for unattached definitions and
  missing records, locations or sources.

- Every JSON input is parsed into a strict pydantic v2 model (ADR-JEV-0005;
  `pydantic>=2.7,<3` joins the script's inline dependencies and CI): the quality
  tree (tree, wave, leaf, choice question, `next` and `verdict_rules` rules),
  the question set, the answers file and Jev's answers (choice and noul), the
  Raptor import index (records stay open) and the batch request line (the
  `jev-batch-request` wire contract is unchanged). The hand-written checks are
  gone; every refusal keeps its code (`QUALITY.TREE`, `INPUT.MALFORMED`,
  `VALIDATION.INPUT`, `QUESTIONS.ROLES`, `JEV.RESPONSE_INVALID`, `RECORD.*`) and
  names pydantic's field path and rule, e.g.
  `nodes.wave-1.questions.context.criteria: Dictionary should have at least 2
  items`. `strict_loads` still parses first (NaN and Infinity, integers over
  4300 digits, containers nested deeper than `JSON_MAX_DEPTH` (500) and lone
  surrogates are `INPUT.MALFORMED`; the depth limit is explicit because Python
  3.14's parser accepts any depth where 3.11-3.13 raise `RecursionError`).
  Stricter than before: a tree, question or rule with an unknown field, a
  `version`, `approved` or `note` of the wrong type, or a Raptor record without
  a string `id`; an anchor `kind` outside the schema's enum is refused.
- New `validate` command (REQ-JEV-0210): exactly one of `--tree`, `--questions`,
  `--answers`, `--index` or `--requests <file>` (`-` is stdin) runs the model
  and checks the other commands apply before their first Jev request. It never
  calls Jev, needs no API key and writes no log. It prints the kind, path and
  sha256 of an accepted file, or the typed error with the field path.
  `--requests` also takes `--gate` and `--max-request-bytes`, as `batch` does.
- Invalid UTF-8 (or a closed stream) on stdin is `INPUT.MALFORMED` for every
  command that reads stdin; it was `SCRIPT.INTERNAL`.
- A request whose log events the sc-observability logger would refuse is
  `JEV.CONTEXT_EXCEEDED` before any call, in `--dry-run` too (REQ-JEV-0211). The
  request event, the largest answer event (every option with a probability), the
  result event and, for `quality`, the statement, wave and verdict events are
  each measured as the logger measures them (typed fields, compact JSON, 65536
  bytes) and the message names the event and its size. A valid tree whose
  request fitted `--max-request-bytes` was refused after Jev had answered.
- Quality trees can be written in Turtle (ADR-JEV-0006): `assets/ontology/judge-jev.ttl`
  (the `jj:` vocabulary), `assets/shapes/quality-tree.shacl.ttl` (SHACL shapes for
  the graph and its edges: one start that is a node, a wave's questions and
  same-kind rules, 2 to 255 options with a label and criterion, choices that are
  options of their question and asked by the same wave, `goto` inside the tree,
  integer unique ranks, an unconditional last rule, a leaf with only a verdict,
  no cycle through `goto`) and `assets/questions/quality-adr.ttl`, the shipped ADR
  tree with the same content as `quality-adr.json`, its questions IRIs any tree
  can ask.
- `scripts/jev_graph.py` is the tree side of the graph store port:
  `load_tree`, `validate_tree` (SHACL, refused as `QUALITY.TREE` with each
  violation's focus node, path and shape), `tree_to_quality_json`,
  `compile_wave` and `tree_digest` (SHA-256 of the RDFC-1.0 canonical N-Quads).
  It needs `pyoxigraph>=0.5,<0.6` and `pyshacl>=0.30,<1`.
- The tree graph layer refuses every bad input with a typed error (qa16). The
  shapes are closed (`sh:closed` on every `jj:` node shape, `rdf:type` the only
  ignored property; tree, wave, leaf, question, option and rule nodes must be IRIs)
  and two rules say every subject is one of the shaped classes and every `rdf:type`
  object is one of them (conditions chained through their type triples validated and
  took 77 s to digest at 1800 links), so a blank node can
  only be a condition: a 20000-deep blank-node chain riding beside a valid tree
  segfaulted `tree_digest`, and is now `QUALITY.TREE`. A tree file over
  `MAX_TREE_BYTES` (128 KiB) is `QUALITY.TREE` before it is parsed (a 900 KiB wave
  took 155 s to check). `tree_digest` returns a `Result` and validates first;
  `tree_to_quality_json` and `compile_wave` validate first and raise `TreeInvalid`.
- `jj:kind`, `jj:per` and `jj:modal` must be plain strings, so mixed `jj:modal`
  values are refused by the shapes instead of crashing `sorted()`.
- Run triples use the tree graph's own IRIs for the tree, nodes, questions,
  options and rules (`jev_graph.iri_index`), not names minted from the JSON, so
  `TRACE_QUERY` finds rows for any valid tree, and two labels with one slug
  ("A/B", "a b") stay two options. A JSON dict tree still mints the shipped names.
- `OxigraphGraphStore.compile_wave` returns a `Result` (`VALIDATION.INPUT` for an
  unknown wave); `query` answers SELECT only and refuses ASK, CONSTRUCT, DESCRIBE,
  updates and a non-string as `VALIDATION.INPUT`; `record_run` refuses non-quads.
- `rebuild_from_log` returns `LOG.READ` when the log does not match the tree (an
  unknown node, question or option) or a log line lacks a field, instead of a `KeyError`.
- SHACL violation text and order are the same on every run: a blank node is shown
  by where it hangs in the graph, never by its label. What rdflib logs or warns
  about an ill-typed literal is kept in the error (`data["log"]`) and no longer
  printed to stderr. `load_tree(None)` and other non-path arguments are `INPUT.MISSING`.
- An answers-file `{"__error__": ""}` is `INPUT.MALFORMED` at load (the code is 1
  to 64 characters). `batch` and `quality` check that the answers file has an
  entry (or a `*`) for every request they are about to send, and refuse with
  `FIXTURE.MISSING` and nothing sent: `batch` checks the whole stream, `quality`
  each wave before it is sent. A noul answer with a probability over 1 is
  `JEV.RESPONSE_INVALID` after the send (test restored).
- No input crashes `jev_judge.py`. Every JSON input (tree, question set, index,
  answers file, request stream, Jev's response) is refused as `INPUT.MALFORMED`
  (or `JEV.RESPONSE_INVALID`) when it holds NaN or Infinity, an integer over
  4300 digits, nesting too deep to parse, or a lone surrogate escape. A leaf
  with `next`, `verdict_rules`, `per`, `statements` or `modals` is
  `QUALITY.TREE`. An answer whose `choice` is not a string is
  `JEV.RESPONSE_INVALID`, and the noul rule is one rule for validation and
  reading. A non-UTF-8 argument is `VALIDATION.INPUT`. Output is JSON even when
  a value holds a lone surrogate.
- The run log must be writable before any call (`LOG.WRITE` otherwise). A run
  whose log did not grow is `LOG.WRITE`, and that error still carries the
  results.
- `quality` checks the whole tree before any call (and in `--dry-run`): each
  question is a `choice` question with instructions and 2 to 255 criteria; each
  rule's choices are options of their question; each wave's last rule has no
  condition; no cycle through `next`; every later wave's statements and size.
  A tree that crashed the script (`start` a list, a question not an object) or
  failed only after paid calls is now `QUALITY.TREE` naming the wave, question or
  rule.
- `quality` refuses, with `QUALITY.TREE` before any call: a `verdict_rules`
  entry that is not an object, `modals` given as a string (it could match by
  substring), and a `--questions` tree whose `kind` differs from the record's.
- `quality`: every wave reports its reason, each question's `id`, `text`,
  Jev's `choice` and `confidence`, in `data.results[].waves[].reason` and the
  `wave` log event (REQ-JEV-0101). A wave may end the walk with
  `verdict_rules` in the tree (`{any: {question: choice}, verdict}`, first
  match wins) instead of `next`; leaves still work. The leaf's fixed
  `reason` text is no longer reported.
- Per-statement waves: a tree node with `"per": "statement"` sends one
  request per statement of the record (`statements` names the record field,
  `modals` the modals judged), item `<record>.s<index>` whose text is
  `{statement, record}`. Its reason lists each statement (index, modal,
  text) with every question's answer; its rules fire when any one statement
  matches, and `matched_statements` names the statements that fired it. A
  statement without an answer is named in the error. `--dry-run` shows every
  statement's wave-1 request. A record with no judged statement is
  `RECORD.STATEMENTS`.
- `verdict_rules` take `all` beside `any`, and a listed choice may be a list
  of choices. Every reason entry carries the chosen option's `criterion`,
  which holds its fix hint.
- The shipped trees hold wave 1 only (`approved: false`, draft pending Rand
  approval). REQ and NFR ask per MUST / MUST NOT statement: `obligations`,
  `joined_by`, `term`, `check`; `no` when a statement has 2+ obligations
  joined by an and-list, alternatives or a rationale, an undefined or vague
  term, or a check that needs a measure or none. ADR asks per record:
  `context`, `alternatives`, `consequences`; `no` on any option with a fix.
- `quality` takes repeated, mixed `--req/--adr/--nfr` ids and judges them all
  under one run name; output is `data.results`, one entry per record.
- The `quality` log is `.sc/judge-jev/logs/judge-jev.log.jsonl` (default
  `--run-dir` is now `.sc/judge-jev`; it was `.sc/judge-jev/logs`, which put
  the file under `logs/logs/`).
- ADR-JEV-0007 seam: `jev_ports.py` holds the `Transport` port (only the batch request and
  result JSON crosses it; `PythonCoreTransport` over `pump_batch`, `FixtureTransport` for
  tests) and the `GraphStore` port (`OxigraphGraphStore` over `pyoxigraph` and `jev_graph`).
- ADR-JEV-0006 run side: `jev_runs.py` projects a quality run onto the `jj:Run`, `jj:WaveRun`,
  `jj:Answer` and `jj:OptionProbability` triples with deterministic IRIs (`run_triples`),
  rebuilds the same triples from the sc-observability log alone (`rebuild_from_log`), and
  carries `TRACE_QUERY`, which walks a verdict to its fired rule, each answer, its question
  and the chosen option's label and criterion.
- `redact_sensitive` no longer recurses: a container nested 600 deep raised
  `RecursionError` (`SCRIPT.INTERNAL`) from `validate --requests` and
  `batch --dry-run` (through the log-event size check), and `emit` printed a
  traceback and no JSON for a `RECORD.DIAGNOSTICS` issue with a deeply nested
  field. It is now iterative, and `emit` marks nesting deeper than 100 levels
  with `<truncated: nested deeper than 100 levels>` so it always prints JSON.
  The oversized request is `VALIDATION.INPUT` (the logger's depth limit of 32).
- The log-size check models the worst attempt message at its escaped size: 500
  astral characters (12 bytes each as ASCII-escaped JSON), not 500 `x`. A
  batch that passed the check and then failed with `LOG.WRITE` after a Jev
  request (an answers list of an invalid astral choice, then a valid answer)
  is now `JEV.CONTEXT_EXCEEDED` with nothing sent. Per-statement waves carry
  the same message and are covered.
- An answers-file `{"__error__": code}` code is at most 64 characters; the code
  was logged unclipped, so `{"*": {"__error__": "J" * 70000}}` was refused only
  after the send.
- One answers-file envelope, checked before the first request by `quality`,
  `batch` and `validate --answers`: an object of string keys, each an object or
  a non-empty list of objects; an `__error__` object holds only a string code
  within the bound. `{"*": {"__error__": 5}}` and `{"*": ["x"]}` are
  `INPUT.MALFORMED` at load for every command. An answer's own body stays
  Jev's response stand-in, checked after the send (`JEV.RESPONSE_INVALID`), so
  `validate --answers` no longer refuses a bad choice, probability or extra key
  inside an answer (it did, and `quality` did not agree).

- `jev_judge.py batch` logs through the sc-observability logger
  (`sc-observability==1.5.0`, REQ-JEV-0008) instead of its own
  `anchor-runs/tournament-<run>.jsonl`: each result line is a `request`,
  `answer` and `result` event in `<run-dir>/logs/judge-jev.log.jsonl`. Stdout is
  unchanged. The script carries PEP 723 metadata (`uv run --script`) and needs
  Python 3.11 or newer; a missing package is `DEPENDENCY.SC_OBSERVABILITY`, a refused
  event `LOG.WRITE`.
- `jev_judge.py quality --req|--adr|--nfr <id> --index <raptor index>
  [--questions <file>] [--dry-run]` (REQ-JEV-0101, REQ-JEV-0209): judges one
  record from a Raptor import index with its kind's decision tree,
  `assets/questions/quality-{req,adr,nfr}.json` (drafts, `approved: false`), one
  batch request per wave; answers pick the next wave, a leaf gives the verdict
  and the path. Records with import diagnostics are refused. Every result and
  log event carries the tree id and the file's sha256.
- `batch` accepts a request line without `anchor`: it sends only the item,
  needs no roles and gets a null verdict. Anchored lines are gated as before.

- The judge-jev marketplace: `.claude-plugin/`, `.cursor-plugin/` and
  `.agents/plugins/` catalogs list one plugin, `sc-judge-jev`, which ships only
  the `judge-jev-installer` skill and a SessionStart hook.
- `install.py` installs the `judge-jev` skill into a repository or a parent
  folder (`.claude/`, `.codex/`, `.cursor/`), with the install lock
  `.sc/judge-jev/install-lock.json`, sha256 ownership, `--overwrite` backups,
  `--dry-run`, `--status`, `--allow-remote-judge` / `--no-remote-judge`, and
  `target_reasons` / `missing_targets`. Global destinations are refused with
  `INSTALL.DEST_GLOBAL`.
- `judge_jev_settings.py` reads and sets `.sc/judge-jev/settings.yaml`
  (`schema_version`, `allow_remote_judge`).
