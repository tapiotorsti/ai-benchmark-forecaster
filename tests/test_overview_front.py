"""Yleiskuvan yläosa – vastaus, menetelmän käyttöönotto ja tallennettu backtest (A35)."""

from datetime import date, datetime

import polars as pl
import pytest

from forecaster.dashboard.data import frontier_leader, headline, method_in_use_since
from forecaster.db.repository import Repository
from forecaster.models.interpret import interpret_forecast
from tests.test_interpret import PARAMS

FC = {
    "current_frontier_theta": 3.0,
    "slope_per_year": 1.8,
    "frontier_models": ["old", "new"],
    "horizons": [
        {"months": 6, "prediction_p10_p50_p90": [3.2, 3.9, 4.5]},
        {"months": 12, "prediction_p10_p50_p90": [4.0, 4.8, 5.6]},
    ],
}


def test_headline_uses_12_month_horizon_and_first_informative_reference():
    """Kyllääntynyt testi (Easy) ohitetaan; Mid on ensimmäinen käyttökelpoinen."""
    it = interpret_forecast(FC["horizons"], 3.0, PARAMS, ["easy", "mid"], k=2.0)
    leader = {"name": "Malli X", "se": 0.25, "close": ["Malli Y"]}
    fi = headline(FC, leader, it, "fi")
    en = headline(FC, leader, it, "en")
    for text in (fi, en):
        assert "**Malli X** (θ 3.00 ± 0.25)" in text and "θ 4.80" in text
        assert "4.00–5.60" in text and "Malli Y" in text
        assert "Mid" in text and "Easy" not in text
    assert "12 kuukauden" in fi and " %" in fi and "paras havaittu 80 %" in fi
    assert "in 12 months" in en and "best observed 80%" in en and " %" not in en
    assert "Malli Y is within one standard error" in en


def test_headline_without_reference_or_leader():
    text = headline(FC, None, None, "en")
    assert text.startswith("The highest capability estimate so far is θ 3.00. At the")
    assert "reference benchmark" not in text


def test_frontier_leader_lists_models_within_one_se():
    """Kärjen lähellä olevat mallit (SE-suodatus kuten ennusteessa, A18)."""
    scores = pl.DataFrame({
        "model_id": ["old", "new", "near", "noisy", "far"],
        "display_name": ["Old", "New", "Near", "Noisy", "Far"],
        "theta": [2.0, 3.0, 2.8, 2.9, 2.5],
        "theta_se": [0.1, 0.25, 0.2, 1.5, 0.1],
    })  # fmt: skip
    assert frontier_leader(FC, scores) == {"name": "New", "se": 0.25, "close": ["Near"]}
    assert frontier_leader({"frontier_models": []}, scores) is None
    assert frontier_leader({"frontier_models": ["gone"]}, scores) is None


def test_method_in_use_since_first_forecast_of_version():
    hist = [
        {"created_at": datetime(2026, 11, 19, 8), "result": {}},
        {"created_at": datetime(2026, 11, 24, 9), "result": {"method_version": "1"}},
        {"created_at": datetime(2026, 12, 1, 9), "result": {"method_version": "1"}},
    ]
    assert method_in_use_since(hist, "1") == date(2026, 11, 24)
    assert method_in_use_since(hist, "2") is None


@pytest.fixture
def repo():
    r = Repository.connect(":memory:")
    r.init_db()
    yield r
    r.close()


def test_vintage_backtest_saved_separately_from_weekly_forecasts(repo):
    """Backtest ei korvaa uusinta viikkoennustetta, ja vain uusin backtest säilyy."""
    repo.save_forecast("fc_1:capability", None, "capability", {}, {"x": 1})
    repo.save_vintage_backtest(None, {"n_boot": 10}, {"vintage": {"n_origins": 3}})
    repo.save_vintage_backtest(None, {"n_boot": 20}, {"vintage": {"n_origins": 4}})
    assert repo.get_latest_forecasts() == {"capability": {"x": 1}}
    vb = repo.get_latest_vintage_backtest()
    assert vb["params"] == {"n_boot": 20} and vb["result"]["vintage"]["n_origins"] == 4
    n = repo._one("SELECT count(*) FROM forecast_runs WHERE kind = 'backtest_vintage'")
    assert n == (1,)


def test_no_vintage_backtest(repo):
    assert repo.get_latest_vintage_backtest() is None
