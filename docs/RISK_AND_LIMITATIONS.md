# Risks and limitations
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

- Demo signing keys are public. New approvals are accepted only from the hub machine, or with the supervisor token when actor tokens are set; other signed events can still be forged by anyone on the network without a hub token. A reverse proxy on the hub machine makes remote requests look local, so proxied hubs must set actor tokens. No TLS, no rate limits, responder identity self-declared (see `SECURITY_AUDIT_REPORT.md`).
- A supervisor approval synced from a phone over the network is rejected unless the hub already holds it.
- The text model is trained on synthetic templates. Negation is weak ("nobody is stranded" is predicted STRANDED). Suggestion only.
- An older signed manifest cannot replace a newer installed model, but a fresh install can still be served one. To withdraw a model, publish a higher version.
- The app's default model registry is `ml/registry/` on `main`: until this work is merged there, a build from the branch cannot download the model unless built with `-PmodelRegistryUrl`.
- The ranker's gain is largely specific to one graph and synthetic closures.
- Memory is well above 200 MB; no 2 GB validation.
- V8 and V7.4 work reported by the user was not found and is not included.
- Approvals are ordered to the whole second; two decisions within one second resolve to the closed or restricted one.
