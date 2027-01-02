"""Avoin data: taulut Parquet-tiedostoina ja datakortti Hugging Facen datajoukoksi (A48).

Mallit, testit ja toteumat tulevat julkisesta kannasta (front_site.load_public, eli vain
export_publicin sallima data), ennusteet ennustekirjasta (data/forecast_ledger) ja hinnat omasta
hintakannasta (config/vendor_prices). Sarakkeiden nimet ovat julkinen rajapinta: uusia saa lisätä,
mutta vanhoja ei nimetä uudelleen eikä poisteta. Julkaisu: hf_publish.py.

Julkaistaan vain taulut PUBLISHED: 2027-01-02 alkaen ladattavana ovat toistaiseksi vain
kyvykkyysarviot (käyttäjän päätös). Muut taulut kootaan, mutta niitä ei kirjoiteta tiedostoihin.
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
PUBLISHED = ("models",)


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
    """Kirjoittaa vain julkaistavat taulut (PUBLISHED)."""
    (out / "data").mkdir(parents=True, exist_ok=True)
    for name in PUBLISHED:
        tables[name].write_parquet(out / "data" / f"{name}.parquet")
    (out / "README.md").write_bytes(card(list(PUBLISHED)).encode("utf-8"))
    (out / "LICENSE").write_bytes(LICENSE.encode("utf-8"))


LICENSE = """Creative Commons Attribution 4.0 International (CC BY 4.0):
https://creativecommons.org/licenses/by/4.0/

The capability estimates are computed from benchmark data collected by Epoch AI
(https://epoch.ai/data, CC BY 4.0). Epoch AI's collection includes results from other projects,
which keep their original licences. Changes: scores were normalised and the estimates were
computed from them. The test results themselves are not included.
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
license: cc-by-4.0
language:
- en
tags:
- tabular
- benchmark
- evaluation
configs:
{{configs}}
---

# AI Capability Forecast: capability estimates

Capability estimates for AI models on one scale, computed by
[capabilityforecast.com]({SITE_URL}) and shown in [the app]({APP_URL}). Normally updated once a
week.

| Table | One row is | Licence |
|---|---|---|
| `models` | a model on the capability scale: θ, standard error, plausible ranks | CC BY 4.0 |

Until 2 January 2027 the dataset also had tables of tests, forecasts, outcomes and prices. They are
no longer included in new versions. The forecasts can be checked in the
[forecast ledger]({ledger.LEDGER_URL}).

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
- **`n_tests`** and **`n_areas`** are the number of tests and areas behind the estimate.

The estimates are based on test results collected by Epoch AI, so gaps and delays there carry over.
The test results themselves are not included: get them from [Epoch AI](https://epoch.ai/data).

The method and its known limitations are described in the
[documentation]({REPO_URL}/blob/main/docs/metodologia.en.md).

## Versions and citation

Each update is a commit in this repository. To cite or reproduce a result, give the commit and load
it with `revision="<commit>"`.

```bibtex
@misc{{capabilityforecast,
  title  = {{AI Capability Forecast: capability estimates}},
  author = {{{{AI Capability Forecast}}}},
  year   = {{2026}},
  url    = {{{DATA_URL}}},
  note   = {{Computed from benchmark data collected by Epoch AI (CC BY 4.0). Commit <commit>.}}
}}
```

## Sources

- Benchmark results: collected by [Epoch AI](https://epoch.ai/data),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The collection includes results from
  other projects, which keep their original licences. Changes: scores were normalised, and the
  capability estimates were computed from them.
- Code: [MIT]({REPO_URL}).
"""
