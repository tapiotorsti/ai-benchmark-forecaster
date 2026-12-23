"""Menetelmäversio 2: miten θ-keskivirheen muutos vaikuttaa ennusteeseen (synteettinen).

Ajo:  .venv\\Scripts\\python.exe scripts\\validate_se_forecast.py {alkup|kalibroitu|riippuva}
          <toistoja> <prosesseja> <virhe/SE versiossa 1> <virhe/SE versiossa 2> [ensimmäinen siemen]

Kaksi viimeistä suhdetta mitataan skriptillä validate_theta_se.py. Tosi θ on nousevan
suoran alapuolella, ja havaittu θ̂ = θ + N(0, σ²), jossa σ vaihtelee malleittain
(lognormaali). Versio 1 saa keskivirheen σ/r1 ja versio 2 σ/r2; θ̂ on
sama. Mitataan 12 kk eteenpäin 80 %:n välin kattavuus ja P50:n siirtymä version 1 ennusteesta.
Hyväksymisraja on kirjattu TOTEUTUSSUUNNITELMA.md:n menetelmäversiotaulukkoon ennen ajoa.

Asetelma "alkup" ajettiin ensin (2026-12-23), ja P50:n siirtymä −0.14 ylitti rajan 0.05.
Sen kohina ja mallien tiheys rintaman lähellä olivat suurempia kuin oikeassa datassa. Asetelma
"kalibroitu" lisättiin vasta sen jälkeen: kulmakerroin, etäisyys rintamasta, mallien määrä ja
SE-jakauma vastaavat version 1 ajoa 2026-12-21 (ei version 2 tuloksia). Rajat ovat samat.

Asetelma "riippuva" lisättiin katselmoinnin jälkeen: kuten "kalibroitu", mutta σ on sitä pienempi,
mitä suurempi θ on (log-korrelaatio −0.77 kuten datassa), ja version 2 SE:n suhde versioon 1
vaihtelee malleittain (log-sd 0.29). Lisäksi arviojoukko (tulevat mallit) suodatetaan nyt
molemmille versioille version 1 SE:llä; aiemmin versio 2 karsi arviosta omat kohinaiset mallinsa.
"""

import os

os.environ.setdefault("POLARS_MAX_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta

import numpy as np
import polars as pl

from forecaster.models.forecaster import (
    ForecastConfig,
    add_months,
    capability_forecast,
    frontier_mask,
)

START = date(2023, 1, 1)
AS_OF = date(2026, 11, 1)
CUT = add_months(AS_OF, -12)
SE_LOG_SD, MAX_SE = 0.6, 1.0
# mallien määrä, kulmakerroin θ/v, |N(0, s)|-etäisyyden s, σ:n mediaani
DESIGNS = {
    "alkup": (160, 1.2, 0.8, 0.25),
    "kalibroitu": (340, 1.8, 1.6, 0.20),
    "riippuva": (340, 1.8, 1.6, 0.20),
}
SE_THETA_CORR, RATIO_LOG_SD = -0.77, 0.29  # vain asetelma "riippuva"


def make(seed: int, design: str, ratios: tuple[float, float]) -> pl.DataFrame:
    """Sarakkeet se1 ja se2 = versioiden ilmoittamat keskivirheet samalle θ̂:lle."""
    n, slope, gap, se_median = DESIGNS[design]
    rng = np.random.default_rng(seed)
    days = rng.uniform(0, (AS_OF - START).days, n).astype(int)
    true = 0.5 + slope * days / 365.25 + rng.normal(0, 0.25, n) - abs(rng.normal(0, gap, n))
    z, ratio_noise = rng.normal(0, 1, n), np.zeros(n)
    if design == "riippuva":
        std = (true - true.mean()) / true.std()
        z = SE_THETA_CORR * std + np.sqrt(1 - SE_THETA_CORR**2) * z
        ratio_noise = rng.normal(0, RATIO_LOG_SD, n)
    sigma = se_median * np.exp(SE_LOG_SD * z)
    return pl.DataFrame(
        {
            "model_id": [f"m{k:03d}" for k in range(n)],
            "release_date": [START + timedelta(days=int(d)) for d in days],
            "theta": true + rng.normal(0, 1, n) * sigma,
            "true": true,
            "se1": sigma / ratios[0],
            "se2": sigma / ratios[1] * np.exp(ratio_noise),
        }
    )


def job(args: tuple[int, str, tuple[float, float]]) -> list[dict] | None:
    seed, design, ratios = args
    out = []
    data = make(seed, design, ratios)
    target = data.filter(pl.col("se1") <= MAX_SE)  # sama arviojoukko kummallekin versiolle
    for col in ("se1", "se2"):
        df = data.with_columns(theta_se=pl.col(col)).filter(pl.col(col) <= MAX_SE)  # A18
        rel = target["release_date"].to_numpy().astype("datetime64[D]")
        future = (pl.col("release_date") > CUT) & (pl.col("release_date") <= AS_OF)
        rec = {c: target.filter(pl.Series(frontier_mask(rel, target[c].to_numpy())) & future)
               for c in ("theta", "true")}  # fmt: skip
        dates = sorted({d for f in rec.values() for d in f["release_date"].to_list()})
        cfg = ForecastConfig(horizons_months=(12,), n_boot=400, seed=seed, small_sample="auto",
                             fit_windows_months=(18, 24, 36))  # fmt: skip
        train = df.filter(pl.col("release_date") <= CUT)
        try:
            fc = capability_forecast(train, cfg, CUT, eval_dates=dates)
        except ValueError:
            return None
        band = {d: e["prediction_p10_p50_p90"] for d, e in zip(dates, fc["eval"], strict=True)}
        lo, mid, hi = fc["horizons"][0]["prediction_p10_p50_p90"]
        res = {"p50": mid, "width": hi - lo, "n": train.height}
        for c, f in rec.items():
            inside = [band[d][0] <= v <= band[d][2]
                      for d, v in f.select("release_date", c).iter_rows()]  # fmt: skip
            res[c] = float(np.mean(inside)) if inside else np.nan
            err = [v - band[d][1] for d, v in f.select("release_date", c).iter_rows()]
            res[f"err_{c}"] = float(np.mean(err)) if err else np.nan
            res[f"abs_{c}"] = float(np.mean(np.abs(err))) if err else np.nan
        out.append(res)
    return out


def main() -> None:
    design, reps, procs = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    ratios = (float(sys.argv[4]), float(sys.argv[5]))
    first = int(sys.argv[6]) if len(sys.argv) > 6 else 0
    with ProcessPoolExecutor(procs) as ex:
        jobs = ((s, design, ratios) for s in range(first, first + reps))
        out = [x for x in ex.map(job, jobs, chunksize=4) if x is not None]

    def ms(x: list[float]) -> str:
        v = np.array(x)[np.isfinite(x)]
        return f"{v.mean():+.3f} ± {v.std(ddof=1) / np.sqrt(len(v)):.3f}"

    print(
        f"{design}: {len(out)}/{reps} toistoa, virhe/SE: versio 1 {ratios[0]}, versio 2 {ratios[1]}"
    )
    names = {
        "theta": "kattavuus, havaitut ennätykset",
        "true": "kattavuus, todet ennätykset",
        "err_theta": "tulos − P50, havaitut",
        "abs_theta": "|tulos − P50|, havaitut",
        "err_true": "tosi θ − P50, todet",
        "abs_true": "|tosi θ − P50|, todet",
        "width": "välin leveys 12 kk",
        "p50": "P50 12 kk",
        "n": "malleja sovituksessa",
    }
    for key, label in names.items():
        v1, v2 = ([x[i][key] for x in out] for i in (0, 1))
        diff = [b - a for a, b in zip(v1, v2, strict=True)]
        print(f"{label:<34} v1 {ms(v1)}   v2 {ms(v2)}   erotus {ms(diff)}")


if __name__ == "__main__":
    main()
