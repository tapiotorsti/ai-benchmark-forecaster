"""Laatuportti (A39): estot, varoitukset ja niiden selitykset keksityillä kannan tiloilla."""

import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from forecaster import release_gate as g


def forecast(slope=2.0, p50=8.0):
    band = [p50 - 1, p50, p50 + 1]
    return {
        "slope_per_year": slope,
        "horizons": [{"months": 12, "prediction_p10_p50_p90": band}],
    }


def vintage(points):
    """points: {lähtöpäivä: {malli: osuma}}"""
    return {"origins": [{"cutoff": c, "points": [{"model_id": m, "vintage": {"inside": i}}
                                                 for m, i in ms.items()]}
                        for c, ms in points.items()]}  # fmt: skip


@pytest.fixture
def base():
    theta = {f"m{i}": (i / 10, 0.2) for i in range(40)}
    return g.Snapshot(
        run_id="r1", n_observations=1000, theta=theta, n_results=dict.fromkeys(theta, 12),
        benchmarks=frozenset({"t1", "t2"}), forecast_run="r1", forecast=forecast(),
        vintage=vintage({"2026-01": {"m38": True, "m39": True}, "2026-02": {"m39": True}}),
    )  # fmt: skip


def codes(findings, level=None):
    return {f.code for f in findings if level in (None, f.level)}


def test_no_change_no_findings(base):
    assert g.compare(base, base) == []
    assert g.check_state(base, {"m0": 0.0}, 0.99) == []


def test_blocks(base):
    shifted = replace(base, theta={m: (t + 0.15, s) for m, (t, s) in base.theta.items()})
    assert codes(g.compare(base, shifted), "block") == {"gate_scale_shift"}
    fewer = replace(base, theta=dict(list(base.theta.items())[3:]), n_observations=900)
    assert codes(g.compare(base, fewer), "block") == {"gate_models_lost", "gate_observations_lost"}
    jump = replace(base, forecast=forecast(slope=2.6, p50=9.5))
    assert codes(g.compare(base, jump), "block") == {"gate_slope", "gate_p50"}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"theta": {"m0": (float("nan"), 0.1)}}, "gate_theta_invalid"),
        ({"theta": {"m0": (0.5, 0.1)}}, "gate_anchor"),
        ({"theta": {"m1": (0.5, 0.1)}}, "gate_anchor"),
        ({"forecast": {}}, "gate_forecast_invalid"),
        ({"forecast": forecast(p50=float("nan"))}, "gate_forecast_invalid"),
        ({"forecast_run": "r0"}, "gate_forecast_stale"),
    ],
)
def test_invalid_state_blocks(base, change, code):
    assert code in codes(g.check_state(replace(base, **change), {"m0": 0.0}, 0.99), "block")


def test_crossed_quantiles_and_eci(base):
    bad = forecast()
    bad["horizons"][0]["prediction_p10_p50_p90"] = [9, 8, 10]
    found = g.check_state(replace(base, forecast=bad), {}, 0.9)
    assert codes(found, "block") == {"gate_forecast_invalid", "gate_eci"}
    assert codes(g.check_state(base, {}, float("nan")), "block") == {"gate_eci"}
    assert codes(g.check_state(base, {}, None)) == {"gate_eci_missing"}


def test_moderate_changes_only_warn(base):
    new = replace(base, forecast=forecast(slope=2.2, p50=8.5),
                  theta=base.theta | {"m5": (0.95, 0.2), "m6": (1.6, 1.5)})  # fmt: skip
    found = g.compare(base, new)
    assert codes(found, "block") == set()
    assert codes(found, "warn") == {"gate_slope", "gate_p50", "gate_model_shift"}
    shift = next(f for f in found if f.code == "gate_model_shift")
    assert "m5 +0.45" in shift.message and "m6" not in shift.message  # m6: SE yli rajan


def test_coverage_drop_is_explained(base):
    """Hyväksymiskriteeri: 22.12.2026 kaltainen osuvuuden lasku hälyttää ja selittyy."""
    new = replace(
        base, run_id="r2", n_observations=1055, benchmarks=base.benchmarks | {"t3"},
        theta=base.theta | {"new-top": (6.4, 0.3)}, n_results=base.n_results | {"new-top": 5},
        vintage=vintage({"2026-01": {"m39": True, "new-top": False}, "2026-02": {"m39": False}}),
    )  # fmt: skip
    found = {f.code: f for f in g.compare(base, new)}
    assert set(found) == {"gate_new_leader", "gate_thin_top_model", "gate_coverage"}
    assert all(f.level == "warn" for f in found.values())
    msg = found["gate_coverage"].message
    assert "1.00 → 0.25" in msg
    assert "uusia arvioituja malleja new-top (ilman niitä osuvuus 0.50)" in msg
    assert "ei enää arvioitavana m38" in msg and "osuma vaihtui malleilla m39" in msg
    assert "1 uutta testiä (t3)" in msg and "+55" in msg
    # Seuraavassa ajossa sama tila on jo vertailukohta: ei toistuvaa varoitusta
    assert g.compare(new, new) == []


def test_missing_vintage_is_not_compared(base):
    """Puuttuva backtest ei saa jäädä huomaamatta kummallakaan puolella."""
    without = replace(base, vintage=None)
    for old, new in ((base, without), (without, base)):
        assert codes(g.compare(old, new), "warn") == {"gate_coverage_missing"}


def test_changed_points_of_known_models_are_explained(base):
    new = replace(base, vintage=vintage({"2026-01": {"m39": True}, "2026-02": {"m39": True},
                                         "2026-03": {"m39": False}}))  # fmt: skip
    (f,) = g.compare(base, new)
    assert f.code == "gate_coverage" and "uusia pisteitä m39 2026-03" in f.message


def test_only_real_changes_can_be_accepted(base):
    def block(code):
        return g.Finding("block", code, "")

    assert g.exit_code([g.Finding("warn", "gate_new_leader", "")]) == 0
    assert g.exit_code([block("gate_slope"), block("gate_eci")]) == g.EXIT_ACCEPTABLE
    assert g.exit_code([block("gate_slope"), block("gate_anchor")]) == g.EXIT_BROKEN
    script = (Path(__file__).parents[1] / "scripts" / "publish_public.py").read_text("utf-8")
    assert f"GATE_ACCEPTABLE = {g.EXIT_ACCEPTABLE} " in script


def test_published_snapshot_needs_the_branch(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    from forecaster.config import get_paths

    with pytest.raises(RuntimeError):
        g.published_snapshot(get_paths(tmp_path))
