# V6 routing validation report

## Implemented

- Coordinate endpoints are validated and snapped to nearby routable road segments using the stored `route_node_cells` grid.
- Pilot routing checks vehicle masks, one-way rules, crossing state and route policy.
- Statewide routing uses the same constraints, road geometry and an A* search with bounded expansion and an admissible 90 km/h travel-time heuristic.
- Android and dashboard online driving providers render route geometry and provider maneuvers; they are separate from the conservative rescue-access route candidate.
- Search-limit, outside-coverage, disconnected network, and missing-index outcomes are explicit. Unknown crossings are not silently treated as verified.

## Automated results

- `tests/test_directions.py`, `tests/test_directions_api.py`, and statewide coordinate tests cover snapping, geometry, invalid coordinates, crossing policy, one-way/vehicle restrictions, bounds, and API wiring.
- Full Python suite passed: 119 tests.
- Android unit test tasks passed for DemoDebug and ProductionDebug.
- The statewide coordinate router returns routes in the synthetic graph fixtures and the small pilot route flow was previewed on the Pixel 8a.

## Real statewide performance result

Using the generated 3,897,281-node / 4,165,107-edge Telangana route database, warning-policy search from Hyderabad (17.3850, 78.4867) to Warangal (17.9689, 79.5941) returned `SEARCH_LIMIT_REACHED` at the 50,000 expansion cap after 57.06 seconds on this host. No route geometry was returned. A* and coordinate caching improve search order but are not sufficient for this long real-world route. Statewide routing is therefore not validated end to end and should not be described as fully working.

## Current offline statewide scope and limitations

- One route candidate only; no statewide alternatives or turn-by-turn maneuver generation.
- Road speeds/access are inferred from OSM tags and conservative fallback values, not live traffic or verified emergency vehicle restrictions.
- OSM crossing tags do not establish that a bridge, culvert, ford, or road is safe or passable. The statewide crossing table has no trusted field verification. Unknown crossings are blocked in strict mode; warning mode must be clearly treated as uncertain and human-reviewed.
- The graph covers the generated extract and source mapping, not a surveyed guarantee of every Telangana road.
- The source data snapshot is dated 2026-11-19. Refresh and validation are required before operational use.
