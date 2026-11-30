# Hyderabad, Telangana and Andhra Pradesh routing report

Desktop regression of `server/kavach/statewide_routes.py` on a real OpenStreetMap build. Route candidates are
not navigation guidance: no road was field checked, times use road-class speeds, and there is no live traffic.
Nothing here was run on a phone.

## Data and method

- Source: Geofabrik Southern Zone extract, snapshot 2026-11-29T21:21:19Z (details in
  [GIS_COVERAGE_REPORT.md](GIS_COVERAGE_REPORT.md)).
- Coordinate routing with the product defaults: 50,000 expansion cap, 1,500 m maximum snap. Neither was raised.
- Policies: `unverified_warning` (use unverified crossings and list them) and `strict` (never use them).
  No crossing was marked verified, so every `bridge`, `culvert` and `ford` segment is UNKNOWN.
- Each run is its own process; seconds exclude Python start-up and database open, peak MB is the process peak
  working set. Windows 11, Python 3.14, 7.7 GB RAM, other builds running at the same time.
- `road_continuous` check: every hop of every returned route is a stored segment that is legal for its direction
  and vehicle. All 30 returned routes passed. No result contains a straight-line fallback.

Reproduce:

```powershell
python scripts/route_regression.py <routes.sqlite> --json matrix.json
```

## Before and after

Same database and cap. "Before" is the code at commit `2fb7983`.

| 50 runs | Before | After |
|---|---|---|
| Route candidates, warning | 4 | 21 |
| Route candidates, strict | 3 | 9 |
| Search limit reached | 30 | 11 |
| No route / no verified route | 5 | 1 |
| Invalid input or outside coverage | 8 | 8 |

Before the fix no city pair in the list returned a route, including 20 km trips inside Hyderabad.

## Causes and fixes

1. **Isolated road fragments.** The Secunderabad test point snapped to service way 889996798, a five-node island
   with no connection to the network, so the search died after about nine expansions. Snapping now passes over a
   road that connects to fewer than 500 nodes in the travel direction, reports the larger snap distance and says
   so in the caveat. Crossing status is ignored for this test on purpose, so the snap never jumps past a closed or
   unverified bridge. If no connected road is in range, the original snap is kept.
2. **Search shape.** The search was bidirectional Dijkstra over every shape node of every road class, so 50,000
   expansions covered only a few kilometres. The builder now adds a major-road overlay (`scripts/route_backbone.py`):
   chains of tertiary-and-above segments contracted junction to junction, plus travel-time bounds to eight
   landmarks. A query still runs the exact search first (40 % of the cap). Only if that does not finish does it
   carry the frontier to the next major junctions and run landmark A* over the overlay. All expansions count
   against the same cap. Databases without the overlay behave as before, apart from fix 1.

Limits of the overlay result (`search_strategy: major_road_overlay`):

- The middle of the journey uses tertiary roads or above, so a faster minor-road path can be missed.
- `SEARCH_LIMIT_REACHED` does not prove that no route exists. `NO_ROUTE` / `NO_VERIFIED_ROUTE` is only returned
  when the exact search finished.
- A route that only the exact search could find using more than 40 % of the cap is now reported as search limit
  if the overlay finds nothing.

## Results after the fix

| Case | Policy | Result | km | ETA min | Expansions | Seconds | Peak MB | Snap m (origin / dest) | Unverified crossings | Strategy |
|---|---|---|---|---|---|---|---|---|---|---|
| Uppal to HITEC City | warning | ROUTE_CANDIDATE | 25.95 | 25.4 | 23682 | 7.41 | 67 | 3.9 / 7.1 | 13 | major_road_overlay |
| Uppal to HITEC City | strict | ROUTE_CANDIDATE | 31.13 | 31.4 | 23310 | 7.07 | 66 | 3.9 / 7.1 | 0 | major_road_overlay |
| Secunderabad to Charminar | warning | ROUTE_CANDIDATE | 11.81 | 11.7 | 22615 | 10.75 | 66 | 53.2 / 27.2 | 2 | major_road_overlay |
| Secunderabad to Charminar | strict | ROUTE_CANDIDATE | 157.94 | 188.8 | 28359 | 11.25 | 76 | 53.2 / 27.2 | 0 | major_road_overlay |
| Kukatpally to LB Nagar | warning | ROUTE_CANDIDATE | 23.94 | 21.6 | 23105 | 6.25 | 66 | 6.1 / 2.5 | 3 | major_road_overlay |
| Kukatpally to LB Nagar | strict | ROUTE_CANDIDATE | 157.11 | 184.4 | 28665 | 7.2 | 75 | 6.1 / 2.5 | 0 | major_road_overlay |
| Gachibowli to Airport (RGIA) | warning | ROUTE_CANDIDATE | 32.39 | 25.7 | 23233 | 7.29 | 68 | 8.0 / 52.8 | 20 | major_road_overlay |
| Gachibowli to Airport (RGIA) | strict | ROUTE_CANDIDATE | 129.88 | 160.1 | 28676 | 11.2 | 74 | 8.0 / 52.8 | 0 | major_road_overlay |
| Hyderabad to Secunderabad | warning | ROUTE_CANDIDATE | 8.59 | 8.4 | 22107 | 9.85 | 66 | 32.1 / 53.2 | 0 | major_road_overlay |
| Hyderabad to Secunderabad | strict | ROUTE_CANDIDATE | 8.59 | 8.4 | 21534 | 9.09 | 65 | 32.1 / 53.2 | 0 | major_road_overlay |
| Hyderabad to Warangal | warning | ROUTE_CANDIDATE | 150.42 | 133.8 | 25081 | 7.95 | 71 | 32.1 / 17.3 | 55 | major_road_overlay |
| Hyderabad to Warangal | strict | SEARCH_LIMIT_REACHED | - | - | 32791 | 8.27 | 74 | - | - | - |
| Hyderabad to Karimnagar | warning | ROUTE_CANDIDATE | 165.09 | 163.3 | 24625 | 6.92 | 72 | 32.1 / 1.3 | 28 | major_road_overlay |
| Hyderabad to Karimnagar | strict | SEARCH_LIMIT_REACHED | - | - | 32959 | 6.63 | 74 | - | - | - |
| Hyderabad to Nizamabad | warning | ROUTE_CANDIDATE | 169.56 | 151.1 | 24176 | 7.78 | 72 | 32.1 / 1.2 | 27 | major_road_overlay |
| Hyderabad to Nizamabad | strict | SEARCH_LIMIT_REACHED | - | - | 32747 | 7.3 | 74 | - | - | - |
| Hyderabad to Khammam | warning | ROUTE_CANDIDATE | 195.91 | 169.4 | 24966 | 6.61 | 72 | 32.1 / 6.7 | 69 | major_road_overlay |
| Hyderabad to Khammam | strict | SEARCH_LIMIT_REACHED | - | - | 32468 | 6.56 | 74 | - | - | - |
| Hyderabad to Nalgonda | warning | ROUTE_CANDIDATE | 102.2 | 90.0 | 23261 | 5.65 | 69 | 32.1 / 12.6 | 11 | major_road_overlay |
| Hyderabad to Nalgonda | strict | SEARCH_LIMIT_REACHED | - | - | 32718 | 6.83 | 75 | - | - | - |
| Hyderabad to Mahabubnagar | warning | ROUTE_CANDIDATE | 99.06 | 86.0 | 23345 | 6.4 | 70 | 32.1 / 51.9 | 34 | major_road_overlay |
| Hyderabad to Mahabubnagar | strict | ROUTE_CANDIDATE | 166.98 | 200.0 | 27972 | 6.63 | 76 | 32.1 / 51.9 | 0 | major_road_overlay |
| Hyderabad to Vijayawada | warning | ROUTE_CANDIDATE | 275.18 | 237.9 | 32187 | 8.23 | 80 | 32.1 / 3.9 | 78 | major_road_overlay |
| Hyderabad to Vijayawada | strict | SEARCH_LIMIT_REACHED | - | - | 32736 | 6.84 | 74 | - | - | - |
| Hyderabad to Tirupati | warning | ROUTE_CANDIDATE | 549.89 | 476.7 | 27085 | 7.91 | 82 | 32.1 / 4.5 | 135 | major_road_overlay |
| Hyderabad to Tirupati | strict | SEARCH_LIMIT_REACHED | - | - | 32943 | 6.34 | 74 | - | - | - |
| Vijayawada to Guntur | warning | ROUTE_CANDIDATE | 40.07 | 39.5 | 22679 | 6.67 | 66 | 3.9 / 2.7 | 31 | major_road_overlay |
| Vijayawada to Guntur | strict | SEARCH_LIMIT_REACHED | - | - | 21553 | 5.37 | 64 | - | - | - |
| Vijayawada to Visakhapatnam | warning | ROUTE_CANDIDATE | 342.87 | 302.5 | 27384 | 7.84 | 80 | 3.9 / 55.5 | 131 | major_road_overlay |
| Vijayawada to Visakhapatnam | strict | SEARCH_LIMIT_REACHED | - | - | 21520 | 4.66 | 64 | - | - | - |
| Warangal to Hyderabad | warning | ROUTE_CANDIDATE | 150.7 | 133.2 | 25059 | 6.38 | 73 | 17.3 / 32.1 | 55 | major_road_overlay |
| Warangal to Hyderabad | strict | SEARCH_LIMIT_REACHED | - | - | 21116 | 4.88 | 64 | - | - | - |
| heavy Hyderabad to Warangal | warning | ROUTE_CANDIDATE | 150.42 | 133.8 | 25080 | 5.65 | 72 | 32.1 / 17.3 | 55 | major_road_overlay |
| heavy Hyderabad to Warangal | strict | SEARCH_LIMIT_REACHED | - | - | 32801 | 7.01 | 74 | - | - | - |
| one-way along R806323014.6 | warning | ROUTE_CANDIDATE | 0.6 | 0.4 | 11791 | 1.93 | 48 | 0.0 / 0.0 | 0 | exact_all_roads |
| one-way along R806323014.6 | strict | ROUTE_CANDIDATE | 0.6 | 0.4 | 1 | 0.22 | 27 | 0.0 / 0.0 | 0 | exact_all_roads |
| one-way against R806323014.6 | warning | ROUTE_CANDIDATE | 24.24 | 17.0 | 11791 | 1.55 | 47 | 0.0 / 0.0 | 20 | exact_all_roads |
| one-way against R806323014.6 | strict | NO_VERIFIED_ROUTE | - | - | 1 | 0.22 | 27 | - | - | - |
| light on heavy-denied R1203294919.0 | warning | ROUTE_CANDIDATE | 0.11 | 0.1 | 6146 | 1.67 | 36 | 0.0 / 0.0 | 0 | exact_all_roads |
| light on heavy-denied R1203294919.0 | strict | ROUTE_CANDIDATE | 0.11 | 0.1 | 2 | 0.75 | 32 | 0.0 / 0.0 | 0 | exact_all_roads |
| heavy on heavy-denied R1203294919.0 | warning | ROUTE_CANDIDATE | 0.21 | 0.3 | 3 | 0.57 | 32 | 4.3 / 3.2 | 0 | exact_all_roads |
| heavy on heavy-denied R1203294919.0 | strict | ROUTE_CANDIDATE | 0.21 | 0.3 | 3 | 0.6 | 32 | 4.3 / 3.2 | 0 | exact_all_roads |
| off-graph origin (Bay of Bengal) | warning | ORIGIN_OUTSIDE_COVERAGE | - | - | - | 0.57 | 39 | - | - | - |
| off-graph origin (Bay of Bengal) | strict | ORIGIN_OUTSIDE_COVERAGE | - | - | - | 0.56 | 39 | - | - | - |
| off-graph destination (Bengaluru) | warning | DESTINATION_OUTSIDE_COVERAGE | - | - | - | 0.6 | 39 | - | - | - |
| off-graph destination (Bengaluru) | strict | DESTINATION_OUTSIDE_COVERAGE | - | - | - | 0.57 | 39 | - | - | - |
| invalid latitude | warning | INVALID_INPUT | - | - | - | 0.0 | 23 | - | - | - |
| invalid latitude | strict | INVALID_INPUT | - | - | - | 0.0 | 23 | - | - | - |
| invalid NaN | warning | INVALID_INPUT | - | - | - | 0.0 | 23 | - | - | - |
| invalid NaN | strict | INVALID_INPUT | - | - | - | 0.0 | 23 | - | - | - |

Non-route reasons as returned by the runtime:

- `SEARCH_LIMIT_REACHED` (11 runs): No route was found within the bounded search. This does not prove that none exists.
- `NO_VERIFIED_ROUTE` (1 run): No road route satisfies direction, vehicle access and crossing-status policy.
- `INVALID_INPUT` (4 runs): coordinates must be finite latitude/longitude values in range

### Reading the results

- **Strict long distance mostly fails.** The 11 `SEARCH_LIMIT_REACHED` runs are not proof that no route exists:
  the trips cross unverified bridges or fords and the bounded search did not find a way round them.
- **Strict detours can be extreme.** Secunderabad to Charminar is 11.8 km with warnings but 157.9 km in strict,
  and Kukatpally to LB Nagar 23.9 km against 157.1 km. These avoid every tagged crossing. They are correct under
  the policy and useless in practice until crossings are field verified.
- **One-way pair** (way 806323014): 0.6 km along the direction, 24.24 km the other way round in warning, and
  `NO_VERIFIED_ROUTE` in strict.
- **Vehicle restriction** (way 1203294919, closed to heavy vehicles): light uses it (0.11 km); heavy is snapped to
  a different permitted road (4.3 m and 3.2 m) and does not use the restricted one.
- **Latency** is up to 11 s per query in desktop Python.

## Optimality check

Diagnostic only: the same code with the overlay switched off and the cap lifted gives the exact fastest route.

| Pair | Product s / m | Exact s / m | Extra time | Exact search expansions |
|---|---|---|---|---|
| Hyderabad to Secunderabad | 502.0 / 8591.1 | 502.0 / 8591.1 | 0.00% | 25,282 |
| Secunderabad to Charminar | 702.4 / 11812.9 | 702.4 / 11812.9 | 0.00% | 50,398 |
| Kukatpally to LB Nagar | 1298.9 / 23939.2 | 1298.9 / 23939.2 | 0.00% | 158,367 |
| Uppal to HITEC City | 1523.2 / 25954.0 | 1523.2 / 25954.0 | 0.00% | 198,253 |
| Vijayawada to Guntur | 2371.2 / 40070.9 | 2371.2 / 40070.9 | 0.00% | 165,723 |
| Hyderabad to Nalgonda | 5400.1 / 102199.0 | 5400.1 / 102199.0 | 0.00% | 1,064,343 |
| Hyderabad to Warangal | 8027.8 / 150423.1 | 8027.8 / 150423.1 | 0.00% | 1,556,664 |

This checks the listed pairs, warning policy and light vehicle only. It is not a general bound.

## Android planner

Read from `android/app/src/main/java/org/kavach/graph/OfflineRouteStore.kt` and `KavachApp.kt`; not executed.
It reads the same database schema, but it is **not the same algorithm**, so none of the results above carry over.

| Topic | Desktop (this report) | Android |
|---|---|---|
| Search | Bidirectional Dijkstra, then overlay A* | One-directional A* with straight-line / 90 km/h bound |
| Limits | 50,000 expansions | 1,000,000 expansions or 15 s |
| Overlay tables | Used | Ignored (they only add size) |
| Isolated fragments | Skipped | Not handled; the Secunderabad failure should reproduce |
| Default maximum snap | 1,500 m | 500 m |
| Snap query | `UNION` of three indexed lookups | `OR ... OR EXISTS`, which scans all of `route_edges` |

- **Snap scan.** `EXPLAIN QUERY PLAN` for the Kotlin SQL shows `SCAN e` over 10.2 million rows. The same SQL took
  68 s for one Hyderabad point on this desktop, and a route needs two snaps. The 15 s limit starts after
  snapping. This should be fixed first, by using the `UNION` form.
- **Memory (estimate, not measured).** The search keeps boxed `HashMap` entries and a predecessor object per
  reached node. At a few hundred bytes each, the 1,000,000 limit could need several hundred MB, above a normal
  app heap (the manifest sets no `largeHeap`).
- **Storage and start-up.** `KavachApp.installOfflineRoutes` hashes the whole route database on every load. That
  file is now 1.49 GB. A signed Android pack with this database was not built or tested.

Porting needs the `UNION` snap query, the fragment check and the overlay phase in Kotlin, then measurement on
the target phone.
