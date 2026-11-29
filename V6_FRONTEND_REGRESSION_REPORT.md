# V6 frontend regression report

## Dashboard

Browser E2E in `tests/e2e/dashboard_browser.py`: **6 passed**. Coverage includes the online route consent/disclosure flow, mocked route success and provider failure, route alternatives/selection, and request throttling. The coordinate route UI uses the local API for installed offline graphs and calls the public OSRM demo only after explicit user action. The tests mock the external provider; live provider availability and browser CORS were not verified.

The dashboard remains coupled to the FastAPI service for mission, event and offline route APIs. Cloudflare Pages can host the static dashboard preview, but Pages alone does not host the FastAPI service or its SQLite data. No production API deployment or public live-system test was performed.

## Android UI smoke check

The current `org.kavach` APK opened on Pixel 8a. The India overview, local pilot road detail, route preview, map tool menu, Sync, and Field Tasks screens rendered. The route-preview screenshot showed a dense label field at pilot zoom; the India overview is visually dominated by relief shading at that capture. These are polish findings, not automated layout passes. The `.atlas` package previously on the phone was older and was not used for final conclusions.

## Lint and responsive coverage

- Ruff passed on `server/kavach/statewide_routes.py`, `server/kavach/directions.py`, and their focused tests.
- Repository-wide `ruff check server/kavach tests` reports 86 style findings, predominantly existing compact legacy Python code, plus findings in touched legacy modules. This is not a clean repository-wide lint run.
- No full accessibility, screen-reader, large-font, landscape, tablet, or low-memory visual matrix was run.
- No live Cloudflare Pages preview or hosted API was exercised.
