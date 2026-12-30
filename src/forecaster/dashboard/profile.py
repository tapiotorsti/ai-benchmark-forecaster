"""Mallin tiedot (A44): yhden mallin tulokset, sijoitus testeittäin, ennusteet ja hinnat.

Kuvailevaa laskentaa olemassa olevista tuloksista. Ei uusia arvioita eikä Streamlitiä.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import polars as pl

from forecaster.config import VendorPrice, VendorPricesFile, VendorRetirement
from forecaster.dashboard.data import predict_scores
from forecaster.dashboard.i18n import tr
from forecaster.dashboard.switch import MAKER, current_offers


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


# Hintahistorian selite, sama sovelluksessa ja staattisella mallisivulla.
PRICE_HISTORY_NOTE = {
    "fi": "Listahintoja dollareina miljoonalta tokenilta. Mukana ovat vain omaan hintakantaamme "
    "kirjatut muutokset. Päivä on muutoksen voimaantulopäivä tai, jos sitä ei tiedetä, päivä, "
    "jona uusi hinta ensi kerran nähtiin hinnastossa tai sen arkistokopiossa. Silloin hinta on "
    "voinut muuttua jo kuukausia aiemmin. Mukana on myös määräaikaisia kampanjoita, joten nousu "
    "voi olla paluu normaalihintaan. Alennus, jonka päättymispäivää ei tiedetä, voi puuttua tai "
    "näkyä vasta, kun alennusmerkintä on poistunut hinnastosta. Jos hinta vaihtelee kellonajan "
    "mukaan, tässä on kalliimman ajan hinta. Muutosprosentti on laskettu hinnasta, jossa "
    "syötettä on kolme kertaa vastausten määrä.",
    "en": "List prices in US dollars per million tokens. Only changes recorded in our own price "
    "collection are listed. The date is when the change took effect or, if that is not known, "
    "when the new price was first seen on the price list or an archived copy of it. In that case "
    "the price may have changed months earlier. Temporary promotions are included, so an increase "
    "may be a return to the regular price. A discount without a known end date may be missing or "
    "appear only after the discount label was removed from the price list. Where the price "
    "depends on the time of day, this is the peak price. The percentage change is calculated from "
    "a price that assumes three times as much input as output.",
}


@dataclass(frozen=True)
class PriceChange:
    """Kirjattu hinnanmuutos. after = None: tarjoajalla ei ole enää tokenihintaa."""

    day: date
    host: str | None  # None = valmistaja
    before: VendorPrice
    after: VendorPrice | None

    @property
    def share(self) -> float | None:
        """Yhdistetyn hinnan (syöte:vastaus 3:1) suhteellinen muutos."""
        old = 3 * self.before.input + self.before.output
        if self.after is None or not old:
            return None
        return (3 * self.after.input + self.after.output) / old - 1


def price_changes(
    files: list[VendorPricesFile], model_id: str, released: date
) -> list[PriceChange]:
    """Mallin hinnanmuutokset palveluntarjoajittain, uusin ensin, myös ilmoitetut tulevat.
    Vain oma hintakanta. Uudelleen kirjattu sama hinta ei ole muutos, eikä mallin
    poistumisen jälkeisiä muutoksia oteta mukaan."""
    end = min(
        (r.retired for f in files for r in f.retirements if r.model_id == model_id),
        default=date.max,
    )
    by_host: dict[str, list[tuple[date, VendorPrice]]] = {}
    for p in (p for f in files for p in f.prices if p.model_id == model_id):
        by_host.setdefault(p.host or MAKER, []).append((p.valid_from or released, p))
    out = []
    for rows in by_host.values():
        rows.sort(key=lambda x: x[0])
        for (_, old), (start, p) in zip(rows, rows[1:], strict=False):
            if (old.input, old.output) != (p.input, p.output):
                out.append(PriceChange(start, p.host, old, p))
        last = rows[-1][1]
        if last.ended:
            out.append(PriceChange(last.ended, last.host, last, None))
    kept = (c for c in out if c.day < end)
    return sorted(sorted(kept, key=lambda c: c.host or ""), key=lambda c: c.day, reverse=True)
