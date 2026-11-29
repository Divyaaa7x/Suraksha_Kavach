import pytest

from kavach.directions import coordinate_routes, snap_coordinate
from kavach.graph import (UNVERIFIED_WARNING, VERIFIED_CLOSED,
                          Crossing, Edge, Node, RoadGraph)


def graph(edges, crossings=()):
    nodes = {
        "A": Node("A", "junction", 17.0, 78.0),
        "B": Node("B", "junction", 17.0, 78.01),
        "C": Node("C", "junction", 17.01, 78.0),
        "D": Node("D", "junction", 17.01, 78.01),
        "X": Node("X", "junction", 18.0, 79.0),
        "Y": Node("Y", "junction", 18.0, 79.01),
    }
    return RoadGraph(nodes, {e.edge_id: e for e in edges}, {c.crossing_id: c for c in crossings})


def test_coordinate_snaps_to_segment_and_route_geometry_stays_on_roads():
    g = graph([Edge("AB", "A", "B", 1000, 50)])
    origin, dest = (17.0, 78.002), (17.0, 78.008)
    snap = snap_coordinate(g, origin)
    assert snap.edge_id == "AB"
    assert snap.fraction == pytest.approx(0.2, abs=0.01)
    result = coordinate_routes(g, {}, origin, dest, alternatives=0)
    assert result["result"] == "ROUTE_CANDIDATE"
    route = result["routes"][0]
    assert route["geometry"][0] == pytest.approx([17.0, 78.002])
    assert route["geometry"][1] == pytest.approx([17.0, 78.008])
    assert route["distance_m"] == pytest.approx(600, rel=0.02)
    assert route["edges"] == ["AB"]
    assert "live traffic" in result["caveat"]


def test_coordinate_routing_respects_oneway_direction():
    g = graph([Edge("AB", "A", "B", 1000, 50, oneway=True)])
    forward = coordinate_routes(g, {}, (17, 78.002), (17, 78.008), alternatives=0)
    reverse = coordinate_routes(g, {}, (17, 78.008), (17, 78.002), alternatives=0)
    assert forward["result"] == "ROUTE_CANDIDATE"
    assert reverse["result"] == "NO_VERIFIED_ROUTE"


def test_closed_crossing_is_excluded_and_route_uses_clean_detour():
    g = graph([
        Edge("AB", "A", "B", 100, 50, crossing_id="C1"),
        Edge("AC", "A", "C", 200, 50),
        Edge("CB", "C", "B", 200, 50),
    ], [Crossing("C1", "bridge")])
    result = coordinate_routes(g, {"C1": VERIFIED_CLOSED}, (17, 78), (17, 78.01), alternatives=0)
    assert result["result"] == "ROUTE_CANDIDATE"
    assert "AB" not in result["routes"][0]["edges"]
    assert result["routes"][0]["edges"] == ["AC", "CB"]


def test_unknown_crossing_requires_warning_policy():
    g = graph([Edge("AB", "A", "B", 100, 50, crossing_id="C1")],
              [Crossing("C1", "bridge")])
    strict = coordinate_routes(g, {}, (17, 78.002), (17, 78.008), alternatives=0)
    warning = coordinate_routes(g, {}, (17, 78.002), (17, 78.008), policy=UNVERIFIED_WARNING, alternatives=0)
    assert strict["result"] == "ORIGIN_OUTSIDE_COVERAGE"
    assert warning["result"] == "ROUTE_CANDIDATE"
    assert warning["routes"][0]["uncertain_edges"] == ["AB"]


def test_vehicle_restriction_applies_before_snapping():
    g = graph([Edge("AB", "A", "B", 100, 50, allowed_vehicles=frozenset({"light"}))])
    assert coordinate_routes(g, {}, (17, 78.002), (17, 78.008), vehicle="heavy")["result"] == "ORIGIN_OUTSIDE_COVERAGE"


def test_disconnected_snapped_components_return_explicit_no_route():
    g = graph([Edge("AB", "A", "B", 100, 50), Edge("XY", "X", "Y", 100, 50)])
    result = coordinate_routes(g, {}, (17, 78.002), (18, 79.008), max_snap_m=100)
    assert result["result"] == "NO_VERIFIED_ROUTE"
    assert result["routes"] == []


def test_alternative_route_uses_distinct_road_path():
    g = graph([
        Edge("AB", "A", "B", 300, 30),
        Edge("AC", "A", "C", 100, 30),
        Edge("CB", "C", "B", 100, 30),
    ])
    result = coordinate_routes(g, {}, (17, 78), (17, 78.01), alternatives=1)
    assert result["result"] == "ROUTE_CANDIDATE"
    assert len(result["routes"]) == 2
    assert result["routes"][0]["edges"] != result["routes"][1]["edges"]


def test_virtual_coordinate_nodes_cannot_overwrite_graph_ids():
    g = graph([Edge("AB", "A", "B", 100, 30)])
    g.nodes["@directions:origin"] = Node("@directions:origin", "junction", 0, 0)
    result = coordinate_routes(g, {}, (17, 78.002), (17, 78.008), alternatives=0)
    assert result["result"] == "ROUTE_CANDIDATE"
    assert result["routes"][0]["path"][0] != "@directions:origin"


@pytest.mark.parametrize("origin", [(91, 0), (0, 181), (float("nan"), 0)])
def test_invalid_coordinates_rejected(origin):
    g = graph([Edge("AB", "A", "B", 100, 30)])
    with pytest.raises(ValueError, match="latitude, longitude"):
        coordinate_routes(g, {}, origin, (17, 78.005))


def test_snap_distance_and_options_are_bounded():
    g = graph([Edge("AB", "A", "B", 100, 30)])
    assert snap_coordinate(g, (17.02, 78.005), max_snap_m=100) is None
    with pytest.raises(ValueError, match="alternatives"):
        coordinate_routes(g, {}, (17, 78), (17, 78.01), alternatives=3)
