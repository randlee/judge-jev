# Requirement: Check each Mermaid flowchart edge separately

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0229: Check each Mermaid flowchart edge separately

**Status:** Approved  

### Requirement Statement

**MUST statements:**

- For each diagram edge, the implements check MUST ask Jev one implements question over the selected code.
- The diagram parser MUST reject unsupported Mermaid forms before any model request.

### Rationale

A bounded syntax subset makes coverage explicit. Unrecognized syntax cannot silently disappear from the review; all parsed edges are judged independently even when the diagram has a shared destination or repeated connection.

### Success Criteria

**Acceptance Criteria:**

- [ ] A diagram edge is one explicit directed connection A --> B or A -->|label| B on its own line in a fenced mermaid flowchart block under an ADR. Identifiers match [A-Za-z_][A-Za-z0-9_]*. An endpoint may declare its display text inline as id["text"], as ADR-ABD-0003 does, or refer to a previously or subsequently declared identifier. Standalone id["text"] declarations are accepted. Quoted display text may contain punctuation and literal <br/>. Collect declarations before resolving endpoints; conflicting declarations are invalid.
- [ ] Accept flowchart TD, TB, BT, LR or RL headers, blank lines and %% whole-line comments. Skip style <declared-id> <nonempty-style-text> lines as presentation only. Ignore unconnected nodes. Refuse every other Mermaid form, including graph headers, subgraphs, chained/grouped edges, alternate arrow types, edge IDs, click directives, class directives, initialization directives, unquoted or alternate node shapes and multiple statements on a line. Refuse malformed labels, unknown endpoint references and blocks with no edges. INPUT.MALFORMED names the record, block and source line; no partial checking of a refused block.
- [ ] Each edge identity includes record id, Mermaid block ordinal and edge line ordinal, preserving duplicate connections as separate edges. Request text asks whether the code implements the edge exactly, with no added condition, action, message, call or fallback, and requires `no` when any code path does something no edge of the flowchart shows. The request carries the whole record, complete flowchart, exact edge, resolved endpoint display text, edge label and selected code. The answer contract is the typed yes/no choice and confidence from REQ-JEV-0228; each edge receives its own answer.
- [ ] ADR-ABD-0003 parses as ten edges: req->match, match->completed, match->returned, completed->evidence, evidence->plugin, plugin->closed, closed->inbox, inbox->accept1, returned->claim, claim->accept2. The future node is ignored and style plugin stroke-dasharray: 4 3 is skipped. Add A -->|label| B to a separate fixed example and verify the label reaches that edge request. ADRs without a Mermaid block have no edge questions; non-flowchart Mermaid blocks are refused.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0228
- REQ-JEV-0230
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.