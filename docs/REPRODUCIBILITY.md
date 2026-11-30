# Reproducibility

Run on Windows 11 with Python 3.14.

```
python -m venv venv && venv/Scripts/python -m pip install -r server/requirements.txt -r ml/requirements.txt
set OMP_NUM_THREADS=1
venv/Scripts/python ml/train_text.py        # dataset, artifact, parity, text metrics
venv/Scripts/python ml/build_manifest.py    # needs the private key
venv/Scripts/python ml/ranker.py            # ranker metrics (several minutes)
venv/Scripts/python -m pytest -q
```

`OMP_NUM_THREADS=1` avoids severe thread contention in the logistic regression fits.
Seeds and dataset fingerprints are in `ml/reports/`. Bit-identical weights on another machine or
library version are not guaranteed. The weather snapshot and government files are point-in-time
downloads; refetching gives different bytes.
