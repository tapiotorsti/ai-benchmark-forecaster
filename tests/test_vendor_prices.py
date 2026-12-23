"""Oma hintakanta ('vendor'): YAML-tiedostot → model_prices, validointi ja etusija
muihin hintalähteisiin nähden. Fixture on keksittyä dataa."""

import shutil
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from forecaster.config import VendorPrice, load_vendor_prices
from forecaster.db.repository import OWN_PRICE_SOURCES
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


def test_retirement_drops_model_from_series(env, tmp_path):  # noqa: F811
    """Poistumispäivästä alkaen malli puuttuu hintasarjasta kaikista lähteistä."""
    paths, repo = env
    run_epoch(env)
    llm_prices.ingest(repo, paths, FIXTURES / "llm_prices" / "historical-v1.json")
    src = tmp_path / "ret"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Acme\nretirements:\n"
        "  - {model_id: model-a, retired: 2024-06-15, source: 'https://example.com/d'}\n"
        "  - {model_id: nobody, retired: 2024-06-15, source: 'https://example.com/d'}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    report = vendor_prices.ingest(repo, paths)
    assert "nobody" in report.unknown_aliases
    a = repo.get_price_at_dates(DATES).filter(model_id="model-a")
    assert a["at"].to_list() == [date(2024, 3, 1)]  # 7.1. poistunut
    # Poistumispäivä ennen julkaisua on virhe
    (src / "a.yaml").write_text(
        "provider: Acme\nretirements:\n"
        "  - {model_id: model-a, retired: 2020-01-01, source: 'https://example.com/d'}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    with pytest.raises(ValueError, match="ennen julkaisua"):
        vendor_prices.ingest(repo, paths)


def test_retirement_boundaries_and_sources(env, tmp_path):  # noqa: F811
    """Kuukauden alun tilanne: poistumispäivä = kuun 1. → pois; myöhemmin kuussa → vielä
    mukana. Pienin päivä ratkaisee, ja suodatus koskee myös sources-rajattua hakua."""
    paths, repo = env
    run_epoch(env)
    llm_prices.ingest(repo, paths, FIXTURES / "llm_prices" / "historical-v1.json")
    _install(paths)
    vendor_prices.ingest(repo, paths)
    repo._run(
        "INSERT INTO model_retirements VALUES ('model-a', DATE '2024-07-01', 'x'), "
        "('model-a', DATE '2024-07-20', 'y')"
    )
    dates = [date(2024, 6, 1), date(2024, 7, 1)]
    a = repo.get_price_at_dates(dates).filter(model_id="model-a")
    assert a["at"].to_list() == [date(2024, 6, 1)]  # 1.7. = poistumispäivä → pois
    own = repo.get_price_at_dates(dates, sources=("vendor",)).filter(model_id="model-a")
    assert own["at"].to_list() == [date(2024, 6, 1)]
    repo._run("DELETE FROM model_retirements WHERE source_name = 'x'")
    a = repo.get_price_at_dates(dates).filter(model_id="model-a")
    assert a["at"].to_list() == dates  # poistuu 20.7. → kuun alussa vielä mukana


def test_cheapest_over_hosts():
    """Halvin voimassa oleva isäntähinta kunakin muutospäivänä; myöhemmin alkava isäntä ei
    vaikuta ennen ensimmäistä hintaansa, ja muuttumaton hinta ei tuota uutta riviä."""
    d1, d2, d3 = date(2026, 1, 1), date(2026, 6, 1), date(2026, 9, 1)
    rows = vendor_prices.cheapest_over_hosts({
        "m": {
            None: [(d1, 1.0, 2.0), (d3, 0.5, 1.0)],   # valmistaja: 1.25 → 0.625
            "HostA": [(d2, 0.2, 0.4)],                # 0.25 kesäkuusta
            "HostB": [(d2, 0.3, 0.6)],                # kalliimpi samana päivänä
        }
    })  # fmt: skip
    got = [(r.valid_from, r.input_cost_per_1m, r.output_cost_per_1m) for r in rows]
    assert got == [(d1, 1.0, 2.0), (d2, 0.2, 0.4)]  # d3: valmistaja 0.625 > HostA 0.25


def test_same_date_different_hosts_allowed(env, tmp_path):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    src = tmp_path / "hosts"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Hosts\nprices:\n"
        "  - {model_id: model-a, input: 2, output: 2, valid_from: 2024-05-01, host: A,"
        " source: 'https://example.com/a'}\n"
        "  - {model_id: model-a, input: 1, output: 2, valid_from: 2024-05-01, host: B,"
        " source: 'https://example.com/b'}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    report = vendor_prices.ingest(repo, paths)
    assert report.rows_upserted == 1
    assert any("1 mallilla useita isäntiä, 1 avointa mallia" in n for n in report.notes)
    # Isäntärivi → avoin malli → lähde vendor_open
    src_names = repo._run("SELECT DISTINCT source_name FROM model_prices WHERE model_id='model-a'")
    assert src_names == [("vendor_open",)]
    a = repo.get_price_at_dates([date(2024, 7, 1)]).filter(model_id="model-a")
    assert a["blended"].to_list() == pytest.approx([1.25])


def test_open_model_own_price_only_lowers(env, tmp_path):  # noqa: F811
    """Avoin malli (isäntärivi): kunakin päivänä halvempi omasta ja muista lähteistä, vaikka
    oma rivi olisi uudempi. Kalliimpi isäntähinta ei nosta sarjaa, halvempi laskee sitä."""
    paths, repo = env
    run_epoch(env)
    llm_prices.ingest(repo, paths, FIXTURES / "llm_prices" / "historical-v1.json")
    src = tmp_path / "open"
    src.mkdir()

    def write(i: float, o: float) -> None:
        (src / "a.yaml").write_text(
            "provider: Hosts\nprices:\n"
            f"  - {{model_id: model-a, input: {i}, output: {o}, valid_from: 2024-06-30,"
            " host: A, source: 'https://example.com/a'}\n",
            encoding="utf-8",
        )
        _install(paths, src)
        vendor_prices.ingest(repo, paths)

    write(3, 3)  # blended 3.0 > llm_prices 2.0 heinäkuussa
    a = repo.get_price_at_dates(DATES).filter(model_id="model-a").sort("at")
    assert a["blended"].to_list() == pytest.approx([6.0, 2.0])  # ennallaan
    own = repo.get_price_at_dates(DATES, sources=OWN_PRICE_SOURCES).filter(model_id="model-a")
    assert own["blended"].to_list() == pytest.approx([3.0])  # vertailuajo: vain oma
    # Kalliimpi oma hinta on avoimella mallilla odotettu → ei poikkeamailmoitusta
    assert repo.own_price_mismatches() == []
    write(0.5, 0.5)  # halvempi → laskee sarjaa omasta päivästä alkaen
    a = repo.get_price_at_dates(DATES).filter(model_id="model-a").sort("at")
    assert a["blended"].to_list() == pytest.approx([6.0, 0.5])
    assert [m["own"] for m in repo.own_price_mismatches()] == pytest.approx([0.5])


def test_open_model_backfill_only_fallback(env):  # noqa: F811
    """Avoimella mallilla backfill (myöhempi nykyhinta julkaisupäivään siirrettynä) ei kilpaile
    päivätyn oman hinnan kanssa; ASOF seuraa muun lähteen hinnannousua."""
    _, repo = env
    run_epoch(env)

    def put(src: str, d: date, b: float) -> None:
        repo._run(
            "INSERT INTO model_prices (model_id, valid_from, source_name, input_cost_per_1m,"
            " output_cost_per_1m, blended_cost_per_1m) VALUES ('model-a', ?, ?, ?, ?, ?)",
            [d, src, b, b, b],
        )

    put("openrouter_backfill", date(2024, 1, 1), 0.1)  # nykyhinta julkaisupäivään
    put("vendor_open", date(2024, 3, 1), 1.0)
    put("llm_prices", date(2024, 5, 1), 0.5)
    put("llm_prices", date(2024, 7, 1), 2.0)  # muun lähteen hinta nousee
    put("openrouter", date(2024, 9, 1), 0.1)
    months = [date(2024, m, 1) for m in (2, 4, 6, 8, 10)]
    a = repo.get_price_at_dates(months).filter(model_id="model-a").sort("at")
    assert a["blended"].to_list() == pytest.approx([0.1, 1.0, 0.5, 1.0, 0.1])
    # Ilman omia lähteitä backfill toimii kuten ennen
    b = repo.get_price_at_dates(months, sources=("openrouter_backfill", "llm_prices"))
    assert b.filter(model_id="model-a").sort("at")["blended"].to_list() == pytest.approx(
        [0.1, 0.1, 0.5, 2.0, 2.0]
    )


def test_open_price_gap_and_open_weights_note(env, tmp_path):  # noqa: F811
    """Varoitus, kun avoimen mallin muiden lähteiden uusin hinta on alle puolet omasta, ja
    ingest-huomautus avoimien painojen mallista, jolla ei ole isäntäriviä."""
    paths, repo = env
    run_epoch(env)
    repo._run("UPDATE models SET is_open_weights = (model_id IN ('model-a', 'model-b-v2-2'))")
    src = tmp_path / "gap"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Hosts\nprices:\n"
        "  - {model_id: model-a, input: 1, output: 1, valid_from: 2026-06-01, host: H,"
        " source: 'https://example.com/h', status: verified, checked: 2026-06-01}\n"
        "  - {model_id: model-b-v2-2, input: 1, output: 1, valid_from: 2026-06-01,"
        " source: 'https://example.com/b', status: verified, checked: 2026-06-01}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    report = vendor_prices.ingest(repo, paths)
    assert any("ilman isäntäriviä" in n and "model-b-v2-2" in n for n in report.notes)
    assert not any("ilman isäntäriviä" in n and "model-a," in n for n in report.notes)
    # Sama myös viikkoajon varoituksena: vain isännätön avoin malli (model-b-v2-2)
    nh = [a for a in vendor_prices.maintenance_alerts(repo, paths, date(2026, 7, 2))
          if a[1] == "open_without_host"]  # fmt: skip
    assert len(nh) == 1 and nh[0][0] == "warning"
    assert "model-b-v2-2" in nh[0][2] and "model-a" not in nh[0][2]
    for d, b in ((date(2026, 1, 1), 0.3), (date(2026, 7, 1), 0.6)):
        repo._run(
            "INSERT INTO model_prices (model_id, valid_from, source_name, input_cost_per_1m,"
            " output_cost_per_1m, blended_cost_per_1m)"
            " VALUES ('model-a', ?, 'openrouter', ?, ?, ?)",
            [d, b, b, b],
        )
    # Uusin muu hinta 0.6 > 1/2 omasta → ei varoitusta; 0.4 → varoitus
    codes = [c for _, c, _ in vendor_prices.maintenance_alerts(repo, paths, date(2026, 7, 2))]
    assert "open_price_gap" not in codes
    repo._run("UPDATE model_prices SET blended_cost_per_1m = 0.4 WHERE source_name = 'openrouter'")
    alerts = vendor_prices.maintenance_alerts(repo, paths, date(2026, 7, 2))
    gap = [a for a in alerts if a[1] == "open_price_gap"]
    assert gap and gap[0][0] == "warning" and "model-a" in gap[0][2]

    # Kuittaus (gap_checks): suhde 1/0.4 = 2.5 ≤ 3 → hiljaa; vanhentunut kuittaus tai raja
    # ylittyy → varoitus palaa
    def ack(ratio: int, checked: str) -> None:
        (src / "b.yaml").write_text(
            "provider: Markkina\ngap_checks:\n"
            f"  - {{model_id: model-a, max_ratio: {ratio}, checked: {checked},"
            " source: 'https://example.com/m', note: halvempia tarjoajia}\n",
            encoding="utf-8",
        )
        _install(paths, src)

    def has_gap(today: date) -> bool:
        return any(
            c == "open_price_gap"
            for _, c, _ in vendor_prices.maintenance_alerts(repo, paths, today)
        )

    ack(3, "2026-07-01")
    assert not has_gap(date(2026, 7, 2))
    assert has_gap(date(2026, 12, 1))  # kuittaus yli STALE_DAYS vanha
    ack(2, "2026-07-01")  # 2.5 > 2 → raja ylittyy
    assert has_gap(date(2026, 7, 2))


def test_host_check_allows_maker_price_for_open_model(env, tmp_path):  # noqa: F811
    """Kuittaus (host_checks): avoin malli pelkällä valmistajan hinnalla. Lähde on vendor_open
    (halvempi muu hinta menee edelle, testataan erikseen); varoitus palaa, kun kuittaus vanhenee."""
    paths, repo = env
    run_epoch(env)
    repo._run("UPDATE models SET is_open_weights = (model_id = 'model-a')")
    src = tmp_path / "hc"
    src.mkdir()
    prices = (
        "provider: Maker\nprices:\n"
        "  - {model_id: model-a, input: 1, output: 1, valid_from: 2026-06-01,"
        " source: 'https://example.com/a', status: verified, checked: 2026-06-01}\n"
    )
    check = "host_checks:\n  - {model_id: model-a, checked: 2026-06-01, note: ei isäntiä}\n"

    def sources() -> list[str]:
        vendor_prices.ingest(repo, paths)
        return [s for (s,) in repo._run("SELECT source_name FROM model_prices")]

    def warns(today: date) -> bool:
        alerts = vendor_prices.maintenance_alerts(repo, paths, today)
        return any(c == "open_without_host" for _, c, _ in alerts)

    (src / "a.yaml").write_text(prices, encoding="utf-8")
    _install(paths, src)
    assert sources() == ["vendor"] and warns(date(2026, 6, 2))
    (src / "a.yaml").write_text(prices + check, encoding="utf-8")
    _install(paths, src)
    assert sources() == ["vendor_open"] and not warns(date(2026, 6, 2))
    assert warns(date(2026, 9, 15))  # yli STALE_DAYS


def test_mismatch_checks_silence_reviewed_mismatch(env, tmp_path):  # noqa: F811
    """Kuitattu poikkeama (mismatch_checks) vaikenee; suunnan kääntyminen tai vanhentunut
    kuittaus tuo sen takaisin."""
    paths, repo = env
    run_epoch(env)
    src = tmp_path / "mism"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Acme\nprices:\n"
        "  - {model_id: model-a, input: 8, output: 8, valid_from: 2026-01-01,"
        " source: 'https://example.com/a', status: verified, checked: 2026-01-01}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    vendor_prices.ingest(repo, paths)
    repo._run(
        "INSERT INTO model_prices (model_id, valid_from, source_name, input_cost_per_1m,"
        " output_cost_per_1m, blended_cost_per_1m) VALUES ('model-a', '2025-01-01', 'openrouter',"
        " 2, 2, 2)"
    )

    def codes(today: date) -> list[str]:
        return [c for _, c, _ in vendor_prices.maintenance_alerts(repo, paths, today)]

    assert "price_mismatch" in codes(date(2026, 2, 1))

    def ack(own_lower: str) -> None:
        (src / "b.yaml").write_text(
            "provider: Markkina\nmismatch_checks:\n"
            f"  - {{model_id: model-a, valid_from: 2026-01-01, own_lower: {own_lower},"
            " checked: 2026-01-15, note: muut lähteet jäljessä}\n",
            encoding="utf-8",
        )
        _install(paths, src)

    ack("false")  # oma 8 > muut 2
    assert "price_mismatch" not in codes(date(2026, 2, 1))
    assert "price_mismatch" in codes(date(2026, 6, 1))  # kuittaus yli STALE_DAYS vanha
    ack("true")  # väärä suunta → ei kuittaa
    assert "price_mismatch" in codes(date(2026, 2, 1))


def test_maintenance_alerts(env, tmp_path):  # noqa: F811
    paths, repo = env
    run_epoch(env)
    src = tmp_path / "maint"
    src.mkdir()
    (src / "a.yaml").write_text(
        "provider: Acme\nprices:\n"
        "  - {model_id: model-a, input: 1, output: 1, valid_from: 2026-01-01,"
        " source: 'https://example.com/a', status: verified, checked: 2026-01-01}\n"
        "  - {model_id: model-a, input: 1, output: 1, valid_from: 2026-06-01, host: H,"
        " source: 'https://example.com/h', status: verified, checked: 2026-06-01}\n"
        "retirements:\n"
        "  - {model_id: model-b-v2-2, retired: 2026-05-01, source: 'https://example.com/d',"
        " status: verified, checked: 2026-04-01}\n"
        "  - {model_id: model-a-v1, retired: 2026-03-01, source: 'https://example.com/e',"
        " status: verified, checked: 2026-03-02}\n",
        encoding="utf-8",
    )
    _install(paths, src)
    vendor_prices.ingest(repo, paths)
    alerts = {code: (level, msg) for level, code, msg in
              vendor_prices.maintenance_alerts(repo, paths, date(2026, 7, 1))}  # fmt: skip
    assert alerts["retirement_unconfirmed"][0] == "warning"
    assert "model-b-v2-2" in alerts["retirement_unconfirmed"][1]
    # Tarkistettu poistumispäivänä tai sen jälkeen → vahvistettu, ei varoitusta
    assert "model-a-v1" not in alerts["retirement_unconfirmed"][1]
    # 1.7.: valmistajan hinta 181 pv vanha → vanha; isäntä H 30 pv → kunnossa
    assert alerts["stale_price"][1].endswith("model-a (valmistaja)")
    # Poistumispäivä ei vielä mennyt ja hinnat tuoreet → ei varoituksia
    earlier = vendor_prices.maintenance_alerts(repo, paths, date(2026, 2, 1))
    assert not [a for a in earlier if a[0] == "warning"]
