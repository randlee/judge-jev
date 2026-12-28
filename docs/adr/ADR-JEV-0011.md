# Decision: Render crosscheck reports from saved results with sc-compose panels

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  
**Decision Date:** 2026-11-28  

---

## ADR-JEV-0011: Render crosscheck reports from saved results with sc-compose panels

**Status:** Proposed  

### Related Documents

**Requirements:**

- REQ-JEV-0221
- REQ-JEV-0222
- REQ-JEV-0223

**Architecture Decisions:**

- ADR-JEV-0009
- ADR-JEV-0010

### Context

Owner request, 2026-11-28 (verbatim): "Can you have jj-lead create a cross-check sc-compose xhtml-panel html report following the same pattern as plan-anchor report.  I.e. lands in report folder specified by config var in .sc/ folder."

Crosscheck produces raw pair probabilities, but its JSON is hard to review at audit scale. The supplied sc-agent audit has 42 records, 6,437 entries and 916 requests. The owner needs a readable view without paying for more Jev calls. Forces are offline rebuilds, traceable context text, one source for rendering behavior, and REQ-JEV-0219's prohibition on probability-derived classes. Plan-anchor already defines destination settings, stamped names, saved sources, strict XHTML panels and an HTML page.

### Decision

Add `crosscheck_report.py` to the installed judge-jev skill as a local report command. It takes one or more crosscheck run_ids, reads their stored results from the common result tables, and reads the Raptor index snapshot that supplied the record text. It makes no Jev calls. Follow plan-anchor's `references/html-reporting-guidelines.md`: `reports_dir` in `.sc/judge-jev/settings.yaml` (default `site/reports/judge-jev`, relative to `.sc/`'s parent); `judge_jev_settings.py set reports_dir <folder>`; `--out` only for an owner-named folder.

Each displayed entry gets a strict, render-checked sc-compose XHTML panel. One strict, checked render builds the HTML page from top-level arrays and rendered panels. Markup, including the reports-index link, belongs to templates; scripts assemble no HTML. No plan-anchor implementation is copied: use sc-compose for rendering and judge-jev's existing settings and envelope boundaries. Any generic renderer extraction belongs at its shared source rather than in a fork here.

Write a stamped report bundle: `<name>.html`, whole-model `<name>.json`, panels in `<name>/`, the stored results as JSON, the original index and its identity in `<name>/sources/`. The name is `YYYYMMDD-HHMMSS-crosscheck-<subject>` in UTC, with collision suffixes; `--name` is for a rebuild under its existing name. Return paths and an `index_entry` link in `{success,data,error}`; exit 0 on success, 2 on typed input, settings, dependency, I/O or render errors, and 130 on interruption. Add index_entry newest-first to a manually maintained reports index; leave a deploy-generated index to its builder.

The page has restriction and overlap reading lists. Restriction is the sum of the three directional restriction probabilities; overlap is P(yes) to restates. `--restriction-cutoff` and `--overlap-cutoff` default to 0.6 and 0.9 as reading aids, never classes or pass/fail. Each panel shows A and B text, overlap and every relation probability, with Copy JSON and Copy Context buttons. The header names who computed what, UTC generation time, cutoffs and totals. Jev supplied raw probabilities; the script computed sums, ordering and counts. The footer identifies the generator and links the sidecar and sources.

Differences from plan-anchor: two ranked reading lists replace an anchors-by-records grid; no status pills, pass/fail legend, Jev-authored prose or word-diff exception. A saved index is required because crosscheck results omit A and whole-B text; its original bytes and digest are preserved. Labels, proposals and owner replies are out: plan-anchor gets these from separate trace/proposal/approval inputs, not the generic report pattern. A rebuild does not load labels.md.

Ship `site/examples/crosscheck-report/` with a README, `inputs/` containing real sc-agent xc results and their saved index, JSON beside the rendered HTML, and a run.py offering one offline rebuild command. Source: the 2026-11-28 sc-agent run at revision `863d4eb0`, supplied under `~/.config/atm/share/sc-ai/crosscheck/`. A subset is allowed when the README names the records and explains why; probabilities remain unchanged. Follow plan-anchor's record-cleanup inputs/provenance pattern and judge-jev's existing example layout. Commit JSON and HTML side by side in the example, following judge-jev's layout; unlike plan-anchor, deployment does not need to regenerate the page. The report follows the release as patch 0.10.2 and does not block the current release.

### Rationale

Following the existing reporting pattern keeps placement, source retention and copy controls familiar. sc-compose owns escaping and render validation; judge-jev owns interpreting its result format. Saving exact inputs makes context traceable without rerunning a model or reading changed records. Two lists expose evidence without declaring defects.

### Consequences

**Positive:**

- Reports rebuild from saved inputs without Jev calls.
- The page preserves raw probabilities and identifies script-computed values.
- Configured placement and saved sources match the established reporting workflow.

**Negative:**

- The caller must retain the matching Raptor index; result JSON cannot reconstruct all context text.
- Large lists need many panel renders and produce large bundles.
- Display cutoffs hide lower-scored entries from the body; the sidecar and sources retain them.

### Alternatives Considered

#### Alternative 1: Copy plan-anchor's renderer and trace grid

**Description:**

Fork its script, templates and settings handling into judge-jev.

**Cons:**

- Copies drift from their shared source and import unrelated tracker/proposal behavior.

**Why Rejected:**

It violates the shared source rule and adds workflows this report does not need.

#### Alternative 2: Build HTML strings in Python

**Description:**

Build panels and the page directly in the report script.

**Cons:**

- Escaping and markup validation gain a second owner outside sc-compose.

**Why Rejected:**

The owner requested the sc-compose panel pattern, whose renderer owns markup.

#### Alternative 3: Rerun crosscheck while building the page

**Description:**

Ask Jev again during report generation.

**Cons:**

- A rebuild costs requests and can display different probabilities.

**Why Rejected:**

The report must rebuild from stored results without Jev calls.
