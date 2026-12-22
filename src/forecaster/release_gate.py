"""Laatuportti ennen julkaisua (A39): uutta kantaa verrataan viimeksi julkaistuun.

Kaksi tasoa (päätökset 2026-12-22):
- **block**: selvästi rikkinäinen ajo. Julkista versiota ei päivitetä, ennen kuin syy on
  tarkistettu (`scripts/publish_public.py --push --accept-changes`).
- **warn**: suuri mutta mahdollisesti aito muutos. Julkaistaan, ja hälytys kertoo, mitä
  aineistossa muuttui samaan aikaan.

Rajat kirjattiin ennen käyttöönottoa ajojen 2026-11-14 – 2026-12-22 vaihtelusta (suurin muutos
päivien viimeisten ajojen välillä ilman menetelmämuutoksia): θ:n mediaanisiirtymä 0.008,
havaintojen väheneminen 0.3 %, kehitysvauhti 0.11 θ/v, 12 kk:n P50 0.28 θ. Portti ei muuta
ennustetta, joten se ei kuulu menetelmäversioon (A34). Älä kasvata rajaa siksi, että se laukesi:
tarkista ensin syy.
"""

from __future__ import annotations

import math
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median
from typing import Literal

from forecaster.config import Paths, load_anchors
from forecaster.db.repository import Repository

BLOCK_MEDIAN_SHIFT = 0.10  # θ, molemmissa ajoissa olevat mallit
BLOCK_LOSS_SHARE = 0.05  # kadonneet mallit tai havainnot
BLOCK_SLOPE_CHANGE = 0.5  # θ/v
BLOCK_P50_CHANGE = 1.0  # θ, 12 kk:n ennuste
BLOCK_ECI_SPEARMAN = 0.9  # sama tavoite kuin diagnostiikassa (A10)
ANCHOR_TOLERANCE = 0.01
WARN_MODEL_SHIFT = 0.3  # θ, yksittäinen malli
WARN_SHARE_CHANGE = 0.10  # ajankohtaan sidotun backtestin osuvuus
WARN_SLOPE_CHANGE = 0.10
WARN_P50_CHANGE = 0.2
WARN_FEW_RESULTS = 5  # kärkimalli, jolla on enintään näin monta testitulosta
TOP_N = 10
MAX_THETA_SE = 1.0  # epävarmat mallit eivät ole ennusteissa (A18), joten niiden heilunta ohitetaan
P50_HORIZON = 12
PUBLISHED_REF = "origin/public-data:public/benchmark.duckdb"
# Rikkinäinen tila: ei voi olla aito muutos, joten --accept-changes ei ohita näitä
NEVER_ACCEPT = frozenset(
    {"gate_theta_invalid", "gate_anchor", "gate_forecast_invalid", "gate_forecast_stale"}
)
EXIT_BROKEN = 1  # myös portin oma virhe
EXIT_ACCEPTABLE = 3  # vain estoja, jotka käyttäjä voi hyväksyä tarkistettuaan ne


@dataclass(frozen=True)
class Finding:
    level: Literal["block", "warn"]
    code: str
    message: str


@dataclass(frozen=True)
class Snapshot:
    """Kannan tila portin kannalta. theta: malli → (θ, SE); n_results: malli → testien määrä."""

    run_id: str
    n_observations: int
    theta: dict[str, tuple[float, float]]
    n_results: dict[str, int]
    benchmarks: frozenset[str]
    forecast_run: str | None = None
    forecast: dict = field(default_factory=dict)
    vintage: dict | None = None  # vain, jos se on laskettu samasta IRT-ajosta


def take_snapshot(repo: Repository) -> Snapshot:
    run = repo.latest_run_id("overall")
    if run is None:
        raise ValueError("Kannassa ei ole IRT-ajoa")
    info = repo.get_run_info(run) or {}
    models = repo.get_models_overview(run)
    history = repo.get_capability_forecast_history()
    latest = history[-1] if history else None
    vb = repo.get_latest_vintage_backtest()
    return Snapshot(
        run_id=run,
        n_observations=info.get("n_observations") or 0,
        theta={m: (t, s if s is not None else 0.0)
               for m, t, s in models.select("model_id", "theta", "theta_se").iter_rows()},
        n_results=dict(models.select("model_id", "n_benchmarks").iter_rows()),
        benchmarks=frozenset(repo.get_benchmark_params(run)["benchmark_id"]),
        forecast_run=latest["irt_run_id"] if latest else None,
        forecast=latest["result"] if latest else {},
        vintage=vb["result"] if vb and vb["irt_run_id"] == run else None,
    )  # fmt: skip


def _names(items, limit: int = 5) -> str:
    items = list(items)
    more = f" … ja {len(items) - limit} muuta" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


def _p50(forecast: dict, months: int = P50_HORIZON) -> float | None:
    for h in forecast.get("horizons", []):
        if h["months"] == months:
            return h["prediction_p10_p50_p90"][1]
    return None


def _finite(x) -> bool:
    return isinstance(x, int | float) and math.isfinite(x)


def data_changes(old: Snapshot, new: Snapshot) -> str:
    """Mitä aineistossa muuttui: kertoo mahdollisen syyn, ei todista sitä."""
    parts = []
    added = sorted(set(new.theta) - set(old.theta), key=lambda m: -new.theta[m][0])
    if added:
        parts.append(f"{len(added)} uutta mallia ({_names(added)})")
    tests = sorted(new.benchmarks - old.benchmarks)
    if tests:
        parts.append(f"{len(tests)} uutta testiä ({_names(tests)})")
    parts.append(f"havaintoja {new.n_observations - old.n_observations:+d}")
    return "Samalla aineistossa: " + ", ".join(parts) + "."


def _coverage_points(vintage: dict) -> dict[tuple[str, str], bool]:
    """(lähtöpäivä, malli) → osuiko toteuma ennustevälille."""
    return {(str(o["cutoff"]), p["model_id"]): bool(p["vintage"]["inside"])
            for o in vintage.get("origins", []) for p in o.get("points", [])
            if p.get("vintage")}  # fmt: skip


def _share(points: dict[tuple[str, str], bool]) -> float | None:
    """Osuvuus lähtöpäivien keskiarvona (sama määritelmä kuin backtestin mean_origin_share)."""
    by_origin: dict[str, list[bool]] = {}
    for (cutoff, _), inside in points.items():
        by_origin.setdefault(cutoff, []).append(inside)
    return mean(sum(v) / len(v) for v in by_origin.values()) if by_origin else None


def _coverage_causes(old: dict[tuple[str, str], bool], new: dict[tuple[str, str], bool]) -> str:
    """Arvioitujen pisteiden (lähtöpäivä, malli) erot, joista osuvuuden muutos koostuu: uudet ja
    poistuneet pisteet sekä pisteet, joiden tulos vaihtui."""
    parts = []
    before, now = {m for _, m in old}, {m for _, m in new}
    if fresh := sorted(now - before):
        rest = _share({k: v for k, v in new.items() if k[1] not in fresh})
        without = f" (ilman niitä osuvuus {rest:.2f})" if rest is not None else ""
        parts.append(f"uusia arvioituja malleja {_names(fresh)}{without}")
    if gone := sorted(before - now):
        parts.append(f"ei enää arvioitavana {_names(gone)}")
    both = before & now
    for label, keys in (("uusia pisteitä", new.keys() - old.keys()),
                        ("poistuneita pisteitä", old.keys() - new.keys())):  # fmt: skip
        points = sorted(f"{m} {cutoff}" for cutoff, m in keys if m in both)
        if points:
            parts.append(f"{label} {_names(points)}")
    if flipped := sorted({k[1] for k in old.keys() & new.keys() if old[k] != new[k]}):
        parts.append(f"osuma vaihtui malleilla {_names(flipped)}")
    return " Muuttuneet pisteet: " + "; ".join(parts) + "." if parts else ""


def check_state(
    new: Snapshot, anchors: dict[str, float], eci_spearman: float | None
) -> list[Finding]:
    """Tarkistukset, jotka eivät tarvitse vertailukohtaa."""
    out: list[Finding] = []

    def block(code: str, msg: str) -> None:
        out.append(Finding("block", code, msg))

    if not all(_finite(t) for t, _ in new.theta.values()):
        block("gate_theta_invalid", "IRT-ajossa on mallien θ-arvoja, jotka eivät ole lukuja.")
    off = [m for m, v in anchors.items()
           if m not in new.theta or not abs(new.theta[m][0] - v) <= ANCHOR_TOLERANCE]  # fmt: skip
    if off:
        block("gate_anchor", f"Ankkurimalli puuttuu tai on siirtynyt: {_names(off)}.")
    if eci_spearman is None:
        out.append(Finding("warn", "gate_eci_missing", "ECI-vertailua ei voitu laskea."))
    elif not eci_spearman > BLOCK_ECI_SPEARMAN:
        block("gate_eci", f"Järjestys poikkeaa Epochin ECI:stä: Spearman {eci_spearman:.3f} "
                          f"(raja {BLOCK_ECI_SPEARMAN}).")  # fmt: skip
    bands = [h.get("prediction_p10_p50_p90") or [] for h in new.forecast.get("horizons", [])]
    ok = bool(bands) and _finite(new.forecast.get("slope_per_year")) and all(
        len(b) == 3 and all(map(_finite, b)) and b[0] <= b[1] <= b[2] for b in bands
    )  # fmt: skip
    if not ok:
        block("gate_forecast_invalid", "Kyvykkyysennuste puuttuu tai on virheellinen.")
    elif new.forecast_run != new.run_id:
        block("gate_forecast_stale", "Kyvykkyysennuste on laskettu eri IRT-ajosta kuin θ-arvot.")
    return out


def compare(old: Snapshot, new: Snapshot) -> list[Finding]:
    """Muutokset viimeksi julkaistuun nähden. Virheelliset arvot käsittelee check_state."""
    out: list[Finding] = []
    changes = data_changes(old, new)

    def add(level: Literal["block", "warn"], code: str, msg: str) -> None:
        out.append(Finding(level, code, f"{msg} {changes}"))

    common = [m for m in new.theta if m in old.theta and _finite(new.theta[m][0])]
    lost = sorted(set(old.theta) - set(new.theta))
    if old.theta and len(lost) / len(old.theta) > BLOCK_LOSS_SHARE:
        add("block", "gate_models_lost",
            f"{len(lost)}/{len(old.theta)} mallia katosi: {_names(lost)}.")  # fmt: skip
    if new.n_observations < old.n_observations * (1 - BLOCK_LOSS_SHARE):
        add("block", "gate_observations_lost",
            f"Havaintojen määrä laski: {old.n_observations} → {new.n_observations}.")  # fmt: skip
    if common:
        med = median(abs(new.theta[m][0] - old.theta[m][0]) for m in common)
        if med > BLOCK_MEDIAN_SHIFT:
            add("block", "gate_scale_shift",
                f"θ-asteikko siirtyi: mallien mediaanimuutos {med:.2f} θ.")  # fmt: skip

    # Kärki
    top_old = sorted(old.theta, key=lambda m: -old.theta[m][0])[:TOP_N]
    top_new = sorted((m for m in new.theta if _finite(new.theta[m][0])),
                     key=lambda m: -new.theta[m][0])[:TOP_N]  # fmt: skip
    if top_old and top_new and top_old[0] != top_new[0]:
        a, b = top_old[0], top_new[0]
        add("warn", "gate_new_leader",
            f"Kärkimalli vaihtui: {a} ({old.theta[a][0]:.2f}) → {b} ({new.theta[b][0]:.2f}, "
            f"{new.n_results.get(b, 0)} testiä).")  # fmt: skip
    thin = [m for m in top_new
            if new.n_results.get(m, 0) <= WARN_FEW_RESULTS and m not in top_old]  # fmt: skip
    if thin:
        listed = _names(f"{m} ({new.n_results.get(m, 0)} testiä, SE {new.theta[m][1]:.2f})"
                        for m in thin)  # fmt: skip
        add("warn", "gate_thin_top_model",
            f"Kärkikymmenikköön nousi malli vähin tuloksin: {listed}. "
            "Sijoitus voi vielä muuttua paljon.")  # fmt: skip
    moved = {m: new.theta[m][0] - old.theta[m][0] for m in common
             if max(old.theta[m][1], new.theta[m][1]) <= MAX_THETA_SE}  # fmt: skip
    moved = {m: d for m, d in moved.items() if abs(d) > WARN_MODEL_SHIFT}
    if moved:
        listed = _names(
            f"{m} {moved[m]:+.2f} (testejä {old.n_results.get(m, 0)} → {new.n_results.get(m, 0)})"
            for m in sorted(moved, key=lambda m: -abs(moved[m]))
        )
        add("warn", "gate_model_shift", f"Yksittäisen mallin θ siirtyi: {listed}.")

    # Ennuste
    for code, label, unit, a, b, warn, stop in (
        ("gate_slope", "Kehitysvauhti", " θ/v", old.forecast.get("slope_per_year"),
         new.forecast.get("slope_per_year"), WARN_SLOPE_CHANGE, BLOCK_SLOPE_CHANGE),
        ("gate_p50", f"{P50_HORIZON} kk:n ennuste (P50)", " θ", _p50(old.forecast),
         _p50(new.forecast), WARN_P50_CHANGE, BLOCK_P50_CHANGE),
    ):  # fmt: skip
        if _finite(a) and _finite(b) and abs(b - a) > warn:
            add("block" if abs(b - a) > stop else "warn", code,
                f"{label} muuttui: {a:.2f} → {b:.2f}{unit}.")  # fmt: skip

    # Osuvuus
    if old.vintage and new.vintage:
        p_old, p_new = _coverage_points(old.vintage), _coverage_points(new.vintage)
        a, b = _share(p_old), _share(p_new)
        if a is not None and b is not None and abs(b - a) > WARN_SHARE_CHANGE:
            add("warn", "gate_coverage",
                f"Ajankohtaan sidotun backtestin osuvuus muuttui: {a:.2f} → {b:.2f}."
                + _coverage_causes(p_old, p_new))  # fmt: skip
    else:
        msg = (
            "Backtestin osuvuutta ei voitu verrata, koska samasta IRT-ajosta laskettu backtest "
            "puuttuu uudesta tai julkaistusta kannasta."
        )
        out.append(Finding("warn", "gate_coverage_missing", msg))
    return out


def exit_code(findings: list[Finding]) -> int:
    blocks = {f.code for f in findings if f.level == "block"}
    if blocks & NEVER_ACCEPT:
        return EXIT_BROKEN
    return EXIT_ACCEPTABLE if blocks else 0


def published_snapshot(paths: Paths, ref: str = PUBLISHED_REF) -> Snapshot:
    """Viimeksi puskettu kanta gitistä. Ei työkansiosta data/public_site, koska julkaisuskripti
    kirjoittaa sen myös ilman puskua."""
    blob = subprocess.run(["git", "show", ref], cwd=paths.root, capture_output=True, check=False)
    if blob.returncode:
        raise RuntimeError(blob.stderr.decode("utf-8", "replace").strip()[:200])
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "published.duckdb"
        db.write_bytes(blob.stdout)
        with Repository.connect(db, read_only=True) as repo:
            return take_snapshot(repo)


def run_gate(paths: Paths, *, wait_seconds: float = 120.0) -> list[Finding]:
    """Koko tarkistus. Ilman vertailukohtaa ajetaan vain check_state ja varoitetaan."""
    from forecaster.models.diagnostics import load_eci
    from forecaster.models.quality import compare_external

    with Repository.connect(paths.db_path, read_only=True, wait_seconds=wait_seconds) as repo:
        new = take_snapshot(repo)
    anchors = load_anchors(paths)
    fixed = {a.model_id: a.theta for a in anchors.anchors} if anchors.mode == "fixed" else {}
    eci = load_eci(paths)
    theta = {m: t for m, (t, _) in new.theta.items()}
    out = check_state(new, fixed, compare_external(theta, eci)["spearman"] if eci else None)
    try:
        old = published_snapshot(paths)
    except Exception as e:  # noqa: BLE001 – puuttuva tai vanhan skeeman kanta ei estä julkaisua
        msg = f"Julkaistua kantaa ei voitu lukea, joten muutoksia ei verrattu: {e}"
        return [*out, Finding("warn", "gate_no_baseline", msg)]
    return out + compare(old, new)
