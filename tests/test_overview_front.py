"""Yleiskuvan yläosa – vastaus, menetelmän käyttöönotto ja tallennettu backtest (A35)."""

from datetime import date, datetime

import polars as pl
import pytest

from forecaster.dashboard.assessment import assessment, trend_at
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
        assert "4.00–5.60" not in text and "Malli Y" in text  # väli on mittarissa
        assert "Mid" in text and "Easy" not in text
    assert "12 kuukauden" in fi and " %" in fi and "paras havaittu 80 %" in fi
    assert "12 months from now" in en and "best observed 80%" in en and " %" not in en
    assert "Malli Y is within one standard error" in en


def test_headline_without_reference_or_leader():
    text = headline(FC, None, None, "en")
    assert text.startswith("The highest capability estimate so far is θ 3.00. The midpoint")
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


BAND = pl.DataFrame({"date": [date(2026, 12, 1), date(2027, 1, 1)], "trend_p50": [2.0, 3.0]})
AFC = FC | {"fit_start": date(2023, 1, 1), "n_frontier": 23, "model": "linear",
            "linear_slope_per_year": 1.7, "recent_slope_per_year": 2.2}  # fmt: skip


def test_trend_at_interpolates_between_months():
    assert trend_at(BAND, date(2026, 12, 1)) == 2.0
    assert trend_at(BAND, date(2026, 12, 16)) == pytest.approx(2.0 + 15 / 31)
    assert trend_at(BAND, date(2027, 2, 1)) is None


DAY = date(2026, 12, 1)
USED = pl.DataFrame({"model_id": ["old", "new"], "theta_se": [0.1, 0.3],
                     "release_date": [date(2025, 1, 1), date(2026, 11, 1)]})  # fmt: skip


def _texts(fc, it=None, lang="en", used=USED, domain="overall"):
    return assessment(fc, BAND, it, used, DAY, domain, lang)


def test_assessment_follows_the_numbers():
    """Suunnat (nopeampi/hitaampi, ylä-/alapuolella) ja luvut tulevat ennusteesta."""
    why, cav = _texts(AFC)
    assert "23 record-setting" in why[0] and "told apart from chance" in why[0]
    assert "combines fits" not in why[0]  # ei sovitusikkunoita
    assert "1.0 θ above the trend" in why[1] and "is therefore 1.8 θ" in why[1]
    assert "measurement error" not in why[1] and "latest record is from" not in why[1]
    assert "12 months from now" in why[2] and "θ 4.0–5.6" in why[2]
    assert len(cav) == 1 and "not included" in cav[0]

    piece = AFC | {"model": "piecewise", "fit_windows_months": [18, 24, 36],
                   "fit_window_starts": [date(2025, 6, 1), date(2024, 12, 1)]}  # fmt: skip
    pace = _texts(piece)[0][0]
    assert "faster (2.2)" in pace and "last 18 and 24 months" in pace
    assert "hitaampi (1.1)" in _texts(piece | {"recent_slope_per_year": 1.1}, lang="fi")[0][0]


def test_assessment_level_gap_noise_and_old_data():
    def level(cur, used=USED):
        return _texts(AFC | {"current_frontier_theta": cur}, lang="fi", used=used)[0][1]

    assert "alapuolella." in level(1.5)
    assert "alapuolella (ero on mittausvirheen rajoissa)" in level(1.8)
    assert "lähellä" in level(2.05)
    assert "Nousu" not in level(5.0)  # kärki jo ennusteen yläpuolella
    old = USED.with_columns(release_date=pl.Series([date(2025, 1, 1), date(2026, 2, 1)]))
    assert "2026-02-01" in level(1.5, old) and "puuttuvista tuloksista" in level(1.5, old)


def test_assessment_mentions_limit_and_bias_only_when_they_apply():
    it = {"ceiling": {"theta": 4.5, "name": "Mid"}, "current_beyond_ceiling": False,
          "beyond_ceiling_p50": [12, 18]}  # fmt: skip
    fc = AFC | {"selection_bias": {"status": "ok", "horizon_bias": {12: 0.2}}}
    cav = _texts(fc, it, domain="math")[1]
    assert "In 12 months" in cav[1] and "θ 4.5" in cav[1] and "(Mid)" in cav[1]
    assert "in this domain" in cav[1]
    assert "0.20 θ lower" in cav[2] and "4.60" in cav[2]
    it["beyond_ceiling_p50"] = []
    fc["selection_bias"]["horizon_bias"][12] = -0.27
    cav = _texts(fc, it)[1]
    assert len(cav) == 2 and "0.27 θ higher" in cav[1] and "5.07" in cav[1]
    fc["selection_bias"]["horizon_bias"][12] = 0.01
    assert len(_texts(fc, it)[1]) == 1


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
