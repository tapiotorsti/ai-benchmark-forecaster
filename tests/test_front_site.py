"""Staattinen sivusto: etusivu, mallisivut, haku ja viikot."""

import json
import posixpath
import re
from dataclasses import replace
from datetime import date

import polars as pl
import pytest
from test_dashboard import project, synth  # noqa: F401  (fixturet)
from test_weekly import review

from forecaster import front_site, weekly_site
from forecaster.config import get_paths


@pytest.fixture(scope="module")
def site_data(project):  # noqa: F811
    paths = get_paths(project["root"])
    d = front_site.load(paths, date.today(), project["db"])
    odd = d.catalog["model_id"][0]
    catalog = d.catalog.with_columns(
        display_name=d.catalog["display_name"].replace({d.catalog["display_name"][0]: "A <b> & c"})
    )
    return replace(d, reviews=[review()], catalog=catalog), odd


def test_every_internal_link_works_anywhere(site_data):
    """Linkit ovat suhteellisia ja johtavat olemassa olevaan tiedostoon."""
    d, _ = site_data
    files = front_site.build(d)
    for name, text in files.items():
        if not name.endswith(".html"):
            continue
        for link in re.findall(r'(?:href|src|action)="([^"]+)"', text):
            if link.startswith("https://"):
                # Oma osoite vain pääosoitteessa (canonical) ja kieliversioiden hreflang-tiedoissa
                own = link.startswith(weekly_site.SITE_URL)
                if f'rel="canonical" href="{link}"' in text:
                    path = link.removeprefix(weekly_site.SITE_URL + "/")
                    assert (path + "index.html" if path in ("", "fi/") else path) == name
                    continue
                assert not own or f'hreflang="{"fi" if "/fi/" in link else "en"}"' in text
                continue
            if link.startswith("#"):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), link))
            assert target in files, (name, link)
        assert f'<a href="{weekly_site.SITE_URL}' not in text


def test_pages_search_and_feeds(site_data):
    d, odd = site_data
    files = front_site.build(d)
    ids = d.catalog["model_id"].to_list()
    assert {f"{f}models/{m}.html" for f in ("", "fi/") for m in ids} <= set(files)
    assert "A &lt;b&gt; &amp; c" in files[f"models/{odd}.html"]
    assert "<b> & c" not in files[f"models/{odd}.html"] + files["models.html"]
    index = json.loads(files["models.js"].removeprefix("window.MODELS=").rstrip(";\n"))
    assert [x[0] for x in index] == ids
    # Viikkokatsausten ja syötteen osoitteet ja sisältö pysyvät
    old = weekly_site.site_files(d.reviews)
    assert set(old) <= set(files)
    assert files["feed.xml"] == old["feed.xml"] and files["fi/feed.xml"] == old["fi/feed.xml"]
    assert 'href="2026-12-21.html"' in files["weekly.html"]


def test_sources_are_on_one_page_and_credited_on_every_page(site_data):
    """CC BY 4.0: tekijä, lisenssi, muokkaus ja linkki tarkempiin tietoihin joka sivulla."""
    files = front_site.build(site_data[0])
    for name, text in files.items():
        if name.endswith(".html"):
            foot = text[text.index("<footer>") :]
            assert "Epoch AI" in foot and "creativecommons.org/licenses/by/4.0" in foot, name
            assert "sources.html" in foot and ("modified" in foot or "muokattu" in foot), name
    for name in ("sources.html", "fi/sources.html"):
        body = files[name]
        assert body.count("<h2>") == 7 and "CC0" in body and "SEC" in body and "Arena" in body
        assert "](" not in body and "**" not in body
        assert body.count("<svg") == 2 and body.count('class="dot"') > 300  # Arena-koe


def test_visitor_counter_sends_no_search_terms(site_data):
    """Laskuri toimii vain omassa osoitteessa eikä lähetä osoitteen hakuosaa."""
    files = front_site.build(site_data[0])
    js = files["site.js"]
    counter = js[js.index("// Kävijälaskuri") :]
    assert f'"{weekly_site.SITE_URL.removeprefix("https://")}"' in counter
    assert "location.search" not in counter and "location.href" not in counter
    assert "globalPrivacyControl" in counter and "doNotTrack" in counter
    # Ulkopuolista koodia ei ladata, ja lähdesivu kertoo mittauksesta
    assert not any('<script src="http' in x for p, x in files.items() if p.endswith(".html"))
    assert "GoatCounter" in files["sources.html"] and "GoatCounter" in files["fi/sources.html"]


def test_front_page_uses_forecast_and_ranks(site_data):
    d, _ = site_data
    en, fi = (front_site.front_page(d, x) for x in ("en", "fi"))
    p50 = next(h for h in d.forecast["horizons"] if h["months"] == 12)["prediction_p10_p50_p90"][1]
    for text in (en, fi):
        assert f"{p50:.1f} θ" in text and f"{d.forecast['current_frontier_theta']:.1f} θ" in text
        assert text.count('class="top"') >= 2
    assert d.leader["name"] in en
    assert "The results have been updated since the review" in en  # katsauksen kärki on toinen
    assert "nan" not in en.lower().replace("nano", "") and "None" not in en


@pytest.mark.parametrize("today", [date(2027, 1, 1), date(2027, 2, 1), date(2027, 12, 31)])
def test_year_labels_fit_in_the_chart(site_data, today):
    """Vuodenvaihteessa 2027 viimeinen vuosiluku leikkautui reunaan ("20")."""
    d = replace(site_data[0], today=today)
    for w, h in ((960, 430), (380, 330)):
        svg = front_site._chart(d, "en", w, h, "")
        years = re.findall(r'<text x="([\d.]+)" y="\d+">(\d{4})</text>', svg)
        assert years and all(float(x) + 32 <= w for x, _ in years)


def test_model_without_results_says_so(site_data):
    d, _ = site_data
    info = d.catalog.row(1, named=True)
    empty = replace(d, results=d.results | {info["model_id"]: d.results[info["model_id"]].clear()})
    text = front_site.model_page(empty, info, None, "en")
    assert "no test results for this model" in text and "Find cheaper alternatives" not in text


def test_model_page_marks_outliers_and_anchors(site_data):
    d, _ = site_data
    row = d.ranked.filter(pl.col("model_id").is_in(list(d.fixed))).row(0, named=True)
    mid = row["model_id"]
    info = d.catalog.filter(pl.col("model_id") == mid).row(0, named=True)
    flagged = d.results[mid].with_columns(is_outlier=pl.Series([True] + [False] * (
        d.results[mid].height - 1)))  # fmt: skip
    text = front_site.model_page(replace(d, results=d.results | {mid: flagged}), info, row, "en")
    assert text.count("(outlier)") == 1 and "fixed by convention" in text
    other = next(r for r in d.ranked.iter_rows(named=True) if r["model_id"] not in d.fixed)
    info = d.catalog.filter(pl.col("model_id") == other["model_id"]).row(0, named=True)
    assert "fixed by convention" not in front_site.model_page(d, info, other, "en")


def test_price_history_on_the_model_page(site_data):
    from forecaster.config import VendorPrice
    from forecaster.dashboard.profile import PriceChange

    d, _ = site_data
    info = d.catalog.row(1, named=True)
    src = {"model_id": info["model_id"], "launch": True, "source": "https://x.test"}
    old = VendorPrice(input=0.9, output=4, **src)
    new = VendorPrice(input=0.5625, output=2.6, **src)
    changes = [PriceChange(date.max, "H & Co", new, None), PriceChange(d.today, None, old, new)]

    def page(found, lang):
        shown = replace(d, changes=d.changes | {info["model_id"]: found})
        return re.sub(r"</?span[^>]*>", "", front_site.model_page(shown, info, None, lang))

    en, fi = page(changes, "en"), page(changes, "fi")
    assert "$0.90 / $4.00 → $0.5625 / $2.60" in en and "−36%" in en and "−36 %" in fi
    assert "H &amp; Co" in en and "(announced in advance)" in en
    assert "no longer priced per token" in en
    assert "Hintahistoria" in fi and "Price history" not in page([], "en")


def test_removed_model_page_is_deleted_but_weeks_stay(tmp_path):
    files = {
        "index.html": "a",
        "models/a.html": "a",
        "fi/models/a.html": "a",
        "2026-12-21.html": "a",
    }
    weekly_site.write_site(tmp_path, files)
    weekly_site.write_site(tmp_path, {"index.html": "b", "models/b.html": "b"})
    left = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.html")}
    assert left == {"index.html", "models/b.html", "2026-12-21.html"}


def test_render_uses_only_exported_data(project, monkeypatch):  # noqa: F811
    """Julkaisu kulkee export_publicin läpi, joka pysäyttää muut kuin sallitut tuloslähteet."""
    seen = []
    monkeypatch.setattr(front_site.Repository, "export_public", lambda r, src: seen.append(src))
    monkeypatch.setattr(front_site, "load", lambda paths, today, db: db)
    monkeypatch.setattr(front_site, "build", lambda db: {"db": db.name})
    paths = get_paths(project["root"])
    assert front_site.render(paths) == {"db": "public.duckdb"}
    assert seen == [paths.db_path]


def test_blocked_data_is_not_pushed_to_the_site(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from forecaster import release_gate, update
    from forecaster.cli import app

    pushed = []
    monkeypatch.setattr(update, "run_weekly_review", lambda paths, today: "ok")
    monkeypatch.setattr(update, "publish_weekly_site", lambda paths: pushed.append(1) or "ok")
    monkeypatch.setattr(release_gate, "run_gate", lambda paths: [])
    for code, expected in ((3, []), (1, []), (0, [1])):
        monkeypatch.setattr(release_gate, "exit_code", lambda found, code=code: code)
        res = CliRunner().invoke(app, ["weekly", "--push", "--root", str(tmp_path)])
        assert pushed == expected and (res.exit_code == 0) == (code == 0), res.output
