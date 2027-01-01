"""Arena-koe (A54): kohdistus, tunnusluku ja päätössääntö keksityllä datalla."""

import importlib.util
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "arena_comparison.py"
spec = importlib.util.spec_from_file_location("arena_comparison", SCRIPT)
arena = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arena)


def test_names_match_exactly_or_without_the_mode():
    known = {arena.key(x): x for x in ("gpt-5", "gpt-5-mini", "command-r", "o3-mini")}
    assert arena.match("GPT-5 (High)", known) == "gpt-5"
    assert arena.match("GPT-5 mini (xHigh)", known) == "gpt-5-mini"
    assert arena.match("o3-mini", known) == "o3-mini"
    assert arena.match("GPT-5 Turbo", known) is None
    assert arena.match("GPT-5 (20260101)", known) is None
    assert arena.match("Command R+", known) is None  # plusmerkki ei saa kadota
    assert arena.match("o3 (2025-04-16)", known) == "o3"  # käsin kohdistettu


def test_most_votes_wins_not_best_rating():
    d = pl.DataFrame({"model_name": ["a", "b"], "model_id": ["m", "m"],
                      "vote_count": [5000, 2000], "rating": [1400.0, 1500.0]})  # fmt: skip
    assert arena.one_row_per_model(d)["model_name"].to_list() == ["a"]


def test_partial_spearman_removes_the_common_trend():
    rng = np.random.default_rng(1)
    day = rng.uniform(0, 4, 3000)
    a, b = (2 * day + rng.normal(size=3000) for _ in range(2))
    assert np.corrcoef(a, b)[0, 1] > 0.7
    assert abs(arena.partial_spearman(a, b, day)) < 0.1
    assert arena.partial_spearman(a, a, day) == pytest.approx(1)


def test_verdict_needs_the_whole_interval():
    assert arena.verdict(0.31, 0.8) == "supports"
    assert arena.verdict(0.1, 0.29) == "does_not_support"
    assert arena.verdict(0.2, 0.6) == "unclear"


def test_pairs_skip_overlap_and_distant_releases():
    days = [date(2026, 1, 1), date(2026, 2, 1), date(2024, 1, 1)]
    assert arena.pair_agreement([2, 1, 0], [1500, 1400, 1300], [5, 5, 5], days) == (1, 1)
    assert arena.pair_agreement([2, 1, 0], [1500, 1400, 1300], [60, 60, 5], days) == (0, 0)
    same_day = [date(2026, 1, 1)] * 2
    assert arena.pair_agreement([2, 1], [1500, 1400], [5, 5], same_day) == (0, 0)


def test_bootstrap_draws_companies_not_models():
    """Kun valmistaja määrää tason, valmistajittain poimittu väli on selvästi leveämpi."""
    rng = np.random.default_rng(3)
    groups = np.repeat(np.arange(12), 15)
    a, b = (rng.normal(size=12)[groups] + 0.3 * rng.normal(size=180) for _ in range(2))
    day = rng.uniform(0, 4, 180)
    by_company = arena.interval(a, b, day, groups, 400, 1)
    by_model = arena.interval(a, b, day, np.arange(180), 400, 1)
    assert by_company[1] - by_company[0] > 2 * (by_model[1] - by_model[0])


def test_same_company_is_one_group():
    assert arena.company("Google") == arena.company("Google DeepMind,Google") == "Google DeepMind"
    assert arena.company("Microsoft Research") == "Microsoft"


def test_compare_finds_agreement_and_the_odd_model(monkeypatch):
    monkeypatch.setattr(arena, "N_BOOT", 200)
    rng = np.random.default_rng(2)
    n = 120
    day = np.sort(rng.integers(0, 1200, n))
    theta = day / 300 + rng.normal(size=n)
    rating = 1200 + 60 * theta + rng.normal(size=n) * 15
    rating[7] += 300
    d = pl.DataFrame({
        "model_id": [f"m{i}" for i in range(n)], "provider": [f"p{i % 15}" for i in range(n)],
        "release_date": [date(2023, 1, 1) + timedelta(days=int(x)) for x in day],
        "theta": theta, "rating": rating, "rating_lower": rating - 5, "rating_upper": rating + 5,
    })  # fmt: skip
    out = arena.compare(d)
    assert out["verdict"] == "supports" and out["n_providers"] == 15
    assert out["far_from_line"][-1]["model_id"] == "m7" and out["far_from_line"][-1]["z"] > 2
    assert out["pairs_same_order"] / out["pairs"] > 0.9


def test_published_result_can_be_recomputed():
    """Julkaistu tiedosto riittää tuloksen toistamiseen, ja tekstien luvut tulevat siitä."""
    from forecaster.dashboard import arena as page

    saved = page.result()
    d = pl.DataFrame(saved["models"]).with_columns(pl.col("release_date").str.to_date())
    again = arena.compare(d)
    for name, value in saved["main"].items():
        if isinstance(value, float) or name == "interval":
            assert again[name] == pytest.approx(value, abs=0.002), name
        elif name != "far_from_line":
            assert again[name] == value, name
    rows = page.models()
    assert set(rows.filter("far")["model_id"]) == {
        r["model_id"] for r in saved["main"]["far_from_line"]
    }
    for lang, figures in (("fi", ("0,68", "0,57–0,77", "81 %", "66 %")),
                          ("en", ("0.68", "0.57–0.77", "81%", "66%"))):  # fmt: skip
        text = " ".join(page.paragraphs(lang))
        assert all(f in text for f in figures), text
