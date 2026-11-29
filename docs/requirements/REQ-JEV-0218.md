# Requirement: A comparison request carries record A once and each record B in its own questions

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0218: A comparison request carries record A once and each record B in its own questions

**Status:** Approved  

### Requirement Statement

Definitions: A *record* is one REQ, NFR or ADR record in the Raptor index. The *comparison subcommand* is the `jev_judge.py` subcommand that ADR-JEV-0010 names. *Record A* is the one record that the comparison subcommand is asked to compare. A *record B* is each whole record, or each single statement of a record, that A is compared with. A *comparison request* is one request that the comparison subcommand sends to Jev. A comparison request's *state* is its `state` field. A record's *text* is its statements as the Raptor index gives them. A record B's *questions* are the two questions a comparison request asks about it: one about restatement and one about how the two relate.

**MUST statements:**

- The state of every comparison request MUST hold the text of record A.
- The text of each record B MUST be in the instructions of that record B's questions.

### Rationale

The owner asked that record A be the context of the request and that each record B be part of a question, so that one request compares A with several Bs. Sending A once per request, not once per B, cuts the number of requests by the number of Bs each request holds.

### Success Criteria

**Acceptance Criteria:**

- [ ] The comparison subcommand's `--dry-run` with one record A and three records B shows one request whose state holds A's text and whose six questions hold each B's text in exactly two questions.

### Related Documents

**Architecture Decisions:**

- ADR-JEV-0010
