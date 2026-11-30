# Performance and reliability
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

Single samples, debug build, Samsung M32.

| Measure | Value |
|---|---|
| Cold start | 1.6 to 2.2 s |
| Total PSS just after the model re-download | 438,716 KiB (above the 200 MB target; 308,730 KiB measured on 0.2.0 at launch, different conditions) |
| APK | 97,844,381 bytes |
| Model on disk | 699,351 bytes |
| Backend latency, concurrency, route timings, battery | NOT RUN (route timings: see routing report) |
| 2 GB device | BLOCKED, none available |
