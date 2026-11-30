# Weather and hydrology pipeline

Code: `server/kavach/weather.py` (standard library plus the FastAPI router).

Rainfall here is model output (forecast or reanalysis). It is not an observation, not an official
IMD warning, and says nothing about whether a crossing is passable. It does not change crossing status.

## Endpoint

`GET /v1/weather?kind=forecast|reanalysis[&start=YYYY-MM-DD&end=YYYY-MM-DD]`

- Default is offline replay of the pinned snapshot in `ml/data/weather/` (SHA-256 checked).
- `KAVACH_WEATHER_LIVE=1` enables outbound Open-Meteo calls (no key). If a live call fails the
  response falls back to replay and says so in `mode` and `degraded_reason`.
- `start`/`end` (at most 31 days, reanalysis only) need live mode.
- Provider behaviour: 10 s timeout, 3 attempts with exponential backoff (no retry on 4xx except
  429), 15 minute in-memory cache, circuit breaker after 3 failed requests for 60 s.

Each record carries source URL, retrieval time, reference and validity times, UTC, units, kind and
licence. `issue_time` is `null`: the model run time is not in the response used.

`past_mm` and `next_mm` hold 1, 6, 24 and 72 hour sums. A window with any missing hour is `null`.
For a forecast, "past" hours are also model output. In replay, windows are relative to the snapshot
retrieval time, not to now: check `retrieved_at`.

Pilot points (Medak, Ramayampet, Yellareddy, Kamareddy, Banswada) are approximate town centres.

## IMD

The IMD adapter is disabled and always raises: no API access is configured.

## Hydrology

NWDP river level and rainfall files were downloaded and checked (see DATA_QUALITY_REPORT) but are not
used by the server or by any model. There is no hydrological or inundation model.

## Refresh the snapshot

`python ml/fetch_weather_snapshot.py [start end]`
