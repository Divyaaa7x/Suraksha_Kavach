"""Read-only runtime for the optional OSM statewide route database.

OSM crossing tags carry no passability status. This runtime therefore treats every
mapped crossing as UNKNOWN until a separately trusted field workflow exists.
"""
from __future__ import annotations

import heapq
import hashlib
import math
import sqlite3
import struct
from array import array
from pathlib import Path

from . import graph as G

VEHICLE_BITS = {"light": 1, "medium": 2, "heavy": 4}
MAX_SPEED_KMH = 90.0
MAX_RESULT_POINTS = 50_000
MAX_COORDINATE_SNAP_M = 5_000.0
MAX_COORDINATE_EXPANSIONS = 50_000
MAX_SNAP_EDGE_CANDIDATES = 50_000
# Share of the unchanged expansion cap spent on the exact all-roads search before the
# major-road overlay (when the database has one) takes over the middle of the journey.
LOCAL_SEARCH_SHARE = 0.4
# A snapped road that connects to fewer nodes than this is an isolated map fragment.
FRAGMENT_NODES = 500
MAX_FRAGMENT_SKIPS = 8
BACKBONE_MIN_SPEED_KMH = 35.0  # matches scripts/route_backbone.py
BACKBONE_SEGMENT = struct.Struct("<qiq")  # way_id, segment_index, node reached


def sample_route_points(points: list[list[float]]) -> tuple[list[list[float]], bool]:
    if len(points) <= MAX_RESULT_POINTS:
        return points, False
    stride = math.ceil((len(points) - 1) / (MAX_RESULT_POINTS - 1))
    sampled = points[::stride]
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled, True


def coordinate_snap_cell_radius(latitude: float, max_snap_m: float) -> int:
    """Cover max_snap_m with the 0.01° route-node grid, accounting for longitude scale."""
    longitude_cell_m = max(100.0, 1_111.95 * math.cos(math.radians(latitude)))
    cell_width_m = min(1_111.95, longitude_cell_m)
    return max(1, math.ceil(max_snap_m / cell_width_m))


class StatewideRoutes:
    def __init__(self, path: str | Path, expected_sha256: str | None = None):
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        if expected_sha256:
            digest = hashlib.sha256()
            with self.path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != expected_sha256:
                raise ValueError("statewide route database hash does not match the signed pack")
        self.db = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        required = {"route_nodes", "route_edges", "route_crossings", "route_places", "route_metadata"}
        found = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.has_route_edge_cells = "route_edge_cells" in found
        self.has_backbone = {"route_backbone_nodes", "route_backbone_arcs"} <= found
        if not required <= found:
            self.db.close()
            raise ValueError(f"statewide route database missing tables: {sorted(required - found)}")
        self.metadata = dict(self.db.execute("SELECT key,value FROM route_metadata"))
        if not self.metadata.get("source_sha256") or self.metadata.get("schema") != "1":
            self.db.close()
            raise ValueError("statewide route database metadata is incomplete")
        indexes = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        expected_index_groups = (
            {"route_edges_from", "route_edges_compact_from"},
            {"route_edges_to", "route_edges_compact_to"},
            {"route_edges_crossing", "route_edges_compact_crossing"},
            {"route_places_name"},
        )
        if missing := [sorted(group) for group in expected_index_groups if not (group & indexes)]:
            self.db.close()
            raise ValueError(f"statewide route database missing indexes: {missing}")

    def search_places(self, query: str, limit: int = 20) -> list[dict]:
        query = query.strip()
        if not query:
            return []
        prefix = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = self.db.execute(
            "SELECT place_id,kind,name,lat,lon,node_id,snap_distance_m FROM route_places "
            "WHERE node_id IS NOT NULL AND name LIKE ? ESCAPE '\\' COLLATE NOCASE "
            "ORDER BY CASE WHEN name=? COLLATE NOCASE THEN 0 ELSE 1 END,name,place_id LIMIT ?",
            (prefix, query, min(max(limit, 1), 50)),
        ).fetchall()
        return [{"place_id": str(r["place_id"]), "node_id": str(r["node_id"]), "kind": r["kind"],
                 "name": r["name"], "lat": r["lat"], "lon": r["lon"],
                 "snap_distance_m": r["snap_distance_m"]} for r in rows]

    @staticmethod
    def _heuristic(a: sqlite3.Row, b: sqlite3.Row) -> float:
        return StatewideRoutes._coordinate_heuristic(a["lat"], a["lon"], b["lat"], b["lon"])

    @staticmethod
    def _coordinate_heuristic(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
        p1, p2 = math.radians(lat_a), math.radians(lat_b)
        dp, dl = p2 - p1, math.radians(lon_b - lon_a)
        h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * 6_371_000 * math.asin(math.sqrt(h)) / (MAX_SPEED_KMH / 3.6)

    def compute(self, origin: str, destination: str, vehicle: str = "light", policy: str = G.STRICT,
                statuses: dict[str, str] | None = None) -> dict:
        if vehicle not in VEHICLE_BITS:
            return {"error": "vehicle must be light, medium or heavy"}
        if policy not in (G.STRICT, G.UNVERIFIED_WARNING):
            return {"error": "unsupported route policy"}
        try:
            start_id, end_id = int(origin), int(destination)
        except (TypeError, ValueError):
            return {"error": "origin and destination must be snapped route node IDs"}
        start = self.db.execute("SELECT osm_id,lat,lon FROM route_nodes WHERE osm_id=?", (start_id,)).fetchone()
        end = self.db.execute("SELECT osm_id,lat,lon FROM route_nodes WHERE osm_id=?", (end_id,)).fetchone()
        if start is None or end is None:
            return {"error": "unknown statewide route node"}
        if start_id == end_id:
            return {"result": "ROUTE_CANDIDATE", "path": [str(start_id)], "edges": [],
                    "geometry": [[start["lat"], start["lon"]]], "travel_time_s": 0.0,
                    "uncertain_edges": [], "policy": policy, "vehicle": vehicle,
                    "caveat": "No travel needed. OSM coverage is not a field inspection."}

        bit = VEHICLE_BITS[vehicle]
        statuses = statuses or {}
        best = {start_id: 0.0}
        previous: dict[int, tuple[int, sqlite3.Row]] = {}
        queue = [(self._heuristic(start, end), 0.0, start_id)]
        expanded = 0
        blocked_crossing_edges: set[tuple[int, int]] = set()
        while queue:
            _, cost, node = heapq.heappop(queue)
            if cost != best.get(node):
                continue
            if node == end_id:
                break
            expanded += 1
            # Each tagged crossing segment is UNKNOWN; strict rejects it, warning labels it.
            outgoing = self.db.execute(
                "SELECT e.*,c.kind FROM route_edges e LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
                "WHERE e.u=? AND e.oneway != -1 AND (e.vehicle_mask & ?) != 0 "
                "UNION ALL SELECT e.*,c.kind FROM route_edges e LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
                "WHERE e.v=? AND e.oneway != 1 AND (e.vehicle_mask & ?) != 0",
                (node, bit, node, bit),
            )
            for edge in outgoing:
                crossed = edge["crossing_way_id"] is not None
                if crossed:
                    crossing_id = f"OSM-W{edge['crossing_way_id']}"
                    # No statewide crossing IDs are trusted by the current event workflow.
                    eligible, _, _ = G.edge_policy_decision(
                        statuses.get(crossing_id, G.UNKNOWN), vehicle,
                        G.Crossing(crossing_id, edge["kind"] or "crossing"), policy,
                    )
                    if not eligible:
                        blocked_crossing_edges.add((edge["way_id"], edge["segment_index"]))
                        continue
                neighbor = edge["v"] if edge["u"] == node else edge["u"]
                travel = edge["length_m"] / (edge["speed_kmh"] / 3.6)
                candidate = cost + travel
                if candidate < best.get(neighbor, math.inf):
                    best[neighbor] = candidate
                    previous[neighbor] = (node, edge)
                    point = self.db.execute("SELECT osm_id,lat,lon FROM route_nodes WHERE osm_id=?", (neighbor,)).fetchone()
                    heapq.heappush(queue, (candidate + self._heuristic(point, end), candidate, neighbor))
        if end_id not in best:
            return {"result": "NO_VERIFIED_ROUTE" if policy == G.STRICT else "NO_ROUTE",
                    "path": [], "edges": [], "travel_time_s": None, "policy": policy, "vehicle": vehicle,
                    "expanded_nodes": expanded, "unverified_segments_excluded": len(blocked_crossing_edges),
                    "caveat": "No route satisfies the crossing-status, access and direction policy."}

        path_edges, node_ids = [], [end_id]
        current = end_id
        while current != start_id:
            prior, edge = previous[current]
            path_edges.append(edge)
            current = prior
            node_ids.append(current)
        node_ids.reverse()
        path_edges.reverse()
        geometry = []
        for node_id in node_ids:
            point = self.db.execute("SELECT lat,lon FROM route_nodes WHERE osm_id=?", (node_id,)).fetchone()
            geometry.append([point["lat"], point["lon"]])
        geometry, geometry_truncated = sample_route_points(geometry)
        path_uncertain = sorted({f"OSM-W{edge['crossing_way_id']}" for edge in path_edges
                                 if edge["crossing_way_id"] is not None and
                                 G.edge_policy_decision(
                                     statuses.get(f"OSM-W{edge['crossing_way_id']}", G.UNKNOWN), vehicle,
                                     G.Crossing(f"OSM-W{edge['crossing_way_id']}", edge["kind"] or "crossing"),
                                     policy,
                                 )[2]})
        caveat = ("Route includes OSM-tagged crossings with UNKNOWN status; human verification is required. "
                  "OSM tags do not establish passability or structural safety." if path_uncertain else
                  "OSM coverage is not a field inspection; human review is required.")
        if geometry_truncated:
            caveat += " Display geometry was downsampled to 50,000 points; it is not turn-by-turn navigation."
        return {"result": "ROUTE_CANDIDATE", "path": list(map(str, node_ids)),
                "edges": [f"R{e['way_id']}.{e['segment_index']}" for e in path_edges],
                "geometry": geometry, "travel_time_s": round(best[end_id], 1),
                "uncertain_crossings": path_uncertain, "uncertain_edges": path_uncertain,
                "geometry_truncated": geometry_truncated,
                "expanded_nodes": expanded, "unverified_segments_excluded": len(blocked_crossing_edges),
                "policy": policy, "vehicle": vehicle, "caveat": caveat}

    @staticmethod
    def _project_to_segment(lat: float, lon: float, u_lat: float, u_lon: float,
                            v_lat: float, v_lon: float) -> tuple[float, float, float, float]:
        """Return fraction, projected lat/lon and local-metre distance to a short OSM segment."""
        scale_x = math.pi / 180 * 6_371_000 * math.cos(math.radians(lat))
        scale_y = math.pi / 180 * 6_371_000
        ux, uy = (u_lon - lon) * scale_x, (u_lat - lat) * scale_y
        vx, vy = (v_lon - lon) * scale_x, (v_lat - lat) * scale_y
        dx, dy = vx - ux, vy - uy
        denom = dx * dx + dy * dy
        fraction = 0.0 if denom == 0 else min(1.0, max(0.0, -(ux * dx + uy * dy) / denom))
        px, py = ux + fraction * dx, uy + fraction * dy
        return fraction, u_lat + fraction * (v_lat - u_lat), u_lon + fraction * (v_lon - u_lon), math.hypot(px, py)

    def _fragment(self, snap: dict, vehicle: str, outward: bool) -> set[int] | None:
        """Nodes reachable from (outward) or able to reach a snapped segment, if only a few.

        Crossing status is deliberately ignored: only roads that the map itself cuts off
        may be skipped, never a road separated by a closed or unverified crossing.
        """
        bit = VEHICLE_BITS[vehicle]
        first, second = ("u", "v") if outward else ("v", "u")
        sql = (f"SELECT {second} FROM route_edges WHERE {first}=? AND oneway != -1 AND (vehicle_mask & ?) != 0 "
               f"UNION ALL SELECT {first} FROM route_edges WHERE {second}=? AND oneway != 1 "
               "AND (vehicle_mask & ?) != 0")
        ahead, behind = (snap["v"], snap["u"]) if outward else (snap["u"], snap["v"])
        seen = set()
        if snap["oneway"] != -1:
            seen.add(ahead)
        if snap["oneway"] != 1:
            seen.add(behind)
        stack = list(seen)
        while stack:
            node = stack.pop()
            for (neighbor,) in self.db.execute(sql, (node, bit, node, bit)):
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
            if len(seen) >= FRAGMENT_NODES:
                return None
        return seen

    def _connected_snap(self, snap: dict, other: dict, outward: bool, lat: float, lon: float,
                        max_snap_m: float, vehicle: str, policy: str,
                        statuses: dict[str, str]) -> tuple[dict, int]:
        """Pass over isolated fragments; keep the nearest road if nothing connected is in range."""
        skipped: set[tuple[int, int]] = set()
        candidate = snap
        while len(skipped) < MAX_FRAGMENT_SKIPS:
            fragment = self._fragment(candidate, vehicle, outward)
            if fragment is None or other["u"] in fragment or other["v"] in fragment:
                return candidate, len(skipped)
            skipped.add((candidate["way_id"], candidate["segment_index"]))
            candidate = self._coordinate_snap(lat, lon, max_snap_m, vehicle, policy, statuses, skipped)
            if candidate is None or candidate.get("error"):
                break
        return snap, 0

    def _coordinate_snap(self, lat: float, lon: float, max_snap_m: float, vehicle: str,
                         policy: str, statuses: dict[str, str],
                         skip: set[tuple[int, int]] = frozenset()) -> dict | None:
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "route_node_cells" not in tables:
            return None
        # The builder stores nodes in 0.01-degree cells. Use the local longitude scale
        # and avoid an extra ring that can exceed the candidate bound in dense cities.
        radius = coordinate_snap_cell_radius(lat, max_snap_m)
        cell_x, cell_y = math.floor(lon / 0.01), math.floor(lat / 0.01)
        candidate_sql = (
            "SELECT e.*,u.lat AS u_lat,u.lon AS u_lon,v.lat AS v_lat,v.lon AS v_lon,c.kind "
            "FROM route_edges e JOIN route_nodes u ON u.osm_id=e.u "
            "JOIN route_nodes v ON v.osm_id=e.v LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
            "WHERE e.u IN (SELECT osm_id FROM route_node_cells WHERE cell_x BETWEEN ? AND ? AND cell_y BETWEEN ? AND ?) "
            "UNION "
            "SELECT e.*,u.lat AS u_lat,u.lon AS u_lon,v.lat AS v_lat,v.lon AS v_lon,c.kind "
            "FROM route_edges e JOIN route_nodes u ON u.osm_id=e.u "
            "JOIN route_nodes v ON v.osm_id=e.v LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
            "WHERE e.v IN (SELECT osm_id FROM route_node_cells WHERE cell_x BETWEEN ? AND ? AND cell_y BETWEEN ? AND ?) "
        )
        bounds = (cell_x - radius, cell_x + radius, cell_y - radius, cell_y + radius)
        params = (*bounds, *bounds)
        if self.has_route_edge_cells:
            candidate_sql += (
                " UNION SELECT e.*,u.lat AS u_lat,u.lon AS u_lon,v.lat AS v_lat,v.lon AS v_lon,c.kind "
                "FROM route_edge_cells s JOIN route_edges e ON e.way_id=s.way_id AND e.segment_index=s.segment_index "
                "JOIN route_nodes u ON u.osm_id=e.u JOIN route_nodes v ON v.osm_id=e.v "
                "LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
                "WHERE s.cell_x BETWEEN ? AND ? AND s.cell_y BETWEEN ? AND ?"
            )
            params += bounds
        rows = self.db.execute(candidate_sql + " LIMIT ?",
                               (*params, MAX_SNAP_EDGE_CANDIDATES + 1)).fetchall()
        if len(rows) > MAX_SNAP_EDGE_CANDIDATES:
            return {"error": "candidate_limit"}
        bit = VEHICLE_BITS[vehicle]
        nearest = None
        for edge in rows:
            length, speed = edge["length_m"], edge["speed_kmh"]
            if (not math.isfinite(length) or length <= 0 or not math.isfinite(speed)
                    or speed <= 0 or speed > MAX_SPEED_KMH or edge["vehicle_mask"] & bit == 0
                    or (edge["way_id"], edge["segment_index"]) in skip):
                continue
            crossing_id = f"OSM-W{edge['crossing_way_id']}" if edge["crossing_way_id"] is not None else None
            if crossing_id:
                eligible, _, _ = G.edge_policy_decision(
                    statuses.get(crossing_id, G.UNKNOWN), vehicle,
                    G.Crossing(crossing_id, edge["kind"] or "crossing"), policy,
                )
                if not eligible:
                    continue
            fraction, snap_lat, snap_lon, distance = self._project_to_segment(
                lat, lon, edge["u_lat"], edge["u_lon"], edge["v_lat"], edge["v_lon"])
            if distance > max_snap_m:
                continue
            key = (distance, edge["way_id"], edge["segment_index"])
            if nearest is None or key < nearest[0]:
                nearest = (key, {"way_id": edge["way_id"], "segment_index": edge["segment_index"],
                    "u": edge["u"], "v": edge["v"], "u_lat": edge["u_lat"], "u_lon": edge["u_lon"],
                    "v_lat": edge["v_lat"], "v_lon": edge["v_lon"], "length_m": length,
                    "speed_kmh": speed, "oneway": edge["oneway"], "vehicle_mask": edge["vehicle_mask"],
                    "crossing_id": crossing_id, "crossing_kind": edge["kind"] or "crossing",
                    "fraction": fraction, "lat": snap_lat,
                    "lon": snap_lon, "distance_m": distance})
        return nearest[1] if nearest else None

    def _backbone_search(self, entries: dict[int, float], exits: dict[int, float], bit: int,
                         crossing_open, budget: int) -> tuple[tuple | None, int]:
        """Landmark A* over the major-road overlay between locally reached junctions.

        Returns ((total_s, entry, exit, segment_rows, node_ids) or None, expansions).
        """
        marks: dict[int, tuple[array, array] | None] = {}

        def landmark(node: int):
            if node not in marks:
                row = self.db.execute("SELECT from_landmarks,to_landmarks FROM route_backbone_nodes "
                                      "WHERE osm_id=?", (node,)).fetchone()
                marks[node] = None if row is None else (array("f", row[0]), array("f", row[1]))
            return marks[node]

        starts = {n: c for n, c in entries.items() if landmark(n) is not None}
        goals = {n: c for n, c in exits.items() if landmark(n) is not None}
        if not starts or not goals:
            return None, 0
        size = len(landmark(next(iter(goals)))[0])
        # d(v,t)+c(t) >= d(L,t)+c(t)-d(L,v) and >= d(v,L)-(d(t,L)-c(t)), minimised over goals t.
        reach = [min(landmark(t)[0][i] + c for t, c in goals.items()) for i in range(size)]
        leave = [max(landmark(t)[1][i] - c for t, c in goals.items()) for i in range(size)]
        floor = min(goals.values())

        def heuristic(node: int) -> float:
            from_mark, to_mark = landmark(node)
            value = floor
            for i in range(size):
                for bound in (reach[i] - from_mark[i], to_mark[i] - leave[i]):
                    if value < bound < math.inf:
                        value = bound
            return max(floor, value - 0.1)  # float32 rounding margin

        best = dict(starts)
        previous: dict[int, tuple[int, bytes]] = {}
        queue = [(cost + heuristic(node), cost, node) for node, cost in starts.items()]
        heapq.heapify(queue)
        found: tuple[float, int] | None = None
        expanded = 0
        while queue:
            estimate, cost, node = heapq.heappop(queue)
            if found is not None and estimate >= found[0]:
                break
            if cost != best[node]:
                continue
            if node in goals and (found is None or cost + goals[node] < found[0]):
                found = (cost + goals[node], node)
            if expanded >= budget:
                break
            expanded += 1
            for arc in self.db.execute("SELECT v,seconds,segments,crossings FROM route_backbone_arcs "
                                       "WHERE u=? AND (vehicle_mask & ?) != 0", (node, bit)):
                neighbor, candidate = arc["v"], cost + arc["seconds"]
                if candidate >= best.get(neighbor, math.inf) or landmark(neighbor) is None:
                    continue
                if not all(crossing_open(way) for (way,) in struct.iter_unpack("<q", arc["crossings"])):
                    continue
                best[neighbor] = candidate
                previous[neighbor] = (node, arc["segments"])
                heapq.heappush(queue, (candidate + heuristic(neighbor), candidate, neighbor))
        if found is None:
            return None, expanded
        total, exit_node = found
        chain: list[bytes] = []
        entry = exit_node
        while entry in previous:
            entry, blob = previous[entry]
            chain.append(blob)
        rows, nodes = [], []
        for blob in reversed(chain):
            for way_id, segment_index, reached in BACKBONE_SEGMENT.iter_unpack(blob):
                rows.append(self.db.execute(
                    "SELECT e.*,c.kind FROM route_edges e LEFT JOIN route_crossings c ON c.way_id=e.crossing_way_id "
                    "WHERE e.way_id=? AND e.segment_index=?", (way_id, segment_index)).fetchone())
                nodes.append(reached)
        return (total, entry, exit_node, rows, nodes), expanded

    def compute_coordinates(self, origin_lat: float, origin_lon: float,
                            destination_lat: float, destination_lon: float,
                            vehicle: str = "light", policy: str = G.STRICT, *,
                            statuses: dict[str, str] | None = None,
                            max_snap_m: float = 1_500.0,
                            max_expanded_nodes: int = MAX_COORDINATE_EXPANSIONS) -> dict:
        """Route arbitrary coordinates over the installed statewide road DB.

        Coordinate snapping requires the optional `route_node_cells` grid. Results use
        [latitude, longitude] geometry. No alternative ranking or maneuver instructions
        are implied by this shortest road route.
        """
        coords = (origin_lat, origin_lon, destination_lat, destination_lon)
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in coords) \
                or not (-90 <= origin_lat <= 90 and -90 <= destination_lat <= 90
                        and -180 <= origin_lon <= 180 and -180 <= destination_lon <= 180):
            return {"error": "coordinates must be finite latitude/longitude values in range"}
        if vehicle not in VEHICLE_BITS:
            return {"error": "vehicle must be light, medium or heavy"}
        if policy not in (G.STRICT, G.UNVERIFIED_WARNING):
            return {"error": "unsupported route policy"}
        if not math.isfinite(max_snap_m) or not 0 < max_snap_m <= MAX_COORDINATE_SNAP_M:
            return {"error": f"max_snap_m must be greater than 0 and at most {MAX_COORDINATE_SNAP_M:g}"}
        if not isinstance(max_expanded_nodes, int) or not 1 <= max_expanded_nodes <= MAX_COORDINATE_EXPANSIONS:
            return {"error": f"max_expanded_nodes must be from 1 to {MAX_COORDINATE_EXPANSIONS}"}
        statuses = statuses or {}
        has_cells = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='route_node_cells'").fetchone()
        if not has_cells:
            return {"result": "COORDINATE_ROUTING_UNAVAILABLE", "routes": [],
                    "caveat": "This route package has no route_node_cells spatial index; rebuild it with coordinate snapping enabled."}
        origin = self._coordinate_snap(origin_lat, origin_lon, max_snap_m, vehicle, policy, statuses)
        destination = self._coordinate_snap(destination_lat, destination_lon, max_snap_m, vehicle, policy, statuses)
        for snap in (origin, destination):
            if snap and snap.get("error"):
                return {"result": "SEARCH_LIMIT_REACHED", "routes": [],
                        "caveat": "Too many road segments fall inside the snap search cells; reduce max_snap_m."}
        if origin is None:
            return {"result": "ORIGIN_OUTSIDE_COVERAGE", "routes": [], "coverage": self.metadata.get("scope", "installed route graph")}
        if destination is None:
            return {"result": "DESTINATION_OUTSIDE_COVERAGE", "routes": [], "coverage": self.metadata.get("scope", "installed route graph")}

        bit = VEHICLE_BITS[vehicle]
        origin, origin_skips = self._connected_snap(origin, destination, True, origin_lat, origin_lon,
                                                    max_snap_m, vehicle, policy, statuses)
        destination, destination_skips = self._connected_snap(destination, origin, False, destination_lat,
                                                              destination_lon, max_snap_m, vehicle, policy,
                                                              statuses)
        kinds: dict[int, str] = {}

        def crossing_open(way_id: int) -> bool:
            if way_id not in kinds:
                row = self.db.execute("SELECT kind FROM route_crossings WHERE way_id=?", (way_id,)).fetchone()
                kinds[way_id] = row["kind"] if row else "crossing"
            crossing_id = f"OSM-W{way_id}"
            return G.edge_policy_decision(statuses.get(crossing_id, G.UNKNOWN), vehicle,
                                          G.Crossing(crossing_id, kinds[way_id]), policy)[0]

        def crossing_allowed(edge: sqlite3.Row) -> tuple[bool, bool, str | None]:
            if edge["crossing_way_id"] is None:
                return True, False, None
            crossing_id = f"OSM-W{edge['crossing_way_id']}"
            allowed, _, uncertain = G.edge_policy_decision(
                statuses.get(crossing_id, G.UNKNOWN), vehicle,
                G.Crossing(crossing_id, edge["kind"] or "crossing"), policy,
            )
            return allowed, uncertain, crossing_id

        def travel_leg(edge: dict, fraction: float, toward_v: bool) -> tuple[int, float, float] | None:
            # toward_v is u->v. One-way values match the statewide runtime: +1 is u->v, -1 v->u.
            if (edge["vehicle_mask"] & bit) == 0 or (toward_v and edge["oneway"] == -1) or (not toward_v and edge["oneway"] == 1):
                return None
            part = 1 - fraction if toward_v else fraction
            length = edge["length_m"] * part
            return (edge["v"] if toward_v else edge["u"], length,
                    length / edge["speed_kmh"] * 3.6)

        # Seeds represent travel from the origin snap to an endpoint; suffixes represent
        # travel from an endpoint to the destination snap.
        seeds: dict[int, tuple[float, float, dict, bool]] = {}
        for toward_v in (False, True):
            leg = travel_leg(origin, origin["fraction"], toward_v)
            if leg is not None:
                node, distance, seconds = leg
                prior = seeds.get(node)
                if prior is None or seconds < prior[0]:
                    seeds[node] = (seconds, distance, origin, toward_v)
        suffixes: dict[int, list[tuple[float, float, dict, bool]]] = {}
        for toward_v in (False, True):
            # suffix toward the snap goes u->snap when toward_v, v->snap otherwise.
            allowed = ((toward_v and destination["oneway"] != -1)
                       or (not toward_v and destination["oneway"] != 1))
            if not allowed or destination["vehicle_mask"] & bit == 0:
                continue
            part = destination["fraction"] if toward_v else 1 - destination["fraction"]
            length = destination["length_m"] * part
            node = destination["u"] if toward_v else destination["v"]
            suffixes.setdefault(node, []).append((length / destination["speed_kmh"] * 3.6,
                                                   length, destination, toward_v))

        # Same-segment direct travel is a real road leg and may be better than visiting a node.
        direct = None
        if (origin["way_id"], origin["segment_index"]) == (destination["way_id"], destination["segment_index"]):
            delta = destination["fraction"] - origin["fraction"]
            direction = delta >= 0
            if ((direction and origin["oneway"] != -1) or (not direction and origin["oneway"] != 1)):
                length = abs(delta) * origin["length_m"]
                direct = {"cost": length / origin["speed_kmh"] * 3.6, "distance": length,
                          "nodes": [], "edges": [origin], "geometry": [[origin["lat"], origin["lon"]],
                                                                            [destination["lat"], destination["lon"]]]}

        # Search from both snapped endpoints. This keeps the expansion bound shared while
        # reducing the explored road area for long routes in the statewide graph.
        best = {node: seed[0] for node, seed in seeds.items()}
        reverse_suffix = {node: min(options, key=lambda item: item[0])
                          for node, options in suffixes.items()}
        reverse_best = {node: suffix[0] for node, suffix in reverse_suffix.items()}
        previous: dict[int, tuple[int, sqlite3.Row]] = {}
        next_node: dict[int, tuple[int, sqlite3.Row]] = {}

        forward_queue = [(cost, node) for node, cost in best.items()]
        reverse_queue = [(cost, node) for node, cost in reverse_best.items()]
        heapq.heapify(forward_queue)
        heapq.heapify(reverse_queue)
        target: tuple[float, int] | None = None
        expanded = 0
        blocked: set[tuple[int, int]] = set()

        local_budget = (max(1, int(max_expanded_nodes * LOCAL_SEARCH_SHARE))
                        if self.has_backbone else max_expanded_nodes)
        unfinished = False

        def relax(node: int, cost: float, forward: bool, queue: list, major_only: bool = False):
            """Expand one node of either search, yielding neighbours whose cost improved."""
            costs = best if forward else reverse_best
            here, there = ("u", "v") if forward else ("v", "u")
            major = f" AND e.speed_kmh >= {BACKBONE_MIN_SPEED_KMH}" if major_only else ""
            select = ("SELECT e.*,c.kind FROM route_edges e LEFT JOIN route_crossings c "
                      "ON c.way_id=e.crossing_way_id ")
            sql = (f"{select}WHERE e.{here}=? AND e.oneway != -1 AND (e.vehicle_mask & ?) != 0{major} "
                   f"UNION ALL {select}WHERE e.{there}=? AND e.oneway != 1 AND (e.vehicle_mask & ?) != 0{major}")
            for edge in self.db.execute(sql, (node, bit, node, bit)):
                allowed, _, crossing_id = crossing_allowed(edge)
                if not allowed:
                    if crossing_id:
                        blocked.add((edge["way_id"], edge["segment_index"]))
                    continue
                neighbor = edge["v"] if edge["u"] == node else edge["u"]
                length, speed = edge["length_m"], edge["speed_kmh"]
                if not math.isfinite(length) or length <= 0 or not math.isfinite(speed) or speed <= 0 or speed > MAX_SPEED_KMH:
                    continue
                candidate = cost + length / speed * 3.6
                if candidate < costs.get(neighbor, math.inf):
                    costs[neighbor] = candidate
                    if forward:
                        previous[neighbor] = (node, edge)
                    else:
                        next_node[neighbor] = (node, edge)
                        reverse_suffix[neighbor] = reverse_suffix[node]
                    heapq.heappush(queue, (candidate, neighbor))
                    yield neighbor, candidate

        def finish_chains(frontier: list, forward: bool, budget: int) -> int:
            """Carry the local frontier along major roads to the next junction ahead.

            Without this a route could double back to a junction behind the point where
            the local search happened to stop.
            """
            costs = best if forward else reverse_best
            queue = list(frontier)
            used = 0
            while queue and used < budget:
                cost, node = heapq.heappop(queue)
                if cost != costs.get(node) or self.db.execute(
                        "SELECT 1 FROM route_backbone_nodes WHERE osm_id=?", (node,)).fetchone():
                    continue
                used += 1
                for _ in relax(node, cost, forward, queue, major_only=True):
                    pass
            return used

        def clean(queue: list[tuple[float, int]], costs: dict[int, float]) -> None:
            while queue and queue[0][0] != costs.get(queue[0][1]):
                heapq.heappop(queue)

        while forward_queue and reverse_queue:
            clean(forward_queue, best)
            clean(reverse_queue, reverse_best)
            if not forward_queue or not reverse_queue:
                break
            if target is not None and forward_queue[0][0] + reverse_queue[0][0] >= target[0]:
                break
            forward = forward_queue[0][0] <= reverse_queue[0][0]
            queue = forward_queue if forward else reverse_queue
            cost, node = heapq.heappop(queue)
            if expanded >= local_budget:
                heapq.heappush(queue, (cost, node))  # keep it on the frontier
                unfinished = True
                break
            expanded += 1
            if node in (reverse_best if forward else best):
                total = cost + (reverse_best if forward else best)[node]
                if target is None or total < target[0]:
                    target = (total, node)
            other_costs = reverse_best if forward else best
            for neighbor, candidate in relax(node, cost, forward, queue):
                if neighbor in other_costs:
                    total = candidate + other_costs[neighbor]
                    if target is None or total < target[0]:
                        target = (total, neighbor)

        strategy = "exact_all_roads"
        bridge = None
        if unfinished:
            found = None
            if self.has_backbone:
                spare = (max_expanded_nodes - expanded) // 2
                for frontier, forward in ((forward_queue, True), (reverse_queue, False)):
                    expanded += finish_chains(frontier, forward, spare // 2)
                found, used = self._backbone_search(best, reverse_best, bit, crossing_open,
                                                    max_expanded_nodes - expanded)
                expanded += used
            if found is not None and (target is None or found[0] < target[0]):
                total, entry, exit_node, edges, nodes = found
                target = (total, entry)
                bridge = (exit_node, edges, nodes)
                strategy = "major_road_overlay"
            elif found is None:
                # An unproven meeting point is not reported: no route claim without a finished search.
                return {"result": "SEARCH_LIMIT_REACHED", "routes": [], "expanded_nodes": expanded,
                        "policy": policy, "vehicle": vehicle,
                        "caveat": "No route was found within the bounded search. This does not prove that none exists."}
        route = direct
        if target is not None:
            _, meet_node = target
            node_ids = [meet_node]
            graph_edges = []
            current = meet_node
            while current in previous:
                prior, edge = previous[current]
                graph_edges.append(edge)
                current = prior
                node_ids.append(current)
            node_ids.reverse()
            graph_edges.reverse()
            seed = seeds[node_ids[0]]
            current = meet_node
            if bridge is not None:
                current, bridge_edges, bridge_nodes = bridge
                graph_edges.extend(bridge_edges)
                node_ids.extend(bridge_nodes)
            exit_node = current
            while current in next_node:
                following, edge = next_node[current]
                graph_edges.append(edge)
                current = following
                node_ids.append(current)
            suffix = reverse_suffix[exit_node]
            route_edges = [seed[2], *graph_edges, suffix[2]]
            distance = seed[1] + sum(edge["length_m"] for edge in graph_edges) + suffix[1]
            total_time = seed[0] + sum(edge["length_m"] / edge["speed_kmh"] * 3.6 for edge in graph_edges) + suffix[0]
            geometry = [[origin["lat"], origin["lon"]]]
            for node_id in node_ids:
                point = self.db.execute("SELECT lat,lon FROM route_nodes WHERE osm_id=?", (node_id,)).fetchone()
                if point and geometry[-1] != [point["lat"], point["lon"]]:
                    geometry.append([point["lat"], point["lon"]])
            if geometry[-1] != [destination["lat"], destination["lon"]]:
                geometry.append([destination["lat"], destination["lon"]])
            route = {"cost": total_time, "distance": distance, "nodes": node_ids,
                     "edges": route_edges, "geometry": geometry}
        if direct is not None and (route is None or direct["cost"] < route["cost"]):
            route = direct
        if route is None:
            return {"result": "NO_VERIFIED_ROUTE" if policy == G.STRICT else "NO_ROUTE", "routes": [],
                    "travel_time_s": None, "distance_m": None, "expanded_nodes": expanded,
                    "unverified_segments_excluded": len(blocked), "policy": policy, "vehicle": vehicle,
                    "caveat": "No road route satisfies direction, vehicle access and crossing-status policy."}

        uncertain_crossings = set()
        for edge in route["edges"]:
            if "crossing_id" in edge.keys():
                crossing_id = edge["crossing_id"]
                kind = edge["crossing_kind"]
            else:
                crossing_id = f"OSM-W{edge['crossing_way_id']}" if edge["crossing_way_id"] is not None else None
                kind = edge["kind"] or "crossing"
            if crossing_id and G.edge_policy_decision(
                    statuses.get(crossing_id, G.UNKNOWN), vehicle, G.Crossing(crossing_id, kind), policy)[2]:
                uncertain_crossings.add(crossing_id)
        uncertain_crossings = sorted(uncertain_crossings)
        geometry, truncated = sample_route_points(route["geometry"])
        note = ""
        if strategy == "major_road_overlay":
            note = (" Long-distance search: all roads near both ends and tertiary roads or above in between; "
                    "a faster route over minor roads may exist.")
        if origin_skips or destination_skips:
            note += " An isolated map fragment nearer a requested point was skipped; check the snap distance."
        caveat = ("Road geometry comes from the installed statewide OSM graph; travel time uses OSM road-class speeds, "
                  "not live traffic. No turn-by-turn maneuvers or alternatives are included. OSM coverage is not a field survey.")
        if uncertain_crossings:
            caveat += " Route includes crossing(s) whose current status is unverified; human review is required."
        if truncated:
            caveat += " Display geometry was downsampled to the configured point cap."
        caveat += note
        return {"result": "ROUTE_CANDIDATE", "routes": [{"rank": 1,
                "path": ["@origin", *map(str, route["nodes"]), "@destination"],
                "edges": [f"R{edge['way_id']}.{edge['segment_index']}" for edge in route["edges"]],
                "geometry": geometry, "travel_time_s": round(route["cost"], 1),
                "distance_m": round(route["distance"], 1), "origin_snap_distance_m": round(origin["distance_m"], 1),
                "destination_snap_distance_m": round(destination["distance_m"], 1),
                "uncertain_crossings": uncertain_crossings}],
                "travel_time_s": round(route["cost"], 1), "distance_m": round(route["distance"], 1),
                "geometry_truncated": truncated, "expanded_nodes": expanded, "search_strategy": strategy,
                "unverified_segments_excluded": len(blocked), "policy": policy, "vehicle": vehicle,
                "coverage": self.metadata.get("scope", "installed route graph"), "caveat": caveat}
