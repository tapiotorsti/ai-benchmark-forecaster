"""Avoin data: taulut Parquet-tiedostoina ja datakortti Hugging Facen datajoukoksi (A48).

Mallit, testit ja toteumat tulevat julkisesta kannasta (front_site.load_public, eli vain
export_publicin sallima data), ennusteet ennustekirjasta (data/forecast_ledger) ja hinnat omasta
hintakannasta (config/vendor_prices). Sarakkeiden nimet ovat julkinen rajapinta: uusia saa lisätä,
mutta vanhoja ei nimetä uudelleen eikä poisteta. Julkaisu: hf_publish.py.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import polars as pl

from forecaster import ledger
from forecaster.config import Paths, load_vendor_prices
from forecaster.db.repository import PUBLIC_FORBIDDEN_TEXT
from forecaster.front_site import REPO_URL, SiteData
from forecaster.weekly_site import APP_URL, DATA_URL, SITE_URL

BAND = ("p10", "p50", "p90")


def models(d: SiteData) -> pl.DataFrame:
    rank = pl.col("rank").str.split("–")
    return d.ranked.sort("theta", "model_id", descending=[True, False]).select(
        "model_id",
        "display_name",
        "provider",
        "release_date",
        "is_open_weights",
        "theta",
        # Jos varovaista arviota ei voi laskea, shown_se on ennusteen keskivirhe: jätä tyhjäksi
        theta_se=pl.col("shown_se") if d.cautious else pl.lit(None, dtype=pl.Float64),
        forecast_theta_se="theta_se",
        rank_low=rank.list.first().cast(pl.Int64),
        rank_high=rank.list.last().cast(pl.Int64),
        n_tests="n_benchmarks",
        n_areas="n_domains",
        is_scale_anchor=pl.col("model_id").is_in(list(d.fixed)),
        irt_run_id=pl.lit(d.irt_run_id),
        as_of=pl.lit(d.today),
    )


def tests(d: SiteData) -> pl.DataFrame:
    return d.params.sort("benchmark_id").select(
        "benchmark_id",
        "name",
        "release_date",
        area="domain",
        difficulty_b="difficulty_b",
        discrimination_a="discrimination_a",
        guessing_floor_c="guessing_floor",
        n_models="n_models_fit",
        irt_run_id=pl.lit(d.irt_run_id),
        as_of=pl.lit(d.today),
    )


def _entries(folder: Path, kind: str) -> list[tuple[dict, dict]]:
    """Ennustekirjan tiedostot indeksiriveineen vanhimmasta uusimpaan."""
    rows = [r for r in ledger.read_index(folder) if r["file"].startswith(f"{kind}/")]
    return [(r, json.loads((folder / r["file"]).read_text(encoding="utf-8")))
            for r in sorted(rows, key=lambda r: r["file"])]  # fmt: skip


def _origin(row: dict, e: dict) -> dict:
    return {
        "forecast_id": e["forecast_id"],
        "ledger_file": row["file"],
        "as_of": date.fromisoformat(e["as_of"]),
        "created_at_utc": datetime.fromisoformat(e["created_at_utc"]).replace(tzinfo=None),
        "recorded_afterwards": row["retroactive"] == "true",
        "method_version": e["method_version"],
        "irt_run_id": e["irt_run"]["run_id"],
    }


def capability_forecasts(folder: Path) -> pl.DataFrame:
    """Kuukausittaiset välit; vanhimmissa ennusteissa vain 6, 12, 18 ja 24 kk."""
    out = []
    for row, e in _entries(folder, "forecasts"):
        points = {p["date"]: p for p in e["forecast"]["horizons"]}
        points |= {p["date"]: p for p in e["forecast"].get("monthly", [])}
        for day, p in sorted(points.items()):
            for quantity, key in (("record_model", "prediction"), ("trend", "trend")):
                band = dict(zip(BAND, p[f"{key}_p10_p50_p90"], strict=True))
                out.append(_origin(row, e) | {
                    "target_date": date.fromisoformat(day), "quantity": quantity, **band,
                })  # fmt: skip
    return pl.DataFrame(out, infer_schema_length=None)


def test_result_forecasts(folder: Path) -> pl.DataFrame:
    out = []
    for row, e in _entries(folder, "results"):
        origin = _origin(row, e) | {"data_date": date.fromisoformat(e.get("data_date", e["as_of"]))}
        out += [
            origin | {"model_id": m, "benchmark_id": b} | dict(zip(BAND, band, strict=True))
            for m, found in e["forecasts"].items()
            for b, band in found.items()
        ]
    return pl.DataFrame(out, infer_schema_length=None)


def scorecard(d: SiteData) -> pl.DataFrame:
    """Ennusteet, joiden toteuma tiedetään."""
    parts = [
        rows.select(
            pl.lit(kind).alias("forecast_type"),
            "model_id",
            "benchmark_id",
            "method_version",
            forecast_date="date",
            resolved_date="resolved",
            p10="p10",
            p50="p50",
            p90="p90",
            outcome="y",
            baseline="base",
            inside_range="inside",
        )
        for kind, rows in (("record_model", d.live_rows), ("test_result", d.resolved_rows))
    ]
    return pl.concat(parts).sort("forecast_type", "forecast_date", "resolved_date", "model_id")


def prices(paths: Paths, d: SiteData) -> pl.DataFrame:
    """Koko oma hintakanta historioineen. Julkaisuhinnan alkupäivä on mallin julkaisupäivä."""
    released = dict(d.catalog.select("model_id", "release_date").iter_rows())
    out = [
        {
            "model_id": p.model_id,
            "seller": p.host or f.provider,
            "is_third_party_host": p.host is not None,
            "valid_from": p.valid_from or released.get(p.model_id),
            "ended": p.ended,
            "input_usd_per_1m": p.input,
            "output_usd_per_1m": p.output,
            "is_launch_price": p.launch,
            "verified": p.status == "verified",
            "checked": p.checked,
            "source_url": p.source,
            "archive_url": p.archive,
        }
        for f in load_vendor_prices(paths)
        for p in f.prices
    ]
    return pl.DataFrame(out, infer_schema_length=None).sort("model_id", "seller", "valid_from")


def price_retirements(paths: Paths) -> pl.DataFrame:
    out = [
        {
            "model_id": r.model_id,
            "retired": r.retired,
            "verified": r.status == "verified",
            "checked": r.checked,
            "source_url": r.source,
        }
        for f in load_vendor_prices(paths)
        for r in f.retirements
    ]
    return pl.DataFrame(out, infer_schema_length=None).sort("model_id")


def build(paths: Paths, d: SiteData) -> dict[str, pl.DataFrame]:
    """Taulut nimen mukaan. Ennustekirjan tiivisteet tarkistetaan ensin."""
    folder = paths.data_dir / "forecast_ledger"
    if not ledger.verify(folder):
        raise RuntimeError("Ennustekirja puuttuu tältä koneelta. Aja forecaster ledger.")
    tables = {
        "models": models(d),
        "tests": tests(d),
        "capability_forecasts": capability_forecasts(folder),
        "test_result_forecasts": test_result_forecasts(folder),
        "scorecard": scorecard(d),
        "prices": prices(paths, d),
        "price_retirements": price_retirements(paths),
    }
    for name, df in tables.items():
        text = df.select(pl.col(pl.String).str.to_lowercase())
        for col in text.columns:
            for word in PUBLIC_FORBIDDEN_TEXT:
                if text[col].str.contains(word, literal=True).any():
                    raise ValueError(f"Avoimeen dataan jäi '{word}': {name}.{col}")
    return tables


def write(tables: dict[str, pl.DataFrame], out: Path) -> None:
    (out / "data").mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.write_parquet(out / "data" / f"{name}.parquet")
    (out / "README.md").write_bytes(card(list(tables)).encode("utf-8"))
    (out / "LICENSE").write_bytes(LICENSE.encode("utf-8"))


LICENSE = """This dataset has two licences.

1. data/prices.parquet and data/price_retirements.parquet
   CC0 1.0 Universal: https://creativecommons.org/publicdomain/zero/1.0/

2. All other files in data/
   Creative Commons Attribution 4.0 International (CC BY 4.0):
   https://creativecommons.org/licenses/by/4.0/
   They are derived from benchmark data by Epoch AI (https://epoch.ai/data, CC BY 4.0).
   Changes: scores were normalised, and the capability estimates, forecasts and scorecard were
   computed from them.

In prices.parquet, valid_from of rows with is_launch_price = true is the model's release date, which
mostly comes from Epoch AI's metadata (CC BY 4.0).
"""


def card(names: list[str]) -> str:
    """Datakortti (README.md). Ei päivittyviä lukuja, joten se muuttuu vain koodin mukana."""
    configs = "\n".join(
        f"- config_name: {n}\n  data_files:\n  - split: train\n    path: data/{n}.parquet"
        + ("\n  default: true" if n == "models" else "")
        for n in names
    )
    return CARD.replace("{configs}", configs)


CARD = f"""---
pretty_name: AI Capability Forecast
license: other
license_name: cc-by-4.0-and-cc0-1.0
license_link: LICENSE
language:
- en
tags:
- tabular
- benchmark
- evaluation
- forecasting
- llm-pricing
configs:
{{configs}}
---

# AI Capability Forecast: open data

Capability estimates for AI models on one scale, forecasts of where the frontier is heading, the
outcomes of those forecasts, and a hand-collected history of API prices with sources. This is the
data behind [capabilityforecast.com]({SITE_URL}) and
[the app]({APP_URL}). It is normally updated once a week.

## Tables

| Table | One row is | Licence |
|---|---|---|
| `models` | a model on the capability scale: θ, standard error, plausible ranks | CC BY 4.0 |
| `tests` | a benchmark: difficulty, discrimination, guessing floor | CC BY 4.0 |
| `capability_forecasts` | a forecast for one target date, made on `as_of` | CC BY 4.0 |
| `test_result_forecasts` | a forecast for a test result missing from Epoch AI's data | CC BY 4.0 |
| `scorecard` | a forecast whose outcome is now known, with the outcome | CC BY 4.0 |
| `prices` | a list price from one seller, valid from a date | CC0 1.0 |
| `price_retirements` | the date a model was, or will be, withdrawn by its maker | CC0 1.0 |

```python
from datasets import load_dataset

models = load_dataset("torget/capability-forecast-data", "models", split="train")
```

```sql
-- DuckDB
SELECT display_name, theta, theta_se, rank_low, rank_high
FROM 'hf://datasets/torget/capability-forecast-data/data/models.parquet'
ORDER BY theta DESC LIMIT 10;
```

## How to read the columns

- **θ (`theta`)** is a relative scale from an item response theory model: GPT-4 (June 2023) = 0 and
  GPT-5 = 3.5 by definition (`is_scale_anchor`). It has no absolute meaning, and all values can
  shift slightly when new results arrive. Values are strictly comparable only within the same
  `irt_run_id`. The standard error of an anchor reflects that definition, not its test results.
- **`theta_se`** is a cautious standard error (empty if it could not be computed).
  `forecast_theta_se` is the usually smaller one that the forecasting method uses; in our
  simulations it was too small.
- **`rank_low`–`rank_high`** is a 90% range for the rank among the models that can be compared with
  each other. It is empty for the others, for example models with results from only one area.
- **`p10`, `p50`, `p90`**: the range from p10 to p90 is meant to contain the outcome 80% of
  the time.
- **`quantity`**: `record_model` is the θ of a single new record-setting model, `trend` is the
  trend line. For `trend`, the range is the uncertainty of the line itself, not of any model's
  result. The forecasts concern record-setting models, not all models.
- **`method_version`** is the version of the forecasting method; `0` means before versioning began
  (24 November 2026). Test-result forecasts have their own versions.
- **Test scores** in `test_result_forecasts` and `scorecard` are on a 0–1 scale (share of the
  test's maximum). In `scorecard`, rows with `forecast_type = record_model` are in θ instead.
- **`data_date`** is the date of the Epoch AI data package that the forecast was made from.
- **`outcome`** in `scorecard` is the current estimate or score, so it can change. For
  `record_model`, part of the error can come from the θ scale shifting after the forecast.
  `resolved_date` is the model's release date for `record_model`, and the date of the first data
  package with the result for `test_result`.
- **`baseline`** is a simple comparison known when the forecast was made: the frontier staying where
  it was, or the mean score on the test.
- **Prices** are list prices in US dollars per million tokens for standard processing. When
  `valid_from` is not a launch date it is often the day we first saw the price, so the real change
  may be earlier. A row applies until the same seller's next row for the model, `ended`, or the date
  in `price_retirements`, and all of these dates can be in the future. A discount shown without an
  end date may be left out, so the price actually charged can be lower. `verified` means that the
  price was read from the linked source. `ended` is the day from which the seller no longer
  offered the model at a token price, as announced or as first noticed by us. `checked` is the day
  the price was last read, or, for an ended price, the day the end was noticed.

## What to be careful about

- `recorded_afterwards = true` means that a forecast was added to the public record more than a day
  after it was made. This data does not prove that such a forecast was made in advance. The original
  files with checksums are in the [forecast ledger]({ledger.LEDGER_URL}).
  It was started on 22 December 2026, so earlier `forecast_date`s in `scorecard` are of this kind.
- `scorecard` covers forecasts with monthly ranges (made from 19 November 2026), at most one per
  calendar week and method version, and only the tests that were run after the forecast. Accuracy on
  those tests need not hold for the rest.
- The same model and test can appear in several runs of `test_result_forecasts`. `scorecard` uses
  only the first forecast for each pair. In `scorecard`, the same record-setting model can
  be the outcome of several earlier capability forecasts, so those rows are not independent.
- All test results come from Epoch AI, so gaps and delays there carry over. The test results
  themselves are not included, except the outcomes in `scorecard`: get them from [Epoch AI](https://epoch.ai/data).
- The price collection covers selected models and sellers, not the whole market, and some of its
  models are not in `models`. Where a price depends on prompt length, region or time of day, the
  row has one of them: the shortest prompts, the peak price, and the international or global price
  without regional surcharges.

The method and its known limitations are described in the
[documentation]({REPO_URL}/blob/main/docs/metodologia.en.md).

## Versions and citation

Each update is a commit in this repository. To cite or reproduce a result, give the commit and load
it with `revision="<commit>"`.

```bibtex
@misc{{capabilityforecast,
  title  = {{AI Capability Forecast: open data}},
  author = {{{{AI Capability Forecast}}}},
  year   = {{2026}},
  url    = {{{DATA_URL}}},
  note   = {{Derived from Epoch AI benchmark data (CC BY 4.0). Commit <commit>.}}
}}
```

## Sources

- Benchmark results: [Epoch AI](https://epoch.ai/data),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: scores were normalised, and
  the capability estimates, forecasts and scorecard were computed from them.
- Prices: this project's own collection, mostly from the sellers' own pages, linked on every row.
- Code: [MIT]({REPO_URL}).
"""
