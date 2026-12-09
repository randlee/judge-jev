## REQ-JEV-0208: Audit append obligation

**Status:** Draft  

### Requirement Statement

**MUST statements:**

- The `audit` command MUST append one JSON object to `audit.jsonl` for every invocation.

### Rationale

The audit history supports inspection of command invocations.

### Success Criteria

**Acceptance Criteria:**

- [ ] Invoke `audit` twice; `audit.jsonl` contains two additional JSON objects.

---

