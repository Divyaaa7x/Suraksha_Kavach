# SURAKSHA KAVACH

[![CI](https://github.com/Divyaaa7x/Suraksha_Kavach/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Divyaaa7x/Suraksha_Kavach/actions/workflows/ci.yml)

Offline-first, human-approved decision support for flood-related road access in rural Telangana. The prototype combines an Android field app with a local command hub. It is not an emergency dispatch service or a road-safety certification system.

## Presentation and demo

CipherCop 2026, Track 2: AI Disaster Response. Team: Kolluri Chaturvedhi Narsimha, Ledalla Sree Divya, Chintala Siri, G. Chakravarthi Shiva.

- [Slide deck](presentation/SurakshaKavach_CipherCop2026.pptx) (11 slides)
- [Demo video](presentation/SurakshaKavach_Demo.mp4) (3 min 34 s, captions, no audio). Saving a report and inspection is not shown live because the phone had no GPS fix; that section shows the approved closure from an earlier test run.

## Try the Android prototype

The current app is version 0.3.0-prototype. **There is no published APK for it yet**: build it from `android/` (see [Android app](#android-app)). The [Releases](https://github.com/Divyaaa7x/Suraksha_Kavach/releases) page holds older prereleases, which do not include the work below.

This is a **demo/debug prototype**, not an operational or emergency-response app. It uses synthetic demo identities, route results need human field verification, and it has not been validated on 2 GB phones. See [risks and limitations](docs/RISK_AND_LIMITATIONS.md), the [feature matrix](docs/FEATURE_IMPLEMENTATION_MATRIX.md) and the [phone test report](docs/ANDROID_ADB_DEVICE_TEST_REPORT.md).

## New in 0.3.0

- **On-device report category:** a signed text model is downloaded on first launch and suggests a category for a report note, offline. It is trained on synthetic sentences, only suggests, and is weak on negation.
- **Rainfall context:** the hub serves `/v1/weather` from a saved Open-Meteo snapshot (or live with `KAVACH_WEATHER_LIVE=1`). Modelled data, not an IMD warning.
- **Hub security:** commander and supervisor actions, including new approvals, need the actor's token or must come from the hub machine. There is still no TLS or real identity system.
- **Telangana and Andhra Pradesh routing (desktop only):** see the [routing report](docs/HYDERABAD_TELANGANA_AP_ROUTING_REPORT.md). The database is not in this repository or in the app.

## Kavach Maps interface

The Android app opens on a full-screen map with floating controls and a three-stop bottom sheet. V6 extends directions, map data, and task sync while preserving the existing Atlas interface.

- **Online map:** MapLibre with OpenFreeMap vector tiles (OpenStreetMap data), 3D buildings, relief shading, rotate and tilt. Without a connection the app falls back to the offline Telangana canvas map. An India overview (zoom 0-8) can be downloaded from Regions.
- **Borders:** drawn from Natural Earth's India point of view. This is **not** a Survey of India certified boundary and must be verified before any official use.
- **Search:** pilot places offline; India-wide search online. Nearby results are ordered by straight-line distance.
- **Directions:** Medak/Kamareddy pilot area, with an animated route and camera preview. Times use road-class speeds, not live traffic.
- **Weather:** current temperature and US AQI from Open-Meteo.

**Outside services when online:** map tiles (OpenFreeMap), terrain (AWS Terrain Tiles), place search (the typed text and an approximate position go to `photon.komoot.io`), and weather (position rounded to about 1 km goes to Open-Meteo). None of these is needed for the offline report, routing and sync functions.

The Pixel 8a smoke check verified map rendering, pilot route preview, menu navigation, and task delivery over private Wi-Fi. It did not verify a fresh GPS fix, live OSRM routing, every gesture/layout, or an offline-only map session. See [device validation](V6_DEVICE_TEST_REPORT.md).

## Current implementation

- **Android field app:** Compose screens for readiness, a pan/zoom India states overview, a statewide offline Telangana road map with waterways, settlements, facilities and mapped administrative boundaries, reports, route comparison, isolation/inspection analysis, private-LAN hub sync, Nearby Connections, and event audit. The app verifies its signed pack and map before showing data. The offline map, routing and reporting work without the ML model.
- **Coordinator dashboard:** FastAPI dashboard/API with a local SQLite append-only event store, field-report review, route comparison, an India reference overview, and the same local road-detail map. It runs without external map tiles or other web assets.
- **V5 warning-to-inspection prototype:** The local hub can import an archived IMD rainfall warning and its sourced Kamareddy district reference geometry, or one supplied CAP 1.2 XML alert. It records provenance and revisions, evaluates time-aware geographic road exposure, and ranks pilot crossings using signed structural criticality. Exposure is a screening result; it does not mean a crossing is flooded or closed.
- **Mission and field loop:** With `KAVACH_DEMO_MODE=1`, the dashboard can create, queue and send an inspection mission to a synthetic squad. Android caches assigned missions and an append-only action outbox in Room, records separate delivery/read/human acknowledgement actions, and stores a signed task-linked observation offline before LAN sync. Supervisor verification writes a signed approval into the existing hub event log, which updates crossing status and route/isolation results. Demo identities are synthetic, visibly labelled and unsuitable for real response.
- **Decision engine:** Pilot A* route candidates, strict and warning policies, settlement reachability, crossing criticality, inspection ranking, conflict handling, and explicit no-route results. An optional indexed Telangana route database enables place search and statewide route candidates in Android and the web hub when the signed data is installed.
- **Evidence handling:** Ed25519-signed observations and approvals, offline trust registry, immutable events, duplicate/replay rejection, and signed pack/hash validation.
- **Map pack:** The India overview uses Natural Earth reference boundaries. Telangana detail is drawn from a spatially indexed OpenStreetMap Southern Zone snapshot, including 532,186 mapped road ways with Telangana nodes, nearby border context, waterways, places/facilities and available administrative boundary ways. The V6 APK embeds the 68.5 MB map archive and 244.2 MB compressed statewide route archive; these generated artifacts are not committed to Git. The state graph has 3.9 million nodes and 4.2 million directed edges. A long Hyderabad–Warangal coordinate route did not complete within the configured search bound, so the packaged graph does not yet establish production-ready statewide routing. Coverage reflects source mapping and is not a field survey. OSM tags do not establish crossing passability.
- **Synthetic fixture:** A small invented graph used for deterministic golden tests and clearly labelled demo flows.

### Earlier V6.1 regional data build (superseded by the routing report above)

A pinned Southern Zone OSM build for Telangana plus Andhra Pradesh is generated outside Git; the combined map and route SQLite databases contain about 1.86 million map roads and 9.61 million route nodes / 10.20 million directed edges. Signed compressed archives (about 155 MB map and 589 MB routing) are stored at `D:\Suraksha_Kavach_V6_1_Data\maps` on the build machine and are not included in this repository. Four real-graph city-pair probes produced no route or hit the fixed 50,000-node cap. Do not treat the package as working statewide directions until those routing failures are fixed and validated.

## Important limits

This is a research prototype, not an emergency-response deployment. `KAVACH_DEMO_MODE=1` enables synthetic mission identities and the synthetic approval path. The IMD record is a historical rainfall warning; CAP import accepts a user-supplied alert document but does not poll live agency feeds. The district polygon is administrative coverage, not a rainfall footprint or flood-inundation map. CWC ingestion is not implemented. Configure `KAVACH_HUB_TOKEN` to require bearer authentication for protected `/v1/*` routes; the dashboard shell remains accessible so a coordinator can enter the token. Without it, the API is unauthenticated and suitable only for a controlled local demo. A bearer token over HTTP does not provide transport confidentiality. Do not expose the hub publicly without TLS and production identity/authorization. Production signing/enrollment, a hosted durable backend, second-device Nearby validation, and 2 GB device performance remain unverified. See [the threat model](docs/threat-model.md) and [the test report](docs/test-report.md).

## Run the local hub

Requires Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r server/requirements.txt
python scripts/build_demo_pack.py
\$env:KAVACH_DEMO_MODE = "1"
python -m pytest -q
python -m uvicorn kavach.api:create_app --factory --app-dir server --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/`. The default hub uses the OSM pack; the demo-pack build is for tests and explicit synthetic scenarios. For the demo pack, set `KAVACH_PACK_DIR=data/packs/kavach-demo-synthetic` before starting the hub. To protect a private-LAN demo, configure a random token before starting the server (PowerShell: `$env:KAVACH_HUB_TOKEN = [guid]::NewGuid().ToString('N')`). Tokens shorter than 32 UTF-8 bytes are rejected. Enter it in the dashboard's Hub connection security panel and Android Sync screen. Health remains public for diagnostics. Without a token, all data routes are unauthenticated. The sample command binds to all interfaces; do not expose it to the internet, and use TLS for remote access.

**Privileged actions:** set `KAVACH_ACTOR_TOKENS=actor_id=token,...` to require each commander or supervisor to prove who they are; without it those actions work only from the hub machine.

**Rainfall:** `/v1/weather` replays a saved Open-Meteo snapshot; set `KAVACH_WEATHER_LIVE=1` for live calls. It is modelled data, not an IMD warning.

**On-device model:** on first launch the app downloads a signed report-category model from `ml/registry/` (override with `-PmodelRegistryUrl`). It is trained on synthetic data and only suggests a category. See `docs/RISK_AND_LIMITATIONS.md`.

## Website hosting (Cloudflare Pages)

**Static dashboard preview:** [suraksha-kavach-prototype.pages.dev](https://suraksha-kavach-prototype.pages.dev). The page is uploaded on Cloudflare's free Pages tier; live coordinator data and actions are unavailable until the FastAPI API is hosted and connected.

The coordinator dashboard currently lives at `/` and its `/v1/*` API is served by the FastAPI app in the same process. Cloudflare Pages can host a static copy of the dashboard, but it does **not** deploy this FastAPI service or its SQLite event store. A Pages-only deployment is therefore a static preview unless an API is separately deployed and configured; do not point it at the unauthenticated local hub or expose bearer tokens over plain HTTP.

To create a static Pages preview from this repository, create a Pages project connected to the GitHub repository, set the production branch to `main`, leave the build command empty, and set the build output directory to `server/static`. The checked-in `index.html` and its local assets will be served, but API features require a separately hosted, TLS-protected backend. The current app has no Cloudflare API/SQLite deployment configuration; use the local hub for private demos until authenticated production hosting, durable storage, and API URL configuration are implemented and verified. Do not describe the Pages preview as a fully hosted working coordinator system yet.

## Android app

Open `android/` in Android Studio with JDK 17 and an installed Android SDK, then build and run the `app` configuration. The APK bundles its map pack for offline use; the online map requests tiles when a connection is available (see Kavach Maps interface). `scripts/build_osm_pack.py` rebuilds the OSM pack and synchronizes its exact signed files into the APK assets.

The Android project has demo and production-variant debug unit tests and builds with Gradle 8.11.1, JDK 21, and Android SDK platform 34. CI builds `demoDebug`; it uses synthetic responder and pack keys. The V6 demo/debug APK was installed on Pixel 8a, but is unsigned for distribution and must not be represented as a production release. Production is fail-closed until trusted enrollment, production signing keys, a release keystore, and the corresponding backend identity flow are configured. The dossier's 2 GB target remains unvalidated. See [the device report](V6_DEVICE_TEST_REPORT.md).

## Rebuild the checked-in OSM pack

The checked-in signed pilot graph source is `data/raw/osm-medak-kamareddy-2026-11-19.json` (OSM/ODbL). The India overview snapshot is `data/raw/india-admin1-overview.json`; `scripts/build_india_overview.py` refreshes it from a hash-pinned Natural Earth source. The Telangana display and indexed statewide route databases are built from the [Geofabrik Southern Zone OSM extract](https://download.geofabrik.de/asia/india/southern-zone.html). The pack builder binds matching map and route database hashes into signed metadata. The compressed V6 statewide routing archive is 244,215,335 bytes and is not committed to Git. For a route-enabled build, set `KAVACH_TELANGANA_ROUTES_DB` to the matching route database and `KAVACH_RELEASE_DATA_DIR` to a persistent release-data folder; the builder writes `maps/telangana-routes.mapdata` there. Gradle embeds it only when built with that same environment. Keep the signed metadata, source databases and archives from one build together. To rebuild, download the PBF to `data/raw/southern-zone-latest.osm.pbf`, install data-build requirements, and run:

```powershell
python -m pip install -r server/requirements.txt osmium shapely
python scripts/build_telangana_map.py
python scripts/build_osm_pack.py
```

The PBF itself is a build input and is not checked in. This snapshot is dated 2026-11-19. The generated database records the PBF timestamp and SHA-256; compressed assets are checked against signed metadata. OpenStreetMap contributors are credited in-app under ODbL 1.0. Administrative boundaries use OSM where mapped; the Telangana state outline in the overview is Natural Earth reference geometry.

If the map database has already been generated, rebuild the signed pack and Android assets with:

```powershell
python scripts/build_osm_pack.py
```

This computes graph criticality and can take about 40 seconds. The command signs the pack with the repository's demo-only pack key and copies it byte-for-byte into Android assets. Rebuilds produce a new timestamped manifest and signature, so the generated pack changes need to be committed with the source changes.

## Verification

```powershell
python -m pytest -q
```

The Python suite checks the graph, signed event/hub flows, warning provenance and CAP parsing, polygon exposure and replay, mission lifecycle, responder receipts, signed task-linked inspections, supervisor approval and route recalculation, tamper and downgrade rejection, OSM pack provenance, and byte-identical Android pack assets. Dashboard browser tests are under `tests/e2e/`; Android unit tests are under `android/app/src/test/` and require the Android Gradle toolchain.

For latest scoped checks and completion boundaries, see [V6 implementation report](V6_IMPLEMENTATION_REPORT.md), [feature matrix](V6_FEATURE_IMPLEMENTATION_MATRIX.md), [device test report](V6_DEVICE_TEST_REPORT.md), [routing validation](V6_ROUTING_VALIDATION_REPORT.md), and [frontend regression report](V6_FRONTEND_REGRESSION_REPORT.md). Live agency polling, production deployment, fresh physical GNSS validation, and statewide operational routing are not complete.

## Safety boundary

Reports remain claims until approved under the trust policy. Conflicts are shown rather than silently resolved. Unknown crossings are conservatively excluded unless an explicit warning policy is selected. Routes are candidates for qualified human review; a model or map tag cannot certify a road, bridge, culvert, or ford as safe.
