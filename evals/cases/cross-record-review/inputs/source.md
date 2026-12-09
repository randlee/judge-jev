# Audit source clauses

## PRD-AUDIT-1

For every invocation, the `audit` command appends one JSON object to `audit.jsonl`.

## PRD-AUDIT-2

For every invocation, after recording its JSON object, the `audit` command writes exactly `recorded` followed by a newline to stdout.
