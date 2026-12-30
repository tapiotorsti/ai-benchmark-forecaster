"""Oman hintakannan tarkistus hinnastosivuja ja rajapintoja vasten (`forecaster check-prices`, A47).

Hakee sivut ja rajapinnat (config/price_pages.yaml), etsii mallin nimen ja vertaa sen hintoja
kirjattuun. Komento ei muuta hintoja: muuttuneet, kadonneet ja lukukelvottomat rivit listataan
ihmisen tarkistettaviksi. Vahvistettujen rivien `checked`-päivän voi päivittää erikseen.

Sääntö on tarkoituksella tiukka, koska väärä "ennallaan" piilottaisi muutoksen. Hinta vahvistuu
neljällä tavalla:
- myyjän rajapinta (JSON): täsmälleen yhdellä myynnissä olevalla mallilla on sama nimi ja
  kirjatut hinnat; alennus on omassa kentässään, ja hinta on listahinta;
- hinnastotaulukko: mallin nimen ensimmäisen hinnallisen esiintymän jälkeen ensimmäinen hinta on
  kirjattu syötehinta ja jokin sitä seuraavista kirjattu vastaushinta;
- mallin oma sivu: nimi on sivun otsikossa, ja sivun ensimmäiset hinnat täsmäävät samoin;
- poikkeus: sivulla on konfiguraation vertailuteksti.
Jos sama hinta täsmää vain myöhemmässä esiintymässä (esim. Batch tai Priority) tai tarjoajan kaksi
sivua näyttävät eri hinnan, rivi jää käsin tarkistettavaksi.

Rajoitukset, joissa rivi voi vahvistua virheellisesti:
- mallilla ei ole hintaa, ja sen jälkeen sivulla on samanhintainen malli, jota ei ole
  hintakannassa (teksti katkaistaan vain tunnettuihin malleihin);
- hinta on yliviivattu pelkällä CSS-tyylillä (vain del-, s- ja strike-tagit tunnistetaan).
"""

from __future__ import annotations

import html
import json
import re
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from forecaster.config import (
    Paths,
    PricePage,
    PricePagesFile,
    VendorPrice,
    load_price_pages,
    load_vendor_prices,
)

WINDOW = 400  # merkkiä mallin nimen jälkeen
N_PRICES = 6  # montako hintaa nimen jälkeen katsotaan
PAUSE_S = 1.0  # saman palvelimen pyyntöjen väli
# Yleinen tunniste ilman projektin tietoja
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; price-check/1.0)"}

OK, CHANGED, GONE, MANUAL = "ok", "changed", "gone", "manual"
FIELD = r"(?m)^(?:  - |    ){}:[ \t]*([^\r\n#]*?)[ \t]*(?:#.*)?\r?$"  # YAML-kentän arvo
Fetch = Callable[[str], tuple[int, str]]  # url → (tilakoodi, HTML); virhe nostaa poikkeuksen


@dataclass(frozen=True)
class Row:
    seller: str  # isäntä tai valmistaja
    price: VendorPrice


@dataclass(frozen=True)
class Result:
    row: Row
    status: str
    detail: str = ""
    url: str = ""


def current_rows(paths: Paths, today: date) -> list[Row]:
    """Tänään voimassa olevat hinnat: uusin jo alkanut rivi mallia ja isäntää kohden, ei
    päättyneitä. Ilmoitettu tuleva hinta ei ole vielä mukana."""
    files = load_vendor_prices(paths)
    gone = {r.model_id for f in files for r in f.retirements if r.retired <= today}
    latest: dict[tuple[str, str | None], Row] = {}
    for f in files:
        for p in f.prices:
            key, start = (p.model_id, p.host), p.valid_from or date.min
            if start > today:
                continue
            if key not in latest or start >= (latest[key].price.valid_from or date.min):
                latest[key] = Row(p.host or f.provider, p)
    return [
        r
        for r in latest.values()
        if r.price.model_id not in gone and not (r.price.ended and r.price.ended <= today)
    ]


def page_text(source: str) -> str:
    """Näkyvä teksti ilman skriptejä ja tageilla yliviivattua, välit yhtenä välilyöntinä."""
    source = re.sub(r"(?is)<(script|style|template|del|s|strike)\b.*?</\1\s*>", " ", source)
    source = re.sub(r"<[^>]+>", " ", source)
    return re.sub(r"\s+", " ", html.unescape(source))


def page_title(source: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", source)
    return html.unescape(m.group(1)) if m else ""


def name_pattern(name: str) -> re.Pattern[str]:
    """Nimi erottimista välittämättä (gpt-5-6-sol = GPT-5.6 Sol). Osuma ei saa jatkua numerolla
    tai kirjaimella eikä versionumerolla, jottei GLM-5 osu nimeen GLM-5.3 tai Muse Spark nimeen
    Muse Spark 1.3."""
    parts = re.split(r"[\s\-_./:]+", name)
    body = r"[\s\-_./:p\u2011]*".join(map(re.escape, parts))
    return re.compile(rf"(?i)(?<![a-z0-9.]){body}(?![a-z0-9]|[.\-\u2011]\d|\s\d+\.\d)")


def default_name(model_id: str) -> str:
    """Tunniste rajapinnan muodossa: gpt-5-6-sol → gpt-5.6-sol."""
    return re.sub(r"(?<=\d)-(?=\d)", ".", model_id)


def prices_in(text: str) -> list[float]:
    found = re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", text)
    return [float(x.replace(",", "")) for x in found]


def _same(shown: float, recorded: float) -> bool:
    return abs(shown - recorded) < 1e-9


def _matches(shown: list[float], p: VendorPrice, cached_first: bool) -> bool:
    shown = shown[1:] if cached_first else shown
    return (
        len(shown) > 1 and _same(shown[0], p.input) and any(_same(x, p.output) for x in shown[1:])
    )


def _windows(text: str, name: str, others: list[re.Pattern[str]], width: int) -> list[str]:
    """Teksti nimen jokaisen esiintymän jälkeen, enintään seuraavaan toiseen malliin asti.
    Pidemmän nimen osa (GLM-5.3, kun sivulla on GLM-5.3-Flash) ei ole esiintymä."""
    out, own = [], name_pattern(name)
    for m in own.finditer(text):
        if any((x := o.match(text, m.start())) and x.end() > m.end() for o in others):
            continue
        part = text[m.end() : m.end() + width]
        cuts = [
            x.start()
            for o in others
            for x in o.finditer(part)
            if not (y := own.match(part, x.start())) or y.end() < x.end()
        ]
        out.append(part[: min(cuts)] if cuts else part)
    return out


def _judge(p: VendorPrice, windows: list[str], page: PricePage) -> tuple[str, str]:
    seen = [s for s in (prices_in(w)[:N_PRICES] for w in windows) if s]
    if seen and _matches(seen[0], p, page.cached_first):
        return OK, ""
    if any(_matches(s, p, page.cached_first) for s in seen):
        return MANUAL, "kirjattu hinta on sivulla, mutta mallin ensimmäinen hinta on eri"
    if seen:
        shown = " / ".join(f"${x:g}" for x in seen[0])
        return CHANGED, f"kirjattu ${p.input:g} / ${p.output:g}, sivulla {shown}"
    return GONE, "sivulla ei ole hintaa tälle mallille"


@dataclass(frozen=True)
class Offer:
    """Mallin listahinta myyjän rajapinnasta."""

    name: str
    input: float
    output: float
    discount: float = 0.0  # osuus listahinnasta
    discount_ends: str = ""
    deprecated: float | None = None  # poistumisaika (Unix-aika), voi olla tulevaisuudessa


def api_offers(source: str, fmt: str) -> list[Offer]:
    """Tekstimallien hinnat rajapinnan vastauksesta, USD / 1M tokenia. Puuttuva kenttä tai
    tyhjä hintaluettelo nostaa poikkeuksen, jolloin rivit jäävät käsin tarkistettaviksi."""
    data = json.loads(source)
    if fmt == "wafer":  # hinta sentin miljoonasosina
        offers = [
            Offer(
                m["id"],
                p["input_microcents_per_million"] / 1e8,
                p["output_microcents_per_million"] / 1e8,
            )
            for m in data["data"]
            for p in [m["wafer"]["pricing"]]
        ]
    else:  # deepinfra: sentteinä yhdeltä tokenilta
        offers = [
            Offer(
                m["model_name"],
                p["cents_per_input_token"] * 1e4,
                p["cents_per_output_token"] * 1e4,
                p.get("discount") or 0.0,
                str(p.get("discount_ends_at") or ""),
                m.get("deprecated"),
            )
            for m in data
            for p in [m["pricing"]]
            if p["type"] == "tokens"
        ]
    if not offers:
        raise ValueError("ei yhtään tokenihintaa")
    return offers


def _judge_api(p: VendorPrice, name: str, offers: list[Offer], now: datetime) -> tuple[str, str]:
    """Nimen on vastattava koko tunnistetta tai sen viimeistä osaa (zai-org/GLM-5.3)."""
    own = name_pattern(name)
    hits = [o for o in offers if own.fullmatch(o.name) or own.fullmatch(o.name.rsplit("/", 1)[-1])]
    live = [o for o in hits if o.deprecated is None or o.deprecated > now.timestamp()]
    if not live:
        return GONE, "malli on poistettu myynnistä" if hits else "rajapinnassa ei ole tätä mallia"
    if len(live) > 1:
        return MANUAL, f"usea malli sopii nimeen: {', '.join(o.name for o in live)}"
    [o] = live
    status, notes = OK, []
    if not (_same(o.input, p.input) and _same(o.output, p.output)):
        shown = f"${o.input:.6g} / ${o.output:.6g}"
        status = CHANGED
        notes.append(f"kirjattu ${p.input:g} / ${p.output:g}, rajapinnassa {shown}")
    if o.discount:
        until = f"päättyy {o.discount_ends}" if o.discount_ends else "ei päättymispäivää"
        now_price = f"${o.input * (1 - o.discount):.4g} / ${o.output * (1 - o.discount):.4g}"
        notes.append(f"alennus {o.discount:.0%} ({until}), hinta nyt {now_price}")
    if o.deprecated:
        notes.append(f"myynti päättyy {datetime.fromtimestamp(o.deprecated, UTC):%Y-%m-%d}")
    return status, "; ".join(notes)


def check(
    rows: list[Row], cfg: PricePagesFile, fetch: Fetch, now: datetime | None = None
) -> list[Result]:
    """Vertaa rivit sivuihin. fetch kutsutaan kerran osoitetta kohden."""
    now = now or datetime.now(UTC)
    special = {(m.model_id, m.host): m for m in cfg.models}

    def name(r: Row) -> str:
        s = special.get((r.price.model_id, r.price.host))
        return s.name if s and s.name else default_name(r.price.model_id)

    def pages(r: Row) -> list[tuple[str, PricePage]]:
        out = []
        for page in cfg.pages.get(r.seller, []):
            if page.table or page.api:
                out.append((page.table or page.api, page))
            elif page.model == "source":
                if r.price.source not in {p.table for p in cfg.pages[r.seller]}:
                    out.append((r.price.source, page))
            else:
                out.append((page.model.format(name=name(r)), page))
        return out

    wanted = {s.url for r in rows if (s := special.get((r.price.model_id, r.price.host))) and s.url}
    wanted |= {url for r in rows for url, _ in pages(r)}
    fetched = _fetch_all(sorted(wanted), fetch)
    texts = {u: page_text(v[1]) for u, v in fetched.items() if isinstance(v, tuple)}
    patterns = {id(r): name_pattern(name(r)) for r in rows}

    def one(r: Row) -> Result:
        p, s = r.price, special.get((r.price.model_id, r.price.host))
        if s and s.manual:
            return Result(r, MANUAL, s.manual, p.source)
        if s and s.url:
            got = fetched[s.url]
            if not isinstance(got, tuple) or got[0] != 200:
                return Result(r, MANUAL, f"sivua ei voitu lukea ({_why(got)})", s.url)
            missing = [t for t in s.text if t not in texts[s.url]]
            if missing:
                return Result(r, CHANGED, f"teksti puuttuu: {missing[0]!r}", s.url)
            return Result(r, OK, "", s.url)
        tried: list[Result] = []
        for url, page in pages(r):
            got = fetched[url]
            if not isinstance(got, tuple) or got[0] not in (200, 404, 410):
                tried.append(Result(r, MANUAL, f"sivua ei voitu lukea ({_why(got)})", url))
                continue
            if got[0] != 200:
                tried.append(Result(r, GONE, f"sivua ei enää ole ({got[0]})", url))
                continue
            if page.api:
                try:
                    status, detail = _judge_api(p, name(r), api_offers(got[1], page.format), now)
                except (ValueError, KeyError, TypeError) as exc:
                    status, detail = MANUAL, f"rajapinnan vastausta ei voitu lukea ({exc!r})"
                tried.append(Result(r, status, detail, p.source))
                continue
            text = texts[url]
            if page.gone_text and page.gone_text in text:
                tried.append(Result(r, GONE, f"sivulla lukee {page.gone_text!r}", url))
                continue
            if page.table:
                others = [patterns[id(o)] for o in rows if name(o) != name(r)]
                windows = _windows(text, name(r), others, page.window or WINDOW)
            elif patterns[id(r)].search(page_title(got[1])):
                windows = [text]
            else:  # esim. ohjaus toisen mallin sivulle
                tried.append(Result(r, MANUAL, "sivun otsikossa ei ole mallin nimeä", url))
                continue
            status, detail = _judge(p, windows, page)
            tried.append(Result(r, status, detail, url))
        if not tried:
            return Result(r, MANUAL, "ei automaattista sivua", p.source)
        if {OK, CHANGED} <= {x.status for x in tried}:
            other = next(x for x in tried if x.status == CHANGED)
            return Result(r, MANUAL, f"tarjoajan sivut eri mieltä: {other.detail}", other.url)
        # Vahvin tieto: vahvistus, nähty eri hinta, lukuvirhe (malli voi olla siellä), poistunut.
        # Tasatilanteessa viimeinen, koska mallin oma sivu on luettelossa yleishinnaston jälkeen.
        return min(tried[::-1], key=lambda x: (OK, CHANGED, MANUAL, GONE).index(x.status))

    return [one(r) for r in rows]


def _why(got) -> str:
    return f"koodi {got[0]}" if isinstance(got, tuple) else str(got)


def _fetch_all(urls: list[str], fetch: Fetch) -> dict[str, tuple[int, str] | str]:
    """Sivut palvelimittain rinnakkain, saman palvelimen sivut peräkkäin tauon kanssa."""
    by_host: dict[str, list[str]] = defaultdict(list)
    for u in urls:
        by_host[urlsplit(u).netloc].append(u)

    def run(group: list[str]) -> dict[str, tuple[int, str] | str]:
        out: dict[str, tuple[int, str] | str] = {}
        for i, u in enumerate(group):
            if i:
                time.sleep(PAUSE_S)
            try:
                out[u] = fetch(u)
            except Exception as exc:  # yhden sivun virhe ei saa kaataa tarkistusta
                out[u] = str(exc) or type(exc).__name__
        return out

    with ThreadPoolExecutor(max_workers=6) as pool:
        return {u: v for part in pool.map(run, by_host.values()) for u, v in part.items()}


def web_fetch() -> Fetch:
    """Haku, joka noudattaa robots.txt-sääntöjä. Jos palvelin ei vastaa tai palauttaa 5xx-virheen,
    sivua ei haeta; jos tiedostoa ei ole (4xx), haku on sallittu (RFC 9309)."""
    import httpx

    client = httpx.Client(follow_redirects=True, timeout=30.0, headers=HEADERS)
    rules: dict[str, RobotFileParser] = {}

    def fetch(url: str) -> tuple[int, str]:
        host = urlsplit(url).netloc
        if host not in rules:
            res = client.get(f"https://{host}/robots.txt")
            if res.status_code >= 500:
                raise RuntimeError("robots.txt ei vastaa")
            rules[host] = RobotFileParser()
            rules[host].parse(res.text.splitlines() if res.status_code == 200 else [])
        if not rules[host].can_fetch(HEADERS["User-Agent"], url):
            raise RuntimeError("robots.txt kieltää haun")
        res = client.get(url)
        return res.status_code, res.text

    return fetch


def run(paths: Paths, today: date, fetch: Fetch | None = None) -> list[Result]:
    return check(current_rows(paths, today), load_price_pages(paths), fetch or web_fetch())


def update_checked(folder: Path, results: list[Result], today: date) -> int:
    """Päivittää vahvistettujen (verified) rivien checked-päivän YAML-tiedostoihin. Muu teksti,
    myös kommentit, säilyy ennallaan. Palauttaa muutettujen rivien määrän."""
    todo = {
        (p.model_id, p.host, p.valid_from)
        for r in results
        if r.status == OK and (p := r.row.price).status == "verified" and p.checked != today
    }
    n = 0
    for path in sorted(folder.glob("*.yaml")):
        text = path.read_bytes().decode("utf-8")
        blocks = re.split(r"(?m)^(?=  - model_id:)", text)
        for i, block in enumerate(blocks):

            def field(key: str, block: str = block) -> str | None:
                m = re.search(FIELD.format(key), block)
                return m.group(1).strip("\"'") if m else None

            start = field("valid_from")
            key = (field("model_id"), field("host"), date.fromisoformat(start) if start else None)
            if field("input") is None or key not in todo:
                continue
            blocks[i], k = re.subn(
                r"(?m)^(    checked:[ \t]*)\d{4}-\d\d-\d\d", rf"\g<1>{today}", block, count=1
            )
            n += k
        new = "".join(blocks)
        if new != text:
            path.write_bytes(new.encode("utf-8"))
    return n
