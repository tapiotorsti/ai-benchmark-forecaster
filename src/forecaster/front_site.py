"""Kevyt staattinen sivusto: etusivu, mallihaku, sivu jokaiselle mallille ja viikkokatsaukset.

Sivut lasketaan julkisesta kannasta (`forecaster export-public`) ja omasta hintakannasta, joten
niillä on vain julkaistavaa dataa. Luvut tulevat samoista funktioista kuin dashboardissa. Linkit
ovat suhteellisia, joten sivusto toimii missä tahansa osoitteessa. Viikkokatsausten ja syötteen
osoitteet ovat samat kuin weekly_site.py:ssä; katsausten luettelo on tiedostossa weekly.html.
"""

from __future__ import annotations

import json
import posixpath
import re
import tempfile
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

import polars as pl

from forecaster.config import Paths, load_forecast, load_vendor_prices
from forecaster.dashboard import arena, data, profile, scorecard, sources
from forecaster.dashboard import weekly_text as wt
from forecaster.dashboard.i18n import tr
from forecaster.db.repository import Repository
from forecaster.ledger import LEDGER_URL
from forecaster.models.forecaster import add_months, prospective_calibration
from forecaster.models.scorecard import accuracy, frame, frontier_rows, vintage_rows
from forecaster.weekly_site import APP_LANG, APP_URL, FOLDER, SITE_URL, site_files

ASSETS = Path(__file__).parent / "site_assets"
REPO_URL = sources.REPO_URL
NAME = "AI Capability Forecast"
CHART_MONTHS = 12
N_TOP = 10


@dataclass
class SiteData:
    """Kaikki, mitä sivuilla näytetään."""

    today: date
    catalog: pl.DataFrame
    ranked: pl.DataFrame  # mallit asteikolla: theta, shown_se, rank, n_domains
    cautious: bool
    n_compared: int
    fixed: frozenset[str]  # asteikon ankkurit: θ on sopimus
    max_se: float
    results: dict[str, pl.DataFrame]
    missing: dict[str, pl.DataFrame]
    result_coverage: float | None
    offers: dict[str, tuple[list, object]]
    changes: dict[str, list[profile.PriceChange]]
    forecast: dict
    band: pl.DataFrame
    leader: dict | None
    live: dict | None
    live_hits: str | None
    vintage: dict | None
    reviews: list[dict]
    fitted: date  # milloin arviot laskettiin
    prices_at: date | None
    # Vain avoimeen dataan (open_data.py)
    irt_run_id: str
    params: pl.DataFrame
    live_rows: pl.DataFrame  # toteutuneet rintamaennusteet
    resolved_rows: pl.DataFrame  # toteutuneet testitulosennusteet


def load(paths: Paths, today: date, db: Path) -> SiteData:
    """db: julkinen kanta (export_public)."""
    ff = load_forecast(paths)
    files = load_vendor_prices(paths)
    with Repository.connect(db, read_only=True) as r:
        run = r.latest_run_id()
        if run is None:
            raise RuntimeError("Julkisessa kannassa ei ole IRT-ajoa")
        scores, catalog = r.get_models_overview(run), r.get_model_catalog()
        params, tests = r.get_benchmark_params(run), r.get_benchmark_domains()
        obs = r.get_observation_matrix("overall", exclude_outliers=False)
        fit_obs = r.get_observation_matrix("overall", exclude_outliers=True)
        cov, info, outliers = r.get_theta_covariance(run), r.get_run_info(run), r.get_outliers()
        history, stored = r.get_capability_forecast_history(), r.get_latest_forecasts()
        vintage, res = r.get_latest_vintage_backtest(), r.get_latest_result_forecasts()
        reviews = r.get_weekly_reviews()
    converged = info and info["converged"]
    view = data.comparison(scores, cov, converged, ff)
    shown, cautious = data.with_cautious_se(scores, cov, converged)
    ranked = data.with_comparison(shown, view, fit_obs, params)
    computed = data.forecast_band(scores, ff, today)
    if computed is None:
        raise RuntimeError("Kärjessä on liian vähän malleja ennusteeseen")
    band, forecast = computed
    prospective = stored.get("prospective") or {}
    as_of = date.fromisoformat(prospective["as_of"]) if prospective.get("as_of") else today
    live = frontier_rows(
        prospective_calibration(history, data.forecast_input(scores, ff, as_of), as_of)
    )
    old = vintage_rows(vintage["result"] if vintage else {})
    theta = dict(ranked.select("model_id", "theta").iter_rows())
    forecasts = res["result"] if res and res["irt_run_id"] == run else None
    models = list(catalog.select("model_id", "release_date").iter_rows())
    return SiteData(
        today=today,
        catalog=catalog,
        ranked=ranked,
        cautious=cautious,
        n_compared=len(view.result.model_ids) if view else 0,
        fixed=frozenset(view.fixed) if view else frozenset(),
        max_se=ff.max_theta_se,
        results={m: profile.test_results(m, theta.get(m), obs, tests, params, outliers)
                 for m, _ in models},
        missing={m: profile.missing_results(m, forecasts, tests) for m, _ in models},
        result_coverage=forecasts["validation"]["coverage"] if forecasts else None,
        offers={m: profile.prices(files, m, d, today) for m, d in models},
        changes={m: profile.price_changes(files, m, d) for m, d in models},
        forecast=forecast,
        band=band,
        leader=data.frontier_leader(forecast, scores, ff.max_theta_se),
        live=(live_acc := accuracy(live, group="model_id")),
        live_hits=scorecard.hits(live_acc, live) if live_acc else None,
        vintage=accuracy(old, group="date", cross="date"),
        reviews=reviews,
        fitted=info["created_at"].date(),
        prices_at=sources.prices_checked(files),
        irt_run_id=run,
        params=params,
        live_rows=live,
        resolved_rows=frame((res or {}).get("result", {}).get("resolved") or []),
    )  # fmt: skip


# --- Yhteiset osat


def rel(path: str, target: str) -> str:
    """Suhteellinen linkki sivulta path tiedostoon target (molemmat sivuston juuresta)."""
    return posixpath.relpath(target, posixpath.dirname(path) or ".")


def app_url(page: str, lang: str, **query: str) -> str:
    args = "".join(f"&{k}={quote(v)}" for k, v in query.items())
    return f"{APP_URL}/{page}?lang={APP_LANG[lang]}{args}"


def model_path(model_id: str, lang: str) -> str:
    return f"{FOLDER[lang]}models/{model_id}.html"


def usd(x: float) -> str:
    """Hinta dollareina: vähintään kaksi desimaalia, enintään neljä."""
    whole, decimals = f"{x:.4f}".split(".")
    return f"${whole}.{decimals.rstrip('0'):0<2}"


def pct(x: float, lang: str) -> str:
    return f"{100 * x:.0f}" + tr(lang, " %", "%")


def shell(path: str, title: str, body: str, lang: str, description: str) -> str:
    """Sivun runko: yläpalkki hakuineen, sisältö ja alatunniste."""
    folder, tail = FOLDER[lang], path.removeprefix("fi/")
    other = "fi" if lang == "en" else "en"
    e = escape
    root = rel(path, "x")[:-1]
    home = rel(path, f"{folder}x")[:-1]

    def nav(target: str, text: str, cls: str = "") -> str:
        here = ' aria-current="page"' if path == target else ""
        return f'<a href="{rel(path, target)}"{here}{cls}>{text}</a>'

    alternates = "".join(
        f'<link rel="alternate" hreflang="{x}" href="{SITE_URL}/{FOLDER[x]}{e(tail)}">\n'
        for x in FOLDER
    )
    canonical = e(folder + ("" if tail == "index.html" else tail))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{SITE_URL}/{canonical}">
{alternates}<link rel="alternate" type="application/rss+xml" title="{NAME}" \
href="{rel(path, folder + "feed.xml")}">
<link rel="stylesheet" href="{root}style.css">
<script src="{root}site.js" defer></script>
</head>
<body data-root="{root}" data-home="{home}">
<a class="skip" href="#main">{tr(lang, "Siirry sisältöön", "Skip to content")}</a>
<header><div class="bar">
<a class="brand" href="{rel(path, folder + "index.html")}">{NAME}</a>
<form class="search" role="search" action="{rel(path, folder + "models.html")}">
<input id="q" type="search" autocomplete="off" spellcheck="false" role="combobox" \
aria-expanded="false" aria-controls="hits" aria-autocomplete="list" \
aria-label="{tr(lang, "Hae mallia", "Search for a model")}" \
placeholder="{tr(lang, "Hae mallia, esim. gpt5", "Search for a model, e.g. gpt5")}" \
data-rank="{tr(lang, "arvioitu sija", "estimated rank")}" \
data-none="{tr(lang, "Ei osumia", "No matches")}">
<ul id="hits" role="listbox" aria-label="{tr(lang, "Mallit", "Models")}" hidden></ul>
</form>
<nav aria-label="{tr(lang, "Päävalikko", "Main menu")}">\
{nav(folder + "models.html", tr(lang, "Mallit", "Models"))}\
{nav(folder + "weekly.html", tr(lang, "Viikot", "Weekly"))}\
<a class="wide" href="{e(app_url("", lang))}">{tr(lang, "Sovellus", "App")}</a>\
<a href="{rel(path, FOLDER[other] + tail)}" lang="{other}" hreflang="{other}">\
{tr(lang, "English", "Suomi")}</a></nav>
</div></header>
<main id="main">
{body}
</main>
<footer>{inline(sources.credit(lang))} · \
<a href="{rel(path, folder + "sources.html")}">{sources.TITLE[lang]}</a></footer>
</body>
</html>
"""


def inline(text: str) -> str:
    """sources.py:n tekstit HTML:ksi: linkit ja lihavointi."""
    text = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", r'<a href="\2">\1</a>', escape(text))
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def table(head: list[tuple[str, str]], rows: list[list[str]]) -> str:
    """head: (otsikko, luokka); solut ovat valmista HTML:ää."""

    def cells(tag: str, texts, extra: str = "") -> str:
        return "".join(
            f"<{tag}{extra}{f' class={chr(34)}{c}{chr(34)}' if c else ''}>{t}</{tag}>"
            for t, (_, c) in zip(texts, head, strict=True)
        )

    body = "".join(f"<tr>{cells('td', r)}</tr>\n" for r in rows)
    top = cells("th", [h for h, _ in head], ' scope="col"')
    return (
        f'<div class="scroll"><table><thead><tr>{top}</tr></thead>\n'
        f"<tbody>\n{body}</tbody></table></div>"
    )


def facts(items: list[tuple[str, str, str]]) -> str:
    return '<dl class="facts">' + "".join(
        f"<div><dt>{escape(a)}</dt><dd>{escape(b)}"
        f"{f'<small>{escape(c)}</small>' if c else ''}</dd></div>"
        for a, b, c in items
    ) + "</dl>"  # fmt: skip


# --- Etusivu


def _chart(d: SiteData, lang: str, w: int, h: int, cls: str) -> str:
    """Mallit julkaisupäivän mukaan, ennätysten porrasviiva ja ennusteen väli."""
    fc = d.forecast
    start, end = d.band["date"].min(), add_months(d.today, CHART_MONTHS)
    shown = d.ranked.filter(pl.col("release_date") >= start)
    hz = next(x for x in fc["horizons"] if x["months"] == CHART_MONTHS)
    p10, p50, p90 = hz["prediction_p10_p50_p90"]
    lo = min(shown["theta"].min(), 0.0) - 0.3
    hi = max(p90, shown["theta"].max()) + 0.3
    left, right, top, bottom = 28, 14, 14, 26

    def x(day: date) -> float:
        return left + (w - left - right) * (day - start).days / (end - start).days

    def y(v: float) -> float:
        return top + (h - top - bottom) * (hi - v) / (hi - lo)

    out = []
    for v in range(int(lo // 2) * 2, int(hi) + 1, 2):
        if v > lo:
            out.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v):.1f}" '
                       f'y2="{y(v):.1f}"/><text x="{left - 6}" y="{y(v) + 4:.1f}" '
                       f'text-anchor="end">{v}</text>')  # fmt: skip
    for year in range(start.year, end.year + 1):
        day = date(year, 1, 1)
        # Leveys noin 32: alkuvuodesta viimeinen vuosiluku leikkautuisi reunaan ("20")
        if start <= day <= end and x(day) + 34 <= w:
            out.append(f'<text x="{x(day):.1f}" y="{h - 6}">{year}</text>')
    ahead = d.band.filter((pl.col("date") > d.today) & (pl.col("date") < end))
    edge = [(r["date"], r["pred_p10"], r["trend_p50"], r["pred_p90"])
            for r in ahead.iter_rows(named=True)] + [(end, p10, p50, p90)]  # fmt: skip
    ring = [(a, b) for a, _, _, b in edge] + [(a, b) for a, b, _, _ in reversed(edge)]
    out.append(f'<polygon class="band" points="'
               f'{" ".join(f"{x(a):.1f},{y(b):.1f}" for a, b in ring)}"/>')  # fmt: skip
    out.append('<polyline class="mid" points="'
               f'{" ".join(f"{x(a):.1f},{y(c):.1f}" for a, _, c, _ in edge)}"/>')  # fmt: skip
    records = set(fc["frontier_models"])
    line, level = [], None
    tops = shown.filter(pl.col("model_id").is_in(list(records))).sort("release_date", "theta")
    for r in tops.iter_rows(named=True):
        px = x(r["release_date"])
        if level is not None:
            line.append(f"{px:.1f},{level:.1f}")
        level = y(r["theta"])
        line.append(f"{px:.1f},{level:.1f}")
    if level is not None:
        line.append(f"{x(d.today):.1f},{level:.1f}")
    ordered = sorted(shown.iter_rows(named=True), key=lambda r: r["model_id"] in records)
    dots = []
    for r in ordered:
        best = r["model_id"] in records
        info = f"{r['provider'].replace(',', ', ')} · {wt.day_text(r['release_date'], lang)} · " + (
            f"θ {r['theta']:.1f}"
        )
        dots.append(
            f'<circle class="{"top" if best else "dot"}" cx="{x(r["release_date"]):.1f}" '
            f'cy="{y(r["theta"]):.1f}" r="{5 if best else 3.5}" '
            f'data-id="{r["model_id"]}" data-name="{escape(r["display_name"])}" '
            f'data-info="{escape(info)}"/>'
        )
    out.append(f'<polyline class="record" points="{" ".join(line)}"/>')
    out += dots
    if d.leader:
        out.append(f'<text class="name" x="{x(tops["release_date"][-1]) - 10:.1f}" '
                   f'y="{level - 9:.1f}" text-anchor="end">{escape(d.leader["name"])}'
                   "</text>")  # fmt: skip
    out.append(f'<circle class="top" cx="{x(end):.1f}" cy="{y(p50):.1f}" r="5"/>'
               f'<text class="name" x="{x(end) - 9:.1f}" y="{y(p50) - 9:.1f}" '
               f'text-anchor="end">{p50:.1f}</text>')  # fmt: skip
    out.append('<circle class="focus" r="8" style="display:none"/>')
    label = tr(lang, "Mallien kyvykkyys julkaisupäivän mukaan ja ennuste vuodeksi eteenpäin. "
               "Kärjen mallit ovat myös alla olevassa taulukossa.",
               "Model capability by release date and the forecast for the next year. The leading "
               "models are also in the table below.")  # fmt: skip
    return (
        f'<svg class="{cls}" data-points viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="{label}">\n' + "\n".join(out) + "\n</svg>"
    )


def _reliability(d: SiteData, lang: str) -> str:
    rows = []
    if d.vintage:
        v = d.vintage
        rows.append(tr(lang, f"<b>Vanhalla datalla testattuna</b> luvatulle välille osui "
                       f"keskimäärin {pct(v['coverage'], lang)} toteumista ({v['n_models']} "
                       "mallia). ",
                       f"<b>Tested on old data</b>, {pct(v['coverage'], lang)} of the outcomes "
                       f"on average fell within the promised range ({v['n_models']} models). ")
                    + escape(scorecard.verdict(v, lang))
                    + tr(lang, " Testi on tehty jälkikäteen, joten se on heikompi näyttö kuin "
                         "etukäteen tehdyt ennusteet.",
                         " The test was done afterwards, so it is weaker evidence than forecasts "
                         "made in advance."))  # fmt: skip
    if d.live:
        v = d.live
        pairs = tr(lang, "ennusteen ja toteuman paria; samasta mallista voi olla useita",
                   "pairs of a forecast and an outcome; one model can have several")  # fmt: skip
        share = f"{d.live_hits} ({pairs})" if d.live_hits else pct(v["coverage"], lang)
        rows.append(tr(lang, "<b>Etukäteen tehdyissä ennusteissa</b> osumia on toistaiseksi "
                       f"{share}. ",
                       "<b>For forecasts made in advance</b>, the hits so far are "
                       f"{share}. ")
                    + escape(scorecard.verdict(v, lang)))  # fmt: skip
    return "<ul>" + "".join(f"<li>{x}</li>" for x in rows) + "</ul>"


def _app_buttons(lang: str) -> str:
    """Etusivun yläosan napit sovelluksen tärkeimpiin toimintoihin."""
    items = [
        ("switch", tr(lang, "Etsi halvempi malli", "Find a cheaper model")),
        ("models", tr(lang, "Vertaa malleja", "Compare models")),
        ("", tr(lang, "Tutki ennustetta", "Explore the forecast")),
    ]
    links = "".join(
        f'<a class="button{" second" if i else ""}" href="{escape(app_url(page, lang))}">{t}</a>'
        for i, (page, t) in enumerate(items)
    )
    note = tr(lang, "Avautuu sovelluksessa, jonka käynnistyminen voi kestää hetken.",
              "Opens in the app, which may take a moment to start.")  # fmt: skip
    return f'<div class="buttons">{links}</div>\n<p class="soft hint">{note}</p>'


def front_page(d: SiteData, lang: str) -> str:
    path = f"{FOLDER[lang]}index.html"
    fc = d.forecast
    hz = next(x for x in fc["horizons"] if x["months"] == CHART_MONTHS)
    p10, p50, p90 = hz["prediction_p10_p50_p90"]
    now = fc["current_frontier_theta"]
    name = d.leader["name"] if d.leader else "–"
    close = d.leader["close"] if d.leader else []
    title = tr(lang, f"Arviomme mukaan kyvykkäin tekoälymalli on nyt {name}",
               f"By our estimate, the most capable AI model is now {name}")  # fmt: skip
    lead = tr(lang, "Yhdistämme satojen mallien testitulokset yhdeksi asteikoksi ja ennustamme, "
              "mihin kehitys on menossa.",
              "We combine the test results of hundreds of models into one scale and forecast "
              "where progress is heading.")  # fmt: skip
    near = ""
    if close:
        names = data._join(close, tr(lang, "ja", "and"))
        near = tr(
            lang,
            f"{names} {'on' if len(close) == 1 else 'ovat'} niin lähellä, että järjestys on "
            "epävarma. ",
            f"{names} {'is' if len(close) == 1 else 'are'} so close that the order is uncertain. ",
        )
    tiles = facts(
        [
            (tr(lang, "Paras malli nyt", "Best model now"), f"{now:.1f} θ",
             tr(lang, "θ on yhteinen kyvykkyysasteikko, suurempi on parempi",
                "θ is the common capability scale, higher is better")),
            (tr(lang, "Ennuste vuoden päähän", "Forecast one year ahead"), f"{p50:.1f} θ",
             tr(lang, f"uuden ennätysmallin taso, 80 %:n väli {p10:.1f}–{p90:.1f}",
                f"level of a new record-setting model, 80% range {p10:.1f}–{p90:.1f}")),
            (tr(lang, "Malleja asteikolla", "Models on the scale"), str(d.ranked.height),
             tr(lang, f"tilanne {wt.day_text(d.today, lang)}",
                f"as of {wt.day_text(d.today, lang)}")),
        ]
    )  # fmt: skip
    legend = "".join(
        f'<li><span class="key {c}"></span>{t}</li>'
        for c, t in [
            ("top", tr(lang, "Ennätysmallit", "Record-setting models")),
            ("", tr(lang, "Muut mallit", "Other models")),
            ("band", tr(lang, "Ennuste (80 %:n väli)", "Forecast (80% range)")),
        ]
    )
    figure = (
        f'<figure><ul class="legend">{legend}</ul>'
        + _chart(d, lang, 960, 430, "wide-chart")
        + _chart(d, lang, 380, 330, "narrow")
        + '<div class="tip" hidden></div><figcaption>'
        + tr(lang, "Pystyakselilla kyvykkyys (θ), vaaka-akselilla julkaisupäivä. Valitse piste, "
             "niin näet mallin nimen. Ennuste olettaa, että kehitys jatkuu suunnilleen nykyistä "
             "vauhtia.",
             "Capability (θ) by release date. Select a dot to see the model. "
             "The forecast assumes that progress continues at roughly the current pace.")
        + "</figcaption></figure>"
    )  # fmt: skip
    rows = []
    best = d.ranked.filter(pl.col("rank").is_not_null()).sort("theta", descending=True).head(N_TOP)
    for r in best.iter_rows(named=True):
        offers = d.offers[r["model_id"]][0]
        price = f"{usd(offers[0][0].input)} / {usd(offers[0][0].output)}" if offers else "–"
        link = rel(path, model_path(r["model_id"], lang))
        rows.append([r["rank"], f'<a href="{link}">{escape(r["display_name"])}</a>',
                     escape(r["provider"].replace(",", ", ")),
                     wt.day_text(r["release_date"], lang), price])  # fmt: skip
    top = table(
        [(tr(lang, "Arvioitu sija", "Estimated rank"), ""), (tr(lang, "Malli", "Model"), ""),
         (tr(lang, "Valmistaja", "Maker"), "opt"), (tr(lang, "Julkaistu", "Released"), "opt"),
         (tr(lang, "Hinta: syöte / vastaus", "Price: input / output"), "n")],
        rows,
    )  # fmt: skip
    parts = [
        f"<h1>{escape(title)}</h1>\n<p class='lead'>{escape(near)}{lead}</p>",
        _app_buttons(lang),
        tiles,
        figure,
        f"<h2>{tr(lang, 'Parhaat mallit', 'Leading models')}</h2>",
        top,
        '<p class="soft">'
        + tr(lang, "Sija on väli, koska mallien ero voi olla pienempi kuin mittauksen epävarmuus. "
             "Hinta on listahinta miljoonalta tokenilta edullisimmalta kirjaamaltamme tarjoajalta, "
             "kun syötettä on kolme kertaa vastausten määrä. Viiva tarkoittaa, ettei meillä ole "
             "mallille voimassa olevaa hintaa.",
             "The rank is a range because the difference between models can be smaller than the "
             "measurement uncertainty. The price is the list price per million tokens from the "
             "cheapest provider we have recorded, assuming three times as much input as output. A "
             "dash means we have no current price for the model.")
        + f' <a href="{rel(path, FOLDER[lang] + "models.html")}">'
        + tr(lang, "Kaikki mallit", "All models")
        + "</a></p>",
    ]  # fmt: skip
    if d.reviews:
        r = d.reviews[0]
        link = rel(path, f"{FOLDER[lang]}{r['end']}.html")
        later = ""
        if d.leader and r["leader_after"]["model_id"] != fc["frontier_models"][-1]:
            later = tr(lang, f" Katsauksen jälkeen tulokset ovat päivittyneet, ja kärjessä on nyt "
                       f"{name}.",
                       f" The results have been updated since the review, and {name} is now in the "
                       "lead.")  # fmt: skip
        review = escape(wt.lead(r, lang) + later).replace(" θ", "&nbsp;θ")
        parts.append(
            f"<h2>{tr(lang, 'Viimeisin viikkokatsaus', 'Latest weekly review')}</h2>\n"
            f"<p>{review}</p>\n"
            f'<p><a href="{link}">{escape(wt.title(r, lang))}</a></p>'
        )
    parts.append(
        f"<h2>{tr(lang, 'Kysy omalta tekoälyavustajaltasi', 'Ask your own AI assistant')}</h2>\n"
        "<p>"
        + tr(lang, "Voit liittää nämä tiedot esimerkiksi Claudeen. Sen jälkeen voit kysyä siltä "
             "vaikkapa, mikä halvempi malli on julkisten testien perusteella todennäköisesti "
             "vähintään yhtä kyvykäs kuin nykyinen mallisi.",
             "You can connect this data to an assistant such as Claude, and then ask it, for "
             "example, which cheaper model is, judging by public tests, probably at least as "
             "capable as your current one.")
        + f' <a href="{escape(app_url("help", lang))}">'
        + tr(lang, "Liittämisohje on sovelluksen Ohje-sivun välilehdellä Tekoälyavustaja",
             "The instructions are on the AI assistant tab of the app's Guide page")
        + "</a>.</p>"
    )  # fmt: skip
    parts.append(
        f"<h2>{tr(lang, 'Kuinka hyvin ennusteet osuvat', 'How well the forecasts hold up')}</h2>\n"
        + "<p>"
        + tr(lang, "Ennuste lupaa välin, jolle toteuman pitäisi osua kahdeksan kertaa kymmenestä.",
             "Each forecast promises a range that should contain the outcome eight times out of "
             "ten.")
        + f"</p>\n{_reliability(d, lang)}\n<p>"
        + tr(lang, f'Ennusteet ovat <a href="{LEDGER_URL}">julkisessa ennustekirjassa</a>, ja '
             f'tulokset näkyvät <a href="{escape(app_url("scorecard", lang))}">pistekirjassa</a>. '
             "Ennen 22.12.2026 tehdyt ennusteet on lisätty kirjaan jälkikäteen.",
             f'The forecasts are in a <a href="{LEDGER_URL}">public ledger</a>, and the results '
             f'are on the <a href="{escape(app_url("scorecard", lang))}">scorecard</a>. '
             "Forecasts made before 22 Dec 2026 were added to the ledger afterwards.")
        + "</p>"
    )  # fmt: skip
    return shell(path, f"{NAME} – {title}", "\n".join(parts), lang, f"{title}. {lead}")


# --- Mallisivut


def models_page(d: SiteData, lang: str) -> str:
    path = f"{FOLDER[lang]}models.html"
    rank = dict(d.ranked.select("model_id", "rank").iter_rows())
    title = tr(lang, "Kaikki mallit", "All models")
    intro = tr(lang, "Uusimmat ensin. Viiva sijan kohdalla tarkoittaa, että tulokset eivät riitä "
               "luotettavaan vertailuun.",
               "Newest first. A dash as the rank means that the results are not enough for a "
               "reliable comparison.")  # fmt: skip
    rows = [
        [f'<a href="{rel(path, model_path(r["model_id"], lang))}">{escape(r["display_name"])}</a>',
         escape(r["provider"].replace(",", ", ")), wt.day_text(r["release_date"], lang),
         rank.get(r["model_id"]) or "–", str(d.results[r["model_id"]].height)]
        for r in d.catalog.iter_rows(named=True)
    ]  # fmt: skip
    head = [(tr(lang, "Malli", "Model"), ""), (tr(lang, "Valmistaja", "Maker"), "opt"),
            (tr(lang, "Julkaistu", "Released"), "opt"),
            (tr(lang, "Arvioitu sija", "Estimated rank"), "n"),
            (tr(lang, "Testituloksia", "Test results"), "n")]  # fmt: skip
    body = f"<h1>{title}</h1>\n<p>{intro}</p>\n{table(head, rows)}"
    return shell(path, f"{title} – {NAME}", body, lang, intro)


def _retirement(retired, today: date, lang: str) -> str:
    day = wt.day_text(retired.retired, lang)
    if retired.retired > today:
        text = tr(lang, f"Valmistaja on ilmoittanut poistavansa mallin {day}.",
                  f"The maker has announced that the model will be removed on {day}.")  # fmt: skip
    elif retired.checked is None or retired.checked < retired.retired:
        text = tr(lang, f"Valmistajan ilmoituksen mukaan malli poistui {day}. Emme ole vielä "
                  "vahvistaneet tätä.",
                  f"According to the maker's announcement, the model was removed on {day}. We "
                  "have not confirmed this yet.")  # fmt: skip
    else:
        text = tr(lang, f"Malli poistui valmistajan rajapinnasta {day}.",
                  f"The model was removed from the maker's API on {day}.")  # fmt: skip
    source = f' <a href="{escape(retired.source)}">{tr(lang, "Lähde", "Source")}</a>'
    return f'<p class="notice">{text}{source}</p>'


def _price_part(d: SiteData, info: dict, lang: str) -> str:
    offers, retired = d.offers[info["model_id"]]
    head = f"<h2>{tr(lang, 'Hinta', 'Price')}</h2>\n"
    if not offers:
        gone = retired is not None and retired.retired <= d.today
        return head + "<p>" + (
            tr(lang, "Hintaa ei näytetä, koska mallin ilmoitettu poistumispäivä on ohitettu.",
               "No price is shown because the model's announced removal date has passed.")
            if gone
            else tr(lang, "Mallille ei ole hintaa omassa hintakannassamme.",
                    "Our own price collection has no price for this model.")
        ) + "</p>"  # fmt: skip
    maker = tr(lang, "valmistaja", "maker")
    rows = [
        [escape(p.host or f"{info['provider']} ({maker})"), usd(p.input), usd(p.output),
         wt.day_text(p.checked, lang) if p.status == "verified" and p.checked else "–",
         f'<a href="{escape(p.source)}">{tr(lang, "Avaa", "Open")}</a>' if p.source else "–"]
        for p, _ in offers
    ]  # fmt: skip
    columns = [(tr(lang, "Palveluntarjoaja", "Provider"), ""),
               (tr(lang, "Syöte", "Input"), "n"), (tr(lang, "Vastaus", "Output"), "n"),
               (tr(lang, "Tarkistettu", "Checked"), "opt"),
               (tr(lang, "Lähde", "Source"), "")]  # fmt: skip
    note = tr(
        lang,
        "Listahintoja miljoonalta tokenilta ilman välimuisti-, erä- tai sopimusalennuksia ja ilman "
        "arvonlisäveroa. Jos hinta vaihtelee kellonajan tai kehotteen pituuden mukaan, tässä on "
        "kalliimman ajan ja lyhyiden kehotteiden hinta. Muitakin palveluntarjoajia voi olla.",
        "List prices per million tokens without caching, batch or contract discounts, and without "
        "VAT. Where the price depends on the time of day or the prompt length, this is the peak "
        "price and the price for short prompts. There may be other providers too.",
    )
    return f'{head}{table(columns, rows)}\n<p class="soft">{note}</p>'


def _price_history(d: SiteData, info: dict, lang: str) -> str:
    """Kirjatut hinnanmuutokset, tai tyhjä, jos niitä ei ole."""
    rows = []
    for c in d.changes[info["model_id"]]:
        day = f'<span class="keep">{wt.day_text(c.day, lang)}</span>'
        if c.day > d.today:
            day += tr(lang, " (ilmoitettu etukäteen)", " (announced in advance)")
        old = f"{usd(c.before.input)} / {usd(c.before.output)}"
        if c.after is None:
            new = tr(lang, "ei enää tokenihintaa", "no longer priced per token")
        else:
            new = f"{usd(c.after.input)} / {usd(c.after.output)}"
        rows.append([
            day,
            escape(c.host or f"{info['provider']} ({tr(lang, 'valmistaja', 'maker')})"),
            f'<span class="keep">{old}</span> → <span class="keep">{new}</span>',
            "–" if c.share is None else ("+" if c.share > 0 else "−") + pct(abs(c.share), lang),
        ])  # fmt: skip
    if not rows:
        return ""
    columns = [(tr(lang, "Päivä", "Date"), ""),
               (tr(lang, "Palveluntarjoaja", "Provider"), ""),
               (tr(lang, "Syöte / vastaus", "Input / output"), ""),
               (tr(lang, "Muutos", "Change"), "n")]  # fmt: skip
    return (
        f"\n<h3>{tr(lang, 'Hintahistoria', 'Price history')}</h3>\n{table(columns, rows)}"
        f'\n<p class="soft">{profile.PRICE_HISTORY_NOTE[lang]}</p>'
    )


def model_page(d: SiteData, info: dict, row: dict | None, lang: str) -> str:
    """info: mallin tiedot luettelosta. row: rivi asteikolla tai None."""
    mid, name = info["model_id"], info["display_name"]
    path = model_path(mid, lang)
    results, missing = d.results[mid], d.missing[mid]
    offers, retired = d.offers[mid]
    areas = profile.domain_names(lang)
    released = wt.day_text(info["release_date"], lang)
    about = [
        escape(info["provider"].replace(",", ", ")),
        tr(lang, "julkaistu ", "released ") + released,
    ]
    if info["is_open_weights"] is not None:
        about.append(tr(lang, "avoimet painot", "open weights") if info["is_open_weights"]
                     else tr(lang, "suljettu malli", "closed model"))  # fmt: skip
    rank = row["rank"] if row else None
    if rank:
        lo, _, hi = rank.partition("–")
        place = (
            tr(lang, f"sijoilla {lo}–{hi}", f"between ranks {lo} and {hi}")
            if hi
            else tr(lang, f"sijalla {lo}", f"at rank {lo}")
        )
        summary = tr(
            lang,
            f"{name} on todennäköisesti {place} niiden {d.n_compared} mallin joukossa, joita voi "
            "vertailla keskenään. 1 on paras.",
            f"{name} is probably {place} among the {d.n_compared} models that can be compared with "
            "each other. 1 is the best.",
        )
    elif row and d.n_compared:
        summary = tr(
            lang,
            "Sijaa ei näytetä, koska tulokset eivät riitä luotettavaan vertailuun: ne ovat yhdeltä "
            "osa-alueelta tai kyvykkyysarvio on liian epävarma.",
            "No rank is shown because the results are not enough for a reliable comparison: they "
            "come from a single area or the capability estimate is too uncertain.",
        )
    elif row:
        summary = tr(lang, "Sijoja ei voi nyt laskea, koska mallien vertailu ei ole saatavilla.",
                     "Ranks cannot be computed now because the model comparison is not "
                     "available.")  # fmt: skip
    elif results.height:
        summary = tr(lang, "Mallilla on liian vähän käyttökelpoisia tuloksia, joten sitä ei ole "
                     "kyvykkyysasteikolla.",
                     "The model has too few usable results, so it is not on the capability "
                     "scale.")  # fmt: skip
    else:
        summary = tr(lang, "Mallilla ei ole yhtään testitulosta datassamme, joten sen tasoa ei voi "
                     "arvioida.",
                     "Our data has no test results for this model, so its level cannot be "
                     "estimated.")  # fmt: skip
    se = row["shown_se"] if row and d.cautious else None
    scale_note = tr(lang, f"keskivirhe {se:.2f}", f"standard error {se:.2f}") if se else ""
    if mid in d.fixed:
        scale_note = tr(lang, "sovittu asteikon kiintopiste, ei mittaustulos",
                        "fixed by convention to set the scale, not measured")  # fmt: skip
    tiles = [
        (tr(lang, "Arvioitu sija", "Estimated rank"), rank or "–", ""),
        (tr(lang, "Kyvykkyys θ", "Capability θ"), f"{row['theta']:.2f}" if row else "–",
         scale_note),
        (tr(lang, "Testituloksia", "Test results"), str(results.height), ""),
    ]  # fmt: skip
    if offers:
        p = offers[0][0]
        tiles.append((tr(lang, "Hinta: syöte / vastaus", "Price: input / output"),
                      f"{usd(p.input)} / {usd(p.output)}",
                      tr(lang, "milj. tokenia, edullisin tarjoaja, kun syötettä on 3 kertaa "
                         "vastausten määrä",
                         "per 1M tokens, cheapest provider with 3 times as much input as "
                         "output")))  # fmt: skip
    parts = [f'<h1>{escape(name)}</h1>\n<p class="soft">{" · ".join(about)}</p>']
    if retired is not None:
        parts.append(_retirement(retired, d.today, lang))
    parts.append(f'<p class="lead">{escape(summary)}</p>')
    if row and (row["shown_se"] or 0.0) > d.max_se:
        parts.append(
            '<p class="notice">'
            + tr(lang, "Kyvykkyysarvio on hyvin epävarma, joten älä tulkitse sitä tarkasti.",
                 "The capability estimate is very uncertain, so do not read it precisely.")
            + "</p>"
        )  # fmt: skip
    parts.append(facts(tiles))
    buttons = [(app_url("model", lang, model=name),
                tr(lang, "Avaa sovelluksessa", "Open in the app"))]  # fmt: skip
    if rank:
        buttons.insert(0, (app_url("switch", lang, sw_current=name),
                           tr(lang, "Etsi halvempia vaihtoehtoja",
                              "Find cheaper alternatives")))  # fmt: skip
    parts.append('<div class="buttons">' + "".join(
        f'<a class="button{" second" if i else ""}" href="{escape(u)}">{t}</a>'
        for i, (u, t) in enumerate(buttons)) + "</div>")  # fmt: skip
    if results.height:
        rows = []
        for r in profile.by_domain(results).iter_rows(named=True):
            bar = "–" if r["beaten"] is None else (
                f'<div class="share"><i><b style="width:{100 * r["beaten"]:.0f}%"></b></i>'
                f"<span>{pct(r['beaten'], lang)}</span></div>")  # fmt: skip
            rows.append([areas.get(r["domain"], r["domain"]), str(r["n_tests"]), bar])
        parts.append(f"<h2>{tr(lang, 'Tulokset osa-alueittain', 'Results by area')}</h2>")
        parts.append(table([(tr(lang, "Osa-alue", "Area"), ""),
                            (tr(lang, "Testejä", "Tests"), "n"),
                            (tr(lang, "Voittaa muista malleista", "Other models beaten"), "")],
                           rows))  # fmt: skip
        parts.append('<p class="soft">' + tr(
            lang,
            "Kuinka suurta osaa saman testin muista malleista malli on parempi, keskiarvo "
            "testeistä. Mukana ovat myös vanhat mallit. "
            "Mallin omia poikkeamiksi merkittyjä tuloksia ei lasketa mukaan. Yhden tai kahden "
            "testin perusteella "
            "vahvuudesta ei voi päätellä paljon. Eri testeissä on ollut mukana eri malleja, joten "
            "osa-alueiden osuudet eivät ole täysin vertailukelpoisia.",
            "The share of the other models on the same test that the model beats, averaged over "
            "tests. Old models are included. The model's own "
            "results marked as outliers are left out. One or two tests say little about "
            "strength in an "
            "area. Different tests have included different models, so the shares of different "
            "areas are not fully comparable.") + "</p>")  # fmt: skip
        parts.append(f"<h2>{tr(lang, 'Testitulokset', 'Test results')}</h2>")
        parts.append(table(
            [(tr(lang, "Testi", "Test"), ""), (tr(lang, "Osa-alue", "Area"), "opt"),
             (tr(lang, "Tulos (0–1)", "Score (0–1)"), "n"),
             (tr(lang, "Sija testissä", "Rank on the test"), "n")],
            [[escape(r["name"]) + tr(lang, " (poikkeama)", " (outlier)") * r["is_outlier"],
              areas.get(r["domain"], r["domain"]), f"{r['y']:.2f}",
              f"{r['rank']} / {r['n_models']}"] for r in results.iter_rows(named=True)],
        ))  # fmt: skip
    if missing.height and d.result_coverage is not None:
        cover = pct(d.result_coverage, lang)
        parts.append(
            f"<h2>{tr(lang, 'Ennusteet puuttuville testeille', 'Forecasts for missing tests')}"
            "</h2>\n<p>"
            + tr(lang, f"Näistä {missing.height} testistä mallilla ei ole vielä tulosta. Vanhalla "
                 f"datalla tehdyssä kokeessa 80 %:n välille osui {cover} tuloksista.",
                 f"The model has no result yet on these {missing.height} tests. In a trial on old "
                 f"data, {cover} of the results fell within the 80% range.")
            + f"</p>\n<details><summary>{tr(lang, 'Näytä ennusteet', 'Show the forecasts')}"
            "</summary>"
            + table(
                [(tr(lang, "Testi", "Test"), ""), (tr(lang, "Osa-alue", "Area"), "opt"),
                 (tr(lang, "Ennuste", "Forecast"), "n"),
                 (tr(lang, "80 %:n väli", "80% range"), "n")],
                [[escape(r["name"]), areas.get(r["domain"], r["domain"]), f"{r['p50']:.2f}",
                  f"{r['p10']:.2f}–{r['p90']:.2f}"] for r in missing.iter_rows(named=True)],
            )
            + "</details>"
        )  # fmt: skip
    parts.append(_price_part(d, info, lang) + _price_history(d, info, lang))
    return shell(path, f"{name} – {NAME}", "\n".join(parts), lang, f"{name}: {summary}")


# --- Koko sivusto


def _arena_chart(rows: pl.DataFrame, lang: str, w: int, h: int, cls: str, pages: set) -> str:
    """Arena-koe (A54): θ vaaka-akselilla, ihmisten äänistä lasketut pisteet pystyakselilla."""
    left, right, top, bottom = 42, 14, 14, 42
    x0, x1 = rows["theta"].min() - 0.4, rows["theta"].max() + 0.4
    y0, y1 = rows["rating"].min() - 30, rows["rating"].max() + 30

    def x(v: float) -> float:
        return left + (w - left - right) * (v - x0) / (x1 - x0)

    def y(v: float) -> float:
        return top + (h - top - bottom) * (y1 - v) / (y1 - y0)

    x_title, y_title = arena.axis_titles(lang)
    out = []
    for v in range(1000, int(y1) + 1, 100):
        out.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v):.1f}" '
                   f'y2="{y(v):.1f}"/><text x="{left - 6}" y="{y(v) + 4:.1f}" '
                   f'text-anchor="end">{v}</text>')  # fmt: skip
    for v in range(-4, int(x1) + 1, 2):
        label = str(v).replace("-", "−")
        out.append(f'<text x="{x(v):.1f}" y="{h - 24}" text-anchor="middle">{label}</text>')
    out.append(f'<text x="{w - right}" y="{h - 5}" text-anchor="end">{x_title}</text>')
    slope, level = arena.line(rows)
    a, b = rows["theta"].min(), rows["theta"].max()
    out.append(f'<polyline class="fit" points="{x(a):.1f},{y(level + slope * a):.1f} '
               f'{x(b):.1f},{y(level + slope * b):.1f}"/>')  # fmt: skip
    names = []
    for r in rows.sort("far", "model_id").iter_rows(named=True):
        px, py = x(r["theta"]), y(r["rating"])
        info = f"θ {r['theta']:.1f} · {y_title} {r['rating']:.0f}"
        link = f'data-id="{r["model_id"]}" ' if r["model_id"] in pages else ""
        out.append(
            f'<circle class="{"top" if r["far"] else "dot"}" cx="{px:.1f}" cy="{py:.1f}" '
            f'r="{5 if r["far"] else 3.5}" {link}data-name="{escape(r["name"])}" '
            f'data-info="{escape(info)}"/>'
        )
        if r["named"]:
            side = "start" if px < w / 4 else "end" if r["z"] > 0 else "start"
            shift = 9 if side == "start" else -9
            names.append(f'<text class="name" x="{px + shift:.1f}" y="{py + 4:.1f}" '
                         f'text-anchor="{side}">{escape(r["name"])}</text>')  # fmt: skip
    out += names
    out.append('<circle class="focus" r="8" style="display:none"/>')
    return (
        f'<svg class="{cls}" data-points viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="{escape(arena.alt(lang))}">\n' + "\n".join(out) + "\n</svg>"
    )


def _arena_figure(d: SiteData, lang: str) -> str:
    rows, pages = arena.models(), set(d.catalog["model_id"])
    near, far = arena.group_names(lang)
    x_title, y_title = arena.axis_titles(lang)
    axes = tr(lang, f"Pystyakseli: {y_title}.", f"Vertical axis: {y_title}.")
    listing = table(
        [(tr(lang, "Malli", "Model"), ""), (x_title, "n"), (y_title, "n")],
        [[escape(r["name"]), f"{r['theta']:.1f}", f"{r['rating']:.0f}"]
         for r in rows.sort("rating", descending=True).iter_rows(named=True)],
    )  # fmt: skip
    return (
        f'<figure><ul class="legend"><li><span class="key"></span>{near}</li>'
        f'<li><span class="key top"></span>{far}</li></ul>'
        + _arena_chart(rows, lang, 960, 460, "wide-chart", pages)
        + _arena_chart(rows, lang, 380, 380, "narrow", pages)
        + f'<div class="tip" hidden></div><figcaption>{axes} '
        + f"{escape(arena.caption(lang))}</figcaption></figure>\n<details><summary>"
        + tr(lang, "Mallit taulukkona", "The models as a table")
        + f"</summary>{listing}</details>"
    )


def sources_page(d: SiteData, lang: str) -> str:
    title = sources.TITLE[lang]
    parts = [f"<h1>{title}</h1>"]
    for heading, paragraphs in sources.sections(
        lang,
        n_models=d.ranked.height,
        n_tests=d.params.height,
        results_at=d.fitted,
        prices_at=d.prices_at,
    ):
        parts.append(f"<h2>{heading}</h2>")
        parts += [f"<p>{inline(p)}</p>" for p in paragraphs]
        if heading == sources.EXPERIMENTS[lang]:
            parts.append(_arena_figure(d, lang))
    intro = tr(lang, "Mistä testitulokset ja hinnat tulevat, kuinka tuoreita ne ovat ja millä "
               "lisenssillä niitä käytetään.",
               "Where the test results and prices come from, how fresh they are and under which "
               "licences they are used.")  # fmt: skip
    return shell(f"{FOLDER[lang]}sources.html", f"{title} – {NAME}", "\n".join(parts), lang, intro)


def _week_page(title: str, body: str, lang: str, other: str, description: str) -> str:
    """weekly_site-sivu tämän sivuston rungossa, linkit suhteellisina."""
    tail = other.removeprefix(f"{SITE_URL}/").removeprefix("fi/") or "weekly.html"
    path = FOLDER[lang] + tail
    body = body.replace(f'href="{SITE_URL}/', f'href="{rel(path, "x")[:-1]}')
    return shell(path, title, body, lang, description)


def build(d: SiteData) -> dict[str, str]:
    """Sivuston tiedostot: polku → sisältö."""
    files = site_files(d.reviews, page=_week_page)
    rows = {r["model_id"]: r for r in d.ranked.iter_rows(named=True)}
    for lang, folder in FOLDER.items():
        files[f"{folder}weekly.html"] = files.pop(f"{folder}index.html")
        files[f"{folder}index.html"] = front_page(d, lang)
        files[f"{folder}models.html"] = models_page(d, lang)
        files[f"{folder}sources.html"] = sources_page(d, lang)
        for info in d.catalog.iter_rows(named=True):
            mid = info["model_id"]
            files[model_path(mid, lang)] = model_page(d, info, rows.get(mid), lang)
    index = [
        [r["model_id"], r["display_name"], r["provider"].replace(",", ", "),
         (rows.get(r["model_id"]) or {}).get("rank") or ""]
        for r in d.catalog.iter_rows(named=True)
    ]  # fmt: skip
    listing = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    files["models.js"] = f"window.MODELS={listing};\n"
    for name in ("style.css", "site.js"):
        files[name] = (ASSETS / name).read_text(encoding="utf-8")
    return files


def load_public(paths: Paths) -> SiteData:
    """Tiedot paikallisen kannan julkaistavasta osasta. Vienti menee väliaikaiseen kantaan,
    joten sivuille ja avoimeen dataan ei pääse muuta kuin export-public sallii."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = Path(tmp) / "public.duckdb"
        with Repository.connect(db) as repo:
            repo.export_public(paths.db_path)
        return load(paths, date.today(), db)


def render(paths: Paths) -> dict[str, str]:
    return build(load_public(paths))
