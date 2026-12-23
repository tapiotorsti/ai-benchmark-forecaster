"""A42: viikkokatsaus "Mikä muuttui tällä viikolla" – luvut kahden viikkoajon välillä.

Katsaus vertaa ISO-viikon ensimmäisen ennustepäivän ajoa edellisen ennusteviikon vastaavaan.
Se tallennetaan kantaan kerran, eikä sitä muuteta jälkikäteen (paitsi saman päivän uusinta-ajo).
Tekstit kootaan luvuista (dashboard/weekly_text.py). Ei muuta ennusteita.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import polars as pl

from forecaster.config import Paths, load_epoch_benchmarks, load_forecast
from forecaster.db.repository import Repository
from forecaster.models.comparison import cautious_theta_se
from forecaster.models.forecast_run import forecast_config
from forecaster.models.forecaster import (
    METHOD_VERSION,
    ForecastConfig,
    add_months,
    capability_forecast,
    prospective_calibration,
)

FIRST_METHOD = "0"  # tätä ei verrata: menetelmä muuttui versioimattomien ennusteiden välillä
HORIZON_MONTHS = 12
MIN_MOVE = 0.2  # tätä pienempiä θ-muutoksia ei nosteta esiin (esitystapa)
MAX_MOVERS = 5
# Yhden ajon mediaanissa on simulointikohinaa (hajonta noin 0.015 θ), joten osat lasketaan
# usean siemenen keskiarvona.
N_SEEDS = 10


def _day(x) -> date:
    return date.fromisoformat(str(x)[:10])


def week_ends(history: list[dict]) -> list[dict]:
    """Kunkin ISO-viikon ensimmäinen ennustepäivä; saman päivän ajoista viimeisin.

    history: Repository.get_capability_forecast_history() (vanhimmasta uusimpaan)."""
    weeks: dict[tuple[int, int], dict] = {}
    for h in history:
        if str(h["result"].get("method_version", FIRST_METHOD)) == FIRST_METHOD:
            continue
        day = _day(h["result"]["as_of"])
        if (_day(h["created_at"]) - day).days > 1:
            continue  # takautuva ajo ei ole viikkoajo
        key = day.isocalendar()[:2]
        if key not in weeks or _day(weeks[key]["result"]["as_of"]) >= day:
            weeks[key] = h
    return [weeks[k] for k in sorted(weeks)]


def forecast_change(
    old: pl.DataFrame,
    new: pl.DataFrame,
    day0: date,
    day1: date,
    cfg: ForecastConfig,
    known: set[str] | None = None,
) -> dict:
    """Ennusteen mediaanin muutos samalle kohdepäivälle (day1 + 12 kk) ja sen osat.

    Osat lasketaan peräkkäin ja niiden summa on koko muutos: vanhojen mallien θ:n
    muuttuminen (myös SE-rajan ylittäneet ja poistuneet mallit), ajan kuluminen ja
    uudet mallit. Jako riippuu järjestyksestä.
    old, new: ennusteen syöte (model_id, release_date, theta, theta_se).
    known: aiemmin mukana olleet mallit, myös ennusteen syötteestä karsitut (oletus: old)."""
    target = add_months(day1, HORIZON_MONTHS)

    def p50(scores: pl.DataFrame, as_of: date) -> float:
        runs = (
            capability_forecast(scores, replace(cfg, seed=cfg.seed + i), as_of, eval_dates=[target])
            for i in range(N_SEEDS)
        )
        return sum(r["eval"][0]["prediction_p10_p50_p90"][1] for r in runs) / N_SEEDS

    ids = set(old["model_id"]) if known is None else known
    earlier = new.filter(pl.col("model_id").is_in(list(ids)))
    a, b = p50(old, day0), p50(earlier, day0)
    c, d = p50(earlier, day1), p50(new, day1)
    return {"target": target, "p50_before": a, "p50_after": d,
            "from_reestimation": b - a, "from_time": c - b, "from_new_models": d - c}  # fmt: skip


def new_results(paths: Paths, repo: Repository, day0: date, day1: date) -> dict | None:
    """Epochin paketteihin päivien välillä ilmestyneet tulokset. None, jos paketteja ei ole."""
    from forecaster.ingest import epoch_ai
    from forecaster.ingest.epoch_archive import presence

    root = paths.raw_dir / epoch_ai.SOURCE
    packages = sorted(d for d in root.iterdir() if (d / "benchmark_data.zip").is_file()) \
        if root.is_dir() else []  # fmt: skip

    def package(day: date):
        return next((d for d in reversed(packages) if d.name <= str(day)), None)

    first, last = package(day0), package(day1)
    if first is None or last is None:
        return None
    meta = pl.read_csv(packages[-1] / "extracted" / "benchmark_metadata.csv",
                       infer_schema_length=0)  # fmt: skip
    _, specs, _, _ = epoch_ai.build_benchmarks(meta, load_epoch_benchmarks(paths))
    before = presence(first / "benchmark_data.zip", specs)
    added = presence(last / "benchmark_data.zip", specs) - before
    keys = repo.get_evaluation_keys().filter(pl.col("source_name") == epoch_ai.SOURCE)
    rows = keys.filter(
        pl.struct("benchmark_id", "model_version").map_elements(
            lambda r: (r["benchmark_id"], r["model_version"]) in added, return_dtype=pl.Boolean
        )
    )
    tests = rows.group_by("benchmark_id").len().sort("len", "benchmark_id",
                                                     descending=[True, False])  # fmt: skip
    old_tests = {b for b, _ in before}
    names = repo.get_benchmark_names()
    return {
        "n": rows.height,
        "n_models": rows["model_id"].n_unique(),
        "tests": [
            {"benchmark_id": b, "name": names.get(b, b), "n": n} for b, n in tests.iter_rows()
        ],
        "new_tests": sorted(set(rows["benchmark_id"]) - old_tests),
        "by_model": dict(rows.group_by("model_id").len().sort("model_id").iter_rows()),
    }


def _score(model_id: str, scores: pl.DataFrame) -> dict | None:
    row = scores.filter(pl.col("model_id") == model_id)
    return {"theta": row["theta"][0], "se": row["shown_se"][0]} if row.height else None


def _with_shown_se(repo: Repository, run_id: str, scores: pl.DataFrame) -> tuple:
    """(scores + shown_se, onko se varovainen arvio). Kovarianssi on vain uusimmalla ajolla, joten
    vanhemmasta ajosta kootussa katsauksessa näytetään ennusteen keskivirhe."""
    hc3 = scores["theta_se"].to_numpy()
    info = repo.get_run_info(run_id)
    cov = repo.get_theta_covariance(run_id) if info and info["converged"] else None
    se = cautious_theta_se(scores["model_id"].to_list(), hc3, cov)
    return scores.with_columns(shown_se=pl.Series(hc3 if se is None else se)), se is not None


def _leader(result: dict, scores: pl.DataFrame) -> dict:
    mid = result["frontier_models"][-1]
    return {"model_id": mid, "theta": result["current_frontier_theta"],
            "se": (_score(mid, scores) or {}).get("se")}  # fmt: skip


def build_review(
    repo: Repository, paths: Paths, history: list[dict], first: dict, last: dict, today: date
) -> dict:
    """Katsauksen luvut. first, last: viikkojen ennusteajot (week_ends)."""
    ff = load_forecast(paths)
    r0, r1 = first["result"], last["result"]
    day0, day1 = _day(r0["as_of"]), _day(r1["as_of"])

    def scores(row: dict, day: date) -> tuple[pl.DataFrame, bool]:
        run_id = row["irt_run_id"]
        s, is_cautious = _with_shown_se(repo, run_id, repo.get_capability_with_dates(run_id))
        return s.filter(pl.col("release_date") <= day), is_cautious

    (all0, _), (all1, cautious) = scores(first, day0), scores(last, day1)
    s0, s1 = (s.filter(pl.col("theta_se") <= ff.max_theta_se) for s in (all0, all1))
    known = set(all0["model_id"])
    results = new_results(paths, repo, day0, day1)
    counts = (results or {}).get("by_model", {})
    names = repo.get_model_labels()

    def name(model_id: str) -> str:  # nimi talteen: Epoch voi nimetä mallin myöhemmin uudelleen
        return names.get(model_id, (model_id, ""))[0]

    ranked = s1.sort("theta", descending=True).with_row_index("rank", offset=1)
    rank = dict(ranked.select("model_id", "rank").iter_rows())
    added = all1.filter(~pl.col("model_id").is_in(list(known))).sort("theta", descending=True)
    moves = (
        s0.join(s1, on="model_id", suffix="_new")
        .with_columns(change=pl.col("theta_new") - pl.col("theta"))
        .filter(pl.col("change").abs() >= MIN_MOVE)
        .sort(pl.col("change").abs(), "model_id", descending=[True, False])
    )

    # Uudet ennätysmallit, joita saman menetelmäversion ennusteet ehtivät arvioida (A30)
    pairs: dict[str, list[bool]] = {}
    for p in prospective_calibration(history, s1, day1)["pairs"]:
        if p["model_id"] not in known and p["method_version"] == r1.get("method_version"):
            pairs.setdefault(p["model_id"], []).append(bool(p["inside"]))
    res = repo.get_latest_result_forecasts()
    # Vanha ajo (vaihe epäonnistui tai ohitettiin) ei kerro, mitä tällä viikolla ratkesi
    checked = (
        res is not None
        and res["result"].get("resolved") is not None  # None: ennustekirja ei ollut saatavilla
        and _day(res["created_at"]) >= day1
    )
    resolved = [
        r for r in ((res or {}).get("result", {}).get("resolved") or [])
        if day0 < _day(r["resolved"]) <= day1
    ]  # fmt: skip

    return {
        "start": day0,
        "end": day1,
        "compiled": today,
        "retrospective": day1 != today,
        # Viikkojen ennusteiden versiot ja versio, jolla muutos laskettiin
        "method_versions": [r0["method_version"], r1["method_version"], METHOD_VERSION],
        "irt_runs": [first["irt_run_id"], last["irt_run_id"]],
        "cautious_se": cautious,  # puuttuu ennen 2026-12-23 koodatuista katsauksista
        "n_models": [all0.height, all1.height],
        "leader_before": _leader(r0, all0) | {"name": name(r0["frontier_models"][-1])},
        "leader_after": _leader(r1, all1) | {"name": name(r1["frontier_models"][-1])},
        "previous_leader_now": _score(r0["frontier_models"][-1], all1),
        "leader_was_known": r1["frontier_models"][-1] in known,
        "forecast": forecast_change(s0, s1, day0, day1, forecast_config(ff), known),
        "new_models": [
            {"model_id": m, "name": name(m), "provider": names.get(m, ("", ""))[1],
             "release_date": d, "theta": t, "se": se, "rank": rank.get(m),
             "record": m in r1["frontier_models"]}
            for m, d, t, se in added.select("model_id", "release_date", "theta", "shown_se")
            .iter_rows()
        ],
        "results": None if results is None else {k: v for k, v in results.items()
                                                 if k != "by_model"},
        "moves": [
            {"model_id": m, "name": name(m), "before": a, "after": b, "se": se,
             "n_new_results": counts.get(m, 0)}
            for m, a, b, se in moves.head(MAX_MOVERS)
            .select("model_id", "theta", "theta_new", "shown_se_new").iter_rows()
        ],
        "n_moves": moves.height,
        "record_forecasts": [
            {"model_id": m, "name": name(m), "hits": sum(v), "n": len(v)}
            for m, v in sorted(pairs.items())
        ],
        "resolved_tests": {
            "n": len(resolved),
            "hits": sum(r["p10"] <= r["y"] <= r["p90"] for r in resolved),
        } if checked else None,
    }  # fmt: skip


def run_weekly(paths: Paths, today: date, *, wait_seconds: float = 0.0) -> list[str]:
    """Tallentaa puuttuvat katsaukset. Palauttaa tallennettujen päättymispäivät."""
    with Repository.connect(paths.db_path, read_only=True, wait_seconds=wait_seconds) as repo:
        history = repo.get_capability_forecast_history()
        done = {r["end"] for r in repo.get_weekly_reviews()}
        weeks = week_ends(history)
        made = []
        for first, last in zip(weeks, weeks[1:], strict=False):
            end = _day(last["result"]["as_of"])
            if str(end) in done and end != today:
                continue
            made.append(
                (last["irt_run_id"], build_review(repo, paths, history, first, last, today))
            )
    if made:
        with Repository.connect(paths.db_path, wait_seconds=wait_seconds) as repo:
            for irt_run, review in made:
                repo.save_weekly_review(irt_run, review)
    return [str(r["end"]) for _, r in made]
