"""SHA-256 manifest and basic quality checks for the government files in ml/data/raw (not committed).

None of them is used for training or by the server. Standard library only.
"""
import collections
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
NWDP = "https://nwdp.nwic.gov.in/dataset/"
SOURCES = {
    "imd_ind2025_rfp25.nc": ("IMD Pune 0.25 degree daily gridded rainfall, 2025",
                             "POST https://imdpune.gov.in/cmpg/Griddata/RF25.php (RF25=2025)",
                             "not stated on the download page; not redistributed"),
    "nwdp_rainfall_tel_hr_telangana_sw_2026_2030.csv": (
        "NWDP Telangana SW hourly telemetry rainfall, 2026 onwards",
        NWDP + "c41fc083-97c2-4aa2-b03d-4265bd245113/resource/afe7a84b-dc63-4172-8a7f-cadf49403b46/"
               "download/rainfall_tel_hr_telangana_sw_ts_2026_2030.csv", "Other (Open), as listed by NWDP"),
    "nwdp_rwl_tel_hr_telangana_sw_godavari_2026_2030.csv": (
        "NWDP Telangana SW hourly river water level, Godavari, 2026 onwards",
        NWDP + "eff124ad-e099-4b7f-a19b-3a367cd76d2b/resource/102af52d-5654-4823-b4e6-99c96bec91d0/"
               "download/rwl_tel_hr_telangana_sw_006_2026_2030.csv", "Other (Open), as listed by NWDP"),
}


def csv_quality(path: Path) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    value_column = list(rows[0])[-1]
    values, times = [], []
    for row in rows:
        times.append(datetime.strptime(row["Data Acquisition Time"], "%d-%m-%Y %H:%M"))
        if row[value_column] not in ("", "-"):
            values.append(float(row[value_column]))
    keys = collections.Counter((r["Station"], r["Data Acquisition Time"]) for r in rows)
    pilot = [r for r in rows if r["District"] in ("MEDAK", "KAMAREDDY")]
    return {"rows": len(rows), "value_column": value_column, "stations": len({r["Station"] for r in rows}),
            "pilot_rows": dict(collections.Counter(r["District"] for r in pilot)),
            "pilot_stations": len({r["Station"] for r in pilot}),
            "first_time": min(times).isoformat(), "last_time": max(times).isoformat(),
            "timezone": "not declared in the file",
            "duplicate_station_time_rows": sum(n - 1 for n in keys.values()),
            "missing_values": len(rows) - len(values), "min": min(values), "max": max(values),
            "negative_values": sum(v < 0 for v in values), "values_over_100": sum(v > 100 for v in values)}


files = []
for name, (title, source, licence) in SOURCES.items():
    path = RAW / name
    data = path.read_bytes()
    entry = {"file": name, "title": title, "source": source, "licence": licence, "bytes": len(data),
             "sha256": hashlib.sha256(data).hexdigest(),
             "retrieved_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")}
    if path.suffix == ".csv":
        entry["quality"] = csv_quality(path)
    else:
        entry["quality"] = {"checked": "file signature only", "netcdf_classic": data[:3] == b"CDF"}
    files.append(entry)
out = ROOT / "data" / "government_manifest.json"
out.write_bytes((json.dumps({"schema": 1, "files": files}, indent=1) + "\n").encode())
print(out.read_text())
