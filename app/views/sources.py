"""Data ja lähteet: kaikki lähteet, lisenssit ja tuoreus yhdessä paikassa."""

import streamlit as st

from forecaster.config import load_vendor_prices
from forecaster.dashboard import arena, charts, sources, ui
from forecaster.dashboard.ui import tr

lang = ui.lang()
token = ui.db_token()
run = ui.overall_run(token)
info = ui.run_info(token, run)

st.title(sources.TITLE[lang])
for heading, paragraphs in sources.sections(
    lang,
    n_models=info["n_models"],
    n_tests=info["n_benchmarks"],
    results_at=info["created_at"],
    prices_at=sources.prices_checked(load_vendor_prices(ui.paths())),
):
    st.header(heading)
    for text in paragraphs:
        st.markdown(text)
    if heading == sources.EXPERIMENTS[lang]:
        rows = arena.models()
        ui.chart(charts.arena_scatter(rows, *arena.line(rows), lang), alt=arena.alt(lang))
        st.caption(arena.caption(lang))
        with st.expander(tr("Mallit taulukkona", "The models as a table")):
            x_title, y_title = arena.axis_titles(lang)
            st.dataframe(
                rows.sort("rating", descending=True).select("name", "theta", "rating"),
                hide_index=True,
                column_config={
                    "name": tr("Malli", "Model"),
                    "theta": st.column_config.NumberColumn(x_title, format="%.1f"),
                    "rating": st.column_config.NumberColumn(y_title, format="%.0f"),
                },
                alt=tr("Mallien kyvykkyys ja Arenan pisteet", "Model capability and Arena scores"),
            )
