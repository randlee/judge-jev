# Requirement: The comparison subcommand reports an overlap score and a conflict answer for each pair

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0219: The comparison subcommand reports an overlap score and a conflict answer for each pair

**Status:** Approved  

### Requirement Statement

Definitions: The *comparison subcommand*, *record A* and a *record B* are as in REQ-JEV-0218. A *pair* is record A with one record B. A pair's *overlap score* is Jev's probability of the answer yes to the pair's restatement question, from 0 to 1. A pair's *relation answer* is Jev's probability for each choice of the pair's relation question: unrelated, compatible, A restricts B, B restricts A, or both. The *result* is the JSON that the comparison subcommand prints. A pair's *entry* is the object in the result that names record A, the pair's record B and, when that record B is one statement, the statement's index and text, and that holds the pair's overlap score. A *class* is a label derived from a probability by a threshold.

**MUST statements:**

- The result MUST hold one entry for each pair.
- Each pair's entry in the result MUST hold the pair's relation answer.

**MUST NOT statements:**

- An entry MUST NOT hold a class.

### Rationale

The owner asked for an overlap flag with a score and a conflict flag. Probabilities without a class let each consumer choose its own threshold, which matters because answers near a threshold change between runs (plan-anchor #174). Naming the direction in the relation answer shows which record restricts the other, and the unrelated choice separates the many unrelated pairs from compatible ones.

### Success Criteria

**Acceptance Criteria:**

- [ ] A run of the comparison subcommand on answer fixtures for one record A and two records B prints two entries, each with an overlap score between 0 and 1, a probability for each relation choice, and no class.

### Related Documents

**Architecture Decisions:**

- ADR-JEV-0010
