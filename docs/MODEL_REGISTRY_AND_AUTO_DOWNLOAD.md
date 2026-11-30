# Model registry and on-device delivery

Files in `ml/registry/` (stored with `-text` so line endings never change):

- `manifest.json`: schema 1, key id `model-demo-01`, one entry per model (relative `url`, SHA-256,
  bytes, format, `min_app_version_code` 3, dataset fingerprint, release time).
- `manifest.sig`: base64 Ed25519 signature over the exact bytes of `manifest.json` (a trailing
  newline follows the base64; trim before decoding).
- `trust.json`: public key. The app should pin it, not trust a freshly downloaded copy.
- `incident-text-0.1.0.json`: `kavach-linear-v1`, 699,351 bytes.
- `parity.json`: 13 examples from the pure-Python reference `ml/linear_ref.py`.

## Client order

Fetch manifest and signature, verify against the pinned key, download the artifact, check size and
SHA-256, run parity, then activate. Keep the previous model on any failure.

## Inference (kavach-linear-v1)

NFC, lowercase, split on Unicode whitespace (Python `str.split`), join with single spaces (which also
trims), add one space at each end. Count code-point n-grams for n = 3..5, bucket = FNV-1a 32 of the
UTF-8 bytes mod 16384, L2-normalise the counts, softmax(bias + W x). Arrays are little-endian float32,
weights row-major by label. If the top probability is below `abstain_below`, output `UNKNOWN`.
A text with no n-grams has x = 0.

## Releasing

`python ml/train_text.py` then `python ml/build_manifest.py`. The private key is at
`~/.kavach-keys/model-demo-01.key`, outside git. Without it the manifest cannot be re-signed.
It is a demo key, unprotected on one machine, with no rotation or revocation. There is also no
downgrade protection in the manifest.
