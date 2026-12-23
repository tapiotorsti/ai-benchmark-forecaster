"""Sivu 1 (etusivu): vastaus ja tunnusluvut, kuvaaja, sanallinen arvio ennusteesta, luotettavuus
(backtest A35, toteumat A30, jäädytetty menetelmä A34), taulukot ja linkit muille sivuille.
Yksityiskohdat ovat laajennettavissa osioissa, jotta etusivu pysyy lyhyenä."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import assessment, charts, data, ui
from forecaster.dashboard.ui import term, tr
from forecaster.ledger import LEDGER_URL
from forecaster.models.forecaster import METHOD_VERSION, add_months

lang = ui.lang()
mo = tr("kk", "mo")
st.title(tr("Yleiskuva", "Overview"))
ui.page_guide("overview")
token = ui.require_db()
all_runs = ui.runs(token)
if "overall" not in all_runs:
    ui.overall_run(token)

domains = ["overall", *sorted(d for d in all_runs if d != "overall")]
c1, c2 = st.columns([1, 3])
overall_label = tr("kokonaiskyvykkyys", "overall capability")
domain = c1.selectbox(
    tr("Osa-alue", "Domain"), domains, format_func=lambda d: overall_label if d == "overall" else d
)
run_id = all_runs[domain]
scores = data.with_frontier(ui.models(token, run_id, domain))
as_of = date.today()
result = ui.forecast_band(token, run_id, domain, as_of)
band, fc = result if result else (None, None)

if fc:
    params = ui.benchmark_params(token, all_runs["overall"], run_id)
    it = data.interpretation(fc, params, ui.forecast_file(), domain)
    st.markdown(
        data.headline(
            fc, data.frontier_leader(fc, scores, ui.forecast_file().max_theta_se), it, lang
        )
    )
    h12 = next((h for h in fc["horizons"] if h["months"] == 12), fc["horizons"][0])
    p = h12["prediction_p10_p50_p90"]
    sp = fc["slope_per_year_p10_p50_p90"]
    grid = ui.metrics_grid()
    grid.metric(
        tr("Rintama nyt", "Frontier now"),
        f"θ {fc['current_frontier_theta']:.2f}",
        help=tr("Paras tähän mennessä julkaistu malli. ", "Best model released so far. ")
        + term("theta"),
    )
    grid.metric(
        tr("Kehitysvauhti", "Pace of progress"),
        f"{fc['slope_per_year']:.2f} " + tr("θ/v", "θ/yr"),
        help=f"{term('slope')} P10–P90 {sp[0]:.2f}–{sp[2]:.2f} "
        + tr(
            "(synteettisesti tasaisessa kehityksessä hieman liian leveä, noin 0.9 nimellisen "
            "0.8:n sijaan; johtuu sovitusikkunoista A28, ja vauhdin muuttuessa kattavuutta ei "
            "ole mitattu). "
            f"Koko jakson sovituksen ({fc['model']}) nykyinen kulmakerroin: "
            f"{fc['slope_per_year_full_period']:.2f} θ/v.",
            "(synthetically slightly too wide under steady progress, about 0.9 instead of the "
            "nominal 0.8; caused by the fit windows A28, and coverage when the rate changes has "
            "not been measured). "
            f"Current slope of the whole-period fit ({fc['model']}): "
            f"{fc['slope_per_year_full_period']:.2f} θ/yr.",
        ),
    )
    grid.metric(
        f"+{h12['months']} {mo} (P50)",
        f"θ {p[1]:.2f}",
        help=term("p50_interval"),
    )
    grid.metric(
        f"+{h12['months']} {mo} (P10–P90)",
        f"{p[0]:.2f}–{p[2]:.2f}",
        help=term("p50_interval"),
    )
else:
    it = None
    st.info(
        tr(
            "Tälle osa-alueelle ei voi laskea ennustetta: rintamassa on liian vähän pisteitä.",
            "No forecast can be computed for this domain: the frontier has too few points.",
        )
    )

st.subheader(tr("Kyvykkyys ajan funktiona", "Capability over time"))
first = scores["release_date"].min()
last = band["date"].max() if band is not None and band.height else as_of
default_start = max(first, add_months(ui.forecast_file().fit_start, -6))
chart_slot = st.container()
x_start, x_end = st.slider(
    tr("Aikaväli", "Time range"),
    min_value=first,
    max_value=last,
    value=(default_start, last),
    format="YYYY-MM",
    key="overview_range",
    help=tr(
        "Rajaa kaavion julkaisupäivien mukaan. Kapea väli erottaa tiheän kärjen pisteet.",
        "Limits the chart by release date. A narrow range separates the dense points at the top.",
    ),
)
ceiling = it["ceiling"]["theta"] if it and it["ceiling"] else None
in_range = data.chart_models(scores, x_start, x_end)
forecast_rows = data.chart_forecast(band, x_start, x_end) if band is not None else None
file_base = f"ai-capability-{domain}-{as_of:%Y-%m-%d}"
with chart_slot:
    views = {"chart": tr("Kaavio", "Chart"), "table": tr("Taulukko", "Table")}
    with st.container(horizontal=True, vertical_alignment="center"):
        view = st.segmented_control(
            tr("Näkymä", "View"),
            list(views),
            format_func=views.get,
            key="overview_view",
            default="chart",
            required=True,
            label_visibility="collapsed",
        )
        ui.csv_button(
            in_range,
            tr("Lataa mallit (CSV)", "Download models (CSV)"),
            f"{file_base}-models.csv",
            "dl_models",
        )
        if forecast_rows is not None and forecast_rows.height:
            ui.csv_button(
                forecast_rows,
                tr("Lataa ennuste (CSV)", "Download forecast (CSV)"),
                f"{file_base}-forecast.csv",
                "dl_forecast",
            )
max_se = ui.forecast_file().max_theta_se
if view == "chart":
    with chart_slot:
        ui.chart(
            charts.overview(
                scores, band, as_of, x_start=x_start, x_end=x_end, ceiling=ceiling, lang=lang
            ),
            alt=tr(
                "Mallien kyvykkyys julkaisupäivän mukaan, rintama, ennustekaista ja "
                "mitattavuusraja",
                "Model capability by release date, frontier, forecast band and measurability limit",
            ),
            image_name=f"{file_base}-chart",
        )
        st.caption(
            tr(
                "Siniset pisteet ovat rintama: malleja, jotka ylittivät kaikki aiemmin julkaistut. "
                "Vaaleampi kaista on ennusteväli uudelle rintamamallille, tummempi trendin "
                "epävarmuus.",
                "Blue points are the frontier: models that exceeded all previously released ones. "
                "The lighter band is the forecast interval for a new frontier model, the darker "
                "one the uncertainty of the trend.",
            ),
            help=tr(
                "Virhepalkki on ± ennusteen käyttämä SE; Mallit-sivulla on varovaisempi arvio. "
                f"Ennusteesta on jätetty pois mallit, joiden θ-SE > {max_se} "
                "(A18). Napauta pistettä nähdäksesi mallin.",
                "The error bar is ± the SE used by the forecast; the Models page has a more "
                f"cautious estimate. Models with θ SE > {max_se} are left out of the forecast "
                "(A18). Tap a point to see the model.",
            ),
        )
else:
    with chart_slot:
        ui.table(
            in_range.drop("model_id"),
            ["display_name", "release_date", "theta", "is_frontier"],
            "overview_models",
            alt=tr("Kaavion mallit taulukkona", "The chart's models as a table"),
            height=420,
            column_config={
                "display_name": tr("Malli", "Model"),
                "provider": tr("Tarjoaja", "Provider"),
                "release_date": st.column_config.DateColumn(
                    tr("Julkaistu", "Released"), format="YYYY-MM-DD"
                ),
                "theta": st.column_config.NumberColumn("θ", format="%.2f", help=term("theta")),
                "theta_se": st.column_config.NumberColumn(
                    "SE", format="%.2f", help=term("theta_se")
                ),
                "is_frontier": st.column_config.CheckboxColumn(
                    tr("Rintama", "Frontier"), help=term("frontier")
                ),
            },
        )
        st.caption(
            tr(
                f"Ennusteesta on jätetty pois mallit, joiden SE > {max_se:g} (A18).",
                f"Models with SE > {max_se:g} are left out of the forecast (A18).",
            )
        )
        if forecast_rows is not None and forecast_rows.height:
            st.markdown("**" + tr("Trendi ja ennusteväli", "Trend and prediction interval") + "**")
            theta_col = {
                "trend_p50": tr("Trendi (P50)", "Trend (P50)"),
                "trend_p10": tr("Trendin väli P10", "Trend interval P10"),
                "trend_p90": tr("Trendin väli P90", "Trend interval P90"),
                "pred_p10": tr("Ennusteväli P10", "Prediction interval P10"),
                "pred_p90": tr("Ennusteväli P90", "Prediction interval P90"),
            }
            ui.table(
                forecast_rows.sort("date", descending=True),
                ["date", "trend_p50", "pred_p10", "pred_p90"],
                "overview_forecast",
                alt=tr("Kaavion trendi ja ennusteväli", "The chart's trend and forecast interval"),
                height=320,
                column_config={
                    "date": st.column_config.DateColumn(tr("Kuukausi", "Month"), format="YYYY-MM"),
                    **{
                        c: st.column_config.NumberColumn(label, format="%.2f")
                        for c, label in theta_col.items()
                    },
                },
            )
            st.caption(
                tr(
                    "Menneiden kuukausien arvot ovat nykyisen sovituksen välejä, eivät silloin "
                    "tehtyjä ennusteita. Trendin P50 ei ole sama luku kuin mittarin ennusteen P50.",
                    "Values for past months are intervals of the current fit, not forecasts made "
                    "at the time. The trend P50 is not the same figure as the forecast P50 in the "
                    "metric.",
                )
            )

# --- Sanallinen arvio ennusteesta (luvut samasta laskennasta)
if fc:
    st.subheader(tr("Miksi ennuste näyttää tältä?", "Why does the forecast look like this?"))
    why, caveats = assessment.assessment(
        fc, band, it, data.forecast_input(scores, ui.forecast_file(), as_of), as_of, domain, lang
    )
    c_why, c_cav = st.columns(2, border=True)
    c_why.markdown("\n\n".join(why))
    c_cav.markdown("\n\n".join(caveats))

if it and it["references"]:
    with st.expander(
        tr(
            "Mitä ennuste tarkoittaa vertailutesteillä",
            "What the forecast means on reference benchmarks",
        ),  # fmt: skip
        expanded=False,
    ):
        tbl = data.interpretation_table(it, lang)
        pct = {"format": "percent", "min_value": 0.0, "max_value": 1.0}
        months = [h["months"] for h in it["references"][0]["horizons"]]
        ui.table(
            tbl,
            ["name", "current"],
            "reference_scores",
            alt=tr(
                "Odotettu tulos vertailutesteillä nykyrintamalle ja ennusteen P50:lle",
                "Expected score on reference benchmarks for the current frontier and the "
                "forecast P50",
            ),
            column_config={
                "name": tr("Testi", "Benchmark"),
                "best_observed": st.column_config.ProgressColumn(
                    tr("Paras havaittu", "Best observed"),
                    help=tr(
                        "Näkymän ajossa olevien mallien paras tulos (ilman poikkeamia).",
                        "Best score of the models in this view's run (excluding outliers).",
                    ),
                    **pct,
                ),
                "current": st.column_config.ProgressColumn(
                    tr("Nykyrintama (odotettu)", "Current frontier (expected)"),
                    help=tr(
                        "IRT-mallin odotusarvo rintaman θ:lle.",
                        "The IRT model's expected value for the frontier θ.",
                    ),
                    **pct,
                ),
                **{
                    f"h{m}": st.column_config.ProgressColumn(f"+{m} {mo} (P50)", **pct)
                    for m in months
                },
            },
        )
        st.caption(term("reference_score"))
        if warning := data.ceiling_warning(it, lang):
            st.caption(warning)

with st.expander(tr("Rintamamallit taulukkona", "Frontier models as a table")):
    ui.table(
        scores.filter(pl.col("is_frontier")).select(
            "display_name", "provider", "release_date", "theta", "theta_se"
        ),
        ["display_name", "release_date", "theta"],
        "frontier",
        alt=tr("Pareto-rintaman mallit", "Pareto frontier models"),
        column_config={
            "display_name": tr("Malli", "Model"),
            "provider": tr("Tarjoaja", "Provider"),
            "release_date": tr("Julkaistu", "Released"),
            "theta": st.column_config.NumberColumn("θ", format="%.2f", help=term("theta")),
            "theta_se": st.column_config.NumberColumn("SE", format="%.2f", help=term("theta_se")),
        },
    )

# --- Ennusteiden luotettavuus: backtest (A35), toteumat (A30), jäädytetty menetelmä (A34)
st.subheader(tr("Kuinka luotettavia ennusteet ovat?", "How reliable are the forecasts?"))
if domain != "overall":
    st.caption(
        tr(
            "Ennusteiden osuvuutta seurataan vain kokonaiskyvykkyydelle.",
            "The accuracy of the forecasts is tracked only for overall capability.",
        )
    )
else:
    vb = ui.vintage_backtest(token)
    va = (vb or {}).get("result", {}).get("vintage") or {}
    pc = ui.latest_forecasts(token).get("prospective") or {}
    since = data.method_in_use_since(ui.forecast_history(token), METHOD_VERSION)
    c_vintage, c_track, c_method = st.columns(3, border=True)
    with c_vintage:
        st.markdown("**" + tr("Testi vanhalla datalla", "Test with old data") + "**")
        if va:
            st.metric(
                tr("Osui P10–P90-välille", "Fell inside P10–P90"),
                f"{va['mean_origin_share']:.2f}",
                help=term("vintage_backtest"),
            )
            st.caption(
                tr(
                    f"Tavoite 0.80. Mukana vain {va['n_unique_models']} eri mallia, joten ero "
                    "tavoitteeseen voi olla sattumaa.",
                    f"Target 0.80. Only {va['n_unique_models']} distinct models, so the "
                    "difference from the target may be chance.",
                )
            )
        else:
            st.caption(
                tr("Backtestiä ei ole vielä laskettu.", "The backtest has not been run yet.")
            )
    with c_track:
        st.markdown("**" + tr("Etukäteen tehdyt ennusteet", "Forecasts made in advance") + "**")
        if not pc.get("n_pairs"):
            st.metric(
                tr("Tallennettuja viikkoennusteita", "Saved weekly forecasts"),
                pc.get("n_forecasts", 0),
                help=term("prospective"),
            )
            st.caption(
                tr(
                    "Vertailu alkaa kertyä, kun uusia rintamamalleja julkaistaan.",
                    "The comparison starts to accumulate when new frontier models are released.",
                )
            )
        else:
            g2 = st.container(horizontal=True)
            g2.metric(
                tr("Välin sisällä", "Inside the interval"),
                f"{pc['point_balanced_share_inside_p10_p90']:.2f}",
                help=tr(
                    "Osuus P10–P90-välille osuneista, pistekohtaisesti tasapainotettuna. "
                    f"Odotus ≈ 0.80. Kaikista vertailupareista: "
                    f"{pc['pooled_share_inside_p10_p90']:.2f}. ",
                    "Share that fell inside the P10–P90 interval, balanced per point. "
                    f"Expected ≈ 0.80. Over all comparison pairs: "
                    f"{pc['pooled_share_inside_p10_p90']:.2f}. ",
                )
                + term("prospective"),
            )
            g2.metric(
                tr("Keskimääräinen virhe", "Mean error"),
                f"{pc['mean_error_shift_adjusted']:+.2f} θ",
                help=tr(
                    "Toteuma − P50, θ-asteikon siirtymällä korjattuna. Positiivinen = kehitys "
                    f"oli ennustettua nopeampaa. Korjaamaton: {pc['mean_error']:+.2f} θ.",
                    "Outcome − P50, adjusted for shifts of the θ scale. Positive = progress was "
                    f"faster than forecast. Unadjusted: {pc['mean_error']:+.2f} θ.",
                ),
            )
            st.caption(
                tr(
                    f"{pc['n_forecasts']} ennustetta, mutta vasta {pc['n_unique_points']} "
                    "toteutunutta rintamamallia: hyvin epävarma.",
                    f"{pc['n_forecasts']} forecasts, but only {pc['n_unique_points']} realised "
                    "frontier models so far: very uncertain.",
                )
            )
    with c_method:
        st.markdown("**" + tr("Jäädytetty menetelmä", "Frozen method") + "**")
        st.metric(tr("Menetelmäversio", "Method version"), METHOD_VERSION)
        st.caption(
            tr(
                (f"Ensimmäinen ennuste tällä versiolla {since}. " if since else "")
                + f"Ennusteet kirjataan [julkiseen ennustekirjaan]({LEDGER_URL}), eikä niitä "
                "muuteta jälkikäteen.",
                (f"First forecast with this version on {since}. " if since else "")
                + f"Forecasts are recorded in a [public ledger]({LEDGER_URL}) and are not changed "
                "afterwards.",
            )
        )
    ui.page_link("scorecard.py", tr("Katso osumat ja hudit pistekirjasta",
                                    "See the hits and misses in the scorecard"),
                 icon=":material/scoreboard:")  # fmt: skip
    with st.expander(tr("Miten luotettavuutta mitataan", "How reliability is measured")):
        if va:
            cutoffs = [o["cutoff"] for o in vb["result"]["origins"] if o.get("status") == "ok"]
            st.markdown(
                tr(
                    f"**Testi vanhalla datalla.** {va['n_origins']} lähtöpäivää "
                    f"({min(cutoffs)} – {max(cutoffs)}). Jokaiselle sovitettiin IRT ja ennuste "
                    "uudelleen vain niillä tuloksilla, jotka olivat silloin Epochin datapaketissa "
                    "(muut tiedot nykyisestä datasta), ja ennustetta verrattiin "
                    f"{vb['result']['holdout_months']} kk:n sisällä julkaistuihin "
                    f"rintamamalleihin. Vertailupareja on {va['n_points']}. Laskettu "
                    f"{vb['created_at']:%Y-%m-%d}; päivittyy viikkoajossa.",
                    f"**Test with old data.** {va['n_origins']} origin dates "
                    f"({min(cutoffs)} – {max(cutoffs)}). For each, the IRT model and the forecast "
                    "were refitted using only the results that were in Epoch's data package at "
                    "the time (other information from the current data), and the forecast was "
                    "compared with frontier models released within "
                    f"{vb['result']['holdout_months']} months. There are {va['n_points']} "
                    f"comparison pairs. Computed {vb['created_at']:%Y-%m-%d}; refreshed by the "
                    "weekly update.",
                )
            )
        st.markdown(
            tr(
                "**Etukäteen tehdyt ennusteet.** Seuranta alkoi 2026-11-19. Peräkkäiset "
                "ennusteet arvioivat samoja malleja, joten luvut ovat pitkään hyvin epävarmoja. "
                "Ennen 2026-12-22 tehdyt ennusteet on lisätty ennustekirjaan jälkikäteen, eikä "
                "kirja todista, että ne tehtiin etukäteen.",
                "**Forecasts made in advance.** Tracking started on 2026-11-19. Consecutive "
                "forecasts are evaluated on the same models, so the figures will remain very "
                "uncertain for a long time. Forecasts made before 2026-12-22 were added to the "
                "ledger afterwards, and the ledger does not prove that they were made in advance.",
            )
        )
        st.markdown(
            tr(
                "**Jäädytetty menetelmä.** Ennuste tallennetaan joka viikko versionumeroineen, "
                "ja menetelmää muutetaan vain uutena versiona. Toteumat arvioidaan kuitenkin "
                "nykyisen IRT-ajon θ:lla, joka ei kuulu menetelmäversioon ja tarkentuu datan "
                "karttuessa.",
                "**Frozen method.** A forecast is saved every week with its version number, and "
                "the method is changed only as a new version. Outcomes are, however, evaluated "
                "with the θ of the current IRT run, which is not part of the method version and "
                "is refined as data accumulates.",
            )
        )

# --- Mitä muuta sivustolla voi tehdä
st.subheader(tr("Tutki itse", "Explore"))
e_cmp, e_sim = st.columns(2, border=True)
with e_cmp:
    st.markdown(
        tr(
            "Onko kahden mallin ero todellinen vai mittausepävarmuutta?",
            "Is the gap between two models real or measurement uncertainty?",
        )
    )
    ui.page_link("models.py", tr("Vertaa malleja", "Compare models"),
                 icon=":material/compare_arrows:")  # fmt: skip
with e_sim:
    st.markdown(
        tr(
            "Miten tulos muuttuu, jos jätät osan testeistä pois tai painotat niitä toisin?",
            "How does the result change if you leave out some benchmarks or reweight them?",
        )
    )
    ui.page_link("simulator.py", tr("Avaa simulaattori", "Open the simulator"),
                 icon=":material/tune:")  # fmt: skip

ui.license_note()
