"""Viikkokatsaus (A42): mikä muuttui kahden viikkoajon välillä. Luvut on tallennettu ajossa."""

import re

import streamlit as st

from forecaster import weekly_site
from forecaster.dashboard import ui, weekly_text
from forecaster.dashboard.ui import tr


def plain(text: str) -> str:
    """Teksti sellaisenaan: mallin nimen merkit eivät saa muuttua Markdown-muotoiluksi."""
    return re.sub(r"([\\`*_\[\]$~<>:#|])", r"\\\1", text)


lang = ui.lang()
st.title(tr("Mikä muuttui viikon aikana", "What changed during the week"))
ui.page_guide("weekly")
reviews = {r["end"]: r for r in ui.weekly_reviews(ui.require_db())}
if not reviews:
    st.info(
        tr(
            "Viikkokatsauksia ei ole vielä. Ensimmäinen syntyy, kun ennusteita on kahdelta "
            "viikolta.",
            "There are no weekly reviews yet. The first one appears when there are forecasts from "
            "two weeks.",
        )
    )
else:
    week = st.selectbox(
        tr("Viikko päättyi", "Week ending"),
        list(reviews),
        key="week",
        bind="query-params",
        width=220,
    )
    review = reviews[week]
    st.markdown(f"#### {plain(weekly_text.lead(review, lang))}")
    for heading, rows in weekly_text.sections(review, lang):
        st.subheader(heading)
        st.markdown("\n".join(f"- {plain(x)}" for x in rows))
    st.caption(plain(weekly_text.note(review, lang)))
    with st.container(horizontal=True):
        st.link_button(
            tr("Tilaa RSS-syöte", "Subscribe by RSS"),
            weekly_site.feed_url(lang),
            icon=":material/rss_feed:",
        )
        st.link_button(
            tr("Pysyvä linkki tähän viikkoon", "Permanent link to this week"),
            weekly_site.page_url(week, lang),
            icon=":material/link:",
        )

ui.license_note()
