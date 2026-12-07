# IPO Research Model Training Dataset v5

This version moves from an IPO-name/fact scaffold to a model-ready architecture.

## Layers
1. `master_ipo_2024_2025_2026.csv` — universe and IPO metadata.
2. `primary_facts_long_2024_2025_2026.csv` — evidence-backed extraction target.
3. `model_features_and_scores.csv` — deterministic features and score slots.
4. `outcome_layer_post_listing.csv` — post-listing outcomes kept completely separate.
5. `scoring_config.yaml` — versioned scoring rules.
6. `dataset_audit.csv` — universe/count quality checks.

## Important correction
NSE reports 103 CY2025 Mainboard IPOs, not 104. The existing 2025 row set contains 104 names, so v5 flags that year for reconciliation rather than silently deleting a company.

## 2026
Only companies already listed by 2026-09-18 are included in the 2026 training universe. Upcoming issues are not training examples until they list. The 2026 listed-to-date count is 17.

## Leakage control
Post-listing return, future prices, later financial statements and later announcements are prohibited from historical model features. They live in the outcome layer.

## Data integrity
NULL means missing/not yet extracted. NULL must never be treated as zero.
