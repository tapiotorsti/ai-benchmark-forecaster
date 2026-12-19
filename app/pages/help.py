"""Ohje: johdanto ja käsitteet lukijalle, jolle aihe ei ole tuttu, sekä sanasto."""

import streamlit as st

from forecaster.dashboard import ui
from forecaster.dashboard.guide import glossary, help_sections

tr = ui.tr
lang = ui.lang()

st.title(tr("Ohje", "Guide"))
for title, body in help_sections(lang):
    st.subheader(title)
    st.markdown(body)

st.subheader(tr("Sanasto", "Glossary"))
st.caption(
    tr(
        "Tarkemmat määritelmät sivuilla käytetyistä termeistä (useimmat näkyvät myös "
        "?-kuvakkeissa). Tunnukset, kuten A38, viittaavat projektin menetelmädokumentaatioon "
        "(docs/metodologia.md ja docs/metodologia.en.md projektin repossa).",
        "More precise definitions of the terms used on the pages (most also appear in the ? "
        "icons). Identifiers such as A38 refer to the project's method documentation "
        "(docs/metodologia.md and docs/metodologia.en.md in the project repository).",
    )
)
for label, text in glossary(lang):
    with st.expander(label):
        st.markdown(text)
ui.license_note()
