# Requirement: Verify implementation checks with replayed close-hook fixtures

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0231: Verify implementation checks with replayed close-hook fixtures

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- The implementation replay test MUST reproduce the expected item verdicts from the close-hook fixture set.
- The implementation replay test MUST fail the missing-edge fixture on its omitted edge.

### Rationale

The close-hook ADR is the first real edge-by-edge case. Fixed extraction fixtures and keyed replay answers make the contract deterministic; live model accuracy is outside this regression test.

### Success Criteria

**Acceptance Criteria:**

- [ ] The named test tests/sc-judge-jev/test_implements.py::ImplementationReplay::test_close_hook_items uses a version-pinned copy of atm-bd PR #39 docs/atm-bd/adr/ADR-ABD-0003.md from docs/abd-close-dev, its ten-edge Mermaid block, representative REQ-ABD-0009 through REQ-ABD-0017 statement fixtures, fixed implementation source files and matching Raptor pointer rows. Record the source commit and content digests when the fixture is captured. Do not fetch moving branches during tests or modify atm-bd.
- [ ] The fixture set carries complete per-statement and per-edge answer maps for three runs. Feed them through the same request-to-answer boundary as live checking. Assert exact request payloads (including queried code), item identities, per-item verdicts, median gate values and final pass/fail. A missing answer is a test failure; answers are keyed by item identity rather than request arrival order.
- [ ] The named test tests/sc-judge-jev/test_implements.py::ImplementationReplay::test_missing_inbox_edge uses a source variant lacking the closed->inbox transition. Replay no with confidence 0.95 for that edge in each run and yes with confidence 0.95 for every other edge. Assert that the edge request actually includes the source variant, that closed->inbox alone fails among edge verdicts, and that the record fails. This checks extraction, edge mapping and gate plumbing; replay does not establish that a live model detects semantic omissions.
- [ ] Install a model-call sentinel that fails on any live request. All test inputs, sitr queries and answer maps are fixed; run logic through controlled inputs without sleeps, clocks, races, load assumptions or event-loop ordering. Include no-pointer, no-match and unsupported-diagram cases proving zero answer-provider calls.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0230

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.