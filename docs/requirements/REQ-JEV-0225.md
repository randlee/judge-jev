# Requirement: Render quality panels from trees and record changes

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-01  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0225: Render quality panels from trees and record changes

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- Each tree panel MUST show every check from its shipped quality tree.
- Each tree panel MUST show the verdict of every reachable path through its shipped quality tree.
- Before rendering, the quality panel renderer MUST reject each invalid --changes file with a typed input error.
- The quality panel renderer MUST make zero model requests.
- The stale-check test MUST fail when committed quality panels in site/examples/quality-panels/ differ byte for byte from a fresh render using templates/quality-panels/examples/.

### Rationale

Proposed amendment: the per-record change panel is one shared design used by the quality panels and the fix-run quality report (REQ-JEV-0232). Reusing presentation templates keeps the same edit/fault view without a separate structural decision.

Readers need to see the checks actually used and the fault behind each record edit. Repository templates in templates/quality-panels/ are dev tooling, not installed; no runtime consumer needs them, so an additional architecture decision is unnecessary. The hexide #6 hexide-reviewing report follows the same sc-compose pattern: separate XHTML panels wrapped by a report page, checked offline with fixed JSON input. Reuse that composition and well-formedness check. Its review findings, report archive, copy buttons and reply workflow do not describe quality trees or record changes and are outside this requirement.

### Success Criteria

**Acceptance Criteria:**

- [ ] The per-record panel is one shared design used by both scripts/render_quality_panels.py and the fix-run quality report. A fixed record/change fixture rendered through both entry points has the same record-change content and presentation; report-specific charts and navigation may wrap or extend the shared panel. A change to the shared design is verified against both entry points.

- [ ] Run scripts/render_quality_panels.py <out-dir> writes tree-req.panel.xhtml, tree-nfr.panel.xhtml, tree-adr.panel.xhtml and index.html. Each supplied --changes file adds fix-<record.id>.panel.xhtml. With no --changes option, the three sc-agent fixtures templates/quality-panels/examples/REQ-SAG-0702.json, templates/quality-panels/examples/NFR-SAG-0004.json and templates/quality-panels/examples/ADR-SAG-0018.json are used; --changes with no files produces only tree panels and the page. Check rendering uses sc-compose and records zero model requests.
- [ ] Each tree panel shows every check in its shipped assets/questions/quality-<kind>.json: its question instructions after the input-context preamble, answer choices and meanings, order and routing, plus diagnostic questions distinguished from deciding checks. Every reachable path shows its conditions and verdict, distinguishing a question not asked from an answer not used. The panel identifies the tree source and SHA-256 digest. An independent traversal of every answer combination matches exactly one displayed path and verdict; a changed rule or hand-edited verdict is detected.
- [ ] Each record-change panel shows record identity, kind, repository, revisions and evidence; the overall before/after result and summary; and each edit location, check, fault, before/after values and meaning. Ordered text segments show additions with ins and deletions with del. Separate additions name their destination section. When supplied, the named fault, its author and answer share, note and comparison bar appear.
- [ ] Every --changes file is a UTF-8 JSON object. Required objects: record, result; required array: edits. All record fields id, kind, kind_label, title, repo, from, to, evidence are strings; kind is req, nfr or adr. All result fields before, after, summary are strings. Each edits entry is an object requiring string fields where, check_id, check_label, fault, before, after, meaning. Optional string fields bar, note, named, named_by, named_share default to empty strings. Optional arrays segments and added default to empty arrays. Each segment requires t (same, ins or del) and string text; each addition requires string to and text. Empty strings are permitted, including named when nothing was named; empty edits is permitted. Additional object fields are ignored.
- [ ] A file that cannot be read returns INPUT.MISSING. Invalid UTF-8, invalid JSON, a wrong field type, a missing required field or an invalid enum returns INPUT.MALFORMED identifying the input file and offending field or parse location, with a corrective message and a nonzero exit, rather than a traceback. An invalid file prevents rendering from starting, including when another supplied file is valid.
- [ ] The report page wraps every rendered panel in well-formed XHTML with a title, introductory text, navigation links to its panels and footer. Tree panels form one group; record-change panels form another when present. Fixed input tests parse every panel and page, and verify every requested record is represented.
- [ ] The named test tests/sc-judge-jev/test_quality_panels.py::QualityPanels::test_committed_panels_match_fresh_render renders the three committed fixtures in templates/quality-panels/examples/ and shipped trees to a temporary directory using fixed inputs, then compares the committed quality panels in site/examples/quality-panels/ with the fresh output byte for byte. Changing a committed panel, template, example, label or tree without refreshing the panels fails this test. The check calls no model and depends on no clock, sleep, race or event-loop scheduling.

### Test Strategy

Offline fixed-input rendering, exhaustive answer combinations and comparison with committed output; live quality judging checks this record separately.

### Related Documents

**External References:**

- [Original implementation, PR #152](https://github.com/randlee/judge-jev/pull/152) commit a7b1fc09995fe898803760a2c52030f824bca03b.
- [Reuse review, hexide #6](https://github.com/randlee/hexide/pull/6) docs/design/hexide-review.md, section 2.