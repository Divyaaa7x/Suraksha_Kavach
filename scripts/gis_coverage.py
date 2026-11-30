"""Measure what a built route/map database pair actually contains (read-only, stdlib only).

    python scripts/gis_coverage.py ROUTES.sqlite MAP.sqlite

Road classes come from the map database, which
keeps each way's highway tag under the same way ID as the route edges.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from array import array
from bisect import bisect_left
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "scripts"))


def _ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


def graph_arrays(db: sqlite3.Connection):
    """Return sorted node IDs and the edge list as compact index arrays."""
    ids = array("q", (r[0] for r in db.execute("SELECT osm_id FROM route_nodes ORDER BY osm_id")))
    tails, heads, direction, ways = array("l"), array("l"), array("b"), array("q")
    for u, v, oneway, way in db.execute("SELECT u,v,oneway,way_id FROM route_edges"):
        tails.append(bisect_left(ids, u))
        heads.append(bisect_left(ids, v))
        direction.append(oneway)
        ways.append(way)
    return ids, tails, heads, direction, ways


def weak_components(count: int, tails, heads) -> array:
    parent = array("l", range(count))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in zip(tails, heads):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return array("l", (find(i) for i in range(count)))


def reachable(count: int, sources, targets, seed: int) -> bytearray:
    """Breadth-first reachability over a compressed adjacency built from arc arrays."""
    start = array("l", bytes(array("l").itemsize * (count + 1)))
    for s in sources:
        start[s + 1] += 1
    for i in range(count):
        start[i + 1] += start[i]
    fill = array("l", start)
    out = array("l", bytes(array("l").itemsize * len(targets)))
    for s, t in zip(sources, targets):
        out[fill[s]] = t
        fill[s] += 1
    seen = bytearray(count)
    seen[seed] = 1
    stack = [seed]
    while stack:
        node = stack.pop()
        for k in range(start[node], start[node + 1]):
            nxt = out[k]
            if not seen[nxt]:
                seen[nxt] = 1
                stack.append(nxt)
    return seen


def coverage(routes_path: str, map_path: str) -> dict:
    import build_telangana_map as builder
    from shapely import contains_xy

    db = _ro(routes_path)
    metadata = dict(db.execute("SELECT key,value FROM route_metadata"))
    ids, tails, heads, direction, ways = graph_arrays(db)
    count = len(ids)

    highway = dict(_ro(map_path).execute("SELECT id,highway FROM roads"))
    classes = Counter(highway.get(w, "?") for w in ways)

    labels = weak_components(count, tails, heads)
    sizes = Counter(labels)
    main_label, main_size = sizes.most_common(1)[0]

    arcs_from, arcs_to = array("l"), array("l")
    for a, b, d in zip(tails, heads, direction):
        if d != -1:
            arcs_from.append(a)
            arcs_to.append(b)
        if d != 1:
            arcs_from.append(b)
            arcs_to.append(a)
    # Seed on a well connected trunk-class node inside the largest component.
    seed = next(a for a, w in zip(tails, ways)
                if highway.get(w) in ("trunk", "primary") and labels[a] == main_label)
    forward = reachable(count, arcs_from, arcs_to, seed)
    backward = reachable(count, arcs_to, arcs_from, seed)
    strong = sum(1 for f, b in zip(forward, backward) if f and b)

    overview = json.loads((ROOT / "data/raw/india-admin1-overview.json").read_text(encoding="utf-8"))
    codes = metadata.get("region_codes", "IN-TG").split(",")
    lats, lons = array("d"), array("d")
    for lat, lon in db.execute("SELECT lat,lon FROM route_nodes ORDER BY osm_id"):
        lats.append(lat)
        lons.append(lon)
    inside = {}
    for code in codes:
        polygon, _ = builder.selected_region_geometry(overview, (code,))
        mask = bytearray()
        for i in range(0, count, 500_000):
            mask.extend(contains_xy(polygon, lons[i:i + 500_000], lats[i:i + 500_000]).tobytes())
        inside[code] = mask
    per_region = {code: {"nodes": sum(m), "nodes_in_main_component":
                         sum(1 for i in range(count) if m[i] and labels[i] == main_label),
                         "nodes_in_main_strong_component":
                         sum(1 for i in range(count) if m[i] and forward[i] and backward[i])}
                  for code, m in inside.items()}
    cross_border = Counter()
    if len(codes) == 2:
        first, second = inside[codes[0]], inside[codes[1]]
        for a, b, w in zip(tails, heads, ways):
            if (first[a] and second[b] and not first[b]) or (second[a] and first[b] and not second[b]):
                if forward[a] and backward[a] and forward[b] and backward[b]:
                    cross_border[highway.get(w, "?")] += 1

    one = lambda sql: db.execute(sql).fetchone()[0]
    return {
        "metadata": metadata,
        "route_database_bytes": Path(routes_path).stat().st_size,
        "map_database_bytes": Path(map_path).stat().st_size,
        "nodes": count,
        "stored_segments": len(ways),
        "directed_edges": len(arcs_from),
        "oneway_segments": sum(1 for d in direction if d),
        "segments_by_highway_class": dict(classes.most_common()),
        "restricted_vehicle_segments": dict(db.execute(
            "SELECT vehicle_mask,COUNT(*) FROM route_edges WHERE vehicle_mask!=7 GROUP BY vehicle_mask")),
        "crossing_ways_by_kind": dict(db.execute("SELECT kind,COUNT(*) FROM route_crossings GROUP BY kind")),
        "crossing_segments": one("SELECT COUNT(*) FROM route_edges WHERE crossing_way_id IS NOT NULL"),
        "route_places_by_kind": dict(db.execute(
            "SELECT kind,COUNT(*) FROM route_places GROUP BY kind ORDER BY 2 DESC")),
        "route_places_unsnapped": one("SELECT COUNT(*) FROM route_places WHERE node_id IS NULL"),
        "weak_components": len(sizes),
        "largest_weak_component_nodes": main_size,
        "next_weak_component_sizes": [n for _, n in sizes.most_common(6)[1:]],
        "main_strong_component_nodes": strong,
        "per_region": per_region,
        "cross_border_segments_in_main_strong_component": dict(cross_border.most_common()),
        "map_rows": {table: _ro(map_path).execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                     for table in ("roads", "waterways", "places", "boundaries")},
    }


if __name__ == "__main__":
    print(json.dumps(coverage(sys.argv[1], sys.argv[2]), indent=2))
