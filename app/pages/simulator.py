"""Sivu 5: benchmarkien painot ja kontaminaatiosuodatus → IRT uudelleen (välimuisti painojen
hashilla). Tallennettuun ajoon ei kosketa: tulos on vain tässä näkymässä."""

import time

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
from forecaster.dashboard.ui import tr

lang = ui.lang()
st.title(tr("Simulaattori", "Simulator"))
st.markdown(
    tr(
        "Säädä benchmarkien painoja tai jätä riskialttiit testit pois ja sovita IRT uudelleen. "
        "Tulosta verrataan tallennettuun ajoon. Tietokantaan ei kirjoiteta.",
        "Adjust benchmark weights or leave out risky benchmarks and refit IRT. The result is "
        "compared with the saved run. Nothing is written to the database.",
    )
)
ui.page_guide("simulator")
ui.license_note()  # ennen st.stop()-kohtia: näkyy myös ennen uudelleensovitusta
token = ui.require_db()
run_id = ui.overall_run(token)
models = ui.models(token, run_id, "overall")
params = ui.benchmark_params(token, run_id)

risk_label = {
    "high": tr("korkea", "high"),
    "medium": tr("keskitaso", "medium"),
    "low": tr("matala", "low"),
}
c1, c2 = st.columns(2)
drop = c1.multiselect(
    tr("Jätä pois kontaminaatioriskiltään", "Leave out by contamination risk"),
    ["high", "medium", "low"],
    format_func=risk_label.get,
)
excl = c2.checkbox(
    tr(
        "Poista liputetut poikkeamat (kuten tuotantoajo)",
        "Remove flagged outliers (as in the production run)",
    ),
    value=True,
)

st.markdown(
    tr(
        "**Painot** (0 = benchmark pois; oletus konfiguraatiosta)",
        "**Weights** (0 = benchmark left out; default from the configuration)",
    )
)
edited = ui.table(
    params.select("benchmark_id", "name", "domain", "contamination_risk", "weight"),
    ["name", "weight"],
    "sim_weights",
    alt=tr("Benchmarkien painot simulaatiota varten", "Benchmark weights for the simulation"),
    editor=True,
    height=300,
    disabled=["benchmark_id", "name", "domain", "contamination_risk"],
    column_config={
        "name": "Benchmark",
        "domain": tr("Osa-alue", "Domain"),
        "contamination_risk": tr("Kontaminaatioriski", "Contamination risk"),
        "weight": st.column_config.NumberColumn(
            tr("Paino", "Weight"), min_value=0.0, max_value=10.0, step=0.1
        ),
    },
)
weights = {b: float(w) for b, w in zip(edited["benchmark_id"], edited["weight"], strict=True)}
defaults = dict(params.select("benchmark_id", "weight").iter_rows())
changed = {b: w for b, w in weights.items() if abs(w - defaults[b]) > 1e-9}
settings = data.SimSettings(
    weights=changed, drop_contamination=frozenset(drop), exclude_outliers=excl
)

if not st.button(tr("Sovita uudelleen", "Refit"), type="primary"):
    st.caption(
        tr(
            f"{len(changed)} painoa muutettu, {len(drop)} riskitasoa pois. "
            "Sovitus kestää noin 10–20 s; sama säätö haetaan välimuistista heti.",
            f"{len(changed)} weights changed, {len(drop)} risk levels left out. "
            "The fit takes about 10–20 s; the same settings are fetched from the cache at once.",
        )
    )
    st.stop()

t0 = time.perf_counter()
with st.spinner(tr("Sovitetaan IRT:tä…", "Fitting IRT…")):
    try:
        res, n_obs = ui.simulate(token, settings.key(), settings)
    except data.NoObservationsError:
        st.error(
            tr(
                "Säätöjen ja karsinnan jälkeen ei jäänyt havaintoja. Palauta painoja tai jätä "
                "vähemmän testejä pois.",
                "No observations are left after the adjustments and pruning. Restore some "
                "weights or leave out fewer benchmarks.",
            )
        )
        st.stop()
    except ValueError as exc:
        st.error(tr(f"Sovitus epäonnistui: {exc}", "The fit failed."))
        st.stop()
elapsed = time.perf_counter() - t0

cmp = data.compare_runs(models.select("model_id", "display_name", "release_date", "theta"), res)
fit_start = ui.forecast_file().fit_start
base_slope = data.frontier_slope(models, fit_start)
sim_scores = cmp.filter(pl.col("theta_sim").is_not_null()).select(
    "model_id", "release_date", theta="theta_sim"
)
sim_slope = data.frontier_slope(sim_scores, fit_start)

grid = ui.metrics_grid()
grid.metric(
    tr("Sovitusaika", "Fit time"),
    f"{elapsed:.1f} s",
    help=tr("Välimuistista < 1 s", "From the cache < 1 s"),
)
grid.metric(tr("Havaintoja", "Observations"), n_obs)
grid.metric(
    tr("Rintaman kulmakerroin", "Frontier slope"),
    f"{sim_slope:.2f} " + tr("θ/v", "θ/yr") if sim_slope else "–",
    delta=f"{sim_slope - base_slope:+.2f}" if sim_slope and base_slope else None,
    help=tr(
        "Lineaarinen pienimmän neliösumman suora koko jaksolle (ei bootstrapia, ei palaista "
        "mallia, ei SE-suodatusta). Ei vertailukelpoinen Yleiskuvan lukuihin. Delta = muutos "
        "tallennetun ajon samaan lukuun.",
        "Linear least-squares line over the whole period (no bootstrap, no piecewise model, no "
        "SE filtering). Not comparable with the figures on the Overview page. Delta = change "
        "from the same figure for the saved run.",
    ),
)
grid.metric(
    tr("Konvergoi", "Converged"),
    tr("kyllä", "yes") if res.converged else tr("EI", "NO"),
)

ui.chart(
    charts.sim_delta(cmp, lang=lang),
    alt=tr(
        "Kyvykkyyden muutos simulaatiossa malleittain",
        "Change in capability by model in the simulation",
    ),  # fmt: skip
)
ui.table(
    cmp.select(
        "display_name", "theta", "theta_sim", "delta", "rank_base", "rank_sim", "rank_change"
    ),
    ["display_name", "theta_sim", "delta"],
    "sim_result",
    alt=tr(
        "Simuloitu ja tallennettu kyvykkyys malleittain",
        "Simulated and saved capability by model",
    ),
    column_config={
        "display_name": tr("Malli", "Model"),
        "theta": st.column_config.NumberColumn(tr("θ tallennettu", "θ saved"), format="%.2f"),
        "theta_sim": st.column_config.NumberColumn(tr("θ simuloitu", "θ simulated"), format="%.2f"),
        "delta": st.column_config.NumberColumn("Δθ", format="%+.2f"),
        "rank_base": tr("Sija ennen", "Rank before"),
        "rank_sim": tr("Sija nyt", "Rank now"),
        "rank_change": tr("Muutos", "Change"),
    },
)
st.caption(
    tr(
        "Ankkurit (GPT-4 kesäkuu 2023 = 0, GPT-5 = 3.5) pidetään kiinteinä, joten asteikot ovat "
        "vertailukelpoisia. Simulaatio ei laske keskivirheitä.",
        "The anchors (GPT-4 June 2023 = 0, GPT-5 = 3.5) are kept fixed, so the scales are "
        "comparable. The simulation does not compute standard errors.",
    )
)
