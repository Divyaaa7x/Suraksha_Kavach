# V6.1 Hyderabad Routing Tests

The focused routing unit suite passed. The combined TG+AP graph has been built and integrity-checked. Coordinate snapping now indexes long segments by the cells they cross. A corridor-weighted A* search in `unverified_warning` mode returned candidates for all four probes within the 50,000 expansion cap:

| Pair | Distance | Estimated time | Expansions | Unverified crossings |
| --- | ---: | ---: | ---: | ---: |
| Hyderabad–Warangal | 148.9 km | 132 min | 15,778 | 55 |
| Hyderabad–Vijayawada | 273.6 km | 236 min | 6,902 | 78 |
| Vijayawada–Guntur | 38.8 km | 40 min | 11,531 | 31 |
| Vijayawada–Visakhapatnam | 350.1 km | 322 min | 18,082 | 104 |

These are OSM graph candidates with unverified crossings, not safe-to-drive instructions or fastest-route guarantees. Strict mode blocks unknown crossings and can return no route or a bounded-search result. The estimates use OSM road-class speeds and do not include live traffic or turn-by-turn directions.

The requested locality pairs (Uppal–HITEC City, Uppal–Gachibowli, Secunderabad–Charminar, Kukatpally–LB Nagar, Miyapur–Financial District, Nagole–Airport, ECIL–Madhapur, Nagaram–Secunderabad, Dilsukhnagar–Kondapur, Financial District–Airport, Tarnaka–HITEC City, Mehdipatnam–Gachibowli) have not each been run against the real graph in this pass. No locality-level geometry or restrictions are asserted for them.
