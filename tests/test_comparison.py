"""A38: parittaiset todennäköisyydet, sijavälit, ryhmät ja kovarianssin tallennus."""

import numpy as np
import polars as pl
import pytest
import torch
from pydantic import ValidationError
from scipy.stats import norm
from synthetic_db import pick_anchors, seed_repo

from forecaster.config import ForecastFile, load_forecast
from forecaster.db.repository import Repository
from forecaster.models import covariance
from forecaster.models.comparison import (
    cautious_theta_se,
    compare_models,
    difference_se,
    pairwise_prob,
    rank_intervals,
    tiers,
)
from forecaster.models.covariance import cluster_covariance
from forecaster.models.irt_engine import IRTConfig, _Problem, fit_irt
from forecaster.models.pipeline import run_fit
from forecaster.models.synthetic import SyntheticSpec, generate

THETA = np.array([2.0, 1.0, 0.0])
COV = np.array([[0.5, 0.4, 0.0], [0.4, 0.5, 0.0], [0.0, 0.0, 0.0]])


def test_difference_uses_covariance():
    se = difference_se(COV)
    assert se[0, 1] == pytest.approx(np.sqrt(0.2))  # ei √1.0, joka unohtaa kovarianssin
    assert se[0, 2] == pytest.approx(np.sqrt(0.5))  # ankkurilla ei varianssia
    assert np.all(np.diag(se) == 0)


def test_pairwise_prob_matches_normal_and_is_antisymmetric():
    p = pairwise_prob(THETA, COV)
    assert p[0, 1] == pytest.approx(norm.cdf(1 / np.sqrt(0.2)))
    np.testing.assert_allclose(p + p.T, 1.0)
    np.testing.assert_allclose(np.diag(p), 0.5)


def test_pairwise_prob_of_fixed_anchors_is_certain():
    p = pairwise_prob(np.array([1.0, 0.0, 0.0]), np.zeros((3, 3)))
    assert p[0, 1] == 1 and p[1, 0] == 0 and p[1, 2] == 0.5


def test_rank_intervals_cover_expected_positions():
    lo, hi = rank_intervals(np.array([10.0, 0.1, 0.0]), np.diag([1e-4, 1.0, 1.0]), 0.95)
    assert (lo[0], hi[0]) == (1, 1)
    assert list(lo[1:]) == [2, 2] and list(hi[1:]) == [3, 3]


def test_rank_tail_probability_equals_pairwise_level():
    """Kahden mallin tapaus: toinen sija poistuu välistä täsmälleen, kun P ylittää rajan."""
    for d, separated in ((1.60, False), (1.70, True)):  # Φ⁻¹(0.95) = 1.645
        theta, cov = np.array([d, 0.0]), np.diag([0.5, 0.5])
        assert (pairwise_prob(theta, cov)[0, 1] >= 0.95) is np.bool_(separated)
        lo, hi = rank_intervals(theta, cov, 0.95, n_draws=200_000)
        assert (hi[0] == 1) is np.bool_(separated)
        assert (lo[1] == 2) is np.bool_(separated)


def test_tiers_compare_with_head_not_neighbour():
    """A ≈ B ja B ≈ C, mutta A > C: C aloittaa uuden ryhmän, vaikka B ei erotu siitä."""
    theta = np.array([0.0, 2.4, 1.2])
    p = pairwise_prob(theta, np.eye(3) * 0.5)
    assert p[1, 2] < 0.95 and p[2, 0] < 0.95 and p[1, 0] >= 0.95
    assert list(tiers(theta, p, 0.95)) == [2, 1, 1]
    q = np.array([[0.5, 0.95], [0.05, 0.5]])  # raja kuuluu eroteltaviin
    assert list(tiers(np.array([1.0, 0.0]), q, 0.95)) == [1, 2]


def test_compare_models_filters_sorts_and_is_reproducible():
    ids = ["low", "unsure", "high", "tie_b", "tie_a"]
    theta = np.array([0.0, 9.0, 3.0, 1.0, 1.0])
    cov = np.diag([0.1, 4.0, 0.1, 0.1, 0.1])
    c = compare_models(ids, theta, cov, max_se=1.0)
    assert c.model_ids == ["high", "tie_a", "tie_b", "low"]  # unsure (SE 2) pois
    assert c.rank_hi.max() <= 4
    order = [4, 2, 0, 3, 1]
    c2 = compare_models([ids[k] for k in order], theta[order], cov[np.ix_(order, order)], max_se=1)
    assert c2.model_ids == c.model_ids
    np.testing.assert_array_equal(c.rank_lo, c2.rank_lo)
    np.testing.assert_array_equal(c.rank_hi, c2.rank_hi)
    with pytest.raises(ValueError):
        compare_models(ids, theta, cov, level=0.5)
    with pytest.raises(ValueError):
        compare_models(ids, theta, cov, max_se=0.01)


@pytest.fixture(scope="module")
def fitted():
    d = generate(SyntheticSpec(n_models=40, n_benchmarks=12, seed=3))
    res = fit_irt(d.obs, IRTConfig(anchors=pick_anchors(d)))
    domains = {b: "abc"[k % 3] for k, b in enumerate(res.benchmark_ids)}
    return d, res, domains, cluster_covariance(d.obs, res, domains)


def _refit_free_reference(obs, res, domains):
    """CR3 suoraan kaavasta d_g = (H − X_gᵀX_g)⁻¹ X_gᵀ e_g (ryppään poisto), X analyyttisesti."""
    cfg = res.config
    prob = _Problem(obs, cfg.anchors, cfg)
    i, j, w = prob.i.numpy(), prob.j.numpy(), prob.w.numpy()
    free = prob.free_idx.numpy()
    nf, m = len(free), len(res.b)
    raw = np.log(np.expm1(res.a))
    p = torch.tensor(np.concatenate([res.theta[free], res.b, raw]))
    h = torch.autograd.functional.hessian(prob.loss, p).numpy()
    da = (np.log1p(np.exp(raw + 1e-6)) - np.log1p(np.exp(raw - 1e-6))) / 2e-6
    s = 1 / (1 + np.exp(-res.a[j] * (res.theta[i] - res.b[j])))
    mu = res.c[j] + (1 - res.c[j]) * s
    root = np.sqrt(w / (mu * (1 - mu)))
    slope = (1 - res.c[j]) * s * (1 - s) * root
    x = np.zeros((len(i), nf + 2 * m))
    pos = {int(k): q for q, k in enumerate(free)}
    for r in range(len(i)):
        if int(i[r]) in pos:
            x[r, pos[int(i[r])]] = slope[r] * res.a[j[r]]
        x[r, nf + j[r]] = -slope[r] * res.a[j[r]]
        x[r, nf + m + j[r]] = slope[r] * (res.theta[i[r]] - res.b[j[r]]) * da[j[r]]
    e = (obs["y"].to_numpy() - mu) * root
    scale = np.concatenate([np.ones(nf + m), da])
    v = np.zeros_like(h)
    label = [
        (a, domains[res.benchmark_ids[b]]) for a, b in zip(i.tolist(), j.tolist(), strict=True)
    ]
    for g in sorted(set(label)):
        r = [k for k, q in enumerate(label) if q == g]
        dg = np.linalg.solve(h - x[r].T @ x[r], x[r].T @ e[r]) * scale
        v += np.outer(dg, dg)
    return free, nf, m, v


def test_cr3_matches_cluster_deletion_formula():
    """Ryppään ristitermit, painot, arvausraja, ã → a -muunnos ja (b, a) -kovarianssi."""
    d = generate(SyntheticSpec(n_models=40, n_benchmarks=15, missing_rate=0.1, n_saturated=0,
                               age_decay=50, seed=3))  # fmt: skip
    w = np.random.default_rng(4).uniform(0.5, 1.5, d.obs.height)
    obs = d.obs.with_columns(weight=pl.Series(w))
    res = fit_irt(obs, IRTConfig(anchors=pick_anchors(d)))
    domains = {b: "abc"[k % 3] for k, b in enumerate(res.benchmark_ids)}
    free, nf, m, v = _refit_free_reference(obs, res, domains)
    cov = cluster_covariance(obs, res, domains)
    np.testing.assert_allclose(cov.theta[np.ix_(free, free)], v[:nf, :nf], rtol=1e-5, atol=1e-9)
    kb, ka = nf + np.arange(m), nf + m + np.arange(m)
    want = np.column_stack([v[kb, kb], v[ka, ka], v[kb, ka]])
    np.testing.assert_allclose(cov.items, want, rtol=1e-5, atol=1e-9)


def test_single_domain_models_are_excluded_but_anchors_kept(fitted):
    d, res, domains, _ = fitted
    anchors = list(res.config.anchors)
    count = d.obs.with_columns(d=pl.col("benchmark_id").replace_strict(domains))
    target = next(m for m in res.model_ids if m not in anchors
                  and count.filter(model_id=m)["d"].n_unique() == 3
                  and count.filter(model_id=m, d="a").height >= 2)  # fmt: skip
    only = {target, anchors[0]}
    keep = (~count["model_id"].is_in(list(only))) | (count["d"] == "a")
    obs = d.obs.filter(keep)
    r = fit_irt(obs, res.config)
    c = cluster_covariance(obs, r, domains)
    k, q = r.model_ids.index(target), r.model_ids.index(anchors[0])
    assert np.isnan(c.theta[k]).all() and np.isnan(c.theta[:, k]).all()
    n_dom = obs.with_columns(d=pl.col("benchmark_id").replace_strict(domains)).group_by(
        "model_id").agg(pl.col("d").n_unique())  # fmt: skip
    single = set(n_dom.filter(pl.col("d") == 1)["model_id"]) - set(anchors)
    nan_ids = {r.model_ids[z] for z in np.flatnonzero(np.isnan(np.diag(c.theta)))}
    assert nan_ids == single
    ok = np.isfinite(np.diag(c.theta))
    assert ok[q] and not c.theta[q][ok].any()
    assert np.isfinite(c.items).all()
    cmp = compare_models(r.model_ids, r.theta, c.theta)
    assert set(cmp.model_ids) == set(r.model_ids) - single
    assert cmp.rank_hi.max() <= len(cmp.model_ids)
    # Muiden parametrien varianssissa mallin havainnot ovat omia ryppäitään
    clusters, idx = covariance._clusters(_Problem(obs, r.config.anchors, r.config), domains)
    rows = np.flatnonzero((obs["model_id"] == target).to_numpy()).tolist()
    assert k in idx and q not in idx and all([x] in clusters for x in rows)


def test_leverage_cap_bounds_the_covariance(fitted, monkeypatch):
    """Katto 0.01 on käytössä: kun I − H_gg lähestyy singulaarista, varianssi pysyy rajattuna."""
    d, res, domains, _ = fitted
    two = {b: ("x" if k else "y") for k, b in enumerate(res.benchmark_ids)}  # y = yksi testi
    base = cluster_covariance(d.obs, res, two)
    assert covariance.MIN_EIGENVALUE == 0.01
    monkeypatch.setattr(covariance, "MIN_EIGENVALUE", 1e-9)
    loose = cluster_covariance(d.obs, res, two)
    ok = np.isfinite(np.diag(base.theta))
    assert np.diag(loose.theta)[ok].max() > 2 * np.diag(base.theta)[ok].max()


def test_indefinite_hessian_gives_warning_not_crash(fitted, monkeypatch):
    d, res, domains, _ = fitted
    real = torch.autograd.functional.hessian
    monkeypatch.setattr(torch.autograd.functional, "hessian", lambda *a: -real(*a))
    with pytest.warns(UserWarning, match="positiividefiniitti"):
        assert cluster_covariance(d.obs, res, domains) is None


def test_rank_interval_uses_covariance_and_seed():
    theta = np.array([0.5, 0.0])
    strong = np.array([[1.0, 0.99], [0.99, 1.0]])
    assert pairwise_prob(theta, strong)[0, 1] > 0.99
    assert [list(x) for x in rank_intervals(theta, strong, 0.95)] == [[1, 2], [1, 2]]
    assert list(rank_intervals(theta, np.eye(2), 0.95)[1]) == [2, 2]  # ilman kovarianssia
    th, cov = np.linspace(0, 1, 60), np.eye(60)
    a = rank_intervals(th, cov, 0.95, n_draws=200, seed=1)
    np.testing.assert_array_equal(a, rank_intervals(th, cov, 0.95, n_draws=200, seed=1))
    assert not np.array_equal(a, rank_intervals(th, cov, 0.95, n_draws=200, seed=2))


def test_compare_models_boundary_se_and_nan():
    cov = np.diag([0.25, 1.0, np.nan])
    c = compare_models(["a", "b", "c"], np.array([0.0, 1.0, 9.0]), cov, max_se=1.0)
    assert c.model_ids == ["b", "a"]  # SE täsmälleen rajalla pysyy, NaN jää pois
    assert compare_models(["a", "b", "c"], np.zeros(3), cov).model_ids == ["a", "b"]


def test_cluster_covariance_is_valid(fitted):
    _, res, _, cov = fitted
    np.testing.assert_allclose(cov.theta, cov.theta.T, atol=1e-12)
    ok = np.isfinite(np.diag(cov.theta))
    assert np.linalg.eigvalsh(cov.theta[np.ix_(ok, ok)]).min() > -1e-10
    for m in res.config.anchors:
        k = res.model_ids.index(m)
        assert not cov.theta[k][ok].any() and not cov.theta[:, k][ok].any()
    vb, va, cab = cov.items.T
    assert (vb > 0).all() and (va > 0).all() and (cab**2 <= vb * va * (1 + 1e-9)).all()


def test_singleton_clusters_reduce_to_hc3(fitted):
    """Kun jokainen havainto on oma rypäänsä, tulos on moottorin HC3 eli theta_se."""
    d, res, _, cov = fitted
    single = cluster_covariance(d.obs, res, {b: b for b in res.benchmark_ids})
    np.testing.assert_allclose(np.sqrt(np.diag(single.theta)), res.theta_se, rtol=1e-6)
    assert not np.allclose(single.theta, cov.theta, rtol=0.01)


def test_cautious_theta_se():
    """CR3 tunnisteen mukaan kohdistettuna; yhden osa-alueen mallilla HC3 × mediaanisuhde."""
    ids = ["anchor", "a", "b", "c", "single"]
    hc3 = np.array([0.0, 0.2, 0.2, 0.4, 0.5])
    cr3 = np.array([0.0, 0.2, 0.6, 0.6, np.nan])
    cov = (ids[::-1], np.diag(cr3[::-1] ** 2))  # eri järjestys kuin ajossa
    np.testing.assert_allclose(cautious_theta_se(ids, hc3, cov), [0.0, 0.2, 0.6, 0.6, 0.75])
    assert cautious_theta_se(ids, hc3, None) is None
    assert cautious_theta_se(ids[:4], hc3[:4], cov) is None  # toisen ajon kovarianssi
    only = (["anchor", "single"], np.diag([0.0, np.nan]))
    assert cautious_theta_se(["anchor", "single"], hc3[[0, 4]], only) is None


def test_covariance_power(fitted):
    """Yhden havainnon ryppäillä jäännös jaetaan luvulla (1 − h)^power (suljettu muoto)."""
    d, res, _, _ = fitted
    prob = _Problem(d.obs, res.config.anchors, res.config)
    a = torch.tensor(res.a)
    p = torch.cat([torch.tensor(res.theta)[prob.free_idx], torch.tensor(res.b), a.expm1().log()])
    h_inv = torch.linalg.inv(torch.autograd.functional.hessian(prob.loss, p))
    mu = prob.mean(p)
    w = torch.sqrt(prob.w / (mu * (1 - mu)))
    x = torch.autograd.functional.jacobian(prob.mean, p) * w[:, None]
    lev = (x @ h_inv * x).sum(1).clamp(max=0.99)
    own = {b: b for b in res.benchmark_ids}
    for power in (0.5, 1.0):
        s = (x @ h_inv) * ((prob.y - mu) * w / (1 - lev) ** power)[:, None]
        want = (s**2).sum(0)[: prob.nf].numpy()
        got = np.diag(cluster_covariance(d.obs, res, own, power=power).theta)
        np.testing.assert_allclose(got[prob.free_idx.numpy()], want, rtol=1e-6)


@pytest.mark.slow
def test_item_variances_against_refits():
    """Delta-menetelmän (b, a) -varianssit vastaavat simuloitua hajontaa. Tiheä asetelma: harvassa
    vipuarvot ovat suuria ja pienotoskorjaus varovainen (a: 4.5 havaintoa/malli → 1.6)."""
    d = generate(
        SyntheticSpec(n_models=120, n_benchmarks=30, missing_rate=0.1, n_saturated=0,
                      age_decay=50, seed=3)
    )  # fmt: skip
    res = fit_irt(d.obs, IRTConfig(anchors=pick_anchors(d)))
    rng = np.random.default_rng(1)
    mu = res.predict(d.obs)
    c = d.obs["guessing_floor"].to_numpy()
    z = np.log((mu - c) / (1 - mu))
    est, var = [], []
    for _ in range(40):
        y = c + (1 - c) / (1 + np.exp(-(z + rng.normal(0, 0.3, len(z)))))
        o = d.obs.with_columns(y=pl.Series(np.clip(y, 1e-3, 1 - 1e-3)))
        f = fit_irt(o, res.config)
        est.append(np.concatenate([f.b, f.a]))
        items = cluster_covariance(o, f, {b: b for b in f.benchmark_ids}).items
        var.append(np.concatenate([items[:, 0], items[:, 1]]))
    ratio = np.sqrt(np.median(var, axis=0)) / np.std(est, axis=0)
    m = len(res.b)
    assert 0.85 < np.median(ratio[:m]) < 1.35, np.median(ratio[:m])
    assert 0.85 < np.median(ratio[m:]) < 1.35, np.median(ratio[m:])


def test_shared_domain_noise_widens_differences():
    """Riippuvat jäännökset → CR3 leveämpi kuin HC3; HC3 ei huomaa riippuvuutta."""
    ratios = []
    for shared in (0.0, 0.8):
        d = generate(SyntheticSpec(n_models=80, n_benchmarks=24, missing_rate=0.4, seed=5))
        rng = np.random.default_rng(2)
        ids = sorted(d.a)
        domains = {b: "abc"[k % 3] for k, b in enumerate(ids)}
        m = d.obs["model_id"].to_list()
        b = d.obs["benchmark_id"].to_list()
        u = {k: rng.normal() for k in sorted({(x, domains[q]) for x, q in zip(m, b, strict=True)})}
        e = [0.5 * (shared**0.5 * u[x, domains[q]] + (1 - shared) ** 0.5 * rng.normal())
             for x, q in zip(m, b, strict=True)]  # fmt: skip
        z = [d.a[q] * (d.theta[x] - d.b[q]) for x, q in zip(m, b, strict=True)]
        c = d.obs["guessing_floor"].to_numpy()
        y = c + (1 - c) / (1 + np.exp(-(np.array(z) + e)))
        o = d.obs.with_columns(y=pl.Series(np.clip(y, 1e-3, 1 - 1e-3)))
        res = fit_irt(o, IRTConfig(anchors=pick_anchors(d)))
        cr3 = np.sqrt(np.diag(cluster_covariance(o, res, domains).theta))
        ok = (res.theta_se > 0) & np.isfinite(cr3)
        ratios.append(np.median(cr3[ok] / res.theta_se[ok]))
    assert ratios[1] > 1.15 * ratios[0], ratios


def test_cluster_covariance_unsupported_and_invalid(fitted):
    d, res, domains, _ = fitted
    ph = fit_irt(d.obs, IRTConfig(anchors=res.config.anchors, anchor_mode="post_hoc_linear"))
    assert cluster_covariance(d.obs, ph, domains) is None
    items = {b: (float(res.b[k]), float(res.a[k])) for k, b in enumerate(res.benchmark_ids)}
    dom = fit_irt(d.obs, IRTConfig(fixed_items=items))
    assert cluster_covariance(d.obs, dom, domains) is None
    with pytest.raises(ValueError, match="Osa-alue"):
        cluster_covariance(d.obs, res, {})
    with pytest.raises(ValueError, match="vastaa"):
        cluster_covariance(d.obs.filter(pl.col("model_id") != res.model_ids[0]), res, domains)


def test_pipeline_stores_covariance_of_latest_overall_run():
    d = generate(SyntheticSpec(n_models=40, n_benchmarks=12, seed=3))
    repo = seed_repo(d)
    first = run_fit(repo, IRTConfig(anchors=pick_anchors(d)))
    domains = dict(repo.get_benchmark_domains().select("benchmark_id", "domain").iter_rows())
    want = cluster_covariance(first.obs, first.result, domains)
    ids, cov = repo.get_theta_covariance(first.run_id)
    assert ids == first.result.model_ids
    np.testing.assert_allclose(cov, want.theta, atol=1e-12)  # koko matriisi, ei vain lävistäjä
    item = repo.get_item_covariance(first.run_id).sort("benchmark_id")
    assert item["benchmark_id"].to_list() == first.result.benchmark_ids
    np.testing.assert_allclose(item.select("var_b", "var_a", "cov_ab").to_numpy(), want.items)
    second = run_fit(repo, IRTConfig(anchors=pick_anchors(d)))
    for run in (first, second):  # testiparametrit säilyvät ajoittain, ajot eivät sekoitu
        assert repo.get_item_covariance(run.run_id).height == len(run.result.benchmark_ids)
    assert repo.get_theta_covariance(first.run_id) is None
    assert repo.get_theta_covariance(second.run_id) is not None
    repo.close()


def test_pipeline_without_supported_covariance_still_stores_the_fit():
    d = generate(SyntheticSpec(n_models=40, n_benchmarks=12, seed=3))
    repo = seed_repo(d)
    cfg = IRTConfig(anchors=pick_anchors(d), anchor_mode="post_hoc_linear")
    s = run_fit(repo, cfg)
    assert repo.latest_run_id("overall") == s.run_id
    assert repo.get_theta_covariance(s.run_id) is None
    assert repo.get_item_covariance(s.run_id).is_empty()
    repo.close()


def test_missing_tables_read_as_absent(tmp_path):
    """Vanha kanta lukutilassa (ennen skeemaa 4) ei kaada dashboardia."""
    r = Repository.connect(tmp_path / "old.duckdb")
    r.init_db()
    r._run("DROP TABLE theta_covariance")
    r._run("DROP TABLE benchmark_irt_covariance")
    assert r.get_theta_covariance("x") is None
    assert r.get_item_covariance("x").is_empty()
    r.close()


def test_nan_survives_storage():
    """NaN ei saa muuttua nollaksi: nollavarianssi näyttäisi kiinteältä ankkurilta (P = 1)."""
    cov = np.array([[0.5, np.nan, 0.2], [np.nan, np.nan, np.nan], [0.2, np.nan, 0.0]])
    r = Repository.connect(":memory:")
    r.init_db()
    r.save_theta_covariance("run", ["a", "b", "c"], cov)
    ids, got = r.get_theta_covariance("run")
    assert ids == ["a", "b", "c"]
    np.testing.assert_allclose(got, cov, equal_nan=True)
    r.close()


def test_rank_quantiles_are_observed_ranks():
    """Kahden arvonnan 5. ja 95. persentiili ovat pienin ja suurin sija, ei niiden välistä."""
    theta, cov = np.zeros(20), np.eye(20)
    draws = np.random.default_rng([0, 8]).multivariate_normal(theta, cov, size=2, method="eigh")
    ranks = (-draws).argsort(axis=1).argsort(axis=1) + 1
    lo, hi = rank_intervals(theta, cov, 0.95, n_draws=2, seed=0)
    np.testing.assert_array_equal(lo, ranks.min(axis=0))
    np.testing.assert_array_equal(hi, ranks.max(axis=0))


def test_comparison_level_setting():
    """Tuotannon taso on päätös (2026-11-29), ja sallitut arvot ovat samat kuin vertailussa."""
    ff = load_forecast()
    assert ff.comparison_level == 0.95
    base = ff.model_dump()
    for bad in (0.5, 1.0):
        with pytest.raises(ValidationError):
            ForecastFile.model_validate({**base, "comparison_level": bad})
