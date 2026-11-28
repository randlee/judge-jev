# Requirement: The comparison subcommand can count its requests without calling Jev

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0220: The comparison subcommand can count its requests without calling Jev

**Status:** Proposed  

### Requirement Statement

Definitions: The *comparison subcommand*, *record A*, a *record B* and a *comparison request* are as in REQ-JEV-0218, and a *pair* is as in REQ-JEV-0219. A *dry run* is a run of the comparison subcommand with `--dry-run`. A dry run's *counts* are the number of pairs and the number of comparison requests that the same run without `--dry-run` would send. The *shipped question set* is the question file the judge-jev skill installs for the comparison subcommand. A *question file* is a JSON file of Jev questions, given with `--questions <file>`.

**MUST statements:**

- A dry run MUST print its counts.
- When a question file is given, the comparison subcommand MUST ask its questions in place of the shipped question set.

**MUST NOT statements:**

- A dry run MUST NOT send any request to Jev.

### Rationale

Comparing many records costs one Jev call per comparison request, so a user needs the counts before paying for a run. A question file lets a team adjust the wording after calibration without a new release, as `quality` and `check` already allow.

### Success Criteria

**Acceptance Criteria:**

- [ ] A dry run with one record A and three records B prints the pair count 3 and the request count, and its log shows no Jev call.
- [ ] A run on answer fixtures with a question file sends that file's questions.

### Related Documents

**Architecture Decisions:**

- ADR-JEV-0010
