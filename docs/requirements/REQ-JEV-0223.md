# Requirement: Crosscheck reports present two probability reading lists

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0223: Crosscheck reports present two probability reading lists

**Status:** Proposed  

### Requirement Statement

Definitions: A restriction sum is an entry's `A restricts B` probability plus its `B restricts A` probability plus its `both` probability. The restriction reading list contains entries whose restriction sum is at least `--restriction-cutoff` (default 0.6), sorted by descending sum. The overlap reading list contains entries whose `overlap_p` is at least `--overlap-cutoff` (default 0.9), sorted by descending overlap_p. Both cutoffs are in [0,1]; ties use item id, partner id and statement index. These are display cutoffs, not judgments of correctness. A panel's context text is A's whole text and B's selected statement text, or whole text for a whole-record B. Header totals are the count of distinct record ids across all entries, total entries, sum of the input files' request counts, and entries shown in each reading list.

**MUST statements:**

- The report page MUST show the restriction reading list.
- The report page MUST show the overlap reading list.
- Each panel MUST show its entry's context text.
- Each panel MUST show its entry's unchanged `overlap_p`.
- Each panel MUST show its entry's five unchanged relation probabilities.
- Each panel MUST provide a Copy JSON button for its panel data.
- Each panel MUST provide a Copy Context button for its context text.
- The report page's header MUST show its title.
- The report page's header MUST identify the values Jev supplied.
- The report page's header MUST identify the values the script computed.
- The report page's header MUST show the UTC generation time.
- The report page's header MUST show the restriction display cutoff.
- The report page's header MUST show the overlap display cutoff.
- The report page's header MUST show the header totals.
- The report page MUST label Jev's probabilities as raw model probabilities.
- The report page MUST describe its display cutoffs as a reading aid.

**MUST NOT statements:**

- The report page MUST NOT assign a class to an entry.
- The report page MUST NOT display a pass/fail status.

### Rationale

The owner needs to read likely restrictions and restatements without treating a display cutoff as a quality gate. The script computes restriction sums, ordering and counts; Jev supplies the raw probabilities. REQ-JEV-0219 forbids classes.

### Success Criteria

**Acceptance Criteria:**

- [ ] Entries below, equal to and above each cutoff produce the defined sorted lists; an entry can appear in both lists. Changing one flag changes only its list's membership.
- [ ] Panels preserve original probabilities and display A/B context and both copy buttons. The header identifies what Jev supplied and what the script computed, generation time, cutoffs and all totals.
- [ ] The supplied sc-agent audit shows 42 distinct records, 6,437 entries and 916 requests before display filtering; no class or pass/fail status appears.

### Related Documents

**Requirements:**

- REQ-JEV-0219

**Architecture Decisions:**

- ADR-JEV-0011