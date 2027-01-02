"""K6: dashboardin hyväksymiskriteerit (TOTEUTUSSUUNNITELMA.md, K6).

- Kaikki sivut latautuvat alle 3 s välimuistista (AppTest, synteettinen kanta)
- Painojen muutos päivittää tulokset alle 30 s (simulaattori; oikean datan mittaus raportissa)
- Lisäksi: laskentafunktiot, repositoryn dashboard-kyselyt, skeemamigraatio 1 → 2
"""

import shutil
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from synthetic_db import pick_anchors, seed_repo

from forecaster.config import load_forecast
from forecaster.dashboard import charts, data
from forecaster.db.models import PriceRow
from forecaster.db.repository import SCHEMA_VERSION, Repository
from forecaster.models.irt_engine import IRTConfig
from forecaster.models.pipeline import run_fit
from forecaster.models.synthetic import SyntheticSpec, generate

PROJECT_ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 1, 1)
COVARIANCE_TABLES = ["theta_covariance", "benchmark_irt_covariance"]


@pytest.fixture(scope="module")
def synth():
    return generate(SyntheticSpec(n_models=60, n_benchmarks=18, seed=7))


def _add_prices(repo: Repository, synth) -> None:
    """Hinta laskee julkaisuajan mukaan ja nousee θ:n mukaan (iso-kyvykkyyskäyrälle dataa)."""
    rows = []
    for m, th in synth.theta.items():
        rel = date(2023, 1, 1) + timedelta(days=int(1000 * synth.release_index[m]))
        cost = float(20 * np.exp(0.8 * th) * 2 ** (-synth.release_index[m] * 33 / 8))
        rows.append(PriceRow(model_id=m, valid_from=rel, source_name="vendor",
                             input_cost_per_1m=cost, output_cost_per_1m=cost))  # fmt: skip
    repo.upsert_prices(rows)


@pytest.fixture(scope="module")
def project(tmp_path_factory, synth):
    """Tiedostopohjainen projekti: config + kanta, jossa overall-ajo ja hinnat."""
    root = tmp_path_factory.mktemp("proj")
    shutil.copytree(PROJECT_ROOT / "config", root / "config")
    anchors = pick_anchors(synth)
    (root / "config" / "anchors.yaml").write_text(
        "anchors:\n"
        + "".join(f"  - {{model_id: {m}, theta: {v:.4f}}}\n" for m, v in anchors.items()),
        encoding="utf-8",
    )
    (root / "data").mkdir()
    db = root / "data" / "benchmark.duckdb"
    repo = seed_repo(synth, path=db)
    _add_prices(repo, synth)
    summary = run_fit(repo, IRTConfig(anchors=anchors))
    repo.close()
    return {"root": root, "db": db, "run_id": summary.run_id, "anchors": anchors}


@pytest.fixture
def repo(project):
    r = Repository.connect(project["db"], read_only=True)
    yield r
    r.close()


# --- Repository ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "dropped"),
    [
        (1, ["ingest_unknown_names", "pipeline_runs", *COVARIANCE_TABLES, "model_retirements"]),
        (2, ["pipeline_runs", *COVARIANCE_TABLES, "model_retirements"]),
        (3, [*COVARIANCE_TABLES, "model_retirements"]),
        (4, ["model_retirements"]),
    ],
)
def test_additive_schema_migration(tmp_path, old, dropped):
    """Versiot 1–4 päivittyvät nykyiseen ajamalla schema.sql uudelleen (vain uusia tauluja)."""
    db = tmp_path / "old.duckdb"
    r = Repository.connect(db)
    r.init_db()
    for t in dropped:
        r._run(f"DROP TABLE {t}")
    r._run("DELETE FROM schema_version")
    r._run("INSERT INTO schema_version (version) VALUES (?)", [old])
    assert r.schema_version() == old
    assert r.init_db() == SCHEMA_VERSION == 5
    assert r.schema_version() == 5
    assert all(r.has_table(t) for t in dropped)
    r.close()


def test_unknown_names_saved_by_ingest_run():
    from forecaster.ingest.base import run_ingest

    r = Repository.connect(":memory:")
    r.init_db()

    def work(run_id, report):
        report.unknown_aliases = ["b-model", "a-model"]
        report.unmapped_benchmarks = ["weird-bench"]

    run_ingest(r, "src_x", work)
    u = r.get_unknown_names()
    assert sorted(u.filter(pl.col("kind") == "alias")["name"]) == ["a-model", "b-model"]
    assert u.filter(pl.col("kind") == "benchmark")["name"].to_list() == ["weird-bench"]


def test_dashboard_queries(repo, project, synth):
    runs = repo.latest_runs_by_domain()
    assert runs == {"overall": project["run_id"]}
    m = repo.get_models_overview(project["run_id"])
    assert m.height == repo.get_run_info(project["run_id"])["n_models"]
    assert m["theta"].is_sorted(descending=True)
    p = repo.get_benchmark_params(project["run_id"])
    assert p.height == len(synth.b)
    assert (p["n_models"] > 0).all()
    assert repo.get_latest_forecasts() == {}
    assert repo.get_ingest_runs().is_empty()


# --- Laskenta -------------------------------------------------------------------------


@pytest.fixture
def params_repo(project, tmp_path):
    path = tmp_path / "copy.duckdb"
    shutil.copy(project["db"], path)
    r = Repository.connect(path)
    yield r
    r.close()


def test_n_models_fit_and_best_score_use_run_models(params_repo, project):
    """A37: karsittu malli ja poikkeama eivät ole mukana, vaikka malli olisi toisessa ajossa."""
    r, run = params_repo, project["run_id"]
    params = r.get_benchmark_params(run)
    n_obs = r._one("SELECT n_observations FROM irt_runs WHERE run_id = ?", [run])[0]
    assert params["n_models_fit"].sum() == n_obs
    bid, n_before = params.select("benchmark_id", "n_models_fit").row(0)
    obs = r.get_observation_matrix(exclude_outliers=True).filter(pl.col("benchmark_id") == bid)
    fitted = set(r.get_models_overview(run, "overall")["model_id"])
    obs = obs.filter(pl.col("model_id").is_in(list(fitted))).sort(
        ["y", "model_id"], descending=[True, False]
    )
    top = obs["model_id"].to_list()
    assert n_before == len(top)
    # Toinen ajo, jossa kaikki mallit ovat; tästä ajosta karsitaan paras, toinen on poikkeama
    r._run(
        "INSERT INTO irt_runs (run_id, domain, created_at) VALUES ('other', 'math', '2020-01-01')"
    )
    r._run(
        "INSERT INTO capability_scores (run_id, model_id, domain, theta) "
        "SELECT 'other', model_id, 'math', theta FROM capability_scores WHERE run_id = ?",
        [run],
    )
    r._run("DELETE FROM capability_scores WHERE run_id = ? AND model_id = ?", [run, top[0]])
    r.set_outliers([(top[1], bid)])
    pick = pl.col("benchmark_id") == bid
    row = r.get_benchmark_params(run).filter(pick).row(0, named=True)
    assert row["n_models_fit"] == n_before - 2
    assert row["best_score"] == pytest.approx(obs["y"][2])
    other = r.get_benchmark_params(run, "other").filter(pick).row(0, named=True)
    assert other["best_score"] == pytest.approx(obs["y"][0])
    assert other["n_models_fit"] == n_before - 2  # a ja b tulevat ajosta run


def test_best_score_averages_sources(params_repo, project):
    """A9: lähteiden keskiarvo, ei maksimi yli lähteiden."""
    r, run = params_repo, project["run_id"]
    bid = r.get_benchmark_params(run)["benchmark_id"][0]
    r._run("UPDATE evaluations SET normalized_score = 0.6 WHERE benchmark_id = ?", [bid])
    r._run(
        "INSERT INTO evaluations SELECT * REPLACE (eval_id || '_2' AS eval_id, "
        "'second' AS source_name, 0.8 AS normalized_score) FROM evaluations WHERE benchmark_id = ?",
        [bid],
    )
    # Saman lähteen heikompi versio ei vaikuta (versioiden paras tulos)
    r._run(
        "INSERT INTO evaluations SELECT * REPLACE (eval_id || '_v' AS eval_id, "
        "'weaker' AS model_version, 0.1 AS normalized_score) FROM evaluations "
        "WHERE benchmark_id = ? AND source_name = 'second'",
        [bid],
    )
    best = r.get_benchmark_params(run).filter(pl.col("benchmark_id") == bid)["best_score"][0]
    assert best == pytest.approx(0.7)


def test_model_detail_matches_irt_prediction(repo, project):
    run = project["run_id"]
    models = repo.get_models_overview(run)
    mid, theta = models.row(0)[0], models["theta"][0]
    params = repo.get_benchmark_params(run)
    obs = repo.get_observation_matrix("overall", exclude_outliers=False)
    d = data.model_detail(mid, theta, params, obs, repo.get_outliers())
    assert d.height == params.height  # ennuste kaikille benchmarkeille
    row = d.row(0, named=True)
    expected = row["guessing_floor"] + (1 - row["guessing_floor"]) / (
        1 + np.exp(-row["discrimination_a"] * (theta - row["difficulty_b"]))
    )
    assert row["y_pred"] == pytest.approx(expected)
    seen = d.filter(pl.col("y_obs").is_not_null())
    assert seen.height == obs.filter(pl.col("model_id") == mid).height


def test_saturation_bounds_and_monotonic(repo, project):
    params = repo.get_benchmark_params(project["run_id"])
    lo = data.with_saturation(params, -2.0)["saturation"]
    hi = data.with_saturation(params, 3.0)["saturation"]
    assert ((lo >= 0) & (lo <= 1)).all() and ((hi >= 0) & (hi <= 1)).all()
    assert (hi >= lo).all()


def test_sim_settings_key_stable_and_distinct():
    a = data.SimSettings(weights={"x": 2.0, "y": 0.5})
    b = data.SimSettings(weights={"y": 0.5, "x": 2.0})
    assert a.key() == b.key()
    assert a.key() != data.SimSettings(weights={"x": 2.0}).key()
    assert a.key() != data.SimSettings(weights={"x": 2.0, "y": 0.5}, exclude_outliers=False).key()
    assert (
        data.SimSettings().key() != data.SimSettings(drop_contamination=frozenset({"high"})).key()
    )


def test_apply_settings_weights_and_filters():
    obs = pl.DataFrame({"model_id": ["m1", "m1", "m2"], "benchmark_id": ["a", "b", "c"],
                        "y": [0.5, 0.6, 0.7], "weight": [1.0, 1.0, 1.0],
                        "guessing_floor": [0.0, 0.0, 0.0]})  # fmt: skip
    bench = pl.DataFrame({"benchmark_id": ["a", "b", "c"],
                          "contamination_risk": ["low", "high", None]})  # fmt: skip
    out = data.apply_settings(obs, bench, data.SimSettings(weights={"a": 3.0, "c": 0.0}))
    assert dict(out.select("benchmark_id", "weight").iter_rows()) == {"a": 3.0, "b": 1.0}
    out2 = data.apply_settings(obs, bench, data.SimSettings(drop_contamination=frozenset({"high"})))
    assert sorted(out2["benchmark_id"]) == ["a", "c"]  # riskitieto puuttuu → säilyy


def test_simulate_default_reproduces_stored_run(repo, project):
    """Oletussäädöillä simulaatio ≈ tallennettu ajo; painon muutos muuttaa tuloksia."""
    obs = repo.get_observation_matrix("overall", exclude_outliers=True)
    bench = repo.get_benchmark_params(project["run_id"])
    base = repo.get_models_overview(project["run_id"]).select("model_id", "display_name",
                                                               "release_date", "theta")  # fmt: skip
    res, _ = data.simulate(obs, bench, project["anchors"], data.SimSettings())
    cmp = data.compare_runs(base, res)
    assert cmp["delta"].abs().max() < 1e-3
    heavy = bench["benchmark_id"][0]
    res2, _ = data.simulate(obs, bench, project["anchors"], data.SimSettings(weights={heavy: 5.0}))
    assert data.compare_runs(base, res2)["delta"].abs().max() > 1e-3


def test_forecast_band_and_cost_view(repo, project):
    ff = load_forecast(type("P", (), {"config_dir": project["root"] / "config"})())
    scores = repo.get_models_overview(project["run_id"])
    out = data.forecast_band(scores, ff, AS_OF, n_boot=100)
    assert out is not None
    band, fc = out
    assert band.height > 12
    assert (band["pred_p10"] <= band["trend_p50"]).all()
    assert (band["trend_p50"] <= band["pred_p90"]).all()
    assert "eval" not in fc
    prices = data.price_grid(repo.get_price_at_dates, ff, AS_OF)
    cv = data.cost_view(scores, prices, 0.0, ff, AS_OF, n_boot=100)
    assert cv["status"] != "insufficient"
    assert cv["monthly_df"].height > 0
    assert cv["monthly_df"]["cost"].is_sorted(descending=True) or cv["monthly_df"].height > 1
    empty = data.cost_view(scores, prices.clear(), 0.0, ff, AS_OF)
    assert empty["status"] == "insufficient"


def test_chart_builders(repo, project):
    run = project["run_id"]
    scores = data.with_frontier(repo.get_models_overview(run))
    assert scores["is_frontier"].sum() >= 3
    fig = charts.overview(scores, None, AS_OF)
    assert len(fig.data) == 2
    params = data.with_saturation(repo.get_benchmark_params(run), float(scores["theta"].max()))
    assert len(charts.benchmarks(params).data) == 1
    monthly = pl.DataFrame({"month": [date(2024, 1, 1), date(2024, 2, 1)], "cost": [2.0, 1.0],
                            "model_id": ["a", "b"]})  # fmt: skip
    hz = pl.DataFrame({"date": [date(2024, 8, 1)], "months": [6], "p10": [0.4], "p50": [0.6],
                       "p90": [1.0]})  # fmt: skip
    assert len(charts.cost(monthly, hz, 0.1, "x").data) == 4


# --- Mallien vertailu (A38) -------------------------------------------------------------


def _comparison_case():
    """Kuusi mallia: c yhdeltä osa-alueelta (NaN), d:n ja f:n CR3-SE (1.5 ja 3) yli rajan 1."""
    models = pl.DataFrame({"model_id": ["e", "f", "d", "c", "b", "a"],
                           "theta": [0.0, 7.0, 9.0, 8.0, 2.0, 2.1]})  # fmt: skip
    cov = np.diag([0.01, 0.01, np.nan, 2.25, 0.01, 9.0])  # järjestys a, b, c, d, e, f
    cov[2, :] = cov[:, 2] = np.nan
    return models, (list("abcdef"), cov)


def test_comparison_view_filters_and_counts():
    ff = load_forecast()
    models, cov = _comparison_case()
    v = data.comparison(models, cov, True, ff)
    assert v.result.model_ids == ["a", "b", "e"]
    assert (v.n_single_domain, v.n_high_se) == (1, 2)
    assert v.result.level == ff.comparison_level
    assert list(v.result.tier) == [1, 1, 2]
    strict = ff.model_copy(update={"comparison_level": 0.7})
    assert list(data.comparison(models, cov, True, strict).result.tier) == [1, 2, 3]
    assert data.comparison(models, cov, True, ff.model_copy(update={"max_theta_se": 2.0})
                           ).result.model_ids == ["d", "a", "b", "e"]  # fmt: skip


def test_comparison_view_is_absent_when_it_cannot_be_trusted():
    ff = load_forecast()
    models, cov = _comparison_case()
    assert data.comparison(models, None, True, ff) is None
    assert data.comparison(models, cov, False, ff) is None
    assert data.comparison(models, cov, None, ff) is None
    assert data.comparison(models.filter(pl.col("model_id") != "a"), cov, True, ff) is None
    all_nan = (cov[0], np.full((6, 6), np.nan))
    assert data.comparison(models, all_nan, True, ff) is None  # ei ValueError
    one = cov[1].copy()
    one[0, 0] = one[1, 1] = 9.0
    assert data.comparison(models, (cov[0], one), True, ff) is None  # vain e jäljellä


def test_with_comparison_columns():
    models, cov = _comparison_case()
    params = pl.DataFrame({"benchmark_id": ["x", "y", "z"], "domain": ["math", "coding", "math"]})
    obs = pl.DataFrame({"model_id": list("aabbc"), "benchmark_id": list("xyxzx")})
    view = data.comparison(models, cov, True, load_forecast())
    t = data.with_comparison(models, view, obs, params)
    assert t["model_id"].to_list() == models["model_id"].to_list()  # järjestys säilyy
    rows = {r["model_id"]: r for r in t.to_dicts()}
    assert rows["c"]["tier"] is None and rows["d"]["rank"] is None
    assert (rows["a"]["rank"], rows["e"]["rank"]) == ("1–2", "3")
    assert (rows["a"]["n_domains"], rows["b"]["n_domains"]) == (2, 1)
    empty = data.with_comparison(models, None, obs, params)
    assert empty["tier"].null_count() == empty["rank"].null_count() == 6
    assert empty.columns[-3:] == ["n_domains", "tier", "rank"]


def test_pair_text_orders_and_judges():
    models, cov = _comparison_case()
    v = data.comparison(models, cov, True, load_forecast())
    names = {"a": "Malli A", "b": "Malli B", "e": "Malli E"}
    far = data.pair_text(v, "e", "a", names)
    assert far == data.pair_text(v, "a", "e", names)  # valintajärjestys ei vaikuta
    assert far.startswith("Arvio: Malli A on θ-asteikolla ylempänä kuin Malli E")
    assert "yli 99 % (θ-ero 2.10), eroteltavissa (kynnys 95 %)." in far
    near = data.pair_text(v, "b", "a", names)  # Φ(0.1 / √0.02) = 76.02 %
    assert near.startswith("Arvio: Malli A on") and "76.0 %" in near
    assert ", ei eroteltavissa" in near


@pytest.mark.parametrize(
    ("p", "shown", "ok"),
    [(0.95, "95.0 %", True), (0.94999, "94.9 %", False), (0.9549, "95.5 %", True),
     (0.99, "99.0 %", True), (0.9901, "yli 99 %", True), (0.5, "50.0 %", False)],
)  # fmt: skip
def test_pair_text_rounding_never_contradicts_verdict(p, shown, ok):
    models, cov = _comparison_case()
    v = data.comparison(models, cov, True, load_forecast())
    prob = np.array([[0.5, p, 1.0], [1 - p, 0.5, 1.0], [0.0, 0.0, 0.5]])
    v = replace(v, result=replace(v.result, prob=prob))
    text = data.pair_text(v, "a", "b", {"a": "A", "b": "B"})
    assert f"todennäköisyydellä {shown} " in text
    assert (", eroteltavissa" in text) is ok


def test_pair_text_of_two_anchors_is_a_convention():
    models, (ids, cov) = _comparison_case()
    for k in (0, 4):  # a ja e kiinteitä
        cov[k, k] = 0.0
    v = data.comparison(models, (ids, cov), True, load_forecast())
    names = {"a": "A", "b": "B", "e": "E"}
    assert v.fixed == {"a", "e"}
    assert "sopimus" in data.pair_text(v, "a", "e", names)
    assert "todennäköisyydellä" in data.pair_text(v, "a", "b", names)  # vain toinen ankkuri


def _models_page():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "models.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at


def test_models_page_shows_tiers_and_excluded_counts(project, tmp_path, monkeypatch):
    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    r = Repository.connect(root / "data" / "benchmark.duckdb")
    ids, cov = r.get_theta_covariance(project["run_id"])
    cov = np.eye(len(ids)) * 0.04
    cov[:2, :] = cov[:, :2] = np.nan  # kaksi yhdeltä osa-alueelta, yksi liian epävarma
    cov[5, 5] = 4.0
    r.save_theta_covariance(project["run_id"], ids, cov)
    r.close()
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = _models_page()
    df = at.dataframe[0].value
    # Taulukossa on varovainen SE: CR3 = 0.2, yhdellä mallilla 2, ja ennusteen SE eri
    se = df["shown_se"].round(6)
    assert (se == 0.2).sum() >= len(ids) - 3 and (se == 2.0).sum() == 1 and se.notna().all()
    n = len(ids) - 3
    assert df["tier"].notna().sum() == df["rank"].notna().sum() == n
    text = " ".join(c.value for c in at.caption)
    assert f"on {n} mallia. Pois on jätetty 2, joiden tulokset" in text
    assert "1, joiden klusterirobusti" in text


def test_models_page_pair_comparison(project, tmp_path, monkeypatch):
    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    r = Repository.connect(root / "data" / "benchmark.duckdb")
    r._run("UPDATE models SET display_name = 'Nimi ' || model_id")  # nimi ≠ tunniste
    r.close()
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = _models_page()
    assert all(o.startswith("Nimi ") for o in at.selectbox(key="pair_a").options)
    a, b = at.selectbox(key="pair_a"), at.selectbox(key="pair_b")
    assert len(at.text) == 1 and "θ-asteikolla ylempänä kuin" in at.text[0].value
    first = at.text[0].value
    last = a.options[-1]
    at.selectbox(key="pair_b").select_index(len(b.options) - 1).run()
    assert not at.exception
    assert last in at.text[0].value and at.text[0].value != first
    at.selectbox(key="pair_b").select_index(0).run()
    assert not at.text and any("kaksi eri mallia" in i.value for i in at.info)


@pytest.mark.parametrize("case", ["no_covariance", "not_converged", "old_schema"])
def test_models_page_without_comparison(project, tmp_path, monkeypatch, case):
    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    r = Repository.connect(root / "data" / "benchmark.duckdb")
    if case == "no_covariance":
        r._run("DELETE FROM theta_covariance")
    elif case == "not_converged":
        r._run("UPDATE irt_runs SET converged = false WHERE domain = 'overall'")
    else:
        for t in COVARIANCE_TABLES:
            r._run(f"DROP TABLE {t}")
    r.close()
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = _models_page()
    df = at.dataframe[0].value
    assert df["tier"].isna().all()
    with Repository.connect(root / "data" / "benchmark.duckdb", read_only=True) as r:
        want = r.get_models_overview(project["run_id"])["theta_se"].to_list()
    assert df["shown_se"].tolist() == pytest.approx(want)  # ilman kovarianssia ennusteen SE
    assert not any("SE on varovainen" in c.value for c in at.caption)
    assert any("Ryhmiä ja sijavälejä ei näytetä" in c.value for c in at.caption)
    assert not any(s.value == "Kahden mallin ero" for s in at.subheader)


# --- Hyväksymiskriteerit: sivut (Streamlit AppTest) ------------------------------------

PAGES = [
    "overview",
    "weekly",
    "models",
    "model",
    "switch",
    "scorecard",
    "benchmarks",
    "costs",
    "simulator",
    "data_quality",
]


@pytest.fixture
def app_env(project, monkeypatch):
    monkeypatch.setenv("FORECASTER_ROOT", str(project["root"]))
    return project


@pytest.mark.parametrize("page", PAGES)
def test_page_loads_under_3s_from_cache(app_env, page):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / f"{page}.py"), default_timeout=120)
    at.run()  # 1. ajo täyttää välimuistin
    assert not at.exception, at.exception
    t0 = time.perf_counter()
    at.run()
    elapsed = time.perf_counter() - t0
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert elapsed < 3.0, f"{page}: {elapsed:.2f} s"


def test_every_page_has_reading_guide(app_env):
    """5.1: jokaisella sivulla on "Miten tätä luetaan" -osio, ja kaikki help-tekstien termit
    ovat olemassa (term() kaatuisi KeyErroriin)."""
    from streamlit.testing.v1 import AppTest

    from forecaster.dashboard.guide import PAGE_GUIDES

    assert set(PAGE_GUIDES) == set(PAGES)
    for page in PAGES:
        at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / f"{page}.py"),
                               default_timeout=120)  # fmt: skip
        at.run()
        assert not at.exception, (page, at.exception)
        assert any(e.label == "Miten tätä luetaan" for e in at.expander), page


def test_sources_page_collects_every_source(app_env):
    """Lähteet ovat yhdellä sivulla; muilla sivuilla on vain lyhyt rivi."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "sources.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Data ja lähteet" and len(at.header) == 6
    text = " ".join(m.value for m in at.markdown)
    for source in ("epoch.ai", "CC BY 4.0", "CC0", "ecb.europa.eu", "sec.gov", "lmarena-ai"):
        assert source in text, source
    assert len(at.get("plotly_chart")) == 1 and at.dataframe[0].value.shape[0] == 219


def test_english_texts_match_finnish_keys():
    """jokaisella termillä ja sivuohjeella on englanninkielinen vastine."""
    from forecaster.dashboard import guide

    assert set(guide.TERMS_EN) == set(guide.TERMS)
    assert set(guide.PAGE_GUIDES_EN) == set(guide.PAGE_GUIDES)


# Suomenkielisiä sanoja, joita ei saa näkyä englanninkielisessä näkymässä (otsikot ja selitteet)
FINNISH_MARKERS = ("Miten tätä", "Näytä kaikki", "lisenssi", "Malli", "Osa-alue", " ja ")


def test_price_landscape_cost_frontier():
    """Kustannusrintama: malli on rintamalla, jos halvempaa yhtä kyvykästä tai kyvykkäämpää
    mallia ei ole (tasapelit: sama hinta → vain kyvykkäin, sama θ → vain halvin)."""
    scores = pl.DataFrame({
        "model_id": ["a", "b", "c", "d", "e", "f"],
        "display_name": ["A", "B", "C", "D", "E", "F"],
        "theta": [1.0, 2.0, 1.5, 3.0, 2.0, 0.5],
    })  # fmt: skip
    current = pl.DataFrame({
        "at": [AS_OF] * 5,
        "model_id": ["a", "b", "c", "d", "e"],  # f: ei hintaa → pois
        "blended": [0.1, 1.0, 2.0, 5.0, 1.0],
    })  # fmt: skip
    land = data.price_landscape(scores, current)
    assert set(land["model_id"]) == {"a", "b", "c", "d", "e"}
    front = dict(zip(land["model_id"], land["on_cost_frontier"], strict=True))
    # c on kalliimpi ja heikompi kuin b; e on yhtä kallis ja yhtä kyvykäs kuin b (vain toinen)
    assert front["a"] and front["d"] and not front["c"]
    assert front["b"] != front["e"]
    assert land["blended"].is_sorted()
    assert data.price_landscape(scores, current.clear())["model_id"].to_list() == []
    fig = charts.price_vs_capability(land, ["c"], "t", "en")
    assert {t.name for t in fig.data} == {"Other models", "Cost frontier", "Selected"}


def test_costs_models_view(app_env, synth):
    """Mallit-näkymä: hajontakuva, valittujen mallien hintahistoria ja taulukko."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "costs.py"), default_timeout=120)
    at.session_state["lang"] = "en"
    at.run()
    at.segmented_control(key="cost_view").set_value("Models").run()
    assert not at.exception, at.exception
    assert not at.subheader  # historia vasta, kun malleja on valittu
    picks = sorted(synth.theta, key=synth.theta.get)[-2:]
    at.multiselect(key="cost_models").set_value(picks).run()
    assert not at.exception, at.exception
    assert [s.value for s in at.subheader] == ["Price history"]
    assert any("cost frontier" in c.value for c in at.caption)


def test_help_texts_match():
    """Ohjeen kieliversiot vastaavat toisiaan, tehtäväkortit kattavat kaikki julkiset sivut ja
    sanaston ryhmät kaikki termit täsmälleen kerran."""
    from forecaster.dashboard import guide, ui

    assert list(guide.HELP_TASKS) == list(guide.HELP_TASKS_EN)
    assert set(guide.HELP_TASKS) == set(ui.page_files(public=True)) - {"help.py"}
    assert list(guide.HELP) == list(guide.HELP_EN)
    for tab, topics in guide.HELP.items():
        assert list(topics) == list(guide.HELP_EN[tab])
        for key, (_, _, more) in topics.items():
            assert bool(more) == bool(guide.HELP_EN[tab][key][2]), key
    keys = [k for _, _, ks in guide.TERM_GROUPS for k in ks]
    assert sorted(keys) == sorted(guide.TERM_LABELS) == sorted(guide.TERMS)


def test_assistant_examples_have_a_price():
    """Ohjeen esimerkkikysymyksiin saa vastauksen: hintakysymyksen mallilla on voimassa hinta."""
    import re
    from datetime import date

    from forecaster.config import get_paths, load_vendor_prices
    from forecaster.dashboard import guide, switch

    files = load_vendor_prices(get_paths(PROJECT_ROOT))
    # Julkaisuhinta alkaa mallin julkaisupäivästä; tässä riittää mikä tahansa mennyt päivä
    released = {p.model_id: date(2020, 1, 1) for f in files for p in f.prices}
    priced = {m for m, _ in switch.current_offers(files, released, date.today())}
    for texts, pattern in ((guide.HELP, r"Paljonko (.+?) maksaa"),
                           (guide.HELP_EN, r"does (.+?) cost")):  # fmt: skip
        name = re.search(pattern, texts["assistant"]["what"][1])[1]
        assert name.lower().replace(" ", "-").replace(".", "-") in priced


def test_glossary_search():
    from forecaster.dashboard import guide

    assert sum(len(items) for _, items in guide.glossary("en")) == len(guide.TERM_LABELS)
    found = guide.glossary("fi", " PUOLIINTUMIS ")
    assert [g for g, _ in found] == ["Hinnat"]
    assert guide.glossary("fi", "olematontermi") == []


def test_help_page(app_env):
    """Ohjesivu: kortit, välilehdet, molemmat kuvat ja sanasto molemmilla kielillä; haku rajaa
    sanaston, eikä englanninkielisessä näkymässä ole suomenkielisiä tekstejä."""
    from streamlit.testing.v1 import AppTest

    from forecaster.dashboard import guide
    from forecaster.weekly_site import ASSISTANT_URL

    for lng, title in (("fi", "Ohje"), ("en", "Guide")):
        at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "help.py"), default_timeout=120)
        at.session_state["lang"] = lng
        at.run()
        assert not at.exception, (lng, at.exception)
        assert [t.value for t in at.title] == [title]
        assert len(at.tabs) == 5
        assert len(at.get("plotly_chart")) == 2
        assert [c.value for c in at.code] == [ASSISTANT_URL]
        labels = [e.label for e in at.expander]
        assert set(labels) >= {t for _, items in guide.glossary(lng) for t, _ in items}
    texts = [s.value for s in at.subheader] + [c.value for c in at.caption]
    texts += [e.label for e in at.expander] + [m.value for m in at.markdown]
    leaks = [t for t in texts for w in FINNISH_MARKERS if w in t]
    assert not leaks, leaks
    at.text_input[0].set_value("halving").run()
    assert "Halving time" in [e.label for e in at.expander]
    assert "Residual" not in [e.label for e in at.expander]


def test_help_page_without_db(tmp_path, monkeypatch):
    """Ilman kantaa ohje näkyy ilman kuvia."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("FORECASTER_ROOT", str(tmp_path))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "help.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    assert not at.get("plotly_chart")


@pytest.mark.parametrize("page", PAGES)
def test_page_in_english(app_env, page):
    """jokainen sivu toimii englanniksi, eikä otsikoissa, selitteissä tai mittareissa ole
    suomenkielisiä perustekstejä."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / f"{page}.py"), default_timeout=120)
    at.session_state["lang"] = "en"
    at.run()
    assert not at.exception, (page, at.exception)
    assert any(e.label == "How to read this" for e in at.expander), page
    texts = [t.value for t in at.title] + [c.value for c in at.caption]
    texts += [m.label for m in at.metric] + [s.value for s in at.subheader]
    leaks = [t for t in texts for w in FINNISH_MARKERS if w in t]
    assert not leaks, (page, leaks)


def test_simulator_refit_in_english(app_env):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "simulator.py"),
                           default_timeout=120)  # fmt: skip
    at.session_state["lang"] = "en"
    at.run()
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert any(m.label == "Frontier slope" for m in at.metric)


def test_entrypoint_language_defaults_to_finnish_locally(app_env):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "dashboard.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["lang"] == "fi"


def test_overview_shows_prospective_calibration(project, tmp_path, monkeypatch):
    """A30/5.1: Yleiskuva näyttää tallennetun toteumavertailun, kun pareja on."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    pc = {"n_forecasts": 3, "n_pairs": 5, "n_unique_points": 2,
          "pooled_share_inside_p10_p90": 0.8, "point_balanced_share_inside_p10_p90": 0.75,
          "mean_error": 0.2, "mean_error_shift_adjusted": 0.1, "forecasts": []}  # fmt: skip
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r.init_db()
        r.save_forecast("fc_20261201_test:prospective", project["run_id"], "calibration", {}, pc)
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "overview.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Välin sisällä"] == "0.75" and values["Keskimääräinen virhe"] == "+0.10 θ"


def test_overview_chart_as_table_and_csv(app_env):
    """Kaavion tiedot taulukkona; ladattavana vain kyvykkyysarviot. Aikaväliä noudatetaan."""
    import pandas as pd
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "overview.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert len(at.get("download_button")) == 1
    n_before = len(at.dataframe)
    at.segmented_control(key="overview_view").set_value("table").run()
    assert not at.exception, at.exception
    assert len(at.dataframe) == n_before + 2
    models, band = at.dataframe[0].value, at.dataframe[1].value
    assert {"display_name", "theta", "is_frontier"} <= set(models.columns) and len(band)
    hi = at.slider(key="overview_range").value[1]
    mid = pd.to_datetime(models["release_date"]).median().date()
    at.slider(key="overview_range").set_value((mid, hi)).run()
    narrow = at.dataframe[0].value
    assert 0 < len(narrow) < len(models)
    assert narrow["release_date"].astype(str).min() >= str(mid)


def test_table_csv_button_is_hidden():
    """Tyylisäännön on vastattava Streamlitin painikkeen nimeä, tai CSV-lataus palaisi näkyviin."""
    import streamlit

    css = (PROJECT_ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert 'button[aria-label^="Download as CSV"]' in css
    bundle = Path(streamlit.__file__).parent / "static" / "static" / "js"
    text = "".join(p.read_text(encoding="utf-8") for p in bundle.glob("*.js"))
    assert "label:`Download as CSV`" in text and "stElementToolbar" in text


def test_overview_front_shows_answer_and_vintage_backtest(project, tmp_path, monkeypatch):
    """Etusivu: vastaus ylimpänä ja tallennettu ajankohtaan sidottu backtest (A35) kortissa."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    agg = {"n_origins": 4, "mean_origin_share": 0.84, "n_points": 30, "n_unique_models": 6}
    res = {"holdout_months": 12, "vintage": agg,
           "origins": [{"cutoff": "2026-01-01", "status": "ok"},
                       {"cutoff": "2026-06-10", "status": "ok"},
                       {"cutoff": "2026-07-01", "status": "fit_failed"}]}  # fmt: skip
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r.save_vintage_backtest(project["run_id"], {}, res)
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "overview.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert any(m.value.startswith("Korkein kyvykkyysarvio tähän mennessä on") for m in at.markdown)
    values = {m.label: m.value for m in at.metric}
    assert values["Osui P10–P90-välille"] == "0.84"
    assert any("2026-01-01 – 2026-06-10" in m.value for m in at.markdown)
    assert any("Mukana vain 6 eri mallia" in c.value for c in at.caption)
    assert "Miksi ennuste näyttää tältä?" in [s.value for s in at.subheader]


def test_data_quality_page_with_pipeline_runs(project, tmp_path, monkeypatch):
    """Datan laatu -sivu, kun päivitysajoja on (myös ajo ilman hälytyksiä ja NULL-hälytykset).
    Regressio: polars 2.x:n str.json_decode vaati dtypen ja sivu kaatui."""
    from datetime import datetime

    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r.init_db()
        r.save_pipeline_run("u1", datetime(2026, 11, 9, 7), datetime(2026, 11, 9, 7, 5), "ok",
                            [{"step": "irt:overall", "status": "ok"}], [])  # fmt: skip
        alert = {"code": "fetch_failed", "level": "warning", "message": "x"}
        r.save_pipeline_run("u2", datetime(2026, 11, 16, 7), datetime(2026, 11, 16, 7, 5),
                            "warning", [{"step": "haku:epoch_ai", "status": "failed"}],
                            [alert])  # fmt: skip
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "data_quality.py"),
                           default_timeout=120)  # fmt: skip
    at.run()
    assert not at.exception, at.exception
    counts = dict(zip(at.dataframe[0].value["run_id"], at.dataframe[0].value["n_alerts"],
                      strict=True))  # fmt: skip
    assert counts == {"u1": 0, "u2": 1}


def test_entrypoint_shows_update_status_banner(app_env):
    """K7: jokaisen sivun yläreunassa päivitystilan hälytykset (tässä: ei päivitysajoja)."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "dashboard.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert any("Automaattista päivitystä ei ole vielä ajettu" in i.value for i in at.info)


def test_simulator_refit_under_30s(app_env):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(
        str(PROJECT_ROOT / "app" / "views" / "simulator.py"), default_timeout=120
    )
    at.run()
    at.multiselect[0].select("high").run()
    t0 = time.perf_counter()
    at.button[0].click().run()
    elapsed = time.perf_counter() - t0
    assert not at.exception, at.exception
    assert elapsed < 30.0
    assert any(m.label == "Rintaman kulmakerroin" for m in at.metric)


def test_models_page_shows_result_forecast_interval(project, tmp_path, monkeypatch):
    """A40: ennusteväli ja kokeen osuvuus näkyvät mallille, jolla on testitulosennusteita."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        mid = r.get_models_overview(project["run_id"])["model_id"][0]
        bids = r.get_benchmark_params(project["run_id"])["benchmark_id"].to_list()
        r.save_result_forecasts(project["run_id"], {
            "method_version": "R1b", "validation": {"n": 397, "n_models": 102, "coverage": 0.79,
                                                     "coverage_ci_two_way": [0.71, 0.86]},
            "forecasts": {mid: {b: [0.0, 0.5, 1.0] for b in bids}},
        })  # fmt: skip
        assert r.get_latest_forecasts() == {}  # ei sekoitu kyvykkyysennusteisiin
        r._run("DELETE FROM evaluations WHERE model_id = ? AND benchmark_id = ?", [mid, bids[0]])
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "models.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert any("79 %" in c.value and "71–86 %" in c.value for c in at.caption)


def test_weekly_page_shows_selected_week(project, tmp_path, monkeypatch):
    """A42: uusin viikko oletuksena, vanhan voi valita, ja mallin nimi ei muotoile tekstiä."""
    from streamlit.testing.v1 import AppTest
    from test_weekly import review

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        for end in ("2026-12-14", "2026-12-21"):
            r.save_weekly_review(project["run_id"], review(end=end))
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "weekly.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key="week").value == "2026-12-21"
    assert any(r"B \<1\> nousi kärkeen" in m.value for m in at.markdown)
    at.selectbox(key="week").select("2026-12-14").run()
    assert not at.exception, at.exception
    assert any("14.12.2026" in c.value for c in at.caption)


def test_scorecard_page_shows_outcomes(project, tmp_path, monkeypatch):
    """A41: osuvuus, vertailukohta ja suurin huti; etukäteen tehdyt erillään validoinnista."""
    from streamlit.testing.v1 import AppTest

    def pair(model, test, y):
        return {"model_id": model, "benchmark_id": test, "date": "2026-01-01",
                "resolved": "2026-02-01", "p10": 0.4, "p50": 0.5, "p90": 0.6, "y": y,
                "base": 0.2, "base_prev": 0.3, "method_version": "R1b"}  # fmt: skip

    root = tmp_path / "proj"
    shutil.copytree(project["root"], root)
    point = {"model_id": "x", "date": "2026-02-01", "theta": 2.0, "vintage": {"band": [1, 2, 3]}}
    vintage = {"holdout_months": 12, "vintage": {}, "origins": [
        {"status": "ok", "cutoff": "2026-01-01", "vintage_frontier_theta": 1.0,
         "points": [point]}]}  # fmt: skip
    with Repository.connect(root / "data" / "benchmark.duckdb") as r:
        r.save_vintage_backtest(project["run_id"], {}, vintage)
        r.save_result_forecasts(project["run_id"], {
            "method_version": "R1b", "n_forecasts": 9, "forecasts": {}, "validation": {},
            "validation_pairs": [pair(f"m{i}", "t", 0.55) for i in range(6)],
            "resolved": [pair("late", "t", 0.9)],
        })  # fmt: skip
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "views" / "scorecard.py"),
                           default_timeout=120)  # fmt: skip
    at.run()
    assert not at.exception, at.exception
    values = [m.value for m in at.metric if m.label == "Toteutunut osuvuus"]
    assert values == []  # malleja on alle viisi, joten prosenttilukua ei näytetä
    few = [m.value for m in at.metric if m.label == "Osumat toistaiseksi"]
    assert few == ["1/1", "0/1"]  # backtest (ei etukäteisiä toteumia) ja ratkennut huti
    text = " ".join(m.value for m in at.markdown)
    assert "**late – t**: tulos 90 %, ennuste 40–60 %" in text and "vasta 1 mallista" in text
    at.session_state["sc_tests"] = "test"
    at.run()
    assert not at.exception, at.exception
    assert [m.value for m in at.metric if m.label == "Toteutunut osuvuus"] == ["100 %"]
    at.session_state["lang"] = "en"
    at.run()
    assert not at.exception, at.exception
    shown = " ".join(m.value for m in [*at.markdown, *at.caption])
    assert "the hits are 1/1 and the error" in shown and "{" not in shown
