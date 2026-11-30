"""Sivu 2: mallien θ ja SE; mallikohtainen havaittu vs. ennustettu benchmarkeittain."""

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
from forecaster.dashboard.guide import term

st.title("Mallit")
ui.page_guide("models")
token = ui.require_db()
run_id = ui.overall_run(token)
max_se = ui.forecast_file().max_theta_se
# 2.4: heikosti määrätyt mallit merkitään (sensurointi ei auttaisi: SE johtuu vähistä tuloksista)
models = ui.models(token, run_id, "overall").with_columns(
    uncertain=pl.col("theta_se").fill_null(0.0) > max_se
)
cmp = ui.comparison(token, run_id)
models = data.with_comparison(
    models, cmp, ui.observations(token, exclude_outliers=True), ui.benchmark_params(token, run_id)
)

q = st.text_input("Hae mallia", placeholder="esim. claude, gpt-5, llama")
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
        "theta_se",
        "tier",
        "rank",
        "uncertain",
        "n_benchmarks",
        "n_domains",
        "is_open_weights",
    ),
    ["display_name", "theta", "theta_se", "tier", "rank"],
    "models",
    alt="Mallien kyvykkyys ja keskivirhe",
    height=360,
    column_config={
        "display_name": "Malli",
        "provider": "Tarjoaja",
        "release_date": "Julkaistu",
        "theta": st.column_config.NumberColumn("θ", format="%.2f", help=term("theta")),
        "theta_se": st.column_config.NumberColumn("SE", format="%.2f", help=term("theta_se")),
        "tier": st.column_config.NumberColumn("Ryhmä", help=term("tier")),
        "rank": st.column_config.TextColumn("Sijaväli", help=term("rank_interval")),
        "uncertain": st.column_config.CheckboxColumn("Epävarma", help=term("uncertain")),
        "n_benchmarks": "Benchmarkeja",
        "n_domains": st.column_config.NumberColumn("Osa-alueita", help=term("n_domains")),
        "is_open_weights": "Avoimet painot",
    },
)
st.caption(
    f"{shown.height} / {models.height} mallia, järjestetty θ:n mukaan. "
    f"Epävarmoja (SE > {max_se:g}): {int(models['uncertain'].sum())}."
)
if cmp is None:
    st.caption(
        "Ryhmiä ja sijavälejä ei näytetä: ajolle ei ole tallennettu kovarianssia (tai se ei "
        "vastaa ajon malleja), ajo ei konvergoinut tai vertailtavia malleja on alle kaksi."
    )
else:
    st.caption(
        f"Ryhmissä ja sijaväleissä on {len(cmp.result.model_ids)} mallia. Pois on jätetty "
        f"{cmp.n_single_domain}, joiden tulokset ovat yhdeltä osa-alueelta, ja "
        f"{cmp.n_high_se}, joiden klusterirobusti keskivirhe (CR3) on yli {max_se:g}."
    )

if cmp is not None:
    st.subheader("Kahden mallin ero", help=term("pairwise"))
    label = dict(models.select("model_id", "display_name").iter_rows())
    ids = cmp.result.model_ids

    def shown_name(m: str) -> str:
        return label.get(m, m)

    c1, c2 = st.columns(2)
    first = c1.selectbox("Ensimmäinen malli", ids, index=0, format_func=shown_name, key="pair_a")
    second = c2.selectbox("Toinen malli", ids, index=1, format_func=shown_name, key="pair_b")
    if first == second:
        st.info("Valitse kaksi eri mallia.")
    else:
        st.text(data.pair_text(cmp, first, second, label))
    st.caption(
        "Todennäköisyys koskee θ:aa yhdellä asteikolla, ja sitä on testattu simulaatiolla vain "
        "30 korkeimman mallin joukossa."
    )

st.subheader("Mallikohtainen näkymä")
names = dict(zip(models["display_name"], models["model_id"], strict=True))
default = shown["display_name"][0] if shown.height else models["display_name"][0]
pick = st.selectbox("Malli", list(names), index=list(names).index(default))
mid = names[pick]
row = models.filter(pl.col("model_id") == mid).row(0, named=True)
detail = data.model_detail(
    mid,
    row["theta"],
    ui.benchmark_params(token, run_id),
    ui.observations(token, exclude_outliers=False),
    ui.outliers(token),
)
if row["uncertain"]:
    n_obs = int(detail["y_obs"].is_not_null().sum())
    st.warning(
        f"θ on heikosti määrätty (SE {row['theta_se']:.2f} > {max_se:g}). Mallilla on "
        f"{n_obs} tulosta, joten θ:n arvoa ja järjestystä muihin malleihin ei kannata tulkita "
        "tarkasti. Malli on jätetty pois ennusteista (A18).",
        title="Epävarma kyvykkyys",
    )
grid = ui.metrics_grid()
se_text = f"SE {row['theta_se']:.2f}. " if row["theta_se"] else ""
grid.metric("θ", f"{row['theta']:.2f}", help=se_text + term("theta"))
grid.metric("Havaittuja benchmarkeja", int(detail["y_obs"].is_not_null().sum()))
rmse = detail.filter(pl.col("residual").is_not_null() & ~pl.col("is_outlier"))["residual"]
grid.metric(
    "Jäännösten RMSE",
    f"{(rmse.pow(2).mean() ** 0.5):.3f}" if rmse.len() else "–",
    help=term("rmse"),
)
ui.chart(
    charts.model_detail(detail, f"{pick}: havaittu ja ennustettu tulos"),
    alt="Valitun mallin havaittu ja ennustettu tulos benchmarkeittain",
)
st.caption(
    "Benchmarkit vaikeusjärjestyksessä (b). Ennuste = c + (1 − c)·σ(a(θ − b)). "
    "Ennuste näytetään myös benchmarkeille, joilla mallia ei ole testattu."
)
with st.expander("Taulukko"):
    ui.table(
        detail.select("name", "domain", "y_obs", "y_pred", "residual", "is_outlier"),
        ["name", "y_obs", "y_pred"],
        "model_detail",
        alt="Valitun mallin havaitut ja ennustetut tulokset benchmarkeittain",
        column_config={
            "name": "Benchmark",
            "domain": "Osa-alue",
            "y_obs": st.column_config.NumberColumn("Havaittu", format="%.2f"),
            "y_pred": st.column_config.NumberColumn("Ennuste", format="%.2f"),
            "residual": st.column_config.NumberColumn(
                "Jäännös", format="%+.2f", help=term("residual")
            ),
            "is_outlier": st.column_config.CheckboxColumn("Poikkeama", help=term("outliers")),
        },
    )
ui.license_note()
