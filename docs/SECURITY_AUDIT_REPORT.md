# API security review

A code review with in-process hostile-input probes of the hub API. It is **not** a penetration test:
no network scanning, TLS, host, Android or load testing was done.

## Actor authorisation

Commander and supervisor actions (mission create, commander/supervisor transitions, observation verify,
demo approval, warning import) no longer trust a named `actor_id`.

- `KAVACH_ACTOR_TOKENS=demo-commander-01=<token>,demo-supervisor-01=<token>` set: the matching
  `X-Kavach-Actor-Token` header is required, on every machine. Tokens: 32+ ASCII characters, distinct
  from each other and from the hub token. A new APPROVAL sent to `/v1/events`, `/v1/approvals` or
  `/v1/sync/batch` also needs the supervisor token, because the demo signing key is public.
- Not set (local demo): those actions work only from the hub machine (loopback peer, loopback `Host`,
  same origin), including new APPROVAL events on the signed-event routes. `/v1/health` reports `actor_auth` as `tokens` or `local-only`.

The dashboard asks for a token when the hub demands one and keeps it in `sessionStorage`.

## Checks

| Area | Result | Notes |
|---|---|---|
| Authorisation on privileged operations | PASS | `tests/test_ops_security.py` |
| Authorisation on responder operations and reads | FAIL | R2, R3 |
| SQL construction | PASS | Values are parameterised; probe strings returned 403/404. Reviewed by reading. |
| Path traversal on `/static` | PASS | Two encoded probes returned 404 |
| SSRF | PASS | By reading: `source_url` is stored, never fetched or rendered as a link |
| Oversized and deeply nested payloads | PASS | 413 above 512 KiB, 400/rejected for nesting, batch capped at 100 |
| Replay / reused ids | PASS | Identical retry is a duplicate; changed content rejected |
| Timestamps | PASS | Approvals more than 15 minutes ahead are rejected; inspection time must equal the signed time |
| Secrets in git | PASS | Pattern search of tracked files and history file names found none. Demo key seeds are public by design (R1). |
| Personal data in logs | FAIL (low) | R7 |
| Dependency vulnerabilities (`pip-audit` 2.10.1) | PASS | No known vulnerabilities in `server/requirements.txt` or `tests/e2e/requirements.txt` on the run date |

## Fixed

| Severity | Issue |
|---|---|
| High | Naming a supervisor `actor_id` was enough to verify an observation and have the hub sign it |
| High | A far-future `approved_at` would outrank every later approval |
| Medium | HTTP callers could claim the server-only `system` role, or set SUBMITTED/VERIFIED/REJECTED directly, skipping the inspection |
| Medium | Inspection `observed_at` could differ from the signed observation |
| Low | Non-text warning identifiers caused HTTP 500 |

## Open

| ID | Severity | Risk and reproduction |
|---|---|---|
| R1 | High | Demo signing keys derive from public strings in `pack.py` and are in the pack trust list. New approvals are no longer accepted from the network on the key alone (see the follow-up below), but observations and other signed events still are, and anyone on the hub machine or holding the supervisor token can sign. With demo mode off the pack still trusts these keys. |
| R2 | High | Responder identity is self-declared: POST receipts, field-responder transitions or observations naming `demo-responder-01`. Android sends no per-responder secret. |
| R3 | High without `KAVACH_HUB_TOKEN` | All reads and signed-event writes are unauthenticated. With it, any holder can read every mission and observation, including positions (`GET /v1/ops/missions?responder_id=<other>`), and that GET records FORWARDED. |
| R4 | High off a trusted LAN | No TLS: hub and actor tokens travel in clear text. |
| R5 | Medium | Local-only trust includes every local user and process. A reverse proxy that rewrites `Host` to loopback would grant it to remote callers; set actor tokens behind any proxy. |
| R6 | Medium | No rate limits or paging. Repeated signed events grow `/v1/events` and status computation without bound; route computation is CPU heavy. |
| R7 | Low | Uvicorn access logs include `responder_id` and map viewport coordinates in query strings. |
| R8 | Medium | `OperationsStore` and parts of `Hub` read one shared SQLite connection without a lock. Not reproduced. |
| R9 | Low | `/openapi.json` is served (behind the hub token when set). The dashboard token prompt shows the typed text. |

## Needed before production

Per-person enrolled identities with private keys generated on the device; a pack trust list without
demo keys; key expiry, revocation and rotation; authentication for responders and role-scoped reads;
TLS; rate limiting; an audit log of refused attempts. There is deliberately no self-registration.

## Pre-merge review follow-up (30 November 2026)
FIXED: without `KAVACH_ACTOR_TOKENS`, `/v1/events`, `/v1/approvals` and `/v1/sync/batch` accepted a new approval signed with the public demo supervisor key from any network client. New approvals now need the hub machine, or the supervisor token when configured. Regression test: `test_remote_client_cannot_submit_a_new_signed_approval_without_tokens`. This replaces any earlier statement in this report that the issue is open. Still open: a same-machine reverse proxy makes requests look local, so proxied hubs must set actor tokens.
