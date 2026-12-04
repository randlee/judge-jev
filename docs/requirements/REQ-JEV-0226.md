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

- The quality median gate MUST accept a borderline gating median as passing confidence.
- The gate report MUST flag each borderline gating median for human review.

**MUST NOT statements:**

- A question used only for routing MUST NOT gate.

- The shipped REQ and NFR gate trees MUST NOT ask `term`.

### Rationale

Proposed amendment under Rand’s borderline ruling (c), approved 2026-12-03 at 17:48 and relayed by arch-ai at 17:50: medians near the threshold pass with a flag for a human look. This changes the confidence decision, not the model’s answer choices, routing-only exclusion, comparability checks or failing-verdict policy. The borderline band includes its lower edge and excludes its upper edge.

Proposed amendment under Rand Q36 (2026-12-03 14:56), option (b): ask a routing question, then ask the question group selected by that answer. Rand ruled: "We don't need high confidence on questions that are only used for routing." The sc-runtime evidence reported `obligations` medians of 0.27–0.59 even though P('1') was the top answer in 3/3 runs. Chance-corrected confidence is (P - 1/k)/(1 - 1/k); at k=4, meeting 0.6 requires P >= 0.70. That confidence threshold rejects useful routing answers. `obligations` remains asked and its highest-probability choice selects the single-obligation or `joined_by` group, without a confidence requirement. Source: Rand Q36 in the shared sc-ai rulings-1120.md, 14:56 entry; sc-runtime evidence summarized in jj-lead's Q36 records brief (2026-12-03).

Rand Lee ruled on issue #170 on 2026-12-02 to remove `term` from the gate. Jev answers `term` at about 0.63 P(yes) for a statement with project terms, whatever the author supplies, so a well-defined record cannot pass it reliably. Definitions in an attached definitions file still help the other questions and the diagnostics, so the authoring guidance from #171 stays. The wording of `obligations`, `checkable` and `joined_by` is unchanged from issue #137.

### Success Criteria

**Acceptance Criteria:**

- [ ] `quality-req.json`, `quality-nfr.json`, `quality-req.ttl` and `quality-nfr.ttl` have no `term` question and no path rule on `term`.
- [ ] In both shipped REQ and NFR JSON/Turtle trees, `obligations` remains asked with unchanged question wording and choices. Its highest-probability choice selects the single-obligation group for `1`, or the `joined_by` group for `2`, `3` or `4+`; no routing-confidence threshold decides that selection or fails the statement.
- [ ] Only `checkable`, and `joined_by` when asked, count toward the statement verdict and the 0.6 gate threshold. Report routing answers and their confidence as evidence, but exclude them from gating answers, lowest gating confidence, and low-confidence gate failures. A routing-only answer never directly fails a statement.
- [ ] Deterministic fixtures supply fixed answers for both REQ and NFR trees: low-confidence `1` still selects the single group, low-confidence `2`/`3`/`4+` still select `joined_by`, and passing non-routing answers reach `yes` regardless of routing confidence. Include routing confidence below 0.6 and 0.0. Failing `checkable`, or a failing `joined_by` when asked, still fails. Assert group selection, verdict, and gate summary from controlled inputs without live models, clocks, sleeps or scheduling assumptions.
- [ ] For each gating answer, let m be its three-run median confidence and t the reported threshold (default 0.6, or the explicit --threshold). Borderline means t - 0.05 <= m < t + 0.05: lower edge inclusive, upper edge exclusive. At t=0.6 it is exactly 0.55 <= m < 0.65. A borderline median passes the confidence check, including medians below t. m < t - 0.05 fails confidence; m >= t + 0.05 passes confidence without a borderline flag. Compare original numeric values without rounding before classification.
- [ ] The gate report exposes borderline=true on each borderline gating answer, with statement/question identity, median, applied threshold and band edges, and a human-review indication. Record-level borderline=true means at least one gating answer is borderline; report this even if some other gate condition fails. Non-borderline answers have borderline=false. A borderline flag is informational and never makes the gate fail, triggers a refusal or requires approval to pass. Routing-only and diagnostic answers do not contribute borderline flags. Preserve lowest gating median as measured rather than clamping it to the threshold.
- [ ] Overall pass still requires comparable complete runs, the existing passing-verdict aggregation and no confidence failure on any gating answer. Borderline confidence never repairs a failing verdict, malformed/missing data or incomparable record text. Existing gate process-exit semantics remain unchanged.
- [ ] Deterministic fixtures supply complete comparable three-run answer maps with passing verdicts and fixed gating medians at threshold 0.6: 0.549 => fail, borderline=false; 0.55 => pass, borderline=true; 0.60 => pass, borderline=true; 0.649 => pass, borderline=true; 0.65 => pass, borderline=false. Assert exact answer-level and record-level flags, median/band fields and pass/fail. Include a nondefault threshold with the same relative band, a failing verdict with borderline confidence, one borderline plus one below-band answer, and excluded routing/diagnostic medians. Use controlled answer fixtures, never live models, clocks, sleeps, load or request arrival order.
- [ ] `d_term_kind` stays in wave 1 as a diagnostic that no path rule reads.

### Related Documents

**Requirements:**

- REQ-JEV-0101
