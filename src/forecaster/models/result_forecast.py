"""A40: ennuste testituloksille, joita mallille ei ole vielä julkaistu.

Piste-ennuste on IRT-kaava p = c + (1 − c)·σ(a(θ − b)). Väli on skaalattu konforminen väli:
jäännökset jaetaan ennustetulla hajonnalla s ja kvantiilit otetaan ristiinvalidoinnista, jotta
myös mallin ja testin yhteensopimattomuus (yksi θ ei selitä kaikkea) on mukana.

    s² = (∂p/∂θ)²·SE(θ)² + φ_j²·max(p(1 − p), V_MIN)

φ_j on testin jäännöshajonta, joka kutistetaan kaikkien testien tasoon. Menetelmä ja
hyväksymisehdot kirjattiin ennen kuin virheitä laskettiin oikealla datalla (A40).
Ei muuta rintamaennustetta eikä kuulu sen menetelmäversioon (A34).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import polars as pl

from forecaster.db.repository import Repository
from forecaster.models.irt_engine import IRTConfig, IRTResult, fit_irt
from forecaster.models.pipeline import PipelineConfig, fit_overall
from forecaster.models.quality import prune_sparse
from forecaster.models.validation import ValidationConfig, additive_baseline, assign_folds

RESULT_METHOD_VERSION = "R1b"
QUANTILES = (0.1, 0.9)
V_MIN = 0.02
SHRINK_N = 10.0
MAX_THETA_SE = 1.0
MAX_AGE_MONTHS = 12
MIN_FORWARD = 50  # R1b: vähintään näin monta ratkennutta paria


@dataclass(frozen=True)
class Calibration:
    """phi2: testin φ²; phi2_all: kaikkien testien taso; q: skaalattujen jäännösten P10 ja P90."""

    phi2: dict[str, float]
    phi2_all: float
    q: tuple[float, float]
    n: int


def _parts(res: IRTResult, pairs: pl.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(p, θ-epävarmuuden varianssi, v) jokaiselle riville (model_id, benchmark_id)."""
    mi = {m: k for k, m in enumerate(res.model_ids)}
    bi = {b: k for k, b in enumerate(res.benchmark_ids)}
    i = np.array([mi[m] for m in pairs["model_id"]], dtype=int)
    j = np.array([bi[b] for b in pairs["benchmark_id"]], dtype=int)
    p = res.predict(pairs)
    sig = (p - res.c[j]) / (1 - res.c[j])
    slope = (1 - res.c[j]) * res.a[j] * sig * (1 - sig)
    return p, (slope * res.theta_se[i]) ** 2, np.maximum(p * (1 - p), V_MIN)


def cv_residuals(obs: pl.DataFrame, irt_cfg: IRTConfig, cfg: ValidationConfig) -> pl.DataFrame:
    """Ristiinvalidoinnin rivit: model_id, benchmark_id, r (= y − p), var_theta, v."""
    o = assign_folds(obs, cfg)
    out = []
    for f in range(cfg.folds):
        train = prune_sparse(o.filter(pl.col("fold") != f).drop("fold"),
                             cfg.min_model_obs, cfg.min_benchmark_obs).obs  # fmt: skip
        res = fit_irt(train, replace(irt_cfg, compute_se=True))
        se = res.theta_se_by_model()
        known = [m for m, s in se.items() if np.isfinite(s) and s <= MAX_THETA_SE]
        test = o.filter((pl.col("fold") == f) & pl.col("model_id").is_in(known)
                        & pl.col("benchmark_id").is_in(res.benchmark_ids))  # fmt: skip
        if test.is_empty():
            continue
        p, vt, v = _parts(res, test)
        out.append(test.select("model_id", "benchmark_id", "y").with_columns(
            p=pl.Series(p), r=pl.Series(test["y"].to_numpy() - p),
            var_theta=pl.Series(vt), v=pl.Series(v)))  # fmt: skip
    if not out:
        raise ValueError("Ristiinvalidointiin ei riitä havaintoja")
    return pl.concat(out)


def calibrate(cv: pl.DataFrame) -> Calibration:
    """φ_j ja kvantiilit. Rivin oma jäännös jätetään pois sen φ_j:stä, jotta suuri jäännös ei
    kasvata omaa skaalaansa. φ² = E[(r² − θ-osuus)/v], vähintään 5 % yhteisestä tasosta."""
    r, vt, v = (cv[c].to_numpy() for c in ("r", "var_theta", "v"))
    x = (r**2 - vt) / v
    base = max(float(np.mean(x)), 1e-6)
    _, j = np.unique(cv["benchmark_id"].to_numpy().astype(str), return_inverse=True)
    s, n = np.bincount(j, x), np.bincount(j)

    def shrink(total, count):
        return np.maximum((total + SHRINK_N * base) / (count + SHRINK_N), 0.05 * base)

    loo = shrink(s[j] - x, n[j] - 1)
    z = r / np.sqrt(vt + loo * v)
    names = sorted(set(cv["benchmark_id"].to_list()))
    phi2 = dict(zip(names, shrink(s, n).tolist(), strict=True))
    lo, hi = np.quantile(z, QUANTILES)
    return Calibration(phi2, base, (float(lo), float(hi)), cv.height)


def predict_pairs(res: IRTResult, cal: Calibration, pairs: pl.DataFrame) -> pl.DataFrame:
    """Lisää sarakkeet p50 (piste-ennuste), scale, p10 ja p90."""
    p, vt, v = _parts(res, pairs)
    phi2 = np.array([cal.phi2.get(b, cal.phi2_all) for b in pairs["benchmark_id"]])
    s = np.sqrt(vt + phi2 * v)
    return with_band(pairs.with_columns(p50=pl.Series(p), scale=pl.Series(s)), cal.q)


def with_band(df: pl.DataFrame, q: tuple[float, float]) -> pl.DataFrame:
    # Väli sisältää aina piste-ennusteen, vaikka kvantiilit olisivat samalla puolella nollaa
    return df.with_columns(
        p10=(pl.col("p50") + pl.col("scale") * min(q[0], 0.0)).clip(0, 1),
        p90=(pl.col("p50") + pl.col("scale") * max(q[1], 0.0)).clip(0, 1),
    )


def open_pairs(res: IRTResult, have: set[tuple[str, str]], release: dict[str, date],
               as_of: date) -> pl.DataFrame:  # fmt: skip
    """Ennustettavat parit: tarpeeksi tarkka θ, tuore malli ja ei vielä tulosta."""
    from forecaster.models.forecaster import add_months

    first = add_months(as_of, -MAX_AGE_MONTHS)
    models = [m for m, s in res.theta_se_by_model().items()
              if np.isfinite(s) and s <= MAX_THETA_SE and first <= release[m] <= as_of]  # fmt: skip
    rows = [(m, b) for m in models for b in res.benchmark_ids if (m, b) not in have]
    return pl.DataFrame(rows, schema={"model_id": pl.String, "benchmark_id": pl.String},
                        orient="row")  # fmt: skip


# --- Validointi ajassa eteenpäin ------------------------------------------------------------


def provider_previous(train: pl.DataFrame, pairs: pl.DataFrame, provider: dict[str, str],
                      release: dict[str, date]) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """Vertailukohta: saman tarjoajan viimeksi (ennen mallia) julkaistun mallin tulos samassa
    testissä; muuten testin keskiarvo. Toinen taulukko kertoo, löytyikö edellinen malli."""
    by: dict[tuple[str, str], list[tuple[date, float]]] = defaultdict(list)
    for m, b, y in train.select("model_id", "benchmark_id", "y").iter_rows():
        by[provider[m], b].append((release[m], y))
    mean = dict(train.group_by("benchmark_id").agg(pl.col("y").mean()).iter_rows())
    out = []
    for m, b in pairs.select("model_id", "benchmark_id").iter_rows():
        prev = [x for x in by.get((provider[m], b), []) if x[0] < release[m]]
        out.append((max(prev)[1] if prev else mean[b], bool(prev)))
    return np.array([x for x, _ in out]), np.array([x for _, x in out], dtype=bool)


def forward_origin(
    repo: Repository, eval_ids: list[str], as_of: date, truth: pl.DataFrame,
    release: dict[str, date], provider: dict[str, str], irt_cfg: IRTConfig,
    pcfg: PipelineConfig | None = None, vcfg: ValidationConfig | None = None,
) -> pl.DataFrame:  # fmt: skip
    """Yhden lähtöpäivän ennusteet pareille, joiden tulos ilmestyi myöhemmin.

    truth: nykyinen havaintomatriisi (model_id, benchmark_id, y)."""
    raw = repo.get_observation_matrix("overall", exclude_outliers=False, eval_ids=eval_ids)
    fit = fit_overall(raw, irt_cfg, pcfg or PipelineConfig())
    cal = calibrate(cv_residuals(fit.obs, irt_cfg, vcfg or ValidationConfig()))
    have = set(raw.select("model_id", "benchmark_id").iter_rows())
    pairs = open_pairs(fit.result, have, release, as_of)
    pairs = pairs.join(truth.select("model_id", "benchmark_id", "y"),
                       on=["model_id", "benchmark_id"])  # fmt: skip
    if pairs.is_empty():
        return pairs
    floors = dict(fit.obs.select("benchmark_id", "guessing_floor").unique().iter_rows())
    pairs = pairs.sort("model_id", "benchmark_id").with_columns(
        guessing_floor=pl.col("benchmark_id").replace_strict(floors))  # fmt: skip
    mean = dict(fit.obs.group_by("benchmark_id").agg(pl.col("y").mean()).iter_rows())
    prev, has_prev = provider_previous(fit.obs, pairs, provider, release)
    return predict_pairs(fit.result, cal, pairs).with_columns(
        origin=pl.lit(as_of),
        base_mean=pl.col("benchmark_id").replace_strict(mean),
        base_1pl=pl.Series(additive_baseline(fit.obs, pairs)),
        base_prev=pl.Series(prev),
        has_prev=pl.Series(has_prev),
        n_obs=pl.col("model_id").replace_strict(
            dict(fit.obs.group_by("model_id").len().iter_rows())),
    )  # fmt: skip


def forward_quantiles(done: pl.DataFrame) -> tuple[float, float]:
    """Skaalattujen virheiden P10 ja P90 ratkenneista ennusteista."""
    z = ((done["y"] - done["p50"]) / done["scale"]).to_numpy()
    lo, hi = np.quantile(z, QUANTILES)
    return float(lo), float(hi)


def recalibrated(rows: pl.DataFrame) -> pl.DataFrame:
    """R1b: väli ennusteista, jotka tehtiin aiemmin ja jotka olivat ratkenneet lähtöpäivään
    mennessä. Lähtöpäivät, joilla niitä on alle MIN_FORWARD, jäävät pois."""
    out = []
    for (origin,), g in rows.sort("origin").group_by("origin", maintain_order=True):
        past = first_forecasts(rows.filter(pl.col("origin") < origin))
        past = past.filter(pl.col("resolved") <= origin)
        if past.height >= MIN_FORWARD:
            out.append(with_band(g, forward_quantiles(past)))
    return pl.concat(out) if out else rows.clear()


def first_forecasts(rows: pl.DataFrame) -> pl.DataFrame:
    """Kunkin parin ensimmäinen ennuste, jotta sama tulos lasketaan vain kerran."""
    return rows.sort("origin", "model_id", "benchmark_id").unique(
        ["model_id", "benchmark_id"], keep="first", maintain_order=True)  # fmt: skip


BASELINES = {"base_mean": "testin keskiarvo", "base_1pl": "1PL-malli",
             "base_prev": "tarjoajan edellinen malli"}  # fmt: skip


def summarize(rows: pl.DataFrame, n_boot: int = 2000, seed: int = 0) -> dict:
    """Osuvuus ja virheet; 90 %:n välit malleittain otetulla bootstrapilla, koska saman mallin
    tulokset riippuvat toisistaan."""
    y = rows["y"].to_numpy()
    inside = ((rows["p10"].to_numpy() <= y) & (y <= rows["p90"].to_numpy())).astype(float)
    sq = {k: (y - rows[k].to_numpy()) ** 2 for k in ("p50", *BASELINES)}
    _, g = np.unique(rows["model_id"].to_numpy().astype(str), return_inverse=True)
    k = int(g.max()) + 1
    rng = np.random.default_rng([seed, 40])
    w = np.array([np.bincount(rng.integers(0, k, k), minlength=k) for _ in range(n_boot)])[:, g]
    tot = w.sum(1)
    # Herkkyys: myös saman testin virheet voivat riippua toisistaan → otanta myös testeistä
    _, h = np.unique(rows["benchmark_id"].to_numpy().astype(str), return_inverse=True)
    kb = int(h.max()) + 1
    wb = np.array([np.bincount(rng.integers(0, kb, kb), minlength=kb) for _ in range(n_boot)])
    w2 = w * wb[:, h]
    w2 = w2[w2.sum(1) > 0]

    def ci(x) -> list[float]:
        return [float(v) for v in np.quantile(x, [0.05, 0.95])]

    rm = {c: np.sqrt(w @ e / tot) for c, e in sq.items()}
    return {
        "n": rows.height, "n_models": k, "n_benchmarks": rows["benchmark_id"].n_unique(),
        "coverage": float(inside.mean()), "coverage_ci": ci(w @ inside / tot),
        "coverage_ci_two_way": ci(w2 @ inside / w2.sum(1)),
        "coverage_by_model": float(np.mean(np.bincount(g, inside) / np.bincount(g))),
        "below": float((y < rows["p10"].to_numpy()).mean()),
        "above": float((y > rows["p90"].to_numpy()).mean()),
        "width": float((rows["p90"] - rows["p10"]).mean()),
        "bias": float((y - rows["p50"].to_numpy()).mean()),
        "rmse": {c: float(np.sqrt(e.mean())) for c, e in sq.items()},
        "rmse_gain_ci": {c: ci(rm[c] - rm["p50"]) for c in BASELINES},
    }  # fmt: skip


@dataclass
class ForwardData:
    """Validoinnin rivit (R1; `resolved` = ensimmäinen tilannekuva, jossa tulos oli, ja y =
    silloin julkaistu tulos) ja nykyiset ennusteet (R1b)."""

    rows: pl.DataFrame
    current: pl.DataFrame
    irt_run_id: str
    data_date: str  # Epochin datapaketin päivä
    # A41: vertailukohdat ennustekirjaan ennen tuloksia ja kirjan jo ratkenneet ennusteet
    baselines: dict | None = None
    resolved: list[dict] | None = None


def attach_outcomes(rows: pl.DataFrame, first: dict[tuple[str, str], tuple[date, float]]):
    """Lisää toteuman (y, resolved) ensimmäisestä julkaisusta. Pari, jonka tulos oli jo
    aiemmassa tilannekuvassa (mutta puuttui lähtöpäivän paketista), ei ole ennuste → pois."""
    out = pl.DataFrame([(m, b, d, y) for (m, b), (d, y) in first.items()], orient="row",
                       schema={"model_id": pl.String, "benchmark_id": pl.String,
                               "resolved": pl.Date, "y": pl.Float64})  # fmt: skip
    return (rows.drop("y").join(out, on=["model_id", "benchmark_id"])
            .filter(pl.col("resolved") > pl.col("origin"))
            .sort("origin", "model_id", "benchmark_id"))  # fmt: skip


def _check_same_fit(repo: Repository, res: IRTResult) -> str:
    """Ennusteiden θ:n on oltava sama kuin tallennetun ajon, jota dashboard näyttää."""
    run = repo.latest_run_id("overall")
    if run is None:
        raise ValueError("IRT-ajoa ei ole – aja ensin 'forecaster fit'")
    saved = dict(repo.get_models_overview(run).select("model_id", "theta").iter_rows())
    now = res.theta_by_model()
    if set(saved) != set(now) or max(abs(saved[m] - now[m]) for m in now) > 0.01:
        raise ValueError("Data on muuttunut viimeisen IRT-ajon jälkeen – aja 'forecaster fit'")
    return run


def baselines(train: pl.DataFrame, pairs: pl.DataFrame, provider: dict[str, str],
              release: dict[str, date]) -> dict:  # fmt: skip
    """Nykyisten ennusteiden vertailukohdat: testin keskiarvo ja saman tarjoajan edellisen
    mallin tulos (vain, jos sellainen on)."""
    mean = dict(train.group_by("benchmark_id").agg(pl.col("y").mean()).sort("benchmark_id")
                .iter_rows())  # fmt: skip
    prev: dict[str, dict[str, float]] = {}
    values, found = provider_previous(train, pairs, provider, release)
    keys = pairs.select("model_id", "benchmark_id").iter_rows()
    for (m, b), v, ok in zip(keys, values, found, strict=True):
        if ok:
            prev.setdefault(m, {})[b] = round(float(v), 4)
    return {"test_mean": {b: round(v, 4) for b, v in mean.items()}, "provider_previous": prev}


def ledger_outcomes(
    paths, repo: Repository, specs, keys: pl.DataFrame,
    archived: dict[tuple[str, str], tuple[date, float]],
) -> list[dict] | None:  # fmt: skip
    """Ennustekirjan ratkenneet testitulosennusteet (A41). None, jos kirjaa ei ole.

    archived: tulosten ensimmäinen arkistopaketti. Myös ennustetta vanhemmat paketit käydään
    läpi, jotta aiemmin julkaistu ja välillä poistunut tulos ei palatessaan näytä uudelta."""
    from forecaster.ingest import epoch_ai
    from forecaster.ingest.epoch_archive import presence
    from forecaster.models.scorecard import ledger_results, resolve
    from forecaster.models.vintage import vintage_eval_ids

    entries = ledger_results(paths.data_dir / "forecast_ledger")
    if entries is None:
        return None
    first = dict(archived)
    for d in sorted((paths.raw_dir / epoch_ai.SOURCE).iterdir()):
        package = d / "benchmark_data.zip"
        if not package.is_file():
            continue
        day = date.fromisoformat(d.name)
        ids = vintage_eval_ids(keys, presence(package, specs), day)
        seen = repo.get_observation_matrix("overall", exclude_outliers=False, eval_ids=ids)
        for m, b, y in seen.select("model_id", "benchmark_id", "y").iter_rows():
            if (m, b) not in first or day < first[m, b][0]:
                first[m, b] = (day, y)
    return resolve(entries, first)


def run_forward(paths, as_of: date, *, wait_seconds: float = 0.0) -> ForwardData:
    """Kaikki paikalliset tilannekuvat läpi ja nykyiset ennusteet (ei verkkoa, vain luku).

    ValueError, jos ratkenneita ennusteita on alle MIN_FORWARD: silloin R1b:n väliä ei voi
    laskea, eikä R1:tä käytetä sen tilalla, koska se ei täyttänyt hyväksymisehtoa."""
    from forecaster.config import load_anchors, load_epoch_benchmarks
    from forecaster.ingest import epoch_ai
    from forecaster.ingest.epoch_archive import local_snapshots, presence
    from forecaster.models.vintage import vintage_eval_ids

    snaps = [s for s in local_snapshots(paths) if s.day <= as_of]
    if not snaps:
        raise ValueError("Ei arkistotilannekuvia – aja ensin 'forecaster backtest-vintage'")
    latest = max((d for d in (paths.raw_dir / epoch_ai.SOURCE).iterdir() if d.is_dir()),
                 key=lambda d: d.name)  # fmt: skip
    meta = pl.read_csv(latest / "extracted" / "benchmark_metadata.csv", infer_schema_length=0)
    _, specs, _, _ = epoch_ai.build_benchmarks(meta, load_epoch_benchmarks(paths))
    anchors = load_anchors(paths)
    cfg = IRTConfig(anchors={a.model_id: a.theta for a in anchors.anchors},
                    anchor_mode=anchors.mode)  # fmt: skip
    rows, first = [], {}
    with Repository.connect(paths.db_path, read_only=True, wait_seconds=wait_seconds) as repo:
        keys = repo.get_evaluation_keys()
        models = repo.get_model_origins()
        release = dict(models.select("model_id", "release_date").iter_rows())
        provider = dict(models.select("model_id", "provider").iter_rows())
        truth = repo.get_observation_matrix("overall", exclude_outliers=False)
        fit = fit_overall(truth, cfg, PipelineConfig())
        irt_run = _check_same_fit(repo, fit.result)
        for snap in snaps:
            ids = vintage_eval_ids(keys, presence(snap.path, specs), snap.day)
            seen = repo.get_observation_matrix("overall", exclude_outliers=False, eval_ids=ids)
            for m, b, y in seen.select("model_id", "benchmark_id", "y").iter_rows():
                first.setdefault((m, b), (snap.day, y))
            g = forward_origin(repo, ids, snap.day, truth, release, provider, cfg)
            if g.height:
                rows.append(g)
        resolved = ledger_outcomes(paths, repo, specs, keys, first)
    for m, b, y in truth.select("model_id", "benchmark_id", "y").iter_rows():
        first.setdefault((m, b), (as_of, y))
    data = attach_outcomes(pl.concat(rows), first) if rows else pl.DataFrame()
    done = first_forecasts(data) if data.height else data
    if done.height < MIN_FORWARD:
        raise ValueError(f"Ratkenneita ennusteita {done.height}, tarvitaan {MIN_FORWARD}")
    cal = calibrate(cv_residuals(fit.obs, cfg, ValidationConfig()))
    have = set(truth.select("model_id", "benchmark_id").iter_rows())
    current = predict_pairs(fit.result, cal, open_pairs(fit.result, have, release, as_of))
    return ForwardData(data, with_band(current, forward_quantiles(done)), irt_run, latest.name,
                       baselines(fit.obs, current, provider, release), resolved)  # fmt: skip


def stored_result(data: ForwardData, as_of: date) -> dict:
    """Kantaan ja ennustekirjaan: ennusteet malleittain [P10, P50, P90] ja validoinnin tulos."""
    r1b = first_forecasts(recalibrated(data.rows))
    if r1b.is_empty():
        raise ValueError("Validointiin ei riitä ratkenneita ennusteita")
    v = summarize(r1b)
    out: dict[str, dict[str, list[float]]] = {}
    cols = ["model_id", "benchmark_id", "p10", "p50", "p90"]
    for m, b, *band in data.current.select(cols).iter_rows():
        out.setdefault(m, {})[b] = [round(x, 4) for x in band]
    keep = ("n", "n_models", "coverage", "coverage_ci_two_way", "rmse")
    return {
        "as_of": str(as_of),
        "data_date": data.data_date,
        "method_version": RESULT_METHOD_VERSION,
        "n_forecasts": data.current.height,
        "n_calibration": first_forecasts(data.rows).height,
        "validation": {k: v[k] for k in keep},
        "forecasts": out,
        "baselines": data.baselines,
        # A41: pistekirjan rivit. Validoinnin rivit eivät mene ennustekirjaan (jälkikäteen
        # laskettuja), ja ratkenneet lasketaan kirjasta.
        "validation_pairs": [
            {k: str(v) if isinstance(v, date) else round(v, 4) if isinstance(v, float) else v
             for k, v in r.items()}
            for r in r1b.select("model_id", "benchmark_id", "resolved", "p10", "p50", "p90", "y",
                                "base_prev", date="origin", base="base_mean").iter_rows(named=True)
        ],
        "resolved": data.resolved,
    }  # fmt: skip


def run_and_save(paths, as_of: date, *, report: bool = False, wait_seconds: float = 0.0) -> dict:
    """Laskee ennusteet ja tallentaa ne kantaan (vain uusin; historia on ennustekirjassa)."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # tunnetut varoitukset näkyvät fit --report:ssa
        data = run_forward(paths, as_of, wait_seconds=wait_seconds)
    result = stored_result(data, as_of)
    if report:
        write_report(data, paths.root / "docs" / "validointi_testitulokset.md", as_of=as_of)
    with Repository.connect(paths.db_path, wait_seconds=wait_seconds) as repo:
        repo.save_result_forecasts(data.irt_run_id, result)
    return result


def _groups(rows: pl.DataFrame) -> list[tuple[str, pl.DataFrame]]:
    half = rows["origin"].unique().sort()
    mid = half[len(half) // 2]
    return [
        (f"lähtöpäivä ennen {mid}", rows.filter(pl.col("origin") < mid)),
        (f"lähtöpäivä {mid} tai myöhemmin", rows.filter(pl.col("origin") >= mid)),
        ("mallilla 3–5 tulosta", rows.filter(pl.col("n_obs") <= 5)),
        ("mallilla 6–12 tulosta", rows.filter(pl.col("n_obs").is_between(6, 12))),
        ("mallilla yli 12 tulosta", rows.filter(pl.col("n_obs") > 12)),
    ]


def write_report(data: ForwardData, out, *, as_of: date):
    """docs/validointi_testitulokset.md. Vain Epochin datasta (CC BY 4.0) johdettuja lukuja."""
    r1 = first_forecasts(data.rows)
    r1b = first_forecasts(recalibrated(data.rows))
    keys = ["model_id", "benchmark_id", "origin"]
    same = data.rows.join(r1b, on=keys, how="semi")  # sama ennuste, vain väli eri
    variants = [("R1", r1), ("R1, samat ennusteet kuin R1b", same),
                ("R1b", r1b)]  # fmt: skip
    res = [(n, summarize(d)) for n, d in variants if d.height]

    def line(n: str, s: dict) -> str:
        lo, hi = s["coverage_ci"]
        lo2, hi2 = s["coverage_ci_two_way"]
        return (f"| {n} | {s['n']} / {s['n_models']} | {s['coverage']:.2f} ({lo:.2f}–{hi:.2f}) | "
                f"{lo2:.2f}–{hi2:.2f} | "
                f"{s['coverage_by_model']:.2f} | {s['below']:.2f} / {s['above']:.2f} | "
                f"{s['width']:.2f} | {s['bias']:+.3f} |")  # fmt: skip

    head = [
        "| | tuloksia / malleja | välin osuvuus (90 %:n väli) | 90 %:n väli, malli × testi | "
        "malleittain | alle / yli | välin leveys | virheen keskiarvo |",
        "|---|---|---|---|---|---|---|---|",
    ]
    main = res[0][1]
    lines = [
        "# Puuttuvien testitulosten ennusteiden validointi (A40)",
        "",
        f"_Generoitu {as_of} komennolla `forecaster forecast-results --report`._",
        "",
        "> **Lähteet.** Benchmark-data: [Epoch AI](https://epoch.ai/data), lisenssi "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); vanhat datapaketit "
        "[Internet Archivesta](https://web.archive.org/). Raportti on johdettu aineistosta: "
        "tulokset on normalisoitu, aggregoitu ja niihin on sovitettu IRT-malli.",
        "",
        "## Mitä tämä mittaa",
        "Jokaiselle arkistoidulle tilannekuvalle sovitetaan IRT vain silloin julkaistuilla "
        "tuloksilla ja ennustetaan testit, joista mallilla ei vielä ollut tulosta. Ennustetta "
        "verrataan myöhemmin ilmestyneeseen tulokseen. Kukin mallin ja testin pari lasketaan "
        "kerran, ensimmäisestä ennusteesta. Luvut ovat normalisoidulla asteikolla (0–1). Välin "
        "tavoite on 80 %. Suluissa olevat välit on laskettu malleittain otetulla bootstrapilla. "
        "Sarake malli × testi on varovaisempi: otanta tehdään sekä malleista että testeistä, "
        "koska myös saman testin virheet voivat riippua toisistaan.",
        "",
        "Menetelmä, vaihtoehto R1b ja hyväksymisehdot kirjattiin toteutussuunnitelmaan (A40) "
        "ennen ensimmäistä ajoa. Toteuman määritelmää täsmennettiin ensimmäisen ajon jälkeen "
        "(ks. A40); osuvuudet pysyivät kahden desimaalin tarkkuudella samoina. R1: väli "
        "lähtöpäivän omasta ristiinvalidoinnista. R1b: väli "
        "aiemmista ennusteista, joiden tulos oli jo ilmestynyt lähtöpäivään mennessä (vähintään "
        f"{MIN_FORWARD}).",
        "",
        "Rajoitukset: mukana ovat vain parit, joiden tulos on ilmestynyt. Epoch ja mallien "
        "kehittäjät valitsevat, mitä ajetaan, joten osuvuus ei välttämättä päde testeihin, joita "
        "ei koskaan ajeta. Toteuma on tulos siinä tilannekuvassa, jossa pari oli ensimmäisen "
        "kerran. Tilannekuvasta käytetään vain tietoa siitä, mitkä tulokset olivat julkaistuja; "
        "pistemäärien mahdolliset korjaukset, julkaisupäivät ja testien metatiedot ovat "
        "nykyisestä datasta. Osa tuloksista on voinut olla julki muualla ennen kuin ne tulivat "
        "Epochin datapakettiin; ennuste ei käyttänyt niitä.",
        "",
        "## Välien osuvuus",
        "",
        *head,
        *[line(n, s) for n, s in res],
        "",
        "## Piste-ennusteen virhe",
        "",
        f"RMSE, {main['n']} tulosta. Etu = vertailukohdan RMSE − ennusteen RMSE.",
        "",
        "| menetelmä | RMSE | ennusteen etu (90 %:n väli) |",
        "|---|---|---|",
        f"| ennuste (IRT) | {main['rmse']['p50']:.3f} | – |",
        *[f"| {n} | {main['rmse'][c]:.3f} | {main['rmse'][c] - main['rmse']['p50']:+.3f} "
          f"({main['rmse_gain_ci'][c][0]:+.3f} – {main['rmse_gain_ci'][c][1]:+.3f}) |"
          for c, n in BASELINES.items()],
    ]  # fmt: skip
    known = r1.filter("has_prev")
    if known.height:
        k = summarize(known)["rmse"]
        lines += ["", "Tarjoajan edellinen malli: jos tarjoajalla ei ole aiempaa tulosta testissä, "
                  "käytetään testin keskiarvoa. Pelkillä pareilla, joille edellinen tulos löytyy "
                  f"({known.height}), RMSE on {k['base_prev']:.3f} ja ennusteen "
                  f"{k['p50']:.3f}."]  # fmt: skip
    if r1b.height:
        lines += ["", "## R1b ryhmittäin", "",
                  "Kuvaileva jako, jota ei käytetty menetelmän valintaan.", "", *head,
                  *[line(n, summarize(d)) for n, d in _groups(r1b) if d.height]]  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return dict(res)
