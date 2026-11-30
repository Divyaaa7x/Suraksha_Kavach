"""(Re)create ml/registry/{manifest.json,manifest.sig,trust.json} with the Ed25519 demo model key.

The private key (32-byte seed, hex) lives outside git and is never printed. It is created only
when no trust.json exists yet; a missing or different key for an existing trust.json is an error,
because the app pins that public key.
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from nacl.signing import SigningKey

ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / "registry"
KEY_ID = "model-demo-01"
KEY_PATH = Path.home() / ".kavach-keys" / f"{KEY_ID}.key"
MODEL_ID, VERSION = "incident-text", "0.1.0"
LICENCE = "Project-generated SYNTHETIC training data; research prototype use only"


def signing_key() -> SigningKey:
    if not KEY_PATH.exists():
        if (REGISTRY / "trust.json").exists():
            raise SystemExit(f"private key not found at {KEY_PATH}; refusing to rotate the pinned key")
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        with KEY_PATH.open("x", encoding="ascii") as handle:
            handle.write(SigningKey.generate().encode().hex())
        KEY_PATH.chmod(0o600)
    return SigningKey(bytes.fromhex(KEY_PATH.read_text(encoding="ascii").strip()))


def write(path: Path, value: dict) -> bytes:
    data = (json.dumps(value, indent=2) + "\n").encode("utf-8")
    path.write_bytes(data)
    return data


def main() -> None:
    key = signing_key()
    public = key.verify_key.encode().hex()
    trust_path = REGISTRY / "trust.json"
    if trust_path.exists() and json.loads(trust_path.read_text())["public_key_hex"] != public:
        raise SystemExit("private key does not match trust.json")
    name = f"{MODEL_ID}-{VERSION}.json"
    artifact = (REGISTRY / name).read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    released = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest_path = REGISTRY / "manifest.json"
    if manifest_path.exists():  # unchanged artifact keeps its release time
        for old in json.loads(manifest_path.read_bytes())["models"]:
            if old["sha256"] == digest:
                released = old["released_at"]
    report = json.loads((ROOT / "reports" / "incident_text_metrics.json").read_text(encoding="utf-8"))
    data = write(manifest_path, {"schema": 1, "key_id": KEY_ID, "models": [{
        "model_id": MODEL_ID, "version": VERSION, "url": name, "sha256": digest, "bytes": len(artifact),
        "format": "kavach-linear-v1", "required": True, "min_app_version_code": 3,
        "feature_schema_version": 1, "licence": LICENCE,
        "dataset_fingerprint": report["dataset_fingerprint"], "released_at": released}]})
    (REGISTRY / "manifest.sig").write_bytes(base64.b64encode(key.sign(data).signature) + b"\n")
    write(trust_path, {"key_id": KEY_ID, "public_key_hex": public})
    print("signed", name, len(artifact), digest)


if __name__ == "__main__":
    main()
