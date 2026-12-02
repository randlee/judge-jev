# Requirement: The REQ and NFR quality gate does not ask term

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0226: The REQ and NFR quality gate does not ask term

**Status:** Approved  

### Requirement Statement

**MUST statements:**

- The shipped REQ and NFR gate trees MUST gate a statement only on `obligations`, `checkable` and `joined_by`.

**MUST NOT statements:**

- The shipped REQ and NFR gate trees MUST NOT ask `term`.

### Rationale

Rand Lee ruled on issue #170 on 2026-12-02 to remove `term` from the gate. Jev answers `term` at about 0.63 P(yes) for a statement with project terms, whatever the author supplies, so a well-defined record cannot pass it reliably. Definitions in an attached definitions file still help the other questions and the diagnostics, so the authoring guidance from #171 stays. The wording of `obligations`, `checkable` and `joined_by` is unchanged from issue #137.

### Success Criteria

**Acceptance Criteria:**

- [ ] `quality-req.json`, `quality-nfr.json`, `quality-req.ttl` and `quality-nfr.ttl` have no `term` question and no path rule on `term`.
- [ ] A statement whose `obligations`, `checkable` and `joined_by` answers pass reaches the `yes` verdict with no `term` answer.
- [ ] `d_term_kind` stays in wave 1 as a diagnostic that no path rule reads.

### Related Documents

**Requirements:**

- REQ-JEV-0101
