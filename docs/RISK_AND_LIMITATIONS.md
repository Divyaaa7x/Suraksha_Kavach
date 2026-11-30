# Risks and limitations
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

- Demo signing keys are public. Without per-actor tokens, someone on the LAN can sign a supervisor approval. No TLS, no rate limits, responder identity self-declared (see `SECURITY_AUDIT_REPORT.md`).
- With `KAVACH_ACTOR_TOKENS` set, supervisor approvals synced from a phone are rejected.
- The text model is trained on synthetic templates. Negation is weak ("nobody is stranded" is predicted STRANDED). Suggestion only.
- The manifest check does not stop replay of an older, validly signed manifest.
- The app's default model registry points at this feature branch; change it before merging to main.
- The ranker's gain is largely specific to one graph and synthetic closures.
- Memory is well above 200 MB; no 2 GB validation.
- V8 and V7.4 work reported by the user was not found and is not included.
