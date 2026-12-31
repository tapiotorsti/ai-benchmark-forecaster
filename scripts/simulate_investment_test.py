"""Simulaatio: pystyykö koe erottamaan, ennustavatko investoinnit rintaman θ:aa paremmin kuin aika?

Oikeaa θ:n ja investointien yhteyttä ei lasketa: θ arvotaan keksityissä maailmoissa, joissa
osuus s kehityksestä seuraa investointipääomaa ln K(t − viive) ja loput aikaa. Oikeaa dataa ovat
vain investoinnit (SEC, data/raw/sec) ja mallien julkaisupäivät.

Käyttö: python scripts/simulate_investment_test.py [toistoja]
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

from forecaster.config import get_paths
from forecaster.db.repository import Repository

COMPANIES = ("msft", "googl", "amzn", "meta", "orcl")
DECAY = 0.20  # poisto vuodessa
RATE = 1.8  # θ/vuosi, raportoitu kehitysvauhti
START, NOW = date(2023, 1, 1), date(2026, 12, 30)
# Kärjestä kilpailevien mallien osuus julkaisuista, etäisyys kärjestä (eksponentiaalinen) ja θ:n
# mittausvirhe. Kalibroitu julkaistuihin lukuihin: rintamamalleja noin 23, arkistoiduilla
# lähtöpäivillä toteumamalleja noin 10 ja aikasuoran itseisvirhe noin 0.25 θ.
STRONG, GAP, MEASURE_SD = 0.15, 0.8, 0.2
WANDERS = (0.15, 0.4)  # kärjen satunnainen heilahtelu, θ/√vuosi (satunnaiskulku)
# Vauhti kiihtyy muusta syystä kuin investoinneista: taitekohdat ja vauhti ennen taitetta
KINKS, SLOW = (2024.7, 2025.7, 2026.3), 1.0
# Vauhti kasvaa näin moninkertaiseksi heti etukäteistestin alussa
JUMPS = (1.5, 1.7, 1.9, 2.1, 2.5)
WINDOW = 2.0  # toinen aikamalli: suora vain lähtöpäivää edeltävistä vuosista
MIN_GAIN, LEVEL, MIN_MODELS = 0.15, 0.90, 5
Q_SEED = 20261230


def year(d: date) -> float:
    return d.year + (d - date(d.year, 1, 1)).days / 365.25


def periods(path: Path) -> dict[tuple[date, date], float]:
    """(alkupäivä, loppupäivä) → summa. Oikaistu luku korvaa aiemman."""
    rows = sorted(json.loads(path.read_text())["units"]["USD"], key=lambda x: x["filed"])
    return {(date.fromisoformat(x["start"]), date.fromisoformat(x["end"])): x["val"] for x in rows}


def daily_flow(path: Path, first: date, n: int) -> np.ndarray:
    """Investoinnit tasan päiville. Lyhimmät jaksot ensin; pidemmästä jaksosta (kertymä, vuosi)
    puuttuville päiville jaetaan se, mitä lyhyemmät eivät selitä. NaN = ei tietoa."""
    base = date(2000, 1, 1)
    flow = np.full((first - base).days + n, np.nan)
    for (s, e), v in sorted(periods(path).items(), key=lambda x: (x[0][1] - x[0][0], x[0])):
        part = flow[(s - base).days : (e - base).days + 1]
        empty = np.isnan(part)
        if empty.sum() >= 80:  # muutaman päivän erot jaksojen rajoissa eivät ole aukkoja
            part[empty] = (v - np.nansum(part)) / empty.sum()
    return flow[(first - base).days :]


def log_capital(folder: Path):
    """ln K päivittäin, kertymä nollasta 2012 alkaen. Yhtiön viimeisen raportoidun neljänneksen
    jälkeen virta = vuodentakainen virta × viimeisen neljänneksen kasvu vuodentakaisesta."""
    first = date(2012, 1, 1)
    n = (date(2030, 1, 1) - first).days
    total = np.zeros(n)
    for c in COMPANIES:
        flow = daily_flow(folder / f"{c}.json", first, n)
        start, end = np.flatnonzero(~np.isnan(flow))[[0, -1]]
        flow[:start] = 0  # Alphabet ennen 2013:a ja Amazon ennen 2016:ta eivät ole datassa
        if np.isnan(flow[:end]).any():
            raise ValueError(f"{c}: investoinneissa on aukko")
        growth = flow[end] / flow[end - 365]
        for i in range(end + 1, n):
            flow[i] = flow[i - 365] * growth
        total += flow
    k, level = np.zeros(n), 0.0
    keep = (1 - DECAY) ** (1 / 365.25)
    for i in range(n):
        level = level * keep + total[i]
        k[i] = level
    t0 = year(first)
    grid = t0 + np.arange(n) / 365.25
    return lambda t, lag=1.0: np.interp(np.asarray(t) - lag, grid, np.log(k))


def predict(x, y, x_new):
    xm = x.mean()
    b = ((x - xm) * (y - y.mean())).sum() / ((x - xm) ** 2).sum()
    return y.mean() + b * (x_new - xm)


def trial(t, theta, x, origins, last, rng):
    """Yksi koe: (voittaa aikasuoran, voittaa myös tuoreen aikasuoran, parannus aikasuoraan,
    toteumamalleja)."""
    top = np.maximum.accumulate(np.r_[-np.inf, theta[:-1]])
    rec = theta > top
    tr, yr, xr = t[rec], theta[rec], x[rec]
    diff: dict[int, list] = {}
    for o in origins:
        fit = tr <= o
        new = np.flatnonzero((tr > o) & (tr <= min(o + 1, last)))
        if fit.sum() < 4 or not len(new):
            continue
        ea = np.abs(yr[new] - predict(tr[fit], yr[fit], tr[new]))
        late = fit & (tr > o - WINDOW)
        late = late if late.sum() >= 4 else fit
        ew = np.abs(yr[new] - predict(tr[late], yr[late], tr[new]))
        eb = np.abs(yr[new] - predict(xr[fit], yr[fit], xr[new]))
        for i, *row in zip(new, ea, ew, eb, strict=True):
            diff.setdefault(i, []).append(row)
    if len(diff) < MIN_MODELS:
        return False, False, np.nan, len(diff)
    e = np.array([np.mean(v, axis=0) for v in diff.values()])
    pick = rng.integers(0, len(e), (400, len(e)))
    wins, gains = [], []
    for k in (0, 1):
        gains.append(1 - e[:, 2].mean() / e[:, k].mean())
        low = np.quantile((e[:, k] - e[:, 2])[pick].mean(axis=1), (1 - LEVEL) / 2)
        wins.append(gains[-1] >= MIN_GAIN and low > 0)
    return wins[0], all(wins), gains[0], len(e)


def main() -> None:
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    paths = get_paths(None)
    folder = sorted((paths.data_dir / "raw" / "sec").iterdir())[-1]
    lnk = log_capital(folder)
    with Repository.connect(paths.public_db_path, read_only=True) as r:
        dates = r.get_model_catalog()["release_date"].drop_nulls().to_list()
    t_real = np.sort([year(d) for d in dates if START <= d <= NOW])
    archive = [year(date.fromisoformat(f"{x[:4]}-{x[4:6]}-{x[6:8]}")) for x in sorted(
        p.name for p in (paths.data_dir / "raw" / "epoch_ai_archive").iterdir())]  # fmt: skip
    designs = {
        "1 arkisto": (archive, year(NOW)),
        "2 neljännekset": (list(np.arange(2024.5, year(NOW), 0.25)), year(NOW)),
        "3 etukäteen 2027": ([year(NOW)], year(NOW) + 1),
    }
    for y0 in range(2022, 2027):
        print(f"ln K kasvu {y0}: {float(lnk(y0 + 1, 0) - lnk(y0, 0)):.2f}")
    # Investointien osuus skaalataan niin, että kokonaiskehitys 2023–2026 on sama joka maailmassa
    print(f"\n{reps} toistoa. Osuus kokeista, joissa B voittaa: vs aika = aikasuoran; "
          "molemmat = myös tuoreen aikasuoran")  # fmt: skip
    print(f"{'asetelma':17}{'maailma':29}{'heilahtelu':>10}{'vs aika':>9}{'molemmat':>9}"
          f"{'parannus':>10}{'malleja':>9}{'rintama':>9}")  # fmt: skip
    t0, now = year(START), year(NOW)
    recent = t_real[t_real > now - 1]
    # (nimi, investointien osuus, viive, taite, hyppy)
    worlds = [("vain aika", 0, 1, None, 1)]
    worlds += [(f"kiihtyy muusta syystä {k}", 0, 1, k, 1) for k in KINKS]
    worlds += [(f"vauhti {j}x 2027 alkaen", 0, 1, None, j) for j in JUMPS]
    worlds += [("osuus 50 %", 0.5, 1, None, 1), ("osuus 100 %", 1, 1, None, 1),
               ("osuus 100 %, viive 6 kk", 1, 0.5, None, 1),
               ("osuus 100 %, viive 18 kk", 1, 1.5, None, 1)]  # fmt: skip
    for name, (origins, last) in designs.items():
        # Tulevat julkaisut: viimeisen vuoden päivät siirrettyinä
        t = np.r_[t_real, *(recent + k for k in range(1, round(last - now) + 1))]
        x = lnk(t)
        for world, s, lag, kink, jump in worlds:
            if jump > 1 and last <= now:
                continue
            gamma = RATE * (now - t0) / float(lnk(now, lag) - lnk(t0, lag))
            time_part = RATE * (t - t0)
            if kink:  # sama kokonaiskehitys 2023–2026 kuin muissa maailmoissa
                fast = (RATE * (now - t0) - SLOW * (kink - t0)) / (now - kink)
                time_part = SLOW * (t - t0) + (fast - SLOW) * np.maximum(t - kink, 0)
            time_part = time_part + (jump - 1) * RATE * np.maximum(t - now, 0)
            mean = (1 - s) * time_part + s * gamma * (lnk(t, lag) - lnk(t0, lag))
            for wander in WANDERS:
                rng = np.random.default_rng(Q_SEED)
                got = []
                for _ in range(reps):
                    step = rng.normal(0, 1, len(t)) * wander * np.sqrt(np.diff(t, prepend=t0))
                    theta = (mean + np.cumsum(step) - rng.exponential(GAP, len(t))
                             + rng.normal(0, MEASURE_SD, len(t)))  # fmt: skip
                    use = rng.random(len(t)) < STRONG
                    th = theta[use & (t <= now)]
                    nrec = (th > np.maximum.accumulate(np.r_[-np.inf, th[:-1]])).sum()
                    got.append((*trial(t[use], theta[use], x[use], origins, last, rng), nrec))
                a = np.array(got, float)
                print(f"{name:17}{world:29}{wander:>10}{a[:, 0].mean():>9.2f}"
                      f"{a[:, 1].mean():>9.2f}{np.nanmedian(a[:, 2]):>10.0%}"
                      f"{a[:, 3].mean():>9.1f}{a[:, 4].mean():>9.1f}")  # fmt: skip


if __name__ == "__main__":
    main()
