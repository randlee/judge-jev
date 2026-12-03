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
- The implements check MUST refuse a stale Raptor snapshot with INDEX.STALE.

### Rationale

An empty capture set differs from missing pointers and from malformed input. IMPLEMENTS.NO_MATCH names a query that needs repair. A record with no pointer row in Raptor is explicitly unjudged, not a pass. Arch-ai approved clock-free consumer freshness checks: imported source digests plus commit are compared before any request, and differences require regeneration. Rand closed Q14 as REPORT: Raptor reports stale and never deletes or rebuilds automatically.

### Success Criteria

**Acceptance Criteria:**

- [ ] Each item result identifies the record, statement or diagram edge, source location, selected-code paths/spans, run, yes/no verdict and finite confidence. The report includes the failed item identities and their gate outcomes; an all-yes aggregate cannot replace individual results. No free-text model explanation is part of an answer.
- [ ] Use the same gate policy and threshold semantics as quality, applied to corresponding item identities across exactly three runs. Default threshold is 0.6; report any explicitly selected threshold. Compute per-item median confidence and reject a failing yes/no path even when confident, following quality choice aggregation and comparability rules. A judged record passes only when every statement and every edge passes. A record without a pointer is reported as not judged and excluded from the judged-record gate totals; an invocation with no judged records has no passing implementation verdict. Missing, duplicate or incomparable item identities cannot produce pass. Replay fixed answers below, at and above threshold and a confident no; expected outcomes match the quality gate.
- [ ] Preflight covers the Raptor pointer rows, snapshot freshness, source reads, sitr extraction and every diagram parse before any model request. No pointer row for the selected record means no pointer/not judged; it does not prevent fresh, valid configured records from being judged. A missing --checkout mapping, missing checkout path or missing source file yields INPUT.MISSING, malformed pointer data, a bad query, invalid UTF-8, excess named captures for an exactly_one pointer or an unsupported diagram yields INPUT.MALFORMED, and zero named query captures for a pointer yields IMPLEMENTS.NO_MATCH. Diagram errors identify record, block and line. Other errors identify record, pointer and source field/path as applicable and include a corrective action. Any actual input error blocks all model requests for the invocation, including earlier valid records.
- [ ] Before any request, invoke raptor implements freshness --records-root <records-repo-path> with the selected --index <path> or --db <path>, as defined in Raptor REQ-RAP-0017. Raptor recomputes exactly its sources.toml selection plus pointer files and compares path/digest set and the records repository's working-tree HEAD with the stamp. The compared commit is the records repository HEAD, not the review's code revision or a --checkout code root. Map state=stale to INDEX.STALE, naming differing paths or repository/commit and instructing regenerate; return nonzero with zero model requests. Forward malformed/unreadable-input diagnostics as typed input refusals, never as fresh. judge-jev does not read or parse the source selection itself and does not regenerate the snapshot. No clocks or mtimes decide freshness; Q14 is CLOSED: Raptor reports stale and never deletes or rebuilds automatically.
- [ ] Deterministic fixtures stamp fixed paths/digests and commits. Test unchanged bytes with changed mtimes (fresh), changed bytes with identical mtimes (INDEX.STALE), added/removed selected files, commit change and equivalent DB/index inputs. Use os.utime for fixed timestamps and replayed answers; no sleep, wall-clock dependence or live model. Replay the Raptor freshness result through the read-only command boundary; assert stale errors name differences and say regenerate before the answer-provider sentinel is called. Assert the command uses the records repository HEAD even when the code checkout is at another review revision. Include excess captures for exactly_one to verify INPUT.MALFORMED before any model call.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.

- [Raptor implementation-pointer contracts](https://github.com/randlee/raptor/pull/106) REQ-RAP-0013 through REQ-RAP-0017, all Proposed; Q14 is CLOSED: REPORT stale, no automatic regeneration.
