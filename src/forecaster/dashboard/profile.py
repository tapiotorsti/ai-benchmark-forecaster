"""Mallin tiedot (A44): yhden mallin tulokset, sijoitus testeittäin, ennusteet ja hinnat.

Kuvailevaa laskentaa olemassa olevista tuloksista. Ei uusia arvioita eikä Streamlitiä.
"""

from __future__ import annotations

from datetime import date

import polars as pl

from forecaster.config import VendorPrice, VendorPricesFile, VendorRetirement
from forecaster.dashboard.data import predict_scores
from forecaster.dashboard.i18n import tr
from forecaster.dashboard.switch import current_offers


def domain_names(lang: str) -> dict[str, str]:
    """Osa-alueiden näyttönimet."""
    return {
        "coding": tr(lang, "Koodaus", "Coding"),
        "agentic": tr(lang, "Itsenäiset tehtävät (agentit)", "Autonomous tasks (agents)"),
        "math": tr(lang, "Matematiikka", "Maths"),
        "reasoning": tr(lang, "Päättely ja ongelmanratkaisu", "Reasoning and problem solving"),
        "general": tr(lang, "Yleistieto ja muut", "General knowledge and other"),
    }


def test_results(
    model_id: str,
    theta: float | None,
    obs: pl.DataFrame,
    tests: pl.DataFrame,
    params: pl.DataFrame,
    outliers: pl.DataFrame,
) -> pl.DataFrame:
    """Mallin tulokset testeittäin ja sija testin kaikkien mallien joukossa.

    obs: get_observation_matrix(exclude_outliers=False). tests: benchmark_id, name, domain.
    Sarakkeet: benchmark_id, name, domain, y, rank (1 = paras, tasatulos jakaa sijan), n_models,
    beaten (osuus muista malleista, joiden tulos on heikompi, tasatulos puolikkaana; null, jos
    muita ei ole), expected (IRT-kaava mallin θ:lla; null, jos θ tai testin parametrit
    puuttuvat), diff = y − expected, is_outlier."""
    mine = obs.filter(pl.col("model_id") == model_id).select("benchmark_id", "y")
    others = obs.filter(pl.col("model_id") != model_id).select("benchmark_id", other="y")
    placed = (
        mine.join(others, on="benchmark_id", how="left")
        .group_by("benchmark_id", "y")
        .agg(
            higher=(pl.col("other") > pl.col("y")).sum().cast(pl.Int64),
            lower=(pl.col("other") < pl.col("y")).sum().cast(pl.Int64),
            n=pl.col("other").count().cast(pl.Int64),
        )
        .with_columns(
            rank=pl.col("higher") + 1,
            n_models=pl.col("n") + 1,
            beaten=pl.when(pl.col("n") > 0).then(
                (pl.col("lower") + 0.5 * (pl.col("n") - pl.col("lower") - pl.col("higher")))
                / pl.col("n")
            ),
        )
    )
    expected = params.select("benchmark_id").with_columns(
        expected=pl.Series(predict_scores(theta, params))
        if theta is not None
        else pl.lit(None, dtype=pl.Float64)
    )
    flagged = outliers.filter(pl.col("model_id") == model_id).select(
        "benchmark_id", is_outlier=pl.lit(True)
    )
    return (
        placed.join(tests.select("benchmark_id", "name", "domain"), on="benchmark_id")
        .join(expected, on="benchmark_id", how="left")
        .join(flagged.unique(), on="benchmark_id", how="left")
        .with_columns(
            diff=pl.col("y") - pl.col("expected"), is_outlier=pl.col("is_outlier").fill_null(False)
        )
        .select("benchmark_id", "name", "domain", "y", "rank", "n_models", "beaten", "expected",
                "diff", "is_outlier")
        .sort("domain", "name")
    )  # fmt: skip


def by_domain(results: pl.DataFrame) -> pl.DataFrame:
    """Osa-alueittain: n_tests, beaten ja diff keskiarvoina. Poikkeamiksi merkityt tulokset
    eivät ole mukana."""
    return (
        results.filter(~pl.col("is_outlier"))
        .group_by("domain")
        .agg(
            n_tests=pl.len().cast(pl.Int64),
            beaten=pl.col("beaten").mean(),
            diff=pl.col("diff").mean(),
        )
        .sort(["beaten", "domain"], descending=[True, False], nulls_last=True)
    )


def missing_results(model_id: str, forecasts: dict | None, tests: pl.DataFrame) -> pl.DataFrame:
    """Ennusteet testeille, joista mallilla ei ole tulosta (A40): name, domain, p10, p50, p90."""
    bands = (forecasts or {}).get("forecasts", {}).get(model_id, {})
    df = pl.DataFrame(
        [(b, *x[:3]) for b, x in bands.items()],
        schema={"benchmark_id": pl.String, "p10": pl.Float64, "p50": pl.Float64,
                "p90": pl.Float64},
        orient="row",
    )  # fmt: skip
    return (
        tests.select("benchmark_id", "name", "domain")
        .join(df, on="benchmark_id")
        .sort("domain", "name")
    )


def prices(
    files: list[VendorPricesFile], model_id: str, released: date, today: date
) -> tuple[list[tuple[VendorPrice, date]], VendorRetirement | None]:
    """(voimassa olevat hinnat palveluntarjoajittain ja niiden alkupäivät halvin ensin, mallin
    poistumistieto tai None). Vain oma hintakanta. Käytöstä poistuneella mallilla ei ole
    hintoja; tuleva poistuminen palautetaan hintojen rinnalla."""
    retired = next((r for f in files for r in f.retirements if r.model_id == model_id), None)
    offers = current_offers(files, {model_id: released}, today)
    rows = [(p, p.valid_from or released) for (model, _), p in offers.items() if model == model_id]
    return sorted(rows, key=lambda x: (3 * x[0].input + x[0].output, x[0].host or "")), retired
