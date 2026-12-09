## ADR-JEV-0004: Audit output has no persistent file

**Status:** Draft  

### Context

The `audit` command must expose invocation information without storing invocation history in `audit.jsonl`.

### Decision

For every invocation, the `audit` command MUST NOT append any JSON object to `audit.jsonl`.

### Rationale

The command's owner chose to avoid a persistent invocation history.

### Consequences

**Positive:**

- Invocation information needs no persistent audit storage.

**Negative:**

- A later invocation cannot inspect earlier invocation history.

### Alternatives Considered

#### Alternative 1: Append invocation history

**Description:** Append one JSON object to `audit.jsonl` for every invocation.

**Why Rejected:** The command's owner chose to avoid persistent invocation history.

---

