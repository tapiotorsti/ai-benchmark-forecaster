"""Pistekirja-sivun laskenta ja tekstit (A41): rintama- ja testitulosennusteiden toteutuminen.

Hutien selitykset kootaan luvuista (mittausvirhe, saman mallin ja saman testin muut virheet).
Ne kertovat, mihin huti sopii, eivät syytä mallin tulokseen.
"""

from __future__ import annotations

import polars as pl

from forecaster.dashboard.i18n import tr
from forecaster.models.scorecard import MIN_MODELS_CI, TARGET, first_per

# Huti kuvataan mallin tai testin yhteiseksi poikkeamaksi, kun muiden virheiden keskiarvo on
# samansuuntainen ja vähintään tämän kokoinen ja muita tuloksia on tarpeeksi (esitystapa).
MIN_SHARED_ERROR = 0.05
MIN_OTHERS = 3
WIDE_CI = 0.2  # tätä leveämmästä epävarmuusvälistä huomautetaan (esitystapa)


def named(rows: pl.DataFrame, models: dict[str, str], tests: dict[str, str]) -> pl.DataFrame:
    """Lisää näytettävät nimet (tunniste, jos nimeä ei ole)."""
    return rows.with_columns(
        model=pl.col("model_id").replace_strict(models, default=pl.col("model_id")),
        test=pl.col("benchmark_id").replace_strict(tests, default=pl.col("benchmark_id")),
    )


def per_model(rows: pl.DataFrame) -> pl.DataFrame:
    """Rintamaennusteet malleittain: ensimmäinen ennuste, ennusteiden ja osumien määrä ja
    kuvaajan nimi, josta näkyvät myös myöhempien ennusteiden hudit."""
    counts = rows.group_by("model_id").agg(n=pl.len(), hits=pl.col("inside").sum())
    out = first_per(rows, ["model_id"]).join(counts, on="model_id").sort("resolved", "model_id")
    return out.with_columns(label=pl.format("{} ({}/{})", "model", "hits", "n"))


def frontier_misses(rows: pl.DataFrame, se: dict[str, float], lang: str) -> list[str]:
    """Mallit, joilla yksikin ennuste meni ohi: suurin ohitus ja osumien määrä."""
    out = []
    counts = {r["model_id"]: r for r in per_model(rows).iter_rows(named=True)}
    worst = rows.filter(~pl.col("inside")).sort("outside", "model_id", descending=True)
    for r in worst.unique("model_id", keep="first", maintain_order=True).iter_rows(named=True):
        up, s, c = r["error"] > 0, se.get(r["model_id"]), counts[r["model_id"]]
        text = tr(
            lang,
            f"**{r['model']}** (julkaistu {r['resolved']}): {c['hits']}/{c['n']} ennusteesta "
            f"osui. Suurin ohitus oli {r['outside']:.2f} θ välin "
            f"{'yläpuolelle' if up else 'alapuolelle'}: toteuma θ {r['y']:.2f}, ennuste "
            f"{r['p10']:.2f}–{r['p90']:.2f} ({r['date']}).",
            f"**{r['model']}** (released {r['resolved']}): {c['hits']}/{c['n']} forecasts hit. "
            f"The largest miss was {r['outside']:.2f} θ {'above' if up else 'below'} the "
            f"interval: outcome θ {r['y']:.2f}, forecast {r['p10']:.2f}–{r['p90']:.2f} "
            f"({r['date']}).",
        )
        if s is not None and r["outside"] <= s:
            text += tr(
                lang,
                f" Ohitus on enintään mallin oman arvion keskivirheen ({s:.2f}, ennusteen "
                "käyttämä) kokoinen, joten mittausvirhe voi riittää selitykseksi.",
                f" The miss is no larger than the standard error of the model's own estimate "
                f"({s:.2f}, as used by the forecast), so measurement error may be "
                "enough to explain it.",
            )
        elif s is not None:
            text += tr(
                lang,
                f" Ohitus on suurempi kuin mallin oman arvion keskivirhe ({s:.2f}, "
                "ennusteen käyttämä).",
                f" The miss is larger than the standard error of the model's own estimate "
                f"({s:.2f}, as used by the forecast).",
            )
        out.append(text)
    return out


def _others(rows: pl.DataFrame, key: str, r: dict) -> tuple[float, int]:
    same = rows.filter(pl.col(key) == r[key])
    n = same.height - 1
    return ((same["error"].sum() - r["error"]) / n if n else 0.0), n


def test_misses(rows: pl.DataFrame, lang: str, top: int = 5) -> list[str]:
    """Testitulosennusteiden suurimmat ohitukset. rows: yksi rivi per malli ja testi."""
    out = []
    worst = rows.filter(~pl.col("inside")).sort("outside", "model_id", descending=True).head(top)
    for r in worst.iter_rows(named=True):
        sign = 1 if r["error"] > 0 else -1
        text = tr(
            lang,
            f"**{r['model']} – {r['test']}**: tulos {100 * r['y']:.0f} %, ennuste "
            f"{100 * r['p10']:.0f}–{100 * r['p90']:.0f} %.",
            f"**{r['model']} – {r['test']}**: score {100 * r['y']:.0f}%, forecast "
            f"{100 * r['p10']:.0f}–{100 * r['p90']:.0f}%.",
        )
        shared, checked = [], []
        for key, fi, en in (
            ("model_id", "mallin muut tulokset", "the model's other scores"),
            ("benchmark_id", "muiden mallien tulokset tässä testissä",
             "other models' scores on this test"),
        ):  # fmt: skip
            mean, n = _others(rows, key, r)
            if n >= MIN_OTHERS:
                checked.append(tr(lang, fi, en))
            if n >= MIN_OTHERS and sign * mean >= MIN_SHARED_ERROR:
                word = tr(lang, "parempia" if sign > 0 else "heikompia",
                          "better" if sign > 0 else "worse")  # fmt: skip
                shared.append(tr(
                    lang,
                    f"{fi} olivat keskimäärin {100 * abs(mean):.0f} prosenttiyksikköä ennustettua "
                    f"{word} ({n} tulosta)",
                    f"{en} were on average {100 * abs(mean):.0f} percentage points {word} than "
                    f"forecast ({n} scores)",
                ))  # fmt: skip
        if shared:
            joined = tr(lang, " ja ", " and ").join(shared)
            text += tr(lang, " Samaan suuntaan: ", " Same direction: ") + joined + "."
        elif checked:
            joined = tr(lang, " ja ", " and ").join(checked)
            text += tr(lang, " Ei selvää samansuuntaista poikkeamaa: ",
                       " No clear deviation in the same direction: ") + joined + "."  # fmt: skip
        else:
            text += tr(
                lang,
                " Mallilla ja testillä on liian vähän muita tuloksia, jotta poikkeamaa voisi "
                "verrata.",
                " The model and the test have too few other results to compare the deviation with.",
            )
        out.append(text)
    return out


def hits(acc: dict, rows: pl.DataFrame) -> str | None:
    """Osumat muodossa "3/6", kun malleja on liian vähän prosenttiluvulle (ei epävarmuusväliä)."""
    return f"{rows['inside'].sum()}/{rows.height}" if acc["coverage_ci"] is None else None


def verdict(acc: dict, lang: str) -> str:
    """Yhden virkkeen tulkinta osuvuudesta tavoitteeseen (80 %) nähden."""
    ci = acc["coverage_ci"]
    if ci is None:
        return tr(
            lang,
            f"Toteumia on vasta {acc['n_models']} mallista, joten osuvuudesta ei voi vielä "
            f"päätellä mitään (epävarmuusväli lasketaan, kun malleja on {MIN_MODELS_CI}).",
            f"There are outcomes for only {acc['n_models']} models so far, so nothing can be "
            f"concluded about the accuracy yet (an uncertainty interval is computed from "
            f"{MIN_MODELS_CI} models on).",
        )
    lo, hi = ci
    span = tr(lang, f"90 %:n epävarmuusväli {100 * lo:.0f}–{100 * hi:.0f} %",
              f"90% uncertainty interval {100 * lo:.0f}–{100 * hi:.0f}%")  # fmt: skip
    if lo > TARGET:
        return tr(
            lang,
            f"Osuvuus on ollut tavoitetta suurempi ({span}), eli välit ovat olleet liian leveitä.",
            f"The accuracy has been above the target ({span}), so the intervals have been too "
            "wide.",
        )
    if hi < TARGET:
        return tr(
            lang,
            f"Osuvuus on jäänyt tavoitteesta ({span}): välit ovat olleet liian kapeita tai "
            "ennusteet järjestelmällisesti liian matalia tai korkeita.",
            f"The accuracy has been below the target ({span}): the intervals have been too narrow "
            "or the forecasts systematically too low or too high.",
        )
    wide = hi - lo > WIDE_CI
    return tr(
        lang,
        f"Osuvuus ei poikkea havaittavasti 80 %:n tavoitteesta"
        f"{', mutta epävarmuus on suuri' if wide else ''} ({span}).",
        f"The accuracy does not differ detectably from the 80% target"
        f"{', but the uncertainty is large' if wide else ''} ({span}).",
    )
