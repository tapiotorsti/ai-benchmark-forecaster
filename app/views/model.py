"""Mallin tiedot (A44): hae malli ja näe yhdellä sivulla sen taso, tulokset, puuttuvien tulosten
ennusteet ja hinnat. Hinnat vain omasta hintakannasta (CC0)."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import data, profile, ui
from forecaster.dashboard.ui import term, tr
from forecaster.ledger import LEDGER_URL

N_EXAMPLES = 6  # uusimpia malleja, joilla on tuloksia, kun mallia ei ole vielä valittu

st.title(tr("Mallin tiedot", "Model details"))
ui.page_guide("model")
token = ui.require_db()
run_id = ui.overall_run(token)
catalog = ui.model_catalog(token)
label = dict(catalog.select("model_id", "display_name").iter_rows())
obs = ui.observations(token, False)
tested = set(obs["model_id"].unique().to_list())
today = date.today()


def day(d: date) -> str:
    return tr(f"{d.day}.{d.month}.{d.year}", f"{d:%Y-%m-%d}")


def usd(x: float) -> str:
    text = f"{x:,.3f}" if round(x, 2) != round(x, 3) else f"{x:,.2f}"
    return tr(f"{text.replace(',', ' ').replace('.', ',')} $", f"${text}")


def choose(model_id: str) -> None:
    st.session_state["model"] = model_id


mid = st.selectbox(
    tr("Hae mallia", "Search for a model"),
    label,
    index=None,
    format_func=label.get,
    placeholder=tr("Kirjoita nimi, esim. gpt5 tai claude opus",
                   "Type a name, e.g. gpt5 or claude opus"),
    key="model",
    bind="query-params",
    icon=":material/search:",
)  # fmt: skip
if mid is None:
    st.caption(
        tr(
            f"Haussa on {catalog.height} mallia, joista {len(tested)} mallilla on testituloksia. "
            "Uusimmat mallit, joilla on tuloksia:",
            f"You can search {catalog.height} models, {len(tested)} of which have test results. "
            "Newest models with results:",
        )
    )
    with st.container(horizontal=True):
        newest = catalog.filter(pl.col("model_id").is_in(list(tested))).head(N_EXAMPLES)
        for m in newest["model_id"]:
            st.button(label[m], key=f"ex_{m}", on_click=choose, args=(m,))
    ui.license_note()
    st.stop()

info = catalog.filter(pl.col("model_id") == mid).row(0, named=True)
scored, cautious = ui.models_with_cautious_se(token, run_id)
max_se = ui.forecast_file().max_theta_se
view = ui.comparison(token, run_id)
params = ui.benchmark_params(token, run_id)
fit_obs = ui.observations(token, True)
ranked = data.with_comparison(scored, view, fit_obs, params)
row = next(iter(ranked.filter(pl.col("model_id") == mid).iter_rows(named=True)), None)
tests = ui.benchmark_domains(token)
results = profile.test_results(
    mid, row["theta"] if row else None, obs, tests, params, ui.outliers(token)
)
offers, retired = profile.prices(ui.vendor_files(), mid, info["release_date"], today)
changes = profile.price_changes(ui.vendor_files(), mid, info["release_date"])
domains = profile.domain_names(ui.lang())


def named(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.col("domain").replace(domains))


st.header(label[mid])
facts = [
    info["provider"].replace(",", ", "),
    tr("julkaistu ", "released ") + day(info["release_date"]),
]
if info["is_open_weights"] is not None:
    facts.append(
        tr("avoimet painot", "open weights")
        if info["is_open_weights"]
        else tr("suljettu malli", "closed model")
    )
st.caption(" · ".join(facts))
gone = retired is not None and retired.retired <= today
if gone and (retired.checked is None or retired.checked < retired.retired):
    st.warning(tr(f"Valmistajan ilmoituksen mukaan malli poistui {day(retired.retired)} "
                  f"([lähde]({retired.source})). Emme ole vielä vahvistaneet tätä.",
                  f"According to the maker's announcement, the model was removed on "
                  f"{day(retired.retired)} ([source]({retired.source})). We have not confirmed "
                  "this yet."))  # fmt: skip
elif gone:
    st.warning(tr(f"Malli poistui valmistajan rajapinnasta {day(retired.retired)} "
                  f"([lähde]({retired.source})).",
                  f"The model was removed from the maker's API on {day(retired.retired)} "
                  f"([source]({retired.source}))."))  # fmt: skip
elif retired is not None:
    st.info(tr(f"Valmistaja on ilmoittanut poistavansa mallin {day(retired.retired)} "
               f"([lähde]({retired.source})).",
               f"The maker has announced that the model will be removed on {day(retired.retired)} "
               f"([source]({retired.source}))."))  # fmt: skip

n_cmp = len(view.result.model_ids) if view else 0
grid = ui.metrics_grid()
grid.metric(
    tr("Arvioitu sija", "Estimated rank"),
    row["rank"] if row and row["rank"] else "–",
    help=term("rank_interval"),
)
grid.metric(
    tr("Kyvykkyys θ", "Capability θ"),
    f"{row['theta']:.2f}" if row else "–",
    help=(
        tr(
            f"Varovainen keskivirhe {row['shown_se']:.2f}. ",
            f"Cautious standard error {row['shown_se']:.2f}. ",
        )
        if row and cautious and row["shown_se"]
        else ""
    )
    + term("theta"),
)
grid.metric(tr("Testituloksia", "Test results"), results.height)
if offers:
    best = offers[0][0]
    seller = best.host or info["provider"]
    cheapest = tr(f"Halvin kirjattu tarjoaja: {seller}, kun syötettä on kolme kertaa vastausten "
                  "määrä.",
                  f"Cheapest recorded provider: {seller}, assuming three times as much input as "
                  "output.")  # fmt: skip
    grid.metric(tr("Syöte / milj. tokenia", "Input / 1M tokens"), usd(best.input), help=cheapest)
    grid.metric(
        tr("Vastaus / milj. tokenia", "Output / 1M tokens"), usd(best.output), help=cheapest
    )

if row is None:
    st.info(
        tr("Mallilla ei ole yhtään testitulosta datassamme, joten sen tasoa ei voi arvioida.",
           "Our data has no test results for this model, so its level cannot be estimated.")
        if results.is_empty()
        else tr("Mallilla on liian vähän käyttökelpoisia tuloksia, joten sitä ei ole "
                "kyvykkyysasteikolla.",
                "The model has too few usable results, so it is not on the capability scale.")
    )  # fmt: skip
elif row["rank"]:
    lo, _, hi = row["rank"].partition("–")
    place = tr(f"sijoilla {lo}–{hi}", f"between ranks {lo} and {hi}") if hi else (
        tr(f"sijalla {lo}", f"at rank {lo}"))  # fmt: skip
    st.markdown(
        tr(f"Malli on todennäköisesti **{place}** niiden {n_cmp} mallin joukossa, joita voi "
           "vertailla keskenään. 1 on paras.",
           f"The model is probably **{place}** among the {n_cmp} models that can be compared "
           "with each other. 1 is the best.")
    )  # fmt: skip
elif view is not None:
    st.info(tr("Sijaa ei näytetä, koska tulokset eivät riitä luotettavaan vertailuun: ne ovat "
               "yhdeltä osa-alueelta tai kyvykkyysarvio on liian epävarma.",
               "No rank is shown because the results are not enough for a reliable comparison: "
               "they come from a single domain or the capability estimate is too "
               "uncertain."))  # fmt: skip
else:
    st.info(tr("Sijoja ei voi nyt laskea, koska mallien vertailu ei ole saatavilla.",
               "Ranks cannot be computed now because the model comparison is not "
               "available."))  # fmt: skip
if row and (row["shown_se"] or 0.0) > max_se:
    st.warning(tr("Kyvykkyysarvio on hyvin epävarma, joten älä tulkitse sitä tarkasti.",
                  "The capability estimate is very uncertain, so do not read it "
                  "precisely."))  # fmt: skip

links = st.container(horizontal=True)
with links:
    if view is not None and mid in view.result.model_ids:
        ui.page_link("switch.py", tr("Etsi halvempia vaihtoehtoja", "Find cheaper alternatives"),
                     ":material/swap_horiz:", {"sw_current": label[mid]})  # fmt: skip
    ui.page_link("models.py", tr("Vertaa kaikkia malleja", "Compare all models"),
                 ":material/smart_toy:")  # fmt: skip

if results.height:
    st.subheader(tr("Tulokset osa-alueittain", "Results by area"))
    st.dataframe(
        named(profile.by_domain(results)).with_columns(
            pl.col("beaten") * 100, pl.col("diff").round(2) + 0.0  # + 0.0: ei "-0.00"
        ),
        hide_index=True,
        width="stretch",
        alt=tr("Tulokset osa-alueittain", "Results by area"),
        column_config={
            "domain": tr("Osa-alue", "Area"),
            "n_tests": tr("Testejä", "Tests"),
            "beaten": st.column_config.ProgressColumn(
                tr("Voittaa muista malleista", "Other models beaten"),
                min_value=0, max_value=100, format="%.0f %%",
                help=tr("Kuinka suurta osaa saman testin muista malleista tämä malli on parempi, "
                        "keskiarvo testeistä. Tasatulos lasketaan puolikkaana. Mukana ovat myös "
                        "vanhat mallit. Mallin omia poikkeamiksi merkittyjä tuloksia ei "
                        "lasketa mukaan.",
                        "The share of the other models on the same test that this model beats, "
                        "averaged over tests. A tie counts as half. Old models are included. "
                        "The model's own results marked "
                        "as outliers are left out."),
            ),
            "diff": st.column_config.NumberColumn(
                tr("Ero odotettuun", "Versus expected"), format="%+.2f",
                help=tr("Tuloksen ero siihen, mitä mallin yleisestä tasosta odottaisi, asteikolla "
                        "0–1. Plus: malli on tällä alueella parempi kuin yleensä.",
                        "How far the score is from what the model's general level would suggest, "
                        "on a 0–1 scale. Plus: the model does better here than in general."),
            ),
        },
    )  # fmt: skip
    st.caption(
        tr("Yhden tai kahden testin perusteella osa-alueen vahvuudesta ei voi päätellä paljon. Eri "
           "testeissä on ollut mukana eri malleja, joten osuudet eivät ole täysin "
           "vertailukelpoisia.",
           "One or two tests say little about strength in an area. Different tests have included "
           "different models, so the shares are not fully comparable.")
    )  # fmt: skip

    st.subheader(tr("Testitulokset", "Test results"))
    shown = named(results).with_columns(
        place=pl.format("{} / {}", "rank", "n_models"),
    )
    ui.table(
        shown.select("name", "domain", "y", "place", "expected", "is_outlier"),
        ["name", "domain", "y", "place"],
        "model_results",
        alt=tr("Mallin testitulokset ja sijat", "The model's test results and ranks"),
        column_config={
            "name": tr("Testi", "Test"),
            "domain": tr("Osa-alue", "Area"),
            "y": st.column_config.NumberColumn(
                tr("Tulos (0–1)", "Score (0–1)"), format="%.2f",
                help=tr("Tulos muunnettuna asteikolle, jossa 1 on testin enimmäistulos.",
                        "The score converted to a scale on which 1 is the test's maximum."),
            ),
            "place": st.column_config.TextColumn(
                tr("Sija testissä", "Rank on the test"),
                help=tr("Sija kaikkien niiden mallien joukossa, joilla on tulos samasta testistä.",
                        "Rank among all models with a result on the same test."),
            ),
            "expected": st.column_config.NumberColumn(
                tr("Odotettu", "Expected"), format="%.2f",
                help=tr("Tulos, jota mallin yleinen taso ennustaa tähän testiin.",
                        "The score that the model's general level predicts for this test."),
            ),
            "is_outlier": st.column_config.CheckboxColumn(
                tr("Poikkeama", "Outlier"), help=term("outliers")
            ),
        },
    )  # fmt: skip

forecasts = ui.result_forecasts(token, run_id)
missing = profile.missing_results(mid, forecasts, tests)
if missing.height:
    st.subheader(tr("Ennusteet puuttuville testeille", "Forecasts for missing tests"))
    v = forecasts["validation"]
    share = f"{100 * v['coverage']:.0f}"
    st.markdown(
        tr(f"Näistä {missing.height} testistä mallilla ei ole vielä tulosta. Ennusteväli on 80 %:n "
           f"väli. Vanhalla datalla tehdyssä kokeessa välille osui {share} % tuloksista.",
           f"The model has no result yet on these {missing.height} tests. The range is an 80% "
           f"forecast interval. In a trial on old data, {share}% of the results fell within it.")
    )  # fmt: skip
    st.dataframe(
        named(missing).select("name", "domain", "p50", "p10", "p90"),
        hide_index=True,
        width="stretch",
        alt=tr("Ennustetut tulokset", "Forecast scores"),
        column_config={
            "name": st.column_config.TextColumn(tr("Testi", "Test"), pinned=True),
            "domain": tr("Osa-alue", "Area"),
            "p50": st.column_config.NumberColumn(tr("Ennuste", "Forecast"), format="%.2f"),
            "p10": st.column_config.NumberColumn(tr("Alaraja", "Low"), format="%.2f"),
            "p90": st.column_config.NumberColumn(tr("Yläraja", "High"), format="%.2f"),
        },
    )
    st.caption(
        tr("Kaikkia testejä ei välttämättä koskaan ajeta tälle mallille. Ennusteet kirjataan "
           f"[julkiseen ennustekirjaan]({LEDGER_URL}).",
           "Some of the tests may never be run on this model. The forecasts are recorded in the "
           f"[public forecast ledger]({LEDGER_URL}).")
    )  # fmt: skip

st.subheader(tr("Hinta", "Price"))
if offers:
    st.dataframe(
        pl.DataFrame(
            [
                {
                    "host": p.host
                    or tr(f"{info['provider']} (valmistaja)", f"{info['provider']} (maker)"),
                    "input": p.input,
                    "output": p.output,
                    "since": start,
                    "checked": p.checked if p.status == "verified" else None,
                    "source": p.source,
                }
                for p, start in offers
            ],
            schema={"host": pl.String, "input": pl.Float64, "output": pl.Float64,
                    "since": pl.Date, "checked": pl.Date, "source": pl.String},
        ),
        hide_index=True,
        width="stretch",
        alt=tr("Hinnat palveluntarjoajittain", "Prices by provider"),
        column_config={
            "host": tr("Palveluntarjoaja", "Provider"),
            "input": st.column_config.NumberColumn(
                tr("Syöte $/milj.", "Input $/million"), format="%.3f"),
            "output": st.column_config.NumberColumn(
                tr("Vastaus $/milj.", "Output $/million"), format="%.3f"),
            "since": st.column_config.DateColumn(
                tr("Kirjattu alkaen", "Recorded from"),
                help=tr("Päivä, josta alkaen hinta on kirjattu. Hinta on voinut olla voimassa jo "
                        "aiemmin.",
                        "The date from which the price is recorded. It may have been in effect "
                        "earlier.")),
            "checked": st.column_config.DateColumn(
                tr("Tarkistettu", "Checked"),
                help=tr("Milloin hinta luettiin lähteestä. Tyhjä: hintaa ei ole tarkistettu "
                        "lähteestä.",
                        "When the price was read from the source. Empty: the price has not been "
                        "checked against the source.")),
            "source": st.column_config.LinkColumn(
                tr("Lähde", "Source"), display_text=tr("Avaa", "Open")),
        },
    )  # fmt: skip
    st.caption(
        tr("Listahintoja miljoonalta tokenilta ilman välimuisti-, erä- tai sopimusalennuksia ja "
           "ilman arvonlisäveroa. Jos hinta "
           "vaihtelee kellonajan tai kehotteen pituuden mukaan, tässä on kalliimman ajan ja "
           "lyhyiden kehotteiden hinta. Muitakin palveluntarjoajia voi olla.",
           "List prices per million tokens without caching, batch or contract discounts, and "
           "without VAT. Where the price depends on "
           "the time of day or the prompt length, this is the peak price and the price for short "
           "prompts. There may be other providers too.")
    )  # fmt: skip
elif gone:
    st.info(tr("Hintaa ei näytetä, koska mallin ilmoitettu poistumispäivä on ohitettu.",
               "No price is shown because the model's announced removal "
               "date has passed."))  # fmt: skip
else:
    st.info(tr("Mallille ei ole hintaa omassa hintakannassamme.",
               "Our own price collection has no price for this model."))  # fmt: skip
if changes:
    st.markdown(f"**{tr('Hintahistoria', 'Price history')}**")
    st.dataframe(
        pl.DataFrame(
            [
                (c.day, c.host or tr(f"{info['provider']} (valmistaja)",
                                     f"{info['provider']} (maker)"),
                 c.before.input, c.after and c.after.input,
                 c.before.output, c.after and c.after.output,
                 None if c.share is None else 100 * c.share,
                 (tr("Tulossa: ", "Upcoming: ") if c.day > today else "")
                 + (tr("ei enää tokenihintaa", "no longer priced per token") if c.after is None
                    else tr("hinta muuttuu", "new price")))
                for c in changes
            ],
            schema={"day": pl.Date, "host": pl.String, "in_old": pl.Float64, "in_new": pl.Float64,
                    "out_old": pl.Float64, "out_new": pl.Float64, "share": pl.Float64,
                    "event": pl.String},
            orient="row",
        ),
        hide_index=True,
        width="stretch",
        alt=tr("Hinnan muutokset", "Price changes"),
        column_config={
            "day": st.column_config.DateColumn(tr("Päivä", "Date"), format="YYYY-MM-DD"),
            "host": tr("Palveluntarjoaja", "Provider"),
            "in_old": st.column_config.NumberColumn(tr("Syöte ennen", "Input before"),
                                                    format="$%.4g"),
            "in_new": st.column_config.NumberColumn(tr("Syöte jälkeen", "Input after"),
                                                    format="$%.4g"),
            "out_old": st.column_config.NumberColumn(tr("Vastaus ennen", "Output before"),
                                                     format="$%.4g"),
            "out_new": st.column_config.NumberColumn(tr("Vastaus jälkeen", "Output after"),
                                                     format="$%.4g"),
            "share": st.column_config.NumberColumn(tr("Muutos", "Change"), format="%+.0f %%"),
            "event": tr("Tapahtuma", "Event"),
        },
    )  # fmt: skip
    st.caption(profile.PRICE_HISTORY_NOTE[ui.lang()])
ui.license_note()
