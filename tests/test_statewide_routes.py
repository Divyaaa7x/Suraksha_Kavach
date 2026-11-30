import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from kavach import statewide_routes as statewide
from kavach.statewide_routes import MAX_RESULT_POINTS, StatewideRoutes, sample_route_points
from kavach.api import create_app
from kavach.pack import build_pack
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import route_backbone
from route_backbone import build_backbone


def route_db(path):
    with sqlite3.connect(path) as db:
        db.executescript("""
          CREATE TABLE route_nodes(osm_id INTEGER PRIMARY KEY,lat REAL,lon REAL);
          CREATE TABLE route_edges(way_id INTEGER,segment_index INTEGER,u INTEGER,v INTEGER,length_m REAL,
            speed_kmh REAL,oneway INTEGER,vehicle_mask INTEGER,crossing_way_id INTEGER,
            PRIMARY KEY(way_id,segment_index)) WITHOUT ROWID;
          CREATE TABLE route_crossings(way_id INTEGER PRIMARY KEY,kind TEXT);
          CREATE TABLE route_node_cells(cell_x INTEGER NOT NULL,cell_y INTEGER NOT NULL,osm_id INTEGER NOT NULL,
            PRIMARY KEY(cell_x,cell_y,osm_id)) WITHOUT ROWID;
          CREATE TABLE route_edge_cells(cell_x INTEGER NOT NULL,cell_y INTEGER NOT NULL,way_id INTEGER NOT NULL,
            segment_index INTEGER NOT NULL,PRIMARY KEY(cell_x,cell_y,way_id,segment_index)) WITHOUT ROWID;
          CREATE TABLE route_places(place_id INTEGER PRIMARY KEY,kind TEXT,name TEXT,lat REAL,lon REAL,node_id INTEGER,snap_distance_m REAL);
          CREATE TABLE route_metadata(key TEXT PRIMARY KEY,value TEXT);
          CREATE INDEX route_edges_from ON route_edges(u);
          CREATE INDEX route_edges_to ON route_edges(v);
          CREATE INDEX route_edges_crossing ON route_edges(crossing_way_id);
          CREATE INDEX route_places_name ON route_places(name COLLATE NOCASE);
        """)
        db.executemany("INSERT INTO route_metadata VALUES(?,?)", [
            ("schema", "1"), ("source_sha256", "abc"), ("scope", "test route grid"),
            ("region_codes", "IN-TG,IN-AP"), ("region_names", "Telangana,Andhra Pradesh")])
        db.executemany("INSERT INTO route_nodes VALUES(?,?,?)", [
            (1, 17.0, 78.0), (2, 17.0, 78.01), (3, 17.01, 78.0), (4, 17.01, 78.01),
            (5, 17.1, 78.0), (6, 17.1, 78.01), (7, 17.2, 78.0), (8, 17.2, 78.01),
            (9, 17.3, 78.0), (10, 17.3, 78.05),
        ])
        db.executemany("INSERT INTO route_edges VALUES(?,?,?,?,?,?,?,?,?)", [
            (10, 0, 1, 2, 100, 50, 0, 7, 100),  # crossing shortcut
            (11, 0, 1, 3, 300, 50, 0, 7, None),
            (12, 0, 3, 2, 300, 50, 0, 7, None),
            (13, 0, 2, 4, 100, 50, 1, 1, None), # light-only one-way
            (14, 0, 3, 4, 100, 50, -1, 7, None), # reverse-only direction
            (15, 0, 5, 6, 1000, 40, 1, 1, None), # disconnected light-only segment
            (16, 0, 7, 8, 1000, 40, 0, 7, None), # separate disconnected component
            (17, 0, 9, 10, 5000, 50, 0, 7, None), # long segment indexed along its interior
        ])
        db.executemany("INSERT INTO route_node_cells VALUES(?,?,?)", [
            (int(lon // 0.01), int(lat // 0.01), node_id)
            for node_id, lat, lon in db.execute("SELECT osm_id,lat,lon FROM route_nodes")
        ])
        db.executemany("INSERT INTO route_edge_cells VALUES(?,?,?,?)", [
            (cell_x, 1730, 17, 0) for cell_x in range(7800, 7806)
        ])
        db.execute("INSERT INTO route_crossings VALUES(100,'bridge')")
        db.execute("INSERT INTO route_places VALUES(1,'town','Alpha',17,78,1,2)")


@pytest.fixture
def routes(tmp_path):
    path = tmp_path / "routes.sqlite"
    route_db(path)
    return StatewideRoutes(path)


def test_search_returns_only_snapped_places(routes):
    assert routes.search_places("alp")[0]["node_id"] == "1"
    assert routes.search_places("missing") == []


def test_unknown_crossing_is_blocked_in_strict_and_flagged_in_warning(routes):
    strict = routes.compute("1", "2")
    assert strict["result"] == "ROUTE_CANDIDATE"
    assert "R10.0" not in strict["edges"]
    assert strict["uncertain_crossings"] == []
    warning = routes.compute("1", "2", policy="unverified_warning")
    assert warning["result"] == "ROUTE_CANDIDATE"
    assert warning["uncertain_crossings"] == ["OSM-W100"]
    assert "UNKNOWN status" in warning["caveat"]


def test_closed_and_restricted_statuses_remain_hard_blocks_in_warning(routes):
    for status in ("VERIFIED_CLOSED", "RESTRICTED"):
        result = routes.compute("1", "2", policy="unverified_warning", statuses={"OSM-W100": status})
        assert result["result"] == "ROUTE_CANDIDATE"
        assert "R10.0" not in result["edges"]


def test_verified_open_crossing_can_be_used(routes):
    result = routes.compute("1", "2", statuses={"OSM-W100": "VERIFIED_OPEN"})
    assert result["result"] == "ROUTE_CANDIDATE"
    assert result["edges"] == ["R10.0"]
    assert result["uncertain_crossings"] == []


def test_vehicle_mask_and_oneway_are_enforced(routes):
    assert routes.compute("1", "4", vehicle="heavy")["result"] == "NO_VERIFIED_ROUTE"
    assert routes.compute("1", "4", vehicle="light")["result"] == "ROUTE_CANDIDATE"
    reverse = routes.compute("4", "2", policy="unverified_warning")
    assert reverse["result"] == "ROUTE_CANDIDATE"
    assert "R13.0" not in reverse["edges"]
    reverse_only = routes.compute("4", "3")
    assert reverse_only["result"] == "ROUTE_CANDIDATE"
    assert reverse_only["edges"] == ["R14.0"]


def test_database_hash_must_match_signed_hash(tmp_path):
    path = tmp_path / "routes.sqlite"
    route_db(path)
    with pytest.raises(ValueError, match="signed pack"):
        StatewideRoutes(path, "0" * 64)


def test_database_accepts_compact_adjacency_index_names(tmp_path):
    path = tmp_path / "compact-routes.sqlite"
    route_db(path)
    with sqlite3.connect(path) as db:
        db.executescript("""
          DROP INDEX route_edges_from;
          DROP INDEX route_edges_to;
          DROP INDEX route_edges_crossing;
          CREATE INDEX route_edges_compact_from ON route_edges(u);
          CREATE INDEX route_edges_compact_to ON route_edges(v);
          CREATE INDEX route_edges_compact_crossing ON route_edges(crossing_way_id);
        """)
    routes = StatewideRoutes(path)
    assert routes.compute("1", "2", policy="unverified_warning")["result"] == "ROUTE_CANDIDATE"


def test_invalid_vehicle_fails_closed(routes):
    assert "error" in routes.compute("1", "2", vehicle="tractor")


def test_coordinate_route_snaps_to_road_and_returns_partial_segment_geometry(routes):
    result = routes.compute_coordinates(17.0, 78.002, 17.0, 78.008,
                                        statuses={"OSM-W100": "VERIFIED_OPEN"}, max_snap_m=100)
    assert result["result"] == "ROUTE_CANDIDATE"
    route = result["routes"][0]
    assert route["edges"] == ["R10.0"]
    assert route["geometry"][0] == pytest.approx([17.0, 78.002])
    assert route["geometry"][-1] == pytest.approx([17.0, 78.008])
    assert route["distance_m"] == pytest.approx(60, abs=0.1)
    assert route["travel_time_s"] == pytest.approx(4.32, abs=0.1)
    assert result["coverage"] == "test route grid"
    assert result["expanded_nodes"] <= 2
    assert "turn-by-turn" in result["caveat"]


def test_coordinate_route_finds_long_segment_when_endpoints_are_outside_snap_cells(routes):
    result = routes.compute_coordinates(17.3, 78.025, 17.3, 78.027,
                                        policy="unverified_warning", max_snap_m=100)
    assert result["result"] == "ROUTE_CANDIDATE"
    assert result["routes"][0]["edges"] == ["R17.0"]
    assert result["routes"][0]["distance_m"] == pytest.approx(200, abs=1)


def test_coordinate_route_preserves_crossing_policy_and_statuses(routes):
    strict = routes.compute_coordinates(17.0, 78.002, 17.0, 78.008, max_snap_m=1000)
    assert strict["result"] == "ROUTE_CANDIDATE"
    assert "R10.0" not in strict["routes"][0]["edges"]
    warning = routes.compute_coordinates(17.0, 78.002, 17.0, 78.008,
                                          policy="unverified_warning", max_snap_m=1000)
    assert warning["result"] == "ROUTE_CANDIDATE"
    assert "OSM-W100" in warning["routes"][0]["uncertain_crossings"]
    closed = routes.compute_coordinates(17.0, 78.002, 17.0, 78.008,
                                        policy="unverified_warning", statuses={"OSM-W100": "VERIFIED_CLOSED"},
                                        max_snap_m=1000)
    assert closed["result"] == "ROUTE_CANDIDATE"
    assert "R10.0" not in closed["routes"][0]["edges"]


def test_coordinate_route_respects_oneway_vehicle_and_disconnected_network(routes):
    forward = routes.compute_coordinates(17.1, 78.002, 17.1, 78.008, max_snap_m=100)
    reverse = routes.compute_coordinates(17.1, 78.008, 17.1, 78.002, max_snap_m=100)
    heavy = routes.compute_coordinates(17.1, 78.002, 17.1, 78.008, vehicle="heavy", max_snap_m=100)
    disconnected = routes.compute_coordinates(17.1, 78.005, 17.2, 78.005, max_snap_m=1000)
    assert forward["result"] == "ROUTE_CANDIDATE"
    assert forward["routes"][0]["edges"] == ["R15.0"]
    assert reverse["result"] == "NO_VERIFIED_ROUTE"
    assert heavy["result"] == "ORIGIN_OUTSIDE_COVERAGE"
    assert disconnected["result"] == "NO_VERIFIED_ROUTE"


def test_coordinate_route_reports_outside_coverage_and_missing_grid(routes, tmp_path):
    outside = routes.compute_coordinates(30, 30, 17, 78, max_snap_m=100)
    assert outside["result"] == "ORIGIN_OUTSIDE_COVERAGE"
    path = tmp_path / "without-cells.sqlite"
    route_db(path)
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE route_node_cells")
    missing_index = StatewideRoutes(path).compute_coordinates(17, 78, 17, 78.01)
    assert missing_index["result"] == "COORDINATE_ROUTING_UNAVAILABLE"


def test_coordinate_route_limits_input_and_graph_expansion(routes):
    invalid = routes.compute_coordinates(91, 0, 17, 78)
    assert "error" in invalid
    limited = routes.compute_coordinates(17.1, 78.002, 17.2, 78.005,
                                         max_snap_m=1000, max_expanded_nodes=1)
    assert limited["result"] == "SEARCH_LIMIT_REACHED"


def test_long_route_geometry_is_bounded_and_keeps_both_endpoints():
    points = [[float(i), float(i)] for i in range(MAX_RESULT_POINTS + 10)]
    sampled, truncated = sample_route_points(points)
    assert truncated is True
    assert len(sampled) <= MAX_RESULT_POINTS
    assert sampled[0] == points[0] and sampled[-1] == points[-1]


def test_signed_pack_hash_enables_search_and_web_route_endpoints(tmp_path):
    route_path = tmp_path / "routes.sqlite"
    route_db(route_path)
    digest = hashlib.sha256(route_path.read_bytes()).hexdigest()
    source_pack = ROOT / "data" / "packs" / "kavach-demo-synthetic"
    signed_pack = tmp_path / "pack"
    build_pack(signed_pack,
               json.loads((source_pack / "graph.json").read_text()),
               json.loads((source_pack / "policy.json").read_text()),
               "STATE-ROUTE-TEST", (source_pack / "LICENSES.txt").read_text(),
               extra_files={"offline_map.json": json.dumps({"routes_database_sha256": digest}).encode()},
               source_class="SIMULATED")
    client = TestClient(create_app(signed_pack, tmp_path / "hub.sqlite", routes_db_path=route_path))
    assets = client.get("/v1/assets").json()
    assert assets["statewide_routes_available"] is True
    assert assets["statewide_route_regions"] == ["IN-TG", "IN-AP"]
    assert assets["statewide_route_region_names"] == ["Telangana", "Andhra Pradesh"]
    assert client.get("/v1/routes/places", params={"q": "alp"}).json()[0]["node_id"] == "1"
    route = client.post("/v1/statewide/routes/compute", json={
        "origin": "1", "destination": "2", "policy": "unverified_warning",
    }).json()
    assert route["result"] == "ROUTE_CANDIDATE"
    assert route["uncertain_crossings"] == ["OSM-W100"]
    coordinate_route = client.post("/v1/routes/coordinates", json={
        "origin": {"lat": 17.0, "lon": 78.002},
        "destination": {"lat": 17.0, "lon": 78.008},
        "policy": "unverified_warning",
    }).json()
    assert coordinate_route["result"] == "ROUTE_CANDIDATE"
    assert coordinate_route["routes"][0]["geometry"][0] == pytest.approx([17.0, 78.002])


def _graph_db(path, nodes, edges):
    """Route database with the standard test schema and only the given graph."""
    route_db(path)
    with sqlite3.connect(path) as db:
        for table in ("route_nodes", "route_edges", "route_node_cells", "route_edge_cells", "route_crossings"):
            db.execute(f"DELETE FROM {table}")
        db.executemany("INSERT INTO route_nodes VALUES(?,?,?)", nodes)
        db.executemany("INSERT INTO route_edges VALUES(?,?,?,?,?,?,?,?,?)", edges)
        db.executemany("INSERT INTO route_node_cells VALUES(?,?,?)",
                       [(int(lon // 0.01), int(lat // 0.01), node_id) for node_id, lat, lon in nodes])
    return path


def test_coordinate_route_skips_an_isolated_fragment_but_never_a_crossing(tmp_path, monkeypatch):
    monkeypatch.setattr(statewide, "FRAGMENT_NODES", 4)
    chain = [(n, 17.001, 78.0 + (n - 1) * 0.002) for n in range(1, 7)]
    island = [(20, 17.0, 78.0), (21, 17.0, 78.001)]
    edges = [(n, 0, n, n + 1, 200, 40, 0, 7, None) for n in range(1, 6)] + [(20, 0, 20, 21, 100, 15, 0, 7, None)]
    routes = StatewideRoutes(_graph_db(tmp_path / "fragment.sqlite", chain + island, edges))
    result = routes.compute_coordinates(17.0, 78.0005, 17.001, 78.0099)
    assert result["result"] == "ROUTE_CANDIDATE"
    assert "R20.0" not in result["routes"][0]["edges"]
    assert result["routes"][0]["origin_snap_distance_m"] > 100
    assert "isolated map fragment" in result["caveat"]

    # The same short road joined to the network only by an unverified bridge must not be skipped.
    bridged = edges + [(30, 0, 21, 1, 150, 15, 0, 7, 30)]
    routes = StatewideRoutes(_graph_db(tmp_path / "bridge.sqlite", chain + island, bridged))
    strict = routes.compute_coordinates(17.0, 78.0005, 17.001, 78.0099)
    assert strict["result"] == "NO_VERIFIED_ROUTE"


def _long_road(tmp_path, crossing_at=None):
    """A 60-segment tertiary road with a tertiary side road every tenth node."""
    nodes = [(n, 17.0, 78.0 + n * 0.001) for n in range(61)]
    nodes += [(1000 + n, 17.001, 78.0 + n * 0.001) for n in range(0, 61, 10)]
    edges = [(1, n, n, n + 1, 110, 40, 0, 7, 99 if n == crossing_at else None) for n in range(60)]
    edges += [(2000 + n, 0, n, 1000 + n, 110, 40, 0, 7, None) for n in range(0, 61, 10)]
    return _graph_db(tmp_path / "long.sqlite", nodes, edges)


def test_major_road_overlay_finishes_a_long_route_inside_the_same_cap(tmp_path):
    assert statewide.BACKBONE_MIN_SPEED_KMH == route_backbone.BACKBONE_MIN_SPEED_KMH
    path = _long_road(tmp_path)
    query = (17.0, 78.0021, 17.0, 78.0579)
    exact = StatewideRoutes(path).compute_coordinates(*query)
    capped = StatewideRoutes(path).compute_coordinates(*query, max_expanded_nodes=40)
    assert capped["result"] == "SEARCH_LIMIT_REACHED"
    with sqlite3.connect(path) as db:
        assert build_backbone(db)["backbone_arcs"] > 0
    overlay = StatewideRoutes(path).compute_coordinates(*query, max_expanded_nodes=40)
    assert overlay["result"] == "ROUTE_CANDIDATE"
    assert overlay["search_strategy"] == "major_road_overlay"
    assert overlay["expanded_nodes"] <= 40
    assert overlay["routes"][0]["edges"] == exact["routes"][0]["edges"]
    assert overlay["routes"][0]["path"] == exact["routes"][0]["path"]
    assert overlay["distance_m"] == pytest.approx(exact["distance_m"], abs=0.1)
    assert overlay["travel_time_s"] == pytest.approx(exact["travel_time_s"], abs=0.1)


def test_major_road_overlay_applies_the_crossing_policy(tmp_path):
    path = _long_road(tmp_path, crossing_at=30)
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO route_crossings VALUES(99,'bridge')")
        build_backbone(db)
    routes = StatewideRoutes(path)
    query = (17.0, 78.0021, 17.0, 78.0579)
    strict = routes.compute_coordinates(*query, max_expanded_nodes=40)
    assert strict["result"] != "ROUTE_CANDIDATE"
    warning = routes.compute_coordinates(*query, policy="unverified_warning", max_expanded_nodes=40)
    assert warning["result"] == "ROUTE_CANDIDATE"
    assert warning["routes"][0]["uncertain_crossings"] == ["OSM-W99"]
