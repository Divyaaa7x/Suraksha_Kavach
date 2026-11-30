import json
import shutil
import urllib.error
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kavach import weather as W

T0 = datetime(2026, 7, 1, tzinfo=timezone.utc)
SERIES = [(T0 + timedelta(hours=i), 1.0) for i in range(100)]


def test_accumulation_windows_and_missing_hours():
    ref = T0 + timedelta(hours=80, minutes=30)
    assert [W.accumulate(SERIES, ref, h) for h in W.WINDOWS_H] == [1.0, 6.0, 24.0, 72.0]
    assert W.accumulate(SERIES, ref, 72, ahead=True) is None  # runs past the data
    holed = [(t, None if t == T0 + timedelta(hours=79) else v) for t, v in SERIES]
    assert W.accumulate(holed, ref, 6) is None
    assert W.accumulate(holed, ref, 1) == 1.0


def client(get, **kw):
    return W.Resilient(get=get, sleep=lambda _s: None, **kw)


def test_retry_then_cache():
    calls = []

    def get(url, timeout):
        calls.append(timeout)
        if len(calls) < 3:
            raise TimeoutError("slow")
        return b"ok"

    c = client(get, timeout=7)
    assert c.fetch("u")[0] == b"ok"
    assert c.fetch("u")[0] == b"ok"
    assert calls == [7, 7, 7]


def test_breaker_opens_and_recovers_and_4xx_is_not_retried():
    now, calls = [0.0], []

    def get(url, timeout):
        calls.append(url)
        raise urllib.error.HTTPError(url, 400, "bad", {}, None)

    c = client(get, threshold=2, cooldown=60, clock=lambda: now[0])
    for _ in range(2):
        with pytest.raises(W.WeatherUnavailable):
            c.fetch("u")
    assert len(calls) == 2
    with pytest.raises(W.WeatherUnavailable, match="breaker"):
        c.fetch("u")
    assert len(calls) == 2
    now[0] = 61
    c.get = lambda url, timeout: b"ok"
    assert c.fetch("u")[0] == b"ok"


def test_pinned_snapshot_replays_with_provenance():
    for records, kind in ((W.ReplayProvider().forecast(), "forecast"), (W.ReplayProvider().history(), "reanalysis")):
        assert len(records) == len(W.PILOT_POINTS)
        for r in records:
            assert r["kind"] == kind and r["official_warning"] is False and r["timezone"] == "UTC"
            for key in ("source_url", "retrieved_at", "reference_time", "valid_from", "valid_to", "licence", "units"):
                assert r[key]
            assert "issue_time" in r
            assert set(r["past_mm"]) == {"1h", "6h", "24h", "72h"}


def test_tampered_snapshot_is_refused(tmp_path):
    shutil.copytree(W.SNAPSHOT_DIR, tmp_path / "s")
    path = tmp_path / "s" / "openmeteo_forecast.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(W.WeatherUnavailable, match="hash"):
        W.ReplayProvider(tmp_path / "s").forecast()


def test_non_utc_response_is_refused():
    body = json.dumps({"utc_offset_seconds": 19800}).encode()
    with pytest.raises(W.WeatherUnavailable):
        W.to_records(body, W.PILOT_POINTS[:1], "forecast", "u", W.utc_now())


def test_endpoint_defaults_to_offline_and_degrades_to_replay(monkeypatch):
    app = FastAPI()
    app.include_router(W.router)
    api = TestClient(app)

    def no_network(url, timeout):
        raise OSError("offline")

    monkeypatch.setattr(W._live, "client", client(no_network))
    monkeypatch.delenv("KAVACH_WEATHER_LIVE", raising=False)
    assert api.get("/v1/weather").json()["mode"] == "replay"
    monkeypatch.setenv("KAVACH_WEATHER_LIVE", "1")
    out = api.get("/v1/weather").json()
    assert out["mode"] == "replay" and "offline" in out["degraded_reason"]
    assert out["official_warning"] is False
    with pytest.raises(W.WeatherUnavailable):
        W.IMDProvider().forecast()


def test_hub_app_exposes_weather(tmp_path):
    from kavach.api import create_app
    from kavach.api import ROOT
    app = create_app(pack_dir=ROOT / "data" / "packs" / "kavach-demo-synthetic", db_path=tmp_path / "h.db")
    assert TestClient(app).get("/v1/weather").status_code == 200
