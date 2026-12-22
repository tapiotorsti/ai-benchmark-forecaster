"""A41: pistekirja – kuinka hyvin ennusteet ovat toteutuneet.

Rivit (yksi per ennuste ja toteuma): model_id, date (ennustepäivä), p10, p50, p90, y (toteuma)
ja base (vertailukohta, joka tiedettiin ennustepäivänä). Tunnusluvut lasketaan samalla
funktiolla rintama- ja testitulosennusteille. Epävarmuus otetaan malleittain, koska saman
mallin tulokset riippuvat toisistaan. Ei muuta ennusteita eikä kuulu menetelmäversioihin.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import beta

TARGET = 0.8
MIN_MODELS_CI = 5  # tätä pienemmästä mallimäärästä ei lasketa epävarmuusväliä
MIN_MODELS_GAIN = 10  # eron väli on pelkkä bootstrap, joten se vaatii enemmän malleja
SCHEMA = {"model_id": pl.String, "benchmark_id": pl.String, "date": pl.Date,
          "resolved": pl.Date, "p10": pl.Float64, "p50": pl.Float64, "p90": pl.Float64,
          "y": pl.Float64, "base": pl.Float64, "base_prev": pl.Float64,
          "shift": pl.Float64,
          "method_version": pl.String}  # fmt: skip


def frame(rows: list[dict]) -> pl.DataFrame:
    """Rivit taulukoksi (puuttuva sarake = null) ja johdetut sarakkeet: inside, outside
    (etäisyys välin reunasta, 0 = välillä) ja error (toteuma − keskikohta)."""
    data = {
        k: [
            date.fromisoformat(r[k]) if t == pl.Date and isinstance(r.get(k), str) else r.get(k)
            for r in rows
        ]
        for k, t in SCHEMA.items()
    }
    return pl.DataFrame(data, schema=SCHEMA).with_columns(
        inside=pl.col("y").is_between("p10", "p90"),
        outside=pl.max_horizontal(pl.col("p10") - pl.col("y"), pl.col("y") - pl.col("p90"), 0.0),
        error=pl.col("y") - pl.col("p50"),
    )


def first_per(rows: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """Kunkin toteuman ensimmäinen ennuste (se, joka tehtiin aikaisimmin)."""
    return rows.sort("date", *keys).unique(keys, keep="first", maintain_order=True)


def shift_adjusted(rows: pl.DataFrame) -> pl.DataFrame:
    """Herkkyystarkastelu: toteumat palautettuna ennustehetken θ-asteikolle (siirtymä pois)."""
    return frame(
        rows.with_columns(y=pl.col("y") - pl.col("shift").fill_null(0.0))
        .select(list(SCHEMA))
        .to_dicts()
    )


def exact_interval(share: float, n: int, level: float = 0.9) -> tuple[float, float]:
    """Clopper–Pearson-väli osuudelle, kun riippumattomia havaintoja on n (osumien määrän ei
    tarvitse olla kokonaisluku). Ei kutistu pisteeksi, vaikka kaikki osuisivat."""
    k, a = share * n, (1 - level) / 2
    lo = 0.0 if k <= 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k >= n else float(beta.ppf(1 - a, k + 1, n - k))
    return lo, hi


def accuracy(
    rows: pl.DataFrame,
    *,
    group: str | None = None,
    base: str = "base",
    squared: bool = False,
    cross: str | None = None,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict | None:
    """Osuvuus ja virhe vertailukohtaan nähden; 90 %:n välit malleittain otetulla bootstrapilla.

    group: jokainen ryhmä (lähtöpäivä tai malli) painaa yhtä paljon, jotta usein arvioitu ei
    hallitse. squared: RMSE, muuten keskimääräinen itseisvirhe. cross: otanta myös tämän
    sarakkeen arvoista (testi, lähtöpäivä), koska niiden virheet voivat olla samansuuntaisia.
    Osuvuuden väli on vähintään Clopper–Pearson-väli mallien määrällä: pelkkä bootstrap
    kutistuisi pisteeksi, kun kaikki osuvat. Virhevertailussa ovat vain rivit, joilla on
    vertailukohta."""
    if rows.is_empty():
        return None

    def codes(column: str) -> np.ndarray:
        values = rows[column].cast(pl.String).to_numpy().astype(str)
        return np.unique(values, return_inverse=True)[1]

    m = codes("model_id")
    k = int(m.max()) + 1
    g = codes(group) if group else None
    has_base = rows[base].is_not_null().to_numpy()
    y = rows["y"].to_numpy()
    power = 2 if squared else 1
    err = np.abs(rows["error"].to_numpy()) ** power
    berr = np.where(has_base, np.abs(y - rows[base].fill_null(0.0).to_numpy()) ** power, 0.0)

    def balance(keep: np.ndarray) -> np.ndarray:
        """Rivin paino 1 / ryhmän rivien määrä. Otannan kertaluku säilyy, kun se kerrotaan
        tähän (ryhmäkeskiarvojen keskiarvo hukkaisi sen ja kaventaisi väliä)."""
        if g is None:
            return keep.astype(float)
        return np.where(keep, 1.0 / np.maximum(np.bincount(g, keep), 1)[g], 0.0)

    b_all, b_base = balance(np.ones(rows.height, bool)), balance(has_base)

    def mean(w: np.ndarray, x: np.ndarray) -> np.ndarray:
        w = w[w.sum(1) > 0]
        return (w @ x) / w.sum(1) if len(w) else np.array([np.nan])

    def stats(w: np.ndarray) -> dict[str, np.ndarray]:
        e, b = mean(w * b_base, err), mean(w * b_base, berr)
        if squared:
            e, b = np.sqrt(e), np.sqrt(b)
        return {"coverage": mean(w * b_all, rows["inside"].to_numpy().astype(float)),
                "error": e, "base_error": b, "gain": b - e}  # fmt: skip

    one = np.ones((1, rows.height))
    out = {"n": rows.height, "n_models": k, "coverage_ci": None, "gain_ci": None}
    out |= {key: float(v[0]) if np.isfinite(v[0]) else None for key, v in stats(one).items()}
    out["bias"] = float(mean(one * b_all, rows["error"].to_numpy())[0])
    if k < MIN_MODELS_CI:
        return out
    rng = np.random.default_rng([seed, 41])

    def draw(c: np.ndarray) -> np.ndarray:
        size = int(c.max()) + 1
        counts = [np.bincount(rng.integers(0, size, size), minlength=size) for _ in range(n_boot)]
        return np.array(counts, dtype=float)[:, c]

    w = draw(m)
    if cross:
        w = w * draw(codes(cross))
    boot = stats(w)
    lo, hi = np.quantile(boot["coverage"], [0.05, 0.95])
    e_lo, e_hi = exact_interval(out["coverage"], k)
    out["coverage_ci"] = [min(float(lo), e_lo), max(float(hi), e_hi)]
    if out["gain"] is not None and k >= MIN_MODELS_GAIN:
        out["gain_ci"] = [float(v) for v in np.quantile(boot["gain"], [0.05, 0.95])]
    return out


# --- Rintamaennusteet -----------------------------------------------------------------------


def frontier_rows(calibration: dict) -> pl.DataFrame:
    """Tallennetut ennusteet ja niiden jälkeen julkaistut ennätykset (prospective_calibration).
    Vertailukohta: rintama pysyy ennustepäivän tasolla."""
    return frame([
        {"model_id": p["model_id"], "date": p["forecast_date"], "resolved": p["date"],
         **dict(zip(("p10", "p50", "p90"), p["prediction_p10_p50_p90"], strict=True)),
         "y": p["theta"], "base": p["frontier_at_forecast"],
         "shift": p["error"] - p["error_shift_adjusted"],
         "method_version": p["method_version"]}
        for p in calibration.get("pairs", [])
    ])  # fmt: skip


def vintage_rows(result: dict) -> pl.DataFrame:
    """Ajankohtaan sidottu backtest (A35) samassa muodossa."""
    return frame([
        {"model_id": p["model_id"], "date": o["cutoff"], "resolved": p["date"],
         **dict(zip(("p10", "p50", "p90"), p["vintage"]["band"], strict=True)),
         "y": p["theta"], "base": o["vintage_frontier_theta"],
         "shift": o.get("level_shift")}
        for o in result.get("origins", []) if o.get("status") == "ok"
        for p in o.get("points", [])
    ])  # fmt: skip


# --- Testitulosennusteet --------------------------------------------------------------------


def resolve(entries: list[dict], first: dict[tuple[str, str], tuple[date, float]]) -> list[dict]:
    """Ennustekirjan testitulosennusteet, joiden tulos on julkaistu.

    Parin ennuste on ensimmäinen kirjattu, eikä myöhempiä käytetä. first: ensimmäinen
    datapaketti, jossa tulos oli, ja sen pistemäärä nykyisessä datassa (Epochin myöhempi
    korjaus muuttaa sitä). Tuloksen on oltava uudempi kuin paketti, josta ennuste tehtiin.
    Vertailukohta on kirjattu ennusteen mukana; jos se puuttuu
    (ensimmäinen tiedosto), se otetaan saman datapaketin toisesta tiedostosta."""
    entries = sorted(entries, key=lambda e: e["created_at_utc"])

    def day(e: dict) -> str:
        return e.get("data_date") or e["as_of"]

    bases: dict[str, dict] = {}
    for e in entries:
        if e.get("baselines"):
            bases.setdefault(day(e), e["baselines"])
    seen: set[tuple[str, str]] = set()
    out = []
    for e in entries:
        b = bases.get(day(e), {})
        for model, tests in e["forecasts"].items():
            for test, (p10, p50, p90) in tests.items():
                if (model, test) in seen:
                    continue
                seen.add((model, test))
                hit = first.get((model, test))
                if hit is None or hit[0] <= date.fromisoformat(day(e)):
                    continue
                mean = b.get("test_mean", {}).get(test)
                out.append({
                    "model_id": model, "benchmark_id": test, "date": e["as_of"],
                    "resolved": str(hit[0]), "p10": p10, "p50": p50, "p90": p90,
                    "y": round(hit[1], 4), "base": mean,
                    "base_prev": b.get("provider_previous", {}).get(model, {}).get(test, mean),
                    "method_version": e["method_version"],
                })  # fmt: skip
    return out


def ledger_results(folder: Path) -> list[dict] | None:
    """Ennustekirjan testitulosennusteet, tai None, jos kirjaa ei ole tällä koneella.
    Tiivisteet tarkistetaan, joten muutettu tiedosto keskeyttää laskennan."""
    from forecaster.ledger import verify

    files = sorted((folder / "results").glob("*.json"))
    if not files:
        return None
    verify(folder)
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]
