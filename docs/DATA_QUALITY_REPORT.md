# Data quality report

Numbers from `ml/data/government_manifest.json`.

## NWDP Telangana SW hourly rainfall (2026-01-01 to 2026-11-29)

- 38,028 rows, 38 stations; only 2 stations in Medak or Kamareddy districts (4,517 rows).
- 1,823 rows repeat a station and timestamp.
- Range -438.5 to 525.0 "mm"; 6 negative values.
- 27,551 rows exceed 100. That is not plausible as hourly rainfall; the column may be a running
  total, but this was not confirmed. **Do not use it as hourly rainfall.**
- Time zone is not declared.

## NWDP river water level, Godavari (2026-01-01 to 2026-11-29)

- 139,856 rows, 25 stations; 3 in the pilot districts (13,070 rows).
- 10,405 rows repeat a station and timestamp.
- Range 0.003 to 1018.124 m. The span suggests mixed datums or faults; not investigated.
- No missing values in the value column (gaps in time were not measured). Time zone not declared.

## IMD gridded rainfall 2025

Only the file signature (classic NetCDF), size and SHA-256 were checked. Contents were not read.

## Open-Meteo snapshot

Model output on a coarse grid. The pinned period is almost dry, so it demonstrates the pipeline,
not a flood event. No comparison with gauges was made.

## Synthetic data

Incident text was written for this project and not reviewed by a native Telugu speaker. Closure
scenarios follow an invented generator. Neither measures real-world performance.
