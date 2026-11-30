"""Fetch real Open-Meteo responses and pin them (raw bytes + SHA-256 manifest) for offline replay."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from kavach import weather as W  # noqa: E402

START, END = sys.argv[1:3] if len(sys.argv) == 3 else ("2026-11-15", "2026-11-22")
W.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
client = W.Resilient(timeout=30)
files = []
for kind, name, url in (("forecast", "openmeteo_forecast.json", W.forecast_url()),
                        ("reanalysis", "openmeteo_archive.json", W.history_url(START, END))):
    body, retrieved = client.fetch(url)
    records = W.to_records(body, W.PILOT_POINTS, kind, url, retrieved)
    (W.SNAPSHOT_DIR / name).write_bytes(body)
    files.append({"kind": kind, "file": name, "source_url": url, "retrieved_at": retrieved,
                  "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "licence": W.LICENCE})
    print(kind, len(body), files[-1]["sha256"])
    for r in records:
        print("  ", r["point_id"], "past", r["past_mm"], "next", r["next_mm"])
manifest = {"schema": 1, "points": [{"point_id": p, "lat": a, "lon": o} for p, a, o in W.PILOT_POINTS],
            "files": files}
(W.SNAPSHOT_DIR / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
