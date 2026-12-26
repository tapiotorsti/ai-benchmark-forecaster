"""Mallin vaihto (A43): "Kannattaako vaihtaa mallia?" -sivun laskenta.

Vertaa käyttäjän nykyistä mallia muihin: todennäköisyys, että toinen malli on kyvykkäämpi
(A38, `Comparison.prob`), ja kuukausikustannus samalla tokenimäärällä. Ei Streamlitiä.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import polars as pl

from forecaster.config import VendorPrice, VendorPricesFile
from forecaster.models.comparison import Comparison

DEFAULT_OUTPUT_SHARE = 25  # %, sama 3:1-suhde kuin sivuston yhdistetyssä hinnassa
LIKELY = 0.8  # "todennäköisesti vähintään yhtä kyvykäs"; sopimus, käyttäjä voi muuttaa
UNSETTLED = 0.3  # tätä suurempi p: järjestys on auki, malli on kokeilemisen arvoinen
TESTED_TOP = 30  # todennäköisyyksiä on testattu simulaatiolla vain näin monen kärjessä
TIE = 0.01  # tätä pienempi ero (1 prosenttiyksikkö testin asteikolla) on tasapeli; sopimus
FEW_SHARED = 6  # tätä harvemmalla testillä huomautetaan, että ero voi olla sattumaa; sopimus
MIN_SHARED = 3  # tätä harvemmasta yhteisestä testistä ei päätellä paremmuutta; sopimus
# EKP:n viitekurssi (1 EUR = x USD) ja sen päivä. Käyttäjä voi muuttaa kurssia sivulla.
ECB_RATE, ECB_DATE = 1.0690, date(2026, 12, 22)
MAKER = ""  # isäntä: valmistajan oma rajapinta


@dataclass(frozen=True)
class Usage:
    """Tokenit kuukaudessa, miljoonina."""

    input_m: float
    output_m: float

    def cost(self, input_price: float, output_price: float) -> float:
        """Dollaria kuukaudessa, hinnat $/1M tokenia."""
        return self.input_m * input_price + self.output_m * output_price


def usage_from_bill(
    bill: float, output_share: float, input_price: float, output_price: float
) -> Usage | None:
    """Tokenimäärä kuukausilaskusta. output_share: vastaustokenien osuus kaikista tokeneista
    (0–1). None, jos hintaa ei ole."""
    per_million = (1 - output_share) * input_price + output_share * output_price
    if per_million <= 0:
        return None
    total = bill / per_million
    return Usage(total * (1 - output_share), total * output_share)


def alternatives(
    cmp: Comparison, prices: pl.DataFrame, current: str, current_cost: float, usage: Usage
) -> pl.DataFrame:
    """Muut hinnoitellut ja vertailtavat mallit, halvin ensin.

    prices: model_id, input, output. p = P(malli on nykyistä kyvykkäämpi). tested: molemmat
    mallit ovat joukossa, jossa todennäköisyyksiä on testattu."""
    i = cmp.model_ids.index(current)
    pos = {m: k for k, m in enumerate(cmp.model_ids)}
    rows = [
        {
            "model_id": m,
            "p": float(cmp.prob[pos[m], i]),
            "cost": usage.cost(inp, out),
            "saving": current_cost - usage.cost(inp, out),
            "input": inp,
            "output": out,
            "tested": max(pos[m], i) < TESTED_TOP,
        }
        for m, inp, out in prices.select("model_id", "input", "output").iter_rows()
        if m in pos and m != current and inp is not None and out is not None
    ]
    schema = {"model_id": pl.String, "p": pl.Float64, "cost": pl.Float64, "saving": pl.Float64,
              "input": pl.Float64, "output": pl.Float64, "tested": pl.Boolean}  # fmt: skip
    return pl.DataFrame(rows, schema=schema).sort(["cost", "p"], descending=[False, True])


def current_offers(
    files: list[VendorPricesFile], released: dict[str, date], today: date
) -> dict[tuple[str, str], VendorPrice]:
    """(malli, palveluntarjoaja; MAKER = valmistaja) → voimassa oleva hintarivi päivänä today,
    vain omasta hintakannasta. Käytöstä poistuneet mallit ja tarjoajat, jotka eivät enää myy
    mallia (ended), jäävät pois."""
    retired = {r.model_id for f in files for r in f.retirements if r.retired <= today}
    latest: dict[tuple[str, str], tuple[date, VendorPrice]] = {}
    for p in (p for f in files for p in f.prices):
        start = p.valid_from or released.get(p.model_id)
        key = (p.model_id, p.host or MAKER)
        if p.model_id in retired or not start or start > today:
            continue
        if key not in latest or start >= latest[key][0]:
            latest[key] = (start, p)
    return {
        key: p
        for key, (_, p) in sorted(latest.items(), key=lambda x: x[0])
        if p.ended is None or p.ended > today
    }


def host_prices(
    files: list[VendorPricesFile], released: dict[str, date], today: date
) -> dict[str, dict[str, tuple[float, float]]]:
    """Malli → palveluntarjoaja (MAKER = valmistaja) → (syöte, vastaus) voimassa today,
    $/1M tokenia (ks. current_offers)."""
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for (model, host), p in current_offers(files, released, today).items():
        out.setdefault(model, {})[host] = (p.input, p.output)
    return out


def cheapest_hosts(hosts: dict[str, dict[str, tuple[float, float]]]) -> pl.DataFrame:
    """Mallin halvin hinta (sivuston yhdistetty hinta 3:1): model_id, input, output."""
    rows = [
        (m, *min(offers.values(), key=lambda p: (3 * p[0] + p[1], p[0])))
        for m, offers in hosts.items()
    ]
    schema = {"model_id": pl.String, "input": pl.Float64, "output": pl.Float64}
    return pl.DataFrame(rows, schema=schema, orient="row")


def head_to_head(obs: pl.DataFrame, current: str, benchmarks: set[str]) -> pl.DataFrame:
    """Muiden mallien tulokset nykyistä vastaan testeissä, joissa molemmilla on tulos.

    obs: model_id, benchmark_id, y. Sarakkeet: model_id, better, tied, shared, holds (vähintään
    puolet testeistä, tasapeli puolikkaana), verdict. Suora laskenta, ei todennäköisyys.
    verdict: few (alle MIN_SHARED testiä), stronger (vähintään 2/3), weaker (enintään 1/3) tai
    even."""
    points = 2 * pl.col("better") + pl.col("tied")  # enintään 2 * shared
    d = obs.filter(pl.col("benchmark_id").is_in(list(benchmarks)))
    mine = d.filter(pl.col("model_id") == current).select("benchmark_id", mine="y")
    diff = pl.col("y") - pl.col("mine")
    return (
        d.filter(pl.col("model_id") != current)
        .join(mine, on="benchmark_id")
        .group_by("model_id")
        .agg(
            better=(diff >= TIE).sum().cast(pl.Int64),
            tied=(diff.abs() < TIE).sum().cast(pl.Int64),
            shared=pl.len().cast(pl.Int64),
        )
        .with_columns(
            holds=points >= pl.col("shared"),
            verdict=pl.when(pl.col("shared") < MIN_SHARED)
            .then(pl.lit("few"))
            .when(3 * points >= 4 * pl.col("shared"))
            .then(pl.lit("stronger"))
            .when(3 * points <= 2 * pl.col("shared"))
            .then(pl.lit("weaker"))
            .otherwise(pl.lit("even")),
        )
        .sort("model_id")
    )


def picks(alt: pl.DataFrame, min_p: float = LIKELY) -> tuple[dict | None, dict | None]:
    """(halvin nykyistä halvempi malli, jonka p ≥ min_p; todennäköisimmin kyvykkäämpi malli,
    joka ei maksa nykyistä enempää ja jonka p ≥ min_p)."""
    ok = alt.filter((pl.col("saving") >= 0) & (pl.col("p") >= min_p)).sort(
        ["cost", "p"], descending=[False, True]
    )
    cheaper = ok.filter(pl.col("saving") > 0)
    cheapest = cheaper.row(0, named=True) if cheaper.height else None
    best = (
        ok.sort(["p", "cost"], descending=[True, False]).row(0, named=True) if ok.height else None
    )
    return cheapest, best


def worth_trying(alt: pl.DataFrame, min_p: float = LIKELY) -> dict | None:
    """Todennäköisin nykyistä halvempi malli, jonka järjestys nykyiseen nähden on auki
    (UNSETTLED ≤ p < min_p). Ilman tätä lähes yhtä vahva ja paljon halvempi malli jäisi
    kokonaan mainitsematta."""
    near = alt.filter(
        (pl.col("saving") > 0) & (pl.col("p") < min_p) & (pl.col("p") >= UNSETTLED)
    ).sort(["p", "cost"], descending=[True, False])
    return near.row(0, named=True) if near.height else None
