# Requirement: Attach sitr code queries to records

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0227: Attach sitr code queries to records

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- For each selected record, the implements check MUST load its code pointer.
- The implements check MUST reject multiple code pointers bound to the same record.
- The implements check MUST extract the selected code by running the code pointer through sitr.

### Rationale

External record attachments already bind repository-owned data without extending Raptor record fields. Code queries change with code and are review inputs, so a separate *.implements.ttl with its own shapes is the straightforward choice. It keeps code queries out of definition bodies and avoids weakening the closed definitions shapes; no ADR is needed. This is review-time checking during QA, phase-end review and final PR review, separate from diagram or documentation generation.

### Success Criteria

**Acceptance Criteria:**

- [ ] Discover .sc/judge-jev/*.implements.ttl beneath the reviewed repository root; use the separate namespace urn:judge-jev:implements# (prefix ji). A pointer is an IRI subject typed ji:CodePointer with exactly one ji:record IRI, one nonblank ji:language string, one nonblank ji:query string and one or more distinct ji:source repository-relative path strings. ji:record is the exact metadata.repository plus # plus record id. Reject duplicate record bindings, unknown predicates, untyped subjects and invalid cardinality/type using the pointer shapes; definitions shapes remain unchanged.
- [ ] For each source path in lexical order, read UTF-8 text at the reviewed revision and invoke the existing sitr query(language, source, query). Here source is file content, not the path. Concatenate nonempty captures in source-path and source-position order, preserving path and source spans for traceability. All queries and paths belong to that revision; reject absolute paths, .. components and paths resolving outside the reviewed root. A fixed two-file case proves both captures reach the judging input.
- [ ] An attachment for urn:raptor:repo:atm-bd#ADR-ABD-0003 binds only that record. A second record has its own pointer even if query and paths are identical. An unreadable file produces INPUT.MISSING; malformed Turtle, invalid pointer shape, invalid sitr query or unsafe source path produces INPUT.MALFORMED before a model request. Empty extraction is handled by REQ-JEV-0230.

### Related Documents

**Requirements:**

- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0230
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.