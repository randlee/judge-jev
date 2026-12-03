# Requirement: Report fix-run usage without inventing missing measurements

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0233: Report fix-run usage without inventing missing measurements

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- Each usage row in the quality report MUST show measured Jev usage.
- The quality report MUST show unavailable usage values as unknown.
- The quality report MUST identify each step that clears a failing record item.
- The quality report test MUST produce byte-identical report bundles from identical fixed inputs.

### Rationale

The old quality report only attached usage when log_root was recorded; current quality outputs carry log.run alone. The fallback fixes that path mismatch. Missing measurements cannot justify a zero-cost claim, so unknown is preserved per field and in totals. Tests use fixed input files and replayed answers, not live model behavior.

### Success Criteria

**Acceptance Criteria:**

- [ ] For each record item (a statement in a per-statement wave, or the whole ADR in a record-level wave) that fails in base or the end step, show the raw failing-run counts and the choices, criteria and confidences explaining them. Every step has the same three runs. Classify fixed when failures drop to zero, improved when there are fewer failing runs out of the same run count but some still fail, regressed when an item starts failing, and still fails otherwise. Show each middle step that independently clears a base failure; a lower confidence alone is not evidence that a step cleared a failing tree rule. Show newly unsure, still unsure and now confident answers separately. Compare raw counts, not proportions, and display each count out of three.
- [ ] Use each quality run envelope data.log.run to select the matching judge-jev log invocation. Select the log path in this precedence order: data.log.path if supplied; otherwise data.log.log_root with /logs/judge-jev.log.jsonl appended; otherwise the default ~/.sc-agent/logs/judge-jev.log.jsonl. Resolve a relative data.log.path against the reviewed repository root and a relative log_root against the fix-run folder, for reading only. Expand a leading ~ for reading only. Report the selected path as written, unexpanded, including the literal suffix for log_root; never report the resolved absolute temporary path. If the selected log cannot be read, its usage is unknown. A run file with only data.log.run therefore still uses the default; a log_root field is not required.
- [ ] From matching answer events in the selected invocation, count Jev requests and sum input_tokens and output_tokens from logged response usage. Ignore other run names. If a run name was reused, use its last complete invocation delimited by verdict events in file order, not a wall clock or modification time. Show partial trailing invocations as incomplete rather than mixing them into the completed run. Step totals aggregate its runs and show run counts and usage coverage.
- [ ] No readable log, no matching invocation, missing usage fields, malformed usage, incomplete invocation or absent run name means unknown for the affected measurement. The HTML displays unknown (a dash is permitted with a legend); the sidecar uses null with an explicit unknown/incomplete indication. Preserve separately known request counts and token fields. A known zero from a complete logged measurement remains zero. If any constituent run or usage field is unknown, do not show a partial sum as the complete step total: mark that total unknown and label any known subtotal and coverage.
- [ ] The named tests tests/sc-judge-jev/test_report.py::QualityReport::test_fixed_quality_bundle and test_log_run_only_usage use fixed env/text/run fixtures and controlled log paths. Render twice and compare the page, sidecar and panel byte for byte, with no current timestamp, random id, absolute temporary-path leak or filesystem enumeration dependency. A model-call sentinel fails any live request. Fixtures cover improved/regressed items, the clearing step, record diffs, one tab per question, 0.59 UNSURE versus 0.60 PASS, mixed/error runs, missing/malformed required files before rendering, data.log.run-only fallback, absent/partial usage, genuine zero and repeated run names, all three path-precedence cases, a relative log_root resolved from the fix-run folder, and unexpanded path reporting. No timing, sleeps, races or event-loop ordering. Implementation acceptance also requires the full repository suite green, including existing panel/stale checks. The renderer itself makes no model request; the sentinel applies to the complete rendering operation.

### Related Documents

**Requirements:**

- REQ-JEV-0232

**External References:**

- [Quality-report source branch](https://github.com/randlee/judge-jev/tree/c2469852aa18831dd09428ab09fc2a1270cdc7a4) quality mode only; check mode and old documentation changes excluded.