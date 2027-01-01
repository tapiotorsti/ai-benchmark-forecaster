"""Pistekirja (A41): kuinka hyvin rintama- ja testitulosennusteet ovat toteutuneet. Etukäteen
tehdyt ennusteet ja vanhalla datalla jälkikäteen lasketut testit pidetään erillään."""

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, scorecard, ui
from forecaster.dashboard.ui import term, tr
from forecaster.ledger import LEDGER_URL
from forecaster.models.scorecard import accuracy, first_per, frame, shift_adjusted

lang = ui.lang()
st.title(tr("Pistekirja", "Scorecard"))
ui.page_guide("scorecard")
token = ui.require_db()
run_id = ui.overall_run(token)
st.markdown(
    tr(
        "Jokaisessa ennusteessa luvataan väli, jolle toteuman pitäisi osua kahdeksan kertaa "
        "kymmenestä. Tällä sivulla lupausta verrataan toteutuneeseen. Etukäteen tehdyt "
        f"ennusteet ovat [julkisessa ennustekirjassa]({LEDGER_URL}); ennen 2026-12-22 tehdyt "
        "on lisätty sinne jälkikäteen.",
        "Every forecast promises an interval that the outcome should hit eight times out of ten. "
        "This page compares the promise with what happened. The forecasts made in "
        f"advance are in the [public ledger]({LEDGER_URL}); those made before 2026-12-22 were "
        "added to it afterwards.",
    )
)


def share(x: float) -> str:
    return f"{100 * x:.0f} %" if lang == "fi" else f"{100 * x:.0f}%"


def metrics(
    acc: dict, rows: pl.DataFrame, *, unit: str, error_help: str, base_label: str, base_help: str
) -> None:
    """Osuvuus, virhe ja vertailukohdan virhe samassa järjestyksessä joka osiossa."""

    def err(x: float | None) -> str:
        return "–" if x is None else f"{x:.2f} θ" if unit == "θ" else f"{100 * x:.1f} {unit}"

    grid = ui.metrics_grid()
    grid.metric(tr("Luvattu osuvuus", "Promised accuracy"), share(0.8))
    if few := scorecard.hits(acc, rows):
        grid.metric(
            tr("Osumat toistaiseksi", "Hits so far"),
            few,
            help=tr(
                "Ennusteen ja toteuman paria. Samasta mallista voi olla useita.",
                "Pairs of a forecast and an outcome. One model can have several.",
            ),
        )
    else:
        grid.metric(tr("Toteutunut osuvuus", "Actual accuracy"), share(acc["coverage"]))
    grid.metric(tr("Ennusteen virhe", "Forecast error"), err(acc["error"]), help=error_help)
    grid.metric(base_label, err(acc["base_error"]), help=base_help)


def compared(acc: dict, base: str) -> str:
    """Voittaako ennuste vertailukohdan (väli eron epävarmuudesta)."""
    ci = acc["gain_ci"]
    if acc["gain"] is None:
        return ""
    if ci is None:
        if acc["gain"] > 0:
            return tr(f" Toistaiseksi ennuste on ollut tarkempi kuin {base}.",
                      f" So far the forecast has been more accurate than {base}.")  # fmt: skip
        return tr(f" Toistaiseksi ennuste ei ole ollut tarkempi kuin {base}.",
                  f" So far the forecast has not been more accurate than {base}.")  # fmt: skip
    if ci[0] > 0:
        return tr(f" Ennuste oli tarkempi kuin {base}, eikä ero todennäköisesti ole sattumaa.",
                  f" The forecast was more accurate than {base}, and the difference is "
                  "unlikely to be chance.")  # fmt: skip
    if ci[1] < 0:
        return tr(f" Ennuste oli epätarkempi kuin {base}, eikä ero todennäköisesti ole sattumaa.",
                  f" The forecast was less accurate than {base}, and the difference is "
                  "unlikely to be chance.")  # fmt: skip
    return tr(f" Ero vertailukohtaan ({base}) voi olla sattumaa.",
              f" The difference from the baseline ({base}) may be chance.")  # fmt: skip


def versions(rows: pl.DataFrame) -> str:
    """Osumat menetelmäversioittain, jos niitä on useita (A34: ei yhdistetä huomaamatta)."""
    by = (
        rows.group_by("method_version").agg(pl.len(), pl.col("inside").sum()).sort("method_version")
    )
    if by.height < 2:
        return ""
    parts = ", ".join(f"{v}: {k}/{n}" for v, n, k in by.iter_rows())
    return tr(f" Osumat menetelmäversioittain: {parts}.", f" Hits by method version: {parts}.")


def bullets(texts: list[str]) -> None:
    st.markdown("\n".join(f"- {t}" for t in texts))


models = ui.models(token, run_id, "overall")
names = dict(models.select("model_id", "display_name").iter_rows())
se = dict(models.select("model_id", "theta_se").iter_rows())
tests = dict(ui.benchmark_params(token, run_id).select("benchmark_id", "name").iter_rows())

# --- Rintamaennusteet
st.subheader(tr("Kyvykkyyden kärki", "Capability frontier"))
modes = {
    "live": tr("Etukäteen tehdyt", "Made in advance"),
    "test": tr("Testi vanhalla datalla", "Test with old data"),
}
live, vintage = ui.frontier_scorecard(token, run_id)
mode = st.segmented_control(
    tr("Ennusteet", "Forecasts"), list(modes), format_func=modes.get, key="sc_frontier",
    default="live" if live.height else "test", required=True, label_visibility="collapsed",
)  # fmt: skip
rows = live if mode == "live" else vintage
acc = (
    accuracy(rows, group="model_id")
    if mode == "live"
    else accuracy(rows, group="date", cross="date")
)
if acc is None:
    st.info(
        tr("Toteumia ei ole vielä.", "There are no outcomes yet.")
        if mode == "live"
        else tr("Backtestiä ei ole vielä laskettu.", "The backtest has not been run yet.")
    )
else:
    metrics(
        acc,
        rows,
        unit="θ",
        error_help=tr(
            "Keskimääräinen etäisyys ennusteen keskikohdasta.",
            "Mean distance from the midpoint of the forecast.",
        ),
        base_label=tr("Vertailukohdan virhe", "Baseline error"),
        base_help=tr(
            "Yksinkertainen vertailukohta: oletetaan, että kärki pysyy ennustepäivän tasolla. "
            "Toteumina ovat vain uudet ennätykset eli tapaukset, joissa kärki liikkui, joten "
            "pitkällä aikavälillä vertailukohta häviää osin jo siksi.",
            "A simple baseline: assume that the frontier stays at its level on the forecast "
            "date. Only new records count as outcomes, i.e. cases where the frontier moved, so "
            "over long horizons the baseline loses partly for that reason.",
        ),
    )
    still = tr("oletus, ettei kärki liiku", "assuming that the frontier stands still")
    st.markdown(scorecard.verdict(acc, lang) + compared(acc, still))
    if mode == "live":
        weight = (
            tr("Virheissä jokainen malli", "In the errors, every model")
            if scorecard.hits(acc, rows)
            else tr("Jokainen malli", "Every model")
        )
        st.caption(
            tr(
                f"{acc['n']} ennusteen ja toteuman paria, {acc['n_models']} mallia. {weight} "
                "painaa yhtä paljon." + versions(rows),
                f"{acc['n']} pairs of a forecast and an outcome, {acc['n_models']} models. "
                f"{weight} has the same weight." + versions(rows),
            ),
            help=term("prospective"),
        )
    else:
        st.caption(
            tr(
                f"{acc['n']} paria, {rows['date'].n_unique()} lähtöpäivää, {acc['n_models']} "
                "mallia. Laskettu jälkikäteen, joten tulos ei ole yhtä vahva näyttö kuin "
                "etukäteen tehdyt ennusteet. Lähtöpäivät arvioivat osin samoja malleja, joten "
                "todellinen epävarmuus voi olla väliä suurempi.",
                f"{acc['n']} pairs, {rows['date'].n_unique()} origin dates, {acc['n_models']} "
                "models. Computed afterwards, so it is weaker evidence than forecasts made in "
                "advance. The origin dates partly evaluate the same models, so the true "
                "uncertainty may be larger than the interval.",
            ),
            help=term("vintage_backtest"),
        )
    adj_rows = shift_adjusted(rows)
    adj = accuracy(adj_rows, group="model_id" if mode == "live" else "date")
    few = scorecard.hits(adj, adj_rows)
    adj_fi = f"osumia on {few}" if few else f"osuvuus on {share(adj['coverage'])}"
    adj_en = f"the hits are {few}" if few else f"the accuracy is {share(adj['coverage'])}"
    st.caption(
        tr(
            f"Toteumat poikkesivat ennusteen keskikohdasta keskimäärin {acc['bias']:+.2f} θ. Jos "
            f"θ-asteikon arvioitu siirtymä poistetaan, {adj_fi} ja "
            f"virhe {adj['error']:.2f} θ.",
            f"The outcomes deviated from the midpoint of the forecast by {acc['bias']:+.2f} θ on "
            f"average. If the estimated shift of the θ scale is removed, {adj_en} "
            f"and the error {adj['error']:.2f} θ.",
        ),
        help=tr(
            "Mallien θ voi muuttua, kun uusia tuloksia lisätään. Siirtymä arvioidaan "
            "ennustehetken parhaasta mallista, joten se on itsekin epävarma.",
            "Models' θ can change as new results are added. The shift is estimated from the best "
            "model at forecast time, so it is itself uncertain.",
        ),
    )
    shown = scorecard.named(rows, names, tests)
    by_model = scorecard.per_model(shown)
    ui.chart(
        charts.scorecard_intervals(by_model, lang),
        alt=tr(
            "Ennustettu väli ja toteutunut kyvykkyys malleittain",
            "Forecast interval and actual capability by model",
        ),
    )
    st.caption(
        tr(
            "Kuvassa on kunkin mallin aikaisin ennuste, jonka väli on yleensä levein. Suluissa "
            "on, kuinka moni kaikista mallia koskevista ennusteista osui.",
            "The chart shows the earliest forecast for each model, which usually has the widest "
            "interval. The brackets show how many of all forecasts for the model hit.",
        )
    )
    misses = scorecard.frontier_misses(shown, se, lang)
    if misses:
        st.markdown("**" + tr("Hudit", "Misses") + "**")
        bullets(misses[:5])

# --- Testitulosennusteet
st.subheader(tr("Puuttuvat testitulokset", "Missing test results"))
res = ui.latest_result_forecasts(token)
if not res or "validation_pairs" not in res:
    st.info(
        tr(
            "Testitulosennusteiden toteumia ei ole vielä laskettu.",
            "The outcomes of the test-result forecasts have not been computed yet.",
        )
    )
else:
    resolved = frame(res["resolved"] or [])
    tmode = st.segmented_control(
        tr("Ennusteet", "Forecasts"), list(modes), format_func=modes.get, key="sc_tests",
        default="live" if resolved.height else "test", required=True,
        label_visibility="collapsed",
    )  # fmt: skip
    if res["resolved"] is None:
        status = tr(
            "Ennustekirjaa ei ollut saatavilla laskennassa, joten etukäteen tehtyjen "
            "ennusteiden toteumat puuttuvat.",
            "The ledger was not available for the computation, so the outcomes of the forecasts "
            "made in advance are missing.",
        )
    else:
        status = tr(
            f"Avoinna on {res['n_forecasts']} ennustetta, ja {resolved.height} etukäteen tehtyä "
            "on ratkennut. Ennuste ratkeaa, kun Epoch AI julkaisee tuloksen.",
            f"{res['n_forecasts']} forecasts are open, and {resolved.height} made in advance "
            "have been resolved. A forecast is resolved when Epoch AI publishes the result.",
        )
    st.markdown(status)
    trows = resolved if tmode == "live" else frame(res["validation_pairs"])
    trows = first_per(trows, ["model_id", "benchmark_id"])
    tacc = accuracy(trows, squared=True, cross="benchmark_id")
    if tacc is not None:
        unit = tr("%-yks.", "pp")
        metrics(
            tacc,
            trows,
            unit=unit,
            error_help=tr(
                "Neliöllinen keskivirhe (RMSE) prosenttiyksikköinä testin maksimista. Suuret "
                "virheet painavat enemmän.",
                "Root mean square error (RMSE) in percentage points of the test's maximum. Large "
                "errors weigh more.",
            ),
            base_label=tr("Vertailukohdan virhe", "Baseline error"),
            base_help=tr(
                "Yksinkertainen vertailukohta: ennustetaan jokaiselle mallille testin siihen "
                "mennessä julkaistujen tulosten keskiarvo.",
                "A simple baseline: forecast for every model the mean of the scores published on "
                "the test so far.",
            ),
        )
        mean = tr("testin keskiarvo", "the test's mean")
        prev = accuracy(trows, squared=True, base="base_prev")
        st.markdown(scorecard.verdict(tacc, lang) + compared(tacc, mean))
        st.caption(
            tr(
                f"{tacc['n']} tulosta, {tacc['n_models']} mallia, "
                f"{trows['benchmark_id'].n_unique()} testiä. Saman tarjoajan edellisen mallin "
                f"tuloksella virhe olisi ollut {100 * prev['base_error']:.1f} {unit}",
                f"{tacc['n']} scores, {tacc['n_models']} models, "
                f"{trows['benchmark_id'].n_unique()} tests. With the score of the same "
                f"provider's previous model, the error would have been "
                f"{100 * prev['base_error']:.1f} {unit}",
            )
            + tr(
                " (jos edellistä ei ole, käytetään testin keskiarvoa).",
                " (the test's mean is used if there is no previous model).",
            )
            if prev["base_error"] is not None
            else tr(f"{tacc['n']} tulosta, {tacc['n_models']} mallia.",
                    f"{tacc['n']} scores, {tacc['n_models']} models.")
        )  # fmt: skip
        trows = scorecard.named(trows, names, tests)
        ui.chart(
            charts.scorecard_scatter(trows, lang),
            alt=tr(
                "Ennustettu ja toteutunut testitulos", "Forecast and actual test score"
            ),
        )  # fmt: skip
        texts = scorecard.test_misses(trows, lang)
        if texts:
            st.markdown("**" + tr("Suurimmat hudit", "Largest misses") + "**")
            bullets(texts)
        with st.expander(tr("Kaikki tulokset taulukkona", "All results as a table")):
            pct = st.column_config.NumberColumn
            ui.table(
                trows.sort("outside", descending=True).select(
                    "model", "test", "date", "resolved", pl.col("p10", "p50", "p90", "y") * 100,
                    "inside",
                ),
                ["model", "test", "p50", "y", "inside"],
                "scorecard_tests",
                alt=tr("Testitulosennusteet ja toteumat", "Test-result forecasts and outcomes"),
                column_config={
                    "model": tr("Malli", "Model"),
                    "test": tr("Testi", "Benchmark"),
                    "date": tr("Ennuste tehty", "Forecast made"),
                    "resolved": tr("Tulos nähty", "Result seen"),
                    "p10": pct("P10, %", format="%.0f"),
                    "p50": pct(tr("Ennuste, %", "Forecast, %"), format="%.0f"),
                    "p90": pct("P90, %", format="%.0f"),
                    "y": pct(tr("Tulos, %", "Score, %"), format="%.0f"),
                    "inside": tr("Osui välille", "Inside"),
                },
            )  # fmt: skip

ui.license_note()
