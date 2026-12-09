# Requirement: Render a fix-run quality report

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-12-02  
**Last Updated:** 2026-12-02  
**Owner:** Rand Lee  

---

## REQ-JEV-0232: Render a fix-run quality report

**Status:** Proposed  

### Requirement Statement

**MUST statements:**

- For an invalid fix-run folder, the quality report renderer MUST return a typed input error.
- The quality report renderer MUST validate the fix-run folder before rendering.
- The quality report renderer MUST render one report bundle for the fix-run folder.
- The quality report MUST label a passing result with an answer below 0.6 as UNSURE.

### Rationale

Authors need to inspect what a fix changed and which measured step helped, without running Jev again. The fix-run report uses one per-record panel design shared with the quality panels, preserving the edit/fault presentation without changing Approved REQ-JEV-0225. This is reuse of presentation templates rather than a new architecture, so no ADR is needed. Only quality mode is covered; there is no check-command report in this proposal.

### Success Criteria

**Acceptance Criteria:**

- [ ] The input is one .sc/judge-jev/fix/<ID> directory. Required files: env with nonempty ID, KIND (req, nfr or adr) and F (record source path), original.md, current.md and the three base-r1.json, base-r2.json and base-r3.json files. Run filenames are <v>-r<N>.json with a nonempty step name v and N equal to 1, 2 or 3. base is first, middle steps are in natural name order (c2 before c10), and final is last. Every step has exactly three run files, one for each N; a missing required run file is INPUT.MISSING. Optional <v>.md files supply candidate text. Read env as key=value data without executing a shell.
- [ ] Each successful run is a quality output JSON envelope with exactly one result for env.ID, its waves, verdict and answers. A valid error envelope is an error row, not a successful verdict. Missing folder or required file, including a missing base-r<N>.json run, returns INPUT.MISSING identifying the path. Malformed env, invalid UTF-8/JSON, an invalid run shape, another record id, an invalid confidence returns INPUT.MALFORMED identifying the file and field. Missing optional usage logs are handled as unknown, not as folder errors. Preflight validates every required input before any sc-compose call or output-file write.
- [ ] The report bundle is <out>/<name>.html, <out>/<name>.json and a record XHTML panel in <out>/<name>/. sc-compose renders the panel and enclosing page. The sidecar holds the same record, steps, answers, statuses, changes and usage values as the page in machine-readable form. The fix-run report uses one per-record panel design shared with the quality panels; Approved REQ-JEV-0225 is unchanged; it includes the original-to-current record-section diff and one tab per question, with base, middle-step and final confidences and their answer choices. Escape record content and parse panel/page as well-formed XHTML.
- [ ] Compare base against final; if final is absent, use the last middle step (or base when alone), explicitly naming that fallback and that the fix is unfinished. Display each step and run separately. Result labels are a closed mapping over the selected end-step runs: PASS when all end-step verdicts are yes and every end-step answer is at least 0.6; UNSURE when all end-step verdicts are yes and any end-step answer is below 0.6; FAIL otherwise, including any no verdict, mixed verdicts or an error run. Show the cause of FAIL. Exactly 0.6 is confident. UNSURE is a reporting label and does not change the quality gate or make the diagnostic term answer a gate.

### Related Documents

**Requirements:**

- REQ-JEV-0233

**External References:**

- [Quality-report source branch](https://github.com/randlee/judge-jev/tree/c2469852aa18831dd09428ab09fc2a1270cdc7a4) quality mode only; check mode and old documentation changes excluded.