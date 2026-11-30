"""Run the coordinate-route regression matrix against a built route database.

    python scripts/route_regression.py ROUTES.sqlite [--json OUT.json] [--only NAME]

Every case runs in its own process so peak memory belongs to that case alone. Both
crossing policies run. Nothing here raises the product search limits.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

PLACES = {
    "Hyderabad": (17.3871, 78.4747), "Secunderabad": (17.4399, 78.4983), "Charminar": (17.3616, 78.4747),
    "HITEC City": (17.4474, 78.3762), "Gachibowli": (17.4401, 78.3489), "Uppal": (17.4018, 78.5602),
    "Kukatpally": (17.4849, 78.4138), "LB Nagar": (17.3457, 78.5522), "Airport (RGIA)": (17.2403, 78.4294),
    "Warangal": (17.9689, 79.5941), "Karimnagar": (18.4386, 79.1288), "Nizamabad": (18.6725, 78.0941),
    "Khammam": (17.2473, 80.1514), "Nalgonda": (17.0541, 79.2671), "Mahabubnagar": (16.7488, 77.9855),
    "Vijayawada": (16.5062, 80.6480), "Tirupati": (13.6288, 79.4192), "Guntur": (16.3067, 80.4365),
    "Visakhapatnam": (17.6868, 83.2185),
}
PAIRS = [("Uppal", "HITEC City"), ("Secunderabad", "Charminar"), ("Kukatpally", "LB Nagar"),
         ("Gachibowli", "Airport (RGIA)"), ("Hyderabad", "Secunderabad")]
PAIRS += [("Hyderabad", name) for name in ("Warangal", "Karimnagar", "Nizamabad", "Khammam", "Nalgonda",
                                            "Mahabubnagar", "Vijayawada", "Tirupati")]
PAIRS += [("Vijayawada", "Guntur"), ("Vijayawada", "Visakhapatnam"), ("Warangal", "Hyderabad")]
EDGE_CASES = {
    "off-graph origin (Bay of Bengal)": ((15.0, 82.5), PLACES["Hyderabad"], "light"),
    "off-graph destination (Bengaluru)": (PLACES["Hyderabad"], (12.9716, 77.5946), "light"),
    "invalid latitude": ((91.0, 78.0), PLACES["Hyderabad"], "light"),
    "invalid NaN": ((math.nan, 78.0), PLACES["Hyderabad"], "light"),
}


def _mid(a: tuple, b: tuple, fraction: float) -> tuple[float, float]:
    return a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction


def derived_cases(path: Path) -> dict:
    """One-way and vehicle-restriction cases picked deterministically from real segments near Hyderabad."""
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    near = ("SELECT u.lat,u.lon,v.lat,v.lon,e.way_id,e.segment_index FROM route_node_cells c "
            "CROSS JOIN route_edges e ON e.u=c.osm_id JOIN route_nodes u ON u.osm_id=e.u "
            "JOIN route_nodes v ON v.osm_id=e.v WHERE c.cell_x BETWEEN 7830 AND 7865 "
            "AND c.cell_y BETWEEN 1720 AND 1755 AND +e.crossing_way_id IS NULL AND {} "
            "ORDER BY e.length_m DESC,e.way_id,e.segment_index LIMIT 1")
    cases = {}
    row = db.execute(near.format("e.oneway=1 AND e.vehicle_mask=7 AND e.speed_kmh>=60 AND e.length_m<1000")).fetchone()
    if row:
        a, b = _mid(row[:2], row[2:4], 0.2), _mid(row[:2], row[2:4], 0.8)
        cases[f"one-way along R{row[4]}.{row[5]}"] = (a, b, "light")
        cases[f"one-way against R{row[4]}.{row[5]}"] = (b, a, "light")
    row = db.execute(near.format("(e.vehicle_mask & 4)=0 AND (e.vehicle_mask & 1)!=0 AND e.length_m>100")).fetchone()
    if row:
        a, b = _mid(row[:2], row[2:4], 0.2), _mid(row[:2], row[2:4], 0.8)
        for vehicle in ("light", "heavy"):
            cases[f"{vehicle} on heavy-denied R{row[4]}.{row[5]}"] = (a, b, vehicle)
    db.close()
    return cases


def all_cases(path: Path) -> dict:
    cases = {f"{a} -> {b}": (PLACES[a], PLACES[b], "light") for a, b in PAIRS}
    cases["heavy Hyderabad -> Warangal"] = (PLACES["Hyderabad"], PLACES["Warangal"], "heavy")
    cases.update(derived_cases(path))
    cases.update(EDGE_CASES)
    return cases


def peak_memory_bytes() -> int | None:
    if sys.platform != "win32":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

    counters = Counters(cb=ctypes.sizeof(Counters))
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    if not kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        return None
    return counters.PeakWorkingSetSize


def road_continuity(db: sqlite3.Connection, route: dict, vehicle: str) -> bool:
    """Every hop between route nodes must be a stored segment, legal for the direction and vehicle."""
    bit = {"light": 1, "medium": 2, "heavy": 4}[vehicle]
    nodes = [int(n) for n in route["path"][1:-1]]
    return all(db.execute(
        "SELECT 1 FROM route_edges WHERE ((u=? AND v=? AND oneway!=-1) OR (v=? AND u=? AND oneway!=1)) "
        "AND (vehicle_mask & ?)!=0", (a, b, a, b, bit)).fetchone() for a, b in zip(nodes, nodes[1:]))


def run_one(path: Path, name: str, case: list, policy: str) -> dict:
    from kavach.statewide_routes import StatewideRoutes

    origin, destination, vehicle = case
    routes = StatewideRoutes(path)
    started = time.perf_counter()
    result = routes.compute_coordinates(*origin, *destination, vehicle=vehicle, policy=policy)
    elapsed = time.perf_counter() - started
    best = (result.get("routes") or [{}])[0]
    return {
        "case": name, "policy": policy, "vehicle": vehicle,
        "result": result.get("result", "INVALID_INPUT" if "error" in result else "?"),
        "distance_km": None if result.get("distance_m") is None else round(result["distance_m"] / 1000, 2),
        "eta_min": None if result.get("travel_time_s") is None else round(result["travel_time_s"] / 60, 1),
        "expanded": result.get("expanded_nodes"), "elapsed_s": round(elapsed, 2),
        "peak_mb": round((peak_memory_bytes() or 0) / 1_048_576),
        "snap_m": [best.get("origin_snap_distance_m"), best.get("destination_snap_distance_m")],
        "points": len(best.get("geometry", [])),
        "road_continuous": road_continuity(routes.db, best, vehicle) if best else None,
        "uncertain_crossings": len(best.get("uncertain_crossings", [])),
        "excluded_unverified": result.get("unverified_segments_excluded"),
        "strategy": result.get("search_strategy"),
        "reason": result.get("error") or (result.get("caveat") if result.get("result") != "ROUTE_CANDIDATE" else None),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("routes", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--only", help="run cases whose name contains this text")
    parser.add_argument("--child", nargs=3, metavar=("NAME", "CASE", "POLICY"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        name, case, policy = args.child
        print(json.dumps(run_one(args.routes, name, json.loads(case), policy)))
        return
    rows = []
    for name, case in all_cases(args.routes).items():
        if args.only and args.only not in name:
            continue
        for policy in ("unverified_warning", "strict"):
            child = subprocess.run([sys.executable, __file__, str(args.routes), "--child", name, json.dumps(case), policy],
                                   capture_output=True, text=True, timeout=900)
            row = (json.loads(child.stdout) if child.returncode == 0 else
                   {"case": name, "policy": policy, "result": "CRASH", "reason": child.stderr[-500:]})
            rows.append(row)
            print("{case} | {policy} | {result} | {km} km | {eta} min | {exp} exp | {sec} s | {mb} MB | snap {snap} | "
                  "uncertain {unc} | {strategy} | continuous {cont}"
                  .format(case=name, policy=policy, result=row["result"], km=row.get("distance_km"),
                          eta=row.get("eta_min"), exp=row.get("expanded"), sec=row.get("elapsed_s"),
                          mb=row.get("peak_mb"), snap=row.get("snap_m"), unc=row.get("uncertain_crossings"),
                          strategy=row.get("strategy"), cont=row.get("road_continuous")), flush=True)
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
