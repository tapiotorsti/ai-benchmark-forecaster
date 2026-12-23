"""θ:n keskivirheen (HC3, A13) kattavuus: osuuko mallin todellinen θ ilmoitetulle välille?

candidates  Sama asetelma: menetelmäversion 2 ehdokkaat ja niiden hyväksyntäsääntö
         (4. argumentti = ensimmäinen siemen).
sim      Monte Carlo uusimman overall-datan asetelmalla (samat mallit, testit, puuttuvuus).
         Sovitetut parametrit oletetaan todeksi, tuloksiin arvotaan logit-kohinaa testikohtaisella
         hajonnalla, ja malli sovitetaan uudelleen. Yhteisosuus = osuus kohinan varianssista, joka
         on mallin ja osa-alueen yhteistä. Q (jäännösparien riippuvuus) kertoo, mikä osuus vastaa
         oikeaa dataa. Vertailuna CR3 (A38), joka sallii riippuvuuden osa-alueen sisällä.
split    Oikea data: mallin testit jaetaan kahtia (satunnaisesti tai osa-alueittain), ja θ
         arvioidaan kummastakin puoliskosta kiinteillä testiparametreilla. Jos SE on oikea,
         |θ_A − θ_B| ≤ 1.28·√(SE_A² + SE_B²) 80 %:ssa malleista. Sama lasketaan simulaatiosta
         (yhteisosuus 0) menettelyn nollatasoksi.
vintage  Oikea data: arkistoidun paketin θ vs. nykyinen θ. Jos SE on oikea ja uudet tulokset ovat
         lisätietoa, muutos on enintään 1.28·SE vähintään noin 80 %:ssa malleista.

Hyväksymisraja, kirjattu 2026-12-23 ennen ensimmäistä ajoa: SE on riittävä, jos 80 %:n välin
kattavuus on oikean datan Q:ta vastaavalla yhteisosuudella vähintään 0.77 kaikilla malleilla ja
vähintään 0.75 ennätysmalleilla (θ̂:n perusteella valitut, joihin ennuste sovitetaan). Oikean datan
osat (split, vintage) ovat tukevaa näyttöä: niissä ero voi johtua myös siitä, että kyvykkyys on
moniulotteinen. Skripti ei muuta menetelmää.

Ajo: python scripts/validate_theta_se.py {sim|candidates|split|vintage} [toistot] [prosessit]
"""

import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
import polars as pl
import torch

from forecaster.config import get_paths, load_anchors, load_epoch_benchmarks
from forecaster.db.repository import EPSILON, Repository
from forecaster.models.covariance import cluster_covariance
from forecaster.models.forecaster import frontier_mask
from forecaster.models.irt_engine import IRTConfig, fit_irt
from forecaster.models.pipeline import PipelineConfig, fit_overall

SHARES = (0.0, 0.25, 0.5)
CANDIDATES = ("A", "C", "D", "E")  # menetelmäversio 2, ks. TOTEUTUSSUUNNITELMA.md
Z80 = 1.2816
B: dict = {}  # prosessin yhteinen data


def base() -> dict:
    """Uusin overall-data ja sovitus sekä simulaation kohinahajonnat."""
    warnings.simplefilter("ignore")
    paths = get_paths()
    cfg = IRTConfig(anchors={a.model_id: a.theta for a in load_anchors(paths).anchors})
    with Repository.connect(paths.db_path, read_only=True) as r:
        raw = r.get_observation_matrix("overall", exclude_outliers=False)
        domains = dict(r.get_benchmark_domains().select("benchmark_id", "domain").iter_rows())
        rel = dict(r.get_evaluation_keys().select("model_id", "release_date").unique().iter_rows())
    fit = fit_overall(raw, cfg, PipelineConfig())
    res, obs = fit.result, fit.obs
    mi = {m: k for k, m in enumerate(res.model_ids)}
    bi = {b: k for k, b in enumerate(res.benchmark_ids)}
    i = np.array([mi[m] for m in obs["model_id"]])
    j = np.array([bi[b] for b in obs["benchmark_id"]])
    names = sorted(set(domains.values()))
    d = np.array([names.index(domains[b]) for b in obs["benchmark_id"]])
    z, c = res.a[j] * (res.theta[i] - res.b[j]), res.c[j]
    ya = (obs["y"].to_numpy() - c) / (1 - c)
    ok = (ya > 0.03) & (ya < 0.97)
    r2 = np.where(ok, (np.log(np.clip(ya, 1e-9, 1) / np.clip(1 - ya, 1e-9, 1)) - z) ** 2, 0.0)
    r2 *= len(z) / (len(z) - len(mi) - 2 * len(bi))  # sovituksen kuluttamat vapausasteet
    pooled = r2.sum() / ok.sum()
    n = np.bincount(j, ok)
    sd = np.sqrt((np.bincount(j, r2) + 10 * pooled) / (n + 10))  # kutistus yhteiseen hajontaan
    return {"cfg": cfg, "obs": obs, "res": res, "domains": domains, "i": i, "j": j, "d": d,
            "z": z, "c": c, "sd": sd, "nd": len(names),
            "rel": np.array([rel[m] for m in res.model_ids], dtype="datetime64[D]")}  # fmt: skip


def _init(b: dict) -> None:
    torch.set_num_threads(1)
    warnings.simplefilter("ignore")
    B.update(b)


def dependence(f, y: np.ndarray) -> float:
    """Q: saman mallin ja osa-alueen standardoitujen jäännösparien keskimääräinen tulo."""
    i, j, d = B["i"], B["j"], B["d"]
    mu = f.predict(B["obs"])
    e = (y - mu) / np.sqrt(mu * (1 - mu))
    e = e / np.sqrt(np.bincount(j, e**2) / np.bincount(j))[j]
    g = i * B["nd"] + d
    s, s2, n = np.bincount(g, e), np.bincount(g, e**2), np.bincount(g)
    return float((s**2 - s2).sum() / (n * (n - 1)).sum())


def simulate(share: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng([seed, int(100 * share), 23])
    e = np.sqrt(1 - share) * rng.normal(size=len(B["z"]))
    e += np.sqrt(share) * rng.normal(size=(len(B["res"].model_ids), B["nd"]))[B["i"], B["d"]]
    z = B["z"] + e * B["sd"][B["j"]]
    return np.clip(B["c"] + (1 - B["c"]) / (1 + np.exp(-z)), EPSILON, 1 - EPSILON)


def candidate_se(hc3: np.ndarray, cr3: np.ndarray, cr2: np.ndarray, n: np.ndarray) -> dict:
    """Menetelmäversion 2 ehdokkaat A, C, D ja E. hc3 = 0 ankkureilla, cr = NaN yhden osa-alueen
    malleilla, n = tulosten määrä."""
    out = {}
    for name, cr in (("A", cr3), ("C", cr2)):
        ok = np.isfinite(cr) & (hc3 > 0)
        ratio = np.median(cr[ok] / hc3[ok])
        out[name] = np.where(np.isfinite(cr), cr, hc3 * ratio)
    for name, cr in (("D", cr3), ("E", cr2)):
        ok = np.isfinite(cr) & (hc3 > 0) & (cr > 0)
        slope, icpt = np.polyfit(np.log(n[ok]), np.log(cr[ok] / hc3[ok]), 1)
        out[name] = hc3 * np.exp(icpt + slope * np.log(n))
    return out


def sim_job(args: tuple[float, int]) -> dict:
    share, seed = args
    y = simulate(share, seed)
    obs = B["obs"].with_columns(y=pl.Series(y))
    f = fit_irt(obs, B["cfg"])
    cr3, cr2 = (
        np.sqrt(np.diag(cluster_covariance(obs, f, B["domains"], power=p).theta))
        for p in (1.0, 0.5)
    )
    cand = candidate_se(f.theta_se, cr3, cr2, np.bincount(B["i"]))
    keep = f.theta_se <= 1.0
    rec = np.zeros(len(f.theta), dtype=bool)
    rec[keep] = frontier_mask(B["rel"][keep], f.theta[keep])
    return {"share": share, "conv": f.converged, "q": dependence(f, y),
            "err": f.theta - B["res"].theta, "se": f.theta_se, "cr3": cr3, "rec": rec,
            **cand,
            "rank": (-f.theta).argsort().argsort()}  # fmt: skip


def _pool(fn, jobs: list, b: dict, workers: int) -> list:
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(b,)) as ex:
        return list(ex.map(fn, jobs))


def _coverage(err, se, sel) -> tuple[float, float]:
    """80 %:n välin kattavuus: toistojen keskiarvo ja sen SE (mallit eivät ole riippumattomia)."""
    rows = zip(err, se, sel, strict=True)
    hit = np.array([np.mean(np.abs(e[s]) <= Z80 * x[s]) for e, x, s in rows if s.any()])
    return hit.mean(), hit.std(ddof=1) / len(hit) ** 0.5


def _row(name: str, err, se, sel, cr3=None) -> str:
    """virhe/SE = mediaani |virhe|/SE suhteessa normaalijakaumaan (1 = SE oikean kokoinen)."""
    e, x = (np.concatenate([v[s] for v, s in zip(a, sel, strict=True)]) for a in (err, se))
    m, s = _coverage(err, se, sel)
    ratio = np.median(np.abs(e) / x) / 0.6745
    text = f"  {name:<22} {m:.3f} ± {s:.3f} | virhe/SE {ratio:.2f} | harha {np.median(e):+.3f}"
    if cr3 is not None:
        ok = [s & np.isfinite(v) for s, v in zip(sel, cr3, strict=True)]
        if any(s.any() for s in ok):
            text += " | CR3 {:.3f} ± {:.3f}".format(*_coverage(err, cr3, ok))
    return text


def run_sim(b: dict, n_rep: int, workers: int) -> None:
    B.update(b)
    res = b["res"]
    q_real = dependence(res, b["obs"]["y"].to_numpy())
    print(f"malleja {len(res.model_ids)}, havaintoja {len(b['z'])}, kohinan sd mediaani "
          f"{np.median(b['sd']):.2f}; oikean datan Q {q_real:+.3f}")  # fmt: skip
    n = np.bincount(b["i"])
    dom = np.array([len(set(b["d"][b["i"] == k])) for k in range(len(n))])
    free = res.theta_se > 0  # ankkurit pois
    out = _pool(sim_job, [(s, k) for k in range(n_rep) for s in SHARES], b, workers)
    for share in SHARES:
        r = [x for x in out if x["share"] == share]
        err, se, cr3 = ([x[k] for x in r] for k in ("err", "se", "cr3"))
        q = np.array([x["q"] for x in r])
        n_conv, q_se = sum(x["conv"] for x in r), q.std() / len(q) ** 0.5
        print(f"\n== yhteisosuus {share:g}: {len(r)} toistoa, konvergoi {n_conv}, "
              f"Q {q.mean():+.3f} ± {q_se:.3f}")  # fmt: skip

        def row(name, sel, err=err, se=se, cr3=cr3, r=r):
            sel = [sel(x) & free for x in r]
            print(_row(name, err, se, sel, cr3))

        row("kaikki", lambda x: free)
        row("ennätysmallit", lambda x: x["rec"])
        row("10 korkeinta θ̂", lambda x: x["rank"] < 10)
        for lo, hi in ((3, 5), (6, 10), (11, 20), (21, 999)):
            row(f"tuloksia {lo}–{hi}", lambda x, lo=lo, hi=hi: (n >= lo) & (n <= hi))
        for lo, hi in ((1, 1), (2, 2), (3, 9)):
            row(f"osa-alueita {lo}–{hi}", lambda x, lo=lo, hi=hi: (dom >= lo) & (dom <= hi))


def run_candidates(b: dict, n_rep: int, workers: int, first_seed: int) -> None:
    """Ehdokkaiden kattavuus ryhmittäin ja kirjattu hyväksyntä- ja valintasääntö."""
    n = np.bincount(b["i"])
    dom = np.array([len(set(b["d"][b["i"] == k])) for k in range(len(n))])
    free = b["res"].theta_se > 0
    groups = {"kaikki": lambda x: free, "ennätys": lambda x: x["rec"] & free}
    for lo, hi in ((3, 5), (6, 10), (11, 20), (21, 999)):
        groups[f"n {lo}–{hi}"] = lambda x, lo=lo, hi=hi: free & (n >= lo) & (n <= hi)
    for lo, hi in ((1, 1), (2, 2), (3, 9)):
        groups[f"alueita {lo}–{hi}"] = lambda x, lo=lo, hi=hi: free & (dom >= lo) & (dom <= hi)
    seeds = range(first_seed, first_seed + n_rep)
    out = _pool(sim_job, [(s, k) for k in seeds for s in SHARES], b, workers)
    names, cov = ("se", *CANDIDATES), {}
    for share in SHARES:
        r = [x for x in out if x["share"] == share]
        print(f"\n== yhteisosuus {share:g}, {n_rep} toistoa\n{'':<14}"
              + "".join(f"{'HC3' if c == 'se' else c:>16}" for c in names))  # fmt: skip
        for g, sel in groups.items():
            mask = [sel(x) for x in r]
            for c in names:
                cov[c, share, g] = _coverage([x["err"] for x in r], [x[c] for x in r], mask)
            cells = (cov[c, share, g] for c in names)
            print(f"{g:<14}" + "".join(f"{m:>9.3f} ±{s:.3f}" for m, s in cells))
        med = [np.median(np.concatenate([(x[c] / x["se"])[free] for x in r])) for c in names]
        print(f"{'SE / HC3 (md)':<14}" + "".join(f"{m:>16.2f}" for m in med))
    print()
    accepted = {}
    for c in names:
        ok = (cov[c, 0.25, "kaikki"][0] >= 0.77 and cov[c, 0.25, "ennätys"][0] >= 0.75
              and min(cov[c, 0.25, g][0] for g in groups) >= 0.72
              and min(cov[c, s, "kaikki"][0] for s in (0.0, 0.5)) >= 0.75)  # fmt: skip
        dev = np.mean([abs(cov[c, s, g][0] - 0.8) for s in SHARES
                       for g in ("kaikki", "ennätys", "alueita 1–1")])  # fmt: skip
        print(f"{'HC3' if c == 'se' else c}: {'hyväksytty' if ok else 'hylätty'}, "
              f"keskim. poikkeama 0.80:sta {dev:.3f}")  # fmt: skip
        if ok and c != "se":
            accepted[c] = dev
    if accepted:  # alle 0.01:n erolla yksinkertaisempi eli järjestyksessä ensimmäinen
        best = min(accepted.values())
        print("Valinta:", next(c for c, d in accepted.items() if d - best < 0.01))


def split_job(args: tuple[str, int, float | None]) -> tuple[np.ndarray, np.ndarray]:
    """θ_A − θ_B ja sen SE malleille, joilla on molemmissa puoliskoissa vähintään 3 tulosta.
    Testiparametrit kiinteinä samasta (oikean tai simuloidun) datan sovituksesta."""
    how, seed, share = args
    rng = np.random.default_rng([seed, 77])
    obs, res = B["obs"], B["res"]
    if share is not None:
        obs = obs.with_columns(y=pl.Series(simulate(share, seed)))
        res = fit_irt(obs, replace(B["cfg"], compute_se=False))
    i, d = B["i"], B["d"]
    if how == "random":
        half = np.zeros(len(i), dtype=int)
        order = rng.permutation(len(i))
        for m in np.unique(i):
            half[order[i[order] == m][::2]] = 1
    else:  # osa-alueet kahteen ryhmään mallikohtaisesti, tulosmäärät mahdollisimman tasan
        half = np.zeros(len(i), dtype=int)
        for m in np.unique(i):
            rows, tot = np.flatnonzero(i == m), [0, 0]
            ds = rng.permutation(np.unique(d[rows]))
            for x in sorted(ds, key=lambda x: -np.sum(d[rows] == x)):
                k = int(tot[1] < tot[0])
                sel = rows[d[rows] == x]
                half[sel], tot[k] = k, tot[k] + len(sel)
    n = np.zeros((len(res.model_ids), 2), dtype=int)
    np.add.at(n, (i, half), 1)
    ok = (n >= 3).all(1)
    rows = ok[i]
    names = np.char.add(np.char.add(i.astype(str), "|"), half.astype(str))
    sub = obs.with_columns(model_id=pl.Series(names.tolist())).filter(pl.Series(rows))
    items = {k: (float(bb), float(aa))
             for k, bb, aa in zip(res.benchmark_ids, res.b, res.a, strict=True)}  # fmt: skip
    f = fit_irt(sub, IRTConfig(fixed_items=items))
    th, se = f.theta_by_model(), f.theta_se_by_model()
    ms = np.flatnonzero(ok)
    diff = np.array([th[f"{m}|0"] - th[f"{m}|1"] for m in ms])
    s = np.array([np.hypot(se[f"{m}|0"], se[f"{m}|1"]) for m in ms])
    return diff, s


def run_split(b: dict, n_rep: int, workers: int) -> None:
    jobs = [(h, k, s) for h in ("random", "domain") for s in (None, *SHARES) for k in range(n_rep)]
    out = dict(zip(jobs, _pool(split_job, jobs, b, workers), strict=True))
    for how in ("random", "domain"):
        print(f"\n== puolitus: {'satunnainen' if how == 'random' else 'osa-alueittain'}")
        for s in (None, *SHARES):
            r = [out[(how, k, s)] for k in range(n_rep)]
            err, se = [x[0] for x in r], [x[1] for x in r]
            name = "OIKEA DATA" if s is None else f"simulaatio, osuus {s:g}"
            sel = [np.ones(len(e), dtype=bool) for e in err]
            print(_row(name, err, se, sel), f"| malleja {len(err[0])}")


def vintage_job(args: tuple) -> dict:
    """Arkistoidun paketin tuloksilla sovitettu θ ja SE sekä tulosten määrä malleittain."""
    day, raw = args
    f = fit_overall(raw, B["cfg"], PipelineConfig())
    n = dict(f.obs.group_by("model_id").len().iter_rows())
    return {"day": day, "theta": f.result.theta_by_model(), "se": f.result.theta_se_by_model(),
            "n": n}  # fmt: skip


def run_vintage(b: dict, workers: int) -> None:
    from forecaster.ingest import epoch_ai, epoch_archive
    from forecaster.models.vintage import vintage_eval_ids

    paths = get_paths()
    latest = max(p for p in (paths.raw_dir / epoch_ai.SOURCE).iterdir() if p.is_dir())
    meta = pl.read_csv(latest / "extracted" / "benchmark_metadata.csv", infer_schema_length=0)
    _, specs, _, _ = epoch_ai.build_benchmarks(meta, load_epoch_benchmarks(paths))
    jobs = []
    with Repository.connect(paths.db_path, read_only=True) as r:
        keys = r.get_evaluation_keys()
        for s in epoch_archive.local_snapshots(paths):
            ids = vintage_eval_ids(keys, epoch_archive.presence(s.path, specs), s.day)
            jobs.append((s.day, r.get_observation_matrix("overall", exclude_outliers=False,
                                                         eval_ids=ids)))  # fmt: skip
    now, now_n = b["res"].theta_by_model(), np.bincount(b["i"])
    count = dict(zip(b["res"].model_ids, now_n, strict=True))
    print("paketti | malleja, joille tuli uusia tuloksia | muutos ≤ 1.28·SE | siirtymä (mediaani) "
          "| siirtymä poistettuna | virhe/SE")  # fmt: skip
    first: dict[str, tuple] = {}
    for x in _pool(vintage_job, jobs, b, workers):
        both = [m for m in x["theta"] if m in now and x["se"][m] > 0]
        shift = float(np.median([now[m] - x["theta"][m] for m in both if x["se"][m] < 0.3]))
        # vähintään kaksinkertainen tulosmäärä: SE:n pitäisi kattaa valtaosa muutoksesta
        grown = [m for m in both if count[m] >= 2 * x["n"][m]]
        for m in grown:
            first.setdefault(m, (now[m] - x["theta"][m] - shift, x["se"][m], x["n"][m]))
        new = [m for m in both if count[m] > x["n"][m]]
        dt = np.array([now[m] - x["theta"][m] for m in new])
        se = np.array([x["se"][m] for m in new])
        adj = np.abs(dt - shift) <= Z80 * se
        ratio = np.median(np.abs(dt - shift) / se) / 0.6745
        print(f"{x['day']} | {len(new)} | {np.mean(np.abs(dt) <= Z80 * se):.2f} | {shift:+.2f} | "
              f"{adj.mean():.2f} | {ratio:.2f}")  # fmt: skip
    e, s, k = (np.array(v) for v in zip(*first.values(), strict=True))
    hit = np.abs(e) <= Z80 * s
    ratio = np.median(np.abs(e) / s) / 0.6745
    print(f"\nMallit, joiden tulosmäärä vähintään kaksinkertaistui (ensimmäinen paketti, malli "
          f"kerran): {len(e)}, välillä {hit.mean():.2f} ± {np.sqrt(hit.var() / len(e)):.2f}, "
          f"virhe/SE {ratio:.2f}, muutos ka. {e.mean():+.2f}")  # fmt: skip
    for lo, hi in ((3, 5), (6, 99)):
        m = (k >= lo) & (k <= hi)
        if m.any():
            print(f"  tuloksia aluksi {lo}–{hi}: {m.sum()} mallia, välillä {hit[m].mean():.2f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    mode = sys.argv[1]
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    procs = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    data = base()
    if mode == "sim":
        run_sim(data, reps, procs)
    elif mode == "candidates":
        run_candidates(data, reps, procs, int(sys.argv[4]) if len(sys.argv) > 4 else 0)
    elif mode == "split":
        run_split(data, reps, procs)
    else:
        run_vintage(data, procs)
