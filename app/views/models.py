"""Sivu 2: mallien θ ja SE; mallikohtainen havaittu vs. ennustettu benchmarkeittain."""

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
from forecaster.dashboard.ui import term, tr
from forecaster.ledger import LEDGER_URL

lang = ui.lang()
st.title(tr("Mallit", "Models"))
ui.page_guide("models")
token = ui.require_db()
run_id = ui.overall_run(token)
max_se = ui.forecast_file().max_theta_se
# 2.4: heikosti määrätyt mallit merkitään (sensurointi ei auttaisi: SE johtuu vähistä tuloksista)
models, cautious = ui.models_with_cautious_se(token, run_id)
models = models.with_columns(uncertain=pl.col("theta_se").fill_null(0.0) > max_se)
cmp = ui.comparison(token, run_id)
models = data.with_comparison(
    models, cmp, ui.observations(token, exclude_outliers=True), ui.benchmark_params(token, run_id)
)

q = st.text_input(
    tr("Hae mallia", "Search models"),
    placeholder=tr("esim. claude, gpt-5, llama", "e.g. claude, gpt-5, llama"),
)
shown = models
if q:
    shown = models.filter(
        pl.col("display_name").str.to_lowercase().str.contains(q.lower(), literal=True)
        | pl.col("provider").str.to_lowercase().str.contains(q.lower(), literal=True)
    )
ui.table(
    shown.select(
        "display_name",
        "provider",
        "release_date",
        "theta",
        "shown_se",
        "tier",
        "rank",
        "uncertain",
        "n_benchmarks",
        "n_domains",
        "is_open_weights",
    ),
    ["display_name", "theta", "shown_se", "tier", "rank"],
    "models",
    alt=tr("Mallien kyvykkyys ja keskivirhe", "Model capability and standard error"),
    height=360,
    column_config={
        "display_name": tr("Malli", "Model"),
        "provider": tr("Tarjoaja", "Provider"),
        "release_date": tr("Julkaistu", "Released"),
        # kiinteä leveys: automaattisella leveydellä θ-otsikko katkesi puhelimella
        "theta": st.column_config.NumberColumn(
            "θ", format="%.2f", help=term("theta"), width="small"
        ),
        "shown_se": st.column_config.NumberColumn(
            "SE",
            format="%.2f",
            help=term("cautious_se" if cautious else "theta_se"),
            width="small",
        ),
        "tier": st.column_config.NumberColumn(tr("Ryhmä", "Tier"), help=term("tier")),
        "rank": st.column_config.TextColumn(
            tr("Sijaväli", "Rank interval"), help=term("rank_interval")
        ),
        "uncertain": st.column_config.CheckboxColumn(
            tr("Epävarma", "Uncertain"), help=term("uncertain")
        ),
        "n_benchmarks": tr("Benchmarkeja", "Benchmarks"),
        "n_domains": st.column_config.NumberColumn(
            tr("Osa-alueita", "Domains"), help=term("n_domains")
        ),
        "is_open_weights": tr("Avoimet painot", "Open weights"),
    },
)
n_unc = int(models["uncertain"].sum())
st.caption(
    tr(
        f"{shown.height} / {models.height} mallia, järjestetty θ:n mukaan. "
        f"Pois ennusteista jätettyjä (ennusteen oma SE > {max_se:g}): {n_unc}.",
        f"{shown.height} / {models.height} models, sorted by θ. "
        f"Left out of the forecasts (the forecast's own SE > {max_se:g}): {n_unc}.",
    )
)
if cautious:
    st.caption(
        tr(
            "SE on varovainen arvio: siinä on mukana saman osa-alueen testien yhteinen poikkeama. "
            "Ennuste käyttää toista, yleensä pienempää keskivirhettä.",
            "SE is a cautious estimate: it includes the deviation shared by tests in the same "
            "domain. The forecast uses a different, usually smaller standard error.",
        )
    )
if cmp is None:
    st.caption(
        tr(
            "Ryhmiä ja sijavälejä ei näytetä: ajolle ei ole tallennettu kovarianssia (tai se ei "
            "vastaa ajon malleja), ajo ei konvergoinut tai vertailtavia malleja on alle kaksi.",
            "Tiers and rank intervals are not shown: no covariance has been saved for the run "
            "(or it does not match the run's models), the run did not converge, or there are "
            "fewer than two models to compare.",
        )
    )
else:
    n_cmp = len(cmp.result.model_ids)
    st.caption(
        tr(
            f"Ryhmissä ja sijaväleissä on {n_cmp} mallia. Pois on jätetty "
            f"{cmp.n_single_domain}, joiden tulokset ovat yhdeltä osa-alueelta, ja "
            f"{cmp.n_high_se}, joiden klusterirobusti keskivirhe (CR3) on yli {max_se:g}.",
            f"The tiers and rank intervals include {n_cmp} models. Left out are "
            f"{cmp.n_single_domain} whose results come from a single domain and "
            f"{cmp.n_high_se} whose cluster-robust standard error (CR3) exceeds {max_se:g}.",
        )
    )

if cmp is not None:
    st.subheader(tr("Kahden mallin ero", "Difference between two models"), help=term("pairwise"))
    label = dict(models.select("model_id", "display_name").iter_rows())
    ids = cmp.result.model_ids

    def shown_name(m: str) -> str:
        return label.get(m, m)

    c1, c2 = st.columns(2)
    first = c1.selectbox(
        tr("Ensimmäinen malli", "First model"), ids, index=0, format_func=shown_name, key="pair_a"
    )
    second = c2.selectbox(
        tr("Toinen malli", "Second model"), ids, index=1, format_func=shown_name, key="pair_b"
    )
    if first == second:
        st.info(tr("Valitse kaksi eri mallia.", "Select two different models."))
    else:
        st.text(data.pair_text(cmp, first, second, label, lang))
    st.caption(
        tr(
            "Todennäköisyys koskee θ:aa yhdellä asteikolla, ja sitä on testattu simulaatiolla "
            "vain 30 korkeimman mallin joukossa.",
            "The probability concerns θ on a single scale, and it has been tested by simulation "
            "only among the 30 highest models.",
        )
    )

st.subheader(tr("Mallikohtainen näkymä", "Per-model view"))
names = dict(zip(models["display_name"], models["model_id"], strict=True))
default = shown["display_name"][0] if shown.height else models["display_name"][0]
pick = st.selectbox(tr("Malli", "Model"), list(names), index=list(names).index(default))
mid = names[pick]
ui.page_link("model.py", tr("Avaa mallin tiedot ja hinnat", "Open the model's details and prices"),
             ":material/manage_search:", {"model": pick})  # fmt: skip
row = models.filter(pl.col("model_id") == mid).row(0, named=True)
detail = data.model_detail(
    mid,
    row["theta"],
    ui.benchmark_params(token, run_id),
    ui.observations(token, exclude_outliers=False),
    ui.outliers(token),
)
results = ui.result_forecasts(token, run_id)
detail = data.with_result_bands(detail, results, mid)
if row["uncertain"]:
    n_obs = int(detail["y_obs"].is_not_null().sum())
    st.warning(
        tr(
            f"θ on heikosti määrätty (ennusteen oma SE {row['theta_se']:.2f} > {max_se:g}). "
            f"Mallilla on {n_obs} tulosta, joten θ:n arvoa ja järjestystä muihin malleihin "
            "ei kannata tulkita tarkasti. Malli on jätetty pois ennusteista (A18).",
            f"θ is poorly determined (the forecast's own SE {row['theta_se']:.2f} > "
            f"{max_se:g}). The model has {n_obs} results, so its θ and its order "
            "relative to other models should not be read precisely. "
            "The model is left out of the forecasts (A18).",
        ),
        title=tr("Epävarma kyvykkyys", "Uncertain capability"),
    )
grid = ui.metrics_grid()
se_text = f"SE {row['shown_se']:.2f}. " if row["shown_se"] else ""
grid.metric("θ", f"{row['theta']:.2f}", help=se_text + term("theta"))
grid.metric(
    tr("Havaittuja benchmarkeja", "Observed benchmarks"), int(detail["y_obs"].is_not_null().sum())
)
rmse = detail.filter(pl.col("residual").is_not_null() & ~pl.col("is_outlier"))["residual"]
grid.metric(
    tr("Jäännösten RMSE", "Residual RMSE"),
    f"{(rmse.pow(2).mean() ** 0.5):.3f}" if rmse.len() else "–",
    help=term("rmse"),
)
ui.chart(
    charts.model_detail(
        detail,
        f"{pick}: " + tr("havaittu ja ennustettu tulos", "observed and predicted score"),
        lang,
    ),
    alt=tr(
        "Valitun mallin havaittu ja ennustettu tulos benchmarkeittain",
        "Observed and predicted score of the selected model by benchmark",
    ),
)
st.caption(
    tr(
        "Benchmarkit vaikeusjärjestyksessä (b). Ennuste = c + (1 − c)·σ(a(θ − b)). "
        "Ennuste näytetään myös benchmarkeille, joilla mallia ei ole testattu.",
        "Benchmarks in order of difficulty (b). Prediction = c + (1 − c)·σ(a(θ − b)). "
        "The prediction is also shown for benchmarks on which the model has not been tested.",
    )
)
if results and detail["p10"].is_not_null().any():
    v = results["validation"]
    share = f"{100 * v['coverage']:.0f}"
    lo, hi = (f"{100 * x:.0f}" for x in v["coverage_ci_two_way"])
    st.caption(
        tr(
            "Pystyviiva on 80 %:n ennusteväli testille, josta mallilla ei vielä ole tulosta. "
            f"Vanhoilla datapaketeilla tehdyssä kokeessa välille osui {share} % myöhemmin "
            f"ilmestyneistä tuloksista ({v['n']} tulosta, {v['n_models']} mallia; "
            f"luvun 90 %:n epävarmuusväli {lo}–{hi} %). Luku ei kerro "
            "testeistä, joita ei koskaan ajeta. Ennusteet kirjataan "
            f"[julkiseen ennustekirjaan]({LEDGER_URL}).",
            "A vertical line is the 80% forecast interval for a test on which the model has no "
            f"result yet. In a trial on old data packages, the interval contained {share}% of the "
            f"results that appeared later ({v['n']} results, {v['n_models']} models; "
            f"90% uncertainty interval {lo}–{hi}%). The figure "
            "says nothing about tests that are never run. The forecasts are recorded in the "
            f"[public forecast ledger]({LEDGER_URL}).",
        )
    )
elif results:
    st.caption(
        tr(
            "Ennusteväli lasketaan vain malleille, jotka on julkaistu enintään 12 kk sitten ja "
            f"joiden ennusteessa käytettävä SE on enintään {max_se:g}, ja vain "
            "testeille, joista tulos puuttuu.",
            "A forecast interval is computed only for models released in the past 12 months whose "
            f"SE in the forecast is at most {max_se:g}, and only for tests without a result.",
        )
    )
with st.expander(tr("Taulukko", "Table")):
    ui.table(
        detail.select("name", "domain", "y_obs", "y_pred", "p10", "p90", "residual", "is_outlier"),
        ["name", "y_obs", "y_pred"],
        "model_detail",
        alt=tr(
            "Valitun mallin havaitut ja ennustetut tulokset benchmarkeittain",
            "Observed and predicted scores of the selected model by benchmark",
        ),
        column_config={
            "name": "Benchmark",
            "domain": tr("Osa-alue", "Domain"),
            "y_obs": st.column_config.NumberColumn(tr("Havaittu", "Observed"), format="%.2f"),
            "y_pred": st.column_config.NumberColumn(tr("Ennuste", "Predicted"), format="%.2f"),
            "p10": st.column_config.NumberColumn("P10", format="%.2f"),
            "p90": st.column_config.NumberColumn("P90", format="%.2f"),
            "residual": st.column_config.NumberColumn(
                tr("Jäännös", "Residual"), format="%+.2f", help=term("residual")
            ),
            "is_outlier": st.column_config.CheckboxColumn(
                tr("Poikkeama", "Outlier"), help=term("outliers")
            ),
        },
    )
ui.license_note()
