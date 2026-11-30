"""Regressions: idempotent observation retry, actor-bound privileged operations, replay/timestamp limits."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kavach.api import create_app
from kavach.pack import demo_signing_key
from kavach.signing import sign_body

PACK = Path(__file__).resolve().parents[1] / "data" / "packs" / "kavach-osm-medak-kamareddy"
CROSSING = "OSM-W712618127"
SUP, CMD, RESP = "demo-supervisor-01", "demo-commander-01", "demo-responder-01"
TOKENS = {SUP: "s" * 40, CMD: "c" * 40}


def make(tmp_path, tokens=None, base_url="http://127.0.0.1"):
    options = {"actor_tokens": tokens} if tokens else {}
    app = create_app(PACK, tmp_path / "hub.sqlite", demo_approvals_enabled=True, hub_token="", **options)
    return TestClient(app, base_url=base_url, client=("127.0.0.1", 50000))


def signed(body, key_id):
    return {**body, "signature": sign_body(body, demo_signing_key(key_id)), "key_id": key_id}


def proof(actor):
    return {"X-Kavach-Actor-Token": TOKENS[actor]}


def create_body():
    return {"crossing_id": CROSSING, "squad_id": "SYN-SQUAD-01", "priority": 3,
            "actor_role": "commander", "actor_id": CMD}


def approval(client, approved_at=None):
    body = {"event_id": str(uuid.uuid4()), "kind": "APPROVAL", "asset_id": CROSSING,
            "approved_status": "VERIFIED_OPEN", "rationale": "SYNTHETIC", "source_class": "SIMULATED",
            "approved_at": approved_at or datetime.now(timezone.utc).isoformat(),
            "pack_version": client.app.state.hub.pack_version, "origin_key_id": SUP}
    return signed(body, SUP)


def in_progress_mission(client, headers=None):
    headers = headers or {}
    mid = client.post("/v1/ops/missions", json=create_body(), headers=headers).json()["mission_id"]
    for state in ("QUEUED", "SENT"):
        r = client.post(f"/v1/ops/missions/{mid}/transition", headers=headers, json={
            "to_state": state, "actor_role": "commander", "actor_id": CMD, "idempotency_key": f"{mid}:{state}"})
        assert r.status_code == 200, r.text
    for kind in ("DELIVERED", "ACKNOWLEDGED"):
        assert client.post(f"/v1/ops/missions/{mid}/receipts", json={
            "responder_id": RESP, "receipt_type": kind, "idempotency_key": f"{mid}:{kind}"}).status_code == 200
    assert client.post(f"/v1/ops/missions/{mid}/transition", json={
        "to_state": "IN_PROGRESS", "actor_role": "field_responder", "actor_id": RESP,
        "idempotency_key": f"{mid}:IN_PROGRESS"}).status_code == 200
    return mid


def inspection(client, note="SYNTHETIC check", event_id=None):
    at = datetime.now(timezone.utc).isoformat()
    position = {"lat": 18.0, "lon": 78.2, "accuracy_m": 8.0}
    body = {"event_id": event_id or str(uuid.uuid4()), "kind": "OBSERVATION", "asset_id": CROSSING,
            "observation_type": "CLOSED", "observed_at": at, "position": position, "evidence_sha256": [],
            "source_class": "SIMULATED", "pack_version": client.app.state.hub.pack_version,
            "origin_key_id": RESP, "note": note}
    return {"actor_id": RESP, "observed_status": "CLOSED", "observed_at": at, "notes": note,
            "coordinates": position, "signed_event": signed(body, RESP)}


def test_identical_observation_retry_is_idempotent(tmp_path):
    client = make(tmp_path)
    mid = in_progress_mission(client)
    url = f"/v1/ops/missions/{mid}/observations"
    request = inspection(client)
    first = client.post(url, json=request)
    assert first.status_code == 200, first.text
    again = client.post(url, json=request)
    assert again.status_code == 200, again.text
    assert again.json()["observation_id"] == first.json()["observation_id"]
    assert again.json()["hub_event_status"] == "duplicate"
    assert len(client.get("/v1/ops/observations").json()) == 1

    event_id = request["signed_event"]["event_id"]
    changed = client.post(url, json=inspection(client, note="different", event_id=event_id))
    assert changed.status_code == 422, changed.text
    assert client.post(url, json={**request, "evidence": [{"x": 1}]}).status_code == 422
    # A new observation is still refused once the mission left IN_PROGRESS, and is not stored.
    other = inspection(client)
    assert client.post(url, json=other).status_code == 409
    assert other["signed_event"]["event_id"] not in client.get("/v1/sync/inventory").json()["event_ids"]
    assert len(client.get("/v1/ops/observations").json()) == 1


def test_inspection_time_must_match_the_signed_time(tmp_path):
    client = make(tmp_path)
    mid = in_progress_mission(client)
    request = {**inspection(client), "observed_at": "2001-01-01T00:00:00+00:00"}
    assert client.post(f"/v1/ops/missions/{mid}/observations", json=request).status_code == 422


def test_remote_client_cannot_act_as_supervisor_by_naming_the_id(tmp_path):
    local = make(tmp_path)
    mid = in_progress_mission(local)
    oid = local.post(f"/v1/ops/missions/{mid}/observations", json=inspection(local)).json()["observation_id"]
    remote = TestClient(local.app, base_url="http://192.168.1.10", client=("192.168.1.50", 40000))
    decision = {"decision": "VERIFIED", "actor_role": "supervisor", "actor_id": SUP, "rationale": "x"}
    attempts = [
        (f"/v1/ops/observations/{oid}/verify", decision),
        ("/v1/ops/missions", create_body()),
        (f"/v1/ops/missions/{mid}/transition", {"to_state": "EXPIRED", "actor_role": "supervisor",
                                                "actor_id": SUP, "idempotency_key": "k1"}),
        ("/v1/demo/approvals", {"asset_id": CROSSING, "approved_status": "VERIFIED_OPEN", "rationale": "x"}),
        ("/v1/ops/warnings/import", {}),
        ("/v1/ops/warnings/import-cap", {"xml": "<a/>", "source_url": "https://example.test"}),
    ]
    for url, body in attempts:
        assert remote.post(url, json=body).status_code == 403, url
    assert local.get("/v1/events", params={"kind": "APPROVAL"}).json() == []
    assert local.post(f"/v1/ops/observations/{oid}/verify", json=decision).status_code == 200


@pytest.mark.parametrize("url", ["/v1/events", "/v1/approvals", "/v1/sync/batch"])
def test_remote_client_cannot_submit_a_new_signed_approval_without_tokens(tmp_path, url):
    local = make(tmp_path)
    remote = TestClient(local.app, base_url="http://192.168.1.10", client=("192.168.1.50", 40000))
    event = approval(local)
    send = lambda c: c.post(url, json=[event] if url.endswith("batch") else event).json()
    first = send(remote)
    assert (first[0] if isinstance(first, list) else first)["status"] == "rejected"
    assert local.get("/v1/events", params={"kind": "APPROVAL"}).json() == []
    accepted = send(local)
    assert (accepted[0] if isinstance(accepted, list) else accepted)["status"] == "accepted"
    # A phone syncing back an approval the hub already holds is still a harmless duplicate.
    again = send(remote)
    assert (again[0] if isinstance(again, list) else again)["status"] == "duplicate"


@pytest.mark.parametrize("headers,base_url", [
    ({"Origin": "https://evil.example"}, "http://127.0.0.1"),  # cross-site page in the hub's browser
    ({}, "http://evil.example"),  # DNS rebinding / reverse proxy
])
def test_local_trust_rejects_cross_origin_and_foreign_host(tmp_path, headers, base_url):
    client = make(tmp_path, base_url=base_url)
    assert client.post("/v1/ops/missions", json=create_body(), headers=headers).status_code == 403


def test_configured_actor_tokens_are_bound_to_the_actor(tmp_path):
    client = make(tmp_path, tokens=TOKENS)
    assert client.get("/v1/health").json()["actor_auth"] == "tokens"
    missing = client.post("/v1/ops/missions", json=create_body())
    assert missing.status_code == 403
    assert missing.headers["x-kavach-actor-required"] == CMD
    assert client.post("/v1/ops/missions", json=create_body(), headers=proof(SUP)).status_code == 403
    mid = in_progress_mission(client, headers=proof(CMD))
    oid = client.post(f"/v1/ops/missions/{mid}/observations", json=inspection(client)).json()["observation_id"]
    decision = {"decision": "VERIFIED", "actor_role": "supervisor", "actor_id": SUP, "rationale": "first"}
    url = f"/v1/ops/observations/{oid}/verify"
    assert client.post(url, json=decision, headers=proof(CMD)).status_code == 403
    assert client.post(url, json=decision, headers=proof(SUP)).status_code == 200
    # A retried decision must converge even if the rationale text was retyped.
    retry = client.post(url, json={**decision, "rationale": "retyped"}, headers=proof(SUP))
    assert retry.status_code == 200, retry.text
    assert retry.json()["graph_event"]["status"] == "duplicate"


def test_public_demo_key_approval_needs_supervisor_token_when_configured(tmp_path):
    client = make(tmp_path, tokens=TOKENS)
    event = approval(client)
    for url in ("/v1/events", "/v1/approvals"):
        assert client.post(url, json=event).json()["status"] == "rejected"
    assert client.post("/v1/sync/batch", json=[event]).json()[0]["status"] == "rejected"
    assert client.post("/v1/events", json=event, headers=proof(SUP)).json()["status"] == "accepted"
    assert client.post("/v1/sync/batch", json=[event]).json()[0]["status"] == "duplicate"


@pytest.mark.parametrize("raw", ["demo-supervisor-01=short", "nobody=" + "a" * 40, "garbage",
                                 f"demo-supervisor-01={'a' * 40},demo-commander-01={'a' * 40}"])
def test_bad_actor_token_configuration_fails_startup(tmp_path, monkeypatch, raw):
    monkeypatch.setenv("KAVACH_ACTOR_TOKENS", raw)
    with pytest.raises(ValueError, match="KAVACH_ACTOR_TOKENS"):
        create_app(PACK, tmp_path / "hub.sqlite", demo_approvals_enabled=True)


def test_http_callers_cannot_use_system_role_or_skip_inspection(tmp_path):
    client = make(tmp_path)
    mid = in_progress_mission(client)
    url = f"/v1/ops/missions/{mid}/transition"
    for body, expected in [
        ({"to_state": "EXPIRED", "actor_role": "system", "actor_id": "demo-system"}, 403),
        ({"to_state": "SUBMITTED", "actor_role": "field_responder", "actor_id": RESP}, 422),
        ({"to_state": "VERIFIED", "actor_role": "supervisor", "actor_id": SUP}, 422),
    ]:
        assert client.post(url, json={**body, "idempotency_key": str(uuid.uuid4())}).status_code == expected


def test_future_dated_approval_is_rejected(tmp_path):
    client = make(tmp_path)
    future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
    assert client.post("/v1/events", json=approval(client, future)).json()["status"] == "rejected"
    soon = (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat()
    assert client.post("/v1/events", json=approval(client, soon)).json()["status"] == "accepted"


@pytest.mark.parametrize("field", ["source_class", "original_alert_id", "update_of", "cancel_of"])
def test_non_text_warning_fields_are_a_validation_error(tmp_path, field):
    ring = [[78, 18], [79, 18], [79, 19], [78, 18]]
    warning = {"provider": "p", "source_url": "https://example.test", "source_class": "SIMULATED",
               "geometry": {"type": "Polygon", "coordinates": [ring]}, "original": {"a": 1}, field: {"x": 1}}
    assert make(tmp_path).post("/v1/ops/warnings/import", json=warning).status_code == 422
