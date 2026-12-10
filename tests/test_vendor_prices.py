"""Oma hintakanta ('vendor'): YAML-tiedostot → model_prices, validointi ja etusija
muihin hintalähteisiin nähden. Fixture on keksittyä dataa."""

import shutil
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from forecaster.config import VendorPrice, load_vendor_prices
from forecaster.ingest import llm_prices, vendor_prices
from tests.test_ingest import FIXTURES, env, run_epoch  # noqa: F401  (env on fixture)

DATES = [date(2024, 1, 1), date(2024, 3, 1), date(2024, 7, 1)]


def _install(paths, src: Path = FIXTURES / "vendor_prices") -> None:
    dst = paths.config_dir / "vendor_prices"
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)


def test_ingest_rows_and_report(env):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    _install(paths)
    report = vendor_prices.ingest(repo, paths)
    assert report.rows_fetched == 3
    assert report.rows_upserted == 2
    assert report.unknown_aliases == ["mystery-model"]
    assert any("1 riviä tarkistamatta" in n for n in report.notes)
    rows = repo._pl(
        "SELECT valid_from, blended_cost_per_1m AS b FROM model_prices "
        "WHERE source_name = 'vendor' ORDER BY valid_from"
    )
    # Ensimmäinen rivi ilman valid_fromia → julkaisupäivä; blended = (3·in + out)/4
    assert rows["b"].to_list() == pytest.approx([2.5, 1.25])
    assert rows["valid_from"][1] == date(2024, 5, 1)


def test_ingest_is_idempotent_and_replaces(env):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    _install(paths)
    vendor_prices.ingest(repo, paths)
    vendor_prices.ingest(repo, paths)
    n = repo._one("SELECT count(*) FROM model_prices WHERE source_name = 'vendor'")[0]
    assert n == 2
    # Poistettu tiedosto poistaa myös rivit
    shutil.rmtree(paths.config_dir / "vendor_prices")
    vendor_prices.ingest(repo, paths)
    n = repo._one("SELECT count(*) FROM model_prices WHERE source_name = 'vendor'")[0]
    assert n == 0


def test_duplicate_model_date_fails(env, tmp_path):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    src = tmp_path / "dup"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Acme\nprices:\n"
        "  - {model_id: model-a, input: 1, output: 1, valid_from: 2024-05-01,"
        " source: 'https://example.com/a'}\n",
        encoding="utf-8",
    )
    (src / "b.yaml").write_text(
        "provider: Host\nprices:\n"
        "  - {model_id: model-a, input: 2, output: 2, valid_from: 2024-05-01,"
        " source: 'https://example.com/b'}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    with pytest.raises(ValueError, match="kahdesti"):
        vendor_prices.ingest(repo, paths)
    assert repo._one("SELECT count(*) FROM model_prices WHERE source_name = 'vendor'")[0] == 0


def test_validation():
    ok = {
        "model_id": "m",
        "input": 1,
        "output": 2,
        "source": "https://example.com",
        "valid_from": "2026-12-01",
    }
    assert VendorPrice.model_validate(ok).status == "unverified"
    with pytest.raises(ValidationError):  # tarkistettu vaatii päivän
        VendorPrice.model_validate({**ok, "status": "verified"})
    with pytest.raises(ValidationError):  # lähde on URL
        VendorPrice.model_validate({**ok, "source": "muistista"})
    with pytest.raises(ValidationError):  # tuntematon kenttä
        VendorPrice.model_validate({**ok, "price": 3})
    with pytest.raises(ValidationError):
        VendorPrice.model_validate({**ok, "input": -1})
    # Alkupäivä pakollinen, paitsi julkaisuhinnalle; ei molempia
    assert VendorPrice.model_validate({**ok, "valid_from": None, "launch": True}).launch
    with pytest.raises(ValidationError):
        VendorPrice.model_validate({**ok, "valid_from": None})
    with pytest.raises(ValidationError):
        VendorPrice.model_validate({**ok, "launch": True})


def test_repo_config_files_validate():
    """Oikeat config/vendor_prices/*.yaml-tiedostot ovat kelvollisia."""
    load_vendor_prices()


def test_vendor_overrides_other_sources(env):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    llm_prices.ingest(repo, paths, FIXTURES / "llm_prices" / "historical-v1.json")
    before = repo.get_price_at_dates(DATES).filter(model_id="model-a").sort("at")
    assert before["blended"].to_list() == pytest.approx([6.0, 2.0])

    _install(paths)
    vendor_prices.ingest(repo, paths)
    a = repo.get_price_at_dates(DATES).filter(model_id="model-a").sort("at")
    assert a["at"].to_list() == [date(2024, 3, 1), date(2024, 7, 1)]
    assert a["blended"].to_list() == pytest.approx([2.5, 1.25])

    # sources-suodatin: vain llm_prices → vanhat hinnat, vain vendor → omat
    only_llm = repo.get_price_at_dates(DATES, sources=("llm_prices",))
    assert only_llm.filter(model_id="model-a")["blended"].to_list() == pytest.approx([6.0, 2.0])
    only_vendor = repo.get_price_at_dates(DATES, sources=("vendor",))
    assert set(only_vendor["model_id"]) == {"model-a"}


def test_override_starts_at_first_own_date(env, tmp_path):  # noqa: F811
    """Pelkkä myöhempi oma hinta ei pyyhi historiaa: aiemmat kuukaudet muista lähteistä."""
    paths, repo = env
    run_epoch(env)
    llm_prices.ingest(repo, paths, FIXTURES / "llm_prices" / "historical-v1.json")
    src = tmp_path / "late"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Acme\nprices:\n"
        "  - {model_id: model-a, input: 1, output: 2, valid_from: 2024-05-01,"
        " source: 'https://example.com/a'}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    report = vendor_prices.ingest(repo, paths)
    a = repo.get_price_at_dates(DATES).filter(model_id="model-a").sort("at")
    assert a["blended"].to_list() == pytest.approx([6.0, 1.25])  # 3.1. llm_prices, 7.1. oma
    # Oma 1.25 vs. llm_prices 6.0 samana päivänä → muistiinpano
    assert any("poikkeaa muista lähteistä: model-a 2024-05-01" in n for n in report.notes)
