"""Streamlit-dashboard (K6). Käynnistys: `forecaster dashboard`.

Sivut ovat kansiossa app/views/. Laskenta ja kuvaajat ovat paketissa forecaster.dashboard.
"""

import os

# Polars 2.1:n säiepooli + Torchin/BLASin OpenMP Streamlitin skriptisäikeissä kaatoi prosessin
# Windowsissa (access violation, toistuva sivujärjestyksellä yleiskuva → mallit → benchmarkit →
# kustannukset). Polarsin data on dashboardissa pientä, joten yksi säie ei hidasta.
# Asetettava ennen kuin polars tuodaan ensimmäisen kerran.
os.environ.setdefault("POLARS_MAX_THREADS", "1")

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import stale_modules  # noqa: E402

# Pilvessä uusi commit voi jättää jo tuodut paketin moduulit vanhoiksi (AttributeError).
stale_modules.drop_if_stale()
try:
    import forecaster  # noqa: F401
except ImportError:  # Streamlit Cloud: riippuvuudet requirements.txt:stä, pakettia ei asenneta
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    import forecaster  # noqa: F401
stale_modules.mark_loaded()

import duckdb  # noqa: E402
import streamlit as st  # noqa: E402

from forecaster.dashboard import ui  # noqa: E402

st.set_page_config(page_title="AI Capability Forecast", layout="wide")

# Kansion nimi ei saa olla "pages": Streamlit ohittaisi silloin st.navigationin, kun palvelimen
# ensimmäinen lataus on suora linkki alasivulle (ei kielivalintaa, sivut tiedostonimillä).
PAGES = Path(__file__).parent / "views"
# Julkinen versio: hinnat vain omasta hintakannasta, ei ylläpitosivua, oletuskieli englanti
public = ui.is_public()
lang = ui.language_selector()
pages = {
    f: st.Page(PAGES / f, title=title, icon=icon, default=f == "overview.py")
    for f, (title, icon) in ui.page_files(public, lang).items()
}
ui.register_pages(pages)
# Streamlit himmentää selitetekstit 60 %:iin, jolloin niiden linkkien kontrasti jäisi alle 4,5:1
st.html('<style>[data-testid="stCaptionContainer"]:has(a) { opacity: 0.8; }</style>')
# Vain kyvykkyysarviot saa ladata (ui.csv_button): taulukoiden oma CSV-painike piiloon.
# Painikkeen nimen perässä on taulukon alt-kuvaus.
st.html('<style>[data-testid="stElementToolbar"] button[aria-label^="Download as CSV"] '
        "{ display: none; }</style>")  # fmt: skip
nav = st.navigation(list(pages.values()))

# DuckDB:n tiedostolukko on prosessien välillä poissulkeva: kun `forecaster update` kirjoittaa
# (noin minuutin), kantaa ei voi lukea. Näytetään selkeä viesti kaatumisen sijaan.
try:
    if nav is not pages["model.py"]:
        ui.header_search()
    ui.status_banner()
    nav.run()
except duckdb.IOException:
    st.info(
        ui.tr(
            "Tietokantaa päivitetään juuri nyt (forecaster update). Lataa sivu uudelleen "
            "hetken kuluttua.",
            "The database is being updated right now (forecaster update). Reload the page "
            "in a moment.",
        ),
        icon=":material/sync:",
    )
