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

- The implements check MUST load code pointers only from Raptor's database or produced index.
- The implements check MUST reject invalid Raptor pointer data with a typed input error.
- The implements check MUST extract the selected code by running each pointer's named capture through sitr at the review's revision.

### Rationale

Raptor owns record and pointer formats. Consumers read imported pointers through its SQLite database or JSON index, so future storage changes do not create another source parser. Raptor alone parses docs/ and .raptor/; judge-jev reads code files through sitr at the revision supplied for review. Arch-ai confirmed this boundary and approved the committed verified_record_hash baseline on 2 Dec. Raptor REQ-RAP-0013/0014 govern pointer file format and import; REQ-RAP-0015/0016 govern matches and validation. This explicitly supersedes the earlier judge-jev-owned TOML layout. All amendments remain Proposed.

### Success Criteria

**Acceptance Criteria:**

- [ ] Read implementation_pointers rows from the selected Raptor SQLite database or its produced JSON index, following Raptor REQ-RAP-0013 and REQ-RAP-0014. Rows include id, record_id, repo_id, path_glob, language, query, capture, expect, kind and import/hash provenance. Many rows may target the same record, including rows from different repositories; this is valid and no longer a duplicate-pointer refusal. The source TOML format, verified_record_hash, identity resolution and pointer-field validation belong to Raptor, not judge-jev.
- [ ] Never parse Markdown under docs/ or pointer/configuration TOML under .raptor/ to obtain records or pointer rows. Obtain record/pointer data only through Raptor. For INDEX.STALE, call the read-only Raptor freshness subcommand in REQ-RAP-0017 rather than enumerating or hashing record/pointer sources in judge-jev. Code files are read by judge-jev at each repository's review-supplied revision, not by a new pointer-source parser.
- [ ] The review supplies each code checkout through a repeated --checkout <repo_id>=<path> argument, where repo_id is the pointer row's repository URN and path is the code checkout root. A row whose repo_id has no supplied checkout yields INPUT.MISSING naming that repo_id; a missing checkout path is also INPUT.MISSING. Checkout resolution is judge-jev's concern; Raptor supplies no repository inventory. For each pointer row, expand path_glob per the Raptor contract, invoke sitr with language, source-file text and query, and judge only the named capture in capture. Ignore helper captures. Preserve repo_id, pointer id, kind, file and byte spans in selected-code provenance, ordered by repository, path and span. Every pointer retains its separate expect check: zero named captures is IMPLEMENTS.NO_MATCH; more than one named capture for exactly_one is INPUT.MALFORMED. at_least_one accepts any positive count. No implicit fetch or checkout switch is permitted.
- [ ] Refuse malformed/invalid Raptor pointer data, invalid UTF-8 or a bad query with INPUT.MALFORMED. Refuse an unresolvable repository, missing checkout or missing source file with INPUT.MISSING. Name the record, pointer id and offending field or path with a remedy. Finish preflight before any model request. Freshness refusals follow REQ-JEV-0230. A record with no pointer row in Raptor is reported as no pointer/not judged, makes no meets or edge question and never counts as passing.
- [ ] Deterministic conformance tests consume equivalent fixed Raptor DB and index fixtures with two rows for one record and a row from another repository. Use fixed code commits with helper and named captures and both expect/kind values; assert only named captures and their provenance enter the judging request. Test missing rows, malformed rows, missing checkout/file and zero/ambiguous captures. Test two explicit --checkout mappings, a missing mapping naming its repo_id, and distinct records/code roots. A source-parser sentinel fails any judge-jev attempt to read docs/ or .raptor/; the Raptor freshness process owns those reads. Fixed answer replay makes no live model request.

### Related Documents

**Requirements:**

- REQ-JEV-0228
- REQ-JEV-0229
- REQ-JEV-0230
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.

- [Raptor implementation-pointer contracts](https://github.com/randlee/raptor/pull/106) REQ-RAP-0013 through REQ-RAP-0017, all Proposed; Q14 is CLOSED: REPORT stale, no automatic regeneration.
