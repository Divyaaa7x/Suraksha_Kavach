# Database migration report

No migration is needed. These backend changes add no table, column or index, and the operations schema
version stays at 2. Actor tokens come from the environment and are not stored by the hub.

Existing rows are not re-validated: an approval already stored with a future `approved_at` remains and
still takes precedence, because the event log is append-only.

| Check | Result |
|---|---|
| Fresh database created by the test suite | PASS |
| Upgrade of a database from a real deployment | NOT RUN |
