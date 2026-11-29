# V6.1 Telangana Coverage Report

The V6.1 combined `IN-TG,IN-AP` OSM graph is generated outside Git from the pinned Southern Zone extract and passed SQLite integrity checks: 9,609,765 route nodes, 10,199,224 directed route edges, 63,642 route places, of which 62,985 snapped to eligible roads. The map DB has 1,861,883 roads, 22,290 waterways, 85,242 places, and 1,056 boundaries. This is source-data coverage, not proof of every district being complete or routable. In a combined-graph probe, Hyderabad→Warangal snapped but returned `NO_ROUTE` after 5 expansions; Vijayawada→Guntur hit the 50,000-node limit. The 33-district representative matrix remains unrun.

Administrative coverage is based on the project’s Natural Earth state overview; it is not a detailed, verified district-boundary product. Source attribution remains OpenStreetMap contributors, ODbL.
