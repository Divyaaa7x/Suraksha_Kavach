# Data sources and provenance

| Data | Status | Licence | Used by | Provenance |
|---|---|---|---|---|
| Open-Meteo forecast, 5 points | fetched 2026-11-30, committed | CC BY 4.0 (Open-Meteo.com) | `/v1/weather` replay | `ml/data/weather/manifest.json` |
| Open-Meteo archive, 2026-11-15 to 22 | fetched 2026-11-30, committed | CC BY 4.0 | same | same |
| IMD 0.25 degree daily gridded rainfall 2025 | downloaded without login, not committed | not stated on the download page | nothing | `ml/data/government_manifest.json` |
| NWDP Telangana SW hourly rainfall 2026- | downloaded without login, not committed | "Other (Open)" | nothing | same |
| NWDP Telangana SW hourly river level, Godavari 2026- | downloaded without login, not committed | "Other (Open)" | nothing | same |
| OSM road graph (`data/packs/kavach-osm-medak-kamareddy`) | existing signed pack | ODbL | ranker experiment | pack manifest |
| Closure scenarios | SYNTHETIC, generated | project | ranker | `ml/ranker.py`, seed 20260 |
| Incident messages | SYNTHETIC, generated | project | text classifier | `ml/text_data.py` |
| IMD warnings / API | not integrated: no access configured | - | - | - |

`https://nwdp.nwic.in/` did not connect (timeout); the portal used is `https://nwdp.nwic.gov.in/`.
Older NWDP resources (for example river level 2021-2025) are listed there but were not downloaded.
Raw government files live in `ml/data/raw/` (git-ignored). `python ml/government_data.py` rebuilds
their manifest. No government data was altered or filled in.
