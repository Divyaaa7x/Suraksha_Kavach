# Backend changes

1. **CI Python job.** `shapely>=2.0` added to `server/requirements.txt`; `tests/test_osm_builder.py`
   exercises build-script geometry that imports it.
2. **Observation retry.** An identical resend to `POST /v1/ops/missions/{id}/observations` now returns
   200 with the stored row and `hub_event_status: duplicate`, which `LanSync.kt` treats as synced.
   Different content under the same id is rejected (422); a new observation after submission is still 409.
3. **Actor proof.** `KAVACH_ACTOR_TOKENS`, or hub-machine-only privileged actions when unset. See
   `SECURITY_AUDIT_REPORT.md`.

Also: server-only roles and inspection states are refused over HTTP; future-dated approvals and
mismatched inspection times are rejected; retrying a verify decision reuses the stored rationale;
bad warning field types return 422.

Behaviour changes to note:

- Without actor tokens, a dashboard opened from another computer (or by the LAN IP, even on the hub)
  can no longer perform commander or supervisor actions. Use `http://127.0.0.1:8000/` or set tokens.
- With tokens, new supervisor approvals synced from a phone are rejected.
- `README.md` and `docs/threat-model.md` do not yet describe `KAVACH_ACTOR_TOKENS`.
