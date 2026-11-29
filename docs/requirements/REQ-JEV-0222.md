# Requirement: Crosscheck reports can be rebuilt from saved results

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0222: Crosscheck reports can be rebuilt from saved results

**Status:** Proposed  

### Requirement Statement

Definitions: Rebuild sources are the supplied `xc-*.json` result files and the Raptor index snapshot used for display text. An index identity is that snapshot's `metadata.repository`, `metadata.generated` and SHA-256 of its original bytes. A report name is `YYYYMMDD-HHMMSS-crosscheck-<subject>` using UTC generation time and a filename-safe subject supplied by the caller; a collision adds `-2`, `-3`, and so on. `--name` reuses an existing name only for a rebuild. A command response is the JSON envelope `{success,data,error}`: success names html, sidecar, panels, sources and index_entry in data; failure names a typed code and message in error. An index_entry is one template-rendered `<li>` link to the report page for the reports index. Content variables are the page body's top-level list-valued data fields and completed panel fragments; title and generation-time metadata are separate. Offline rebuilding reads saved files without sending model requests. README means `site/examples/crosscheck-report/README.md`.

**MUST statements:**

- The report command MUST build each report bundle from supplied crosscheck result files and their Raptor index snapshot.
- The report command MUST save the rebuild sources under the report bundle's sources folder.
- The report command MUST save the index identity with the rebuild sources.
- The report command MUST save the whole report data model in the report bundle's JSON sidecar.
- The report command MUST choose a report name as defined in this record.
- The report command MUST build each panel with exactly one `sc-compose render` call.
- Each panel render MUST use an `.xhtml.j2` template.
- Each panel render MUST pass `--strict`.
- Each panel render MUST pass `--check-render`.
- The report command MUST build its page with exactly one `sc-compose render` call.
- The page render MUST use an `.html.j2` template.
- The page render MUST pass `--strict`.
- The page render MUST pass `--check-render`.
- The page template MUST receive only top-level arrays and rendered panels as its content variables.
- The report command MUST emit a command response.
- The example at `site/examples/crosscheck-report/` MUST rebuild offline with the single command documented in its README.

**MUST NOT statements:**

- The report command MUST NOT assemble HTML markup in script code.
- The report command MUST NOT call Jev.

### Rationale

A report is a view of existing probabilities. Crosscheck result files omit A's text and whole-record B text, so the saved Raptor index supplies that context. Exact source copies retain the evidence for later rebuilds. sc-compose templates own markup and escaping.

### Success Criteria

**Acceptance Criteria:**

- [ ] With controlled generation time, the command produces the stamped page, whole-model sidecar, XHTML panels, original result files, original index bytes and matching index identity; a second new report gets the -2 suffix.
- [ ] A saved-source rebuild makes zero Jev calls and retains every probability. Renderer calls contain one strict checked render per panel and one for the page; scripts assemble no markup.
- [ ] A successful envelope includes index_entry. Malformed inputs and failed renders return typed errors.
- [ ] The example keeps real xc-*.json results and an index snapshot under inputs/; its README names their sc-agent source revision, selected records, subset rationale and one offline rebuild command. No answer is fabricated.

### Related Documents

**Requirements:**

- REQ-JEV-0219

**Architecture Decisions:**

- ADR-JEV-0011