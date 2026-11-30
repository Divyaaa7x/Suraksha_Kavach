# Model card: incident-text 0.1.0

**Not validated on real messages. SYNTHETIC training data only.**

- Type: multinomial logistic regression on hashed character 3-5 grams (`kavach-linear-v1`), 699,351 bytes.
- Labels: MEDICAL_ACCESS, ROAD_ACCESS_CLAIM, STRANDED, RAIN_EVENT, RISING_WATER_REPORT,
  SHELTER_REQUEST, OTHER, UNKNOWN. Languages: English, Telugu, transliterated Telugu, mixed.
- Data: 256 hand-written templates (not reviewed by a native Telugu speaker), 2,132 rows,
  fingerprint `sha256:31832ef7f6f7f2d0be8dd4eaf21d7df7b6f054331be7b77aff7602183e43b174`.
- Intended use: suggest a category a person confirms. Never to drop, deprioritise or auto-act on a
  message, and never to change crossing status.

## Results on held-out template groups (544 rows, 64 groups)

Macro-F1 0.695, accuracy 0.717. Over 10 different group splits: macro-F1 0.649 +/- 0.067
(0.560 to 0.740).

## Known failures

- Negation is poor: accuracy 0.589 on 95 negation rows. "nobody is stranded here, all fine" is
  predicted STRANDED (it is in `parity.json`).
- Recall: OTHER 0.35, STRANDED 0.41.
- Abstention barely works: the validation rule picked `abstain_below` 0.2, so 99.4% of test rows get
  an answer. At confidence 0.2-0.3, accuracy was about 0.20. A client that wants caution should show
  low-confidence results as unsure.
- Score 1.0 on 32 uncertainty rows reflects similar hedge wording across templates.
- Real messages (spelling, dialect, long text, other topics) are untested.
