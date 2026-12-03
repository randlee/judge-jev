# Size-cap record comparison

Baseline: develop commit d4cbbaa (the branch base); three live runs, gate 0.6. PR: fixed-3-r1/r2/r3, three live runs, gate 0.6. Statement numbers shift after deletions and splits, so unchanged statements are matched by normalized full text.

| Record | Baseline s | PR s | Check | Baseline median | PR median | Scope |
|---|---:|---:|---|---:|---:|---|
| REQ-JEV-0208 | 2 | 2 | joined_by | 0.92 (and-list) | 0.82 (and-list) | unchanged; escalation |
| REQ-JEV-0208 | 3 | 3 | joined_by | 0.78 (none) | 0.29 (none) | unchanged; escalation |
| REQ-JEV-0208 | 3 | 3 | obligations | 0.39 (2) | 0.71 (2) | unchanged; escalation |
| REQ-JEV-0208 | 16 | 15 | checkable | 0.92 (yes) | 1.0 (yes) | touched; repaired |
| REQ-JEV-0208 | 16 | 15 | obligations | 0.27 (3) | 0.79 (1) | touched; repaired |
| REQ-JEV-0208 | 16 | 16 | checkable | 0.92 (yes) | 1.0 (yes) | touched; repaired |
| REQ-JEV-0208 | 16 | 16 | obligations | 0.27 (3) | 0.89 (1) | touched; repaired |
| REQ-JEV-0208 | 16 | 17 | checkable | 0.92 (yes) | 1.0 (yes) | touched; repaired |
| REQ-JEV-0208 | 16 | 17 | obligations | 0.27 (3) | 0.96 (1) | touched; repaired |
| REQ-JEV-0208 | 18 | 19 | joined_by | 0.84 (obligation+rationale) | 0.86 (obligation+rationale) | unchanged; escalation |
| REQ-JEV-0208 | 18 | 19 | obligations | 0.41 (2) | 0.45 (2) | unchanged; escalation |
| REQ-JEV-0208 | 20 | 21 | joined_by | 0.41 (none) | 0.65 (none) | unchanged; escalation |
| REQ-JEV-0210 | 2 | 2 | obligations | 0.27 (1) | 0.36 (1) | unchanged; escalation |
| REQ-JEV-0210 | 3 | 3 | obligations | 0.51 (1) | 0.79 (1) | unchanged; escalation |
| REQ-JEV-0210 | 9 | 9 | checkable | 0.96 (yes) | 0.98 (yes) | touched; repaired |
| REQ-JEV-0210 | 9 | 9 | obligations | 0.36 (3) | 0.96 (1) | touched; repaired |
| REQ-JEV-0210 | 9 | 10 | checkable | 0.96 (yes) | 0.98 (yes) | touched; repaired |
| REQ-JEV-0210 | 9 | 10 | obligations | 0.36 (3) | 0.96 (1) | touched; repaired |
| REQ-JEV-0211 | 1 | 1 | obligations | 0.21 (2) | 0.21 (2) | unchanged; escalation |
| REQ-JEV-0212 | 1 | 1 | obligations | 0.51 (1) | 0.53 (1) | unchanged; escalation |
| REQ-JEV-0212 | 2 | 2 | obligations | 0.53 (1) | 0.43 (1) | unchanged; escalation |

All touched statements pass their gating checks. Full-record gate remains 2 passed / 4 failed because unchanged statements remain below threshold or take a failing tree path. They have not been reworded.

## Statements

- REQ-JEV-0208 s2: `judge-jev batch`, `judge-jev compare-definition` and `judge-jev drift` MUST accept `--dry-run`.
- REQ-JEV-0208 s3: A dry run MUST compose every request with no Jev call.
- REQ-JEV-0208 s15: For an unresolved requested record id, a dry run MUST return a typed error.
- REQ-JEV-0208 s16: For an unresolved location, a dry run MUST return a typed error.
- REQ-JEV-0208 s17: For a render failure, a dry run MUST return a typed error.
- REQ-JEV-0208 s19: A dry run MUST NOT send a request through sc-agent's client, so it writes no session-log row.
- REQ-JEV-0208 s21: A dry run MUST NOT write a result, wave or verdict event to the sc-observability logger.
- REQ-JEV-0210 s2: `judge-jev validate` MUST take one input-kind flag with that file: `--tree` (quality tree), `--questions` (question set), `--answers` (answers file), `--index` (Raptor import index) or `--requests` (batch request stream).
- REQ-JEV-0210 s3: `judge-jev validate` MUST check the file with the model `judge-jev` applies to that input kind before its first Jev request (ADR-JEV-0005).
- REQ-JEV-0210 s9: The answers-file envelope MUST reject a non-string `__error__` value.
- REQ-JEV-0210 s10: For an object containing `__error__`, the answers-file envelope MUST reject additional keys.
- REQ-JEV-0211 s1: For every input, every `judge-jev` command MUST print exactly one JSON object.
- REQ-JEV-0212 s1: A definition MUST be attachable to a record alone, or to a record and one location under evaluation.
- REQ-JEV-0212 s2: A request about a record MUST carry, in its state next to the record, only the definitions attached to that record alone, plus those attached to that record and the request's location.
