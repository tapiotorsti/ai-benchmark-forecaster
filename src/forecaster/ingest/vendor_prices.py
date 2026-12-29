"""Oma hintakanta: config/vendor_prices/*.yaml → model_prices (source_name 'vendor' tai
'vendor_open').

Hinnat on luettu valmistajien omista hinnastoista ja julkaisutiedotteista sekä avoimille
malleille nimettyjen isäntien hinnastoista, ja jokaisella rivillä on lähde-URL. Kun mallilla
on useita isäntiä (valmistajan oma rajapinta on yksi niistä), oma hinta on kunakin päivänä
halvin silloin voimassa oleva isäntähinta.
Kokoelma on lisensoitu CC0:lla, joten toisin kuin llm-prices ja OpenRouter, se voidaan
julkaista. Lähde ei hae verkosta: rivit kirjataan käsin tai työkalulla tiedostoihin.

Avoin malli = mallilla on vähintään yksi nimetyn isännän rivi tai kuittaus, ettei kirjattavilla
isännillä ole sille hintaa (host_checks); sen rivit tallennetaan lähteellä 'vendor_open', muiden
lähteellä 'vendor'. Paikallisesti (Repository.get_price_at_dates)
suljetun mallin oma hinta ohittaa muut lähteet mallin ensimmäisestä omasta valid_from-päivästä
alkaen. Avoimella mallilla käytetään kunakin päivänä halvempaa omasta ja muiden lähteiden
hinnasta, koska rajattu isäntäjoukko ei löydä kaikkia halvimpia tarjoajia. Myös
tarkistamattomat rivit ovat käytössä.
"""

from __future__ import annotations

from datetime import date
from math import inf
from pathlib import Path

from forecaster.config import Paths, load_vendor_prices
from forecaster.db.models import PriceRow
from forecaster.db.repository import OWN_PRICE_SOURCES, Repository
from forecaster.ingest.base import IngestReport, run_ingest

SOURCE, OPEN_SOURCE = OWN_PRICE_SOURCES  # suljetut mallit, avoimet mallit (isäntiä)
STALE_DAYS = 90  # käytössä olevan mallin hinta tarkistetaan vähintään näin usein
OPEN_GAP_RATIO = 2.0  # avoimen mallin oma hinta / muiden hinta, josta varoitetaan


def fetch(paths: Paths, as_of: date | None = None) -> Path:
    """Ei verkkohakua: palauttaa hintatiedostojen kansion (update.py:n Source-rajapinta)."""
    return paths.config_dir / "vendor_prices"


def ingest(repo: Repository, paths: Paths, payload: Path | None = None) -> IngestReport:
    """Korvaa kaikki vendor-rivit tiedostojen sisällöllä. Tuntematon model_id raporttiin
    (unknown_aliases); sama malli, isäntä ja päivä kahdesti on virhe."""

    def work(run_id: str, report: IngestReport) -> None:
        files = load_vendor_prices(paths)
        release = repo.get_release_dates()
        # malli → isäntä → [(valid_from, input, output)]; isäntä None = valmistajan oma API
        by_host: dict[str, dict[str | None, list[tuple[date, float, float]]]] = {}
        seen: set[tuple[str, str | None, date]] = set()
        unknown: set[str] = set()
        n_unverified = 0
        for f in files:
            for p in f.prices:
                report.rows_fetched += 1
                if p.model_id not in release:
                    unknown.add(p.model_id)
                    continue
                valid_from = p.valid_from or release[p.model_id]  # launch: true
                key = (p.model_id, p.host, valid_from)
                if key in seen:
                    who = p.host or "valmistaja"
                    raise ValueError(f"{f.provider}: {p.model_id} ({who}) {valid_from} kahdesti")
                seen.add(key)
                by_host.setdefault(p.model_id, {}).setdefault(p.host, []).append(
                    (valid_from, p.input, p.output)
                )
                if p.ended:  # tarjoaja lopetti: hinta ei ole tästä päivästä alkaen valittavissa
                    if p.ended <= valid_from:
                        raise ValueError(f"{f.provider}: {p.model_id} päättyy ennen alkua")
                    by_host[p.model_id][p.host].append((p.ended, inf, inf))
                n_unverified += p.status != "verified"
        # Avoin: vähintään yksi isäntärivi tai kuittaus, ettei isäntiä ole (host_checks)
        open_models = {m for m, hosts in by_host.items() if any(h is not None for h in hosts)}
        open_models |= {c.model_id for f in files for c in f.host_checks} & set(by_host)
        rows = cheapest_over_hosts(by_host, open_models)
        retired: dict[str, date] = {}
        for f in files:
            for r in f.retirements:
                if r.model_id not in release:
                    unknown.add(r.model_id)
                    continue
                if r.model_id in retired:
                    raise ValueError(f"{f.provider}: {r.model_id} poistumispäivä kahdesti")
                if r.retired <= release[r.model_id]:
                    raise ValueError(f"{f.provider}: {r.model_id} poistuu ennen julkaisua")
                retired[r.model_id] = r.retired
        unknown |= {
            c.model_id
            for f in files
            for c in [*f.gap_checks, *f.mismatch_checks, *f.host_checks]
            if c.model_id not in release
        }
        report.rows_upserted = repo.replace_source_prices(OWN_PRICE_SOURCES, rows)
        repo.replace_retirements(SOURCE, retired.items())
        report.unknown_aliases = sorted(unknown)
        if retired:
            report.notes.append(f"{len(retired)} mallin poistumispäivä (pois hintasarjasta)")
        if not rows:
            status = "ei rivejä (config/vendor_prices/ puuttuu tai on tyhjä)"
        elif n_unverified:
            status = f"{n_unverified} riviä tarkistamatta"
        else:
            status = "kaikki rivit tarkistettu"
        report.notes += [
            f"{len(files)} tiedostoa, {len(by_host)} mallia, "
            f"{sum(len(h) > 1 for h in by_host.values())} mallilla useita isäntiä, "
            f"{len(open_models)} avointa mallia (oma hinta ei ohita halvempia lähteitä)",
            status,
            "Lisenssi: CC0 (oma kokoelma, lähteet riveillä)",
        ]
        # Ilman isäntäriviä ja kuittausta (host_checks) oma hinta ohittaisi halvemmat
        no_host = sorted((set(by_host) - open_models) & repo.get_open_weight_models())
        if no_host:
            report.notes.append(
                "avoimien painojen malli ilman isäntäriviä tai kuittausta (käsitellään suljettuna, "
                "oma hinta ohittaa muut lähteet; kirjaa isäntähinnat tai host_checks): "
                f"{', '.join(no_host)}"
            )
        # Ero muihin lähteisiin samana päivänä: väärä alkupäivä tai puuttuva hinnanmuutos?
        mism = open_mismatches(repo, files, date.today())
        report.notes += [
            f"poikkeaa muista lähteistä: {m['model_id']} {m['valid_from']} oma "
            f"{m['own']:.4g}, muut {m['other']:.4g} (tarkista alkupäivä ja hinnanmuutokset)"
            for m in mism
        ]
        n_ack = len(repo.own_price_mismatches()) - len(mism)
        if n_ack:
            report.notes.append(f"{n_ack} tarkistettua poikkeamaa kuitattu (mismatch_checks)")

    return run_ingest(repo, SOURCE, work)


def open_mismatches(repo: Repository, files: list, today: date) -> list[dict]:
    """own_price_mismatches ilman kuitattuja (mismatch_checks): kuittaus koskee oman rivin
    (model_id, valid_from) poikkeamaa samaan suuntaan, ja se vanhenee STALE_DAYS päivässä."""
    acks = {(c.model_id, c.valid_from): c for f in files for c in f.mismatch_checks}

    def acknowledged(m: dict) -> bool:
        c = acks.get((m["model_id"], m["valid_from"]))
        return (
            c is not None
            and (today - c.checked).days <= STALE_DAYS
            and c.own_lower == (m["own"] < m["other"])
        )

    return [m for m in repo.own_price_mismatches() if not acknowledged(m)]


def _blend(i: float, o: float) -> float:
    return (3 * i + o) / 4


def cheapest_over_hosts(
    by_host: dict[str, dict[str | None, list[tuple[date, float, float]]]],
    open_models: set[str] | frozenset[str] = frozenset(),
) -> list[PriceRow]:
    """Jokaisena päivänä, jona jonkin isännän hinta muuttuu, halvin (blended) silloin voimassa
    oleva isäntähinta. Isäntä, jonka ensimmäinen hinta on myöhemmin, ei vaikuta ennen sitä.
    Ääretön hinta = isäntä lopetti; jos muita ei ole, viimeinen hinta jää voimaan (mallin
    poistuminen kirjataan retirements-listaan).
    open_models-joukon mallien rivit saavat lähteen OPEN_SOURCE, muut SOURCE."""
    out: list[PriceRow] = []
    for model_id, hosts in sorted(by_host.items()):
        source = OPEN_SOURCE if model_id in open_models else SOURCE
        series = {h: sorted(rows) for h, rows in hosts.items()}
        prev = None
        for d in sorted({r[0] for rows in series.values() for r in rows}):
            current = [
                [r for r in rows if r[0] <= d][-1] for rows in series.values() if rows[0][0] <= d
            ]
            _, i, o = min(current, key=lambda r: (_blend(r[1], r[2]), r[1]))
            if i < inf and (i, o) != prev:
                out.append(PriceRow(model_id=model_id, valid_from=d, source_name=source,
                                    input_cost_per_1m=i, output_cost_per_1m=o))  # fmt: skip
                prev = (i, o)
    return out


def maintenance_alerts(repo: Repository, paths: Paths, today: date) -> list[tuple[str, str, str]]:
    """Viikkoajon ylläpitohälytykset (taso, koodi, viesti):
    - retirement_unconfirmed (warning): ilmoitettu poistumispäivä on mennyt, mutta se on
      kirjattu ennen poistumista (checked < retired) → vahvista lähteestä ja päivitä checked;
    - stale_price (warning): käytössä olevan mallin isännän viimeisin hinta on tarkistettu yli
      STALE_DAYS päivää sitten → lue nykyhinta ja päivitä (rivit ilman checked-päivää kuuluvat
      unverified_prices-hälytykseen);
    - open_price_gap (warning): avoimen mallin muiden lähteiden uusin hinta on alle
      1/OPEN_GAP_RATIO uusimmasta omasta → halpa hinta päätyy sarjaan, tarkista se. Aidoksi
      todettu ero kuitataan (gap_checks: max_ratio, checked); varoitus palaa, kun kuittaus on
      yli STALE_DAYS päivää vanha tai oma/muut ylittää max_ratio-rajan;
    - open_without_host (warning): avoimen painon mallilla on vain valmistajan rivejä eikä
      tuoretta kuittausta (host_checks). Ilman kuittausta mallia käsitellään suljettuna, ja oma
      hinta ohittaa halvemmat lähteet. Vanhentunut kuittaus (yli STALE_DAYS päivää) palauttaa
      varoituksen, mutta malli pysyy avoimena;
    - price_mismatch ja unverified_prices (info): tunnetut erot eivät nosta ajon tilaa.
      Tarkistettu poikkeama kuitataan (mismatch_checks), ks. open_mismatches."""
    files = load_vendor_prices(paths)
    retired = {r.model_id: r for f in files for r in f.retirements}
    out: list[tuple[str, str, str]] = []

    def listed(items: list[str]) -> str:
        more = f" … ja {len(items) - 8} muuta" if len(items) > 8 else ""
        return ", ".join(items[:8]) + more

    unconfirmed = sorted(
        f"{r.model_id} ({r.retired})"
        for r in retired.values()
        if r.retired <= today and (r.checked is None or r.checked < r.retired)
    )
    if unconfirmed:
        out.append(("warning", "retirement_unconfirmed",
                    f"Ilmoitettu poistumispäivä mennyt, vahvista lähteestä ja päivitä checked: "
                    f"{listed(unconfirmed)}"))  # fmt: skip
    latest: dict[tuple[str, str | None], tuple[date, date | None, date | None]] = {}
    for f in files:
        for p in f.prices:
            key = (p.model_id, p.host)
            vf = p.valid_from or date.min
            prev = latest.get(key)
            if prev is None or vf >= prev[0]:
                latest[key] = (vf, p.checked, p.ended)
    stale = sorted(
        f"{m} ({h or 'valmistaja'})"
        for (m, h), (_, checked, ended) in latest.items()
        if (m not in retired or retired[m].retired > today)
        and (ended is None or ended > today)
        and checked is not None  # tarkistamattomat: unverified_prices (info)
        and (today - checked).days > STALE_DAYS
    )
    if stale:
        out.append(("warning", "stale_price",
                    f"{len(stale)} hintaa tarkistamatta yli {STALE_DAYS} päivään "
                    f"(aja forecaster check-prices): {listed(stale)}"))  # fmt: skip
    acks = {c.model_id: c for f in files for c in f.gap_checks}

    def acknowledged(g: dict) -> bool:
        """Kuitattu ero (gap_checks): tuore kuittaus, eikä suhde ylitä kuitattua rajaa."""
        c = acks.get(g["model_id"])
        return (
            c is not None
            and (today - c.checked).days <= STALE_DAYS
            and g["own"] <= c.max_ratio * g["other"]
        )

    gaps = [
        f"{g['model_id']} (oma {g['own']:.3g}, muut {g['other']:.3g})"
        for g in repo.open_price_gaps(OPEN_GAP_RATIO)
        if (g["model_id"] not in retired or retired[g["model_id"]].retired > today)
        and not acknowledged(g)
    ]
    if gaps:
        out.append(("warning", "open_price_gap",
                    f"Avoimen mallin muiden lähteiden hinta alle 1/{OPEN_GAP_RATIO:g} omasta "
                    f"(päätyy sarjaan; tarkista, onko se vanhentunut tai virheellinen): "
                    f"{listed(gaps)}"))  # fmt: skip
    # Avoimen painon malli ilman isäntäriviä ja kuittausta käsitellään suljettuna: oma hinta
    # ohittaisi halvemmat lähteet (2026-12-18 Inkling-Small jäi tuonnin huomautukseksi huomaamatta)
    priced = {p.model_id for f in files for p in f.prices}
    hosted = {p.model_id for f in files for p in f.prices if p.host is not None}
    no_host_ok = {
        c.model_id for f in files for c in f.host_checks if (today - c.checked).days <= STALE_DAYS
    }
    no_host = sorted(
        m
        for m in (priced - hosted - no_host_ok) & repo.get_open_weight_models()
        if m not in retired or retired[m].retired > today
    )
    if no_host:
        out.append(("warning", "open_without_host",
                    "Avoimen painon mallilla vain valmistajan hinta (tarkista isännät: kirjaa "
                    "isäntähinta tai päivitä kuittaus host_checks): "
                    f"{listed(no_host)}"))  # fmt: skip
    mism = [f"{m['model_id']} {m['valid_from']}" for m in open_mismatches(repo, files, today)]
    if mism:
        out.append(("info", "price_mismatch",
                    f"Oma hinta poikkeaa muista lähteistä (> 10 %): {listed(mism)}"))  # fmt: skip
    n_unv = sum(p.status != "verified" for f in files for p in f.prices)
    if n_unv:
        out.append(("info", "unverified_prices", f"{n_unv} omaa hintariviä tarkistamatta."))
    return out
