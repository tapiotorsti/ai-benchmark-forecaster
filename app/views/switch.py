"""Mallin vaihto (A43): halvemmat vaihtoehdot nykyiselle mallille, säästö ja todennäköisyys, että
uusi malli on vähintään yhtä kyvykäs. Hinnat vain omasta hintakannasta (CC0)."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import switch, ui
from forecaster.dashboard.ui import term, tr

DEFAULT_MODEL = "claude-opus-5"  # esimerkki, jolla on sekä hinta että paljon tuloksia

st.title(tr("Kannattaako vaihtaa mallia?", "Should you switch models?"))
ui.page_guide("switch")
token = ui.require_db()
run_id = ui.overall_run(token)
models = ui.models(token, run_id, "overall")
view = ui.comparison(token, run_id)
if view is None:
    st.info(tr("Mallien vertailua ei ole laskettu tälle ajolle, joten vaihtoehtoja ei voi näyttää.",
               "The model comparison has not been computed for this run, so alternatives cannot be "
               "shown."))  # fmt: skip
    ui.license_note()
    st.stop()
cmp = view.result
n_tests = ui.run_info(token, run_id)["n_benchmarks"]
today = date.today()
hosts = ui.host_prices(token, run_id, today)
prices = switch.cheapest_hosts(hosts)
obs = ui.observations(token, False)
tests = ui.benchmark_domains(token).filter(
    pl.col("benchmark_id").is_in(obs["benchmark_id"].unique().to_list())
)
label = dict(models.select("model_id", "display_name").iter_rows())
price_of = {m: (i, o) for m, i, o in prices.iter_rows()}


def money(x: float) -> str:
    """Dollarisumma valitussa valuutassa: kokonaisina, pienet summat sentteinä."""
    x = x / rate
    text = f"{x:,.0f}" if abs(x) >= 10 else f"{x:,.2f}"
    return tr(f"{text.replace(',', ' ').replace('.', ',')} {sym}", f"{sym}{text}")


def tokens(m: float) -> str:
    """Miljoonat tokenit luettavasti."""
    text = f"{m:,.0f}" if m >= 10 else f"{m:.1f}"
    fi = text.replace(",", " ").replace(".", ",")
    return tr(f"{fi} miljoonaa", f"{text} million")


def pct(p: float) -> str:
    if p > 0.99:
        return tr("yli 99 %", "over 99%")
    return tr(f"{100 * p:.0f} %", f"{100 * p:.0f}%")


def host_name(host: str, model: str) -> str:
    return host or tr(f"{maker[model]} (valmistaja)", f"{maker[model]} (maker)")


def sellers(model: str, price: tuple[float, float]) -> str:
    """Palveluntarjoajat, joiden hinta on laskelmassa käytetty hinta."""
    same = [h for h, p in hosts.get(model, {}).items() if p == price]
    return ", ".join(host_name(h, model) for h in same) or "–"


released = dict(models.select("model_id", "release_date").iter_rows())
maker = dict(models.select("model_id", "provider").iter_rows())
st.caption(
    tr(
        "Kerro, mitä mallia käytät ja kuinka paljon. Saat halvemmat vaihtoehdot ja "
        "arvion siitä, kuinka varmasti ne ovat vähintään yhtä kyvykkäitä julkisissa testeissä.",
        "Tell us which model you use and how much. You get the cheaper alternatives and "
        "an estimate of how certain it is that they are at least as capable in public tests.",
    )
)

purposes = {
    "all": tr("Monenlaiseen", "A mix of things"),
    "coding": tr("Koodaus", "Coding"),
    "agentic": tr("Itsenäiset tehtävät (agentit)", "Autonomous tasks (agents)"),
    "math": tr("Matematiikka", "Maths"),
    "reasoning": tr("Päättely ja ongelmanratkaisu", "Reasoning and problem solving"),
    "writing": tr("Tekstin kirjoittaminen", "Writing text"),
}
left, right = st.columns([2, 3], gap="medium")
with left.container(border=True):
    ids = sorted(cmp.model_ids, key=lambda m: label[m].lower())
    default = DEFAULT_MODEL if DEFAULT_MODEL in ids else cmp.model_ids[0]
    current = st.selectbox(
        tr("Nykyinen mallisi", "Your current model"), ids, index=ids.index(default),
        format_func=label.get, key="sw_current", bind="query-params",
    )  # fmt: skip
    purpose = st.selectbox(
        tr("Mihin käytät mallia?", "What do you use the model for?"), list(purposes),
        format_func=purposes.get, key="sw_purpose",
    )  # fmt: skip
    if purpose == "writing":
        st.warning(tr("Datassamme ei ole testejä, jotka mittaisivat kirjoittamisen laatua. Tulos "
                      "kertoo vain yleisestä kyvykkyydestä, joten vertaa tekstejä itse.",
                      "Our data has no tests that measure writing quality. The result only "
                      "reflects general capability, so compare the texts yourself."))  # fmt: skip
    c1, c2 = st.columns(2)
    currency = c1.segmented_control(
        tr("Valuutta", "Currency"), ["EUR", "USD"], default=tr("EUR", "USD"), required=True,
        key="sw_currency",
    )  # fmt: skip
    sym, rate = ("€", switch.ECB_RATE) if currency == "EUR" else ("$", 1.0)
    if currency == "EUR":
        rate = c2.number_input(
            tr("1 euro on dollareina", "Dollars per euro"), min_value=0.5, max_value=2.0,
            value=switch.ECB_RATE, step=0.01, format="%.4f", key="sw_rate",
            help=tr(f"Euroopan keskuspankin viitekurssi {switch.ECB_DATE:%d.%m.%Y}. Hinnastot ovat "
                    "dollareina, joten eurosummat muuttuvat kurssin mukana.",
                    f"European Central Bank reference rate, {switch.ECB_DATE:%Y-%m-%d}. Price "
                    "lists are in dollars, so euro amounts move with the rate."),
        )  # fmt: skip
    modes = {"bill": tr("Kuukausilasku", "Monthly bill"), "tokens": tr("Tokenimäärä", "Tokens")}
    mode = st.segmented_control(
        tr("Kerro käyttösi", "Describe your usage"), list(modes), default="bill",
        format_func=modes.get, required=True, key="sw_mode",
    )  # fmt: skip
    c1, c2 = st.columns(2)
    if mode == "bill":
        bill = c1.number_input(
            tr(f"Lasku, {sym}/kk", f"Bill, {sym}/month"), min_value=0.0,
            value=500.0, step=50.0, key="sw_bill",
            help=tr("Rajapinnan (API) käytöstä maksettu summa tästä mallista. Ei koske kiinteitä "
                    "tilauksia, kuten ChatGPT Plus. Syötä summa ilman arvonlisäveroa.",
                    "What you pay for using this model through the API. Does not apply to flat "
                    "subscriptions such as ChatGPT Plus. Enter the amount without VAT."),
        )  # fmt: skip
        out_share = c2.slider(
            tr("Vastausten osuus tokeneista", "Share of output tokens"), 5, 75,
            switch.DEFAULT_OUTPUT_SHARE, step=5, format="%d %%", key="sw_share",
            help=tr("Pitkien tekstien lukeminen ja tiivistäminen: pieni osuus. Tekstin tai koodin "
                    "tuottaminen: suuri osuus. Jos et tiedä, jätä oletus.",
                    "Reading and summarising long texts: a small share. Producing text or code: a "
                    "large share. If you do not know, keep the default."),
        )  # fmt: skip
    else:
        in_m = c1.number_input(
            tr("Syötetokeneja, milj./kk", "Input tokens, millions/month"),
            min_value=0.0, value=100.0, step=10.0, key="sw_in_m",
            help=tr("Mallille lähetetty teksti. Miljoona tokenia on noin 750 000 "
                    "englanninkielistä sanaa.",
                    "Text sent to the model. One million tokens is about 750,000 English words."),
        )  # fmt: skip
        out_m = c2.number_input(
            tr("Vastaustokeneja, milj./kk", "Output tokens, millions/month"),
            min_value=0.0, value=20.0, step=5.0, key="sw_out_m",
            help=tr("Mallin tuottama teksti, myös laskutettu päättelyteksti.",
                    "Text produced by the model, including billed reasoning text."),
        )  # fmt: skip
    known = price_of.get(current)
    offers = hosts.get(current, {}) if known else {}
    if len(offers) > 1:
        order = sorted(offers, key=lambda h: 3 * offers[h][0] + offers[h][1])
        host = st.selectbox(
            tr("Keneltä ostat mallin?", "Who do you buy the model from?"), order,
            format_func=lambda h: f"{host_name(h, current)}: {money(offers[h][0])} / "
            f"{money(offers[h][1])}",
            key=f"sw_host_{current}",
            help=tr("Syöte- ja vastaushinta miljoonalta tokenilta. Jos palveluntarjoajasi puuttuu, "
                    "käytä omaa hintaa.",
                    "Input and output price per million tokens. If your provider is missing, use "
                    "your own price."),
        )  # fmt: skip
        known = offers[host]
    custom = st.toggle(
        tr("Käytä omaa hintaa", "Use my own price"), value=known is None, key=f"sw_own_{current}",
        disabled=known is None,
        help=tr("Esimerkiksi sopimushinta, välimuistialennus tai muun palveluntarjoajan hinta.",
                "For example a contract price, a caching discount or another provider's price."),
    )  # fmt: skip
    if known is None:
        st.info(tr("Tälle mallille ei ole hintaa hintakannassa. Syötä hinta itse.",
                   "There is no price for this model in our price collection. "
                   "Enter it yourself."))  # fmt: skip
    cur_in, cur_out = known or (0.0, 0.0)
    if custom:
        c1, c2 = st.columns(2)
        cur_in = c1.number_input(tr(f"Syöte, {sym}/milj.", f"Input, {sym}/million"), min_value=0.0,
                                 value=float(cur_in / rate),
                                 key=f"sw_pi_{current}_{currency}") * rate  # fmt: skip
        cur_out = c2.number_input(tr(f"Vastaus, {sym}/milj.", f"Output, {sym}/million"),
                                  min_value=0.0,
                                  value=float(cur_out / rate),
                                  key=f"sw_po_{current}_{currency}") * rate  # fmt: skip
    levels = {0.5: tr("Yli 50 %", "Over 50%"), 0.8: tr("Vähintään 80 %", "At least 80%"),
              0.95: tr("Vähintään 95 %", "At least 95%")}  # fmt: skip
    min_p = st.segmented_control(
        tr("Kuinka varmasti uuden mallin pitää olla vähintään yhtä kyvykäs?",
           "How certain must it be that the new model is at least as capable?"),
        list(levels), default=switch.LIKELY, format_func=levels.get, required=True, key="sw_min_p",
    )  # fmt: skip

if mode == "bill":
    usage = switch.usage_from_bill(bill * rate, out_share / 100, cur_in, cur_out)
else:
    usage = switch.Usage(in_m, out_m)
now_cost = usage.cost(cur_in, cur_out) if usage else 0.0
if now_cost <= 0:
    st.info(tr("Syötä käyttösi ja mallin hinta, niin näet vertailun.",
               "Enter your usage and the model's price to see the comparison."))  # fmt: skip
    ui.license_note()
    st.stop()

alt = switch.alternatives(cmp, prices, current, now_cost, usage).join(
    models.select("model_id", "display_name", "provider", "is_open_weights"),
    on="model_id",
    maintain_order="left",
)
domain = purpose if purpose not in ("all", "writing") else None
in_domain = tests.filter(pl.col("domain") == domain) if domain else tests.clear()
record = switch.head_to_head(obs, current, set(in_domain["benchmark_id"]))
alt = alt.join(record, on="model_id", how="left", maintain_order="left").with_columns(
    pl.col("better", "tied", "shared").fill_null(0), pl.col("holds").fill_null(False)
)
if domain and not record.height:
    st.warning(tr(f"Mallilla {label[current]} ei ole tuloksia tämän käytön testeistä, joten "
                  "ehdotukset perustuvat vain yleiseen kyvykkyyteen.",
                  f"{label[current]} has no results on tests for this use, so the suggestions "
                  "rely on general capability only."))  # fmt: skip
    domain = None
fit = alt.filter(pl.col("holds")) if domain else alt
cheapest, best = switch.picks(fit, min_p)
near = switch.worth_trying(fit, min_p) if cheapest is None else None


# Valitun käytön kortti: halvin malli, jolla on selvä näyttö juuri siitä käytöstä
strong = switch.picks(fit.filter(pl.col("verdict") == "stronger"), min_p)[0] if domain else None
verdicts = {
    "stronger": tr("Vahvempi", "Stronger"),
    "even": tr("Ei selvää eroa", "No clear difference"),
    "weaker": tr("Heikompi", "Weaker"),
    "few": tr("Ei vielä tarpeeksi tuloksia", "Not enough results yet"),
}


def scores(model: str) -> pl.DataFrame:
    """Valitun käytön yhteiset testit: name, new, now (prosentteina enimmäistuloksesta)."""
    y = 100 * pl.col("y")
    both = [obs.filter(pl.col("model_id") == m).select("benchmark_id", y.alias(c))
            for m, c in ((model, "new"), (current, "now"))]  # fmt: skip
    return (
        both[0].join(both[1], on="benchmark_id").join(in_domain, on="benchmark_id").sort("name")
    ).select("name", "new", "now")


def in_words(x: dict) -> str:
    n, better, worse = x["shared"], x["better"], x["shared"] - x["better"] - x["tied"]
    count = tr(f"{n} yhteistä testiä" if n > 1 else "1 yhteinen testi",
               f"{n} shared tests" if n > 1 else "1 shared test")  # fmt: skip
    if x["verdict"] == "few":
        why = tr("ei vielä tarpeeksi testituloksia", "not enough test results yet")
    elif x["verdict"] == "stronger":
        why = tr("vahvempi kuin nykyinen", "stronger than your current model")
    else:
        why = tr("ei selvää eroa", "no clear difference")
    tie = tr(f", tasapelejä {x['tied']}", f", {x['tied']} tied") if x["tied"] else ""
    chance = ""
    if switch.MIN_SHARED <= n < switch.FEW_SHARED and x["verdict"] == "stronger":
        chance = tr(" Testejä on vähän, joten ero voi olla sattumaa.",
                    " There are few tests, so the difference may be chance.")  # fmt: skip
    return (
        tr(
            f"**{purposes[domain]}: {why}** ({count}: voittoja {better}, tappioita {worse}{tie}).",
            f"**{purposes[domain]}: {why}** ({count}: {better} won, {worse} lost{tie}).",
        )
        + chance
    )


def describe(x: dict) -> str:
    share = 100 * x["saving"] / now_cost
    text = tr(
        f"{money(x['cost'])} kuukaudessa, **säästö {money(x['saving'])}** ({share:.0f} %). "
        f"Yleisesti vähintään yhtä kyvykäs {pct(x['p'])}:n todennäköisyydellä.",
        f"{money(x['cost'])} per month, **saving {money(x['saving'])}** ({share:.0f}%). "
        f"Probability of being at least as capable overall: {pct(x['p'])}.",
    )
    if domain:
        text += "\n\n" + in_words(x)
    seller = sellers(x["model_id"], (x["input"], x["output"]))
    return text + tr(f"\n\nHinta: {seller}", f"\n\nPrice from: {seller}")


with right:
    st.metric(tr(f"Maksat nyt ({label[current]})", f"You pay now ({label[current]})"),
              money(now_cost) + tr(" / kk", " / month"))  # fmt: skip
    if mode == "bill":
        st.caption(
            tr(
                f"Lasku vastaa listahinnalla noin {tokens(usage.input_m)} syöte- ja "
                f"{tokens(usage.output_m)} vastaustokenia kuukaudessa.",
                f"At the price used, the bill corresponds to about {tokens(usage.input_m)} input "
                f"and {tokens(usage.output_m)} output tokens per month.",
            ).replace("listahinnalla", "syöttämälläsi hinnalla" if custom else "listahinnalla")
            + (
                ""
                if custom
                else tr(
                    " Jos saat alennuksia, syötä oma hintasi, jotta säästö ei näytä väärältä.",
                    " If you get discounts, enter your own price so that the saving is not "
                    "misstated.",
                )
            )
        )
    if known and not custom and len(offers) > 1:
        low = min(offers, key=lambda h: usage.cost(*offers[h]))
        gain = now_cost - usage.cost(*offers[low])
        if gain > 0.005 * now_cost:
            st.info(tr(f"Sama malli maksaisi palvelussa {host_name(low, current)} {money(gain)} "
                       "vähemmän kuukaudessa.",
                       f"The same model would cost {money(gain)} less per month from "
                       f"{host_name(low, current)}."))  # fmt: skip
    st.caption(
        tr(
            f"**Mihin vertailu perustuu:** todennäköisyys koskee yleistä kyvykkyyttä, joka on "
            f"laskettu {n_tests} julkisesta testistä (koodaus, matematiikka, päättely, "
            "agenttitehtävät ja yleistieto).",
            f"**What the comparison is based on:** the probability concerns general capability, "
            f"computed from {n_tests} public tests (coding, maths, reasoning, agent tasks and "
            "general knowledge).",
        )
        + (
            tr(" Lisäksi ehdotetun mallin on pärjättävä vähintään puolessa valitsemasi käytön "
               "testeistä, joissa molemmilla on tulos. Kun yhteisiä testejä on vain muutama, tämä "
               "on suuntaa antava.",
               " In addition, a suggested model must hold its own in at least half of the tests "
               "for your chosen use in which both models have a result. With only a few shared "
               "tests this is indicative.")
            if domain else ""
        )
    )  # fmt: skip
    if cheapest is None and best is None and near is None:
        st.info(
            tr("Vaihdosta ei löydy selvää hyötyä: mikään halvempi malli hintakannassamme ei täytä "
               "valitsemiasi ehtoja.",
               "No clear benefit from switching: no cheaper model in our price collection meets "
               "the conditions you chose."),
            title=tr("Pysy nykyisessä", "Stay with your current model"),
        )  # fmt: skip
    else:
        cards = []
        if cheapest:
            cards.append((tr("Suurin säästö", "Biggest saving"), cheapest))
        if strong and (cheapest is None or strong["model_id"] != cheapest["model_id"]):
            cards.append(
                (
                    tr(
                        f"Halvin, joka on testeissä edellä: {purposes[domain].lower()}",
                        f"Cheapest that is ahead in the tests: {purposes[domain].lower()}",
                    ),
                    strong,
                )
            )
        elif not strong and best and (cheapest is None or best["model_id"] != cheapest["model_id"]):
            safest = tr(
                "Todennäköisimmin vähintään yhtä kyvykäs, samaan hintaan tai halvemmalla",
                "Most likely at least as capable, at the same price or less",
            )
            cards.append((safest, best))
        if near:
            st.markdown(
                tr(
                    "Mikään halvempi malli ei täytä kaikkia valitsemiasi ehtoja. Tämä on "
                    "lähimpänä: katso todennäköisyys kortista. Jos se on alle 50 %, malli on "
                    "todennäköisemmin heikompi kuin nykyinen.",
                    "No cheaper model meets all the conditions you chose. This one comes closest: "
                    "see the probability on the card. If it is below 50%, the model is more likely "
                    "weaker than your current one.",
                )
            )
            cards.append((tr("Kokeilemisen arvoinen", "Worth trying"), near))
        for col, (title, x) in zip(st.columns(len(cards)), cards, strict=True):
            with col.container(border=True, height="stretch"):
                st.caption(title)
                st.markdown(f"### {x['display_name']}")
                if day := released.get(x["model_id"]):
                    st.caption(tr(f"Julkaistu {day.day}.{day.month}.{day.year}",
                                  f"Released {day:%Y-%m-%d}"))  # fmt: skip
                st.markdown(describe(x))
                if not x["tested"]:
                    st.caption(
                        tr("Tämän todennäköisyyden luotettavuutta ei ole testattu: testi koski "
                           f"vain {switch.TESTED_TOP} kärkimallia.",
                           "The reliability of this probability has not been tested: the test "
                           f"covered only the top {switch.TESTED_TOP} models."))  # fmt: skip
        if strong and cheapest and strong["model_id"] != cheapest["model_id"]:
            a, b = strong["display_name"], cheapest["display_name"]
            i, j = (cmp.model_ids.index(x["model_id"]) for x in (strong, cheapest))
            p_ab = float(cmp.prob[i, j])
            if max(p_ab, 1 - p_ab) < switch.LIKELY:
                overall = tr("Yleisessä kyvykkyydessä niiden järjestys on auki.",
                             "In general capability their order is not settled.")  # fmt: skip
            else:
                overall = tr(f"Yleisesti kyvykkäämpi on todennäköisesti {a if p_ab > 0.5 else b}.",
                             f"The more capable overall is probably {a if p_ab > 0.5 else b}."
                             )  # fmt: skip
            duel = switch.head_to_head(
                obs, cheapest["model_id"], set(in_domain["benchmark_id"])
            ).filter(pl.col("model_id") == strong["model_id"])  # fmt: skip
            won, n = duel.select("better", "shared").row(0) if duel.height else (0, 0)
            st.markdown(tr(
                f"**Ehdotukset keskenään:** {overall} Yhteisiä testejä valitussa käytössä: {n}"
                + (f", joista {a} voittaa {won}." if n else "."),
                f"**The two suggestions compared:** {overall} Shared tests for the chosen use: {n}"
                + (f", of which {a} wins {won}." if n else "."),
            ))  # fmt: skip
        if domain:
            with st.expander(tr("Näytä testit ja tulokset", "Show the tests and scores")):
                for _, x in cards:
                    st.dataframe(
                        scores(x["model_id"]), hide_index=True, width="stretch",
                        alt=tr("Testitulokset", "Test scores"),
                        column_config={
                            "name": tr("Testi", "Test"),
                            "new": st.column_config.NumberColumn(x["display_name"],
                                                                 format="%.0f %%"),
                            "now": st.column_config.NumberColumn(label[current], format="%.0f %%"),
                        },
                    )  # fmt: skip
                st.caption(tr("Prosenttia testin enimmäistuloksesta.",
                              "Percent of the test's maximum score."))  # fmt: skip
            st.caption(tr("Miksi yleisesti kyvykkäämpi malli voi hävitä yksittäisen testin? Mallit "
                          "ovat hyviä eri asioissa, ja yksi testi mittaa vain kapeaa taitoa. "
                          "Yleinen kyvykkyys tiivistää kaikki testit, joten se ei takaa "
                          "voittoa jokaisessa.",
                          "Why can a generally more capable model lose a single test? Models are "
                          "good at different things, and one test measures a narrow skill. General "
                          "capability summarises all tests, so it does not guarantee winning each "
                          "one."))  # fmt: skip
        st.markdown(tr("**Kokeile ennen vaihtoa** omilla tehtävilläsi, esimerkiksi 20–50 oikealla "
                       "esimerkillä.",
                       "**Test before you switch** on your own tasks, for example with 20–50 real "
                       "examples."))  # fmt: skip

st.subheader(tr("Kaikki halvemmat mallit", "All cheaper models"))
every = st.toggle(tr("Näytä myös mallit, jotka eivät täytä valittuja ehtoja",
                     "Also show models that do not meet the "
                     "chosen conditions"), key="sw_every")  # fmt: skip
rows = (alt if every else fit).filter(pl.col("saving") > 0)
rows = rows if every else rows.filter(pl.col("p") >= min_p)
if rows.is_empty():
    st.caption(tr("Ei malleja näillä valinnoilla.", "No models with these choices."))
else:
    st.dataframe(
        rows.with_columns(
            pl.col("cost", "saving") / rate,
            p=(100 * pl.col("p")).clip(1, 99),
            record=pl.col("verdict").replace_strict(
                verdicts, default=tr("Ei yhteisiä testejä", "No shared tests")
            ),
            seller=pl.struct("model_id", "input", "output").map_elements(
                lambda r: sellers(r["model_id"], (r["input"], r["output"])), return_dtype=pl.String
            ),
        ).select(
            "display_name", "p", *(["record"] if domain else []), "cost", "saving", "seller",
            "is_open_weights",
        ),
        hide_index=True,
        width="stretch",
        alt=tr("Halvemmat mallit", "Cheaper models"),
        column_config={
            "display_name": st.column_config.Column(tr("Malli", "Model"), pinned=True),
            "p": st.column_config.ProgressColumn(
                tr("Vähintään yhtä kyvykäs", "At least as capable"), help=term("pairwise"),
                format="%.0f %%", min_value=0, max_value=100,
            ),
            "record": st.column_config.TextColumn(
                purposes[domain] if domain else "",
                help=tr("Verrattuna nykyiseen malliisi valitun käytön testeissä. Vahvempi: "
                        "vähintään 2/3 yhteisistä testeistä. Paremmuutta ei arvioida, jos "
                        f"yhteisiä testejä on alle {switch.MIN_SHARED}. Alle prosenttiyksikön ero "
                        "on tasapeli.",
                        "Compared with your current model on tests for the chosen use. Stronger: "
                        "at least 2/3 of the shared tests. Not judged with fewer than "
                        f"{switch.MIN_SHARED} shared tests. A gap under one percentage point is "
                        "a tie."),
            ),
            "cost": st.column_config.NumberColumn(tr(f"{sym} / kk", f"{sym} / month"),
                                                  format="%.2f"),
            "saving": st.column_config.NumberColumn(
                tr(f"Säästö {sym} / kk", f"Saving {sym} / month"), format="%.2f"),
            "seller": tr("Hinnan tarjoaja", "Price from"),
            "is_open_weights": tr("Avoimet painot", "Open weights"),
        },
    )  # fmt: skip

with st.expander(tr("Mitkä palveluntarjoajat ovat mukana?", "Which providers are included?")):
    st.markdown(
        tr(
            """
- **Suljetut mallit** (esim. Claude, GPT, Gemini): valmistajan oman rajapinnan listahinta.
- **Avoimet mallit** (esim. DeepSeek, Kimi, GLM): halvin hinta, jonka olemme kirjanneet
  valmistajalta, DeepInfralta, Together AI:lta, Fireworks AI:lta, Waferilta tai
  Alibaba Cloudilta.
  Kaikkien hintaa ei ole kirjattu jokaiselle mallille.
- **Eivät mukana:** muiden valmistajien mallien hinnat Amazon Bedrockissa, Google Vertex AI:ssa ja
  Microsoft Azuressa, välittäjät kuten OpenRouter ja oma palvelin. Jos ostat niiltä, syötä oma
  hintasi.
""",
            """
- **Closed models** (e.g. Claude, GPT, Gemini): the list price of the maker's own API.
- **Open models** (e.g. DeepSeek, Kimi, GLM): the lowest price we have recorded from the maker,
  DeepInfra, Together AI, Fireworks AI, Wafer or Alibaba Cloud. Not every provider's price is
  recorded for every model.
- **Not included:** prices of other makers' models on Amazon Bedrock, Google Vertex AI and Microsoft
  Azure, resellers such as OpenRouter, and your own server. If you buy from them, enter your own
  price.
""",
        )
    )
    several = {m: h for m, h in hosts.items() if len(h) > 1 and m in price_of and m in label}
    st.dataframe(
        pl.DataFrame(
            [(label[m], host_name(h, m), i / rate, o / rate)
             for m in sorted(several, key=label.get) for h, (i, o) in several[m].items()],
            schema=["model", "host", "input", "output"], orient="row",
        ),
        hide_index=True, width="stretch",
        alt=tr("Hinnat palveluntarjoajittain", "Prices by provider"),
        column_config={
            "model": tr("Malli", "Model"),
            "host": tr("Palveluntarjoaja", "Provider"),
            "input": st.column_config.NumberColumn(
                tr(f"Syöte {sym}/milj.", f"Input {sym}/million"), format="%.3f"),
            "output": st.column_config.NumberColumn(
                tr(f"Vastaus {sym}/milj.", f"Output {sym}/million"), format="%.3f"),
        },
    )  # fmt: skip

with st.expander(tr("Mitä tämä ei kerro", "What this does not tell you")):
    st.markdown(
        tr(
            """
- **Oma tehtäväsi:** kyvykkyys on yhteenveto julkisista testeistä. Malli voi olla niissä vahva ja
  silti heikompi juuri sinun käytössäsi.
- **Tokenimäärä voi muuttua:** laskelma olettaa, että uusi malli käyttää yhtä monta tokenia. Paljon
  päättelevä malli voi käyttää moninkertaisesti, jolloin säästö pienenee tai katoaa.
- **Vaihdon hinta:** kehotteiden muokkausta ja testausta ei ole laskettu mukaan.
- **Muut ominaisuudet:** nopeus, kontekstin pituus, tietosuoja ja palvelun sijainti puuttuvat.
- **Pitkät kehotteet:** osa valmistajista veloittaa pitkistä kehotteista enemmän. Laskelma käyttää
  lyhyiden kehotteiden hintaa.
- **Hinnat:** listahintoja ilman välimuisti-, erä- tai sopimusalennuksia ja ilman arvonlisäveroa.
  Jos hinta vaihtelee kellonajan mukaan (esim. DeepSeek), käytämme kalliimman ajan hintaa.
  Kaikilla malleilla ei ole hintaa kannassamme.
""",
            """
- **Your own task:** capability is a summary of public benchmarks. A model can be strong on them and
  still be weaker in your use.
- **Token volume can change:** the calculation assumes the new model uses the same number of tokens.
  A model that reasons a lot can use many times more, which shrinks or removes the saving.
- **Cost of switching:** adjusting prompts and testing are not included.
- **Other properties:** speed, context length, privacy and hosting location are missing.
- **Long prompts:** some makers charge more for long prompts. The calculation uses the price for
  short prompts.
- **Prices:** list prices without caching, batch or contract discounts, and without VAT.
  Where the price depends on the time of day (e.g. DeepSeek), we use the peak price. Not every
  model has a price in our collection.
""",
        )
    )
ui.page_link(
    "help.py",
    tr("Voit kysyä tätä myös omalta tekoälyavustajaltasi (ohjeen välilehti Tekoälyavustaja)",
       "You can also ask your own AI assistant this (the AI assistant tab of the guide)"),
    ":material/chat:",
)  # fmt: skip
priced = sum(m in price_of for m in cmp.model_ids)
st.caption(
    tr(f"{priced} vertailtavalla mallilla on hinta omassa hintakannassamme ({today:%d.%m.%Y}). "
       f"Valuuttakurssin oletus: EKP {switch.ECB_DATE:%d.%m.%Y}.",
       f"{priced} compared models have a price in our own price collection ({today:%Y-%m-%d}). "
       f"Default exchange rate: ECB {switch.ECB_DATE:%Y-%m-%d}."))  # fmt: skip
ui.license_note()
