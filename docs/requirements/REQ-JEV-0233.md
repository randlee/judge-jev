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

- [ ] For each record item (a statement in a per-statement wave, or the whole ADR in a record-level wave), show the base and end-step failing-run counts and the choices, criteria and confidences explaining them. Classify fixed when failures drop to zero, improved when fewer runs fail but some still do, regressed when an item starts failing, and still fails otherwise. Show each middle step that independently clears a base failure; a lower confidence alone is not evidence that a step cleared a failing tree rule. Show newly unsure, still unsure and now confident answers separately. Compare proportions when step run counts differ, and display the raw numerator/denominator.
- [ ] Use each quality run envelope data.log.run to select the matching judge-jev log invocation. An explicit data.log.path names the log file; resolve relative paths from the reviewed repository root. For historical run files, data.log.log_root points to a root containing logs/judge-jev.log.jsonl. When neither path field is present, read the default ~/.sc-agent/logs/judge-jev.log.jsonl. A run file with only data.log.run therefore still has a log lookup path. Report which log path was used. Do not require a log_root field to enable lookup.
- [ ] From matching answer events in the selected invocation, count Jev requests and sum input_tokens and output_tokens from logged response usage. Ignore other run names. If a run name was reused, use its last complete invocation delimited by verdict events in file order, not a wall clock or modification time. Show partial trailing invocations as incomplete rather than mixing them into the completed run. Step totals aggregate its runs and show run counts and usage coverage.
- [ ] No readable log, no matching invocation, missing usage fields, malformed usage, incomplete invocation or absent run name means unknown for the affected measurement. The HTML displays unknown (a dash is permitted with a legend); the sidecar uses null with an explicit unknown/incomplete indication. Preserve separately known request counts and token fields. A known zero from a complete logged measurement remains zero. If any constituent run or usage field is unknown, do not show a partial sum as the complete step total: mark that total unknown and label any known subtotal and coverage.
- [ ] The named tests tests/sc-judge-jev/test_report.py::QualityReport::test_fixed_quality_bundle and test_log_run_only_usage use fixed env/text/run fixtures and controlled log paths. Render twice and compare the page, sidecar and panel byte for byte, with no current timestamp, random id, absolute temporary-path leak or filesystem enumeration dependency. A model-call sentinel fails any live request. Fixtures cover improved/regressed items, the clearing step, record diffs, one tab per question, 0.59 UNSURE versus 0.60 PASS, mixed/error runs, missing/malformed required files before rendering, data.log.run-only fallback, absent/partial usage, genuine zero and repeated run names. No timing, sleeps, races or event-loop ordering. Implementation acceptance also requires the full repository suite green, including existing panel/stale checks. The renderer itself makes no model request; the sentinel applies to the complete rendering operation.

### Related Documents

**Requirements:**

- REQ-JEV-0225
- REQ-JEV-0232

**External References:**

- [Quality-report source branch](https://github.com/randlee/judge-jev/tree/c2469852aa18831dd09428ab09fc2a1270cdc7a4) quality mode only; check mode and old documentation changes excluded.