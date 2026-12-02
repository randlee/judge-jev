# Requirement: Ask whether selected code meets each record statement

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0228: Ask whether selected code meets each record statement

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- The implements check MUST ask Jev one meets question for each selected statement over the selected code.
- The meets question MUST accept only a typed yes-or-no answer.

### Rationale

A single record-level verdict can hide which obligation the implementation misses. Statement-level questions keep failures actionable and separate normative prose from the diagram edge check.

### Success Criteria

**Acceptance Criteria:**

- [ ] For REQ and NFR records, selected statements are the imported MUST and MUST NOT entries, in source order. For an ADR, selected statements are each nonempty paragraph and each list item in Decision, including its subsections, excluding headings and Mermaid blocks. Preserve each item as one unit; do not split prose at punctuation. Assign stable identities from record id, source location and ordinal, so repeated text remains separately identifiable.
- [ ] The question is "Does this code meet this record statement?" Input contains the complete record, the exact selected statement and the extracted code with path/span provenance. For N statements, each run produces N separately keyed answers; neither an aggregate record question nor a diagram verdict substitutes for any statement question.
- [ ] Allowed answer choices are yes and no, with finite confidence between 0 and 1 for the selected choice. Free-text explanations are neither requested nor accepted. A malformed model answer is a typed model-response failure, never a yes verdict; use the existing JEV response-error envelope. Verify the request and answer contract with replayed typed answers for REQ, NFR and ADR records.

### Related Documents

**Requirements:**

- REQ-JEV-0227
- REQ-JEV-0229
- REQ-JEV-0230
- REQ-JEV-0231

**External References:**

- [atm-bd first case, PR #39](https://github.com/randlee/atm-bd/pull/39) ADR-ABD-0003 and REQ-ABD-0009 through REQ-ABD-0017.