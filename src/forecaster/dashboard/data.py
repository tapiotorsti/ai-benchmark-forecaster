"""Dashboardin datanmuokkaus: puhtaita funktioita Polars-tauluille (ei Streamlitia, ei SQL:ää)."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import polars as pl

from forecaster.config import ForecastFile
from forecaster.models.comparison import Comparison, cautious_theta_se, compare_models
from forecaster.models.forecaster import (
    ForecastConfig,
    add_months,
    capability_forecast,
    cost_forecast,
    frontier_mask,
    month_starts,
    selection_bias,
    years_since,
)
from forecaster.models.interpret import interpret_forecast, reference_label
from forecaster.models.irt_engine import IRTConfig, IRTResult, fit_irt
from forecaster.models.quality import prune_sparse


class NoObservationsError(ValueError):
    """Simulaattorin säädöt ja karsinta jättivät sovitukseen nolla havaintoa."""


def forecast_config(ff: ForecastFile, n_boot: int | None = None) -> ForecastConfig:
    """n_boot None → forecast.yaml:n arvo, jotta dashboard ja raportti antavat samat luvut
    (aiemmin dashboard käytti 300 drawia ja raportti 1000; A29)."""
    return ForecastConfig(
        fit_start=ff.fit_start,
        horizons_months=tuple(ff.horizons_months),
        n_boot=n_boot or ff.n_boot,
        seed=ff.seed,
        piecewise_window_months=ff.piecewise_window_months,
        piecewise_alpha=ff.piecewise_alpha,
        level_floor=ff.level_floor,
        small_sample=ff.small_sample,
        small_sample_max_points=ff.small_sample_max_points,
        fit_windows_months=tuple(ff.fit_windows_months),
    )


def forecast_input(scores: pl.DataFrame, ff: ForecastFile, as_of: date) -> pl.DataFrame:
    """Sama suodatus kuin run_forecasts: julkaistu ≤ as_of ja θ-SE ≤ max_theta_se (A18)."""
    return scores.filter(
        (pl.col("release_date") <= as_of) & (pl.col("theta_se").fill_null(0.0) <= ff.max_theta_se)
    )


def with_frontier(scores: pl.DataFrame) -> pl.DataFrame:
    """Lisää sarakkeen is_frontier (Pareto-rintama, A11) koko datasta."""
    if scores.is_empty():
        return scores.with_columns(is_frontier=pl.lit(False))
    rel = scores["release_date"].to_numpy().astype("datetime64[D]")
    mask = frontier_mask(rel, scores["theta"].to_numpy().astype(float))
    return scores.with_columns(is_frontier=pl.Series(mask))


# --- Yleiskuva ---------------------------------------------------------------------


CSV_SOURCE = (
    "Data: Epoch AI (https://epoch.ai/data), CC BY 4.0 "
    "(https://creativecommons.org/licenses/by/4.0/), modified. "
    "Theta and forecasts computed by https://ai-capability-forecast.streamlit.app"
)


def chart_models(scores: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    """Kuvaajan pisteet taulukkona ja ladattavana: aikavälin mallit, uusin ensin."""
    return (
        scores.filter(pl.col("release_date").is_between(start, end))
        .select("model_id", "display_name", "provider", "release_date", "theta", "theta_se",
                "is_frontier")
        .sort("release_date", "theta", descending=True)
    )  # fmt: skip


def chart_forecast(band: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    """Kuvaajan kaistat kuukausittain valitulta aikaväliltä."""
    return band.filter(pl.col("date").is_between(start, end)).select(
        "date", "trend_p50", "trend_p10", "trend_p90", "pred_p10", "pred_p90"
    )


def interpretation(
    fc: dict, params: pl.DataFrame, ff: ForecastFile, domain: str = "overall"
) -> dict:
    """A37: mitattavuusraja ja vertailutestien odotettu tulos (testiparametrit
    overall-ajosta; osa-alueiden θ on samalla asteikolla). Osa-alueella raja ja vertailut
    lasketaan vain osa-alueen omista testeistä, koska sen θ estimoidaan niistä."""
    return interpret_forecast(
        fc["horizons"], fc["current_frontier_theta"], params, ff.reference_benchmarks,
        k=ff.measurability_k, min_a=ff.measurability_min_a,
        min_models=ff.measurability_min_models,
        domain=None if domain == "overall" else domain,
    )  # fmt: skip


def ceiling_warning(it: dict, lang: str = "fi") -> str | None:
    """Yleiskuvan varoitus mitattavuusrajasta (A37) tai None, kun mikään ei ylitä rajaa."""
    ce = it["ceiling"]
    if not ce or not (it["current_beyond_ceiling"] or it["beyond_ceiling_p50"]):
        return None
    if lang == "en":
        return _ceiling_warning_en(it, ce)
    lim = f"mitattavuusrajan (θ {ce['theta']:.2f})"
    if it["current_beyond_ceiling"]:
        head = f"Jo nykyrintama (θ {it['current_theta']:.2f}) on {lim} yläpuolella."
    else:
        head = f"Ennusteen P50 ylittää {lim} horisonteilla " + (
            ", ".join(f"+{m} kk ({it['margin_p50'][m]:+.2f} θ)" for m in it["beyond_ceiling_p50"])
            + "."
        )
    nxt = ce["candidates"][1] if len(ce["candidates"]) > 1 else None
    other = (
        f"seuraava ehdokas {nxt['name']}, θ {nxt['theta']:.2f}"
        if nxt
        else "muita ehdokkaita ei ole"
    )
    return (
        f"{head} Rajalla {ce['name']} on odotetusti noin {100 * ce['score_at_ceiling']:.0f} "
        "%:ssa katostaan, ja sen yläpuolella hyvin mitatut testit erottelevat enää heikosti, "
        "joten ennusteen tarkistaminen nykyisillä testeillä on epävarmaa. Raja on sopimus, ja "
        f"sen määrää yksi testi ({other})."
    ) + (
        ""
        if it["current_beyond_ceiling"]
        else " Bootstrap-kohinan tai rajan oman epävarmuuden kokoinen ero ei ole merkitsevä."
    )


def _ceiling_warning_en(it: dict, ce: dict) -> str:
    lim = f"the measurability limit (θ {ce['theta']:.2f})"
    if it["current_beyond_ceiling"]:
        head = f"The current frontier (θ {it['current_theta']:.2f}) is already above {lim}."
    else:
        head = f"The forecast P50 exceeds {lim} at the horizons " + (
            ", ".join(f"+{m} mo ({it['margin_p50'][m]:+.2f} θ)" for m in it["beyond_ceiling_p50"])
            + "."
        )
    nxt = ce["candidates"][1] if len(ce["candidates"]) > 1 else None
    other = f"next candidate {nxt['name']}, θ {nxt['theta']:.2f}" if nxt else "no other candidates"
    return (
        f"{head} At the limit, {ce['name']} is expected to be at about "
        f"{100 * ce['score_at_ceiling']:.0f} % of its ceiling, and above it well-measured "
        "benchmarks discriminate only weakly, so checking the forecast with current benchmarks "
        "is uncertain. The limit is a convention, and it is set by a single benchmark "
        f"({other})."
    ) + (
        ""
        if it["current_beyond_ceiling"]
        else " A difference the size of the bootstrap noise or of the limit's own uncertainty "
        "is not significant."
    )


def _join(items: list[str], word: str) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


def headline(fc: dict, leader: dict | None, it: dict | None, lang: str = "fi") -> str:
    """Etusivun vastaus yhdellä kappaleella: korkein θ-arvio nyt (ja sen lähellä olevat mallit),
    +12 kk ennusteen mediaani (vauhti ja väli ovat mittareissa) ja mitä se tarkoittaa
    ensimmäisellä vertailutestillä, joka ei ole kyllääntynyt eikä heikosti erotteleva (A37).
    Luvut samasta ennusteesta kuin tunnuslukurivi. leader: frontier_leader()."""
    en = lang == "en"
    h = next((h for h in fc["horizons"] if h["months"] == 12), fc["horizons"][0])
    m = h["months"]
    p50 = h["prediction_p10_p50_p90"][1]
    cur = fc["current_frontier_theta"]
    ref = next(
        (r for r in (it or {}).get("references", []) if not r["saturated"] and not r["weak"]),
        None,
    )
    ref_h = next((x for x in ref["horizons"] if x["months"] == m), None) if ref else None
    if leader:
        se = f" ± {leader['se']:.2f}" if leader.get("se") is not None else ""
        who = f"**{leader['name']}** (θ {cur:.2f}{se})"
    else:
        who = f"θ {cur:.2f}"
    close = (leader or {}).get("close", [])
    if en:
        text = f"The highest capability estimate so far is {who}."
        if close:
            text += (
                f" {_join(close, 'and')} {'is' if len(close) == 1 else 'are'} within one standard "
                "error of it, so their order is uncertain."
            )
        text += (
            f" The midpoint of the forecast for a new record-setting model {m} months from now "
            f"is **θ {p50:.2f}**."
        )
        if ref_h:
            best = (
                f" (best observed {ref['best_observed']:.0%})"
                if ref.get("best_observed") is not None
                else ""
            )
            text += (
                f" On the reference benchmark {ref['name']}, that means an expected score of "
                f"{ref['current']:.0%}{best} → **{ref_h['score_p10_p50_p90'][1]:.0%}** of its "
                "ceiling."
            )
        return text
    text = f"Korkein kyvykkyysarvio tähän mennessä on {who}."
    if close:
        text += (
            f" {_join(close, 'ja')} {'on' if len(close) == 1 else 'ovat'} sen keskivirheen "
            "sisällä, joten järjestys on epävarma."
        )
    text += (
        f" Ennusteen keskikohta uudelle ennätysmallille {m} kuukauden päästä on **θ {p50:.2f}**."
    )
    if ref_h:
        best = (
            f" (paras havaittu {ref['best_observed']:.0%})"
            if ref.get("best_observed") is not None
            else ""
        )
        text += (
            f" Vertailutestillä {ref['name']} se tarkoittaa odotettua tulosta "
            f"{ref['current']:.0%}{best} → **{ref_h['score_p10_p50_p90'][1]:.0%}** katosta."
        )
    return text.replace("%", " %")


def frontier_leader(fc: dict, scores: pl.DataFrame, max_theta_se: float = 1.0) -> dict | None:
    """Korkein θ-arvio (rintaman viimeinen ennätys) ja mallit, joiden θ on sen keskivirheen
    sisällä (samalla SE-suodatuksella kuin ennuste, A18): {name, se, close}."""
    if not fc.get("frontier_models"):
        return None
    row = scores.filter(pl.col("model_id") == fc["frontier_models"][-1])
    if not row.height:
        return None
    r = row.row(0, named=True)
    se = r.get("theta_se")
    close = []
    if se is not None:
        close = (
            scores.filter(
                (pl.col("model_id") != r["model_id"])
                & (pl.col("theta_se").fill_null(0.0) <= max_theta_se)
                & (pl.col("theta") >= r["theta"] - se)
            )
            .sort("theta", descending=True)["display_name"]
            .to_list()
        )
    return {"name": r["display_name"], "se": se, "close": close}


def method_in_use_since(history: list[dict], version: str) -> date | None:
    """Ensimmäinen tallennettu ennuste, joka on tehty menetelmäversiolla `version` (A34)."""
    days = [
        h["created_at"].date() if hasattr(h["created_at"], "date") else h["created_at"]
        for h in history
        if str(h["result"].get("method_version")) == str(version)
    ]
    return min(days) if days else None


def interpretation_table(it: dict, lang: str = "fi") -> pl.DataFrame:
    """Vertailutestit riveinä: testi, paras havaittu tulos, nykyrintaman odotettu tulos ja
    horisonttien P50 (osuus katosta)."""
    rows = []
    for r in it.get("references", []):
        row = {
            "name": reference_label(r, lang),
            "best_observed": r.get("best_observed"),
            "current": r["current"],
        }
        for h in r["horizons"]:
            row[f"h{h['months']}"] = h["score_p10_p50_p90"][1]
        rows.append(row)
    return pl.DataFrame(rows)


def forecast_band(
    scores: pl.DataFrame, ff: ForecastFile, as_of: date, n_boot: int | None = None
) -> tuple[pl.DataFrame, dict] | None:
    """Kuukausittainen trendi- ja ennustekaista fit_start → as_of + suurin horisontti.

    Palauttaa (kaista, ennusteen yhteenveto) tai None, jos rintamassa on liian vähän pisteitä
    (esim. pieni domain).
    """
    sc = forecast_input(scores, ff, as_of)
    dates = month_starts(ff.fit_start, add_months(as_of, max(ff.horizons_months)))
    try:
        fc = capability_forecast(sc, forecast_config(ff, n_boot), as_of, eval_dates=dates)
    except ValueError:
        return None
    rows = [
        {
            "date": e["date"],
            "trend_p10": e["trend_p10_p50_p90"][0],
            "trend_p50": e["trend_p10_p50_p90"][1],
            "trend_p90": e["trend_p10_p50_p90"][2],
            "pred_p10": e["prediction_p10_p50_p90"][0],
            "pred_p90": e["prediction_p10_p50_p90"][2],
        }
        for e in fc["eval"]
    ]
    summary = {k: v for k, v in fc.items() if k != "eval"}
    # A31: rintamavalinnan harha samasta datasta (vaihtoehtoinen "todellisen kyvykkyyden" luku)
    # Kevyempi arvio kuin raportissa (12 × 80 vs. 30 × 100 sisäistä ajoa): täysi arvio vei
    # ~14 s, mikä hidasti ensilatausta liikaa. Ero raportin lukuun on muutamia sadasosia.
    summary["selection_bias"] = selection_bias(
        sc, forecast_config(ff, n_boot), as_of, n_sim=12, inner_boot=80
    )
    return pl.DataFrame(rows), summary


# --- Mallit ja benchmarkit ------------------------------------------------------------


def predict_scores(theta: float, params: pl.DataFrame) -> np.ndarray:
    """ŷ = c + (1 − c)·σ(a(θ − b)) jokaiselle params-riville (guessing_floor, a, b)."""
    a = params["discrimination_a"].to_numpy()
    b = params["difficulty_b"].to_numpy()
    c = params["guessing_floor"].to_numpy()
    return c + (1 - c) / (1 + np.exp(-a * (theta - b)))


def model_detail(
    model_id: str, theta: float, params: pl.DataFrame, obs: pl.DataFrame, outliers: pl.DataFrame
) -> pl.DataFrame:
    """Benchmarkeittain: havaittu (jos on) ja ennustettu normalisoitu tulos + poikkeamalippu.

    obs: get_observation_matrix(exclude_outliers=False) – sisältää myös poistetut tulokset.
    """
    p = params.select(
        "benchmark_id", "name", "domain", "guessing_floor", "difficulty_b", "discrimination_a"
    )
    p = p.with_columns(y_pred=pl.Series(predict_scores(theta, p)))
    mine = obs.filter(pl.col("model_id") == model_id).select("benchmark_id", y_obs="y")
    flagged = outliers.filter(pl.col("model_id") == model_id).select(
        "benchmark_id", is_outlier=pl.lit(True)
    )
    return (
        p.join(mine, on="benchmark_id", how="left")
        .join(flagged, on="benchmark_id", how="left")
        .with_columns(
            is_outlier=pl.col("is_outlier").fill_null(False),
            residual=pl.col("y_obs") - pl.col("y_pred"),
        )
        .sort("difficulty_b")
    )


def with_result_bands(detail: pl.DataFrame, forecasts: dict | None, model_id: str) -> pl.DataFrame:
    """Lisää sarakkeet p10 ja p90 testeille, joista mallilla ei ole tulosta (A40), muuten null."""
    bands = (forecasts or {}).get("forecasts", {}).get(model_id, {})
    df = pl.DataFrame(
        [(b, x[0], x[2]) for b, x in bands.items()],
        schema={"benchmark_id": pl.String, "p10": pl.Float64, "p90": pl.Float64},
        orient="row",
    )
    return detail.join(df, on="benchmark_id", how="left", maintain_order="left")


def with_saturation(params: pl.DataFrame, theta_max: float) -> pl.DataFrame:
    """Saturaatioaste = σ(a(θ_max − b)): parhaan mallin odotettu osuus arvausrajan yläpuolisesta
    vaihteluvälistä. 1 = testi ei enää erottele kärkimalleja."""
    a = params["discrimination_a"].to_numpy()
    b = params["difficulty_b"].to_numpy()
    return params.with_columns(saturation=pl.Series(1 / (1 + np.exp(-a * (theta_max - b)))))


# --- Mallien vertailu (A38) ----------------------------------------------------------------


@dataclass(frozen=True)
class ComparisonView:
    """Vertailu, siitä pois jätettyjen mallien määrät syittäin ja kiinteät ankkurit."""

    result: Comparison
    n_single_domain: int
    n_high_se: int
    fixed: frozenset[str]  # ankkurit, joiden θ on kiinteä (nollavarianssi)


def comparison(
    models: pl.DataFrame,
    cov: tuple[list[str], np.ndarray] | None,
    converged: bool | None,
    ff: ForecastFile,
) -> ComparisonView | None:
    """Vertailu overall-ajon malleista. SE-raja koskee CR3-keskivirhettä kuten validoinnissa.
    None: kovarianssia ei ole, ajo ei konvergoinut, kovarianssin malli puuttuu ajosta tai
    vertailtavia malleja on alle kaksi."""
    if cov is None or not converged:
        return None
    ids, c = cov
    theta = dict(models.select("model_id", "theta").iter_rows())
    if not set(ids) <= set(theta):
        return None
    var = np.diag(c)
    finite = np.isfinite(var)
    n_kept = int((finite & (var <= ff.max_theta_se**2)).sum())
    if n_kept < 2:
        return None
    th = np.array([theta[m] for m in ids])
    cmp = compare_models(ids, th, c, ff.comparison_level, ff.max_theta_se, ff.seed)
    fixed = frozenset(m for m, v in zip(ids, var, strict=True) if v == 0)
    return ComparisonView(cmp, int((~finite).sum()), int(finite.sum()) - len(cmp.model_ids), fixed)


def with_cautious_se(
    models: pl.DataFrame, cov: tuple[list[str], np.ndarray] | None, converged: bool | None
) -> tuple[pl.DataFrame, bool]:
    """Sarake shown_se = varovainen keskivirhe. Jos sitä ei voi laskea, ennusteen käyttämä
    theta_se ja False. theta_se säilyy, koska se ratkaisee, onko malli ennusteessa (A18)."""
    hc3 = models["theta_se"].cast(pl.Float64).fill_null(np.nan).to_numpy()
    se = cautious_theta_se(models["model_id"].to_list(), hc3, cov) if converged else None
    if se is None:
        return models.with_columns(shown_se=pl.col("theta_se")), False
    return models.with_columns(shown_se=pl.Series(se).fill_nan(None)), True


def with_comparison(
    models: pl.DataFrame, view: ComparisonView | None, obs: pl.DataFrame, params: pl.DataFrame
) -> pl.DataFrame:
    """Sarakkeet tier, rank ("4–9") ja n_domains. tier ja rank ovat null malleille, jotka eivät
    ole vertailussa."""
    n_dom = (
        obs.join(params.select("benchmark_id", "domain"), on="benchmark_id")
        .group_by("model_id")
        .agg(n_domains=pl.col("domain").n_unique().cast(pl.Int64))
    )
    out = models.join(n_dom, on="model_id", how="left", maintain_order="left")
    if view is None:
        return out.with_columns(
            tier=pl.lit(None, dtype=pl.Int64), rank=pl.lit(None, dtype=pl.String)
        )
    c = view.result
    ranks = [
        str(lo) if lo == hi else f"{lo}–{hi}" for lo, hi in zip(c.rank_lo, c.rank_hi, strict=True)
    ]
    df = pl.DataFrame({"model_id": c.model_ids, "tier": c.tier.astype(np.int64), "rank": ranks})
    return out.join(df, on="model_id", how="left", maintain_order="left")


def pair_text(view: ComparisonView, a: str, b: str, names: dict[str, str], lang: str = "fi") -> str:
    """Kahden mallin vertailu sanallisesti, todennäköisempi ensin (tasan: ensin valittu).
    Yli 99 %:n arvoja ei eritellä, koska ne ovat simulaatiossa hieman ylivarmoja, ja kynnyksen
    alle jäävä luku pyöristetään alaspäin, jottei se näytä yltävän kynnykseen."""
    cmp = view.result
    i, j = cmp.model_ids.index(a), cmp.model_ids.index(b)
    if cmp.prob[i, j] < cmp.prob[j, i]:
        i, j = j, i
    first, second = names[cmp.model_ids[i]], names[cmp.model_ids[j]]
    en = lang == "en"
    if {a, b} <= view.fixed:
        if en:
            return (
                f"{first} and {second} are anchors: their order is a convention, not a measurement."
            )
        return f"{first} ja {second} ovat ankkureita: niiden järjestys on sopimus, ei mittaustulos."
    p, d = float(cmp.prob[i, j]), float(cmp.theta[i] - cmp.theta[j])
    ok = p >= cmp.level
    shown = 100 * p if ok else math.floor(1000 * p) / 10
    if en:
        pct = "over 99 %" if p > 0.99 else f"{shown:.1f} %"
        verdict = "distinguishable" if ok else "not distinguishable"
        return (
            f"Estimate: {first} is higher on the θ scale than {second} with probability {pct} "
            f"(θ difference {d:.2f}), {verdict} (threshold {100 * cmp.level:g} %)."
        )
    pct = "yli 99 %" if p > 0.99 else f"{shown:.1f} %"
    verdict = "eroteltavissa" if ok else "ei eroteltavissa"
    return (
        f"Arvio: {first} on θ-asteikolla ylempänä kuin {second} todennäköisyydellä {pct} "
        f"(θ-ero {d:.2f}), {verdict} (kynnys {100 * cmp.level:g} %)."
    )


# --- Kustannukset -------------------------------------------------------------------------


def cost_view(
    scores: pl.DataFrame,
    prices: pl.DataFrame,
    target: float,
    ff: ForecastFile,
    as_of: date,
    n_boot: int | None = None,
    frontier_slope: float | None = None,
) -> dict:
    """Iso-kyvykkyyskäyrä ja T½ valitulle θ_target-tasolle (cost_forecast + taulumuodot).
    frontier_slope: kyvykkyysennusteen slope_per_year A26:n lattiaan (A29)."""
    if prices.is_empty() or prices["blended"].drop_nulls().is_empty():
        return {"status": "insufficient", "note": "hintadataa ei ole (aja forecaster ingest all)"}
    fc = cost_forecast(
        forecast_input(scores, ff, as_of), prices, target, forecast_config(ff, n_boot), as_of,
        frontier_slope,
    )  # fmt: skip
    monthly = (
        pl.DataFrame(
            fc["monthly_cheapest"],
            schema={"month": pl.Date, "cost": pl.Float64, "model_id": pl.String},
            orient="row",
        )
        if fc["monthly_cheapest"]
        else pl.DataFrame(schema={"month": pl.Date, "cost": pl.Float64, "model_id": pl.String})
    )
    horizons = [
        {
            "date": add_months(as_of, h["months"]),
            "months": h["months"],
            "p10": h["cost_p10_p50_p90"][0],
            "p50": h["cost_p10_p50_p90"][1],
            "p90": h["cost_p10_p50_p90"][2],
        }
        for h in fc.get("horizons", [])
        if h["cost_p10_p50_p90"][0] is not None
    ]
    return fc | {"monthly_df": monthly, "horizons_df": pl.DataFrame(horizons)}


def price_landscape(scores: pl.DataFrame, current: pl.DataFrame) -> pl.DataFrame:
    """Hinta vs. kyvykkyys: mallit, joilla on sekä θ että voimassa oleva hinta.

    scores: forecast_input-suodatetut mallit (model_id, display_name, provider, release_date,
    theta, theta_se). current: get_price_components_at(as_of) (model_id, blended ja
    valinnaisesti input, output).
    on_cost_frontier: kustannusrintama eli Pareto-tehokkaat mallit (yksikään toinen malli ei
    ole enintään yhtä kallis ja kyvykkäämpi tai halvempi ja yhtä kyvykäs). Täsmälleen saman
    hinnan ja θ:n malleista rintamalle merkitään vain ensimmäinen model_id:n mukaan.
    Järjestys: hinta nousevasti."""
    cols = [c for c in ("model_id", "blended", "input", "output") if c in current.columns]
    df = scores.join(current.select(cols), on="model_id", how="inner").sort(
        ["blended", "theta", "model_id"], descending=[False, True, False]
    )
    if df.is_empty():
        return df.with_columns(on_cost_frontier=pl.lit(False))
    best, flags = -math.inf, []
    for th in df["theta"].to_list():
        flags.append(th > best)
        best = max(best, th)
    return df.with_columns(on_cost_frontier=pl.Series(flags))


def price_history(prices: pl.DataFrame, model_ids: list[str]) -> pl.DataFrame:
    """Valittujen mallien kuukausihinnat (price_grid-taulusta): at, model_id, blended."""
    return prices.filter(pl.col("model_id").is_in(model_ids)).sort("model_id", "at")


def price_grid(prices_fn, ff: ForecastFile, as_of: date) -> pl.DataFrame:
    """prices_fn = Repository.get_price_at_dates; kuukauden alut fit_start → as_of."""
    return prices_fn(month_starts(ff.fit_start, as_of))


# --- Simulaattori ------------------------------------------------------------------------


@dataclass(frozen=True)
class SimSettings:
    """Benchmarkien painot (puuttuva = konfiguraation paino; 0 = pois) ja suodattimet."""

    weights: dict[str, float] = field(default_factory=dict)
    drop_contamination: frozenset[str] = frozenset()  # esim. {"high"}
    exclude_outliers: bool = True

    def key(self) -> str:
        """Välimuistiavain: painojen ja suodattimien hash."""
        payload = {
            "w": sorted((k, round(v, 6)) for k, v in self.weights.items()),
            "c": sorted(self.drop_contamination),
            "o": self.exclude_outliers,
        }
        return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:16]


def apply_settings(obs: pl.DataFrame, bench: pl.DataFrame, s: SimSettings) -> pl.DataFrame:
    """obs (get_observation_matrix) + benchmarkien metatiedot → painotettu, suodatettu syöte.

    bench: benchmark_id, contamination_risk.
    """
    risk = dict(bench.select("benchmark_id", "contamination_risk").iter_rows())
    out = obs.filter(
        ~pl.col("benchmark_id")
        .replace_strict(risk, default=None)
        .is_in(list(s.drop_contamination))
        .fill_null(False)
    )
    if s.weights:
        out = out.with_columns(
            weight=pl.col("benchmark_id")
            .replace_strict(s.weights, default=pl.col("weight"))
            .cast(pl.Float64)
        )
    return out.filter(pl.col("weight") > 0)


def simulate(
    obs: pl.DataFrame,
    bench: pl.DataFrame,
    anchors: dict[str, float],
    s: SimSettings,
    min_model_obs: int = 3,
    min_benchmark_obs: int = 5,
) -> tuple[IRTResult, pl.DataFrame]:
    """IRT uudelleen säädetyillä painoilla (ilman SE:tä → nopea). Palauttaa (tulos, syöte)."""
    data = apply_settings(obs, bench, s)
    pr = prune_sparse(data, min_model_obs, min_benchmark_obs)
    if pr.obs.is_empty():
        raise NoObservationsError("Ei havaintoja säätöjen ja karsinnan jälkeen")
    anchors_in = {m: v for m, v in anchors.items() if m in set(pr.obs["model_id"])}
    res = fit_irt(pr.obs, IRTConfig(anchors=anchors_in, compute_se=False))
    return res, pr.obs


def frontier_slope(scores: pl.DataFrame, fit_start: date) -> float | None:
    """Rintaman lineaarinen kulmakerroin θ/vuosi (piste-estimaatti, ei bootstrapia)."""
    sc = with_frontier(scores).filter(pl.col("is_frontier") & (pl.col("release_date") >= fit_start))
    if sc.height < 3:
        return None
    t = years_since(sc["release_date"].to_numpy().astype("datetime64[D]"), fit_start)
    slope = float(np.polyfit(t, sc["theta"].to_numpy(), 1)[0])
    return slope if math.isfinite(slope) else None


def compare_runs(base: pl.DataFrame, sim: IRTResult) -> pl.DataFrame:
    """base: model_id, display_name, release_date, theta → lisää theta_sim, delta, sijoitukset."""
    sim_df = pl.DataFrame({"model_id": sim.model_ids, "theta_sim": sim.theta})
    out = base.join(sim_df, on="model_id", how="left").with_columns(
        delta=pl.col("theta_sim") - pl.col("theta"),
        rank_base=pl.col("theta").rank("ordinal", descending=True),
        rank_sim=pl.col("theta_sim").rank("ordinal", descending=True),
    )
    return out.with_columns(rank_change=pl.col("rank_base") - pl.col("rank_sim")).sort(
        "theta_sim", descending=True, nulls_last=True
    )
