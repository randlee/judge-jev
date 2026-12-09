## REQ-JEV-0204: Audit invocation history

**Status:** Draft  

### Requirement Statement

**MUST statements:**

- The `audit` command MUST append one JSON object to `audit.jsonl` for every invocation.

### Rationale

The audit history supports inspection of command invocations.

### Success Criteria

**Acceptance Criteria:**

- [ ] Invoke `audit` once; `audit.jsonl` contains one additional JSON object.

---

