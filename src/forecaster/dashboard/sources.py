"""Data ja lähteet: samat tekstit sovelluksen sivulle (sources.py) ja staattiselle sivustolle.

Kappaleissa saa käyttää vain linkkejä [teksti](https://…) ja lihavointia **…**, koska
staattinen sivusto muuntaa ne itse HTML:ksi (`front_site.sources_page`).
"""

from __future__ import annotations

from datetime import date

from forecaster.config import VendorPricesFile
from forecaster.dashboard import weekly_text as wt
from forecaster.dashboard.i18n import tr
from forecaster.dashboard.switch import ECB_DATE
from forecaster.ledger import LEDGER_URL
from forecaster.weekly_site import DATA_URL

REPO_URL = "https://github.com/tapiotorsti/ai-benchmark-forecaster"
EPOCH_URL = "https://epoch.ai/benchmarks"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
SEC_URL = "https://www.sec.gov/search-filings/edgar-application-programming-interfaces"
ARENA_URL = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset"
ECB_URL = "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/"

TITLE = {"fi": "Data ja lähteet", "en": "Data and sources"}


def prices_checked(files: list[VendorPricesFile]) -> date | None:
    """Päivä, jolloin jokin hinta on viimeksi luettu lähteestä."""
    return max((p.checked for f in files for p in f.prices if p.checked), default=None)


def credit(lang: str) -> str:
    """Lyhyt lähdemaininta jokaisen sivun alareunaan (CC BY 4.0: tekijä, lisenssi, muokkaus)."""
    return tr(
        lang,
        f"Testitulokset: [Epoch AI]({EPOCH_URL}) ([CC BY 4.0]({CC_BY_URL})), muokattu",
        f"Test results: [Epoch AI]({EPOCH_URL}) ([CC BY 4.0]({CC_BY_URL})), modified",
    )


def sections(
    lang: str,
    *,
    n_models: int,
    n_tests: int,
    results_at: date | None,
    prices_at: date | None,
) -> list[tuple[str, list[str]]]:
    """(otsikko, kappaleet) näyttöjärjestyksessä."""

    def t(fi: str, en: str) -> str:
        return tr(lang, fi, en)

    def day(d: date | None) -> str:
        return wt.day_text(d, lang) if d else "–"

    return [
        (
            t("Testitulokset", "Test results"),
            [
                t(
                    f"Kaikki kyvykkyysarvioiden testitulokset tulevat [Epoch AI:lta]({EPOCH_URL}), "
                    f"lisenssillä [CC BY 4.0]({CC_BY_URL}). Epoch ajaa osan testeistä itse ja "
                    "kokoaa muut tulokset [virallisilta tulossivuilta ja alkuperäislähteistä]"
                    "(https://epoch.ai/benchmarks/about). Osa luvuista on siis mallien tekijöiden "
                    "itse ilmoittamia.",
                    "All test results behind the capability estimates come from "
                    f"[Epoch AI]({EPOCH_URL}), under the [CC BY 4.0]({CC_BY_URL}) licence. Epoch "
                    "runs some of the tests itself and collects the other results from [official "
                    "leaderboards and primary sources](https://epoch.ai/benchmarks/about). Some of "
                    "the figures are therefore reported by the model makers themselves.",
                ),
                t(
                    "Muokkaamme tuloksia: muunnamme ne samalle asteikolle nollasta yhteen, "
                    "otamme toistuvista tuloksista parhaan ja jätämme pois selvästi poikkeavat "
                    "tulokset sekä mallit ja testit, joista on liian vähän dataa.",
                    "We modify the results: we convert them to the same scale from zero to one, "
                    "take the best of repeated results, and leave out clear outliers as well as "
                    "models and tests with too little data.",
                ),
            ],
        ),
        (
            t("Hinnat", "Prices"),
            [
                t(
                    "Hinnat ovat omasta hintakannastamme, joka on vapaasti käytettävissä "
                    f"([CC0]({CC0_URL})). Ne on koottu pääosin mallien valmistajien ja "
                    "muutaman palveluntarjoajan hinnastoista ja hintatiedotteista, ja lähde "
                    "on merkitty "
                    "jokaiselle hinnalle.",
                    "Prices come from our own price collection, which is free to use "
                    f"([CC0]({CC0_URL})). They are compiled mostly from the price lists "
                    "and price announcements of model makers and a few hosting providers, and the "
                    "source is "
                    "recorded for every price.",
                ),
                t(
                    "Kaikkia myyjiä ei ole mukana, joten avoimen mallin voi saada jostain "
                    "halvemmalla. Mallin tiedoissa näkyy, milloin hinta on viimeksi luettu "
                    "lähteestä.",
                    "Not every seller is included, so an open model may be available more cheaply "
                    "elsewhere. Each model's details show when its price was last read from the "
                    "source.",
                ),
                t(
                    "Eurohinnoissa oletuksena on [Euroopan keskuspankin viitekurssi]"
                    f"({ECB_URL}), {day(ECB_DATE)}.",
                    "Prices in euros use the [European Central Bank reference rate]"
                    f"({ECB_URL}) of {day(ECB_DATE)} by default.",
                ),
            ],
        ),
        (
            t("Omat laskelmamme", "Our own calculations"),
            [
                t(
                    "Kyvykkyysluvut (θ), sijat, ennusteet ja vertailut ovat tämän projektin "
                    "laskelmia, eivät Epoch AI:n. Asteikko on kiinnitetty kahteen malliin: GPT-4 "
                    "(kesäkuu 2023) on 0 ja GPT-5 on 3,5. "
                    f"[Menetelmä ja rajoitukset]({REPO_URL}/blob/main/docs/metodologia.md)",
                    "The capability values (θ), ranks, forecasts and comparisons are this "
                    "project's calculations, not Epoch AI's. The scale is fixed at two models: "
                    "GPT-4 (June 2023) is 0 and GPT-5 is 3.5. "
                    f"[Method and limitations]({REPO_URL}/blob/main/docs/metodologia.en.md)",
                ),
                t(
                    "Kun arvioimme, miten hyvin ennusteet olisivat osuneet aiemmin, käytämme "
                    "Epochin vanhoja datapaketteja [Internet Archivesta](https://web.archive.org/).",
                    "To assess how well the forecasts would have done in the past, we use old "
                    "versions of Epoch's data from the [Internet Archive]"
                    "(https://web.archive.org/).",
                ),
            ],
        ),
        (
            t("Kokeet", "Experiments"),
            [
                t(
                    "Kokeet ovat erillään kaikista muista luvuista, eivätkä ne vaikuta "
                    "kyvykkyysarvioihin tai ennusteisiin.",
                    "Experiments are kept apart from all other figures and do not affect the "
                    "capability estimates or the forecasts.",
                ),
                t(
                    "**Investoinnit:** ennustavatko suurten teknologiayhtiöiden investoinnit "
                    "kehitystä paremmin kuin aika? Luvut ovat yhtiöiden tilinpäätöksistä "
                    f"([SEC]({SEC_URL})). Ennusteet on lukittu "
                    f"[ennustekirjaan]({LEDGER_URL}/experiments), ja ne arvioidaan vuonna 2028.",
                    "**Investment:** does capital spending by large technology companies predict "
                    "progress better than time does? The figures come from the companies' "
                    f"[SEC filings]({SEC_URL}). The forecasts are locked in the "
                    f"[forecast ledger]({LEDGER_URL}/experiments) and will be assessed in 2028.",
                ),
                t(
                    "**Ihmisten äänet:** järjestävätkö testit mallit samoin kuin ihmiset, jotka "
                    f"vertaavat vastauksia sokkona? Äänistä lasketut pisteet ovat "
                    f"[Arenan]({ARENA_URL}) datasta "
                    f"([CC BY 4.0]({CC_BY_URL})). Säännöt on kirjattu, mutta tuloksia ei ole "
                    "vielä laskettu.",
                    "**Human votes:** do the tests rank models the same way as people who compare "
                    f"answers blind? The scores computed from the votes come from "
                    f"[Arena's]({ARENA_URL}) data "
                    f"([CC BY 4.0]({CC_BY_URL})). The rules are written down, but the results "
                    "have not been computed yet.",
                ),
            ],
        ),
        (
            t("Kuinka tuoretta data on", "How fresh the data is"),
            [
                t(
                    f"Kyvykkyysarviot on laskettu {day(results_at)}. Mukana on {n_models} mallia "
                    f"ja {n_tests} testiä. Uudet tulokset haetaan yleensä kerran viikossa.",
                    f"The capability estimates were computed on {day(results_at)}. They cover "
                    f"{n_models} models and {n_tests} tests. New results are usually fetched once "
                    "a week.",
                ),
                t(
                    f"Hintoja on viimeksi tarkistettu {day(prices_at)}. Kaikkia ei tarkisteta "
                    "samana päivänä.",
                    f"Prices were last checked on {day(prices_at)}. They are not all checked on "
                    "the same day.",
                ),
            ],
        ),
        (
            t("Lataa ja tarkista itse", "Download and check for yourself"),
            [
                t(
                    f"[Avoin data]({DATA_URL}): kyvykkyysarviot, ennusteet ja hinnat taulukkoina.",
                    f"[Open data]({DATA_URL}): capability estimates, forecasts and prices as "
                    "tables.",
                ),
                t(
                    f"[Ennustekirja]({LEDGER_URL}): tallennetut kyvykkyys- ja "
                    "testitulosennusteet, ei hintaennusteita. Kirjaan vain lisätään, eikä "
                    "vanhoja ennusteita muuteta.",
                    f"[Forecast ledger]({LEDGER_URL}): saved capability and test-result "
                    "forecasts, not price forecasts. Entries are only added, and "
                    "old forecasts are not changed.",
                ),
                t(
                    f"[Lähdekoodi]({REPO_URL}): koko laskenta (MIT-lisenssi).",
                    f"[Source code]({REPO_URL}): the whole calculation (MIT licence).",
                ),
            ],
        ),
    ]
