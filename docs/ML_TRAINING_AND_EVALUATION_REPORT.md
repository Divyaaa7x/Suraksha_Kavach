# ML training and evaluation report

All data is SYNTHETIC. These results show that the pipeline works, not real-world accuracy.

## 1. Incident text classifier

Split by template group, per label and language: 160 train, 32 validation, 64 test groups
(1,337 / 251 / 544 rows). Temperature (0.541) and abstention threshold were chosen on validation.
C=10 was fixed, not tuned. The shipped artifact is the seed-0 model. The pure-Python reference on the
exported weights gave the same label as the training pipeline on all 544 test rows.

| Language | Rows | Accuracy | Macro-F1 |
|---|---|---|---|
| English | 146 | 0.651 | 0.543 |
| Telugu | 136 | 0.765 | 0.744 |
| Transliterated | 127 | 0.661 | 0.586 |
| Mixed | 135 | 0.793 | 0.779 |

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| MEDICAL_ACCESS | 0.707 | 0.879 | 0.784 | 66 |
| ROAD_ACCESS_CLAIM | 0.820 | 0.961 | 0.885 | 76 |
| STRANDED | 0.966 | 0.406 | 0.571 | 69 |
| RAIN_EVENT | 0.772 | 0.638 | 0.698 | 69 |
| RISING_WATER_REPORT | 0.695 | 0.943 | 0.800 | 70 |
| SHELTER_REQUEST | 0.600 | 0.750 | 0.667 | 64 |
| OTHER | 0.710 | 0.349 | 0.468 | 63 |
| UNKNOWN | 0.630 | 0.761 | 0.689 | 67 |

Overall: macro-F1 0.695, accuracy 0.717; 10 group splits 0.649 +/- 0.067. Negation accuracy 0.589
(95 rows), uncertainty 1.0 (32 rows). Calibration: ECE 0.062, Brier 0.381. Full detail including the
reliability table: `ml/reports/incident_text_metrics.json`.

**fastText: not compared.** `pip install fasttext` failed to build (Microsoft Visual C++ 14.0
required) and no `fasttext-wheel` binary exists for Python 3.14.

**BERT: not trained.** There is no reviewed real data, so a larger model could only be scored on our
own templates; it also would not fit the `kavach-linear-v1` delivery contract or a small offline
download. No size or speed measurement was made.

## 2. Inspection ranker (`ml/ranker.py`, server-side experiment)

Hidden closures are drawn per scenario over the 96 crossings of the signed OSM graph. A family fixes
a storm footprint and a hidden vulnerability per crossing; 500 families x 4 scenarios, split by family
(300/100/100). The label is the number of settlements (capped at 2) that regain facility access if
that closed crossing alone is reopened. Features are observable only: structure, distances, a noisy
coarse rainfall estimate and a noisy citizen report. 240 test scenarios had a rankable target.
Fingerprint `sha256:d24265150b745b367514f82ab2101330ad10e6ea78a476456cba6b485856e171`.

| Ranker | NDCG@5 | NDCG@10 | Inspections to first | To find all | Missed share @10 | None found @10 |
|---|---|---|---|---|---|---|
| Random | 0.039 | 0.059 | 33.8 | 53.7 | 0.887 | 0.794 |
| Nearest-first | 0.030 | 0.042 | 42.6 | 56.0 | 0.909 | 0.846 |
| Deterministic structural (shipped) | 0.592 | 0.591 | 7.1 | 25.2 | 0.206 | 0.083 |
| Logistic regression | 0.628 | 0.645 | 3.6 | 14.5 | 0.169 | 0.054 |
| LightGBM | 0.680 | 0.735 | 1.9 | 4.5 | 0.022 | 0.000 |
| LightGBM without rain/reports | 0.626 | 0.685 | 2.3 | 4.3 | 0.013 | 0.000 |

Inspection counts and misses are means over scenarios. Paired NDCG@10 differences (95% bootstrap over
families): LightGBM minus structural 0.145 (0.107 to 0.182); minus logistic 0.091 (0.060 to 0.121);
minus its no-signal variant 0.050 (0.018 to 0.083).

**Reading this honestly.** LightGBM beats the baseline on this synthetic test, but:

- Only 15 of 96 crossings can ever be a target and only 4 have non-zero single-closure criticality.
  The baseline orders the other 92 by ID. Much of the gain is the model learning which places on this
  one graph can matter; the no-signal variant does almost as well. Geography is not held out.
- The rain and report signals come from our own generator.
- 51 scenarios with access loss have no single crossing whose reopening helps (for example two closed
  in series or in parallel); they are not scored. Scenarios without loss are not scored either, so
  false-alarm workload is not measured.
- 8 settlements are already without facility access in the graph with every crossing open.

**Decision:** the deterministic structural ranking stays in the product. The LightGBM file is not
loaded by the server. A cheaper next step is to improve the baseline's tie-break and compare again.
