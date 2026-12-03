# Requirement: The REQ and NFR quality gate uses only non-routing questions

**Status:** Proposed
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-03
**Owner:** Rand Lee  

---

## REQ-JEV-0226: The REQ and NFR quality gate uses only non-routing questions

**Status:** Proposed

### Requirement Statement

**MUST statements:**

- The shipped REQ and NFR gate trees MUST gate a statement only on non-routing questions (`checkable`, and `joined_by` when it is asked).

**MUST NOT statements:**

- A question used only for routing MUST NOT gate.

- The shipped REQ and NFR gate trees MUST NOT ask `term`.

### Rationale

Proposed amendment under Rand Q36 (2026-12-03 14:56), option (b): ask a routing question, then ask the question group selected by that answer. Rand ruled: "We don't need high confidence on questions that are only used for routing." The sc-runtime evidence reported `obligations` medians of 0.27–0.59 even though P('1') was the top answer in 3/3 runs. Chance-corrected confidence is (P - 1/k)/(1 - 1/k); at k=4, meeting 0.6 requires P >= 0.70. That confidence threshold rejects useful routing answers. `obligations` remains asked and its highest-probability choice selects the single-obligation or `joined_by` group, without a confidence requirement. Source: Rand Q36 in the shared sc-ai rulings-1120.md, 14:56 entry; sc-runtime evidence summarized in jj-lead's Q36 records brief (2026-12-03).

Rand Lee ruled on issue #170 on 2026-12-02 to remove `term` from the gate. Jev answers `term` at about 0.63 P(yes) for a statement with project terms, whatever the author supplies, so a well-defined record cannot pass it reliably. Definitions in an attached definitions file still help the other questions and the diagnostics, so the authoring guidance from #171 stays. The wording of `obligations`, `checkable` and `joined_by` is unchanged from issue #137.

### Success Criteria

**Acceptance Criteria:**

- [ ] `quality-req.json`, `quality-nfr.json`, `quality-req.ttl` and `quality-nfr.ttl` have no `term` question and no path rule on `term`.
- [ ] In both shipped REQ and NFR JSON/Turtle trees, `obligations` remains asked with unchanged question wording and choices. Its highest-probability choice selects the single-obligation group for `1`, or the `joined_by` group for `2`, `3` or `4+`; no routing-confidence threshold decides that selection or fails the statement.
- [ ] Only `checkable`, and `joined_by` when asked, count toward the statement verdict and the 0.6 gate threshold. Report routing answers and their confidence as evidence, but exclude them from gating answers, lowest gating confidence, and low-confidence gate failures. A routing-only answer never directly fails a statement.
- [ ] Deterministic fixtures supply fixed answers for both REQ and NFR trees: low-confidence `1` still selects the single group, low-confidence `2`/`3`/`4+` still select `joined_by`, and passing non-routing answers reach `yes` regardless of routing confidence. Include routing confidence below 0.6 and 0.0. Failing `checkable`, or a failing `joined_by` when asked, still fails. Assert group selection, verdict, and gate summary from controlled inputs without live models, clocks, sleeps or scheduling assumptions.
- [ ] `d_term_kind` stays in wave 1 as a diagnostic that no path rule reads.

### Related Documents

**Requirements:**

- REQ-JEV-0101
