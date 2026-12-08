"""Streamlit-dashboard (K6). Käynnistys: `forecaster dashboard`.

Sivut ovat kansiossa app/pages/. Laskenta ja kuvaajat ovat paketissa forecaster.dashboard.
"""

import os

# Polars 2.1:n säiepooli + Torchin/BLASin OpenMP Streamlitin skriptisäikeissä kaatoi prosessin
# Windowsissa (access violation, toistuva sivujärjestyksellä yleiskuva → mallit → benchmarkit →
# kustannukset). Polarsin data on dashboardissa pientä, joten yksi säie ei hidasta.
# Asetettava ennen kuin polars tuodaan ensimmäisen kerran.
os.environ.setdefault("POLARS_MAX_THREADS", "1")

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

try:
    import forecaster  # noqa: F401
except ImportError:  # Streamlit Cloud: riippuvuudet requirements.txt:stä, pakettia ei asenneta
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402
import streamlit as st  # noqa: E402

from forecaster.dashboard import ui  # noqa: E402

st.set_page_config(page_title="AI Benchmark Forecaster", layout="wide")

PAGES = Path(__file__).parent / "pages"
try:
    # Julkinen versio: ei hintoja eikä ylläpitosivua
    public = ui.public_info() is not None
except duckdb.IOException:  # kanta lukittu: julkinen, jos paikallista kantaa ei ole
    public = ui.db_path() != ui.paths().db_path
nav = st.navigation(
    [
        st.Page(PAGES / f, title=title, icon=icon, default=f == "overview.py")
        for f, (title, icon) in ui.page_files(public).items()
    ]
)

# DuckDB:n tiedostolukko on prosessien välillä poissulkeva: kun `forecaster update` kirjoittaa
# (noin minuutin), kantaa ei voi lukea. Näytetään selkeä viesti kaatumisen sijaan.
try:
    ui.status_banner()
    nav.run()
except duckdb.IOException:
    st.info(
        "Tietokantaa päivitetään juuri nyt (forecaster update). Lataa sivu uudelleen "
        "hetken kuluttua.",
        icon=":material/sync:",
    )
