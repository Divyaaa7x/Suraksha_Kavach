"""Train the incident-text classifier on SYNTHETIC templates and export kavach-linear-v1.

Writes ml/data/incident_text_synthetic.jsonl, ml/registry/incident-text-<v>.json, parity.json and
ml/reports/incident_text_metrics.json. Run ml/build_manifest.py afterwards.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_recall_fscore_support

import linear_ref
import text_data as D

ROOT = Path(__file__).resolve().parent
VERSION = "0.1.0"
BUCKETS = 16384
C = 10.0
PARITY_TEXTS = [
    "Need an ambulance at Medak urgently",
    "  The   road to Kamareddy is NOT blocked \n",
    "మెదక్ లో నీటి మట్టం పెరుగుతోంది",
    "memu Yellareddy daggara chikkukunnam",
    "Banswada లో heavy rain since morning",
    "మాకు ఆశ్రయం కావాలి",
    "nobody is stranded here, all fine",
    "road open undo ledo teliyadu",
    "vaagu overflow అవుతోంది near Toopran",
    "current bill eppudu kattali",
    "qzx 12345",
    "ok",
    "",
]


def matrix(texts: list[str]) -> csr_matrix:
    data, cols, ptr = [], [], [0]
    for text in texts:
        x = linear_ref.features(text, 3, 5, BUCKETS)
        cols.extend(x.keys())
        data.extend(x.values())
        ptr.append(len(cols))
    return csr_matrix((data, cols, ptr), shape=(len(texts), BUCKETS))


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def decide(probs: np.ndarray, threshold: float) -> np.ndarray:
    return np.where(probs.max(axis=1) < threshold, D.LABELS.index("UNKNOWN"), probs.argmax(axis=1))


def macro_f1(y, pred) -> float:
    return float(f1_score(y, pred, labels=range(len(D.LABELS)), average="macro", zero_division=0))


def calibration(probs: np.ndarray, y: np.ndarray, bins: int = 10) -> dict:
    confidence, correct = probs.max(axis=1), probs.argmax(axis=1) == y
    table, ece = [], 0.0
    for i in range(bins):
        mask = (confidence > i / bins) & (confidence <= (i + 1) / bins)
        if mask.any():
            acc, conf = float(correct[mask].mean()), float(confidence[mask].mean())
            ece += mask.mean() * abs(acc - conf)
            table.append({"bin": f"{i / bins:.1f}-{(i + 1) / bins:.1f}", "n": int(mask.sum()),
                          "accuracy": round(acc, 3), "confidence": round(conf, 3)})
    onehot = np.eye(len(D.LABELS))[y]
    return {"ece": round(float(ece), 4), "brier": round(float(((probs - onehot) ** 2).sum(axis=1).mean()), 4),
            "reliability": table}


def fit(parts: dict) -> dict:
    """Logistic regression, then temperature and abstention threshold chosen on validation groups only."""
    y = {k: np.array([D.LABELS.index(r["label"]) for r in v]) for k, v in parts.items()}
    X = {k: matrix([r["text"] for r in v]) for k, v in parts.items()}
    model = LogisticRegression(C=C, max_iter=3000).fit(X["train"], y["train"])
    weights, bias = np.asarray(model.coef_), np.asarray(model.intercept_)
    val_scores = X["val"] @ weights.T + bias
    nll = lambda t: -np.log(softmax(val_scores / t)[np.arange(len(y["val"])), y["val"]] + 1e-12).mean()
    temperature = float(min(np.geomspace(0.1, 10, 121), key=nll))
    weights, bias = (weights / temperature).astype("<f4"), (bias / temperature).astype("<f4")
    val_probs = softmax(X["val"] @ weights.T + bias)
    thresholds = [round(0.05 * i, 2) for i in range(4, 17)]  # 0.20 .. 0.80
    threshold = max(thresholds, key=lambda t: (macro_f1(y["val"], decide(val_probs, t)), -t))
    probs = softmax(X["test"] @ weights.T + bias)
    return {"weights": weights, "bias": bias, "temperature": temperature, "threshold": threshold,
            "probs": probs, "pred": decide(probs, threshold), "y": y["test"]}


def evaluate(result: dict, test: list[dict]) -> dict:
    y, pred, probs = result["y"], result["pred"], result["probs"]
    precision, recall, f1, support = precision_recall_fscore_support(
        y, pred, labels=range(len(D.LABELS)), zero_division=0)

    def subset(mask):
        mask = np.array(mask)
        return {"n": int(mask.sum()), "accuracy": round(float((pred[mask] == y[mask]).mean()), 3),
                "macro_f1": round(macro_f1(y[mask], pred[mask]), 3)}

    answered = probs.max(axis=1) >= result["threshold"]
    return {
        "macro_f1": round(macro_f1(y, pred), 4),
        "accuracy": round(float((pred == y).mean()), 4),
        "macro_f1_without_abstention": round(macro_f1(y, probs.argmax(axis=1)), 4),
        "per_class": {l: {"precision": round(float(p), 3), "recall": round(float(r), 3), "f1": round(float(f), 3),
                          "support": int(s)}
                      for l, p, r, f, s in zip(D.LABELS, precision, recall, f1, support)},
        "per_language": {lang: subset([r["language"] == lang for r in test]) for lang in D.LANGUAGES},
        "negation": {k: v for k, v in subset([r["negation"] for r in test]).items() if k != "macro_f1"},
        "uncertainty": {k: v for k, v in subset([r["uncertain"] for r in test]).items() if k != "macro_f1"},
        "abstention": {"threshold": result["threshold"], "coverage": round(float(answered.mean()), 3),
                       "accuracy_when_confident": round(float((probs.argmax(axis=1)[answered] == y[answered]).mean()), 3)},
        "calibration": calibration(probs, y),
    }


def b64(array: np.ndarray) -> str:
    return base64.b64encode(array.astype("<f4").tobytes(order="C")).decode("ascii")


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def main() -> None:
    rows = D.build()
    data_path = ROOT / "data" / "incident_text_synthetic.jsonl"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_bytes(D.jsonl(rows))
    parts = D.split(rows, seed=0)  # fixed before any result was seen; the shipped model is this one
    assert not {r["group"] for r in parts["train"]} & {r["group"] for r in parts["test"] + parts["val"]}
    result = fit(parts)
    metrics = evaluate(result, parts["test"])
    repeats = []
    for seed in range(10):
        p = D.split(rows, seed=seed)
        r = fit(p)
        repeats.append(macro_f1(r["y"], r["pred"]))

    artifact = {"format": linear_ref.FORMAT, "labels": D.LABELS, "ngram_min": 3, "ngram_max": 5,
                "buckets": BUCKETS, "abstain_below": result["threshold"],
                "bias_b64": b64(result["bias"]), "weights_b64": b64(result["weights"])}
    registry = ROOT / "registry"
    model_path = registry / f"incident-text-{VERSION}.json"
    registry.mkdir(exist_ok=True)
    model_path.write_bytes((json.dumps(artifact, separators=(",", ":")) + "\n").encode("utf-8"))

    reference = linear_ref.load(json.loads(model_path.read_bytes()))
    parity = []
    for text in PARITY_TEXTS:
        label, probs = linear_ref.predict(reference, text)
        parity.append({"text": text, "label": label, "probs": [round(p, 8) for p in probs]})
    write_json(registry / "parity.json", parity)

    # exported weights through the pure-Python path must reproduce the evaluated predictions
    mismatches = sum(linear_ref.predict(reference, r["text"])[0] != D.LABELS[p]
                     for r, p in zip(parts["test"], result["pred"]))
    report = {
        "warning": "SYNTHETIC templated data. Validates the pipeline, not real-world accuracy.",
        "dataset_fingerprint": D.fingerprint(rows),
        "rows": {k: len(v) for k, v in parts.items()},
        "template_groups": {k: len({r["group"] for r in v}) for k, v in parts.items()},
        "model": {"C": C, "temperature": round(result["temperature"], 4), "artifact_bytes": model_path.stat().st_size},
        "test_split_seed_0": metrics,
        "macro_f1_over_10_group_splits": {"mean": round(float(np.mean(repeats)), 4),
                                          "std": round(float(np.std(repeats)), 4),
                                          "min": round(min(repeats), 4), "max": round(max(repeats), 4)},
        "reference_vs_training_label_mismatches_on_test": mismatches,
        "fasttext": "NOT RUN: pip install fasttext failed to build (Microsoft Visual C++ 14.0 or greater is "
                    "required); pip found no binary distribution of fasttext-wheel for Python 3.14",
        "bert": "NOT TRAINED",
    }
    write_json(ROOT / "reports" / "incident_text_metrics.json", report)
    print(json.dumps(report, indent=1))
    print("parity", [(p["text"], p["label"]) for p in parity])


if __name__ == "__main__":
    main()
