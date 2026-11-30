import base64
import hashlib
import json
import sys
from pathlib import Path

from nacl.signing import VerifyKey

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "ml" / "registry"
sys.path.insert(0, str(ROOT / "ml"))
import linear_ref  # noqa: E402
import text_data  # noqa: E402


def read(name):
    return json.loads((REGISTRY / name).read_bytes())


def test_manifest_signature_hash_and_size():
    manifest, trust = (REGISTRY / "manifest.json").read_bytes(), read("trust.json")
    signature = base64.b64decode((REGISTRY / "manifest.sig").read_bytes())
    VerifyKey(bytes.fromhex(trust["public_key_hex"])).verify(manifest, signature)
    assert trust["key_id"] == json.loads(manifest)["key_id"] == "model-demo-01"
    assert b"\r" not in manifest
    for model in json.loads(manifest)["models"]:
        data = (REGISTRY / model["url"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == model["sha256"]
        assert len(data) == model["bytes"]


def test_reference_inference_reproduces_parity():
    model = linear_ref.load(read(read("manifest.json")["models"][0]["url"]))
    assert len(model["weights"]) == len(model["labels"]) * 16384
    for row in read("parity.json"):
        label, probs = linear_ref.predict(model, row["text"])
        assert label == row["label"]
        assert max(abs(a - b) for a, b in zip(probs, row["probs"])) < 1e-6


def test_hash_and_normalisation_definition():
    assert linear_ref.fnv1a32(b"") == 0x811C9DC5
    assert linear_ref.fnv1a32(b"a") == 0xE40C292C
    assert linear_ref.normalise("  The \n ROAD ") == " the road "


def test_splits_hold_out_whole_template_groups():
    rows = text_data.build()
    parts = text_data.split(rows, seed=0)
    groups = [{r["group"] for r in parts[k]} for k in ("train", "val", "test")]
    assert not (groups[0] & groups[1] or groups[0] & groups[2] or groups[1] & groups[2])
    assert all(r["source_class"] == "SYNTHETIC" for r in rows)
    report = json.loads((ROOT / "ml" / "reports" / "incident_text_metrics.json").read_text(encoding="utf-8"))
    assert report["dataset_fingerprint"] == text_data.fingerprint(rows)
