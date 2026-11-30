"""Inspection ranker experiment: seeded SYNTHETIC closure scenarios over the real directed road graph.

Question: in which order should UNKNOWN crossings be inspected to find the closures that cut
settlements off from facilities? Hidden closures create the labels; models see only noisy,
observable features. Nothing here is real flood evidence. Server-side experiment only.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "server"))
from kavach import graph as G  # noqa: E402
from kavach.pack import load_pack  # noqa: E402

PACK = ROOT.parent / "data" / "packs" / "kavach-osm-medak-kamareddy"
SEED = 20260
FAMILIES, PER_FAMILY = 500, 4
FEATURES = ["structural_single", "structural_cluster", "is_ford", "crossings_within_2km",
            "settlements_within_3km", "facility_km", "depot_km", "rain_estimate", "citizen_report"]
SIGNALS = ["rain_estimate", "citizen_report"]


class Reachability:
    """Exact, much smaller form of isolated_settlements: two-way roads without a crossing are merged."""

    def __init__(self, graph: G.RoadGraph, vehicle: str = "light"):
        parent = {n: n for n in graph.nodes}

        def find(n):
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        edges = [e for e in graph.edges.values() if not e.allowed_vehicles or vehicle in e.allowed_vehicles]
        for e in edges:
            if not e.crossing_id and not e.oneway:
                parent[find(e.u)] = find(e.v)
        self.into: dict[str, list[tuple[str, str | None]]] = {}
        for e in edges:
            a, b = find(e.u), find(e.v)
            if a == b:
                continue
            self.into.setdefault(b, []).append((a, e.crossing_id))
            if not e.oneway:
                self.into.setdefault(a, []).append((b, e.crossing_id))
        self.facilities = {find(n.node_id) for n in graph.nodes.values() if n.kind == "facility"}
        self.settlements = {n.node_id: find(n.node_id) for n in graph.nodes.values() if n.kind == "settlement"}

    def isolated(self, closed: frozenset[str] = frozenset()) -> set[str]:
        seen = set(self.facilities)
        queue = deque(seen)
        while queue:
            for previous, crossing in self.into.get(queue.popleft(), ()):
                if previous not in seen and crossing not in closed:
                    seen.add(previous)
                    queue.append(previous)
        return {s for s, component in self.settlements.items() if component not in seen}


def km(a, b):
    """Equirectangular distance; adequate across one pilot zone."""
    x = (b[..., 1] - a[..., 1]) * 111.32 * math.cos(math.radians(18.2))
    return np.hypot(x, (b[..., 0] - a[..., 0]) * 110.57)


class World:
    def __init__(self):
        self.graph = load_pack(PACK)["graph"]
        self.reach = Reachability(self.graph)
        self.ids = sorted(self.graph.crossings)
        position = {}
        for e in self.graph.edges.values():
            if e.crossing_id:
                position.setdefault(e.crossing_id, []).extend(
                    [(self.graph.nodes[n].lat, self.graph.nodes[n].lon) for n in (e.u, e.v)])
        self.xy = np.array([np.mean(position[c], axis=0) for c in self.ids])
        nodes = self.graph.nodes.values()
        self.facility_xy = np.array(sorted((n.lat, n.lon) for n in nodes if n.kind == "facility"))
        settlement_xy = np.array([(n.lat, n.lon) for n in nodes if n.kind == "settlement"])
        base = self.reach.isolated()
        between = km(self.xy[:, None], self.xy[None, :])
        crit = self.graph.precomputed_criticality or G.criticality(self.graph)
        self.is_ford = np.array([self.graph.crossings[c].kind == "ford" for c in self.ids], dtype=float)
        self.static = np.column_stack([
            [crit.get(c, 0) for c in self.ids],
            [len(self.reach.isolated(frozenset(self.ids[j] for j in np.flatnonzero(row <= 0.3))) - base)
             for row in between],
            self.is_ford,
            (between <= 2.0).sum(axis=1) - 1,
            (km(self.xy[:, None], settlement_xy[None, :]) <= 3.0).sum(axis=1),
            km(self.xy[:, None], self.facility_xy[None, :]).min(axis=1),
        ])

    def storm(self, cells, points):
        return sum(a * np.exp(-0.5 * (km(points, np.array(c)) / r) ** 2) for c, r, a in cells)

    def scenario(self, family: int, member: int) -> dict:
        """Family = storm footprint and latent crossing vulnerability; members vary truth and observations."""
        fam = np.random.default_rng([SEED, family])
        low, high = self.xy.min(axis=0), self.xy.max(axis=0)
        cells = [(tuple(fam.uniform(low, high)), fam.uniform(6, 25), fam.uniform(0.5, 1.5))
                 for _ in range(fam.integers(1, 3))]
        vulnerability = fam.normal(0, 1, len(self.ids))  # hidden
        rng = np.random.default_rng([SEED, family, member])
        logit = -3.0 + 3.0 * self.storm(cells, self.xy) + 1.0 * vulnerability + 1.0 * self.is_ford
        closed = rng.random(len(self.ids)) < 1 / (1 + np.exp(-logit))
        candidates = np.flatnonzero(rng.random(len(self.ids)) >= 0.1)  # the rest are already verified
        depot = self.facility_xy[rng.integers(len(self.facility_xy))]
        coarse = np.round(self.xy, 1)  # a ~11 km forecast grid with error, not the true storm
        rain = np.maximum(0, self.storm(cells, coarse) + rng.normal(0, 0.35, len(self.ids)))
        report = rng.random(len(self.ids)) < np.where(closed, 0.25, 0.05)

        closed_set = frozenset(self.ids[i] for i in np.flatnonzero(closed))
        isolated = self.reach.isolated(closed_set)
        restored = np.zeros(len(self.ids), dtype=int)  # label only: never a feature
        for i in np.flatnonzero(closed):
            restored[i] = len(isolated) - len(self.reach.isolated(closed_set - {self.ids[i]}))
        features = np.column_stack([self.static, km(self.xy, depot), rain, report.astype(float)])
        return {"family": family, "candidates": candidates, "X": features[candidates],
                "grade": np.minimum(restored[candidates], 2),
                "loss": len(isolated - self.reach.isolated()) > 0}


def ndcg(grades_in_order: np.ndarray, k: int) -> float:
    discount = 1 / np.log2(np.arange(2, k + 2))
    gains = 2.0 ** grades_in_order - 1
    top, ideal = gains[:k], np.sort(gains)[::-1][:k]
    return float((top * discount[:len(top)]).sum() / (ideal * discount[:len(ideal)]).sum())


def score_order(grades: np.ndarray, order: np.ndarray) -> dict:
    ordered = grades[order]
    hits = np.flatnonzero(ordered > 0) + 1
    return {"ndcg@5": ndcg(ordered, 5), "ndcg@10": ndcg(ordered, 10),
            "inspections_to_first": float(hits[0]), "inspections_to_all": float(hits[-1]),
            "missed_share@10": float((hits > 10).mean()), "scenario_found_none@10": float(hits[0] > 10)}


def evaluate(world: World, scenarios: list[dict], scorers: dict) -> tuple[dict, dict]:
    per = {name: [] for name in ["random", "structural_baseline", *scorers]}
    rng = np.random.default_rng(SEED)
    for s in scenarios:
        grades = s["grade"]
        shuffled = [score_order(grades, rng.permutation(len(grades))) for _ in range(50)]
        per["random"].append({k: float(np.mean([m[k] for m in shuffled])) for k in shuffled[0]})
        ids = [world.ids[i] for i in s["candidates"]]
        local = {c: i for i, c in enumerate(ids)}
        statuses = {c: G.VERIFIED_OPEN for c in world.ids if c not in local}
        ranking = G.inspection_ranking(world.graph, statuses)  # the shipped deterministic ranking
        per["structural_baseline"].append(
            score_order(grades, np.array([local[r["crossing_id"]] for r in ranking if r["crossing_id"] in local])))
        for name, scorer in scorers.items():
            per[name].append(score_order(grades, np.argsort(-scorer(s["X"]), kind="stable")))
    summary = {name: {k: round(float(np.mean([m[k] for m in rows])), 4) for k in rows[0]}
               for name, rows in per.items()}
    return summary, per


def bootstrap(per, scenarios, a, b, metric="ndcg@10", rounds=2000) -> dict:
    """Mean paired difference a-b with a 95% interval, resampling whole families."""
    groups: dict[int, list[float]] = {}
    for s, x, y in zip(scenarios, per[a], per[b]):
        groups.setdefault(s["family"], []).append(x[metric] - y[metric])
    sums = np.array([sum(v) for v in groups.values()])
    counts = np.array([len(v) for v in groups.values()])
    picks = np.random.default_rng(SEED).integers(0, len(sums), (rounds, len(sums)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    return {"mean": round(float(sums.sum() / counts.sum()), 4),
            "ci95": [round(float(np.percentile(means, q)), 4) for q in (2.5, 97.5)]}


def main() -> None:
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    world = World()
    everything = [world.scenario(f, m) for f in range(FAMILIES) for m in range(PER_FAMILY)]
    order = np.random.default_rng(SEED).permutation(FAMILIES)
    names = {"train": set(order[:300]), "val": set(order[300:400]), "test": set(order[400:])}
    # Scenarios with no single-crossing access loss have no ranking target; they are counted, not scored.
    parts = {k: [s for s in everything if s["family"] in v and s["grade"].any()] for k, v in names.items()}
    stack = lambda part, cols: (np.vstack([s["X"][:, cols] for s in part]),
                                np.concatenate([s["grade"] for s in part]), [len(s["grade"]) for s in part])

    def train_lgb(cols):
        Xt, yt, gt = stack(parts["train"], cols)
        Xv, yv, gv = stack(parts["val"], cols)
        model = lgb.train(
            {"objective": "lambdarank", "metric": "ndcg", "eval_at": [10], "num_leaves": 15,
             "learning_rate": 0.03, "min_data_in_leaf": 100, "lambda_l2": 1.0, "label_gain": [0, 1, 3],
             "seed": SEED, "deterministic": True, "force_col_wise": True, "num_threads": 2, "verbosity": -1},
            lgb.Dataset(Xt, yt, group=gt), num_boost_round=600,
            valid_sets=[lgb.Dataset(Xv, yv, group=gv)], callbacks=[lgb.early_stopping(50, verbose=False)])
        return model, lambda X: model.predict(X[:, cols])

    every = list(range(len(FEATURES)))
    Xt, yt, _ = stack(parts["train"], every)
    logistic = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xt, yt > 0)
    model, lgb_score = train_lgb(every)
    _, no_signal_score = train_lgb([i for i, f in enumerate(FEATURES) if f not in SIGNALS])
    scorers = {"nearest_first": lambda X: -X[:, FEATURES.index("depot_km")],
               "logistic_regression": logistic.decision_function,
               "lightgbm": lgb_score, "lightgbm_without_rain_or_reports": no_signal_score}
    summary, per = evaluate(world, parts["test"], scorers)

    digest = hashlib.sha256()
    for s in everything:
        for key in ("candidates", "X", "grade"):
            digest.update(np.round(s[key], 6).tobytes())
    artifact = ROOT / "artifacts" / "inspection_ranker_lgbm.txt"
    artifact.parent.mkdir(exist_ok=True)
    artifact.write_bytes(model.model_to_string().encode("utf-8"))
    report = {
        "warning": "SYNTHETIC closure scenarios on a real OSM graph. Not evidence of field performance.",
        "dataset_fingerprint": "sha256:" + digest.hexdigest(),
        "graph_version": world.graph.version(),
        "seed": SEED,
        "crossings": len(world.ids),
        "crossings_with_single_closure_criticality": int((world.static[:, 0] > 0).sum()),
        "crossings_that_are_ever_relevant": len({int(s["candidates"][i]) for s in everything
                                                 for i in np.flatnonzero(s["grade"])}),
        "settlements_isolated_with_everything_open": len(world.reach.isolated()),
        "families": {"total": FAMILIES, "train": 300, "val": 100, "test": 100, "scenarios_per_family": PER_FAMILY},
        "scenarios": {"total": len(everything), "with_any_access_loss": sum(s["loss"] for s in everything),
                      "with_a_rankable_target": sum(bool(s["grade"].any()) for s in everything),
                      "scored": {k: len(v) for k, v in parts.items()}},
        "features": FEATURES,
        "lightgbm": {"version": lgb.__version__, "best_iteration": model.best_iteration,
                     "artifact_bytes": artifact.stat().st_size,
                     "gain": {f: round(float(g), 1) for f, g in
                              zip(FEATURES, model.feature_importance("gain"))}},
        "test": summary,
        "paired_ndcg@10_difference": {
            f"lightgbm_minus_{other}": bootstrap(per, parts["test"], "lightgbm", other)
            for other in ("structural_baseline", "logistic_regression", "lightgbm_without_rain_or_reports")},
    }
    out = ROOT / "reports" / "inspection_ranker_metrics.json"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes((json.dumps(report, indent=1) + "\n").encode("utf-8"))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
