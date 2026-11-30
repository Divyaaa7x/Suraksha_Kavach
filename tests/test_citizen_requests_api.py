"""Authenticated offline-first citizen request APIs and demo dispatch lifecycle."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from kavach.api import create_app


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "data" / "packs" / "kavach-osm-medak-kamareddy"
TOKEN = "citizen-test-token-with-at-least-thirty-two-bytes"


def request_payload(*, source="gps", created=None, captured=None):
    created = created or datetime.now(timezone.utc)
    captured = captured or created
    location = {"lat": 17.385, "lon": 78.4867, "source": source}
    if source == "gps":
        location.update(accuracy_m=12.5, captured_at=captured.isoformat())
    return {
        "request_id": str(uuid.uuid4()), "idempotency_key": str(uuid.uuid4()),
        "category": "RESCUE", "description": "Need help near the water crossing.",
        "people_count": 3, "location": location, "created_at": created.isoformat(),
    }


def client(tmp_path, *, demo=True):
    return TestClient(create_app(PACK, tmp_path / "citizen.sqlite3",
                                 demo_approvals_enabled=demo, hub_token=TOKEN))


def authorized(client):
    return {"Authorization": f"Bearer {TOKEN}"}


def test_citizen_request_is_private_idempotent_and_persisted(tmp_path):
    api = client(tmp_path)
    payload = request_payload()
    assert api.post("/v1/citizen/requests", json=payload).status_code == 401

    created = api.post("/v1/citizen/requests", json=payload, headers=authorized(api))
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "accepted"
    projection = created.json()["request"]
    assert projection["request_id"] == payload["request_id"]
    assert projection["state"] == "RECEIVED"
    assert projection["location"]["source"] == "gps"

    duplicate = api.post("/v1/citizen/requests", json=payload, headers=authorized(api))
    assert duplicate.json()["status"] == "duplicate"
    assert duplicate.json()["request"] == projection

    status = api.get(f"/v1/citizen/requests/{payload['request_id']}", headers=authorized(api))
    assert status.status_code == 200
    assert status.json()["state"] == "RECEIVED"
    assert "assigned_squad_id" not in status.json()
    assert "assigned_by" not in status.json()
    assert api.get("/v1/ops/citizen-requests").status_code == 401

    # Re-open the same SQLite file through another application instance.
    reopened = TestClient(create_app(PACK, tmp_path / "citizen.sqlite3",
                                    demo_approvals_enabled=True, hub_token=TOKEN))
    rows = reopened.get("/v1/ops/citizen-requests", headers=authorized(reopened)).json()
    assert [row["request_id"] for row in rows] == [payload["request_id"]]


def test_dispatch_assignment_and_responder_status_are_idempotent(tmp_path):
    api = client(tmp_path)
    payload = request_payload(source="map")
    created = api.post("/v1/citizen/requests", json=payload, headers=authorized(api)).json()["request"]
    assignment = {"squad_id": "SYN-SQUAD-01", "priority": 5, "idempotency_key": str(uuid.uuid4()),
                  "actor_role": "supervisor"}  # caller role claims are ignored
    first = api.post(f"/v1/ops/citizen-requests/{created['request_id']}/assign",
                     json=assignment, headers=authorized(api))
    assert first.status_code == 200, first.text
    assert first.json()["state"] == "ASSIGNED"
    assert first.json()["assigned_by"] == "demo-commander-01"
    assert first.json()["assigned_squad_id"] == "SYN-SQUAD-01"
    assert api.post(f"/v1/ops/citizen-requests/{created['request_id']}/assign",
                    json=assignment, headers=authorized(api)).json() == first.json()

    in_progress = {"state": "IN_PROGRESS", "idempotency_key": str(uuid.uuid4())}
    response = api.post(f"/v1/ops/citizen-requests/{created['request_id']}/status",
                        json=in_progress, headers=authorized(api))
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "IN_PROGRESS"
    assert api.post(f"/v1/ops/citizen-requests/{created['request_id']}/status",
                    json=in_progress, headers=authorized(api)).json() == response.json()

    resolved = {"state": "RESOLVED", "idempotency_key": str(uuid.uuid4())}
    final = api.post(f"/v1/ops/citizen-requests/{created['request_id']}/status",
                     json=resolved, headers=authorized(api))
    assert final.status_code == 200, final.text
    assert final.json()["state"] == "RESOLVED"
    assert api.get(f"/v1/citizen/requests/{created['request_id']}", headers=authorized(api)).json()["state"] == "RESOLVED"


def test_responder_pull_is_authenticated_fixed_squad_and_only_active_requests(tmp_path):
    api = client(tmp_path)
    ops = api.app.state.operations
    ops.add_squad("SYN-SQUAD-02", "SYNTHETIC Other Squad")
    first_payload, other_payload = request_payload(source="map"), request_payload(source="map")
    headers = authorized(api)
    first = api.post("/v1/citizen/requests", json=first_payload, headers=headers).json()["request"]
    other = api.post("/v1/citizen/requests", json=other_payload, headers=headers).json()["request"]
    for request, squad, key in ((first, "SYN-SQUAD-01", str(uuid.uuid4())),
                                (other, "SYN-SQUAD-02", str(uuid.uuid4()))):
        response = api.post(f"/v1/ops/citizen-requests/{request['request_id']}/assign",
                            json={"squad_id": squad, "priority": 4, "idempotency_key": key}, headers=headers)
        assert response.status_code == 200, response.text

    assert api.get("/v1/ops/citizen-requests/assigned").status_code == 401
    pulled = api.get("/v1/ops/citizen-requests/assigned?responder_id=demo-responder-02",
                     headers=headers)
    assert pulled.status_code == 200
    assert [item["request_id"] for item in pulled.json()] == [first["request_id"]]
    item = pulled.json()[0]
    assert set(item) == {"request_id", "state", "destination", "category", "summary", "priority", "created_at"}
    assert item["destination"]["lat"] == 17.385


def test_location_and_reused_idempotency_validation(tmp_path):
    api = client(tmp_path)
    headers = authorized(api)
    stale = request_payload(created=datetime.now(timezone.utc),
                            captured=datetime.now(timezone.utc) - timedelta(minutes=6))
    assert api.post("/v1/citizen/requests", json=stale, headers=headers).status_code == 422

    manual = request_payload(source="map")
    manual["location"].update(accuracy_m=30, captured_at=manual["created_at"])
    assert api.post("/v1/citizen/requests", json=manual, headers=headers).status_code == 422

    payload = request_payload()
    assert api.post("/v1/citizen/requests", json=payload, headers=headers).status_code == 200
    changed = {**payload, "description": "different request"}
    assert api.post("/v1/citizen/requests", json=changed, headers=headers).status_code == 409


def test_assignment_requires_demo_mode_and_valid_workflow_order(tmp_path):
    api = client(tmp_path, demo=False)
    headers = authorized(api)
    payload = request_payload(source="map")
    created = api.post("/v1/citizen/requests", json=payload, headers=headers).json()["request"]
    assignment = {"squad_id": "SYN-SQUAD-01", "priority": 3, "idempotency_key": str(uuid.uuid4())}
    assert api.post(f"/v1/ops/citizen-requests/{created['request_id']}/assign",
                    json=assignment, headers=headers).status_code == 403

    demo_api = client(tmp_path / "demo")
    another = request_payload(source="map")
    item = demo_api.post("/v1/citizen/requests", json=another,
                         headers=authorized(demo_api)).json()["request"]
    early = demo_api.post(f"/v1/ops/citizen-requests/{item['request_id']}/status",
                          json={"state": "IN_PROGRESS", "idempotency_key": str(uuid.uuid4())},
                          headers=authorized(demo_api))
    assert early.status_code == 409
