# Model card: LightGBM inspection ranker (experiment, not deployed)

**Trained and tested on SYNTHETIC scenarios only. Not used by the server or the app.**

- File: `ml/artifacts/inspection_ranker_lgbm.txt` (45,445 bytes), 24 trees, LambdaRank.
- Data: scenarios over graph `g-70b5344dbac5`, fingerprint
  `sha256:d24265150b745b367514f82ab2101330ad10e6ea78a476456cba6b485856e171`, seed 20260.
- Test: NDCG@10 0.735 against 0.591 for the deterministic ranking; see the evaluation report.
- Limits: one graph, invented hazard and report model, mostly relies on structure
  (`structural_single` dominates the gain). No field evidence of any kind.
- Never use it to decide that a crossing is safe or that it need not be inspected.
