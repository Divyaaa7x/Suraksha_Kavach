"""Pure-Python reference for the kavach-linear-v1 on-device text model. No third-party imports.

The Android implementation must reproduce this file; ml/registry/parity.json is its output.
Whitespace means Python str.split() whitespace; leading/trailing whitespace is removed before
the single space is added at each end.
"""
from __future__ import annotations

import base64
import math
import struct
import unicodedata

FORMAT = "kavach-linear-v1"


def normalise(text: str) -> str:
    return " " + " ".join(unicodedata.normalize("NFC", text).lower().split()) + " "


def fnv1a32(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def features(text: str, ngram_min: int = 3, ngram_max: int = 5, buckets: int = 16384) -> dict[int, float]:
    text = normalise(text)
    counts: dict[int, int] = {}
    for n in range(ngram_min, ngram_max + 1):
        for i in range(len(text) - n + 1):
            bucket = fnv1a32(text[i:i + n].encode("utf-8")) % buckets
            counts[bucket] = counts.get(bucket, 0) + 1
    norm = math.sqrt(sum(c * c for c in counts.values())) or 1.0
    return {bucket: c / norm for bucket, c in counts.items()}


def load(artifact: dict) -> dict:
    if artifact["format"] != FORMAT:
        raise ValueError("unsupported model format")
    labels, buckets = artifact["labels"], artifact["buckets"]
    bias_raw, weight_raw = base64.b64decode(artifact["bias_b64"]), base64.b64decode(artifact["weights_b64"])
    if len(bias_raw) != 4 * len(labels) or len(weight_raw) != 4 * len(labels) * buckets:
        raise ValueError("model arrays have the wrong size")
    return {**artifact, "bias": struct.unpack(f"<{len(labels)}f", bias_raw),
            "weights": struct.unpack(f"<{len(labels) * buckets}f", weight_raw)}


def predict(model: dict, text: str) -> tuple[str, list[float]]:
    x = features(text, model["ngram_min"], model["ngram_max"], model["buckets"])
    buckets, weights = model["buckets"], model["weights"]
    scores = [model["bias"][k] + sum(weights[k * buckets + j] * v for j, v in x.items())
              for k in range(len(model["labels"]))]
    top = max(scores)
    exps = [math.exp(s - top) for s in scores]
    probs = [e / sum(exps) for e in exps]
    best = max(range(len(probs)), key=probs.__getitem__)
    label = "UNKNOWN" if probs[best] < model["abstain_below"] else model["labels"][best]
    return label, probs
