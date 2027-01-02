# Forecast ledger

Append-only record of the overall capability forecasts and test-result forecasts made by
[AI Benchmark Aggregator & Forecaster](https://github.com/tapiotorsti/ai-benchmark-forecaster)
([dashboard](https://app.capabilityforecast.com/)). Every such
forecast that the project's `forecast`, `forecast-results` and `update` commands save is added
here, whether or not it later turns out to be right.

- `forecasts/*.json`: one file per forecast. `prediction_p10_p50_p90` is the interval for a single
  new frontier model, `trend_p10_p50_p90` the interval for the trend line. `monthly` gives the
  same by month (not stored before 2026-11-19).
- `results/*.json`: one file per run of the test-result forecasts (from 2026-12-22). For models in
  the IRT fit that were released in the past 12 months and have a θ standard error of at most 1,
  `forecasts` gives `[P10, P50, P90]` for the tests on which Epoch AI's data package of `data_date`
  had no result for the model yet (`data_date` is missing from the first file, where it was
  2026-12-22). Scores are on a 0-1 scale (share of the test's maximum), and the target coverage of
  the interval is 80%. A forecast is resolved by the first result that appears in the data package;
  tests that are never run stay unresolved. `validation` is the result on earlier data packages.
  These forecasts have their own method version (`R1b`). `baselines` (missing from the first files)
  gives the simple comparison values known at the time: the mean score on each test and the score
  of the same provider's previous model.
- `experiments/*.json`: separate experiments, not the project's forecasts. `investment_2027.json`
  asks whether the capital expenditure of five companies predicts the θ of record-setting models
  better than time does. It gives the predicted θ of a new record-setting model for each day until
  the end of 2027 from three straight-line fits: `time` (all record-setting models since 2023),
  `recent_time` (the last two years only) and `investment` (log of accumulated investment 12 months
  earlier). They have no intervals. Investment is capital expenditure accumulated since 2012 with
  20% yearly depreciation; quarters not yet reported are extrapolated, and the figures include
  spending that has nothing to do with AI. The rules, written down before the forecasts were
  computed, are item A53 of the
  [project plan](https://github.com/tapiotorsti/ai-benchmark-forecaster/blob/1c3eda0/TOTEUTUSSUUNNITELMA.md)
  (in Finnish), and `rules_commit` is the version of the rules, code and settings. The experiment
  covers record-setting models released after `as_of` and by 2027-12-31. It will be resolved with
  the first converged overall model fit on or after 2028-03-31; if the anchors or the model have
  changed by then, those of `rules_commit` are fitted to the data of that time. `investment` counts
  as better only if its mean absolute error is at least 15% smaller than that of both time fits, a
  bootstrap condition holds and there are at least 5 models. Otherwise the result is "not shown to
  be better". Neither outcome shows what causes progress.
- `index.csv`: one row per file with its SHA-256.
- θ is a relative capability scale: GPT-4 (June 2023) = 0, GPT-5 = 3.5. `frontier` lists the
  record-setting models and their θ as estimated when the forecast was made. Their release dates are
  those in the project's database when the forecast was recorded.
- `method_version` 0 means the forecast was made before method versioning (2026-11-24).

## What this proves and what it does not

- Forecast files and existing rows of `index.csv` are never changed or removed; only this README may
  be updated. The project's tool does not force-push, and it stops if a published forecast has been
  changed.
- The commit history shows when each forecast was recorded, but commit dates and `recorded_at_utc`
  come from the project's own computer, and the push can be later. They are not independent proof of
  the publication time. A clone, fork or web archive copy made by someone else at the time is.
- Rows with `retroactive = true` were recorded more than a day after the forecast was computed, or
  the forecast was computed for a date more than one day in the past. They come from the project's
  own database, and this ledger does not prove that they were made in advance. The ledger was
  started on 2026-12-22, so this applies to the forecasts made before that day.
- Rerunning a forecast on the same day with the same model fit replaces the earlier one in the
  project's database, and only the latest test-result forecasts are kept there. Versions replaced
  before the ledger was started are therefore missing. If recording fails, a version can also be
  missing later.
- Cost forecasts are not included. Those made before 2026-12-30 used price sources that may not
  be republished.

## Checking a file

`sha256sum <file>` (`<file>` as in `index.csv`) must match the row in `index.csv`.

## Source

Benchmark data: [Epoch AI](https://epoch.ai/data), licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: scores were normalised, and the
θ values and forecasts were computed from them. The investment experiment also uses capital
expenditure from company filings, source: SEC (data.sec.gov).

[Source: Mercor, APEX-Agents](https://www.mercor.com/apex/apex-agents-leaderboard/)
