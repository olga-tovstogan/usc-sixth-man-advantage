# Validation evidence (2025-26)

Every number here is produced by the pipeline from the supplied data and can be regenerated:

```
python -m src.pipeline --season 2025-2026
python -m src.reliability --season 2025-2026
```

## 1. Data integrity

- 1,322 supplied games; **1,319 accepted**, 3 quarantined with recorded reasons (clock_reversal: 1, invalid_lineup_snapshot: 2, score_during_invalid_lineup: 1, substitution_snapshot_disagreement: 1, substitution_exit_not_on_court: 2).
- Every accepted game conserves points and seconds: reconstructed lineup segments add up exactly to the final score and to 48 minutes plus overtime.
- Substitutions are checked per batch (consecutive substitution rows), because the source often stamps a batch's final lineup on every row of it.

## 2. Win probability (leverage weights)

Trained on 2015-16 to 2024-25 and tested on 2025-26: Brier 0.163 vs 0.247 for a constant guess; calibrated within about 1-2 points in every decile. Details in `docs/win_probability.md`.

## 3. Does a reserve's lift repeat? (split-season reliability)

Each reserve's matched games are split in two, and lift is recomputed on each half using the same benchmarks. Reserves with at least 60 matched minutes in both halves.

| Split | Measure | Reserves | Pearson r | Spearman rho | Full-season reliability (Spearman-Brown) | Same sign in both halves |
|---|---|---|---|---|---|---|
| alternating | lift | 380 | 0.29 | 0.25 | 0.45 | 57% |
| alternating | leverage_lift | 380 | 0.26 | 0.24 | 0.41 | 58% |
| chronological | lift | 372 | 0.27 | 0.24 | 0.43 | 56% |
| chronological | leverage_lift | 372 | 0.29 | 0.24 | 0.45 | 57% |

**Reading:** the signal is real but noisy. Half-season lift correlates about 0.27 with the other half, so a full season has reliability of about 0.4. This is typical of on/off-court measures in basketball, and it is why the metric shrinks small samples and reports intervals instead of a bare ranking.

## 4. Choosing the shrinkage prior from data

Early-season (first half of each reserve's matched games) lift with prior lambda predicts later-season unshrunk lift. Error is weighted by later-half minutes; 431 reserves with at least 30 matched minutes in each half.

| Prior (minutes) | Weighted squared error |
|---|---|
| 0 | 9.89 |
| 30 | 8.45 |
| 60 | 7.78 |
| 120 | 7.11 |
| 240 | 6.61 |
| 480 | 6.38 |
| 960 | 6.39 |
| 1920 | 6.52 |

Predicting zero for everyone gives about 6.89. Lambda = 480 minutes gives the lowest error, so it is the default. The original 60-minute prior under-shrank (error 7.78, worse than predicting zero). With lambda = 480, a reserve needs roughly a full season of bench minutes before his displayed lift reaches half of his raw lift.

## Limits

Observational: coach selection, teammates and opponents are not randomized, and a split-season check measures repeatability, not causation. Reliability is measured on one season.
