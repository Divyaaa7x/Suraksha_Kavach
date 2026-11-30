# API test report

Windows 11, Python 3.14.3.

| Check | Result |
|---|---|
| Before the fix, clean venv with `server/requirements.txt` only: `python -m pytest -q` | FAIL: 129 passed, 2 failed (`shapely` missing) |
| New regression tests against unfixed code | FAIL as expected: 13 of 13 |
| After the fix, same venv: `python -m pytest -p no:cacheprovider -q` | PASS: 148 passed, 1 deprecation warning |
| `PYTHONPATH=server python -m pytest -p no:cacheprovider -q tests/e2e/dashboard_browser.py` (system Python, Chromium) | PASS: 7 passed. An earlier run had 1 failure (6 passed): the mobile viewport test still showed "connecting"; it passed alone and in the full rerun. |
| `node --check` on the dashboard inline script | PASS |
| `pip-audit -r` for both requirements files | PASS |
| GitHub CI (Ubuntu, Python 3.12) | NOT RUN: nothing was pushed |
| Android build, tests and device sync against this hub | NOT RUN: retry handling was checked by reading `LanSync.kt` only |
| Load, TLS and penetration testing | NOT RUN |
