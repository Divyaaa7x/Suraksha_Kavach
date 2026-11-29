"""Coordinate-based road directions over the installed pilot RoadGraph.

Coordinates are snapped to eligible graph segments, then routed over virtual edge
splits. The unsnapped straight-line access gap is reported but never drawn as road.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from . import graph as G

EARTH_M = 6_371_000.0
VEHICLES = {"light", "medium", "heavy"}


@dataclass(frozen=True)
class Snap:
    edge_id: str
    fraction: float
    lat: float
    lon: float
    distance_m: float


@dataclass(frozen=True)
class Arc:
    arc_id: str
    road_edge_id: str
    start: str
    end: str
    length_m: float
    travel_time_s: float


def _valid_coordinate(value: tuple[float, float]) -> bool:
    return (isinstance(value, (tuple, list)) and len(value) == 2
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)
            and -90 <= value[0] <= 90 and -180 <= value[1] <= 180)


def _project(lat: float, lon: float, a: G.Node, b: G.Node) -> tuple[float, float, float, float]:
    """Return segment fraction and projected point distance using local metres."""
    cos_lat = math.cos(math.radians(lat))
    scale_x = math.pi / 180 * EARTH_M * cos_lat
    scale_y = math.pi / 180 * EARTH_M
    ax, ay = (a.lon - lon) * scale_x, (a.lat - lat) * scale_y
    bx, by = (b.lon - lon) * scale_x, (b.lat - lat) * scale_y
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    fraction = 0.0 if denom == 0 else min(1.0, max(0.0, -(ax * dx + ay * dy) / denom))
    px, py = ax + fraction * dx, ay + fraction * dy
    return fraction, a.lat + fraction * (b.lat - a.lat), a.lon + fraction * (b.lon - a.lon), math.hypot(px, py)


def _edge_eligible(graph: G.RoadGraph, edge: G.Edge, statuses: dict[str, str],
                   vehicle: str, policy: str) -> bool:
    if (not math.isfinite(edge.length_m) or edge.length_m <= 0
            or not math.isfinite(edge.speed_kmh) or edge.speed_kmh <= 0):
        return False
    if edge.allowed_vehicles and vehicle not in edge.allowed_vehicles:
        return False
    if not edge.crossing_id:
        return True
    crossing = graph.crossings.get(edge.crossing_id)
    if crossing is None:
        return False
    return G.edge_policy_decision(statuses.get(edge.crossing_id, G.UNKNOWN), vehicle, crossing, policy)[0]


def snap_coordinate(graph: G.RoadGraph, coordinate: tuple[float, float], *,
                    statuses: dict[str, str] | None = None, vehicle: str = "light",
                    policy: str = G.STRICT, max_snap_m: float = 500.0) -> Snap | None:
    """Snap a (latitude, longitude) point to the nearest eligible segment."""
    if not _valid_coordinate(coordinate):
        raise ValueError("coordinate must be finite latitude, longitude in range")
    if vehicle not in VEHICLES or policy not in (G.STRICT, G.UNVERIFIED_WARNING):
        raise ValueError("unsupported vehicle or route policy")
    if not math.isfinite(max_snap_m) or max_snap_m < 0:
        raise ValueError("max_snap_m must be a finite non-negative distance")
    statuses = statuses or {}
    lat, lon = coordinate
    nearest: Snap | None = None
    for edge in graph.edges.values():
        if not _edge_eligible(graph, edge, statuses, vehicle, policy):
            continue
        a, b = graph.nodes[edge.u], graph.nodes[edge.v]
        fraction, plat, plon, distance = _project(lat, lon, a, b)
        if distance <= max_snap_m and (nearest is None or (distance, edge.edge_id) < (nearest.distance_m, nearest.edge_id)):
            nearest = Snap(edge.edge_id, fraction, plat, plon, distance)
    return nearest


def _augment(graph: G.RoadGraph, snaps: dict[str, Snap], virtuals: dict[str, str],
             statuses: dict[str, str], vehicle: str, policy: str):
    nodes = {node_id: (n.lat, n.lon) for node_id, n in graph.nodes.items()}
    points: dict[str, list[tuple[float, str]]] = {}
    for role, snap in snaps.items():
        virtual = virtuals[role]
        nodes[virtual] = (snap.lat, snap.lon)
        points.setdefault(snap.edge_id, []).append((snap.fraction, virtual))
    arcs: list[Arc] = []
    for edge in graph.edges.values():
        if not _edge_eligible(graph, edge, statuses, vehicle, policy):
            continue
        cuts = [(0.0, edge.u), *sorted(points.get(edge.edge_id, [])), (1.0, edge.v)]
        for i, ((f0, n0), (f1, n1)) in enumerate(zip(cuts, cuts[1:])):
            length = edge.length_m * max(0.0, f1 - f0)
            time_s = length / (edge.speed_kmh / 3.6)
            arcs.append(Arc(f"{edge.edge_id}:{i}:f", edge.edge_id, n0, n1, length, time_s))
            if not edge.oneway:
                arcs.append(Arc(f"{edge.edge_id}:{i}:r", edge.edge_id, n1, n0, length, time_s))
    adjacency: dict[str, list[Arc]] = {node_id: [] for node_id in nodes}
    for arc in arcs:
        adjacency[arc.start].append(arc)
    return nodes, adjacency


def _virtual_ids(graph: G.RoadGraph) -> dict[str, str]:
    ids = {}
    for role in ("origin", "destination"):
        candidate = f"@directions:{role}"
        while candidate in graph.nodes or candidate in ids.values():
            candidate += "_"
        ids[role] = candidate
    return ids


def _shortest(adjacency: dict[str, list[Arc]], start: str, end: str,
              blocked_arcs: frozenset[str] = frozenset(), blocked_nodes: frozenset[str] = frozenset()):
    best = {start: 0.0}
    previous: dict[str, tuple[str, Arc]] = {}
    queue = [(0.0, start)]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost != best.get(node):
            continue
        if node == end:
            path: list[Arc] = []
            while node != start:
                prior, arc = previous[node]
                path.append(arc)
                node = prior
            path.reverse()
            return cost, path
        for arc in adjacency.get(node, ()):
            if arc.arc_id in blocked_arcs or arc.end in blocked_nodes:
                continue
            candidate = cost + arc.travel_time_s
            if candidate < best.get(arc.end, math.inf):
                best[arc.end] = candidate
                previous[arc.end] = (node, arc)
                heapq.heappush(queue, (candidate, arc.end))
    return None


def _alternatives(adjacency: dict[str, list[Arc]], start: str, end: str, count: int):
    """Return a small set of shortest deviations without unbounded all-edge spur scans."""
    first = _shortest(adjacency, start, end)
    if first is None:
        return []
    accepted = [first]
    candidates: dict[tuple[str, ...], tuple[float, list[Arc]]] = {}
    while len(accepted) <= count:
        _, prior_arcs = accepted[-1]
        prior_nodes = [start] + [arc.end for arc in prior_arcs]
        spur_indices = {0}
        if len(prior_nodes) > 2:
            for part in range(1, count + 1):
                index = round((len(prior_nodes) - 1) * part / (count + 1))
                if index < len(prior_nodes) - 1:
                    spur_indices.add(index)
        for spur_index in sorted(spur_indices):
            root_nodes = prior_nodes[:spur_index + 1]
            root_arcs = prior_arcs[:spur_index]
            banned = frozenset(route[1][spur_index].arc_id for route in accepted
                               if len(route[1]) > spur_index
                               and ([start] + [arc.end for arc in route[1][:spur_index]]) == root_nodes)
            spur = _shortest(adjacency, root_nodes[-1], end, banned, frozenset(root_nodes[:-1]))
            if spur is None:
                continue
            combined = root_arcs + spur[1]
            key = tuple(arc.arc_id for arc in combined)
            if all(key != tuple(arc.arc_id for arc in route[1]) for route in accepted):
                candidates[key] = (sum(arc.travel_time_s for arc in combined), combined)
        if not candidates:
            break
        key = min(candidates, key=lambda k: (candidates[k][0], k))
        accepted.append(candidates.pop(key))
    return accepted


def coordinate_routes(graph: G.RoadGraph, statuses: dict[str, str],
                      origin: tuple[float, float], destination: tuple[float, float], *,
                      vehicle: str = "light", policy: str = G.STRICT,
                      max_snap_m: float = 500.0, alternatives: int = 2) -> dict:
    """Route between coordinates over graph roads; ``alternatives`` is max 0..2.

    Returns one of ROUTE_CANDIDATE, NO_VERIFIED_ROUTE, ORIGIN_OUTSIDE_COVERAGE,
    DESTINATION_OUTSIDE_COVERAGE, or an error for invalid inputs.
    """
    if not _valid_coordinate(origin) or not _valid_coordinate(destination):
        raise ValueError("origin and destination must be finite latitude, longitude in range")
    if vehicle not in VEHICLES or policy not in (G.STRICT, G.UNVERIFIED_WARNING):
        raise ValueError("unsupported vehicle or route policy")
    if not isinstance(alternatives, int) or not 0 <= alternatives <= 2:
        raise ValueError("alternatives must be an integer from 0 to 2")
    snaps = {
        "origin": snap_coordinate(graph, origin, statuses=statuses, vehicle=vehicle, policy=policy, max_snap_m=max_snap_m),
        "destination": snap_coordinate(graph, destination, statuses=statuses, vehicle=vehicle, policy=policy, max_snap_m=max_snap_m),
    }
    if snaps["origin"] is None:
        return {"result": "ORIGIN_OUTSIDE_COVERAGE", "routes": [], "coverage": "installed graph only"}
    if snaps["destination"] is None:
        return {"result": "DESTINATION_OUTSIDE_COVERAGE", "routes": [], "coverage": "installed graph only"}
    virtuals = _virtual_ids(graph)
    nodes, adjacency = _augment(graph, snaps, virtuals, statuses, vehicle, policy)
    start, end = virtuals["origin"], virtuals["destination"]
    routes = _alternatives(adjacency, start, end, alternatives)
    if not routes:
        return {"result": "NO_VERIFIED_ROUTE" if policy == G.STRICT else "NO_ROUTE", "routes": [],
                "coverage": "installed graph only",
                "caveat": "No road route satisfies the direction, vehicle and crossing policy."}
    uncertain_edges = sorted({arc.road_edge_id for _, path in routes for arc in path
                              if (edge := graph.edges[arc.road_edge_id]).crossing_id
                              and G.edge_policy_decision(statuses.get(edge.crossing_id, G.UNKNOWN), vehicle,
                                  graph.crossings.get(edge.crossing_id), policy)[2]})
    results = []
    for rank, (cost, path) in enumerate(routes):
        node_path = [start] + [arc.end for arc in path]
        geometry = []
        for node_id in node_path:
            point = nodes[node_id]
            if not geometry or geometry[-1] != [point[0], point[1]]:
                geometry.append([point[0], point[1]])
        road_ids = []
        for arc in path:
            if not road_ids or road_ids[-1] != arc.road_edge_id:
                road_ids.append(arc.road_edge_id)
        results.append({"rank": rank + 1, "path": node_path, "edges": road_ids, "geometry": geometry,
                        "travel_time_s": round(cost, 1),
                        "distance_m": round(sum(arc.length_m for arc in path), 1),
                        "uncertain_edges": sorted({arc.road_edge_id for arc in path if arc.road_edge_id in uncertain_edges}),
                        "origin_snap": {"edge_id": snaps["origin"].edge_id, "distance_m": round(snaps["origin"].distance_m, 1)},
                        "destination_snap": {"edge_id": snaps["destination"].edge_id, "distance_m": round(snaps["destination"].distance_m, 1)}})
    caveat = ("Candidate follows the installed pilot road graph. Estimated time uses OSM road-class speeds; "
              "no live traffic or turn-by-turn maneuver data is included. Up to two representative alternatives "
              "are sampled and are not an exhaustive k-shortest ranking. Human verification is required.")
    if uncertain_edges:
        caveat += " Some route edges contain unverified crossings."
    return {"result": "ROUTE_CANDIDATE", "routes": results, "vehicle": vehicle, "policy": policy,
            "graph_version": graph.version(), "coverage": "installed graph only", "caveat": caveat}
