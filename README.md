# Forecast ledger

Append-only record of the overall capability forecasts and test-result forecasts made by
[AI Benchmark Aggregator & Forecaster](https://github.com/tapiotorsti/ai-benchmark-forecaster)
([dashboard](https://ai-capability-forecast.streamlit.app/)). Every such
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
- Cost forecasts are not included, because they use price sources that may not be republished.

## Checking a file

`sha256sum <file>` (`<file>` as in `index.csv`) must match the row in `index.csv`.

## Source

Benchmark data: [Epoch AI](https://epoch.ai/data), licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: scores were normalised, and the
θ values and forecasts were computed from them.
