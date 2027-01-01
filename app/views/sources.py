"""Data ja lähteet: kaikki lähteet, lisenssit ja tuoreus yhdessä paikassa."""

import streamlit as st

from forecaster.config import load_vendor_prices
from forecaster.dashboard import sources, ui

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
