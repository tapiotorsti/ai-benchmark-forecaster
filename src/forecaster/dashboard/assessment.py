"""Etusivun sanallinen arvio: miksi ennuste näyttää siltä miltä näyttää.

Tekstit kootaan ennusteen omista luvuista, joten ne päivittyvät datan mukana. Mukana on vain
väitteitä, jotka seuraavat menetelmästä tai lasketuista luvuista; syitä mallien kehitykseen
(laskentateho, investoinnit) ei arvioida, koska niistä ei ole dataa.
"""

from __future__ import annotations

from datetime import date

import polars as pl

from forecaster.dashboard.data import _join
from forecaster.dashboard.i18n import tr
from forecaster.models.forecaster import add_months

# Tätä pienempää eroa trendiin (θ) ei selitetä (esitystapa, ei tilastollinen raja).
MIN_GAP = 0.1
# Pienempää rintamavalinnan harhaa (θ) ei mainita (esitystapa).
MIN_BIAS = 0.05
# Jos viimeisin ennätys on tätä vanhempi, kerrotaan aineiston ikä (esitystapa).
STALE_MONTHS = 6


def trend_at(band: pl.DataFrame, day: date) -> float | None:
    """Trendin mediaani päivänä `day` (lineaarinen interpolointi kuukausipisteiden välillä)."""
    b = band.sort("date")
    before, after = b.filter(pl.col("date") <= day), b.filter(pl.col("date") >= day)
    if before.is_empty() or after.is_empty():
        return None
    lo, hi = before.row(-1, named=True), after.row(0, named=True)
    span = (hi["date"] - lo["date"]).days
    w = (day - lo["date"]).days / span if span else 0.0
    return lo["trend_p50"] + w * (hi["trend_p50"] - lo["trend_p50"])


def _windows(fc: dict, as_of: date) -> list[int]:
    """Sovitusikkunat (kk), jotka olivat mukana ennusteessa (A28)."""
    starts = set(fc.get("fit_window_starts") or [])
    return [w for w in fc.get("fit_windows_months") or [] if add_months(as_of, -w) in starts]


def _pace(fc: dict, as_of: date, lang: str) -> str:
    slope, full = fc["slope_per_year"], fc.get("linear_slope_per_year")
    recent, year = fc.get("recent_slope_per_year"), fc["fit_start"].year
    text = tr(
        lang,
        f"**Vauhti.** Aineistossa on {fc['n_frontier']} ennätysmallia vuodesta {year} alkaen. "
        f"Ennuste olettaa vauhdin jatkuvan noin {slope:.1f} θ:ssa vuodessa.",
        f"**Pace.** The data has {fc['n_frontier']} record-setting models since {year}. The "
        f"forecast assumes that progress continues at about {slope:.1f} θ per year.",
    )
    if windows := _windows(fc, as_of):
        text += tr(
            lang,
            f" Se yhdistää koko jakson ja viimeisten {_join([str(w) for w in windows], 'ja')} "
            "kuukauden sovituksia, joten tuore vauhti painottuu.",
            f" It combines fits over the whole period and the last "
            f"{_join([str(w) for w in windows], 'and')} months, so the recent pace gets more "
            "weight.",
        )
    if recent is None or full is None:
        return text
    if fc["model"] == "piecewise":
        faster = recent > full
        return text + tr(
            lang,
            f" Viimeisen vuoden aikana vauhti on ollut {'nopeampi' if faster else 'hitaampi'} "
            f"({recent:.1f}) kuin koko jaksolla keskimäärin ({full:.1f}).",
            f" Over the past year the pace has been {'faster' if faster else 'slower'} "
            f"({recent:.1f}) than the average of the whole period ({full:.1f}).",
        )
    return text + tr(
        lang,
        f" Viimeisen vuoden vauhti ({recent:.1f}) ei poikkea aiemmasta niin selvästi, että ero "
        "erottuisi sattumasta. Pisteitä on vähän, joten todellinen muutos voi jäädä "
        "huomaamatta.",
        f" The pace of the past year ({recent:.1f}) does not differ from the earlier pace "
        "clearly enough to be told apart from chance. There are few points, so a real change "
        "could go unnoticed.",
    )


def _level(
    fc: dict, h: dict, trend_now: float | None, used: pl.DataFrame, as_of: date, lang: str
) -> str | None:
    if trend_now is None:
        return None
    cur = fc["current_frontier_theta"]
    gap, rise = cur - trend_now, h["prediction_p10_p50_p90"][1] - cur
    leader = used.filter(pl.col("model_id") == fc["frontier_models"][-1])
    se = leader["theta_se"][0] if leader.height else None
    if abs(gap) < MIN_GAP:
        text = tr(
            lang,
            "**Lähtötaso.** Korkein kyvykkyysarvio on nyt lähellä trendiviivaa.",
            "**Starting level.** The highest capability estimate is now close to the trend line.",
        )
    else:
        above = gap > 0
        noise = se is not None and abs(gap) < se
        text = tr(
            lang,
            f"**Lähtötaso.** Korkein kyvykkyysarvio on nyt {abs(gap):.1f} θ trendiviivan "
            f"{'yläpuolella' if above else 'alapuolella'}"
            f"{' (ero on mittausvirheen rajoissa)' if noise else ''}. Ennuste seuraa trendiä "
            "eikä viimeisintä ennätystä.",
            f"**Starting level.** The highest capability estimate is now {abs(gap):.1f} θ "
            f"{'above' if above else 'below'} the trend line"
            f"{' (within the measurement error)' if noise else ''}. The forecast follows the "
            "trend rather than the latest record.",
        )
    if rise > 0:
        text += tr(
            lang,
            f" Nousu nykyisestä kärjestä {h['months']} kuukaudessa on siksi {rise:.1f} θ.",
            f" The rise from the current best in {h['months']} months is therefore {rise:.1f} θ.",
        )
    if leader.height and leader["release_date"][0] < add_months(as_of, -STALE_MONTHS):
        rec, newest = leader["release_date"][0], used["release_date"].max()
        text += tr(
            lang,
            f" Viimeisin ennätys on päivältä {rec}, ja uusin malli tässä aineistossa on "
            f"julkaistu {newest}. Ero trendiin voi johtua puuttuvista tuloksista.",
            f" The latest record is from {rec}, and the newest model in this data was released "
            f"on {newest}. The gap to the trend may be due to missing results.",
        )
    return text


def _interval(h: dict, lang: str) -> str:
    p10, _, p90 = h["prediction_p10_p50_p90"]
    m = h["months"]
    return tr(
        lang,
        f"**Väli.** Jos uusi ennätysmalli julkaistaan {m} kuukauden päästä, sen pitäisi osua "
        f"välille θ {p10:.1f}–{p90:.1f} noin kahdeksassa tapauksessa kymmenestä. Tämä on tavoite, "
        "jonka toteutumista ei ole vielä todennettu. Leveys tulee trendin epävarmuudesta ja "
        "siitä, että yksittäiset mallit poikkeavat trendistä.",
        f"**Interval.** If a new record-setting model is released {m} months from now, it should "
        f"fall within θ {p10:.1f}–{p90:.1f} in about eight cases out of ten. This is a target "
        "that has not yet been verified. The width comes from the uncertainty of the trend and "
        "from individual models deviating from it.",
    )


def _limit(it: dict | None, domain: str, lang: str) -> str | None:
    ce = (it or {}).get("ceiling")
    if not ce or not (it["current_beyond_ceiling"] or it["beyond_ceiling_p50"]):
        return None
    if it["current_beyond_ceiling"]:
        when = tr(lang, "Jo nykyinen kärki on", "The current best is already")
    else:
        m = min(it["beyond_ceiling_p50"])
        when = tr(
            lang,
            f"Ennusteen keskikohta on {m} kuukauden päässä",
            f"In {m} months the midpoint of the forecast is",
        )
    sub = domain != "overall"
    return tr(
        lang,
        f"**Testien rajat.** {when} tasolla (yli θ {ce['theta']:.1f}), jolla hyvin mitatut "
        f"testit{' tällä osa-alueella' if sub else ''} erottelevat malleja enää heikosti. Raja "
        f"on sopimus, ja sen määrää yksi testi ({ce['name']}). Ennustetta on silloin vaikea "
        "tarkistaa.",
        f"**Limits of the tests.** {when} at a level (above θ {ce['theta']:.1f}) where "
        f"well-measured benchmarks{' in this domain' if sub else ''} separate models only "
        f"weakly. The limit is a convention set by a single benchmark ({ce['name']}). The "
        "forecast is then hard to check.",
    )


def _bias(fc: dict, h: dict, lang: str) -> str | None:
    sb = fc.get("selection_bias") or {}
    b = (sb.get("horizon_bias") or {}).get(h["months"]) if sb.get("status") == "ok" else None
    if b is None or abs(b) < MIN_BIAS:
        return None
    m, corrected = h["months"], h["prediction_p10_p50_p90"][1] - b
    if b < 0:
        return tr(
            lang,
            "**Mittausvirheen vaikutus.** Simulaatiossa mittausvirhe laski ennustetta. Korjattu "
            f"arvio todellisesta kyvykkyydestä {m} kuukauden päässä on {-b:.2f} θ ennustetta "
            f"korkeampi (θ {corrected:.2f}). Korjaus on likimääräinen.",
            "**Effect of measurement error.** In simulation, measurement error lowered the "
            f"forecast. The corrected estimate of true capability in {m} months is {-b:.2f} θ "
            f"higher than the forecast (θ {corrected:.2f}). The correction is approximate.",
        )
    return tr(
        lang,
        "**Ennätysten harha.** Ennätyksen tekee helpommin malli, jonka tulos sattui olemaan "
        f"liian hyvä. Todellinen kyvykkyys {m} kuukauden päässä on arviolta {b:.2f} θ ennustetta "
        f"matalampi (θ {corrected:.2f}). Korjaus on likimääräinen.",
        "**Bias of records.** A model whose results happened to be too good sets a record more "
        f"easily. True capability in {m} months is estimated to be {b:.2f} θ lower than the "
        f"forecast (θ {corrected:.2f}). The correction is approximate.",
    )


def _missing(lang: str) -> str:
    return tr(
        lang,
        "**Mitä ei ole mukana.** Ennuste perustuu vain testituloksiin ja julkaisupäiviin. Se ei "
        "ota huomioon laskentatehoa, investointeja tai tiedossa olevia julkaisuja, eikä se "
        "ennakoi kehityksen kiihtymistä tai hidastumista.",
        "**What is not included.** The forecast is based only on benchmark results and release "
        "dates. It does not take into account computing power, investment or announced "
        "releases, and it does not anticipate progress speeding up or slowing down.",
    )


def assessment(
    fc: dict,
    band: pl.DataFrame,
    it: dict | None,
    used: pl.DataFrame,
    as_of: date,
    domain: str = "overall",
    lang: str = "fi",
) -> tuple[list[str], list[str]]:
    """(miksi ennuste on tällä tasolla, mikä siinä on epävarmaa) lyhyinä kappaleina.

    used: ennusteen syötteenä olevat mallit (data.forecast_input)."""
    h = next((h for h in fc["horizons"] if h["months"] == 12), fc["horizons"][0])
    why = [
        _pace(fc, as_of, lang),
        _level(fc, h, trend_at(band, as_of), used, as_of, lang),
        _interval(h, lang),
    ]
    caveats = [_missing(lang), _limit(it, domain, lang), _bias(fc, h, lang)]
    return [w for w in why if w], [c for c in caveats if c]
