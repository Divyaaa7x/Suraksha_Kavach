from pathlib import Path

from fastapi.testclient import TestClient

from kavach.api import create_app


ROOT = Path(__file__).resolve().parents[1]


def test_coordinate_route_endpoint_returns_road_geometry_and_alternatives(tmp_path):
    app = create_app(ROOT / "data" / "packs" / "kavach-demo-synthetic", tmp_path / "hub.sqlite")
    client = TestClient(app)
    response = client.post("/v1/routes/coordinates", json={
        "origin": {"lat": 18.06, "lon": 78.26},
        "destination": {"lat": 18.043, "lon": 78.292},
        "policy": "unverified_warning",
        "alternatives": 1,
    })
    assert response.status_code == 200
    body = response.json()
    assert body["result"] == "ROUTE_CANDIDATE"
    assert body["coverage"] == "installed graph only"
    assert body["routes"]
    assert body["routes"][0]["geometry"][0] == [18.06, 78.26]


def test_coordinate_route_endpoint_rejects_out_of_range_points(tmp_path):
    app = create_app(ROOT / "data" / "packs" / "kavach-demo-synthetic", tmp_path / "hub.sqlite")
    response = TestClient(app).post("/v1/routes/coordinates", json={
        "origin": {"lat": 91, "lon": 78}, "destination": {"lat": 18, "lon": 78},
    })
    assert response.status_code == 422
