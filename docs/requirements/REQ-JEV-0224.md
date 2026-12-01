# Requirement: Consumers can attach shared definitions from a separate file

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-30  
**Last Updated:** 2026-11-30  
**Owner:** Rand Lee  

---

## REQ-JEV-0224: Consumers can attach shared definitions from a separate file

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- The definitions loader MUST accept a `jj:Attachment` whose only definition link is `jj:definition`.
- The definitions loader MUST resolve each `jj:definition` against all loaded definitions files.
- The definitions loader MUST combine attachment links by the union rule.
- For an unresolved `jj:definition`, the definitions loader MUST return `DEFINITIONS.NOT_FOUND`.
- The definitions loader MUST enforce `AllSubjectsShaped` separately on each definitions file.
- Doctor MUST check attachment links with the same resolution rules as the definitions loader.
- Doctor MUST determine `DEFINITION.UNATTACHED` warnings from the combined attachment links.
- For an attachment IRI declared in two loaded definitions files, the definitions loader MUST return `DEFINITIONS.INVALID`.

**MUST NOT statements:**

- With an unresolved `jj:definition`, judge-jev MUST NOT send a Jev request.

### Rationale

A consumer can use a provider's definition without changing the provider file or copying its definition body. Checking files separately preserves the closed-file rule. Resolving their links together avoids false missing-definition and unused-definition diagnostics.

### Success Criteria

**Acceptance Criteria:**

- [ ] Load provider.definitions.ttl containing one jj:Definition with no jj:attachedTo for the consumer attachment, and consumer.definitions.ttl containing only a jj:Attachment with jj:definition naming it. The matching request carries the provider body once, including when the file order is reversed. Neither file is edited.
- [ ] A missing provider file or a misspelled definition IRI produces DEFINITIONS.NOT_FOUND naming the consumer file, attachment and missing IRI, with zero Jev requests. Loading the provider file resolves the reference; no file is fetched implicitly.
- [ ] Accept an attachment linked only through jj:attachedTo, only through jj:definition, or both. The same pair linked both ways yields one binding; distinct targets yield all bindings, including several legacy incoming links.
- [ ] Reject multiple jj:definition values, a literal or blank-node jj:definition value, an attachment with neither form of link, and an untyped subject. Reject a provider IRI used as a subject in the consumer file without its required local class and properties.
- [ ] Record-only attachments reach every request about that record; a jj:location limits the attachment to that exact location. Body digests, request ordering and duplicate-definition rejection remain unchanged.
- [ ] Doctor checks the same two-file cases without calling Jev. An unresolved reference is an error with code DEFINITIONS.NOT_FOUND and exit 2; a definition reached only through a consumer link has no DEFINITION.UNATTACHED warning. Existing record, location and source warnings remain warnings.
- [ ] Declare the same attachment IRI in two loaded files, with identical or different properties. Both the definitions loader and doctor return DEFINITIONS.INVALID identifying the IRI and both files; judging makes zero Jev requests and doctor exits 2. Distinct consumer-owned prefixes, such as urn:judge-jev:attachment:consumer-a/bead and urn:judge-jev:attachment:consumer-b/bead, avoid the collision. Blank-node attachment identities remain local to their files.

### Related Documents

**Requirements:**

- REQ-JEV-0212
- REQ-JEV-0215

**Architecture Decisions:**

- ADR-JEV-0008
- ADR-JEV-0009
- ADR-JEV-0012
