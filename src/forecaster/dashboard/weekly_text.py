"""Viikkokatsauksen (A42) tekstit suomeksi ja englanniksi. Tekstit kootaan pelkistä luvuista.

Sama teksti näkyy dashboardissa, staattisella sivulla ja RSS-syötteessä, joten se on
muotoilematonta (ei Markdownia eikä HTML:ää).
"""

from __future__ import annotations

from datetime import date

from forecaster.dashboard.i18n import tr
from forecaster.weekly import HORIZON_MONTHS, MIN_MOVE

# Tätä pienempi ennusteen muutos (θ) kerrotaan ennallaan pysyneenä, ja pienempää osaa ei
# mainita (esitystapa; simuloinnin kohina on noin 0.005 θ).
MIN_CHANGE = 0.1
MIN_PART = 0.03


def day_text(x, lang: str) -> str:
    d = date.fromisoformat(str(x)[:10])
    return f"{d.day}.{d.month}.{d.year}" if lang == "fi" else f"{d.day} {d:%b} {d.year}"


def _join(items: list[str], lang: str) -> str:
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + tr(lang, " ja ", " and ") + items[-1]


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _theta(x: float, se: float | None) -> str:
    return f"{x:.2f}" + (f" ± {se:.2f}" if se is not None else "") + " θ"


def title(r: dict, lang: str) -> str:
    return tr(lang, f"Viikkokatsaus {day_text(r['end'], lang)}",
              f"Weekly review, {day_text(r['end'], lang)}")  # fmt: skip


def _leader(r: dict, lang: str) -> str:
    old, new = r["leader_before"], r["leader_after"]
    level = _theta(new["theta"], new["se"])
    if new["model_id"] == old["model_id"]:
        return tr(lang, f"{new['name']} on edelleen kärjessä ({level}).",
                  f"{new['name']} is still in the lead ({level}).")  # fmt: skip
    text = tr(lang, f"{new['name']} nousi kärkeen ({level}).",
              f"{new['name']} took the lead ({level}).")  # fmt: skip
    if r["leader_was_known"]:
        text += tr(lang, " Malli oli mukana jo edellisessä vertailussa.",
                   " The model was already in the previous comparison.")  # fmt: skip
    now = r["previous_leader_now"]
    if now is not None:
        text += tr(
            lang,
            f" Edellinen kärki {old['name']} on nyt {_theta(now['theta'], now['se'])}.",
            f" The previous leader, {old['name']}, is now at {_theta(now['theta'], now['se'])}.",
        )
    return text


def _forecast(r: dict, lang: str) -> str:
    f = r["forecast"]
    change = f["p50_after"] - f["p50_before"]
    target = day_text(f["target"], lang)
    if abs(change) < MIN_CHANGE:
        return tr(
            lang,
            f"Ennuste päivälle {target} pysyi käytännössä ennallaan ({f['p50_after']:.1f} θ).",
            f"The forecast for {target} stayed practically the same ({f['p50_after']:.1f} θ).",
        )
    return tr(
        lang,
        f"Ennuste päivälle {target} {'nousi' if change > 0 else 'laski'} {abs(change):.2f} θ "
        f"tasolle {f['p50_after']:.1f} θ.",
        f"The forecast for {target} {'rose' if change > 0 else 'fell'} by {abs(change):.2f} θ "
        f"to {f['p50_after']:.1f} θ.",
    )


def lead(r: dict, lang: str) -> str:
    """Katsauksen kaksi tärkeintä asiaa: kärki ja ennuste."""
    return f"{_leader(r, lang)} {_forecast(r, lang)}"


def _causes(r: dict, lang: str) -> list[str]:
    f = r["forecast"]
    if abs(f["p50_after"] - f["p50_before"]) < MIN_CHANGE:
        return []
    parts = [
        (f["from_reestimation"], tr(lang, "aiempien mallien arvioiden muuttuminen",
                                    "revised estimates of earlier models")),
        (f["from_new_models"], tr(lang, "uudet mallit", "new models")),
        (f["from_time"], tr(lang, "ajan kuluminen", "the passage of time")),
    ]  # fmt: skip
    big = sorted((p for p in parts if abs(p[0]) >= MIN_PART), key=lambda p: -abs(p[0]))
    if not big:
        return [tr(lang, "Muutos koostuu useasta pienestä osasta.",
                   "The change consists of several small parts.")]  # fmt: skip
    listed = _join([f"{name} {x:+.2f} θ" for x, name in big], lang)
    return [
        tr(lang, f"Muutoksen suurimmat osat: {listed}.", f"Largest parts of the change: {listed}.")
    ]


def _new_models(r: dict, lang: str) -> list[str]:
    out = []
    for m in r["new_models"]:
        text = f"{m['name']} ({m['provider'].replace(',', ', ')}): {_theta(m['theta'], m['se'])}"
        text += (
            tr(lang, f", sija {m['rank']}", f", rank {m['rank']}")
            if m["rank"] is not None
            else tr(lang, ", arvio liian epävarma sijoitukseen", ", too uncertain to rank")
        )
        text += tr(lang, f", julkaistu {day_text(m['release_date'], lang)}",
                   f", released {day_text(m['release_date'], lang)}")  # fmt: skip
        if m["record"]:
            text += tr(lang, ". Ennätys julkaisuhetkellään", ". A record at its release")
        out.append(text + ".")
    return out or [tr(lang, "Ei uusia malleja.", "No new models.")]


def _moves(r: dict, lang: str) -> list[str]:
    out = []
    for m in r["moves"]:
        text = f"{m['name']}: {m['before']:.2f} → {m['after']:.2f} θ"
        if m["n_new_results"]:
            n = m["n_new_results"]
            text += tr(lang, f" ({_count(n, 'uusi tulos', 'uutta tulosta')})",
                       f" ({_count(n, 'new result', 'new results')})")  # fmt: skip
        out.append(text + ".")
    if (more := r["n_moves"] - len(r["moves"])) > 0:
        out.append(tr(lang, f"Lisäksi {_count(more, 'muu malli', 'muuta mallia')}.",
                      f"And {_count(more, 'other model', 'other models')}."))  # fmt: skip
    return out


def _results(r: dict, lang: str) -> list[str]:
    res = r["results"]
    if res is None:
        return [tr(lang, "Viikon datapaketteja ei ole tallessa, joten uusia tuloksia ei voi "
                   "laskea.", "The week's data packages were not kept, so new results cannot be "
                   "counted.")]  # fmt: skip
    if not res["n"]:
        return [tr(lang, "Ei uusia tuloksia.", "No new results.")]
    out = [
        tr(
            lang,
            f"{_count(res['n'], 'uusi tulos', 'uutta tulosta')}, "
            f"{_count(res['n_models'], 'malli', 'mallia')}, "
            f"{_count(len(res['tests']), 'testi', 'testiä')}.",
            f"{_count(res['n'], 'new result', 'new results')} for "
            f"{_count(res['n_models'], 'model', 'models')} on "
            f"{_count(len(res['tests']), 'test', 'tests')}.",
        )
    ]
    fresh = [t for t in res["tests"] if t["benchmark_id"] in res["new_tests"]]
    if fresh:
        names = _join([f"{t['name']} ({t['n']})" for t in fresh], lang)
        out.append(tr(lang, f"Uusi testi datassa: {names}." if len(fresh) == 1
                      else f"Uusia testejä datassa: {names}.",
                      f"New in the data: {names}."))  # fmt: skip
    most = [t for t in res["tests"] if t not in fresh][:3]
    if most:
        names = _join([f"{t['name']} ({t['n']})" for t in most], lang)
        out.append(tr(lang, f"Eniten uusia tuloksia muissa testeissä: {names}." if fresh
                      else f"Eniten uusia tuloksia: {names}.",
                      f"Most new results on other tests: {names}." if fresh
                      else f"Most new results: {names}."))  # fmt: skip
    return out


def _outcomes(r: dict, lang: str) -> list[str]:
    out = [
        tr(
            lang,
            f"{p['name']}: {p['hits']}/{p['n']} aiemmasta viikkoennusteesta osui välille.",
            f"{p['name']}: {p['hits']} of {p['n']} earlier weekly forecasts hit the interval.",
        )
        for p in r["record_forecasts"]
    ]
    t = r["resolved_tests"]
    if t is None:
        out.append(
            tr(
                lang,
                "Testitulosennusteiden ratkeamista ei tarkistettu tällä viikolla.",
                "Test-result forecasts were not checked for outcomes this week.",
            )
        )
    elif t["n"]:
        out.append(
            tr(
                lang,
                f"Testitulosennusteita ratkesi {t['n']}, ja {t['hits']} osui välille.",
                f"{_count(t['n'], 'test-result forecast was', 'test-result forecasts were')} "
                f"resolved, and {t['hits']} hit the interval.",
            )
        )
    return out or [tr(lang, "Yhtään ennustetta ei ratkennut.", "No forecasts were resolved.")]


def sections(r: dict, lang: str) -> list[tuple[str, list[str]]]:
    """(otsikko, luettelon rivit). Tyhjä osio jätetään pois."""
    all_ = [
        (tr(lang, "Miksi ennuste muuttui", "Why the forecast changed"), _causes(r, lang)),
        (tr(lang, "Uudet mallit", "New models"), _new_models(r, lang)),
        (tr(lang, f"Arvio muuttui vähintään {MIN_MOVE} θ", f"Estimate moved by {MIN_MOVE} θ "
            "or more"), _moves(r, lang)),
        (tr(lang, "Uudet testitulokset", "New test results"), _results(r, lang)),
        (tr(lang, "Ratkenneet ennusteet", "Resolved forecasts"), _outcomes(r, lang)),
    ]  # fmt: skip
    return [(h, rows) for h, rows in all_ if rows]


def note(r: dict, lang: str) -> str:
    """Mitä verrattiin, ja jälkikäteen kootun katsauksen merkintä."""
    text = tr(
        lang,
        f"Vertailu: {day_text(r['start'], lang)} ja {day_text(r['end'], lang)}. θ on mallin "
        "arvioitu kyvykkyys ja ± sen keskivirhe. Kun mallien ero on keskivirheiden luokkaa, "
        "järjestys on epävarma. Ennusteen luku on ennustejakauman keskikohta (P50) uudelle "
        f"ennätysmallille {HORIZON_MONTHS} kuukauden päästä, ei varma ennuste. "
        "Uusi malli tarkoittaa mallia, joka tuli mukaan laskentaan tällä viikolla; se on "
        "voitu julkaista aiemmin.",
        f"Compared: {day_text(r['start'], lang)} and {day_text(r['end'], lang)}. θ is a model's "
        "estimated capability and ± its standard error. When the gap between models is about the "
        "size of the standard errors, their order is uncertain. The forecast figure is the "
        "midpoint (P50) of the forecast distribution for a new record-setting model in "
        f"{HORIZON_MONTHS} months, not a certain prediction. A new model is one that "
        "entered the calculation this week; it may have been released earlier.",
    )
    if r.get("cautious_se"):
        text += tr(
            lang,
            " Keskivirhe on varovainen arvio; ennuste käyttää toista, yleensä pienempää "
            "keskivirhettä, ja sijoitukseen otetaan mallit, joilla se on riittävän pieni.",
            " The standard error is a cautious estimate; the forecast uses a different, usually "
            "smaller one, and models are ranked if that one is small enough.",
        )
    if len(set(r["method_versions"])) > 1:
        text += tr(
            lang,
            f" Ennustemenetelmä vaihtui välillä. Molemmat ennusteet on laskettu tähän versiolla "
            f"{r['method_versions'][-1]}, joten aiempi luku voi poiketa silloin julkaistusta.",
            f" The forecast method changed in between. Both forecasts are computed here with "
            f"version {r['method_versions'][-1]}, so the earlier figure may differ from the one "
            "published at the time.",
        )
    if r["record_forecasts"] or (r["resolved_tests"] or {}).get("n"):
        text += tr(
            lang,
            " Osuma tarkoittaa tulosta ennusteen 80 %:n välillä (P10–P90). Saman mallin "
            "peräkkäiset ennusteet ovat lähes samoja, joten ne eivät ole erillisiä näyttöjä.",
            " A hit means a result within the 80% interval of the forecast (P10–P90). Successive "
            "forecasts for the same model are nearly identical, so they are not separate pieces "
            "of evidence.",
        )
    if r["retrospective"]:
        text += tr(
            lang,
            f" Katsaus on koottu jälkikäteen {day_text(r['compiled'], lang)} silloin "
            "tallennetuista ajoista.",
            f" This review was compiled afterwards, on {day_text(r['compiled'], lang)}, from the "
            "runs saved at the time.",
        )
    return text
