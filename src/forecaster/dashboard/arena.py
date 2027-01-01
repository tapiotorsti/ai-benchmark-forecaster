"""Arena-kokeen (A54) tulos ja tekstit: testeistä laskettu θ ja ihmisten sokkoäänet.

Koe ajettiin kerran (`scripts/arena_comparison.py`), ja luvut ovat tiedostossa
`arena_experiment.json`. Niitä ei lasketa uudelleen, kun θ päivittyy.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import polars as pl

from forecaster.dashboard.i18n import tr

ARENA_URL = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"
FAR = 2.0  # keskihajontaa suorasta (A54)
N_NAMED = 2  # nimetyt pisteet suoran kummallakin puolella


@lru_cache(maxsize=1)
def result() -> dict:
    path = Path(__file__).with_name("arena_experiment.json")
    return json.loads(path.read_text(encoding="utf-8"))


def line(rows: pl.DataFrame) -> tuple[float, float]:
    """Arenan pisteiden suora θ:n avulla: (kulmakerroin, taso)."""
    slope, level = np.polyfit(rows["theta"].to_numpy(), rows["rating"].to_numpy(), 1)
    return float(slope), float(level)


def models() -> pl.DataFrame:
    """Mallit, etäisyys suorasta (z) ja tieto siitä, nimetäänkö piste kuvassa."""
    rows = pl.DataFrame(result()["models"])
    slope, level = line(rows)
    left = pl.col("rating") - level - slope * pl.col("theta")
    rows = rows.with_columns(z=left / left.std(ddof=2)).sort("z", "model_id")
    index = pl.int_range(pl.len())
    return rows.with_columns(
        far=pl.col("z").abs() > FAR,
        named=(index < N_NAMED) | (index >= pl.len() - N_NAMED),
    )


def paragraphs(lang: str) -> list[str]:
    """Tulos ja rajoitukset; muotoilu kuten `sources.py`:ssä."""
    m = result()["main"]
    low, high = m["interval"]
    same, newer = (round(100 * m[k] / m["pairs"]) for k in ("pairs_same_order",
                                                             "pairs_newer_is_better"))  # fmt: skip

    def num(x: float) -> str:
        return f"{x:.2f}".replace(".", ",") if lang == "fi" else f"{x:.2f}"

    return [
        tr(
            lang,
            "**Ihmisten äänet:** järjestävätkö testit mallit samoin kuin ihmiset, jotka vertaavat "
            f"vastauksia sokkona? Pääosin kyllä. Vertasimme {m['n_models']} mallin "
            f"kyvykkyysarviota pisteisiin, jotka [Arena]({ARENA_URL}) on laskenut ihmisten "
            f"äänistä ([CC BY 4.0]({CC_BY_URL})).",
            "**Human votes:** do the tests rank models the same way as people who compare answers "
            f"blind? Mostly yes. We compared the capability estimates of {m['n_models']} models "
            f"with the scores that [Arena]({ARENA_URL}) has computed from human votes "
            f"([CC BY 4.0]({CC_BY_URL})).",
        ),
        tr(
            lang,
            "Uudemmat mallit ovat yleensä parempia molemmilla mittareilla. Yhteys näkyy silti "
            "myös, kun julkaisupäivän vaikutus poistetaan: järjestyskorrelaatio on "
            f"{num(m['partial_spearman'])} (epävarmuusväli {num(low)}–{num(high)}; "
            "0 = ei yhteyttä, 1 = sama järjestys). Katsoimme myös mallipareja, jotka "
            "julkaistiin enintään puolen "
            f"vuoden välein ja joiden ero Arenassa oli epävarmuutta suurempi. Testit valitsivat "
            f"saman mallin {same} %:ssa pareista, kun pelkkä "
            f"uudemman mallin valinta osui {newer} %:iin.",
            "Newer models are usually better on both measures. The link still shows when the "
            "effect of the release date is removed: the rank correlation is "
            f"{num(m['partial_spearman'])} (uncertainty interval {num(low)}–{num(high)}; 0 = no "
            "link, 1 = the same order). We also looked at pairs of models released at most half a "
            "year apart whose Arena scores differed by more than their uncertainty. The tests "
            f"picked the same model in {same}% of the pairs, while simply "
            f"picking the newer model was right in {newer}%.",
        ),
        tr(
            lang,
            "Ihmisten äänet kertovat, kumpi vastaus miellyttää enemmän, eivätkä ne mittaa samaa "
            "asiaa kuin testit. Tulos ei siis todista kyvykkyysarviota oikeaksi. Säännöt "
            "kirjattiin ennen kuin pisteitä verrattiin, ja koe laskettiin kerran joulukuun 2026 "
            "lopun tiedoilla.",
            "Human votes tell which answer people like more, which is not the same thing that the "
            "tests measure. The result therefore does not prove the capability estimate right. "
            "The rules were written down before the scores were compared, and the experiment was "
            "computed once with data from the end of December 2026.",
        ),
    ]


def caption(lang: str) -> str:
    m = result()["main"]
    n = len(m["far_from_line"])
    return tr(
        lang,
        "Jokainen piste on yksi malli. Viivan yläpuolella olevat mallit saivat ihmisiltä "
        "paremmat pisteet kuin suora ennustaisi, alapuolella olevat huonommat. Selvästi viivasta "
        f"poikkeaa {n} mallia {m['n_models']}:stä (yli kaksi keskihajontaa); sattumaltakin niitä "
        "olisi noin 10. Parhaat mallit ovat lähes kaikki viivan alla, koska yhteys kaartuu "
        "yläpäässä. Kaartumisen syytä emme tiedä. Yksittäisen mallin ero voi johtua myös siitä, "
        "että testeissä ja Arenassa on käytetty mallin eri asetuksia. Arenan pisteet: CC BY 4.0, "
        "muokattu (yksi asetus mallia kohti, nimet yhtenäistetty, luvut pyöristetty).",
        "Each dot is one model. Models above the line got better scores from people than the "
        f"straight line would predict, and those below it got worse ones. {n} of the "
        f"{m['n_models']} models are clearly off the line (more than two standard deviations); "
        "about 10 would be by chance. Almost all of the best models are below the line because "
        "the link bends at the top. We do not know why it bends. A single model can also differ "
        "because the tests and Arena used different settings of the model. Arena scores: CC BY "
        "4.0, modified (one setting per model, names matched, figures rounded).",
    )


def axis_titles(lang: str) -> tuple[str, str]:
    return (
        tr(lang, "Kyvykkyys testeissä (θ)", "Capability on tests (θ)"),
        tr(lang, "Arenan pisteet", "Arena score"),
    )


def group_names(lang: str) -> tuple[str, str]:
    """(lähellä suoraa, selvästi poikkeava)."""
    return (
        tr(lang, "Mallit", "Models"),
        tr(lang, "Poikkeaa selvästi viivasta", "Clearly off the line"),
    )


def alt(lang: str) -> str:
    return tr(
        lang,
        "Mallien kyvykkyys testeissä ja Arenan pisteet: pisteet nousevat kyvykkyyden mukana. "
        "Samat luvut ovat taulukossa kuvan alla.",
        "Models' capability on tests and their Arena scores: the scores rise with capability. "
        "The same figures are in the table below the chart.",
    )
