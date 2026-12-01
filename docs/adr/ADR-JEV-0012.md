# Decision: Resolve consumer attachment links across loaded definitions files

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-30  
**Last Updated:** 2026-11-30  
**Owner:** Rand Lee  
**Decision Date:** 2026-11-30  

---

## ADR-JEV-0012: Resolve consumer attachment links across loaded definitions files

**Status:** Proposed  

### Related Documents

**Requirements:**

- REQ-JEV-0224

**Architecture Decisions:**

- ADR-JEV-0008
- ADR-JEV-0009

### Context

Issue #166 reports that hexide-bd needs to attach shared provider definitions to consumer records. The provider must not enumerate its consumers. A consumer file that adds `<definition> jj:attachedTo <attachment>` makes the provider IRI a subject without a local definition body. The supplied refusal rejects three such subjects under `AllSubjectsShaped`. Copying the bodies would violate ADR-JEV-0009. The forces are provider independence, compatibility with existing attachments, and preserving validation of each closed file.

### Decision

Extend ADR-JEV-0008 with `jj:definition` on `jj:Attachment`. Keep `jj:attachedTo` supported. A consumer definitions file can contain only attachments: each has its existing `jj:record`, optional `jj:location`, and the new property naming a provider definition. The provider body remains in its own file. A consumer attachment with only `jj:definition` as its definition link is valid without any `jj:attachedTo` for that attachment in the provider file. Its existing `jj:record` and optional `jj:location` still apply.

Validate each file first, then resolve attachment references against the complete set of loaded definitions files. `jj:definition` is optional and has at most one IRI value. An attachment needs at least one incoming `jj:attachedTo` or one `jj:definition`. Resolve by exact IRI equality, independently of file order. Repeated `--definitions` files form the loaded set; when no explicit files are given, use existing definitions discovery. Do not fetch or search for additional provider files.

Use the union rule for links in both directions. When both forms name the same pair, retain one binding. When they name different definitions, retain all bindings. Several incoming `jj:attachedTo` links remain valid. Preserve record/location matching, definition-body digests, ordering and the rule that two files cannot declare the same definition IRI.

Refuse an attachment IRI declared in two loaded files with `DEFINITIONS.INVALID`, even if the declarations have identical properties. The error names the attachment IRI and both files. Judging refuses the collision before any Jev request; doctor reports the same error and exits 2. Consumers mint attachment IRIs under their own repository prefix, for example `urn:judge-jev:attachment:<repo>/...`, where `<repo>` identifies the consumer repository. This is a naming convention to avoid collisions; the loader enforces uniqueness across loaded files, not that prefix spelling. Blank-node attachment identities remain local to each file.

An unresolved `jj:definition` is `DEFINITIONS.NOT_FOUND`, naming the file, attachment and target IRI and advising the caller to load the provider file or correct the IRI. Normal commands refuse it before any Jev request. Doctor reports it as an error and exits 2. Malformed properties and attachments with neither form of link remain `DEFINITIONS.INVALID`.

Keep `AllSubjectsShaped` and the class checks within each file. Extend the closed attachment shape only for `jj:definition`; do not merge files before those checks. Doctor uses the same cross-file resolver, and computes `DEFINITION.UNATTACHED` warnings after links have been combined. A provider definition reached by a consumer attachment is attached even without a local `jj:attachedTo`. Other record, location and source warnings retain their existing severity. This is a patch-release addition; implementation follows this records-only proposal.

### Rationale

Placing the reference on the consumer attachment avoids making the provider IRI a subject in the consumer file. Resolving after all files are loaded permits forward references without weakening local structural validation. Union preserves the existing ability to share one attachment among definitions and avoids an arbitrary precedence rule. One resolver gives doctor and judging commands the same interpretation.

### Consequences

**Positive:**

- Consumers reuse a provider definition without copying its body or editing the provider file.
- Existing jj:attachedTo files retain their meaning.
- Missing providers are diagnosed before judging, and doctor does not falsely label consumer-reached definitions as unused.

**Negative:**

- The loader needs a second phase to resolve references after local file validation.
- Callers must load every provider file they reference; discovery does not search other repositories.
- An attachment with different targets in the two link forms applies to all of them, so authors must inspect both directions when reviewing links.
- Consumers must coordinate attachment IRI prefixes; duplicate declarations across loaded files are errors even when their properties agree.

### Alternatives Considered

#### Alternative 1: Copy provider definitions into the consumer file

**Description:**

Keep the current loader and duplicate each needed body beside its attachment.

**Cons:**

- Copies can drift and duplicate definition IRIs are already rejected across files.

**Why Rejected:**

It violates ADR-JEV-0009 and makes the consumer maintain provider content.

#### Alternative 2: Merge files before applying the closed-file checks

**Description:**

Allow a consumer file to place jj:attachedTo on a provider subject, then validate their merged graph.

**Cons:**

- A file can then rely on another file to supply its required subject class and body.

**Why Rejected:**

The owner explicitly requires AllSubjectsShaped to remain unchanged within each file.

#### Alternative 3: Choose one direction when an attachment is linked both ways

**Description:**

Prefer the new link, or reject different targets.

**Cons:**

- Precedence can discard an existing attachment link; rejection would prohibit an otherwise valid shared attachment.

**Why Rejected:**

Union preserves existing links without introducing precedence or a new conflict error.

### Implementation

**Code Examples:**

Consumer file `consumer.definitions.ttl` (illustrative syntax, not loaded by the current release):

```turtle
@prefix jj: <urn:judge-jev:ontology#> .
<urn:judge-jev:attachment:consumer/bead> a jj:Attachment ;
    jj:definition <urn:judge-jev:definition:bead> ;
    jj:record <urn:raptor:repo:consumer#REQ-CONS-0001> .
```

Load this file together with the provider definitions file using repeated `--definitions` options. The provider needs no jj:attachedTo for this consumer attachment and retains its existing bead definition; the consumer neither declares that IRI as a subject nor copies its body.
