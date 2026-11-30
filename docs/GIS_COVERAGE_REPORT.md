# GIS coverage report: Telangana and Andhra Pradesh

Measured on 2026-12-01 from the databases themselves with `scripts/gis_coverage.py`. This describes what is
mapped in OpenStreetMap and what the builder keeps. It is not a field survey and says nothing about whether a
road is passable.

## Source

| Item | Value |
|---|---|
| Requested URL | `https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf` |
| Resolved file | `southern-zone/southern-zone-261129.osm.pbf` |
| Downloaded | 2026-11-30 |
| OSM data timestamp | 2026-11-29T21:21:19Z |
| Size | 560,638,919 bytes |
| SHA-256 | `a56bebdf0546ce5d09f21bf2d9a422b6e593d42a1bef499ac237741416398e83` |
| MD5 | `50ec5f5c48391fa071e5150a06bc2147` (matches Geofabrik's published value) |

**Attribution:** (c) OpenStreetMap contributors, available under the Open Database License (ODbL) 1.0,
<https://www.openstreetmap.org/copyright>. Extract by Geofabrik. Keep this with any map, export or redistributed
database. The databases are derived databases under ODbL. State outlines used for clipping are Natural Earth
reference geometry (public domain), not legal or Survey of India boundaries.

## Build

```powershell
python scripts/build_telangana_map.py data/raw/southern-zone-latest.osm.pbf --regions IN-TG,IN-AP `
  --output <release-data>/tg-ap-map.sqlite --routes-output <release-data>/tg-ap-routes.sqlite
```

The builder now first copies only the features it reads, with their referenced nodes, into a temporary extract
(257,413,806 bytes). Indexing every node of the Southern Zone ran out of memory on the 7.7 GB build machine and
thrashed. The build then took 40 minutes. The major-road overlay was added to the finished database with
`--backbone-only` in 37 s; new builds include it automatically.

| Artifact (outside Git) | Bytes | SHA-256 |
|---|---|---|
| `tg-ap-routes.sqlite` | 1,486,270,464 | `cad6cce7ebcff1d3d0409b7c366130124496c29aa984394152ed977bf4c9de86` |
| `tg-ap-map.sqlite` | 290,992,128 | `17fdbfab5ab242d5fce04fdcbec4302797b16b3b655818b25c0c86ac9cfe08ec` |

No compressed `.mapdata` archive was produced, no pack was signed, and the tracked packs and Android assets are
unchanged. The hub cannot load this route database until a signed pack records its hash.

## Routing graph

| Measure | Count |
|---|---|
| Nodes | 9,609,846 |
| Stored road segments | 10,199,305 |
| Directed edges | 20,050,468 |
| One-way segments | 348,142 |
| Overlay junctions / arcs | 72,047 / 168,038 (from 2,959,535 major-road segments) |
| Routable road ways | 1,721,083 |
| Ways dropped for access or conditional direction rules | 103,348 |

Earlier V6.1 reports call the 10.20 million figure "directed edges"; it is the number of stored segments.

### Segments by road class

| Class | Segments | Class | Segments |
|---|---|---|---|
| residential | 4,143,223 | living_street | 25,997 |
| unclassified | 1,689,294 | trunk_link | 7,845 |
| tertiary | 1,650,968 | motorway | 6,428 |
| track | 1,002,639 | tertiary_link | 3,169 |
| secondary | 761,344 | motorway_link | 3,060 |
| service | 375,448 | primary_link | 2,213 |
| primary | 326,459 | secondary_link | 1,420 |
| trunk | 199,798 | | |

Footways, paths, cycleways, steps and pedestrian streets are drawn on the map but are not routable.

### Vehicle restrictions

| Allowed | Segments |
|---|---|
| Light only | 729 |
| Medium and heavy only | 3,756 |
| All classes | 10,194,820 |

Height, weight and width limits (`maxheight`, `maxweight`, `maxwidth`) and turn restrictions are **not** read.
`access=destination`, `private`, `delivery` and similar remove the road entirely.

## Crossings

| Kind | Ways |
|---|---|
| bridge | 30,889 |
| ford | 305 |
| culvert | 0 |

40,302 segments belong to a tagged crossing. All are UNKNOWN: OSM tags do not establish passability.

**Safety gap for flood use.** Zero road-tagged culverts does not mean there are none. The builder reads crossing
tags only from road ways. Culverts mapped on the waterway (`tunnel=culvert`), fords mapped as a single node
(`ford=yes`) and untagged low causeways are all invisible to routing, including in `strict` policy. A route with
no listed crossings can still cross water.

## Places and facilities

| Kind | Count | Kind | Count |
|---|---|---|---|
| village | 32,728 | suburb | 420 |
| hamlet | 16,335 | town | 322 |
| hospital | 6,916 | locality | 161 |
| neighbourhood | 3,062 | city | 32 |
| clinic | 2,826 | doctors | 843 |

62,988 of 63,645 are snapped to a road node; 657 are not. Only facilities mapped as nodes are included;
hospitals mapped as building outlines are missing. Names and completeness were not checked.

The display database holds 1,862,011 road ways (including context up to 0.2 degrees outside the state bounds),
22,295 waterways, 85,245 places and facilities and 1,056 administrative boundary ways.

## Connectivity

| Measure | Value |
|---|---|
| Weakly connected components | 2,150 |
| Largest component | 9,563,272 nodes (99.52 %) |
| Next largest | 2,864, 1,864, 1,842, 1,651, 1,463 |
| Main two-way-reachable network | 9,560,072 nodes (99.48 %) |

| Region | Nodes | In largest component | In two-way network |
|---|---|---|---|
| Telangana | 3,897,889 | 3,881,037 | 3,880,265 |
| Andhra Pradesh | 5,709,602 | 5,680,619 | 5,678,269 |

Connectivity ignores crossing status and treats all vehicle classes as allowed.

**Cross-border continuity:** 386 segments in the two-way network run between the Telangana and Andhra Pradesh
outlines (residential 105, unclassified 91, tertiary 60, track 47, secondary 35, primary 24, trunk 11,
service 11, motorway 2). Hyderabad to Vijayawada and to Tirupati route end to end in warning policy.

## Gaps

- **Rest of South India is not built.** Karnataka, Tamil Nadu, Kerala and Puducherry are in the downloaded
  extract but not in these databases; a Bengaluru destination returns `DESTINATION_OUTSIDE_COVERAGE`.
- Roads that leave both states and re-enter them are cut at the outline, apart from the one segment that
  straddles it.
- About half a percent of nodes are in fragments or one-way traps.
- No turn restrictions, turn-by-turn instructions, traffic, closures or flood extent.
- No elevation or water-level data is attached to roads.
- Nothing was checked in the field or on an Android device.
