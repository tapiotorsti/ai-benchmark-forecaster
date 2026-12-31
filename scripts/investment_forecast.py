"""Rinnakkaiset ennusteet vuodelle 2027: aika vai investoinnit (A53)?

Laskee kolme suoraa samoista rintamamalleista: koko jakson aikasuora, tuoreimman kahden vuoden
aikasuora ja investointisuora θ = α + β·ln K(t − 12 kk). Säännöt on kirjattu suunnitelman kohtaan
A53 ennen kuin tätä ajettiin oikealla datalla. Ei muuta varsinaista ennustetta. Ensimmäinen ajo
on lukitus: ennusteet jokaiselle vuoden 2027 päivälle tallennetaan tiedostoon
data/investment_forecast.json, eikä skripti aja uudelleen, jos tiedosto on olemassa. Ennustekirja
(forecaster ledger) julkaisee tiedoston kansiossa experiments/.

Käyttö: python scripts/investment_forecast.py [--fetch]
--fetch hakee investointiluvut SEC:n rajapinnasta kansioon data/raw/sec/<pvm>/.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date, timedelta

import httpx
import numpy as np
import polars as pl
from simulate_investment_test import COMPANIES, START, WINDOW, log_capital, predict, year

from forecaster.config import get_paths, load_forecast
from forecaster.dashboard.data import forecast_input, with_frontier
from forecaster.db.repository import Repository

PPE = "PaymentsToAcquirePropertyPlantAndEquipment"
SERIES = {  # tunnus → (SEC:n yhtiönumero, kenttä)
    "msft": ("0000789019", PPE),
    "googl": ("0001652044", PPE),
    "amzn": ("0001018724", "PaymentsToAcquireProductiveAssets"),
    "meta": ("0001326801", PPE),
    "orcl": ("0001341439", PPE),
}
URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{}/us-gaap/{}.json"


def fetch(folder) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers={"User-Agent": "research-script/1.0"}, timeout=30) as c:
        for name, (cik, tag) in SERIES.items():
            res = c.get(URL.format(cik, tag))
            res.raise_for_status()
            (folder / f"{name}.json").write_bytes(res.content)
            time.sleep(0.3)  # SEC:n raja on 10 pyyntöä sekunnissa


def main() -> None:
    paths, today = get_paths(None), date.today()
    target = paths.data_dir / "investment_forecast.json"
    if target.exists():
        sys.exit(f"Ennusteet on jo lukittu: {target}")
    root = paths.data_dir / "raw" / "sec"
    if "--fetch" in sys.argv:
        fetch(root / today.isoformat())
    folder = sorted(root.iterdir())[-1]
    assert set(SERIES) == set(COMPANIES)
    lnk = log_capital(folder)
    with Repository.connect(paths.db_path, read_only=True, wait_seconds=60) as r:
        run = r.latest_run_id()
        scores = r.get_models_overview(run)
    top = with_frontier(forecast_input(scores, load_forecast(paths), today)).filter(
        pl.col("is_frontier") & (pl.col("release_date") >= START)
    )
    top = top.sort("release_date")
    t = np.array([year(d) for d in top["release_date"]])
    theta = top["theta"].to_numpy()
    now = year(today)
    late = t > now - WINDOW
    if late.sum() < 4:
        sys.exit("Tuoreessa ikkunassa on alle 4 rintamamallia")
    days = [today + timedelta(days=k) for k in range(1, (date(2027, 12, 31) - today).days + 1)]
    new = np.array([year(d) for d in days])
    lines = {
        "time": predict(t, theta, new),
        "recent_time": predict(t[late], theta[late], new),
        "investment": predict(lnk(t), theta, lnk(new)),
    }
    out = {
        "locked": today.isoformat(), "irt_run_id": run, "investments_read": folder.name,
        "frontier": list(zip(top["model_id"].to_list(), top["release_date"].cast(str).to_list(),
                             theta.round(4).tolist(), strict=True)),
        "n_recent": int(late.sum()),
        "forecast": [{"date": d.isoformat(), **{k: round(float(v[i]), 5) for k, v in lines.items()}}
                     for i, d in enumerate(days)],
    }  # fmt: skip
    target.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"Rintamamalleja {len(t)} (tuoreessa ikkunassa {late.sum()}), IRT-ajo {run}")
    print("päivä       aika  tuore aika  investoinnit")
    for row in out["forecast"]:
        if row["date"].endswith("-01") or row["date"] == "2027-12-31":
            print("  ".join(str(v) for v in row.values()))
    print(target)


if __name__ == "__main__":
    main()
