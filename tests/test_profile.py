"""A44: Mallin tiedot -sivun laskenta ja sivu."""

import shutil
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from test_dashboard import project, synth  # noqa: F401

from forecaster.config import VendorPricesFile
from forecaster.dashboard import profile
from forecaster.db.repository import Repository

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS = pl.DataFrame(
    {"benchmark_id": ["t1", "t2", "t3"], "name": ["T1", "T2", "T3"],
     "domain": ["math", "math", "coding"]}
)  # fmt: skip
PARAMS = pl.DataFrame(
    {"benchmark_id": ["t1", "t2"], "guessing_floor": [0.0, 0.2], "difficulty_b": [1.0, 1.0],
     "discrimination_a": [1.0, 1.0]}
)  # fmt: skip
NO_OUTLIERS = pl.DataFrame(schema={"model_id": pl.String, "benchmark_id": pl.String})


def _obs(rows):
    return pl.DataFrame(rows, schema=["model_id", "benchmark_id", "y"], orient="row")


def test_results_rank_share_and_expected():
    obs = _obs([("m", "t1", 0.7), ("a", "t1", 0.9), ("b", "t1", 0.7), ("c", "t1", 0.1),
                ("m", "t2", 0.5), ("a", "t2", 0.4), ("m", "t3", 0.3)])  # fmt: skip
    out = pl.DataFrame({"model_id": ["m", "a"], "benchmark_id": ["t2", "t1"]})
    r = {x["benchmark_id"]: x for x in
         profile.test_results("m", 1.0, obs, TESTS, PARAMS, out).iter_rows(named=True)}  # fmt: skip
    assert (r["t1"]["rank"], r["t1"]["n_models"], r["t1"]["beaten"]) == (2, 4, 0.5)  # 1 + ½ / 3
    assert r["t1"]["expected"] == pytest.approx(0.5)  # θ = b
    assert r["t2"]["expected"] == pytest.approx(0.6)  # arvausraja 0.2
    assert r["t2"]["is_outlier"] and not r["t1"]["is_outlier"]
    # ainoa malli testissä: sija 1/1, ei osuutta; testi ei ole sovituksessa: ei odotusta
    assert (r["t3"]["rank"], r["t3"]["n_models"]) == (1, 1)
    assert r["t3"]["beaten"] is None and r["t3"]["expected"] is None


def test_results_without_theta_and_domain_means():
    obs = _obs([("m", "t1", 0.7), ("a", "t1", 0.9), ("m", "t2", 0.5), ("a", "t2", 0.4)])
    r = profile.test_results("m", None, obs, TESTS, PARAMS, NO_OUTLIERS)
    assert r["expected"].is_null().all() and r["diff"].is_null().all()
    assert profile.by_domain(r).rows() == [("math", 2, 0.5, None)]
    flagged = r.with_columns(is_outlier=pl.col("benchmark_id") == "t1")
    assert profile.by_domain(flagged).rows() == [("math", 1, 1.0, None)]
    empty = profile.test_results("zzz", None, obs, TESTS, PARAMS, NO_OUTLIERS)
    assert empty.is_empty() and profile.by_domain(empty).is_empty()


def test_missing_results():
    fc = {"forecasts": {"m": {"t3": [0.1, 0.2, 0.3]}}}
    want = [("t3", "T3", "coding", 0.1, 0.2, 0.3)]
    assert profile.missing_results("m", fc, TESTS).rows() == want
    assert profile.missing_results("x", fc, TESTS).is_empty()
    assert profile.missing_results("m", None, TESTS).is_empty()


def test_prices_cheapest_first_and_retirement():
    src = {"source": "https://x.test"}
    files = [VendorPricesFile(
        provider="P",
        prices=[{"model_id": "m", "input": 3, "output": 9, "launch": True, **src},
                {"model_id": "m", "input": 1, "output": 9, "valid_from": "2026-03-01",
                 "host": "H", **src},
                {"model_id": "m", "input": 0, "output": 0, "valid_from": "2027-01-01", **src},
                {"model_id": "other", "input": 0, "output": 0, "launch": True, **src}],
        retirements=[{"model_id": "m", "retired": "2026-09-01", **src}],
    )]  # fmt: skip
    released = date(2026, 1, 1)
    rows, retired = profile.prices(files, "m", released, date(2026, 6, 1))
    assert [(p.host, p.input, start) for p, start in rows] == [
        ("H", 1, date(2026, 3, 1)), (None, 3, released)]  # fmt: skip
    assert retired.retired == date(2026, 9, 1)  # ilmoitettu, hinnat vielä voimassa
    rows, retired = profile.prices(files, "m", released, date(2026, 9, 1))
    assert rows == [] and retired is not None
    assert profile.prices(files, "none", released, date(2026, 6, 1)) == ([], None)


def test_price_changes_newest_first_without_repeats():
    src = {"source": "https://x.test"}
    m = {"model_id": "m", **src}
    files = [VendorPricesFile(
        provider="P",
        prices=[{**m, "input": 2, "output": 4, "launch": True},
                {**m, "input": 1, "output": 2, "valid_from": "2026-03-01"},
                {**m, "input": 1, "output": 2, "valid_from": "2026-04-01"},  # sama hinta
                {**m, "input": 3, "output": 6, "valid_from": "2026-12-01"},  # poistumisen jälkeen
                {**m, "input": 1, "output": 1, "valid_from": "2026-02-01", "host": "H",
                 "ended": "2026-05-01"},
                {**m, "model_id": "other", "input": 9, "output": 9, "launch": True}],
        retirements=[{"model_id": "m", "retired": "2026-09-01", **src}],
    )]  # fmt: skip
    got = profile.price_changes(files, "m", date(2026, 1, 1))
    assert [(c.day, c.host, c.before.input, c.after and c.after.input, c.share) for c in got] == [
        (date(2026, 5, 1), "H", 1, None, None),
        (date(2026, 3, 1), None, 2, 1, -0.5),
    ]
    assert profile.price_changes(files, "other", date(2026, 1, 1)) == []


def test_provider_that_stopped_selling_is_left_out():
    """Valmistaja lopetti mallin, isäntä myy sitä yhä: vain isännän hinta on voimassa, ja
    hintasarja siirtyy isännän hintaan."""
    from forecaster.ingest.vendor_prices import cheapest_over_hosts

    src = {"source": "https://x.test"}
    row = {"model_id": "m", "input": 1, "output": 1, "valid_from": "2026-01-01", **src}
    files = [VendorPricesFile(provider="P", prices=[
        {**row, "ended": "2026-05-01"}, {**row, "input": 3, "host": "H"}])]  # fmt: skip
    hosts = [
        [p.host for p, _ in profile.prices(files, "m", date(2026, 1, 1), d)[0]]
        for d in (date(2026, 4, 30), date(2026, 5, 1))
    ]
    assert hosts == [[None, "H"], ["H"]]
    start, end, inf = date(2026, 1, 1), date(2026, 5, 1), float("inf")
    maker = [(start, 1, 1), (end, inf, inf)]
    series = cheapest_over_hosts({"m": {None: maker, "H": [(start, 3, 1)]}}, {"m"})
    assert [(r.valid_from, r.input_cost_per_1m) for r in series] == [(start, 1), (end, 3)]
    assert len(cheapest_over_hosts({"m": {None: maker}})) == 1  # ei muita: viimeinen hinta jää
    with pytest.raises(ValueError, match="ended"):
        VendorPricesFile(provider="P", prices=[{**row, "ended": "2026-01-01"}])


def _text(at) -> str:
    return " ".join(
        x.value for kind in (at.markdown, at.caption, at.info, at.warning) for x in kind
    )


def test_header_search_opens_model_page(project, monkeypatch):  # noqa: F811
    """Yläreunan haku näkyy etusivulla ja vie Mallin tiedot -sivulle, jolla sitä ei ole."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("FORECASTER_ROOT", str(project["root"]))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "dashboard.py"), default_timeout=120).run()
    assert not at.exception, at.exception
    with Repository.connect(project["db"], read_only=True) as r:
        top = r.get_models_overview(project["run_id"]).row(0, named=True)
    at.selectbox(key="header_search").set_value(top["model_id"]).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Mallin tiedot"
    assert at.selectbox(key="model").value == top["model_id"]
    assert not [s for s in at.selectbox if s.key == "header_search"]


def test_page_search_details_and_model_without_results(project, tmp_path, monkeypatch):  # noqa: F811
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r._run("INSERT INTO models (model_id, display_name, provider, release_date) "
               "VALUES ('untested', 'Untested', 'P', DATE '2020-01-01')")  # fmt: skip
        top = r.get_models_overview(project["run_id"])["model_id"][0]
    folder = root / "config" / "vendor_prices"
    for f in folder.glob("*.yaml"):
        f.unlink()
    folder.joinpath("t.yaml").write_text(
        f"provider: T\nprices:\n  - {{model_id: {top}, input: 0.105, output: 1234.5, launch: true, "
        "source: 'https://x.test'}\n"
        f"  - {{model_id: {top}, input: 0.21, output: 1234.5, valid_from: 2099-01-01, "
        "source: 'https://x.test'}\n", encoding="utf-8",
    )  # fmt: skip
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "model.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key="model").value is None and len(at.button) == 6
    at.button[0].click().run()  # esimerkkimalli avautuu
    assert not at.exception and at.selectbox(key="model").value is not None

    at.selectbox(key="model").set_value(top).run()
    assert not at.exception, at.exception
    values = [m.value for m in at.metric]
    assert values[0].startswith("1") and values[-2:] == ["0,105 $", "1 234,50 $"]
    assert "todennäköisesti" in _text(at)
    [history] = [x.value for x in at.dataframe if "in_new" in x.value.columns]
    assert history["in_new"][0] == 0.21 and history["event"][0] == "Tulossa: hinta muuttuu"

    at.selectbox(key="model").set_value("untested").run()
    assert not at.exception, at.exception
    assert "ei ole yhtään testitulosta" in _text(at) and "ei ole hintaa" in _text(at)
    assert not at.dataframe
