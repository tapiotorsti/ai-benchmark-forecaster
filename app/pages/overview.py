"""Sivu 1 (etusivu): vastaus ylimpänä (rintama nyt ja +12 kk), ennusteiden luotettavuus
(jäädytetty menetelmä A34, toteumat A30, ajankohtaan sidottu backtest A35), nostot
simulaattoriin ja mallivertailuun, sitten θ ajan funktiona, rintama ja ennustekaista."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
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
        help=f"{term('p50_interval')} "
        + tr("Tällä horisontilla", "At this horizon")
        + f" P10–P90 {p[0]:.2f}–{p[2]:.2f}.",
    )
    grid.metric(tr("Rintamapisteitä", "Frontier points"), fc["n_frontier"], help=term("n_frontier"))
    sb = fc.get("selection_bias") or {}
    if sb.get("status") == "ok":
        b12 = sb["horizon_bias"].get(h12["months"])
        st.caption(
            tr(
                f"Todellisen kyvykkyyden ennuste (+{h12['months']} kk, rintamavalinnan harha "
                f"korjattu, A31): P50 θ {p[1] - b12:.2f} (harha {b12:+.2f} θ). Nykyrintaman "
                f"huipun harha {sb['current_frontier_bias']:+.2f} θ.",
                f"Forecast of true capability (+{h12['months']} mo, frontier selection bias "
                f"corrected, A31): P50 θ {p[1] - b12:.2f} (bias {b12:+.2f} θ). Bias of the "
                f"current frontier peak {sb['current_frontier_bias']:+.2f} θ.",
            ),
            help=term("selection_bias"),
        )
    if warning := data.ceiling_warning(it, lang):
        st.warning(warning, icon=":material/warning:")
else:
    it = None
    st.info(
        tr(
            "Tälle osa-alueelle ei voi laskea ennustetta: rintamassa on liian vähän pisteitä.",
            "No forecast can be computed for this domain: the frontier has too few points.",
        )
    )

# --- Ennusteiden luotettavuus: jäädytetty menetelmä (A34), toteumat (A30), backtest (A35)
st.subheader(
    tr("Kuinka luotettavia ennusteet ovat?", "How reliable are the forecasts?"),
    help=term("prospective"),
)
c_method, c_track, c_vintage = st.columns(3, border=True)
with c_method:
    st.markdown("**" + tr("Jäädytetty menetelmä", "Frozen method") + "**")
    since = data.method_in_use_since(ui.forecast_history(token), METHOD_VERSION)
    since_fi = f", ensimmäinen tallennettu ennuste {since}" if since else ""
    since_en = f", first saved forecast on {since}" if since else ""
    st.markdown(
        tr(
            f"Menetelmäversio {METHOD_VERSION}{since_fi}. Ennuste tallennetaan joka viikko "
            "versionumeroineen, eikä sitä muuteta jälkikäteen. Menetelmää muutetaan vain uutena "
            "versiona. Toteumat arvioidaan kuitenkin nykyisen IRT-ajon θ:lla, joka ei kuulu "
            "menetelmäversioon ja tarkentuu datan karttuessa.",
            f"Method version {METHOD_VERSION}{since_en}. A forecast is saved every week with "
            "its version number and is not changed afterwards. The method is changed only as a "
            "new version. Outcomes are, however, evaluated with the θ of the current IRT run, "
            "which is not part of the method version and is refined as data accumulates.",
        )
    )

with c_track:
    st.markdown("**" + tr("Etukäteen tehdyt ennusteet", "Forecasts made in advance") + "**")
    pc = ui.latest_forecasts(token).get("prospective") if domain == "overall" else None
    if domain != "overall":
        st.caption(
            tr(
                "Seuranta tehdään vain kokonaiskyvykkyyden ennusteelle.",
                "Tracking is done only for the overall capability forecast.",
            )
        )
    elif not pc or not pc.get("n_pairs"):
        n = pc.get("n_forecasts", 0) if pc else 0
        st.metric(tr("Tallennettuja viikkoennusteita", "Saved weekly forecasts"), n)
        st.caption(
            tr(
                "Vertailu alkaa kertyä, kun niiden jälkeen julkaistaan uusia rintamamalleja "
                "(seuranta alkoi 2026-11-19).",
                "The comparison starts to accumulate when new frontier models are released "
                "after them (tracking started on 2026-11-19).",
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
                f"{pc['pooled_share_inside_p10_p90']:.2f}.",
                "Share that fell inside the P10–P90 interval, balanced per point. "
                f"Expected ≈ 0.80. Over all comparison pairs: "
                f"{pc['pooled_share_inside_p10_p90']:.2f}.",
            ),
        )
        g2.metric(
            tr("Keskimääräinen virhe", "Mean error"),
            f"{pc['mean_error_shift_adjusted']:+.2f} θ",
            help=tr(
                "Toteuma − P50, θ-asteikon siirtymällä korjattuna. Positiivinen = kehitys oli "
                f"ennustettua nopeampaa. Korjaamaton: {pc['mean_error']:+.2f} θ.",
                "Outcome − P50, adjusted for shifts of the θ scale. Positive = progress was "
                f"faster than forecast. Unadjusted: {pc['mean_error']:+.2f} θ.",
            ),
        )
        st.caption(
            tr(
                f"{pc['n_forecasts']} viikkoennustetta, {pc['n_unique_points']} toteutunutta "
                "rintamamallia. Peräkkäiset ennusteet arvioivat samoja malleja, joten luvut "
                "ovat pitkään hyvin epävarmoja.",
                f"{pc['n_forecasts']} weekly forecasts, {pc['n_unique_points']} realised "
                "frontier models. Consecutive forecasts are evaluated on the same models, so "
                "the figures will remain very uncertain for a long time.",
            )
        )
    if domain == "overall":
        st.caption(
            tr(
                f"Tallennetut ennusteet kirjataan [julkiseen ennustekirjaan]({LEDGER_URL}), johon "
                "vain lisätään. Ennen 2026-12-22 tehdyt on lisätty jälkikäteen, eikä kirja "
                "todista, että ne tehtiin etukäteen.",
                f"Saved forecasts are recorded in a [public forecast ledger]({LEDGER_URL}) that is "
                "only added to. Those made before 2026-12-22 were added afterwards, and the "
                "ledger does not prove that they were made in advance.",
            )
        )

with c_vintage:
    st.markdown("**" + tr("Backtest silloisella datalla", "Backtest with the data of the time")
                + "**")  # fmt: skip
    vb = ui.vintage_backtest(token) if domain == "overall" else None
    va = (vb or {}).get("result", {}).get("vintage") or {}
    if domain != "overall":
        st.caption(
            tr(
                "Backtest on laskettu vain kokonaiskyvykkyyden ennusteelle.",
                "The backtest covers only the overall capability forecast.",
            )
        )
    elif not va:
        st.caption(tr("Backtestiä ei ole vielä laskettu.", "The backtest has not been run yet."))
    else:
        cutoffs = [o["cutoff"] for o in vb["result"]["origins"] if o.get("status") == "ok"]
        st.metric(
            tr("Osui P10–P90-välille", "Fell inside P10–P90"),
            f"{va['mean_origin_share']:.2f}",
            help=term("vintage_backtest"),
        )
        st.caption(
            tr(
                f"{va['n_origins']} lähtöpäivää ({min(cutoffs)} – {max(cutoffs)}). Jokaiselle "
                "sovitettiin IRT ja ennuste uudelleen vain niillä tuloksilla, jotka olivat silloin "
                "Epochin datapaketissa (muut tiedot nykyisestä datasta), ja "
                f"ennustetta verrattiin {vb['result']['holdout_months']} kk:n sisällä "
                f"julkaistuihin rintamamalleihin. Odotus 0.80. Vertailupareja {va['n_points']}, "
                f"mutta eri malleja vain {va['n_unique_models']}, joten ero odotukseen voi olla "
                f"sattumaa. Laskettu {vb['created_at']:%Y-%m-%d}; päivittyy viikkoajossa.",
                f"{va['n_origins']} origin dates ({min(cutoffs)} – {max(cutoffs)}). For each, the "
                "IRT model and the forecast were refitted using only the results that were in "
                "Epoch's data package at the time (other information from the current data), and "
                "the forecast was compared with frontier models released within "
                f"{vb['result']['holdout_months']} months. Expected 0.80. "
                f"{va['n_points']} comparison pairs, but only {va['n_unique_models']} distinct "
                "models, so the difference from the expectation may be chance. Computed "
                f"{vb['created_at']:%Y-%m-%d}; refreshed by the weekly update.",
            )
        )

# --- Nostot: mitä muuta sivustolla voi tehdä
st.subheader(tr("Tutki itse", "Explore"))
e_sim, e_cmp = st.columns(2, border=True)
with e_sim:
    st.markdown("**" + tr("Simulaattori", "Simulator") + "**")
    st.markdown(
        tr(
            "Muuta benchmarkien painoja tai jätä riskialttiit testit pois ja sovita IRT "
            "uudelleen. Näet, miten mallien kyvykkyys ja rintaman vauhti muuttuvat.",
            "Change the benchmark weights or leave out risky benchmarks and refit the IRT "
            "model. See how model capabilities and the pace of the frontier change.",
        )
    )
    ui.page_link("simulator.py", tr("Avaa simulaattori", "Open the simulator"),
                 icon=":material/tune:")  # fmt: skip
with e_cmp:
    st.markdown("**" + tr("Mallien vertailu", "Model comparison") + "**")
    st.markdown(
        tr(
            "Onko kahden mallin ero todellinen vai mittausepävarmuutta? Mallit-sivu näyttää "
            "tasoryhmät, sijoitusvälit ja kahden mallin vertailun.",
            "Is the gap between two models real or measurement uncertainty? The Models page "
            "shows tiers, rank intervals and a pairwise comparison.",
        )
    )
    ui.page_link("models.py", tr("Vertaa malleja", "Compare models"),
                 icon=":material/compare_arrows:")  # fmt: skip

st.subheader(tr("Kyvykkyys ajan funktiona", "Capability over time"))
first = scores["release_date"].min()
last = band["date"].max() if band is not None and band.height else as_of
default_start = max(first, add_months(ui.forecast_file().fit_start, -6))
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
ui.chart(
    charts.overview(scores, band, as_of, x_start=x_start, x_end=x_end, ceiling=ceiling, lang=lang),
    alt=tr(
        "Mallien kyvykkyys julkaisupäivän mukaan, rintama, ennustekaista ja mitattavuusraja",
        "Model capability by release date, frontier, forecast band and measurability limit",
    ),
)
max_se = ui.forecast_file().max_theta_se
st.caption(
    tr(
        "Siniset pisteet = Pareto-rintama (malli ylitti kaikki aiemmin julkaistut, A11), "
        "virhepalkki ± SE. Tummempi kaista = trendin epävarmuus, vaaleampi pisteviivareunainen = "
        "väli yksittäiselle tulevalle rintamamallille. Napauta pistettä nähdäksesi mallin. "
        f"Ennusteesta on jätetty pois mallit, joiden θ-SE > {max_se} (A18).",
        "Blue points = Pareto frontier (the model exceeded all previously released ones, A11), "
        "error bar ± SE. Darker band = trend uncertainty, lighter band with dotted edges = "
        "interval for a single future frontier model. Tap a point to see the model. "
        f"Models with θ SE > {max_se} are left out of the forecast (A18).",
    )
)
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

ui.license_note()
