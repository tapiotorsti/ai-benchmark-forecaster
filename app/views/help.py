"""Ohje: tehtäväkortit (linkit sivuille), perusteet kuvina oikeilla luvuilla, kaavioiden
lukeminen, rajoitukset ja haettava sanasto. Tekstit ovat moduulissa guide.py."""

from datetime import date

import streamlit as st

from forecaster.dashboard import charts, data, guide, ui
from forecaster.models.forecaster import add_months
from forecaster.weekly_site import ASSISTANT_URL

tr = ui.tr
lang = ui.lang()
en = lang == "en"
topics = guide.HELP_EN if en else guide.HELP


# Koko kortti on painettava: linkin ::after peittää kortin (Streamlitissä ei ole painettavaa
# säiliötä). Kortin luokat tulevat key-arvosta (st-key-help_task_…). Jos tyyli lakkaa toimimasta,
# otsikko on yhä tavallinen linkki.
CARD = '[class*="st-key-help_task_"]'
CARD_CSS = f"""<style>
{CARD} {{ position: relative; transition: border-color 0.15s; }}
{CARD} * {{ position: static; }}
{CARD} a::after {{ content: ""; position: absolute; inset: 0; z-index: 1; }}
{CARD} a, {CARD} a:hover {{ background: transparent; }}
{CARD}:hover, {CARD}:focus-within {{ border-color: {charts.BLUE}; }}
</style>"""


def topic(tab: str, key: str):
    """Yksi aihe korttina: otsikko, paikka kuvalle, lyhyt selitys ja tarkennus avattavana.
    Palauttaa kuvan paikan."""
    title, short, more = topics[tab][key]
    with st.container(border=True, height="stretch"):
        st.markdown(f"#### {title}")
        slot = st.container()
        st.markdown(short)
        if more:
            with st.expander(tr("Lue lisää", "Read more"), type="compact"):
                st.markdown(more)
    return slot


def figures() -> dict[str, tuple]:
    """Kuvat (kaavio, alt-teksti) nykyisestä datasta. Ilman kantaa tai ennustetta kuva jää pois,
    ja ohje näkyy silti."""
    token = ui.db_token()
    if token[1] == 0.0 or "overall" not in (runs := ui.runs(token)):
        return {}
    as_of = date.today()
    result = ui.forecast_band(token, runs["overall"], "overall", as_of)
    if result is None or not result[1].get("frontier_models"):
        return {}
    band, fc = result
    # Samat mallit kuin ennusteessa: epävarma malli ei saa näkyä korkeimman yläpuolella
    scores = data.with_frontier(
        data.forecast_input(ui.models(token, runs["overall"], "overall"), ui.forecast_file(), as_of)
    )
    return {
        "theta": (
            charts.help_scale(scores, fc["frontier_models"][-1], lang),
            tr("Kyvykkyysasteikko, jolla ovat GPT-4, GPT-5 ja korkeimman arvion saanut malli",
               "Capability scale with GPT-4, GPT-5 and the model with the highest estimate"),
        ),
        "forecast": (
            charts.help_forecast(scores, band, as_of, add_months(as_of, -18), lang),
            tr("Esimerkki ennustekaaviosta, jossa numerot 1–4 osoittavat selitetyt kohdat",
               "Example of the forecast chart, with numbers 1–4 marking the parts explained"),
        ),
    }  # fmt: skip


st.title(tr("Ohje", "Guide"))
st.markdown(guide.HELP_INTRO_EN if en else guide.HELP_INTRO)

st.subheader(tr("Mitä haluat tehdä?", "What do you want to do?"))
st.html(CARD_CSS)
names = ui.page_files(ui.is_public(), lang)
with st.grid(3, min_column_width=240, gap="small"):
    for file, (goal, what) in (guide.HELP_TASKS_EN if en else guide.HELP_TASKS).items():
        with st.container(
            border=True, height="stretch", gap="xsmall", key=f"help_task_{file.removesuffix('.py')}"
        ):
            name, icon = names[file]
            ui.page_link(file, goal, icon)
            st.caption(f"**{name}:** {what}")

basics, reading, limits, assistant, words = st.tabs(
    [
        tr("Perusteet", "Basics"),
        tr("Kaaviot", "Charts"),
        tr("Rajoitukset", "Limits"),
        tr("Tekoälyavustaja", "AI assistant"),
        tr("Sanasto", "Glossary"),
    ]
)
with basics:
    slots = {}
    for col, key in zip(st.columns(2), ("theta", "forecast"), strict=True):
        with col:
            slots[key] = topic("basics", key)
    for col, key in zip(st.columns(3), ("benchmark", "se", "price"), strict=True):
        with col:
            topic("basics", key)
for tab, name in ((reading, "charts"), (limits, "limits")):
    with tab, st.grid(2, min_column_width=300):
        for key in topics[name]:
            topic(name, key)
with assistant:
    st.markdown(tr("Palvelun osoite avustajalle:", "The address for your assistant:"))
    st.code(ASSISTANT_URL, language=None)
    with st.grid(2, min_column_width=300):
        for key in topics["assistant"]:
            topic("assistant", key)
with words:
    url = guide.METHOD_URL_EN if en else guide.METHOD_URL
    st.caption(
        tr(
            f"Tarkat määritelmät. Tunnukset, kuten A38, viittaavat [menetelmäkuvaukseen]({url}).",
            f"Precise definitions. Identifiers like A38 refer to the [method description]({url}).",
        )
    )
    query = st.text_input(
        tr("Hae sanastosta", "Search the glossary"),
        type="search",
        placeholder=tr("Hae termiä, esim. rintama", "Search for a term, e.g. frontier"),
        label_visibility="collapsed",
        icon=":material/search:",
        key="glossary_query",
    )
    found = guide.glossary(lang, query or "")
    if not found:
        st.caption(tr("Ei osumia. Kokeile toista sanaa.", "No matches. Try another word."))
    with st.grid(2, min_column_width=300, gap="medium"):
        for group, items in found:
            with st.container(gap="xsmall"):
                st.markdown(f"#### {group}")
                for label, text in items:
                    with st.expander(label, type="compact", expanded=bool(query)):
                        st.markdown(text)
ui.license_note()
# Viimeisenä, koska ennustekaistan laskenta kestää ensimmäisellä latauksella: tekstit ja sanasto
# ovat luettavissa heti.
with slots["theta"]:  # laskennan ilmoitus näkyy kuvan paikalla
    figs = figures()
for key, figure in figs.items():
    with slots[key]:
        ui.chart(*figure)
