"""A38: parittaisten todennäköisyyksien, sijavälien ja mitattavuusrajan SE:n Monte Carlo.

Asetelma on uusimman overall-ajon havaintomatriisi (samat mallit, testit ja puuttuvuus). Sovitetut
θ, a ja b oletetaan todeksi, tuloksiin arvotaan logit-kohinaa, ja malli sovitetaan uudelleen.
Vertailu tehdään 30 korkeimman θ̂:n mallille kussakin toistossa, eli valikoituminen on mukana.

Asetelma = osuus kohinan varianssista, joka on mallin ja osa-alueen yhteistä (0 = havainnot
riippumattomia, kuten θ:n HC3-keskivirhe olettaa;
CR3 sallii riippuvuuden ryppään sisällä). Q = saman mallin ja osa-alueen standardoitujen
jäännösparien keskimääräinen tulo; sitä verrataan oikean datan arvoon, jotta nähdään, mikä
osuus vastaa dataa.

Ajo: .venv\\Scripts\\python.exe scripts\\validate_comparison.py [toistot]
"""

import sys
import warnings

import numpy as np
import polars as pl

from forecaster.config import get_paths, load_anchors, load_forecast
from forecaster.db.repository import EPSILON, Repository
from forecaster.models.comparison import compare_models, difference_se
from forecaster.models.covariance import cluster_covariance
from forecaster.models.irt_engine import IRTConfig, fit_irt
from forecaster.models.pipeline import PipelineConfig, fit_overall

TOP, K, MIN_A, MIN_MODELS = 30, 2.0, 1.0, 15


def main(n_rep: int) -> None:
    warnings.simplefilter("ignore")
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    paths = get_paths()
    anchors = {a.model_id: a.theta for a in load_anchors(paths).anchors}
    max_se = load_forecast(paths).max_theta_se
    cfg = IRTConfig(anchors=anchors)
    with Repository.connect(paths.root / "data" / "benchmark.duckdb", read_only=True) as r:
        raw = r.get_observation_matrix("overall", exclude_outliers=False)
        domains = r.get_benchmark_domains()
    fit = fit_overall(raw, cfg, PipelineConfig())
    res, obs = fit.result, fit.obs
    mi = {m: k for k, m in enumerate(res.model_ids)}
    bi = {b: k for k, b in enumerate(res.benchmark_ids)}
    i = np.array([mi[m] for m in obs["model_id"]])
    j = np.array([bi[b] for b in obs["benchmark_id"]])
    if isinstance(domains, pl.DataFrame):
        domains = dict(domains.select("benchmark_id", "domain").iter_rows())
    d_ids = sorted(set(domains.values()))
    n_dom = np.array([len({domains[b] for b in obs.filter(model_id=m)["benchmark_id"]})
                      for m in res.model_ids])  # fmt: skip
    print("malleja osa-alueiden määrän mukaan:", np.bincount(n_dom).tolist())
    d = np.array([d_ids.index(domains[b]) for b in obs["benchmark_id"]])
    z = res.a[j] * (res.theta[i] - res.b[j])
    c = res.c[j]
    # Kohina: havaittujen jäännösten logit-hajonta (ääripäät ja arvausrajan alitukset pois)
    ya = (obs["y"].to_numpy() - c) / (1 - c)
    ok = (ya > 0.03) & (ya < 0.97)
    sd = float(np.std(np.log(ya[ok] / (1 - ya[ok])) - z[ok]))
    print(f"N {len(mi)}, M {len(bi)}, havaintoja {obs.height}, logit-kohina sd {sd:.3f}")
    same = (i[:, None] == i) & (d[:, None] == d)
    np.fill_diagonal(same, False)

    def dependence(f, y, top=None):
        """Q; top=True vain 30 korkeimman θ̂:n malleille, False muille, None kaikille."""
        mu = f.predict(obs)
        e = (y - mu) / np.sqrt(mu * (1 - mu))
        e = e / np.sqrt(np.bincount(j, e**2) / np.bincount(j))[j]
        sel = np.ones(len(i), dtype=bool)
        if top is not None:
            sel = np.isin(i, np.argsort(-f.theta)[:TOP]) == top
        return float((same[:, sel] @ e[sel]) @ (e * sel) / same[np.ix_(sel, sel)].sum())

    print(f"oikean datan Q {dependence(res, obs['y'].to_numpy()):+.3f}, "
          f"top 30 {dependence(res, obs['y'].to_numpy(), True):+.3f}, "
          f"muut {dependence(res, obs['y'].to_numpy(), False):+.3f}")  # fmt: skip
    n_b = np.bincount(j, minlength=len(bi))
    good = np.flatnonzero((res.a >= MIN_A) & (n_b >= MIN_MODELS))
    lim_true = res.b + K / res.a
    top_item = good[np.argmax(lim_true[good])]
    for share in (0.0, 0.25, 0.5):
        mode = f"yhteisosuus {share:g}"
        rng = np.random.default_rng([0, 9, int(100 * share)])
        rows: list[dict] = []
        for _ in range(n_rep):
            e = rng.normal(0, sd, len(z))
            u = rng.normal(0, sd, (len(mi), len(d_ids)))
            e = np.sqrt(1 - share) * e + np.sqrt(share) * u[i, d]
            y = np.clip(c + (1 - c) / (1 + np.exp(-(z + e))), EPSILON, 1 - EPSILON)
            f = fit_irt(obs.with_columns(y=pl.Series(y)), cfg)
            assert f.model_ids == res.model_ids
            pc = cluster_covariance(obs.with_columns(y=pl.Series(y)), f, domains)
            cmp = compare_models(f.model_ids, f.theta, pc.theta, 0.95, max_se)
            idx = np.array([mi[m] for m in cmp.model_ids])
            truth = res.theta[idx]
            t = min(TOP, len(idx))
            iu = np.triu_indices(t, 1)
            err = ((cmp.theta[:, None] - cmp.theta) - (truth[:, None] - truth))[:t, :t][iu]
            cov = pc.theta[np.ix_(idx[:t], idx[:t])]
            se = difference_se(cov)[iu]
            v = np.diag(cov)
            se0 = np.sqrt(v[:, None] + v[None])[iu]
            right = (truth[:, None] > truth)[:t, :t][iu]
            p = cmp.prob[:t, :t][iu]
            true_rank = (-truth).argsort().argsort() + 1
            hit = (true_rank >= cmp.rank_lo) & (true_rank <= cmp.rank_hi)
            third = np.arange(len(idx)) * 3 // len(idx)
            il = f.b + K / f.a
            g = np.column_stack([np.ones(len(bi)), -K / f.a**2])
            vb, va, cab = pc.items.T
            lse = np.sqrt(vb + g[:, 1] ** 2 * va + 2 * g[:, 1] * cab)
            gd2 = np.flatnonzero((f.a >= MIN_A) & (n_b >= MIN_MODELS))
            pick = gd2[np.argmax(il[gd2])]
            rows.append({
                "conv": f.converged, "q": dependence(f, y),
                "q_top": dependence(f, y, True), "q_rest": dependence(f, y, False),
                "n_cmp": len(idx), "hit1": hit[third == 0].mean(),
                "hit2": hit[third == 1].mean(), "hit3": hit[third == 2].mean(),
                "hit_2d": hit[n_dom[idx] == 2].mean(), "hit_3d": hit[n_dom[idx] >= 3].mean(),
                "c80": np.mean(np.abs(err) <= 1.2816 * se),
                "c95": np.mean(np.abs(err) <= 1.96 * se),
                "c80_nocov": np.mean(np.abs(err) <= 1.2816 * se0),
                "n_decl": int((p >= 0.95).sum()), "n_wrong": int((~right[p >= 0.95]).sum()),
                "bins": [(float(p[m].sum()), int(right[m].sum()), int(m.sum()))
                         for lo, hi in ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9),
                                        (0.9, 0.95), (0.95, 0.99), (0.99, 1.01))
                         for m in [(p >= lo) & (p < hi)]],
                "rank": np.mean((true_rank >= cmp.rank_lo) & (true_rank <= cmp.rank_hi)),
                "rank_top": np.mean(((true_rank >= cmp.rank_lo)
                                     & (true_rank <= cmp.rank_hi))[:t]),
                "lim80": np.mean(np.abs(il - lim_true)[good] <= 1.2816 * lse[good]),
                "top_err": il[top_item] - lim_true[top_item], "top_se": lse[top_item],
                "sel_err": il[pick] - lim_true[good].max(), "sel_se": lse[pick],
            })  # fmt: skip
        df = pl.DataFrame([{k: v for k, v in r.items() if k != "bins"} for r in rows])

        def ms(col, df=df):
            return f"{df[col].mean():.3f} ± {df[col].std() / len(df) ** 0.5:.3f}"

        print(f"\n== {mode}, {n_rep} toistoa, konvergoi {df['conv'].sum()}, Q", ms("q"))
        print("erojen kattavuus top 30: 80 %", ms("c80"), "| 95 %", ms("c95"),
              "| 80 % ilman kovarianssia", ms("c80_nocov"))  # fmt: skip
        print(f"P ≥ 0.95 -parit: {df['n_decl'].sum() / n_rep:.0f} / toisto, väärin päin "
              f"{df['n_wrong'].sum() / df['n_decl'].sum():.4f}")  # fmt: skip
        b = np.array([r["bins"] for r in rows]).sum(0)
        print("P-luokka (keskim. P → toteutunut, pareja):",
              "; ".join(f"{s / n:.3f} → {k / n:.3f} ({n:.0f})" for s, k, n in b if n))  # fmt: skip
        print("sijavälin (5–95 %) kattavuus: kaikki", ms("rank"), "| top 30", ms("rank_top"))
        print("  θ̂-kolmanneksittain ylhäältä", ms("hit1"), "|", ms("hit2"), "|", ms("hit3"),
              "| 2 osa-aluetta", ms("hit_2d"), "| 3+", ms("hit_3d"))  # fmt: skip
        print("  malleja vertailussa", ms("n_cmp"), "| Q top 30", ms("q_top"),
              "| Q muut", ms("q_rest"))  # fmt: skip
        print("rajan b + 2/a 80 %:n kattavuus, hyvin mitatut testit:", ms("lim80"))
        for tag in ("top", "sel"):
            print(f"raja ({tag}): harha {df[tag + '_err'].mean():+.3f}, sd "
                  f"{df[tag + '_err'].std():.3f}, "
                  f"keskim. SE {df[tag + '_se'].mean():.3f}")  # fmt: skip


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
