"""Hinta-auditointi: mitkä mallit ja kuukaudet vaikuttavat kustannusennusteeseen.

Oman hintakannan keräämisen apuväline. Kertoo kustannustasoittain, minkä mallien hinnat
päätyvät ennusteen sovitukseen (hintaennätykset ja sensuroidut pisteet), kuinka usein θ-
bootstrapin draweissa, mitkä mallit asettavat lattiat ja mikä on backtestin lattia. Lisäksi
vertailu: ennuste kaikilla hintalähteillä ja pelkällä omalla hintakannalla.

Diagnostiikka, ei kuulu menetelmäversioon: ei muuta ennustetta. Logiikka seuraa
cost_forecast-funktiota (sovituspisteet, lattiat); jos se muuttuu, päivitä myös tämä.
Tuloste nimeää lisensoimattomista lähteistä johdettuja halvimpia malleja, joten raportti on
vain paikallinen (.gitignore).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

import numpy as np
import polars as pl

from forecaster.db.repository import OWN_PRICE_SOURCES
from forecaster.models.forecaster import (
    FLOOR_TOLERANCE,
    ForecastConfig,
    _frontier_slope_point,
    _PriceGrid,
    _record_lows,
    add_months,
    capability_forecast,
    cost_forecast,
)


def fit_point_models(
    series: list[tuple[date, float, str]], knot_date: date
) -> list[tuple[date, float, str]]:
    """Sama pistejoukko kuin cost_forecastin fit_points: ennätykset, saranakuukausi, viimeinen."""
    pts = {m: (m, c, mid) for m, c, mid in _record_lows(series)}
    before_knot = [s for s in series if s[0] <= knot_date]
    for extra in ([before_knot[-1]] if before_knot else []) + ([series[-1]] if series else []):
        pts.setdefault(extra[0], extra)
    return sorted(pts.values())


@dataclass
class LevelAudit:
    label: str
    target: float
    point: dict[str, list[date]] = field(default_factory=dict)  # malli → sovituskuukaudet
    boot_share: dict[str, float] = field(default_factory=dict)  # malli → osuus drawista
    floors: dict[str, str] = field(default_factory=dict)  # malli → rooli


def audit_level(
    scores: pl.DataFrame,
    prices: pl.DataFrame,
    label: str,
    target: float,
    cfg: ForecastConfig,
    as_of: date,
    frontier_slope: float | None,
    holdout_months: int,
    n_draws: int = 200,
) -> LevelAudit:
    release = dict(scores.select("model_id", "release_date").iter_rows())
    priced = set(prices["model_id"]) & set(release)
    sc = scores.filter(pl.col("model_id").is_in(list(priced))).sort("release_date", "model_id")
    ids = sc["model_id"].to_list()
    theta = sc["theta"].to_numpy().astype(float)
    se = sc["theta_se"].to_numpy().astype(float)
    grid = _PriceGrid.build(prices, release, ids)
    knot_date = add_months(as_of, -cfg.piecewise_window_months)
    out = LevelAudit(label, target)

    for m, _, mid in fit_point_models(grid.cheapest(theta >= target), knot_date):
        out.point.setdefault(mid, []).append(m)

    rng = np.random.default_rng(cfg.seed)
    counts: dict[str, int] = {}
    for _ in range(n_draws):
        th = theta + rng.normal(0.0, 1.0, len(theta)) * se
        for mid in {p[2] for p in fit_point_models(grid.cheapest(th >= target), knot_date)}:
            counts[mid] = counts.get(mid, 0) + 1
    out.boot_share = {k: v / n_draws for k, v in counts.items()} if n_draws else {}

    for mid, role in floor_models(scores, prices, target, cfg, frontier_slope).items():
        out.floors.setdefault(mid, role)
    # backtest_cost: sama ennuste cutoffissa vain silloin saatavilla olleella datalla
    cutoff = add_months(as_of, -holdout_months)
    train_scores = scores.filter(pl.col("release_date") <= cutoff)
    train_prices = prices.filter(pl.col("at") <= cutoff)
    if train_prices.height:
        train_slope = None
        if cfg.level_floor:
            try:
                train_slope = capability_forecast(
                    train_scores,
                    replace(cfg, horizons_months=(holdout_months,), cost_targets={}),
                    cutoff,
                )["slope_per_year"]
            except ValueError:
                train_slope = None
        bt_cfg = replace(cfg, horizons_months=(holdout_months,))
        for mid, role in floor_models(
            train_scores, train_prices, target, bt_cfg, train_slope
        ).items():
            out.floors.setdefault(mid, "backtestin " + role)
    return out


def floor_models(
    scores: pl.DataFrame,
    prices: pl.DataFrame,
    target: float,
    cfg: ForecastConfig,
    frontier_slope: float | None,
) -> dict[str, str]:
    """Lattian asettavat mallit kuten cost_forecastissa: markkinan halvin viimeisenä
    kuukautena (kaikista hinnoitelluista malleista) ja horisonttikohtainen lähitason lattia
    (A26), jos level_floor on päällä ja lähimalli on selvästi tason nykyistä halvinta halvempi."""
    release = dict(scores.select("model_id", "release_date").iter_rows())
    priced = set(prices["model_id"]) & set(release)
    sc = scores.filter(pl.col("model_id").is_in(list(priced))).sort("release_date", "model_id")
    ids = sc["model_id"].to_list()
    theta = sc["theta"].to_numpy().astype(float)
    grid = _PriceGrid.build(prices, release, ids)
    last_month = prices["at"].max()
    last = prices.filter(pl.col("at") == last_month).drop_nulls("blended")
    out: dict[str, str] = {}
    if last.height:
        out[last.sort("blended", "model_id")["model_id"][0]] = "markkinan lattia"
    if not cfg.level_floor:
        return out
    slope = frontier_slope
    if slope is None:
        slope = _frontier_slope_point(scores, cfg.fit_start)
    current = grid.cheapest(theta >= target)
    if slope is None or slope <= 0 or not current:
        return out
    for h in cfg.horizons_months:
        delta = slope * h / 12
        near = [m for m, t in zip(ids, theta, strict=True) if target - delta <= t < target]
        lp = last.filter(pl.col("model_id").is_in(near)).sort("blended", "model_id")
        if lp.height and lp["blended"][0] < current[-1][1] / FLOOR_TOLERANCE:
            out.setdefault(lp["model_id"][0], f"lähitason lattia ({h} kk)")
    return out


def audit_table(
    levels: list[LevelAudit], sources: dict[str, list[str]], names: dict[str, str]
) -> pl.DataFrame:
    """Yksi rivi mallia kohden: rooli, kuukaudet, bootstrap-osuus ja nykyiset hintalähteet.
    priority 1 = pisteennuste tai lattia, 2 = bootstrap ≥ 5 %, 3 = muut bootstrapin mallit."""
    rows: dict[str, dict] = {}
    for lv in levels:
        for mid in set(lv.point) | set(lv.boot_share) | set(lv.floors):
            r = rows.setdefault(mid, {"model_id": mid, "levels": set(), "months": set(),
                                      "boot_share": 0.0, "roles": set()})  # fmt: skip
            if mid in lv.point:
                r["levels"].add(lv.label)
                r["months"].update(lv.point[mid])
                r["roles"].add("pisteennuste")
            r["boot_share"] = max(r["boot_share"], lv.boot_share.get(mid, 0.0))
            if mid in lv.floors:
                r["roles"].add(lv.floors[mid])
    out = []
    for r in rows.values():
        src = sources.get(r["model_id"], [])
        months = sorted(r["months"])
        prio = 1 if r["roles"] else (2 if r["boot_share"] >= 0.05 else 3)
        out.append({
            "priority": prio,
            "model_id": r["model_id"],
            "name": names.get(r["model_id"], r["model_id"]),
            "roles": ", ".join(sorted(r["roles"])),
            "levels": ", ".join(sorted(r["levels"])),
            "first_month": months[0] if months else None,
            "last_month": months[-1] if months else None,
            "boot_share": r["boot_share"],
            "sources": ", ".join(src),
            "has_own": any(s in src for s in OWN_PRICE_SOURCES),
        })  # fmt: skip
    schema = {"priority": pl.Int64, "model_id": pl.String, "name": pl.String,
              "roles": pl.String, "levels": pl.String, "first_month": pl.Date,
              "last_month": pl.Date, "boot_share": pl.Float64, "sources": pl.String,
              "has_own": pl.Boolean}  # fmt: skip
    return pl.DataFrame(out, schema=schema).sort(
        ["priority", "boot_share", "model_id"], descending=[False, True, False]
    )


def compare_sources(
    scores: pl.DataFrame,
    all_prices: pl.DataFrame,
    own_prices: pl.DataFrame,
    targets: dict[str, float],
    cfg: ForecastConfig,
    as_of: date,
    frontier_slope: float | None,
) -> list[dict]:
    """Ennuste kaikilla lähteillä vs. pelkällä omalla hintakannalla (vertailuajo).
    Osajoukon minimi on harhainen ylöspäin, kunnes kattavuus on riittävä."""
    out = []
    for label, level in targets.items():
        row: dict = {"label": label}
        for key, pr in (("all", all_prices), ("own", own_prices)):
            if pr.height == 0:
                row[key] = None
                continue
            fc = cost_forecast(scores, pr, level, cfg, as_of, frontier_slope)
            cur = fc["monthly_cheapest"][-1] if fc["monthly_cheapest"] else None
            row[key] = {
                "status": fc.get("status"),
                "current": cur["cost"] if cur else None,
                "current_model": cur["model_id"] if cur else None,
                "halving_months": fc.get("halving_months"),
                "horizons": {h["months"]: h["cost_p10_p50_p90"] for h in fc.get("horizons", [])},
            }
        out.append(row)
    return out


@dataclass
class AuditResult:
    as_of: date
    table: pl.DataFrame
    comparison: list[dict]
    n_own_models: int
    n_draws: int


def run_price_audit(repo, ff, as_of: date | None = None, n_draws: int = 200) -> AuditResult:
    """Sama aineisto kuin run_forecasts (θ-SE-raja, julkaistu ≤ as_of, cost_targets)."""
    from forecaster.models.forecast_run import forecast_config
    from forecaster.models.forecaster import month_starts

    as_of = as_of or date.today()
    irt_run = repo.latest_run_id("overall")
    if irt_run is None:
        raise ValueError("IRT-ajoa ei ole – aja ensin 'forecaster fit'")
    scores = repo.get_capability_with_dates(irt_run).filter(
        (pl.col("release_date") <= as_of) & (pl.col("theta_se") <= ff.max_theta_se)
    )
    cfg = forecast_config(ff)
    slope = capability_forecast(scores, cfg, as_of)["slope_per_year"]
    months = month_starts(ff.fit_start, as_of)
    prices = repo.get_price_at_dates(months)
    own = repo.get_price_at_dates(months, sources=OWN_PRICE_SOURCES)
    theta = dict(scores.select("model_id", "theta").iter_rows())
    targets = {t.label: theta[t.model_id] for t in ff.cost_targets if t.model_id in theta}
    levels = [audit_level(scores, prices, lb, lv, cfg, as_of, slope,
                          ff.backtest_holdout_months, n_draws)
              for lb, lv in targets.items()]  # fmt: skip
    table = audit_table(levels, repo.get_price_sources(), repo.get_model_names())
    cmp = compare_sources(scores, prices, own, targets, cfg, as_of, slope)
    return AuditResult(as_of, table, cmp, own["model_id"].n_unique(), n_draws)


def _cost(v) -> str:
    return "–" if v is None else f"{v:.3g}"


def write_audit_report(res: AuditResult, path) -> None:
    t = res.table
    lines = [
        "# Hinta-auditointi",
        "",
        f"Laskettu {res.as_of}. **Vain paikallinen:** nimeää halvimpia malleja "
        "lisensoimattomista hintalähteistä.",
        "",
        "Prioriteetti 1 = mallin hinta on pisteennusteen sovituspisteissä (hintaennätys tai "
        "sensuroitu piste) tai se asettaa lattian; 2 = sovituspisteissä vähintään 5 %:ssa "
        f"erillisen θ-otannan drawista ({res.n_draws} drawia; likiarvo ennusteen bootstrapille, "
        "joka arpoo myös pisteet uudelleen); 3 = muut otannan mallit. Kuukaudet: ensimmäinen "
        "ja viimeinen sovituskuukausi, eli jakso, jolta hinta tarvitaan. Lattiamalleilta "
        "tarvitaan viimeisen kuukauden ja backtestin rajakuukauden hinta.",
        "",
    ]
    for prio in (1, 2, 3):
        sub = t.filter(pl.col("priority") == prio)
        if sub.is_empty():
            continue
        own = int(sub["has_own"].sum())
        lines += [f"## Prioriteetti {prio}: {sub.height} mallia, omia hintoja {own}", "",
                  "| Malli | Rooli | Tasot | Kuukaudet | Bootstrap | Lähteet | Oma |",
                  "|---|---|---|---|---:|---|---|"]  # fmt: skip
        for r in sub.iter_rows(named=True):
            months = (f"{r['first_month']:%Y-%m} … {r['last_month']:%Y-%m}"
                      if r["first_month"] else "–")  # fmt: skip
            lines.append(
                f"| {r['name']} (`{r['model_id']}`) | {r['roles'] or '–'} | "
                f"{r['levels'] or '–'} | {months} | {r['boot_share']:.0%} | "
                f"{r['sources']} | {'✓' if r['has_own'] else ''} |"
            )
        lines.append("")
    lines += [
        "## Vertailu: kaikki lähteet vs. oma hintakanta",
        "",
        f"Omassa hintakannassa {res.n_own_models} mallia. Halvin nyt on omalla hintakannalla "
        "aina vähintään yhtä suuri (osajoukon minimi). T½:n ja P50:n eron suunta ei ole "
        "tiedossa, joten ero ei vielä kerro hintadatan virheestä.",
        "",
        "| Taso | Lähteet | Tila | Halvin nyt | Malli | T½ (kk) | P50 eri horisonteilla |",
        "|---|---|---|---:|---|---:|---|",
    ]
    for row in res.comparison:
        for key, name in (("all", "kaikki"), ("own", "oma")):
            r = row[key]
            if r is None:
                lines.append(f"| {row['label']} | {name} | ei hintoja | – | – | – | – |")
                continue
            hz = ", ".join(f"{h} kk {_cost(p[1])}" for h, p in r["horizons"].items())
            lines.append(
                f"| {row['label']} | {name} | {r['status']} | {_cost(r['current'])} | "
                f"{r['current_model'] or '–'} | {_cost(r['halving_months'])} | {hz or '–'} |"
            )
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
