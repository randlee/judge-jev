# Requirement: The comparison subcommand reports an overlap score and a conflict answer for each pair

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0219: The comparison subcommand reports an overlap score and a conflict answer for each pair

**Status:** Proposed  

### Requirement Statement

Definitions: The *comparison subcommand*, *record A* and a *record B* are as in REQ-JEV-0218. A *pair* is record A with one record B. A pair's *overlap score* is Jev's probability of the answer yes to the pair's overlap question, from 0 to 1. A pair's *conflict answer* is the choice Jev gives to the pair's conflict question (none, A restricts B, B restricts A, or both) with that choice's probability. The *result* is the JSON that the comparison subcommand prints. A pair's *entry* is the object in the result that names the pair's record B and holds the pair's overlap score.

**MUST statements:**

- The result MUST hold one entry for each pair.
- Each pair's entry in the result MUST hold the pair's conflict answer.

### Rationale

The owner asked for an overlap flag with a score and a conflict flag. A score lets each consumer choose its own threshold, which matters because answers near a threshold change between runs. Naming the direction in the conflict answer shows which record restricts the other.

### Success Criteria

**Acceptance Criteria:**

- [ ] A run of the comparison subcommand on answer fixtures for one record A and two records B prints two entries, each with an overlap score between 0 and 1 and a conflict answer with its probability.

### Related Documents

**Architecture Decisions:**

- ADR-JEV-0010
