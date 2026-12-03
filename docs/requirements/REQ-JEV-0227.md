# Requirement: Attach sitr code queries to records

**Status:** Approved  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0227: Attach sitr code queries to records

**Status:** Approved  

### Requirement Statement

**MUST statements:**

- For each selected record with a pointer file, the implements check MUST load its code pointer.
- The implements check MUST reject a pointer file whose record field differs from its filename stem.
- The implements check MUST extract the selected code by running the code pointer through sitr.

### Rationale

Rand places committed code queries in the owning repository's .raptor/ folder. One TOML file per record makes the association visible without extending record text or Raptor fields. Cross-repository checkout mappings live in a separate .raptor/repos.toml, leaving Raptor-owned sources.toml unchanged. This supersedes the earlier external Turtle attachment proposal; no ADR is needed for the owner-directed layout. The operation remains a review-time check during QA, phase-end review and final PR review, separate from diagram or documentation generation.

### Success Criteria

**Acceptance Criteria:**

- [ ] Discover exactly .raptor/implements/<RECORD-ID>.toml beneath the reviewed record repository root. Nothing except one pointer TOML file per record belongs in that directory. Required fields are record (the exact record id string), language (a nonblank sitr language string), files (a nonempty array of distinct nonblank path strings) and query (a nonblank sitr query string); repo is an optional nonblank repository-name string. The record field must equal the filename stem. A mismatch, malformed TOML, unknown field or invalid field type/cardinality returns INPUT.MALFORMED identifying the file and field before a model request. One canonical filename per record replaces duplicate Turtle-binding validation.
- [ ] When repo is absent or names the record repository, resolve files against that repository root. Otherwise resolve the name through the [repos] table of .raptor/repos.toml: each name maps to a relative checkout path interpreted from the record repository root. A name with no entry or a checkout path that does not exist returns INPUT.MISSING naming the pointer, repo and missing mapping or path. A missing repos.toml is INPUT.MISSING only when an external name needs resolution. A malformed mapping file returns INPUT.MALFORMED. Do not read or change .raptor/sources.toml for checkout lookup.
- [ ] For each files path in lexical order, read UTF-8 text from the resolved code checkout and invoke the existing sitr query(language, source, query). Here source is file content, not its path. Concatenate nonempty captures in source-path and source-position order, preserving repository, path and source spans for traceability. Resolve and read code at the revision supplied for that checkout by the review; do not fetch or switch revisions implicitly. Reject absolute files paths, .. components and paths escaping the resolved code checkout. Checkout mappings may name sibling checkouts (for example ../atm-bd); files remain contained within the mapped root. A fixed two-file case proves both captures reach the judging input.
- [ ] A record with no pointer file is reported with an explicit no-pointer/not-judged status, regardless of its Proposed status; do not issue a meets question or edge question for it and do not treat it as a passing judgment. An existing pointer file with a missing source file or an unreadable file returns INPUT.MISSING. Invalid UTF-8, an invalid sitr query or unsafe files path returns INPUT.MALFORMED before a model request. Empty extraction is handled by REQ-JEV-0230.
- [ ] Test .raptor/implements/REQ-ABD-0009.toml with record="REQ-ABD-0009", language="python", files=["python/atm_bd/close.py"] and a fixed query. Omit repo, name the current repository, then name an external atm-bd checkout via [repos] atm-bd="../atm-bd". Verify each resolution. Set record="REQ-ABD-0010" without renaming the file and verify INPUT.MALFORMED. Omit the pointer entirely and verify no-pointer/not-judged with zero model requests for that record.

### Related Documents

**Requirements:**

- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0230
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.