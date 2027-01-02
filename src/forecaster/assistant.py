"""Tiedot tekoälyavustajille (A52): mallin tiedot, halvemmat vaihtoehdot ja testitulosennuste.

Vastaukset ovat JSON-muotoisia sanakirjoja englanniksi, koska avustaja kääntää ne käyttäjän
kielelle. Luvut tulevat julkisesta kannasta ja omasta hintakannasta samoilla funktioilla kuin
dashboardissa. Varaukset ovat jokaisessa vastauksessa, jotta avustaja ei esitä arviota varmana.
MCP-palvelin on moduulissa mcp_server.py.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import quote

import polars as pl

from forecaster.config import Paths, VendorPrice, load_forecast, load_vendor_prices
from forecaster.dashboard import data, profile, switch
from forecaster.db.repository import Repository
from forecaster.owner_credits import OWNER_CREDITS
from forecaster.weekly_site import APP_URL

USES = ("coding", "agentic", "math", "reasoning")  # samat käytöt kuin Mallin vaihto -sivulla
MAX_MATCHES = 10
VERDICTS = {
    "stronger": "ahead of the current model",
    "even": "no clear difference",
    "weaker": "behind the current model",
    "few": "not enough shared tests to tell",
}  # switch.head_to_head: sopimuksia, ei tilastollisia testejä
SOURCES = (
    "Test results: Epoch AI (CC BY 4.0), modified. Prices: own collection (CC0). Capability "
    f"estimates and forecasts: AI Capability Forecast, {APP_URL}"
    + "".join(f". {c.text}, {c.url}" for c in OWNER_CREDITS.values())
)
THETA_NOTE = (
    "Capability theta is a relative scale (GPT-4 of June 2023 = 0, GPT-5 = 3.5), not a "
    "percentage. It measures public benchmarks, not fitness for a particular task."
)
PRICE_NOTE = (
    "List prices in USD per million tokens, without caching, batch or contract discounts and "
    "without VAT. Where the price depends on the time of day or prompt length, this is the peak "
    "price and the price for short prompts. Other providers may exist. checked = date when the "
    "price was read from the source; null = not checked against the source."
)


class NotFound(ValueError):
    """Nimi ei vastaa täsmälleen yhtä kohdetta tai pyyntöön ei voi vastata; viesti on
    avustajalle."""


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+|[0-9]+", text.lower()))


def find(query: str, names: dict[str, str], aliases: Iterable[tuple[str, str]] = ()) -> str:
    """Tunniste nimelle. names: tunniste → näyttönimi. Vain täsmällinen osuma (välimerkeistä ja
    kirjainkoosta riippumatta) hyväksytään: lähes oikea malli antaisi väärän hinnan. Muuten
    NotFound, jossa on ehdokkaat."""
    q = _key(query)
    if not q:
        raise NotFound("Give a name.")
    for pool in (names, {i: i for i in names}):
        hits = [i for i, name in pool.items() if _key(name) == q]
        if len(hits) == 1:
            return hits[0]
    hits = sorted({i for alias, i in aliases if _key(alias) == q and i in names})
    if len(hits) == 1:
        return hits[0]
    words = _words(query)
    near = [n for i, n in names.items() if words <= _words(n) | _words(i) or q in _key(n)]
    if not near:
        raise NotFound(f"No match for '{query}'. It may be missing from our data.")
    more = f" and {len(near) - MAX_MATCHES} more" if len(near) > MAX_MATCHES else ""
    raise NotFound(
        f"'{query}' is not an exact name. Possible matches: {'; '.join(near[:MAX_MATCHES])}{more}. "
        "Ask the user which one they mean, or call again with the exact name."
    )


def probability(p: float) -> str:
    """Todennäköisyys tekstinä: yli 99 %:n arvoja ei eritellä (simulaatiossa hieman
    ylivarmoja), ja luku pyöristetään alaspäin, jottei se näytä yltävän kynnykseen."""
    return "over 99%" if p > 0.99 else "under 1%" if p < 0.01 else f"{int(100 * p + 1e-9)}%"


@dataclass
class Data:
    """Julkisesta kannasta ja hintakannasta kerran luetut taulut."""

    today: date
    fitted: date
    names: dict[str, str]
    aliases: list[tuple[str, str]]
    catalog: dict[str, dict]
    ranked: dict[str, dict]
    view: data.ComparisonView | None
    n_tests: int
    max_se: float
    obs: pl.DataFrame
    tests: pl.DataFrame
    params: pl.DataFrame
    outliers: pl.DataFrame
    forecasts: dict | None
    files: list
    offers: dict[tuple[str, str], VendorPrice]


def load(paths: Paths, db: Path, today: date) -> Data:
    ff, files = load_forecast(paths), load_vendor_prices(paths)
    with Repository.connect(db, read_only=True) as r:
        run = r.latest_run_id()
        if run is None:
            raise RuntimeError("Kannassa ei ole IRT-ajoa")
        scores, catalog, info = (
            r.get_models_overview(run),
            r.get_model_catalog(),
            r.get_run_info(run),
        )
        params, tests = r.get_benchmark_params(run), r.get_benchmark_domains()
        obs = r.get_observation_matrix("overall", exclude_outliers=False)
        fit_obs = r.get_observation_matrix("overall", exclude_outliers=True)
        cov, outliers = r.get_theta_covariance(run), r.get_outliers()
        res, aliases = r.get_latest_result_forecasts(), r.get_model_aliases()
    view = data.comparison(scores, cov, info["converged"], ff)
    shown, _ = data.with_cautious_se(scores, cov, info["converged"])
    ranked = data.with_comparison(shown, view, fit_obs, params)
    released = dict(catalog.select("model_id", "release_date").iter_rows())
    return Data(
        today=today,
        fitted=info["created_at"].date(),
        names=dict(catalog.select("model_id", "display_name").iter_rows()),
        aliases=aliases,
        catalog={x["model_id"]: x for x in catalog.iter_rows(named=True)},
        ranked={x["model_id"]: x for x in ranked.iter_rows(named=True)},
        view=view,
        n_tests=info["n_benchmarks"],
        max_se=ff.max_theta_se,
        obs=obs,
        tests=tests,
        params=params,
        outliers=outliers,
        forecasts=res["result"] if res and res["irt_run_id"] == run else None,
        files=files,
        offers=switch.current_offers(files, released, today),
    )


def _envelope(d: Data, body: dict, page: str, caveats: list[str]) -> dict:
    return body | {
        "caveats": caveats,
        "capability_computed_on": d.fitted.isoformat(),
        "more": f"{APP_URL}/{page}",
        "sources": SOURCES,
    }


def _host(d: Data, model_id: str, host: str) -> str:
    return host or f"{d.catalog[model_id]['provider']} (maker)"


def _price(d: Data, model_id: str, p: VendorPrice) -> dict:
    return {
        "provider": _host(d, model_id, p.host or switch.MAKER),
        "input_usd_per_million": p.input,
        "output_usd_per_million": p.output,
        "checked": p.checked.isoformat() if p.checked and p.status == "verified" else None,
        "source": p.source,
    }


def _prices(d: Data, model_id: str) -> list[VendorPrice]:
    """Voimassa olevat hinnat, halvin ensin (syöte:vastaus 3:1)."""
    rows = [p for (m, _), p in d.offers.items() if m == model_id]
    return sorted(rows, key=lambda p: (3 * p.input + p.output, p.input, p.host or ""))


def _removal(d: Data, model_id: str) -> dict | None:
    """Poistuminen valmistajan rajapinnasta: päivä ja onko se ilmoitettu, tapahtunut ilmoituksen
    mukaan vai vahvistettu (kuten Mallin tiedot -sivulla)."""
    r = next((r for f in d.files for r in f.retirements if r.model_id == model_id), None)
    if r is None:
        return None
    if r.retired > d.today:
        status = "announced"
    elif r.checked is None or r.checked < r.retired:
        status = "removed according to the announcement, not confirmed"
    else:
        status = "removed"
    return {"date": r.retired.isoformat(), "status": status}


def _gone(d: Data, model_id: str) -> str | None:
    """Selitys jo poistuneelle mallille, muuten None."""
    r = _removal(d, model_id)
    if r is None or r["status"] == "announced":
        return None
    return (
        f"{d.names[model_id]} is no longer sold per token: {r['status']} ({r['date']}). Tell the "
        "user, because they may need another model regardless of price."
    )


def _results(d: Data, model_id: str) -> pl.DataFrame:
    row = d.ranked.get(model_id)
    return profile.test_results(
        model_id, row["theta"] if row else None, d.obs, d.tests, d.params, d.outliers
    )


def model_details(d: Data, model: str) -> dict:
    """Mallin taso, sija, tulokset osa-alueittain ja hinnat."""
    mid = find(model, d.names, d.aliases)
    info, row, results = d.catalog[mid], d.ranked.get(mid), _results(d, mid)
    caveats = [THETA_NOTE]
    capability = None
    if row:
        fixed = d.view is not None and mid in d.view.fixed
        capability = {
            "theta": round(row["theta"], 2),
            "standard_error": None if fixed or row["shown_se"] is None
            else round(row["shown_se"], 2),
            "plausible_rank": row["rank"],
            "ranked_models": len(d.view.result.model_ids) if d.view else 0,
        }  # fmt: skip
        if fixed:
            caveats.append("This model anchors the scale: its theta is a convention.")
        elif (row["shown_se"] or 0.0) > d.max_se:
            caveats.append("The capability estimate is very uncertain. Do not read it precisely.")
        if row["rank"] is None:
            caveats.append(
                "No rank: the results come from a single area or are too uncertain."
                if d.view
                else "Ranks are temporarily unavailable."
            )
        else:
            caveats.append("plausible_rank is the likely range of ranks, 1 = best (nominally 90%; "
                           "in simulations somewhat too narrow outside the top 30).")  # fmt: skip
    elif results.height:
        caveats.append("Too few usable results to place the model on the capability scale.")
    else:
        caveats.append("No test results in our data, so the capability cannot be estimated.")
    if results.height:
        caveats.append("The area shares often rest on few tests (see 'tests'), and the tests "
                       "include different models, also old ones, so the shares are not fully "
                       "comparable. Do not name a strongest or weakest area from them. Outliers "
                       "are excluded from the areas.")  # fmt: skip
    prices = _prices(d, mid)
    if prices:
        caveats.append(PRICE_NOTE)
    elif gone := _gone(d, mid):
        caveats.insert(0, gone)
    else:
        caveats.append("No current price in our price collection. Do not guess one.")
    return _envelope(d, {
        "model": info["display_name"],
        "maker": info["provider"],
        "released": info["release_date"].isoformat(),
        "open_weights": info["is_open_weights"],
        "removal": _removal(d, mid),
        "capability": capability,
        "test_result_count": results.height,
        "areas": [
            {"area": x["domain"], "tests": x["n_tests"],
             "share_of_other_models_beaten": None if x["beaten"] is None
             else round(x["beaten"], 2)}
            for x in profile.by_domain(results).iter_rows(named=True)
        ],
        "prices": [_price(d, mid, p) for p in prices],
    }, f"model?model={quote(info['display_name'])}", caveats)  # fmt: skip


def cheaper_models(
    d: Data,
    current_model: str,
    use: str | None = None,
    min_probability: float = switch.LIKELY,
    monthly_bill_usd: float | None = None,
    output_share_percent: float = switch.DEFAULT_OUTPUT_SHARE,
    input_price: float | None = None,
    output_price: float | None = None,
    limit: int = 5,
) -> dict:
    """Halvemmat mallit, jotka ovat todennäköisesti vähintään yhtä kyvykkäitä (kuten Mallin
    vaihto -sivulla)."""
    if use is not None and use not in USES:
        raise NotFound(f"'use' must be one of: {', '.join(USES)}, or left out.")
    mid = find(current_model, d.names, d.aliases)
    name = d.names[mid]
    if d.view is None:
        raise NotFound("Model comparison is temporarily unavailable. Do not guess alternatives.")
    if mid not in d.view.result.model_ids:
        raise NotFound(
            f"{name} cannot be compared with other models: it has no usable test results, or they "
            "come from a single area or are too uncertain."
        )
    if (input_price is None) != (output_price is None):
        raise NotFound("Give both input_price and output_price, or neither.")
    own = input_price is not None
    known = _prices(d, mid)
    if not own and not known:
        raise NotFound(
            (f"{gone} " if (gone := _gone(d, mid)) else "")
            + f"Our price collection has no current price for {name}. Ask the user what they pay "
            "and call again with input_price and output_price (USD per million tokens)."
        )
    now = (input_price, output_price) if own else (known[0].input, known[0].output)
    usage = switch.usage_from_bill(monthly_bill_usd or 100.0, output_share_percent / 100, *now)
    if usage is None:
        raise NotFound(
            "With this price and output share the cost is zero, so nothing can be cheaper."
        )
    cost = usage.cost(*now)
    best = {m: _prices(d, m)[0] for m in {m for m, _ in d.offers}}
    prices = pl.DataFrame(
        [(m, p.input, p.output) for m, p in best.items()],
        schema={"model_id": pl.String, "input": pl.Float64, "output": pl.Float64}, orient="row",
    )  # fmt: skip
    alt = switch.alternatives(d.view.result, prices, mid, cost, usage)
    caveats = [
        f"The probability concerns general capability computed from {d.n_tests} public tests, not "
        "the user's own task. Recommend testing the model before switching.",
        "Another model may use more tokens for the same task, which changes the saving.",
        PRICE_NOTE,
    ]
    if not own:
        caveats.insert(0, "The saving assumes the user pays the cheapest recorded list price of "
                       "the current model. If they pay another price or get discounts, call again "
                       "with input_price and output_price.")  # fmt: skip
    if gone := _gone(d, mid):
        caveats.insert(0, gone)
    if use:
        tests = set(d.tests.filter(pl.col("domain") == use)["benchmark_id"])
        record = switch.head_to_head(d.obs, mid, tests)
        if record.is_empty():
            caveats.insert(0, f"{name} has no results on {use} tests, so 'use' was ignored.")
            use = None
        else:
            alt = alt.join(record, on="model_id", maintain_order="left").filter(pl.col("holds"))
            caveats.append("Models must also hold their own in at least half of the "
                           f"{use} tests that both models have taken. With few shared tests this "
                           "is only indicative.")  # fmt: skip
    cheaper = alt.filter(pl.col("saving") > 0)
    ok = cheaper.filter(pl.col("p") >= min_probability)

    def entry(x: dict) -> dict:
        m = x["model_id"]
        out = {
            "model": d.names[m],
            "probability_at_least_as_capable": probability(x["p"]),
            "saving_percent": round(100 * x["saving"] / cost),
            "price": _price(d, m, best[m]),
            "released": d.catalog[m]["release_date"].isoformat(),
        }
        if monthly_bill_usd:
            out["estimated_monthly_cost_usd"] = round(x["cost"], 2)
        if use:
            out[f"{use}_tests"] = {
                "shared": x["shared"], "won": x["better"], "tied": x["tied"],
                "lost": x["shared"] - x["better"] - x["tied"],
                "reading": VERDICTS[x["verdict"]],
            }  # fmt: skip
        if removal := _removal(d, m):
            out["removal"] = removal
        if not x["tested"]:
            out["note"] = (
                "The reliability of this probability has not been tested: the test covered only "
                f"the top {switch.TESTED_TOP} models."
            )
        return out

    near = switch.worth_trying(alt, min_probability) if ok.is_empty() else None
    if ok.is_empty():
        caveats.insert(0, "No cheaper model meets the conditions, so staying with the current "
                       "model is a reasonable answer.")  # fmt: skip
    if near:
        caveats.insert(1, "closest_if_none_match does not meet the required probability. Below "
                       "50% it is more likely weaker than the current model.")  # fmt: skip
    return _envelope(d, {
        "current_model": name,
        "current_price": {"provider": "price given by the user", "input_usd_per_million": now[0],
                          "output_usd_per_million": now[1]} if own else _price(d, mid, known[0]),
        "minimum_probability": min_probability,
        "output_share_percent": output_share_percent,
        "use": use,
        "matching_models": ok.height,
        "cheapest_first": [entry(x) for x in ok.head(limit).iter_rows(named=True)],
        "closest_if_none_match": entry(near) if near else None,
    }, f"switch?sw_current={quote(name)}", caveats)  # fmt: skip


def test_forecast(d: Data, model: str, test: str | None = None) -> dict:
    """Mallin tulos testissä tai, jos sitä ei ole, ennuste väleineen."""
    mid = find(model, d.names, d.aliases)
    page = f"model?model={quote(d.names[mid])}"
    missing = profile.missing_results(mid, d.forecasts, d.tests)
    caveats = ["Scores are on a 0-1 scale where 1 is the test's maximum."]
    if test is not None:
        tid = find(test, dict(d.tests.select("benchmark_id", "name").iter_rows()))
        name = d.tests.filter(pl.col("benchmark_id") == tid)["name"][0]
        got = _results(d, mid).filter(pl.col("benchmark_id") == tid)
        if got.height:
            x = got.row(0, named=True)
            if x["is_outlier"]:
                caveats.append("The score is suspiciously high compared with the model's other "
                               "results and is left out of the capability estimate.")  # fmt: skip
            return _envelope(d, {
                "model": d.names[mid], "test": name, "kind": "actual result",
                "score": round(x["y"], 3), "rank_on_test": x["rank"],
                "models_on_test": x["n_models"],
            }, page, caveats)  # fmt: skip
        missing = missing.filter(pl.col("benchmark_id") == tid)
    if missing.is_empty():
        raise NotFound(
            f"There is no forecast for {d.names[mid]}"
            + (f" on {name}." if test is not None else ".")
            + " Forecasts are made only for recent models with a sufficiently certain capability "
            "estimate and for tests in the current capability model, and they can be temporarily "
            "unavailable. Do not guess a score."
        )
    share = d.forecasts["validation"]["coverage"]
    caveats += [
        "These are forecasts, not results. The range is an 80% interval; in a trial on old data "
        f"{100 * share:.0f}% of the results fell within it.",
        "Some of the tests may never be run on this model.",
    ]
    return _envelope(d, {
        "model": d.names[mid],
        "kind": "forecast",
        "forecasts": [
            {"test": x["name"], "area": x["domain"], "forecast": round(x["p50"], 2),
             "low": round(x["p10"], 2), "high": round(x["p90"], 2)}
            for x in missing.iter_rows(named=True)
        ],
    }, page, caveats)  # fmt: skip
