"""Pistekirja (A41): ratkeaminen ennustekirjasta, tunnusluvut ja hutien selitykset."""

from datetime import date

import pytest

from forecaster.dashboard import scorecard as page
from forecaster.models import scorecard as sc


def _row(model, y, *, test="t", day="2026-01-01", p50=0.5, half=0.1, base=0.2):
    return {"model_id": model, "benchmark_id": test, "date": day, "resolved": "2026-02-01",
            "p10": p50 - half, "p50": p50, "p90": p50 + half, "y": y, "base": base}  # fmt: skip


def _entry(day, band, created, **extra):
    return {"as_of": day, "data_date": day, "created_at_utc": created, "method_version": "R1b",
            "forecasts": {"m": {"t": band}}} | extra  # fmt: skip


def test_resolve_uses_first_forecast_and_later_result():
    base = {"test_mean": {"t": 0.4}, "provider_previous": {"m": {"t": 0.45}}}
    entries = [
        _entry("2026-01-08", [0.6, 0.7, 0.8], "2026-01-08T09:00:00Z"),
        _entry("2026-01-01", [0.4, 0.5, 0.6], "2026-01-01T09:00:00Z"),
        _entry("2026-01-01", [0.0, 0.1, 0.2], "2026-01-01T12:00:00Z", baselines=base),
    ]
    (r,) = sc.resolve(entries, {("m", "t"): (date(2026, 1, 15), 0.55)})
    assert (r["p50"], r["y"], r["date"], r["resolved"]) == (0.5, 0.55, "2026-01-01", "2026-01-15")
    assert (r["base"], r["base_prev"]) == (0.4, 0.45)  # saman datapaketin toisesta tiedostosta
    # tulos oli jo siinä paketissa, josta ennuste tehtiin, tai sitä ei ole vielä
    assert sc.resolve(entries, {("m", "t"): (date(2026, 1, 1), 0.55)}) == []
    assert sc.resolve(entries, {}) == []


def test_accuracy_by_hand():
    rows = sc.frame([_row("a", 0.5), _row("a", 0.5, test="u"), _row("b", 0.9)])
    a = sc.accuracy(rows)
    assert a["coverage"] == pytest.approx(2 / 3) and a["n_models"] == 2
    assert a["error"] == pytest.approx(0.4 / 3)
    assert a["base_error"] == pytest.approx((0.3 + 0.3 + 0.7) / 3)
    assert a["coverage_ci"] is None and a["gain_ci"] is None  # liian vähän malleja
    by_model = sc.accuracy(rows, group="model_id")
    assert by_model["coverage"] == pytest.approx(0.5) and by_model["bias"] == pytest.approx(0.2)
    assert sc.accuracy(rows, squared=True)["error"] == pytest.approx((0.16 / 3) ** 0.5)
    assert sc.accuracy(rows.clear()) is None


def test_accuracy_interval_is_clustered_by_model():
    """Sata saman mallin tulosta ei kavenna väliä kuin yksi malli."""
    few = [_row(f"m{i}", 0.5 if i < 4 else 0.9) for i in range(6)]
    many = [_row(f"m{i}", 0.5 if i < 4 else 0.9, test=f"t{k}") for i in range(6) for k in range(50)]
    a, b = sc.accuracy(sc.frame(few)), sc.accuracy(sc.frame(many))
    assert a["coverage_ci"] == b["coverage_ci"] and a["coverage_ci"][0] < 0.5
    assert a["gain"] == pytest.approx(b["gain"])


def test_cross_widens_interval_when_a_test_misses():
    """Kun kaikki hudit ovat yhdessä testissä, otanta testeistä leventää väliä."""
    rows = sc.frame([_row(f"m{i}", 0.9 if k == 0 else 0.5, test=f"t{k}")
                     for i in range(20) for k in range(5)])  # fmt: skip
    one, two = sc.accuracy(rows), sc.accuracy(rows, cross="benchmark_id")
    assert one["coverage"] == two["coverage"] == pytest.approx(0.8)
    assert one["coverage_ci"] == pytest.approx(sc.exact_interval(0.8, 20))
    assert two["coverage_ci"][0] < one["coverage_ci"][0] and two["coverage_ci"][1] > 0.95


def test_grouping_keeps_bootstrap_multiplicity():
    """Yksi rivi per malli: ryhmittely ei saa muuttaa mitään (katselmointi A41)."""
    rows = sc.frame([_row(f"m{i:02}", 0.5 if i < 14 else 0.9) for i in range(20)])
    a, b = sc.accuracy(rows), sc.accuracy(rows, group="model_id")
    assert a["gain_ci"] == pytest.approx(b["gain_ci"])
    assert a["coverage_ci"] == pytest.approx(b["coverage_ci"])


def test_all_hits_do_not_prove_too_wide_intervals():
    a = sc.accuracy(sc.frame([_row(f"m{i}", 0.5) for i in range(5)]))
    assert a["coverage_ci"] == pytest.approx([0.05 ** (1 / 5), 1.0]) and a["gain_ci"] is None
    assert "does not differ detectably" in page.verdict(a, "en")
    assert sc.exact_interval(0.0, 5) == (0.0, pytest.approx(1 - 0.05 ** (1 / 5)))


def test_shift_adjusted_outcomes():
    rows = sc.frame([_row("a", 0.65) | {"shift": 0.1}, _row("b", 0.5)])
    out = sc.shift_adjusted(rows)
    assert rows["inside"].to_list() == [False, True] and out["inside"].to_list() == [True, True]
    assert out["error"].to_list() == pytest.approx([0.05, 0.0])


def test_missing_baseline_is_left_out_of_error_comparison():
    a = sc.accuracy(sc.frame([_row("a", 0.5), _row("b", 0.9, base=None)]))
    assert a["error"] == pytest.approx(0.0) and a["base_error"] == pytest.approx(0.3)
    assert a["coverage"] == 0.5
    none = sc.accuracy(sc.frame([_row("a", 0.5, base=None)]))
    assert none["base_error"] is None and none["coverage"] == 1.0


def test_frontier_and_vintage_rows():
    cal = {"pairs": [{"model_id": "a", "forecast_date": date(2026, 1, 1), "date": "2026-02-01",
                      "prediction_p10_p50_p90": [1.0, 2.0, 3.0], "theta": 3.5,
                      "error": 1.5, "error_shift_adjusted": 1.2,
                      "frontier_at_forecast": 1.5, "method_version": "1"}]}  # fmt: skip
    r = sc.frontier_rows(cal).row(0, named=True)
    assert not r["inside"] and r["outside"] == 0.5 and r["error"] == 1.5 and r["base"] == 1.5
    assert r["shift"] == pytest.approx(0.3)
    point = {"model_id": "a", "date": "2026-02-01", "theta": 2.0, "vintage": {"band": [1, 2, 3]}}
    vb = {"origins": [{"status": "fit_failed"}, {"status": "ok", "cutoff": "2026-01-01",
                      "vintage_frontier_theta": 1.0, "points": [point]}]}  # fmt: skip
    v = sc.vintage_rows(vb)
    assert v.height == 1 and v["inside"][0] and v["base"][0] == 1.0
    assert sc.frontier_rows({}).is_empty() and sc.vintage_rows({}).is_empty()


def _named(rows):
    return page.named(sc.frame(rows), {}, {})


def test_frontier_misses_compare_with_measurement_error():
    # a: ensimmäinen ennuste osui, myöhempi ei → huti näkyy silti
    rows = _named([_row("a", 0.55), _row("a", 0.8, day="2026-01-08"), _row("b", 0.1)])
    assert page.per_model(rows)["label"].to_list() == ["a (1/2)", "b (0/1)"]
    a, b = sorted(page.frontier_misses(rows, {"a": 0.3, "b": 0.05}, "en"))
    assert "above the interval" in a and "may be enough" in a and "1/2 forecasts hit" in a
    assert "below the interval" in b and "larger than the standard error" in b


def test_test_misses_report_shared_deviation():
    rows = [_row("a", 0.9), *[_row("a", 0.58, test=f"u{i}") for i in range(3)], _row("b", 0.5)]
    (text,) = page.test_misses(_named(rows), "en")
    assert "a – t" in text and "the model's other scores were on average 8" in text
    assert "this test" not in text  # vain yksi muu tulos testissä
    rows = [_row("a", 0.9), *[_row("a", 0.42, test=f"u{i}") for i in range(3)]]
    fi = page.test_misses(_named(rows), "fi")[0]
    assert "Ei selvää samansuuntaista poikkeamaa: mallin muut" in fi
    assert "too few other results" in page.test_misses(_named([_row("a", 0.9)]), "en")[0]


def test_verdict_follows_interval():
    def text(ci):
        return page.verdict({"coverage_ci": ci, "n_models": 9}, "en")

    assert "detectably" in text([0.7, 0.88]) and "large" not in text([0.7, 0.88])
    assert "uncertainty is large" in text([0.5, 0.95])
    assert "too narrow" in text([0.4, 0.7]) and "too wide" in text([0.85, 1.0])
    assert "9 models" in text(None)
