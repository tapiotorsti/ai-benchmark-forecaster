"""Viikkokatsausten (A42) staattiset sivut ja RSS-syötteet.

Dashboard ei voi jakaa syötettä, ja staattinen sivu aukeaa heti. Sivut rakennetaan kannan
katsauksista joka kerta uudelleen, joten osoitteet pysyvät samoina. Haaraan tehdään tavallisia
committeja työkansiossa data/weekly_site; pääkansion työpuuhun ei kosketa. Samat tiedostot
julkaistaan omassa osoitteessa SITE_URL (Hugging Face, hf_publish.py, A46) ja vanhassa osoitteessa
OLD_SITE_URL (GitHub Pages), jota vanhat linkit ja RSS-tilaukset käyttävät.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from email.utils import format_datetime
from html import escape
from pathlib import Path

from forecaster.config import Paths
from forecaster.dashboard import weekly_text as wt
from forecaster.dashboard.i18n import tr
from forecaster.db.repository import Repository
from forecaster.ledger import git, open_worktree

BRANCH = "gh-pages"
SITE_URL = "https://www.capabilityforecast.com"
APP_URL = "https://app.capabilityforecast.com"
# Avustajatyökalu (MCP, mcp_server.py). Käyttäjien asetuksissa: älä muuta osoitetta.
ASSISTANT_URL = "https://mcp.capabilityforecast.com/mcp"
DATA_URL = "https://huggingface.co/datasets/torget/capability-forecast-data"
# RSS:n tunnisteet pysyvät vanhassa osoitteessa: muutos näyttäisi vanhat viikot uusina
OLD_SITE_URL = "https://tapiotorsti.github.io/ai-benchmark-forecaster"
FOLDER = {"en": "", "fi": "fi/"}
APP_LANG = {"en": "English", "fi": "Suomi"}

STYLE = """
:root { color-scheme: light dark; }
body { font: 17px/1.55 system-ui, sans-serif; max-width: 42rem; margin: 0 auto; padding: 1.5rem; }
h1 { font-size: 1.7rem; line-height: 1.25; } h2 { font-size: 1.1rem; margin-top: 1.8rem; }
nav, footer { font-size: .9rem; } nav a { margin-right: 1rem; }
footer { margin-top: 2.5rem; border-top: 1px solid #8886; padding-top: 1rem; }
.lead { font-size: 1.15rem; } li { margin: .3rem 0; }
"""


def page_url(end, lang: str) -> str:
    return f"{SITE_URL}/{FOLDER[lang]}{end}.html"


def guid(end, lang: str) -> str:
    return f"{OLD_SITE_URL}/{FOLDER[lang]}{end}.html"


def feed_url(lang: str) -> str:
    return f"{SITE_URL}/{FOLDER[lang]}feed.xml"


def _name(lang: str) -> str:
    return tr(lang, "AI Capability Forecast – viikkokatsaukset",
              "AI Capability Forecast – weekly reviews")  # fmt: skip


def _page(title: str, body: str, lang: str, other: str, description: str) -> str:
    app = f"{APP_URL}/weekly?lang={APP_LANG[lang]}"
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="alternate" type="application/rss+xml" title="{escape(_name(lang))}" \
href="{feed_url(lang)}">
<style>{STYLE}</style>
</head>
<body>
<nav><a href="{SITE_URL}/{FOLDER[lang]}">{tr(lang, "Kaikki viikot", "All weeks")}</a>\
<a href="{app}">Dashboard</a><a href="{feed_url(lang)}">RSS</a>\
<a href="{other}">{tr(lang, "In English", "Suomeksi")}</a></nav>
<main>
{body}
</main>
<footer>{
        tr(
            lang,
            "Tulokset: Epoch AI (CC BY 4.0), muokattu. Arviot ja ennusteet ovat tämän projektin.",
            "Results: Epoch AI (CC BY 4.0), modified. The estimates and forecasts "
            "are this project's own.",
        )
    } <a href="https://epoch.ai/benchmarks">epoch.ai</a></footer>
</body>
</html>
"""


def _content(r: dict, lang: str) -> str:
    parts = [f'<p class="lead">{escape(wt.lead(r, lang))}</p>']
    for heading, rows in wt.sections(r, lang):
        items = "".join(f"<li>{escape(x)}</li>" for x in rows)
        parts.append(f"<h2>{escape(heading)}</h2>\n<ul>{items}</ul>")
    parts.append(f"<p><small>{escape(wt.note(r, lang))}</small></p>")
    return "\n".join(parts)


def _feed(reviews: list[dict], lang: str) -> str:
    ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")

    def add(parent, tag: str, text: str, **attrs) -> None:
        ET.SubElement(parent, tag, attrs).text = text

    add(ch, "title", _name(lang))
    add(ch, "link", f"{SITE_URL}/{FOLDER[lang]}")
    add(ch, "description", tr(lang, "Mikä muuttui tekoälymallien kyvykkyydessä ja ennusteessa.",
                              "What changed in AI model capability and the forecast."))  # fmt: skip
    add(ch, "language", lang)
    link = {"href": feed_url(lang), "rel": "self", "type": "application/rss+xml"}
    ET.SubElement(ch, "{http://www.w3.org/2005/Atom}link", link)
    for r in reviews:
        item = ET.SubElement(ch, "item")
        url = page_url(r["end"], lang)
        add(item, "title", wt.title(r, lang))
        add(item, "link", url)
        add(item, "guid", guid(r["end"], lang), isPermaLink="true")
        day = datetime.combine(date.fromisoformat(str(r["end"])), time(12), UTC)
        add(item, "pubDate", format_datetime(day))
        add(item, "description", _content(r, lang))
    ET.indent(rss)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"


def site_files(reviews: list[dict], page=_page) -> dict[str, str]:
    """Sivuston tiedostot: suhteellinen polku → sisältö. reviews: uusin ensin. page: sivun runko
    (front_site käyttää omaansa)."""
    files = {".nojekyll": ""}
    for lang, folder in FOLDER.items():
        other = "fi" if lang == "en" else "en"
        for r in reviews:
            heading = wt.title(r, lang)
            body = f"<h1>{escape(heading)}</h1>\n{_content(r, lang)}"
            files[f"{folder}{r['end']}.html"] = page(
                heading, body, lang, page_url(r["end"], other), wt.lead(r, lang)
            )
        rows = "".join(
            f'<li><a href="{page_url(r["end"], lang)}">{escape(wt.day_text(r["end"], lang))}</a>: '
            f"{escape(wt.lead(r, lang))}</li>"
            for r in reviews
        )
        heading = tr(lang, "Mikä muuttui viikon aikana", "What changed each week")
        intro = tr(lang, "Uudet tekoälymallit, kyvykkyyden kärki ja ennusteen muutokset "
                   "viikoittain.",
                   "New AI models, the capability frontier and changes in the forecast, week by "
                   "week.")  # fmt: skip
        body = f"<h1>{heading}</h1>\n<p>{intro}</p>\n<ul>{rows}</ul>"
        files[f"{folder}index.html"] = page(
            _name(lang), body, lang, f"{SITE_URL}/{FOLDER[other]}", intro
        )
        files[f"{folder}feed.xml"] = _feed(reviews, lang)
    return files


def write_site(folder: Path, files: dict[str, str]) -> None:
    """Kirjoittaa tiedostot. Poistaa mallisivut, joiden mallia ei enää ole; muita tiedostoja ei
    poisteta, joten viikkokatsausten osoitteet säilyvät."""
    for old in folder.glob("**/models/*.html"):
        if old.relative_to(folder).as_posix() not in files:
            old.unlink()
    for name, text in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))


def update_site(
    paths: Paths, *, push: bool = False, render: Callable[[Paths], dict[str, str]] | None = None
) -> str:
    """Rakentaa sivut ja commitoi ne haaraan gh-pages. Pusku on tavallinen (ei --force).
    render: koko sivuston tiedostot (front_site.render); oletuksena pelkät katsaukset."""
    root, folder = paths.root.resolve(), paths.data_dir.resolve() / "weekly_site"
    with Repository.connect(paths.db_path, read_only=True, wait_seconds=120.0) as repo:
        reviews = repo.get_weekly_reviews()
    if not reviews:
        return "ei katsauksia"
    files = render(paths) if render else site_files(reviews)
    remote = bool(git(root, "ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}"))
    open_worktree(root, folder, remote, BRANCH)
    write_site(folder, files)
    git(folder, "add", "-A")
    if git(folder, "status", "--porcelain"):
        git(folder, "commit", "--quiet", "-m", f"Publish site ({date.today():%Y-%m-%d})")
    if push:
        git(folder, "push", "--quiet", "origin", f"{BRANCH}:{BRANCH}")
    return f"{len(reviews)} katsausta, uusin {reviews[0]['end']}"
