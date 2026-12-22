"""A40: puuttuvien testitulosten ennusteet. Synteettistä dataa, ei verkkoa."""

from dataclasses import replace
from datetime import date

import numpy as np
import polars as pl
import pytest
from synthetic_db import seed_repo

from forecaster.models import result_forecast as rf
from forecaster.models.irt_engine import IRTConfig, IRTResult
from forecaster.models.synthetic import SyntheticSpec, generate
from forecaster.models.validation import ValidationConfig

DAY = date(2026, 1, 1)


def _cv(noise: dict[str, float], n: int = 400, seed: int = 0) -> pl.DataFrame:
    """Ristiinvalidoinnin rivit, joissa jäännöksen todellinen hajonta on noise·√v."""
    rng = np.random.default_rng(seed)
    out = []
    for b, sd in noise.items():
        v = rng.uniform(0.05, 0.25, n)
        out.append(pl.DataFrame({"model_id": [f"m{i}" for i in range(n)], "benchmark_id": b,
                                 "r": rng.normal(0, sd * np.sqrt(v)), "var_theta": 0.0,
                                 "v": v}))  # fmt: skip
    return pl.concat(out)


def test_calibrate_finds_test_noise_and_quantiles():
    cal = rf.calibrate(_cv({"calm": 0.1, "noisy": 0.4}))
    assert cal.phi2["calm"] == pytest.approx(0.01, rel=0.35)
    assert cal.phi2["noisy"] == pytest.approx(0.16, rel=0.2)
    assert cal.q == pytest.approx((-1.28, 1.28), abs=0.15)  # normaalijakauman P10 ja P90


def test_small_tests_shrink_to_common_level():
    cv = pl.concat([_cv({"big": 0.2}), _cv({"small": 1.5}, n=2)])
    cal = rf.calibrate(cv)
    assert cal.phi2["small"] < 1.5**2 / 2


def test_calibrate_by_hand():
    """φ² = E[(r² − θ-osuus)/v]; oman rivin jäännös ei ole mukana sen skaalassa."""
    cv = pl.DataFrame({"model_id": ["a", "b"], "benchmark_id": "t", "r": [0.1, -0.3],
                       "var_theta": 0.005, "v": 0.1})  # fmt: skip
    x = np.array([0.05, 0.85])  # (0.01 − 0.005)/0.1 ja (0.09 − 0.005)/0.1
    base = x.mean()
    loo = (x[::-1] + 10 * base) / 11
    z = np.array([0.1, -0.3]) / np.sqrt(0.005 + loo * 0.1)
    cal = rf.calibrate(cv)
    assert cal.phi2["t"] == pytest.approx((x.sum() + 10 * base) / 12)
    assert cal.q == pytest.approx(tuple(np.quantile(z, [0.1, 0.9])))


def test_theta_slope_matches_numeric_derivative():
    res = IRTResult(
        model_ids=["m"], benchmark_ids=["t", "u"], theta=np.array([0.7]),
        theta_se=np.array([0.2]), a=np.array([1.3, 0.6]), b=np.array([0.2, 2.0]),
        c=np.array([0.25, 0.0]), loss=0.0, grad_norm=0.0, converged=True, n_iter=1,
        n_observations=2, dispersion=1.0, config=IRTConfig(anchors={}),
    )  # fmt: skip
    pairs = pl.DataFrame({"model_id": ["m", "m"], "benchmark_id": ["t", "u"]})
    _, var, _ = rf._parts(res, pairs)
    up, down = (replace(res, theta=np.array([0.7 + e])).predict(pairs) for e in (1e-5, -1e-5))
    assert np.sqrt(var) == pytest.approx((up - down) / 2e-5 * 0.2, rel=1e-6)


def _rows(origin, pairs, y, p50=0.5, scale=0.1, resolved=date(2026, 9, 1)):
    df = pl.DataFrame({"model_id": [m for m, _ in pairs], "benchmark_id": [b for _, b in pairs],
                       "y": y, "p50": p50, "scale": scale, "origin": origin,
                       "resolved": resolved,
                       "base_mean": 0.3, "base_1pl": 0.4, "base_prev": 0.6,
                       "n_obs": 5})  # fmt: skip
    return rf.with_band(df, (-1.0, 1.0))


def test_recalibration_uses_only_results_known_at_origin():
    """R1b ei saa nähdä tulosta, joka ilmestyi lähtöpäivän jälkeen."""
    early = [(f"m{i}", "t") for i in range(120)]
    y = np.concatenate([np.linspace(0.3, 0.7, 60), np.full(60, 1.0)])  # jälkimmäiset myöhässä
    late = date(2026, 3, 1)

    def with_known(n):
        days = [date(2026, 2, 1) if i < n else date(2026, 4, 1) for i in range(120)]
        first = _rows(DAY, early, y, resolved=pl.Series(days))
        return pl.concat([first, _rows(late, [("new", "t")], [0.5])])

    out = rf.recalibrated(with_known(60))
    assert out["model_id"].to_list() == ["new"]  # ensimmäisellä lähtöpäivällä ei ole historiaa
    lo, hi = np.quantile(np.linspace(-2, 2, 60), [0.1, 0.9])
    assert out["p10"][0] == pytest.approx(0.5 + 0.1 * lo)
    assert out["p90"][0] == pytest.approx(0.5 + 0.1 * hi)
    assert rf.recalibrated(with_known(40)).is_empty()  # alle MIN_FORWARD


def test_outcome_is_first_published_result():
    """Pari, joka katosi välillä tilannekuvasta, ei ole ennuste; y on ensimmäinen julkaistu."""
    rows = _rows(DAY, [("a", "t"), ("b", "t")], [0.9, 0.9]).drop("resolved")
    first = {("a", "t"): (date(2025, 12, 1), 0.4), ("b", "t"): (date(2026, 2, 1), 0.6)}
    out = rf.attach_outcomes(rows, first)
    assert out.select("model_id", "y", "resolved").rows() == [("b", 0.6, date(2026, 2, 1))]


def test_stored_result_and_dashboard_band():
    from forecaster.dashboard.data import with_result_bands

    early = [(f"m{i}", "t") for i in range(60)]
    y = np.linspace(0.3, 0.7, 60)
    rows = pl.concat([_rows(DAY, early, y, resolved=date(2026, 2, 1)),
                      _rows(date(2026, 3, 1), [("new", "t")], [0.5])])  # fmt: skip
    cur = _rows(DAY, [("new", "u")], [0.0])
    out = rf.stored_result(rf.ForwardData(rows, cur, "irt", "2026-01-01"), DAY)
    assert out["forecasts"] == {"new": {"u": [0.4, 0.5, 0.6]}}
    assert out["method_version"] == "R1b" and out["validation"]["n"] == 1
    detail = pl.DataFrame({"benchmark_id": ["t", "u"], "y_obs": [0.5, None]})
    got = with_result_bands(detail, out, "new")
    assert got["p10"].to_list() == [None, 0.4] and got["p90"].to_list() == [None, 0.6]
    assert with_result_bands(detail, None, "new")["p10"].null_count() == 2


def test_first_forecast_counts_each_result_once():
    rows = pl.concat(
        [_rows(date(2026, 2, 1), [("a", "t")], [0.9]), _rows(DAY, [("a", "t")], [0.9])]
    )
    assert rf.first_forecasts(rows)["origin"].to_list() == [DAY]


def test_summary():
    rows = _rows(DAY, [("a", "t"), ("a", "u"), ("b", "t"), ("c", "t")], [0.5, 0.55, 0.9, 0.2])
    s = rf.summarize(rows, n_boot=200)
    assert s["coverage"] == 0.5 and s["above"] == 0.25 and s["below"] == 0.25
    assert s["coverage_by_model"] == pytest.approx(1 / 3)
    assert s["rmse"]["p50"] == pytest.approx(np.sqrt((0.05**2 + 0.4**2 + 0.3**2) / 4))


def test_previous_model_baseline():
    release = {"old": date(2025, 1, 1), "mid": date(2025, 6, 1), "new": DAY, "x": DAY,
               "next": date(2026, 6, 1)}  # fmt: skip
    provider = dict.fromkeys(release, "A") | {"x": "B"}
    train = pl.DataFrame({"model_id": ["old", "mid", "next"], "benchmark_id": "t",
                          "y": [0.1, 0.2, 0.9]})  # fmt: skip
    pairs = pl.DataFrame({"model_id": ["new", "x"], "benchmark_id": ["t", "t"]})
    got, found = rf.provider_previous(train, pairs, provider, release)
    assert found.tolist() == [True, False]
    assert got == pytest.approx([0.2, 0.4])  # ei myöhempää mallia; B:llä testin keskiarvo


def test_forward_origin_end_to_end():
    """Piilotetut tulokset ennustetaan ilman niitä: väli kattaa ja voittaa keskiarvon."""
    data = generate(SyntheticSpec(n_models=60, n_benchmarks=18, seed=7))
    with seed_repo(data) as repo:
        keys = repo.get_evaluation_keys()
        models = repo.get_model_origins()
        release = dict(models.select("model_id", "release_date").iter_rows())
        provider = dict(models.select("model_id", "provider").iter_rows())
        truth = repo.get_observation_matrix("overall", exclude_outliers=False)
        as_of = max(release.values())
        hidden = np.random.default_rng(1).random(keys.height) < 0.2
        seen = keys.filter(pl.Series(~hidden))["eval_id"].to_list()
        seen_pairs = set(keys.filter(pl.Series(~hidden)).select("model_id", "benchmark_id")
                         .iter_rows())  # fmt: skip
        g = rf.forward_origin(repo, seen, as_of, truth, release, provider, IRTConfig(anchors={}),
                              vcfg=ValidationConfig(folds=3))  # fmt: skip
    assert g.height > 10
    assert not seen_pairs & set(g.select("model_id", "benchmark_id").iter_rows())
    assert (g["p10"] <= g["p50"]).all() and (g["p50"] <= g["p90"]).all()
    s = rf.summarize(g, n_boot=100)
    assert s["rmse"]["p50"] < s["rmse"]["base_mean"]
    assert 0.6 < s["coverage"] <= 1.0
