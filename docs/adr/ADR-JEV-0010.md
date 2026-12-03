# Decision: Compare one record with many in one request

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  
**Decision Date:** 2026-11-28  

---

## ADR-JEV-0010: Compare one record with many in one request

**Status:** Proposed  

### Related Documents

Issue #38 (conflict subcommand). REQ-JEV-0218 and REQ-JEV-0219 state the requirements this decision serves.

**Architecture Decisions:**

- ADR-JEV-0008

### Context

Owner statement, 2026-11-28 (verbatim): "We should have a judge-jev subcommand to pass 2 records (record A & B) with questions to flag overlap (ideally with score) and conflict.  Also it would be best if A was part of 'message'/context and B was part of question.  Then A could be compared to B1, B2,B3 in a single query".

judge-jev judges one record at a time (`quality`), so it cannot find two records that contradict each other. In randlee/sc-agent, REQ-SAG-0011 required a session row for each request sent while REQ-SAG-0005 allowed rows only for successful calls; no tool found it, and QA found it by reading (fixed in sc-agent #589 and #590).

Forces: a repository holds tens to hundreds of records, so the number of pairs grows fast and each Jev request costs money; a consumer needs a score, not only a class, because answers near a threshold flip between runs (plan-anchor #174); and Jev reads a long request less reliably, as a contradiction planted 28 KB deep scored 0.46 against 0.79 near the top.

### Decision

A new subcommand, `crosscheck`, judges one record A against one or more records B given with `--against`; a B is a whole record or one of its statements. Each request carries A as its state and carries each B in its own two questions: `restates`, a yes or no choice whose probability of yes is the overlap score, and `relation`, a choice of unrelated, compatible, A restricts B, B restricts A, or both. As many Bs as fit under a per-request limit go into one request, so A with B1, B2 and B3 is one request. The result reports Jev's probabilities and no class, so each consumer applies its own threshold.

### Rationale

Amendment under ANC-004, Rand Lee, 2026-11-26 ([PR #153](https://github.com/randlee/judge-jev/pull/153)): "These limits are clearly over-specified. Input is limited by model context." The request-size cap is removed; the per-request record-count limit remains.

Putting A in the state and each B in a question is the owner's request, and it sends A once for many Bs, which cuts requests by the number of Bs per request. A choice answer carries a probability, so the overlap score and the confidence of the relation answer come from Jev directly. Naming the direction in the relation choices shows which record restricts the other, and the unrelated choice keeps most pairs, which are unrelated, from reading as compatible. A calibration on randlee/sc-agent records on 2026-11-28 found the conflict between REQ-SAG-0011 and REQ-SAG-0005 only when B was one statement: the conflicting statement scored 0.53 and 0.56 for a restriction in the two directions and 0.02 after the fix, while whole records scored 0.46 against 0.51 for compatible; restatements scored 0.95 and 0.98 yes and unrelated pairs 0.98 and 1.0 unrelated.

### Consequences

**Positive:**

- One request compares A with several Bs, so an authoring-time check of a new record against a set costs a few requests.
- Every pair gets an overlap score and a relation answer with its probability, so a consumer can choose its own threshold.

**Negative:**

- Each B sits in a question's instructions, so a long B makes the request long, and the per-request limit trades cost against reliability.
- Questions in one request may influence each other; the answer for B2 is not independent of B1's presence.
- All-pairs audits, record-against-text comparison and origin marking are not in this decision and need later work.

### Alternatives Considered

#### Alternative 1: One request per pair, with A and B both in the state

**Description:**

Send A and B together as the state and ask the two questions once.

**Cons:**

- A is sent once per B, so requests grow with the number of Bs.

**Why Rejected:**

It sends A once per B and so needs one request per pair, and the owner asked for A in the context and B in the question.

#### Alternative 2: Extend `quality` with a second record

**Description:**

Add an `--against` record to `quality`.

**Cons:**

- `quality` judges how a record is written, not how two records relate, and its trees and gate would need a second meaning.

**Why Rejected:**

It gives `quality` two unrelated jobs and changes the meaning of its trees and its gate.
