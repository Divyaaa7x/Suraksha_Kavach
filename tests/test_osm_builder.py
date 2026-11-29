import argparse
from pathlib import Path
import sqlite3
import sys
import json
import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from osm_routing import allowed_vehicles, oneway_direction, vehicle_mask
import build_telangana_map
import build_osm_pack


def test_osm_access_precedence_filters_vehicle_classes():
    assert allowed_vehicles({"access": "no"}) == []
    assert allowed_vehicles({"access": "no", "motorcar": "yes"}) == ["light"]
    assert allowed_vehicles({"access": "no", "hgv": "yes"}) == ["medium", "heavy"]
    assert allowed_vehicles({"motor_vehicle": "private", "motorcar": "yes"}) == ["light"]
    assert allowed_vehicles({"access": "destination"}) == []
    assert allowed_vehicles({"access": "delivery"}) == []
    assert allowed_vehicles({"access:conditional": "no @ (Mo-Fr 08:00-10:00)"}) == []
    assert allowed_vehicles({"access": "emergency"}) == []
    assert allowed_vehicles({}) is None
    assert vehicle_mask({"access": "no", "hgv": "yes"}) == 6
    assert vehicle_mask({}) == 7


def test_osm_oneway_direction_handles_reverse_roundabouts_and_overrides():
    assert oneway_direction({"oneway": "-1"}) == -1
    assert oneway_direction({"junction": "roundabout"}) == 1
    assert oneway_direction({"junction": "roundabout", "oneway": "no"}) == 0
    assert oneway_direction({"oneway": "yes", "oneway:motor_vehicle": "no"}) == 0
    assert oneway_direction({"oneway": "reversible"}) is None
    assert oneway_direction({"oneway:conditional": "no @ (Mo-Fr 08:00-10:00)"}) is None


def test_route_place_snap_uses_nearest_node_and_maximum_distance():
    candidates = [(11, 17.0, 78.0), (12, 17.01, 78.01)]
    assert build_telangana_map.nearest_route_node(17.009, 78.009, candidates)[0] == 12
    assert build_telangana_map.nearest_route_node(17.2, 78.2, candidates) is None
    assert build_telangana_map.nearest_route_node(
        17.0, 78.0, [(12, 17.0, 78.0), (11, 17.0, 78.0)]
    )[0] == 11


def test_route_schema_retains_indexed_adjacency_and_coordinate_snap_cells():
    db = sqlite3.connect(":memory:")
    build_telangana_map.create_route_schema(db)
    db.executemany("INSERT INTO route_nodes VALUES(?,?,?)", [(1, 17.0, 78.0), (2, 17.1, 78.1)])
    db.executemany("INSERT INTO route_node_cells VALUES(?,?,?)", [(7800, 1700, 1), (7810, 1710, 2)])
    db.execute("INSERT INTO route_edges VALUES(1,0,1,2,1000,30,1,7,NULL)")
    build_telangana_map.finalize_route_schema(db, vacuum=False)
    plan = " ".join(row[3] for row in db.execute(
        "EXPLAIN QUERY PLAN SELECT way_id FROM route_edges WHERE u=? OR (v=? AND oneway=0)", (1, 1)
    ))
    assert "route_edges_from" in plan and "route_edges_to" in plan
    plan = " ".join(row[3] for row in db.execute(
        "EXPLAIN QUERY PLAN SELECT osm_id FROM route_node_cells WHERE cell_x BETWEEN ? AND ? AND cell_y BETWEEN ? AND ?",
        (7799, 7801, 1699, 1701),
    ))
    assert "route_node_cells" in plan
    cells = tuple(range(7799, 7804))
    marks = ",".join("?" for _ in cells)
    plan = " ".join(row[3] for row in db.execute(
        f"EXPLAIN QUERY PLAN SELECT osm_id FROM route_node_cells WHERE cell_x IN ({marks}) AND cell_y IN ({marks})",
        (*cells, *tuple(range(1699, 1704))),
    ))
    assert "cell_x=? AND cell_y=?" in plan
    assert db.execute("SELECT osm_id FROM route_node_cells WHERE cell_x=7800 AND cell_y=1700").fetchone()[0] == 1


def test_long_route_edges_are_sampled_into_coordinate_snap_cells():
    db = sqlite3.connect(":memory:")
    build_telangana_map.create_route_schema(db)
    db.executemany("INSERT INTO route_nodes VALUES(?,?,?)", [(1, 17.0, 78.0), (2, 17.0, 78.05)])
    db.executemany("INSERT INTO route_node_cells VALUES(?,?,?)", [(7800, 1700, 1), (7805, 1700, 2)])
    db.execute("INSERT INTO route_edges VALUES(1,0,1,2,5000,50,0,7,NULL)")
    build_telangana_map.finalize_route_schema(db, vacuum=False)
    assert db.execute(
        "SELECT 1 FROM route_edge_cells WHERE cell_x=7802 AND cell_y=1700 AND way_id=1 AND segment_index=0"
    ).fetchone()


def test_regional_place_snapping_uses_composite_grid_probes():
    db = sqlite3.connect(":memory:")
    build_telangana_map.create_route_schema(db)
    db.execute("INSERT INTO route_nodes VALUES(?,?,?)", (1, 17.0, 78.0))
    db.execute("INSERT INTO route_node_cells VALUES(?,?,?)", (7800, 1700, 1))
    db.execute("INSERT INTO route_places(place_id,kind,name,lat,lon) VALUES(?,?,?,?,?)",
               (100, "town", "Test town", 17.001, 78.001))
    assert build_telangana_map.snap_route_places(db) == 1
    assert db.execute("SELECT node_id FROM route_places WHERE place_id=100").fetchone()[0] == 1


def test_regional_place_snapping_expands_for_a_second_ring_road_node():
    db = sqlite3.connect(":memory:")
    build_telangana_map.create_route_schema(db)
    db.execute("INSERT INTO route_nodes VALUES(?,?,?)", (2, 17.0, 78.0201))
    db.execute("INSERT INTO route_node_cells VALUES(?,?,?)", (7802, 1700, 2))
    db.execute("INSERT INTO route_places(place_id,kind,name,lat,lon) VALUES(?,?,?,?,?)",
               (101, "town", "Outer-cell town", 17.0, 78.0098))
    assert build_telangana_map.snap_route_places(db) == 1
    assert db.execute("SELECT node_id FROM route_places WHERE place_id=101").fetchone()[0] == 2


def test_region_code_parser_defaults_and_deduplicates_multiple_states():
    assert build_telangana_map.DEFAULT_REGION_CODES == ("IN-TG",)
    assert build_telangana_map.parse_region_codes(" IN-TG, IN-AP,IN-TG ") == ("IN-TG", "IN-AP")
    with pytest.raises(argparse.ArgumentTypeError, match="regions must be comma-separated"):
        build_telangana_map.parse_region_codes("IN-TG,not-a-region")
    tg_map, tg_routes = build_telangana_map.default_output_paths(("IN-TG",))
    ap_map, ap_routes = build_telangana_map.default_output_paths(("IN-AP",))
    combined_map, combined_routes = build_telangana_map.default_output_paths(("IN-TG", "IN-AP"))
    assert tg_map.name == "telangana-map.sqlite" and tg_routes.name == "telangana-routes.sqlite"
    assert ap_map.name == "ap-map.sqlite" and ap_routes.name == "ap-routes.sqlite"
    assert combined_map.name == "tg-ap-map.sqlite" and combined_routes.name == "tg-ap-routes.sqlite"


def test_selected_state_geometry_unions_all_rings_and_regions():
    from shapely.geometry import Point

    overview = {"features": [
        {"code": "IN-TG", "name": "Telangana", "rings": [[[20, 20], [21, 20], [21, 21], [20, 21], [20, 20]]]},
        {"code": "IN-AP", "name": "Andhra Pradesh", "rings": [
            [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]],
            [[10, 10], [11, 10], [11, 11], [10, 11], [10, 10]],
        ]},
    ]}
    geometry, names = build_telangana_map.selected_region_geometry(overview, ("IN-TG", "IN-AP"))
    assert names == ("Telangana", "Andhra Pradesh")
    assert all(geometry.covers(Point(x, y)) for x, y in ((0.5, 0.5), (10.5, 10.5), (20.5, 20.5)))
    assert not geometry.covers(Point(5, 5))
    assert build_telangana_map.route_scope(names) == (
        "Telangana and Andhra Pradesh road segments with at least one endpoint inside the selected region geometry"
    )


def test_selected_region_geometry_rejects_unknown_codes():
    with pytest.raises(ValueError, match="unknown region code"):
        build_telangana_map.selected_region_geometry({"features": []}, ("IN-AP",))


def test_signed_map_metadata_binds_matching_route_database_hashes(tmp_path):
    map_db, routes_db = tmp_path / "map.sqlite", tmp_path / "routes.sqlite"
    source_hash = "a" * 64
    with sqlite3.connect(map_db) as db:
        db.execute("CREATE TABLE map_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        db.executemany("INSERT INTO map_metadata VALUES(?,?)", [
            ("source_sha256", source_hash), ("schema", "1"),
            ("region_codes", "IN-TG,IN-AP"), ("region_names", "Telangana,Andhra Pradesh")])
    with sqlite3.connect(routes_db) as db:
        db.execute("CREATE TABLE route_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        db.executemany("INSERT INTO route_metadata VALUES(?,?)", [
            ("source_sha256", source_hash), ("source_timestamp", "today"),
            ("region_codes", "IN-TG,IN-AP")])
    map_archive, route_archive = tmp_path / "map.mapdata", tmp_path / "routes.mapdata"
    metadata = json.loads(build_osm_pack.build_offline_map_metadata(map_db, map_archive, routes_db, route_archive))
    assert metadata["region_codes"] == ["IN-TG", "IN-AP"]
    assert metadata["region_names"] == ["Telangana", "Andhra Pradesh"]
    assert metadata["routes_database_bytes"] == routes_db.stat().st_size
    assert metadata["routes_archive_bytes"] == route_archive.stat().st_size
    assert metadata["routes_archive_sha256"] == build_osm_pack.sha256_file(route_archive)
    with sqlite3.connect(routes_db) as db:
        db.execute("UPDATE route_metadata SET value=? WHERE key='source_sha256'", ("b" * 64,))
    with pytest.raises(ValueError, match="different OSM extracts"):
        build_osm_pack.build_offline_map_metadata(map_db, map_archive, routes_db, route_archive)
    assert not route_archive.exists()


def test_offline_pack_rejects_route_database_with_different_region_coverage(tmp_path):
    map_db, routes_db = tmp_path / "map.sqlite", tmp_path / "routes.sqlite"
    for path, table, metadata in (
        (map_db, "map_metadata", {"source_sha256": "a" * 64, "region_codes": "IN-TG,IN-AP", "region_names": "Telangana,Andhra Pradesh"}),
        (routes_db, "route_metadata", {"source_sha256": "a" * 64, "region_codes": "IN-TG"}),
    ):
        with sqlite3.connect(path) as db:
            db.execute(f"CREATE TABLE {table}(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            db.executemany(f"INSERT INTO {table} VALUES(?,?)", metadata.items())
    route_archive = tmp_path / "routes.mapdata"
    with pytest.raises(ValueError, match="cover different regions"):
        build_osm_pack.build_offline_map_metadata(map_db, tmp_path / "map.mapdata", routes_db, route_archive)
    assert not route_archive.exists()


def test_map_metadata_builder_removes_stale_route_asset_when_no_route_database(tmp_path):
    map_db, map_archive = tmp_path / "map.sqlite", tmp_path / "map.mapdata"
    route_archive = tmp_path / "routes.mapdata"
    with sqlite3.connect(map_db) as db:
        db.execute("CREATE TABLE map_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        db.execute("INSERT INTO map_metadata VALUES('source_sha256',?)", ("a" * 64,))
    route_archive.write_bytes(b"stale")
    metadata = json.loads(build_osm_pack.build_offline_map_metadata(
        map_db, map_archive, tmp_path / "missing-routes.sqlite", route_archive,
    ))
    assert "routes_archive_sha256" not in metadata
    assert not route_archive.exists()


def test_pilot_pack_grid_index_finds_nearest_point():
    index = build_osm_pack.GridIndex({"near": (17.0, 78.0), "far": (18.0, 79.0)})
    assert index.nearest(17.001, 78.001, 1500)[0] == "near"
    assert index.nearest(17.0, 78.0, 100)[0] == "near"


def test_release_data_asset_path_is_opt_in(monkeypatch, tmp_path):
    monkeypatch.delenv("KAVACH_RELEASE_DATA_DIR", raising=False)
    assert build_osm_pack.routes_asset_path() == build_osm_pack.ANDROID_ROUTES
    assert build_osm_pack.map_asset_path() == build_osm_pack.ANDROID_MAP
    release_data = tmp_path / "release-data"
    monkeypatch.setenv("KAVACH_RELEASE_DATA_DIR", str(release_data))
    assert build_osm_pack.routes_asset_path() == release_data / "maps" / "telangana-routes.mapdata"
    assert build_osm_pack.map_asset_path() == release_data / "maps" / "telangana-map.mapdata"
    assert build_osm_pack.map_asset_path(("IN-AP",)) == release_data / "maps" / "ap-map.mapdata"
    assert build_osm_pack.routes_asset_path(("IN-TG", "IN-AP")) == release_data / "maps" / "tg-ap-routes.mapdata"
