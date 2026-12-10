"""Oma hintakanta: config/vendor_prices/*.yaml → model_prices (source_name = 'vendor').

Hinnat on luettu valmistajien omista hinnastoista ja julkaisutiedotteista (avoimille malleille
ilman valmistajan API:a nimetyn isännän hinnastosta), ja jokaisella rivillä on lähde-URL.
Kokoelma on lisensoitu CC0:lla, joten toisin kuin llm-prices ja OpenRouter, se voidaan
julkaista. Lähde ei hae verkosta: rivit kirjataan käsin tai työkalulla tiedostoihin.

Paikallisesti oma hinta ohittaa muut lähteet mallin ensimmäisestä omasta valid_from-päivästä
alkaen (Repository.get_price_at_dates). Myös tarkistamattomat rivit ovat käytössä.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from forecaster.config import Paths, load_vendor_prices
from forecaster.db.models import PriceRow
from forecaster.db.repository import Repository
from forecaster.ingest.base import IngestReport, run_ingest

SOURCE = "vendor"


def fetch(paths: Paths, as_of: date | None = None) -> Path:
    """Ei verkkohakua: palauttaa hintatiedostojen kansion (update.py:n Source-rajapinta)."""
    return paths.config_dir / "vendor_prices"


def ingest(repo: Repository, paths: Paths, payload: Path | None = None) -> IngestReport:
    """Korvaa kaikki vendor-rivit tiedostojen sisällöllä. Tuntematon model_id raporttiin
    (unknown_aliases); sama malli ja päivä kahdesti on virhe."""

    def work(run_id: str, report: IngestReport) -> None:
        files = load_vendor_prices(paths)
        release = repo.get_release_dates()
        rows: dict[tuple[str, date], PriceRow] = {}
        unknown: set[str] = set()
        n_unverified = 0
        for f in files:
            for p in f.prices:
                report.rows_fetched += 1
                if p.model_id not in release:
                    unknown.add(p.model_id)
                    continue
                valid_from = p.valid_from or release[p.model_id]  # launch: true
                key = (p.model_id, valid_from)
                if key in rows:
                    raise ValueError(f"{f.provider}: {p.model_id} {valid_from} kahdesti")
                rows[key] = PriceRow(model_id=p.model_id, valid_from=valid_from,
                                     source_name=SOURCE, input_cost_per_1m=p.input,
                                     output_cost_per_1m=p.output)  # fmt: skip
                n_unverified += p.status != "verified"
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
        report.rows_upserted = repo.replace_source_prices(SOURCE, rows.values())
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
            f"{len(files)} tiedostoa, {len({k[0] for k in rows})} mallia",
            status,
            "Lisenssi: CC0 (oma kokoelma, lähteet riveillä)",
        ]
        # Ero muihin lähteisiin samana päivänä: väärä alkupäivä tai puuttuva hinnanmuutos?
        report.notes += [
            f"poikkeaa muista lähteistä: {m['model_id']} {m['valid_from']} oma "
            f"{m['own']:.4g}, muut {m['other']:.4g} (tarkista alkupäivä ja hinnanmuutokset)"
            for m in repo.own_price_mismatches(SOURCE)
        ]

    return run_ingest(repo, SOURCE, work)
