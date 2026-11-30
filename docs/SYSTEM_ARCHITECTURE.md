# System architecture
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

- **Android** (`android/`): Compose map-first UI, Room event store, signed pilot pack, offline route planner, LAN and Nearby sync, and `model/` (WorkManager download, signed manifest check, lazy pure-Kotlin inference).
- **Hub** (`server/kavach/`): FastAPI, SQLite events and operations, directed graph, `weather.py` (`/v1/weather`, pinned snapshot by default, live with `KAVACH_WEATHER_LIVE=1`).
- **ML** (`ml/`): synthetic data, training, metrics, `registry/` (signed manifest, public key, model).
- **Trust:** Ed25519 for field events and for the model manifest. The model private key is outside the repository.
- **Fallbacks:** no model means "model unavailable"; the ranker is not loaded by the server, so deterministic ranking stays in charge. Model output never changes a crossing status.
