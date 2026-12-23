"""Mallin vaihto (A43): laskenta ja sivu."""

import shutil
from datetime import date

import numpy as np
import polars as pl
import pytest

from forecaster.config import VendorPricesFile
from forecaster.dashboard import switch
from forecaster.db.repository import Repository
from forecaster.models.comparison import compare_models
from tests.test_dashboard import PROJECT_ROOT, project, synth  # noqa: F401


def test_alternatives_and_picks():
    ids, theta = ["now", "strong", "same", "weak"], np.array([3.0, 5.0, 3.1, 1.0])
    cmp = compare_models(ids, theta, np.eye(4) * 0.25)
    prices = pl.DataFrame({"model_id": ["now", "strong", "same", "weak", "unknown"],
                           "input": [4.0, 4.0, 1.0, 0.1, 0.1],
                           "output": [20.0, 20.0, 5.0, 0.5, 0.5]})  # fmt: skip
    use = switch.Usage(100, 20)
    now = use.cost(4.0, 20.0)
    assert now == 800
    alt = switch.alternatives(cmp, prices, "now", now, use)
    assert alt["model_id"].to_list() == ["weak", "same", "strong"]  # halvin ensin, ei nykyistä
    p = dict(alt.select("model_id", "p").iter_rows())
    assert p["strong"] > 0.99 and 0.5 < p["same"] < 0.6 and p["weak"] < 0.01
    assert dict(alt.select("model_id", "saving").iter_rows())["same"] == pytest.approx(600)
    # Sama hinta ei ole säästö, mutta kelpaa varmimmaksi vaihdoksi
    cheapest, best = switch.picks(alt)
    assert cheapest is None and best["model_id"] == "strong"
    cheapest, best = switch.picks(alt, 0.5)
    assert cheapest["model_id"] == "same" and best["model_id"] == "strong"
    assert switch.picks(alt.filter(pl.col("model_id") == "weak")) == (None, None)
    # Tulos ei riipu rivien järjestyksestä (join sekoitti sen luonnoksessa)
    assert switch.picks(alt.reverse(), 0.0)[0]["model_id"] == "weak"
    # Lähes yhtä vahva ja halvempi mainitaan, selvästi heikompi ei
    assert switch.worth_trying(alt)["model_id"] == "same"
    assert switch.worth_trying(alt.filter(pl.col("model_id") == "weak")) is None


def test_host_prices_use_the_latest_valid_row_per_host():
    def row(price, **kw):
        return {"model_id": "m", "input": price, "output": price, "source": "https://x.test", **kw}

    files = [VendorPricesFile(provider="A", prices=[
        row(3, launch=True), row(2, valid_from="2026-02-01"), row(1, valid_from="2027-01-01"),
        row(5, host="H", valid_from="2026-03-01")])]  # fmt: skip
    released = {"m": date(2026, 1, 1)}
    got = switch.host_prices(files, released, date(2026, 6, 1))
    assert got == {"m": {switch.MAKER: (2, 2), "H": (5, 5)}}
    assert switch.host_prices(files, released, date(2026, 1, 5)) == {"m": {switch.MAKER: (3, 3)}}
    assert switch.host_prices(files, {}, date(2026, 1, 5)) == {}


def test_head_to_head_counts_only_shared_tests_of_the_domain():
    obs = pl.DataFrame(
        [("now", "c1", 0.5), ("now", "c2", 0.5), ("now", "m1", 0.9), ("a", "c1", 0.6),
         ("a", "c2", 0.4), ("a", "m1", 0.1), ("b", "c1", 0.505), ("c", "c2", 0.3),
         ("d", "c3", 0.9)],
        schema=["model_id", "benchmark_id", "y"], orient="row",
    )  # fmt: skip
    got = switch.head_to_head(obs, "now", {"c1", "c2", "c3"})
    assert got.rows() == [("a", 1, 0, 2, True, "few"), ("b", 0, 1, 1, True, "few"),
                          ("c", 0, 0, 1, False, "few")]  # fmt: skip
    assert switch.head_to_head(obs, "d", {"c1"}).is_empty()


@pytest.mark.parametrize(
    ("scores", "verdict"),
    [([0.9, 0.9, 0.1], "stronger"), ([0.9, 0.5, 0.1], "even"), ([0.9, 0.1, 0.1], "weaker"),
     ([0.9, 0.9, 0.1, 0.1], "even")],
)  # fmt: skip
def test_verdict_needs_a_clear_majority(scores, verdict):
    rows = [(m, f"t{k}", y) for k, s in enumerate(scores) for m, y in (("now", 0.5), ("a", s))]
    obs = pl.DataFrame(rows, schema=["model_id", "benchmark_id", "y"], orient="row")
    got = switch.head_to_head(obs, "now", {f"t{k}" for k in range(4)})
    assert got["verdict"].to_list() == [verdict]


def test_usage_from_bill():
    use = switch.usage_from_bill(800, 1 / 6, 4.0, 20.0)
    assert (use.input_m, use.output_m) == pytest.approx((100, 20))
    assert use.cost(4.0, 20.0) == pytest.approx(800)  # laskelma palauttaa saman laskun
    assert switch.usage_from_bill(800, 0.25, 0.0, 0.0) is None


def test_untested_beyond_the_top():
    n = switch.TESTED_TOP + 2
    ids = [f"m{k:02d}" for k in range(n)]
    cmp = compare_models(ids, np.linspace(5, 0, n), np.eye(n) * 0.01)
    prices = pl.DataFrame({"model_id": ids, "input": [1.0] * n, "output": [1.0] * n})
    alt = switch.alternatives(cmp, prices, "m00", 1.0, switch.Usage(1, 1))
    assert set(alt.filter(~pl.col("tested"))["model_id"]) == {"m30", "m31"}


def test_retired_models_have_no_price_and_the_cheapest_host_is_used():
    src = {"source": "https://x.test"}
    files = [VendorPricesFile(
        provider="A",
        prices=[{"model_id": m, "input": i, "output": o, "launch": True, "host": h, **src}
                for m, i, o, h in (("m", 2, 9, None), ("m", 3, 4, "H"), ("gone", 1, 1, None))],
        retirements=[{"model_id": "gone", "retired": "2026-05-01", **src}],
    )]  # fmt: skip
    released = {"m": date(2026, 1, 1), "gone": date(2026, 1, 1)}
    hosts = switch.host_prices(files, released, date(2026, 6, 1))
    assert switch.cheapest_hosts(hosts).rows() == [("m", 3, 4)]  # 13 < 15 painolla 3:1
    assert "gone" in switch.host_prices(files, released, date(2026, 4, 30))
    assert switch.cheapest_hosts({}).is_empty()


@pytest.fixture
def switch_page(project, tmp_path, monkeypatch):  # noqa: F811
    """Sivu synteettisellä kannalla: 1. ja 2. malli halpoja (2.:lla kaksi isäntää), 20. kallis."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb", read_only=True) as r:
        ids = r.get_models_overview(project["run_id"])["model_id"].to_list()
    top, second, old = ids[0], ids[1], ids[20]
    folder = root / "config" / "vendor_prices"
    for f in folder.glob("*.yaml"):
        f.unlink()
    rows = [(top, 1, 5, None), (second, 2, 10, None), (second, 1.5, 7.5, "HostX"),
            (old, 10, 50, None)]  # fmt: skip
    folder.joinpath("test.yaml").write_text(
        "provider: Test\nprices:\n" + "".join(
            f"  - {{model_id: {m}, input: {i}, output: {o}, launch: true, "
            f"source: 'https://x.test'{f', host: {h}' if h else ''}}}\n" for m, i, o, h in rows),
        encoding="utf-8",
    )  # fmt: skip
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "switch.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    at.selectbox(key="sw_current").set_value(old).run()
    return at, (top, second, old, ids[2])


def _text(at) -> str:
    return " ".join(
        x.value for kind in (at.markdown, at.caption, at.info, at.warning) for x in kind
    )


def test_page_suggests_the_cheaper_and_stronger_model(switch_page):
    at, _ = switch_page
    assert not at.exception, at.exception
    assert at.metric[0].value == "500 € / kk"
    assert "50 € kuukaudessa, **säästö 450 €** (90 %)" in _text(at)
    # Valuutan vaihto ei muuta suhteita; tokenit samalla hinnalla (100 milj. + 20 milj.)
    at.segmented_control(key="sw_currency").set_value("USD").run()
    assert at.metric[0].value == "500 $ / kk"
    at.segmented_control(key="sw_mode").set_value("tokens").run()
    assert at.metric[0].value == "2 000 $ / kk" and not at.exception


def test_page_purposes_hosts_and_missing_price(switch_page):
    at, (_, second, _, third) = switch_page
    for purpose in ("coding", "math"):
        at.selectbox(key="sw_purpose").set_value(purpose).run()
        assert not at.exception, (purpose, at.exception)
        assert ": voittoja" in _text(at)
    at.selectbox(key="sw_purpose").set_value("agentic").run()  # synteettisessä datassa ei testejä
    assert "ei ole tuloksia tämän käytön testeistä" in _text(at)
    at.selectbox(key="sw_purpose").set_value("writing").run()
    assert "kirjoittamisen laatua" in _text(at)
    at.selectbox(key="sw_current").set_value(second).run()
    at.selectbox(key=f"sw_host_{second}").set_value(switch.MAKER).run()
    assert "Sama malli maksaisi palvelussa HostX" in _text(at)
    at.selectbox(key="sw_current").set_value(third).run()
    assert not at.exception, at.exception
    assert "ei ole hintaa hintakannassa" in _text(at) and not at.metric


def test_page_without_covariance_explains(project, tmp_path, monkeypatch):  # noqa: F811
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r._run("DELETE FROM theta_covariance")
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "switch.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert any("vertailua ei ole laskettu" in i.value for i in at.info)
