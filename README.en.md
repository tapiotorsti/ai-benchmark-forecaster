# AI Benchmark Aggregator & Forecaster

[Suomeksi](README.md) · **English**

Collects benchmark results and API prices for AI models into a single DuckDB database, places all models on a common capability scale (θ, continuous 2PL item response theory), and forecasts how the capability frontier and API prices will develop.

**Website:** [front page and model search](https://www.capabilityforecast.com/) · [app](https://app.capabilityforecast.com/?lang=English)

**What it does**

- **Common scale across benchmarks.** Benchmarks differ in difficulty, and no model has been run on every test, so raw percentages are not comparable. A continuous 2PL-IRT model estimates benchmark difficulty, discrimination and model capability jointly, with standard errors. The scale is anchored at GPT-4 (June 2023) = 0 and GPT-5 = 3.5.
- **Capability forecast.** Fits a trend to the Pareto frontier (models that beat everything released before them), bootstraps it with θ uncertainty, and reports trend and prediction intervals 6–24 months ahead. Backtested against what actually happened.
- **Cost forecast.** For a chosen capability level, tracks the cheapest qualifying model over time, estimates the price halving time, and detects when a level has reached the market price floor.
- **Dashboard and automation.** A Streamlit dashboard (overview, models, benchmarks, costs, a weight simulator, data quality), plus a one-command weekly update with alerts.

> **Language note:** the code and identifiers are in English, and so are the methodology and the data-source guide. Docstrings, the generated reports, the technical specification and the implementation plan are in Finnish.

## Documentation

- Methodology and limitations: [docs/metodologia.en.md](docs/metodologia.en.md). **Read the limitations section before interpreting forecasts.**
- Adding a data source: [docs/uusi_datalahde.en.md](docs/uusi_datalahde.en.md)
- Technical specification (Finnish): [ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md](ai_benchmark_aggregator_forecaster_tekninen_m_rittely.md)
- Implementation plan and design decisions, numbered gaps A1, A2, … (Finnish): [TOTEUTUSSUUNNITELMA.md](TOTEUTUSSUUNNITELMA.md)

## Quick start

```powershell
forecaster update        # fetch data, fit IRT, compute forecasts and the backtest (about 2–5 min)
forecaster dashboard     # open the dashboard (http://127.0.0.1:8501)
```

## Installation

Requires Python 3.11+ (developed on 3.12, Windows).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,ui]"
python scripts\fix_editable_pth.py   # only if the project path contains non-ASCII characters (Python < 3.13)
```

On Linux/macOS, create the virtual environment with `python3 -m venv .venv` and activate it with `source .venv/bin/activate`. The CI runs on Ubuntu.

## Usage

```powershell
forecaster --help
forecaster check-config     # validate config/*.yaml
pytest                      # tests (fast)
pytest -m slow              # Monte Carlo validations (~30 s)
```

| Command | What it does |
|---|---|
| `check-config` | Validates the YAML configuration in `config/`. |
| `init-db` | Creates `data/benchmark.duckdb` and syncs the benchmark definitions. |
| `ingest` | Imports data. `ingest all` = Epoch AI + the own price collection (`vendor`). Local files: `ingest epoch_ai --from <folder>`, `ingest internal --from <csv>`. |
| `fit` | Fits the IRT model: pruning → fit → outlier detection → refit. `--report` writes `docs/irt_diagnostiikka.md` (`--stability none\|key\|all`). `--domain <domain>` fits one domain on the overall scale. Also `--min-obs`, `--no-outliers`, `--no-anchors`. |
| `forecast` | Frontier trend, cost halving times at capability levels set in `config/forecast.yaml`, backtests, and how earlier forecasts turned out. Writes `docs/ennusteet.md` (local only, not in the repo). Settings: `config/forecast.yaml`. |
| `validate` | Validates the θ scale by predicting results the fit did not see: held-out results (cross-validation, with a 1PL-type model and the benchmark mean as baselines) and cold start for a new benchmark (one benchmark left out at a time, parameters from a few results). Writes `docs/validointi.md`. Options: `--folds`, `--n-cal`, `--no-cold-start`. Takes about 2 min, about 20 s without the cold start. |
| `forecast-results` | Forecasts the tests on which a model has no result yet (models in the IRT fit released in the past 12 months with a θ SE of at most 1) and validates the forecasts: they are computed from old snapshots and compared with the results that appeared later. Saves to the database (Models page) and to the forecast ledger. `--report` writes `docs/validointi_testitulokset.md`. Uses snapshots that are already downloaded (see `backtest-vintage`). Takes about 5 min. |
| `backtest-vintage` | Point-in-time backtest. The IRT model is refitted for every origin using only the results that were in Epoch's data package on that day (archived snapshots from the Internet Archive, downloaded to `data/raw/epoch_ai_archive/`), and the result is compared with the ordinary backtest. Writes `docs/backtest_ajankohta.md` and saves a summary to the database (Overview page). The weekly `update` refreshes the database summary but not the report, so the figures in the report and the documents come from the latest manual run. Options: `--origins auto` (default: the snapshot dates are the origins) or `3,6,9` (months back; the snapshot can then be weeks old), `--no-fetch`, `--n-boot`. |
| `dashboard` | Streamlit app with eleven pages and a guide, including a weekly review of what changed, a model search that shows one model's results, forecasts and prices, a page for finding cheaper alternatives to the model you use, and a scorecard of the forecasts' hits and misses. Requires a `fit` run. Opens the database read-only and shows update alerts at the top of every page. Options: `--port`, `--address`. |
| `update` | The full pipeline in one command: fetch, import, IRT (overall and per domain), forecasts, the point-in-time backtest (database only, no report), the test-result forecasts, the weekly review and health checks. On Windows the run asks the system and the display to stay awake while it runs, so that the computer does not go to sleep mid-run. This has not been verified on a Modern Standby computer, and the request does not prevent closing the lid or pressing the power button. Alerts on failed fetches or imports, new unrecognised model names and non-converging fits. Own price collection upkeep: warns when a retirement date has passed but was not re-checked on or after that date (`checked` missing or earlier), or when a host's latest price for a model not yet retired was last checked over 90 days ago (rows without a check date count as unverified), when an open-weights model has only the vendor's price and no recent check of the hosts, or when a model released within the last 120 days has benchmark results but neither a price nor a recent check that no public price exists. It also reports (info) the number of unverified price rows. These do not affect the exit code. Exit code 1 on a critical failure. Logs: `data/logs/`. Options: `--publish`, `--no-vintage`, `--no-domains`, `--n-boot` (forecasts only; the backtest uses the value in `forecast.yaml`). |
| `export-public` | Exports the publishable part of the database to `public/benchmark.duckdb` (see [Public dashboard](#public-dashboard)). Option: `--out`. |
| `weekly` | Saves the missing weekly reviews (`update` does the same every week) (new models, the leader, the change in the forecast and its parts). `--push` publishes the static site and the RSS feed (branch `gh-pages`). About a minute per week |
| `check-prices` | Compares the prices in effect in our own price collection with the providers' pricing pages or public price APIs (DeepInfra and Wafer; `config/price_pages.yaml`) and lists, with links, the prices that have changed, have disappeared or need a manual check. Follows robots.txt. Alibaba Cloud's page is not fetched (its terms prohibit automated retrieval); the prices are checked by hand. It does not change prices; `--write` only updates the check date (`checked`) of the rows that are unchanged. About half a minute, run by hand |
| `assistant` | MCP server for AI assistants (e.g. Claude). The public server is at `https://mcp.capabilityforecast.com/mcp`, and the app's Guide page explains how to connect; the assistant starts the local version itself. Three read-only tools: a model's details and prices, cheaper alternatives with probabilities, and a test score or its forecast. Reads the public database (`export-public`) and the own price collection; the computation is the same as in the app. The local version requires `pip install -e ".[assistant]"`. `--http` starts a server that listens on this computer only, unless `--address` changes it. `--port`, `--db` |
| `open-data` | Writes the published open data table (capability estimates, Parquet) and the data card to a folder (`--out`) for preview. Publishes nothing |
| `publish-hf` | Publishes the static site, the app, the open data and the assistant tool to Hugging Face (see [Public dashboard](#public-dashboard)). `--only site`, `--only app`, `--only data` or `--only assistant` publishes just one of them |
| `site --out <folder>` | Builds the static site (front page, model search, model pages and weekly reviews) in a folder for preview; does not publish |
| `check-release` | Release gate: compares the database with the last published one and reports whether publishing is blocked |
| `ledger` | Adds the saved capability and test-result forecasts to the public forecast ledger (branch `forecast-ledger`, push with `--push`) |

## Automatic updates

`forecaster update` runs weekly on your own machine via Windows Task Scheduler:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1                          # Mondays 07:00
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -Day Sunday -Time 20:00  # custom time
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -NoPublish               # without publishing
powershell -ExecutionPolicy Bypass -File scripts\schedule_update.ps1 -Remove                  # remove the schedule
```

- **How it runs:** the task runs hidden, as the current user, while that user is logged in. If the machine is off at the scheduled time, the task runs at the next start-up.
- **Where to see results:** results and alerts appear at the top of the dashboard and on its data quality page. The dashboard warns when the last successful update is more than 10 days old.
- **Publishing:** the scheduled task runs `forecaster update --publish`. When the update succeeds, the public data is exported and pushed to the `public-data` branch (see [Public dashboard](#public-dashboard)). If the update has a critical error (fetch, import, overall IRT or forecasts), publishing is skipped. A release gate also runs before publishing (see below). Warnings, such as a failed domain fit, point-in-time backtest or test-result forecast, do not block publishing (the Overview page's backtest card then keeps the previous run). Publishing requires `main` to be checked out, no uncommitted changes in tracked files, and stored git credentials (the task cannot prompt for them). The branch is built from the local `main`, so unpushed commits are published too. If publishing fails (for example because of the branch, the public export checks or the push), it raises a `publish_failed` warning, but the local update has still been done.
- **Other operating systems:** on Linux/macOS you can schedule the same command with cron. That setup is not included or tested.

The release gate runs when data is published, and separately with `forecaster check-release`. It compares the new database with the last published one:

- **Publishing is blocked** if the run looks broken: the median change in the models' θ is over 0.10, more than 5% of models or observations disappear, the pace of progress changes by more than 0.5 θ/year, the 12-month forecast (P50) changes by more than 1.0 θ, the rank correlation with Epoch's ECI is 0.9 or lower, an anchor model is missing or has moved, the θ values or the forecast are invalid, or the forecast is not from the same IRT run.
- **Only a warning** is raised if the leading model changes, a model with at most 5 test results enters the top ten, a single model's θ moves by more than 0.3 (models with a standard error of at most 1), the pace changes by more than 0.10 θ/year, the 12-month forecast changes by more than 0.2 θ, or the coverage of the point-in-time backtest changes by more than 0.10. A warning is also raised if the published database or the ECI scores cannot be read, or if the backtest is missing from either database.

An alert about a change also says what else changed in the data at the same time (for example new models and tests). This helps to find the cause but does not prove it. The limits were chosen from the variation between runs from 14 November to 22 December 2026. Once a blocked change has been checked and found to be real, it can be published with `scripts/publish_public.py --push --accept-changes`. A broken state (anchors, invalid values, a forecast from another IRT run) cannot be overridden.

The update runs locally rather than in GitHub Actions because the database and dashboard are local. GitHub Actions only runs lint and tests (`.github/workflows/ci.yml`).

## Private remote access to the dashboard

By default the dashboard listens only on the local machine (`127.0.0.1:8501`). To reach it from your own phone or laptop without exposing it to the internet, use [Tailscale](https://tailscale.com/):

1. Install Tailscale on this machine and on your other devices, and sign in with the same account.
2. Start the dashboard: `forecaster dashboard`
3. Share it on your tailnet: `tailscale serve --bg 8501`
4. On another device, open `https://<machine-name>.<tailnet>.ts.net`. The exact address is shown by `tailscale serve status`.

To stop, press Ctrl+C in the dashboard window and run `tailscale serve reset`. A running dashboard uses about 0.5 GB of memory and no CPU while idle. Work happens only when pages load: the first overview load takes about 13 s, and a simulator refit about 5 s.

## Public dashboard

A version of the dashboard can be published that contains Epoch AI data (CC BY 4.0) and the results computed from it (the capability scale, the frontier forecast, model comparisons, benchmarks and the simulator), plus the Costs, Model details and Switch models pages with prices from our own price collection (CC0). It has no prices from other sources, no saved cost forecasts and no data quality page (see [Data and licences](#data-and-licences)). Cost figures are computed from the own price collection alone in the local version too. It covers a limited set of models, so the cheapest price of a level can be higher than the true market price.

- `forecaster export-public` writes the public database to `public/benchmark.duckdb`. It contains Epoch's results, aliases and metadata (models, benchmarks), plus the IRT runs, the θ covariance and the capability forecasts computed from them, with their backtests and forecast tracking. Of the prices, only the rows of our own price collection (sources `vendor` and `vendor_open`) and the retirement dates are included, for the models that are exported to the public database. The export copies only the allowed tables (`PUBLIC_EXPORT_TABLES`). It stops with an error if the database holds results from any source other than Epoch AI, or if any text column contains the identifier of a prohibited price source (e.g. `openrouter`) or `blended_cost`.
- The dashboard uses the public database when the local database `data/benchmark.duckdb` does not exist, and then hides the Data quality page. The Costs page computes the forecast from the prices in the public database, that is, from our own price collection alone. Its Models view shows each model's current price against its capability (θ), the cost frontier (the models that no other model beats on capability or price without being worse on the other) and the price history of the selected models.
- The dashboard is available in Finnish and English. The language is chosen in the sidebar, and the choice is kept in the address (`?lang=English`), so a link can be shared in the chosen language. The public version defaults to English, the local one to Finnish.
- `python scripts/publish_public.py` builds the `public-data` branch (main + the public database + `requirements.txt`) in a separate working folder, `data/public_site`. `--push` pushes the branch to GitHub. The branch always holds a single data commit on top of main, so each push replaces the previous one (`--force`). The scheduled update does this automatically (`forecaster update --publish`).
- `forecaster ledger` adds the saved capability and test-result forecasts to the forecast ledger (branch [`forecast-ledger`](https://github.com/tapiotorsti/ai-benchmark-forecaster/tree/forecast-ledger), working folder `data/forecast_ledger`): one JSON file per forecast and an `index.csv` with checksums. `--push` pushes the branch without `--force`, and the command stops if a published forecast has been changed. `forecaster forecast`, `forecaster forecast-results` and `forecaster update` record the forecast locally as soon as it is computed, and `update --publish` also pushes the ledger, even if publishing the public database is skipped. Cost forecasts are not in the ledger; before 2026-12-30 they used price sources that may not be republished.
- The static site ([English](https://www.capabilityforecast.com/), [Finnish](https://www.capabilityforecast.com/fi/)) is built from the same public data as the app: a front page, search, a page for every model, and the weekly reviews, whose addresses do not change. The reviews are also available as RSS feeds ([English](https://www.capabilityforecast.com/feed.xml), [Finnish](https://www.capabilityforecast.com/fi/feed.xml)). `update --publish` updates the site on the branch `gh-pages` after a successful publication; a failure is the warning `site_failed`. After publishing data by hand, run `forecaster weekly --push`. It runs the release gate and does not publish the pages if the gate blocks.
- **Open data:** `forecaster publish-hf` also publishes a [dataset](https://huggingface.co/datasets/torget/capability-forecast-data) with the models' capability estimates as a Parquet table (`src/forecaster/open_data.py`). The data card explains the columns and the caveats. Test results, forecasts and prices are not published in the dataset. Each update is its own version (commit) that can be cited.
- **Assistant tool:** `forecaster publish-hf` also publishes the MCP server ([Space](https://huggingface.co/spaces/torget/capability-forecast-mcp), Docker) at `mcp.capabilityforecast.com`. The server is read-only, needs no sign-in and does not store queries. It is taken from the same publishing folder as the app.
- **Visitor counter:** the website `www.capabilityforecast.com` has a cookieless visitor counter ([GoatCounter](https://www.goatcounter.com/help/privacy)). The code is at the end of `src/forecaster/site_assets/site.js` and runs only at this address. If you publish your own version of the site, change the address and the counter account, or remove the counter. What is measured is described on the site's Data and sources page.
- `forecaster publish-hf` publishes the site and the app to Hugging Face as two Spaces: the [static site](https://huggingface.co/spaces/torget/capability-forecast) at `www.capabilityforecast.com` and the [app](https://huggingface.co/spaces/torget/capability-forecast-app) (Docker) at `app.capabilityforecast.com`. The command runs the release gate and takes the app from the publishing folder `data/public_site`, so when publishing by hand the order is `scripts/publish_public.py --push`, `forecaster weekly --push`, `forecaster publish-hf`. It needs `pip install -e ".[publish]"` (followed by `python scripts/fix_editable_pth.py` if the path contains non-ASCII characters) and a login with `hf auth login`. `update --publish` does this automatically; a failure is the warning `hugging_face_failed`.
- The earlier addresses are updated as well: [GitHub Pages](https://tapiotorsti.github.io/ai-benchmark-forecaster/) (branch `gh-pages`) and Streamlit Community Cloud (branch `public-data`, main file `app/dashboard.py`, Python 3.12).

## Data and licences

The code is MIT-licensed (see [LICENSE](LICENSE)). The repository contains no downloaded data. Data is fetched with `forecaster ingest all` (or `update`) into `data/`, which is not version-controlled.

| Source | Used for | Licence / terms |
|---|---|---|
| [Epoch AI](https://epoch.ai/data) | benchmark results, model metadata | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The diagnostic reports (`docs/irt_diagnostiikka.md`, `docs/datakokeilu_epoch_ai.md`, `docs/validointi.md`) are derived from this data (normalised, aggregated, IRT-fitted), and each one carries an attribution at the top. The public database (branch `public-data` and the Hugging Face app Space) contains this data and the results computed from it, the open data (Hugging Face dataset) contains only the capability estimates computed from it and basic details of the models (CC BY 4.0, attribution in the data card), and the public dashboard credits the source on every page. |
| [Mercor, APEX-Agents](https://www.mercor.com/apex/apex-agents-leaderboard/) | scores on the APEX-Agents test, obtained through Epoch AI's data | Written permission from the owner to show the scores, use them in the capability estimates and forecasts, and keep them in the public database, with the credit "Source: Mercor, APEX-Agents". The permission was given to this project. It covers the scores only, not the tasks or rubrics, and does not address paid use. The credits are in `src/forecaster/owner_credits.py` |
| [Internet Archive](https://web.archive.org/) | earlier versions of Epoch's data package (`backtest-vintage`) | The same data as above (Epoch AI, CC BY 4.0). The archive is used only to tell which results were published on a given day. `docs/backtest_ajankohta.md` is derived from this data and carries an attribution at the top. |
| [SEC, data.sec.gov](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | capital expenditure of five companies from their filings (`scripts/investment_forecast.py`, experiment A53) | [may be copied and distributed without permission](https://www.sec.gov/about/privacy-information); a citation is requested. Not used in the actual forecast. The files are not in the repository: the script downloads them with `--fetch` |
| [Arena, leaderboard-dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) | scores computed from blind human votes, for a separate comparison experiment (`scripts/arena_comparison.py`, A54); does not affect the capability estimates or the forecasts | CC BY 4.0. The repo only has the scores of the experiment's 219 models, modified (`src/forecaster/dashboard/arena_experiment.json`); not in the public database |
| [European Central Bank](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/) | euro reference rate on the Switch models page (one figure in the code, with its date) | the source is stated on the page |
| `config/manual_models.yaml` | models that are not yet in Epoch AI's data (name, vendor, release date, open weights), so that prices are attached to them from release onwards. Without benchmark results a model has no θ, so it is not part of the capability frontier or of the models at the cost target's level (its price can still affect the market floor, which bounds the cost forecast from below) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Every row has the URL of the vendor's release announcement and a check date. When Epoch adds the same identifier, Epoch's data overrides the row; only the open-weights information is taken from the row if Epoch does not have it. These models are not exported to the public database unless they have an Epoch alias or Epoch results. |
| `config/vendor_prices/*.yaml` | own price collection: prices mostly from the vendors' own pricing pages and price announcements (for open models also from the pricing pages of the hosts DeepInfra, Together AI, Fireworks AI, Wafer and Alibaba Cloud, not from OpenRouter; the host is noted on the row, and the own price is the cheapest one in effect on each day; other providers can be much cheaper; an open model is one with at least one host row or a recorded check that these hosts have no price for it) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Every row has a source URL, an optional archive link and a status (`verified` = read from the source, otherwise unverified) and the day the price was last read from the source or from the same provider's pricing page or API, or, on an ended row, the day the sale was found to have ended (`checked`). All cost calculations use only this collection. Unverified rows are used as well. The files also hold model retirement dates from the vendors' deprecation pages or changelogs; a model is left out of the price series from its retirement date. The rows and retirement dates of this collection are exported to the public database (only for models exported to the public database). |

**Third-party files:** `.claude/skills/developing-with-streamlit/` is Streamlit's agent guide (Streamlit Inc. / Snowflake Inc., Apache License 2.0). The files are unmodified, and the licence text is in the same folder (`LICENSE`).

**Test data:** the tests use only made-up data (`tests/fixtures/`) and no network access.

## Project layout

```text
config/            benchmark definitions, anchors, forecast settings, manual prices
data/raw/          downloaded raw data (not version-controlled)
src/forecaster/
  config.py        paths and YAML validation
  cli.py           command line
  db/              DuckDB schema and queries
  ingest/          data source adapters
  models/          IRT engine, quality checks, forecasts
  dashboard/       dashboard data functions, charts and caching
  update.py        automated update and alerts
app/               Streamlit: dashboard.py (navigation) + views/ (eleven pages and a guide)
scripts/           schedule_update.ps1 (scheduling), fix_editable_pth.py, data exploration
docs/              methodology, data source guide, diagnostic reports
tests/
```

## Limitations in brief

- The frontier has only about 20 points, so prediction intervals are wide. The median (P50) is the centre of a distribution, not a prediction.
- Calibration is checked with a rolling backtest from four origins. In the 2026-11-18 run, coverage was 0.93 ± 0.07 (target 0.80). With only four effectively independent origins, the data cannot tell whether the intervals are well calibrated, too wide or too narrow. The November 2024 origin underestimated later progress (5 of 7 points inside the interval). Fit windows take an earlier change in pace into account, but no method anticipates changes after the forecast date. This backtest uses current θ values and therefore looks into the future. In the point-in-time backtest (`forecaster backtest-vintage`, 11 origins 2025-11 … 2026-10), the interval covered 0.76 of the realised points averaged over origins and 0.83 over all points (manual run on 2026-12-22; both 1.00 in the previous manual run on 2026-12-10). All misses come from the two newest frontier models. The result is sensitive to the θ values of the realised points, which come from only 10 different models, so the data cannot tell whether the intervals are slightly narrow, about right or too wide. The dashboard's Overview page shows the latest result of the weekly run, which may differ from these figures. Tracking of genuinely forward-looking forecasts started on 2026-11-19.
- θ is a relative scale (GPT-4 June 2023 = 0, GPT-5 = 3.5). The report and dashboard translate the forecast into expected results on reference benchmarks (HLE, Remote Labor Index, FrontierMath Tier 4, WeirdML v3) and show the measurability limit: above it well-measured benchmarks discriminate only weakly, so checking the forecast with current benchmarks is uncertain. The limit is a convention and depends on a single benchmark. The limit, and which horizons exceed it, change with the data; the current state is shown on the dashboard's Overview page.
- Models end up on the frontier partly because their measurement error happened to be positive. The forecast is nearly unbiased for observed records but biased upwards relative to true capability, so the report and dashboard also show a bias-corrected forecast.
- Prices are the cheapest listed prices. The price actually paid can be several times higher when requests are routed to more expensive providers, so the cost forecasts describe the best available price, not the typical one.
- Outlier filtering only catches sharp, isolated contamination. Broad, even contamination is not detected.
- IRT assumes a single capability dimension. The per-domain fits give a domain view but share the overall benchmark parameters.

See [docs/metodologia.en.md](docs/metodologia.en.md) for details.
