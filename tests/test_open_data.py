"""Avoin data (A48): taulut, sarakkeet ja datakortti ilman verkkoa."""

import json
import shutil
from dataclasses import replace
from datetime import UTC, date, datetime

import polars as pl
import pytest
import yaml
from test_dashboard import project, synth  # noqa: F401  (fixturet)

from forecaster import front_site, ledger, open_data
from forecaster.config import get_paths
from forecaster.models.scorecard import frame

# Julkinen rajapinta: sarakkeita saa lisätä, mutta vanhoja ei poisteta eikä nimetä uudelleen
COLUMNS = {
    "models": "model_id display_name provider release_date is_open_weights theta theta_se "
    "forecast_theta_se rank_low rank_high n_tests n_areas is_scale_anchor irt_run_id as_of",
    "tests": "benchmark_id name area release_date difficulty_b discrimination_a guessing_floor_c "
    "n_models irt_run_id as_of",
    "capability_forecasts": "forecast_id ledger_file as_of created_at_utc recorded_afterwards "
    "method_version irt_run_id target_date quantity p10 p50 p90",
    "test_result_forecasts": "forecast_id ledger_file as_of created_at_utc recorded_afterwards "
    "method_version irt_run_id data_date model_id benchmark_id p10 p50 p90",
    "scorecard": "forecast_type model_id benchmark_id method_version forecast_date resolved_date "
    "p10 p50 p90 outcome baseline inside_range",
    "prices": "model_id seller is_third_party_host valid_from ended input_usd_per_1m "
    "output_usd_per_1m is_launch_price verified checked source_url archive_url",
    "price_retirements": "model_id retired verified checked source_url",
}
NOW = datetime(2026, 12, 23, tzinfo=UTC)


def point(day):
    return {"date": day, "trend_p10_p50_p90": [1, 2, 3], "prediction_p10_p50_p90": [0, 2, 4]}


def write_ledger(folder):
    head = {"forecast_id": "x", "method_version": "1", "irt_run": {"run_id": "irt"}}
    entries = {
        "forecasts/20261110T080000Z_a.json": head
        | {"as_of": "2026-11-10", "created_at_utc": "2026-11-10T08:00:00Z",
           "forecast": {"horizons": [point("2027-05-10")]}},
        "forecasts/20261222T200000Z_b.json": head
        | {"as_of": "2026-12-22", "created_at_utc": "2026-12-22T20:00:00Z",
           "forecast": {"horizons": [point("2027-06-22")],
                        "monthly": [point("2027-01-22"), point("2027-06-22")]}},
        "results/20261222T210000Z.json": head
        | {"as_of": "2026-12-22", "created_at_utc": "2026-12-22T21:00:00Z",
           "forecasts": {"m": {"t1": [0.1, 0.2, 0.3], "t2": [0.4, 0.5, 0.6]}}},
    }  # fmt: skip
    folder.mkdir(parents=True)
    ledger.append_entries(folder, entries, NOW)


def with_config(source, root):
    shutil.copytree(source.config_dir, root / "config")
    return get_paths(root)


@pytest.fixture(scope="module")
def built(project, tmp_path_factory):  # noqa: F811
    root = tmp_path_factory.mktemp("open")
    source = get_paths(project["root"])
    d = front_site.load(source, date.today(), project["db"])
    done = {"model_id": "m", "date": "2026-12-22", "resolved": "2026-12-29", "p10": 0.1,
            "p50": 0.2, "p90": 0.3, "y": 0.4, "base": 0.1, "method_version": "R1b"}  # fmt: skip
    d = replace(d, resolved_rows=frame([done | {"benchmark_id": "t1"}]))
    paths = with_config(source, root)
    write_ledger(paths.data_dir / "forecast_ledger")
    return paths, d, open_data.build(paths, d)


def test_columns_are_a_stable_interface(built):
    _, _, tables = built
    assert list(tables) == list(COLUMNS)
    for name, columns in COLUMNS.items():
        assert set(columns.split()) <= set(tables[name].columns), name
        assert tables[name].height or name == "scorecard"


def test_models_match_the_site(built):
    _, d, tables = built
    m = tables["models"]
    assert m.height == d.ranked.height and m["theta"].is_sorted(descending=True)
    assert set(m.filter("is_scale_anchor")["model_id"]) == set(d.fixed)
    # Ilman varovaista arviota sarake jää tyhjäksi eikä näytä ennusteen keskivirhettä
    assert (m["theta_se"].null_count() < m.height) == d.cautious
    plain = open_data.models(replace(d, cautious=False))
    assert plain["theta_se"].null_count() == m.height
    low, high = m["rank_low"].drop_nulls(), m["rank_high"].drop_nulls()
    assert len(low) and (low <= high).all()


def test_forecasts_come_from_the_ledger(built):
    _, _, tables = built
    f = tables["capability_forecasts"]
    # Horisontti ja sama kuukausi eivät tuota kahta riviä
    assert f.height == 2 * (1 + 2) and not f.is_duplicated().any()
    late = dict(f.select("ledger_file", "recorded_afterwards").unique().iter_rows())
    assert late == {"forecasts/20261110T080000Z_a.json": True,
                    "forecasts/20261222T200000Z_b.json": False}  # fmt: skip
    r = tables["test_result_forecasts"]
    assert r.select("model_id", "benchmark_id", "p90").rows() == [
        ("m", "t1", 0.3),
        ("m", "t2", 0.6),
    ]
    [s] = tables["scorecard"].filter(forecast_type="test_result").to_dicts()
    assert s["outcome"] == 0.4 and s["inside_range"] is False


def test_changed_or_missing_ledger_stops_the_build(built, tmp_path):
    paths, d, _ = built
    other = with_config(paths, tmp_path)
    with pytest.raises(RuntimeError, match="Ennustekirja puuttuu"):
        open_data.build(other, d)
    folder = other.data_dir / "forecast_ledger"
    write_ledger(folder)
    (folder / "results/20261222T210000Z.json").write_text(json.dumps({}))
    with pytest.raises(ledger.LedgerError):
        open_data.build(other, d)


def test_unlicensed_price_source_stops_the_build(built):
    paths, d, _ = built
    bad = d.ranked.with_columns(provider=pl.lit("via OpenRouter"))
    with pytest.raises(ValueError, match="openrouter"):
        open_data.build(paths, replace(d, ranked=bad))


def test_only_capability_estimates_are_published(built, tmp_path):
    """Muut taulut, myös pistekirjan testitulokset, eivät ole ladattavissa (päätös 2027-01-02)."""
    _, _, tables = built
    open_data.write(tables, tmp_path)
    files = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert files == {"data/models.parquet", "README.md", "LICENSE"}
    assert pl.read_parquet(tmp_path / "data/models.parquet").equals(tables["models"])
    text = (tmp_path / "README.md").read_text(encoding="utf-8")
    meta = yaml.safe_load(text.split("---")[1])
    assert [c["config_name"] for c in meta["configs"]] == ["models"]
    assert "{{AI Capability Forecast}}" in text and "{configs}" not in text
