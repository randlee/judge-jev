# Requirement: Crosscheck reports use the configured reports folder

**Status:** Proposed  
**Version:** 0.1.0  
**Created:** 2026-11-28  
**Last Updated:** 2026-11-28  
**Owner:** Rand Lee  

---

## REQ-JEV-0221: Crosscheck reports use the configured reports folder

**Status:** Proposed  

### Requirement Statement

Definitions: The settings file is the nearest `.sc/judge-jev/settings.yaml` found by judge-jev's existing settings lookup. Its base folder is the parent of `.sc/`; when no settings file exists, the base folder is the repository root given to the report command. A configured reports folder is the non-empty relative path in the settings file's `reports_dir` key.

**MUST statements:**

- When neither `--out` nor a configured reports folder is given, the report command MUST write its report bundle under `site/reports/judge-jev` relative to the base folder.
- When a configured reports folder is given without `--out`, the report command MUST write its report bundle under that folder relative to the base folder.
- The settings command `judge_jev_settings.py set reports_dir <folder>` MUST store `<folder>` as the settings file's `reports_dir` value.
- Setting `reports_dir` MUST preserve the settings file's other keys.
- When `--out <folder>` is given, the report command MUST write its report bundle under `<folder>`.

### Rationale

Reports belong in the configured website folder. A committed setting keeps repeated runs in one place. An explicit --out is reserved for a folder the owner named, following plan-anchor's HTML reporting guidelines.

### Success Criteria

**Acceptance Criteria:**

- [ ] With no reports_dir or --out, a controlled run writes below <repository>/site/reports/judge-jev; with reports_dir: site/review in <base>/.sc/judge-jev/settings.yaml, it writes below <base>/site/review.
- [ ] Setting reports_dir retains allow_remote_judge. An explicit owner-named --out takes precedence over reports_dir.

### Related Documents

**Requirements:**

- REQ-JEV-0219

**Architecture Decisions:**

- ADR-JEV-0011
