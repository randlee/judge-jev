# Requirement: Report and gate implementation judgments after preflight

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0230: Report and gate implementation judgments after preflight

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- The implements check MUST report a typed verdict for every judged item.
- The implements check MUST decide pass or fail using the three-run median gate.
- The implements check MUST complete preflight before any model request.

### Rationale

An empty extraction is different from missing configuration and from malformed input: IMPLEMENTS.NO_MATCH makes a stale or over-narrow query actionable. Full preflight avoids spending model calls on an invocation that cannot check every requested item. Gate behavior is reused from quality rather than inventing another pass threshold.

### Success Criteria

**Acceptance Criteria:**

- [ ] Each item result identifies the record, statement or diagram edge, source location, selected-code paths/spans, run, yes/no verdict and finite confidence. The report includes the failed item identities and their gate outcomes; an all-yes aggregate cannot replace individual results. No free-text model explanation is part of an answer.
- [ ] Use the same gate policy and threshold semantics as quality, applied to corresponding item identities across exactly three runs. Default threshold is 0.6; report any explicitly selected threshold. Compute per-item median confidence and reject a failing yes/no path even when confident, following quality choice aggregation and comparability rules. A record passes only when every statement and every edge passes. Missing, duplicate or incomparable item identities cannot produce pass. Replay fixed answers below, at and above threshold and a confident no; expected outcomes match the quality gate.
- [ ] Preflight covers all selected records, pointer shapes, source reads, sitr extraction and all diagram parsing. A record without a pointer yields INPUT.MISSING identifying the record and expected pointer location. A query with zero nonempty captures across all source files yields the new IMPLEMENTS.NO_MATCH error identifying the record, pointer and source paths. A malformed or unsupported diagram yields INPUT.MALFORMED identifying the record, block and offending line. Each error includes an actionable correction and results in zero model requests for the entire invocation, including earlier valid records. Other pointer failures follow REQ-JEV-0227.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.