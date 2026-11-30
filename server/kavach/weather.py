"""Rainfall context for the pilot zone (Medak / Kamareddy). Standard library only.

Model output from Open-Meteo: a forecast or a reanalysis, never a gauge observation and
never an official IMD warning. The hub makes no outbound call unless KAVACH_WEATHER_LIVE=1;
otherwise the pinned snapshot under ml/data/weather is replayed.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol

from fastapi import APIRouter, HTTPException, Query

SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / "ml" / "data" / "weather"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
LICENCE = "CC BY 4.0 - weather data by Open-Meteo.com (https://open-meteo.com/en/licence)"
DISCLAIMER = ("Model-derived rainfall context. Not an observation, not an official IMD warning, "
              "and not evidence that any road or crossing is passable or closed.")
WINDOWS_H = (1, 6, 24, 72)

# Approximate town centres, used only to sample a ~10 km weather model grid.
PILOT_POINTS = (
    ("medak", 18.046, 78.263),
    ("ramayampet", 18.112, 78.432),
    ("yellareddy", 18.189, 78.021),
    ("kamareddy", 18.320, 78.337),
    ("banswada", 18.383, 77.880),
)


class WeatherUnavailable(RuntimeError):
    pass


def http_get(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "kavach-research-prototype"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class Resilient:
    """Cache, timeout, retry with exponential backoff, and a consecutive-failure circuit breaker."""

    def __init__(self, get: Callable[[str, float], bytes] = http_get, timeout: float = 10.0,
                 attempts: int = 3, backoff: float = 0.5, ttl: float = 900.0,
                 threshold: int = 3, cooldown: float = 60.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
                 max_entries: int = 32):
        self.get, self.timeout, self.attempts, self.backoff = get, timeout, attempts, backoff
        self.ttl, self.threshold, self.cooldown = ttl, threshold, cooldown
        self.clock, self.sleep = clock, sleep
        self.cache: dict[str, tuple[float, bytes, str]] = {}
        self.failures = 0
        self.open_until = 0.0
        self.lock = threading.Lock()
        self.max_entries = max_entries
        # One outbound request at a time, so a slow provider cannot tie up every worker thread.
        self.in_flight = threading.Lock()

    def fetch(self, url: str) -> tuple[bytes, str]:
        """Return (body, retrieved_at). A cached body keeps its original retrieval time."""
        with self.lock:
            hit = self.cache.get(url)
            if hit and self.clock() - hit[0] < self.ttl:
                return hit[1], hit[2]
            if self.clock() < self.open_until:
                raise WeatherUnavailable("circuit breaker open")
        if not self.in_flight.acquire(blocking=False):
            raise WeatherUnavailable("provider busy with another request")
        try:
            return self._fetch(url)
        finally:
            self.in_flight.release()

    def _fetch(self, url: str) -> tuple[bytes, str]:
        error: Exception | None = None
        for attempt in range(self.attempts):
            try:
                body = self.get(url, self.timeout)
                retrieved = utc_now()
                with self.lock:
                    self.failures, self.open_until = 0, 0.0
                    self.cache.pop(url, None)
                    self.cache[url] = (self.clock(), body, retrieved)
                    while len(self.cache) > self.max_entries:
                        del self.cache[next(iter(self.cache))]  # oldest first
                return body, retrieved
            except urllib.error.HTTPError as exc:
                error = exc
                if exc.code < 500 and exc.code != 429:
                    # Our request is wrong: retrying cannot help, and it says nothing about the provider's health.
                    raise WeatherUnavailable(f"provider request failed: {exc}") from exc
            except (OSError, http.client.HTTPException) as exc:
                error = exc
            if attempt + 1 < self.attempts:
                self.sleep(self.backoff * 2 ** attempt)
        with self.lock:
            self.failures += 1
            if self.failures >= self.threshold:
                self.open_until = self.clock() + self.cooldown
        raise WeatherUnavailable(f"provider request failed: {error}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_utc(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def accumulate(series: list[tuple[datetime, float | None]], reference: datetime, hours: int,
               ahead: bool = False) -> float | None:
    """Sum of hourly totals in a window. Open-Meteo stamps each total at the END of its hour.

    Returns None when any hour is missing: a partial sum would understate rainfall.
    """
    reference = reference.replace(minute=0, second=0, microsecond=0)
    start = reference if ahead else reference - timedelta(hours=hours)
    wanted = [start + timedelta(hours=i) for i in range(1, hours + 1)]
    values = dict(series)
    if any(values.get(t) is None for t in wanted):
        return None
    return round(sum(values[t] for t in wanted), 2)


def to_records(body: bytes, points, kind: str, source_url: str, retrieved_at: str) -> list[dict]:
    payload = json.loads(body)
    payload = payload if isinstance(payload, list) else [payload]
    if len(payload) != len(points):
        raise WeatherUnavailable("provider returned an unexpected number of points")
    records = []
    for (point_id, lat, lon), item in zip(points, payload):
        if item.get("utc_offset_seconds") != 0:
            raise WeatherUnavailable("provider response is not in UTC")
        hourly, units = item["hourly"], item["hourly_units"]
        if units.get("precipitation") != "mm":
            raise WeatherUnavailable("unexpected precipitation unit")
        times = [parse_utc(t) for t in hourly["time"]]
        rain = hourly["precipitation"]
        probability = hourly.get("precipitation_probability") or [None] * len(times)
        series = list(zip(times, rain))
        if kind == "forecast":
            reference = parse_utc(retrieved_at)
        else:  # reanalysis: last hour that actually has a value
            reference = max((t for t, v in series if v is not None), default=times[-1])
        reference = reference.replace(minute=0, second=0, microsecond=0)
        records.append({
            "point_id": point_id,
            "requested": {"lat": lat, "lon": lon},
            "model_grid": {"lat": item["latitude"], "lon": item["longitude"]},
            "kind": kind,
            "source": "Open-Meteo",
            "source_url": source_url,
            "retrieved_at": retrieved_at,
            "issue_time": None,
            "issue_time_note": "Open-Meteo does not return the model run time in this response",
            "reference_time": reference.isoformat(),
            "valid_from": times[0].isoformat(),
            "valid_to": times[-1].isoformat(),
            "timezone": "UTC",
            "units": {"precipitation": "mm", **({"precipitation_probability": "%"} if kind == "forecast" else {})},
            "licence": LICENCE,
            "official_warning": False,
            "past_mm": {f"{h}h": accumulate(series, reference, h) for h in WINDOWS_H},
            "next_mm": ({f"{h}h": accumulate(series, reference, h, ahead=True) for h in WINDOWS_H}
                        if kind == "forecast" else None),
            "hourly": [{"valid_time": t.isoformat(), "precipitation_mm": v, "precipitation_probability_pct": p}
                       for t, v, p in zip(times, rain, probability)],
        })
    return records


class WeatherProvider(Protocol):
    def forecast(self, points=PILOT_POINTS) -> list[dict]: ...
    def history(self, start: str, end: str, points=PILOT_POINTS) -> list[dict]: ...


def forecast_url(points=PILOT_POINTS) -> str:
    return FORECAST_URL + "?" + urllib.parse.urlencode({
        "latitude": ",".join(str(p[1]) for p in points), "longitude": ",".join(str(p[2]) for p in points),
        "hourly": "precipitation,precipitation_probability", "past_days": 4, "forecast_days": 4,
        "timezone": "UTC"}, safe=",")


def history_url(start: str, end: str, points=PILOT_POINTS) -> str:
    return ARCHIVE_URL + "?" + urllib.parse.urlencode({
        "latitude": ",".join(str(p[1]) for p in points), "longitude": ",".join(str(p[2]) for p in points),
        "start_date": start, "end_date": end, "hourly": "precipitation", "timezone": "UTC"}, safe=",")


class OpenMeteoProvider:
    def __init__(self, client: Resilient | None = None):
        self.client = client or Resilient()

    def _run(self, url: str, points, kind: str) -> list[dict]:
        body, retrieved = self.client.fetch(url)
        try:
            return to_records(body, points, kind, url, retrieved)
        except (ValueError, KeyError, TypeError) as exc:
            raise WeatherUnavailable(f"malformed provider response: {exc}") from exc

    def forecast(self, points=PILOT_POINTS) -> list[dict]:
        return self._run(forecast_url(points), points, "forecast")

    def history(self, start: str, end: str, points=PILOT_POINTS) -> list[dict]:
        return self._run(history_url(start, end, points), points, "reanalysis")


class IMDProvider:
    """Disabled adapter: IMD API access needs credentials/IP allow-listing that this project does not have."""
    enabled = False

    def forecast(self, points=PILOT_POINTS) -> list[dict]:
        raise WeatherUnavailable("IMD adapter disabled: no API access configured")

    def history(self, start: str, end: str, points=PILOT_POINTS) -> list[dict]:
        raise WeatherUnavailable("IMD adapter disabled: no API access configured")


class ReplayProvider:
    """Offline replay of the pinned snapshot; refuses a file whose SHA-256 differs from the manifest."""

    def __init__(self, directory: Path = SNAPSHOT_DIR):
        self.directory = Path(directory)

    def _load(self, kind: str) -> list[dict]:
        try:
            manifest = json.loads((self.directory / "manifest.json").read_text(encoding="utf-8"))
            entry = next(e for e in manifest["files"] if e["kind"] == kind)
            body = (self.directory / entry["file"]).read_bytes()
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            raise WeatherUnavailable(f"no usable pinned snapshot: {exc}") from exc
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise WeatherUnavailable("pinned snapshot hash mismatch")
        points = [(p["point_id"], p["lat"], p["lon"]) for p in manifest["points"]]
        return to_records(body, points, kind, entry["source_url"], entry["retrieved_at"])

    def forecast(self, points=None) -> list[dict]:
        return self._load("forecast")

    def history(self, start: str = "", end: str = "", points=None) -> list[dict]:
        return self._load("reanalysis")


router = APIRouter()
_live = OpenMeteoProvider()


def live_enabled() -> bool:
    return os.environ.get("KAVACH_WEATHER_LIVE", "").lower() in {"1", "true", "yes"}


@router.get("/v1/weather")
def weather(kind: str = Query(default="forecast", pattern="^(forecast|reanalysis)$"),
            start: str = Query(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$"),
            end: str = Query(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")):
    mode, degraded = "replay", None
    provider = ReplayProvider()
    try:
        if live_enabled():
            try:
                if kind == "forecast":
                    records = _live.forecast()
                else:
                    today = datetime.now(timezone.utc).date()
                    first, last = start or str(today - timedelta(days=12)), end or str(today - timedelta(days=6))
                    if not 0 <= (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days <= 31:
                        raise HTTPException(422, "history range must be 0 to 31 days")
                    if datetime.fromisoformat(last).date() > today:
                        raise HTTPException(422, "history dates cannot be in the future")
                    records = _live.history(first, last)
                mode = "live"
            except WeatherUnavailable as exc:
                degraded = str(exc)
        if mode == "replay":
            if start or end:
                if not degraded:
                    raise HTTPException(422, "a custom date range needs live mode; replay serves the pinned snapshot")
            records = provider.forecast() if kind == "forecast" else provider.history()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except WeatherUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"mode": mode, "degraded_reason": degraded, "official_warning": False,
            "disclaimer": DISCLAIMER, "records": records}
