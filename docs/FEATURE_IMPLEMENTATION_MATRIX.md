# Feature implementation matrix
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

| ID | Feature | Status | Note |
|---|---|---|---|
| F01 | Crossing disruption risk | PLANNED | no real labels |
| F02 | Inspection priority model | PASS as experiment | LightGBM beats the current ranking on synthetic data; not used by the server |
| F03 | Rainfall intelligence | PASS (hub only) | `/v1/weather`, replayed snapshot; not shown in the app |
| F04 | River forecasting | PLANNED | raw file downloaded locally, unused |
| F05 | Village isolation analysis | existing | directed graph, not an ML estimate |
| F06 | Susceptibility heatmap | PLANNED | |
| F07 | Incident classification | PASS (synthetic only) | on-device; weak on negation |
| F08 | Telugu/English understanding | PARTIAL | templated Telugu, not reviewed by a native speaker |
| F09-F12 | Triage, allocation, anomalies, ETA | PLANNED | |
| F13-F15 | Satellite, timeline, link prediction | PLANNED | |
| F16 | Explainability | PARTIAL | see the ML report |
| F17 | Historical replay | existing, PARTIAL | archived warning fixture; weather snapshot replay |
| F18 | Offline inference | PASS | verified on one phone |
| Automatic signed model download | PASS | acceptance cases below are partly run |
| Telangana/AP routing database | PARTIAL (desktop only) | warning policy routes every tested city pair; strict mostly hits the search limit; not signed, not in the APK, Android planner not updated |
| South India map | NOT RUN | |
| Multi-organisation SaaS and tenant isolation | PLANNED | single hub |
| BERT-Tiny, fastText | NOT RUN | fastText would not build; BERT not justified without data |
