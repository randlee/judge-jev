# Requirement: Report and gate implementation judgments after preflight

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0230: Report and gate implementation judgments after preflight

**Status:** Approved  

### Requirement Statement

**MUST statements:**

- The implements check MUST report a typed verdict for every judged item.
- The implements check MUST decide pass or fail using the three-run median gate.
- The implements check MUST complete preflight before any model request.

### Rationale

An empty extraction is different from missing configuration and from malformed input: IMPLEMENTS.NO_MATCH makes a stale or over-narrow query actionable. A record without a pointer is explicitly unjudged, rather than a preflight error or a passing result. Full preflight avoids spending model calls when a configured record has invalid inputs. Gate behavior is reused from quality rather than inventing another pass threshold.

### Success Criteria

**Acceptance Criteria:**

- [ ] Each item result identifies the record, statement or diagram edge, source location, selected-code paths/spans, run, yes/no verdict and finite confidence. The report includes the failed item identities and their gate outcomes; an all-yes aggregate cannot replace individual results. No free-text model explanation is part of an answer.
- [ ] Use the same gate policy and threshold semantics as quality, applied to corresponding item identities across exactly three runs. Default threshold is 0.6; report any explicitly selected threshold. Compute per-item median confidence and reject a failing yes/no path even when confident, following quality choice aggregation and comparability rules. A judged record passes only when every statement and every edge passes. A record without a pointer is reported as not judged and excluded from the judged-record gate totals; an invocation with no judged records has no passing implementation verdict. Missing, duplicate or incomparable item identities cannot produce pass. Replay fixed answers below, at and above threshold and a confident no; expected outcomes match the quality gate.
- [ ] Preflight covers all selected records, pointer-file validation, source reads, sitr extraction and all diagram parsing. A record without .raptor/implements/<RECORD-ID>.toml is reported as no pointer and not judged; it makes no model request and does not prevent valid configured records from being judged. An unresolvable external repo name or missing checkout yields INPUT.MISSING as specified by REQ-JEV-0227. A query with zero nonempty captures across all source files yields the new IMPLEMENTS.NO_MATCH error identifying the record, pointer and source paths. A malformed or unsupported diagram yields INPUT.MALFORMED identifying the record, block and offending line. Each error includes an actionable correction and results in zero model requests for the entire invocation, including earlier valid records. Other pointer failures follow REQ-JEV-0227.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.