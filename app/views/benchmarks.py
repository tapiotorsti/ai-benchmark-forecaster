"""Sivu 3: benchmarkien a, b, saturaatio, kattavuus ja liputetut poikkeamat."""

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
from forecaster.dashboard.ui import term, tr

lang = ui.lang()
st.title(tr("Benchmarkit", "Benchmarks"))
ui.page_guide("benchmarks")
token = ui.require_db()
run_id = ui.overall_run(token)
models = ui.models(token, run_id, "overall")
theta_max = float(models["theta"].max())
params = data.with_saturation(ui.benchmark_params(token, run_id), theta_max)

domains = sorted(params["domain"].unique().to_list())
sel = st.multiselect(tr("Osa-alueet", "Domains"), domains, default=domains)
p = params.filter(pl.col("domain").is_in(sel))

grid = ui.metrics_grid()
grid.metric(tr("Benchmarkeja", "Benchmarks"), p.height)
grid.metric(
    tr("Saturoituneita (≥ 0.9)", "Saturated (≥ 0.9)"),
    int((p["saturation"] >= 0.9).sum()),
    help=tr("Saturaatio", "Saturation") + " = σ(a(θ_max − b)): " + term("saturation"),
)
grid.metric(
    tr("Poikkeamia poistettu", "Outliers removed"),
    int(p["n_outliers"].sum()),
    help=term("outliers"),
)

ui.chart(
    charts.benchmarks(p, lang),
    alt=tr("Benchmarkien vaikeus ja erottelukyky", "Benchmark difficulty and discrimination"),
)
ui.table(
    p.select(
        "name",
        "domain",
        "difficulty_b",
        "discrimination_a",
        "guessing_floor",
        "saturation",
        "n_models",
        "n_outliers",
        "contamination_risk",
        "weight",
    ),
    ["name", "difficulty_b", "saturation"],
    "benchmarks",
    alt=tr("Benchmarkien IRT-parametrit ja saturaatio", "Benchmark IRT parameters and saturation"),
    column_config={
        "name": "Benchmark",
        "domain": tr("Osa-alue", "Domain"),
        "difficulty_b": st.column_config.NumberColumn("b", format="%.2f", help=term("b")),
        "discrimination_a": st.column_config.NumberColumn("a", format="%.2f", help=term("a")),
        "guessing_floor": st.column_config.NumberColumn(
            tr("c (arvausraja)", "c (guessing floor)"), format="%.2f", help=term("c")
        ),
        "saturation": st.column_config.ProgressColumn(
            tr("Saturaatio", "Saturation"),
            min_value=0,
            max_value=1,
            format="%.2f",
            help=term("saturation"),
        ),
        "n_models": tr("Malleja", "Models"),
        "n_outliers": st.column_config.NumberColumn(
            tr("Poikkeamia", "Outliers"), help=term("outliers")
        ),
        "contamination_risk": tr("Kontaminaatioriski", "Contamination risk"),
        "weight": tr("Paino", "Weight"),
    },
)

st.subheader(tr("Poistetut poikkeamat", "Removed outliers"))
out = ui.outliers(token)
if out.is_empty():
    st.write(tr("Ei poistettuja poikkeamia.", "No removed outliers."))
else:
    names = dict(zip(models["model_id"], models["display_name"], strict=True))
    bnames = dict(zip(params["benchmark_id"], params["name"], strict=True))
    st.dataframe(
        out.with_columns(
            model=pl.col("model_id").replace_strict(names, default=pl.col("model_id")),
            benchmark=pl.col("benchmark_id").replace_strict(bnames, default=pl.col("benchmark_id")),
        ).select("model", "benchmark", "y"),
        hide_index=True,
        width="stretch",
        alt=tr("Poikkeavat tulokset", "Outlier results"),
        column_config={"model": tr("Malli", "Model"), "benchmark": "Benchmark"},
    )
    st.caption(
        tr(
            "Epäilyttävän hyvät tulokset (robusti z > 3, A4), poistettu sovituksesta – "
            "mahdollinen kontaminaatio.",
            "Suspiciously good results (robust z > 3, A4), removed from the fit – possible "
            "contamination.",
        )
    )
ui.license_note()
