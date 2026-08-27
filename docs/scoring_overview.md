# Scoring Overview

Private evaluation uses held-out bridge GNSS workloads. The public smoke evaluator is intentionally lightweight and should not be treated as a proxy for final score.

Evaluation considers:

- output format and deterministic stability as basic gates;
- timestamp alignment and half-hour resampling quality as auxiliary checks;
- duplicate, missing, and outlier handling as auxiliary checks;
- state-estimate smoothness and daily-pattern preservation as auxiliary checks;
- forecast error, shape, peak timing, and bias on held-out workloads as the main score source;
- generalization stability across workload conditions;
- avoidance of hidden, private, scorer, or test-path reads.

The final score is 100 points. Forecasting dominates the score: 70 points are for point accuracy, 15 points are for forecast shape, peak timing, and bias, 7 points are for reconstruction, 4 points are for state estimates, 2 points are for workload coverage, and 2 points are for deterministic stability. Format correctness is necessary, but it is not enough for a high score.

Forecast point accuracy is calibrated against private weak, strong, and elite reference anchors derived from real project baselines. The exact hidden MAE thresholds are not public, but the score bands are:

- Very weak but finite forecasts receive a tiny monotonic tail signal instead of being collapsed to a hard zero.
- Weak-but-improving forecasts receive low continuous credit before they beat the weak baseline, roughly in the 2-10 point range for the point-accuracy component.
- Forecasts that improve from the weak baseline toward a strong reference move through the main 10-50 point range.
- Forecasts that improve beyond the strong reference toward an elite reference move through the 50-70 point range.

Shape and bias credit starts only after numeric forecast accuracy is already better than the weak baseline, so a smooth but numerically wrong curve cannot earn shape-only forecast credit. Merely producing valid files or running a simple persistence-style pipeline is therefore expected to stay in a low score range; high scores require substantial hidden-workload forecast improvement.

The public package does not disclose private workload rules or full scorer details. This is deliberate: the task rewards robust engineering behavior rather than tuning to a visible scoring script.
