# Requirement: A compare request carries record A once and each record B in its own questions

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0218: A compare request carries record A once and each record B in its own questions

**Status:** Proposed  

### Requirement Statement

Definitions: A *record* is one REQ, NFR or ADR record in the Raptor index. *Record A* is the one record that `jev_judge.py compare` is asked to compare. A *record B* is each record that A is compared with. A *compare request* is one request that `compare` sends to Jev. A compare request's *state* is its `state` field. A record's *text* is its statements as the Raptor index gives them. A record B's *questions* are the two questions a compare request asks about it: one about overlap and one about conflict.

**MUST statements:**

- The state of every compare request MUST hold the text of record A.
- The text of each record B MUST be in the instructions of that record B's questions.

### Rationale

The owner asked that record A be the context of the request and that each record B be part of a question, so that one request compares A with several Bs. Sending A once per request, not once per B, cuts the number of requests by the number of Bs each request holds.

### Success Criteria

**Acceptance Criteria:**

- [ ] `compare --dry-run` with one record A and three records B shows one request whose state holds A's text and whose six questions hold each B's text in exactly two questions.

### Related Documents

**Architecture Decisions:**

- ADR-JEV-0010
