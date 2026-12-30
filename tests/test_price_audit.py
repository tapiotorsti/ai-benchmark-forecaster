"""Hinta-auditointi: sovituspisteet ja lattiat vastaavat kustannusennustetta (synteettinen
data), ja taulukko priorisoi mallit oikein."""

from datetime import date

import polars as pl

from forecaster.models.forecaster import ForecastConfig, cost_forecast
from forecaster.models.price_audit import audit_level, audit_table
from tests.test_forecaster import AS_OF, cost_data

CFG = ForecastConfig(n_boot=50, seed=1)


def test_fit_points_match_cost_forecast():
    scores, prices = cost_data(halving=8.0)
    fc = cost_forecast(scores, prices, 0.0, CFG, AS_OF)
    lv = audit_level(scores, prices, "taso", 0.0, CFG, AS_OF, None, 12, n_draws=20)
    expected: dict[str, list[date]] = {}
    for p in fc["fit_points"]:
        expected.setdefault(p["model_id"], []).append(p["month"])
    assert lv.point == expected
    # Heikko malli ei ole tason sarjassa, mutta se on markkinan lattia (myös backtestissä)
    assert "weak" not in lv.point
    assert lv.floors["weak"] == "markkinan lattia"
    assert all(0 < s <= 1 for s in lv.boot_share.values())


def test_level_floor_model_identified():
    """Lähitason malli, joka on selvästi tason halvinta halvempi, on lähitason lattia."""
    scores, prices = cost_data(halving=12.0)
    scores = pl.concat([scores, pl.DataFrame(
        [("near", date(2025, 1, 1), 0.8, 0.05)],
        schema=scores.schema, orient="row")])  # fmt: skip
    prices = pl.concat([prices, pl.DataFrame(
        [(m, "near", 0.01) for m in prices["at"].unique().sort() if m >= date(2025, 1, 1)],
        schema=prices.schema, orient="row")])  # fmt: skip
    on = ForecastConfig(n_boot=50, seed=1, level_floor=True)
    lv = audit_level(scores, prices, "taso", 1.0, on, AS_OF, 1.0, 12, n_draws=0)
    assert lv.floors["near"].startswith("lähitason lattia")
    # Ilman level_flooria (kuten cost_forecast) lähimalli ei ole lattia
    off = audit_level(scores, prices, "taso", 1.0, CFG, AS_OF, 1.0, 12, n_draws=0)
    assert "near" not in off.floors


def test_audit_table_priorities():
    scores, prices = cost_data(halving=8.0)
    lv = audit_level(scores, prices, "taso", 0.0, CFG, AS_OF, None, 12, n_draws=20)
    t = audit_table([lv], {})
    p1 = t.filter(pl.col("priority") == 1)
    assert set(lv.point) | {"weak"} <= set(p1["model_id"])
    assert t["model_id"].n_unique() == t.height
    months = p1.filter(pl.col("model_id") != "weak")
    assert months["first_month"].null_count() == 0
    assert (months["first_month"] <= months["last_month"]).all()
