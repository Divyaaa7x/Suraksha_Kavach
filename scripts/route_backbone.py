"""Build the major-road overlay used for long statewide routes.

Chains of tertiary-and-above segments are contracted into junction-to-junction arcs
(same vehicle mask and direction, so no turn or access is invented), and each junction
stores travel times to and from eight landmarks as A* lower bounds. Lower bounds are
measured with every crossing and vehicle allowed, so they stay valid under any policy.
Arrays rather than objects keep a TG+AP build inside a few hundred megabytes.
"""
from __future__ import annotations

import heapq
import math
import sqlite3
import struct
from array import array
from bisect import bisect_left

# tertiary (40 km/h) and above, including primary, secondary, trunk and motorway links.
BACKBONE_MIN_SPEED_KMH = 35.0
SEGMENT = struct.Struct("<qiq")  # way_id, segment_index, node reached


def _csr(count: int, keys: array) -> tuple[array, array]:
    start = array("l", [0]) * (count + 1)
    for key in keys:
        start[key + 1] += 1
    for i in range(count):
        start[i + 1] += start[i]
    fill, order = array("l", start), array("l", [0]) * len(keys)
    for index, key in enumerate(keys):
        order[fill[key]] = index
        fill[key] += 1
    return start, order


def _distances(start: array, order: array, heads: array, seconds: array, source: int, count: int) -> array:
    best = array("d", [math.inf]) * count
    best[source] = 0.0
    queue = [(0.0, source)]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost != best[node]:
            continue
        for k in range(start[node], start[node + 1]):
            arc = order[k]
            candidate = cost + seconds[arc]
            if candidate < best[heads[arc]]:
                best[heads[arc]] = candidate
                heapq.heappush(queue, (candidate, heads[arc]))
    return best


def build_backbone(db: sqlite3.Connection) -> dict:
    db.executescript("""
      DROP TABLE IF EXISTS route_backbone_nodes;
      DROP TABLE IF EXISTS route_backbone_arcs;
      CREATE TABLE route_backbone_nodes(osm_id INTEGER PRIMARY KEY, from_landmarks BLOB NOT NULL,
        to_landmarks BLOB NOT NULL);
      CREATE TABLE route_backbone_arcs(u INTEGER NOT NULL, v INTEGER NOT NULL, seconds REAL NOT NULL,
        vehicle_mask INTEGER NOT NULL, segments BLOB NOT NULL, crossings BLOB NOT NULL);
    """)
    way, index, u_id, v_id = array("q"), array("l"), array("q"), array("q")
    seconds, oneway, mask, crossing = array("d"), array("b"), array("b"), array("q")
    for row in db.execute("SELECT way_id,segment_index,u,v,length_m,speed_kmh,oneway,vehicle_mask,crossing_way_id "
                          "FROM route_edges WHERE speed_kmh>=?", (BACKBONE_MIN_SPEED_KMH,)):
        way.append(row[0])
        index.append(row[1])
        u_id.append(row[2])
        v_id.append(row[3])
        seconds.append(row[4] / row[5] * 3.6)
        oneway.append(row[6])
        mask.append(row[7])
        crossing.append(row[8] or 0)
    if not way:
        return {"backbone_nodes": 0, "backbone_arcs": 0}

    ids = array("q")
    for column in (u_id, v_id):
        ids.extend(column)
    ids = array("q", sorted(ids))
    unique = array("q")
    for value in ids:
        if not unique or unique[-1] != value:
            unique.append(value)
    ids = unique
    count, segments = len(ids), len(way)
    # Two incidences per segment: 2*s sits at its u node, 2*s+1 at its v node.
    at = array("l", (bisect_left(ids, (v_id if k & 1 else u_id)[k >> 1]) for k in range(2 * segments)))
    start, order = _csr(count, at)

    def leaves(k: int) -> bool:
        return oneway[k >> 1] != (1 if k & 1 else -1)

    def enters(k: int) -> bool:
        return oneway[k >> 1] != (-1 if k & 1 else 1)

    junction = bytearray([1]) * count
    for node in range(count):
        if start[node + 1] - start[node] == 2:
            a, b = order[start[node]], order[start[node] + 1]
            if mask[a >> 1] == mask[b >> 1] and enters(a) == leaves(b) and enters(b) == leaves(a):
                junction[node] = 0

    tails, heads, arc_seconds = array("l"), array("l"), array("d")
    batch: list[tuple] = []
    insert = "INSERT INTO route_backbone_arcs VALUES(?,?,?,?,?,?)"
    for node in range(count):
        if not junction[node]:
            continue
        for slot in range(start[node], start[node + 1]):
            k = order[slot]
            if not leaves(k):
                continue
            total = 0.0
            blob, crossings = bytearray(), []
            while True:
                s, other = k >> 1, at[k ^ 1]
                total += seconds[s]
                blob += SEGMENT.pack(way[s], index[s], ids[other])
                if crossing[s] and crossing[s] not in crossings:
                    crossings.append(crossing[s])
                if junction[other]:
                    break
                first = order[start[other]]
                k = order[start[other] + 1] if first == (k ^ 1) else first
            if other == node:
                continue
            tails.append(node)
            heads.append(other)
            arc_seconds.append(total)
            batch.append((ids[node], ids[other], total, mask[k >> 1], bytes(blob),
                          struct.pack(f"<{len(crossings)}q", *crossings)))
            if len(batch) >= 5_000:
                db.executemany(insert, batch)
                batch.clear()
    db.executemany(insert, batch)
    db.execute("CREATE INDEX route_backbone_from ON route_backbone_arcs(u)")

    forward = (*_csr(count, tails), heads, arc_seconds)
    backward = (*_csr(count, heads), tails, arc_seconds)
    used = [node for node in range(count) if junction[node]]
    # Landmarks must sit in the main two-way-reachable network or their bounds are empty.
    core: list[int] = []
    for seed in used[::max(1, len(used) // 16)]:
        there, back = _distances(*forward, seed, count), _distances(*backward, seed, count)
        found = [n for n in used if there[n] < math.inf and back[n] < math.inf]
        if len(found) > len(core):
            core = found
        if len(core) > len(used) // 2:
            break
    coordinates = {n: db.execute("SELECT lat,lon FROM route_nodes WHERE osm_id=?", (ids[n],)).fetchone()
                   for n in core}
    directions = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
    landmarks = [max(core, key=lambda n: a * coordinates[n][0] + b * coordinates[n][1]) for a, b in directions]
    from_marks = [array("f", _distances(*forward, mark, count)) for mark in landmarks]
    to_marks = [array("f", _distances(*backward, mark, count)) for mark in landmarks]
    db.executemany("INSERT INTO route_backbone_nodes VALUES(?,?,?)", (
        (ids[n], array("f", (d[n] for d in from_marks)).tobytes(), array("f", (d[n] for d in to_marks)).tobytes())
        for n in used))
    db.execute("INSERT OR REPLACE INTO route_metadata VALUES('backbone_version','1')")
    db.commit()
    return {"backbone_segments": segments, "backbone_nodes": len(used), "backbone_arcs": len(tails),
            "backbone_core_nodes": len(core)}
