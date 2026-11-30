import http.client
import json
import shutil
import threading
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


def test_breaker_opens_and_recovers():
    now, calls = [0.0], []

    def get(url, timeout):
        calls.append(url)
        raise urllib.error.HTTPError(url, 500, "bad", {}, None)

    c = client(get, attempts=1, threshold=2, cooldown=60, clock=lambda: now[0])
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


def test_a_bad_request_is_not_retried_and_does_not_open_the_breaker():
    calls = []

    def get(url, timeout):
        calls.append(url)
        raise urllib.error.HTTPError(url, 400, "bad", {}, None)

    c = client(get, threshold=2)
    for _ in range(5):
        with pytest.raises(W.WeatherUnavailable, match="provider request failed"):
            c.fetch("u")
    assert len(calls) == 5


def test_truncated_response_is_a_provider_failure():
    def get(url, timeout):
        raise http.client.IncompleteRead(b"half")

    with pytest.raises(W.WeatherUnavailable):
        client(get).fetch("u")


def test_cache_is_bounded():
    c = client(lambda url, timeout: b"ok", max_entries=3)
    for i in range(10):
        c.fetch(f"u{i}")
    assert list(c.cache) == ["u7", "u8", "u9"]


def test_only_one_provider_request_runs_at_a_time():
    inside, release = threading.Event(), threading.Event()

    def get(url, timeout):
        inside.set()
        release.wait(5)
        return b"ok"

    c = client(get)
    first = threading.Thread(target=c.fetch, args=("a",))
    first.start()
    assert inside.wait(5)
    try:
        with pytest.raises(W.WeatherUnavailable, match="busy"):
            c.fetch("b")
    finally:
        release.set()
        first.join(5)
    assert c.fetch("b")[0] == b"ok"


def test_future_history_dates_are_rejected(monkeypatch):
    app = FastAPI()
    app.include_router(W.router)
    monkeypatch.setenv("KAVACH_WEATHER_LIVE", "1")
    monkeypatch.setattr(W._live, "client", client(lambda url, timeout: pytest.fail("must not call the provider")))
    start = datetime.now(timezone.utc).date() + timedelta(days=2)
    response = TestClient(app).get(f"/v1/weather?kind=reanalysis&start={start}&end={start + timedelta(days=1)}")
    assert response.status_code == 422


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
