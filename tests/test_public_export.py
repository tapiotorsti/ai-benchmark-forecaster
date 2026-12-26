"""Julkinen kanta ja dashboardin julkinen tila.

Julkiseen kantaan saa päätyä vain Epoch AI -data (CC BY 4.0), siitä johdetut tulokset ja oman
hintakannan (CC0) hinnat: ei muiden lähteiden hintoja (llm-prices: ei lisenssiä, OpenRouter:
käyttöehdot), ei tallennettuja kustannusennusteita eikä päivityslokia.
"""

import re
import shutil
from datetime import date, datetime
from importlib.resources import files
from pathlib import Path

import pytest
from synthetic_db import pick_anchors, seed_repo
from typer.testing import CliRunner

from forecaster.cli import app
from forecaster.db.models import AliasRow, ModelRow, PriceRow
from forecaster.db.repository import (
    OWN_PRICE_SOURCES,
    PUBLIC_EXPORT_EXCLUDED,
    PUBLIC_EXPORT_TABLES,
    Repository,
    SchemaVersionError,
)
from forecaster.models.irt_engine import IRTConfig
from forecaster.models.pipeline import run_fit
from forecaster.models.synthetic import SyntheticSpec, generate

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ALLOWED_FORECASTS = {
    "capability",
    "prospective",
    "backtest_capability",
    "backtest_rolling",
    "backtest_vintage",
    "result_forecasts",
    "weekly_review",
}


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    """Projekti, jonka kannassa on Epoch-tuloksia ja kaikkea, mitä ei saa julkaista."""
    synth = generate(SyntheticSpec(n_models=40, n_benchmarks=14, seed=3))
    root = tmp_path_factory.mktemp("proj")
    shutil.copytree(PROJECT_ROOT / "config", root / "config")
    anchors = pick_anchors(synth)
    (root / "config" / "anchors.yaml").write_text(
        "anchors:\n"
        + "".join(f"  - {{model_id: {m}, theta: {v:.4f}}}\n" for m, v in anchors.items()),
        encoding="utf-8",
    )
    db = root / "data" / "benchmark.duckdb"
    repo = seed_repo(synth, path=db, source_name="epoch_ai")
    run_id = run_fit(repo, IRTConfig(anchors=anchors)).run_id
    m = sorted(synth.theta)[0]
    repo.upsert_prices(
        [PriceRow(model_id=m, valid_from=date(2025, 1, 1), source_name=s,
                  input_cost_per_1m=1.0, output_cost_per_1m=2.0)
         for s in ("llm_prices", "openrouter", "openrouter_backfill", "manual", *OWN_PRICE_SOURCES)]
    )  # fmt: skip
    # Oman hintakannan hinnat: Epoch-mallien rivit ja poistuminen julkisiksi, käsin lisätyn
    # mallin (ei julkisessa kannassa) rivit eivät
    repo.upsert_prices(
        [PriceRow(model_id=mid, valid_from=date(2025, 6, 1), source_name="vendor",
                  input_cost_per_1m=0.5, output_cost_per_1m=1.0)
         for mid in sorted(synth.theta)[1:4]]
    )  # fmt: skip
    repo.replace_retirements("vendor", [(sorted(synth.theta)[1], date(2026, 6, 1))])
    repo.upsert_aliases(
        [AliasRow(source_name=s, alias=f"{s}/{m}", model_id=m)
         for s in ("epoch_ai", "llm_prices", "openrouter")]
    )  # fmt: skip
    # Käsin lisätty malli (config/manual_models.yaml): ei Epochin tuloksia eikä aliasta
    repo.upsert_models(
        [ModelRow(model_id="manual-model", display_name="Manual", provider="X",
                  release_date=date(2026, 12, 14))]
    )  # fmt: skip
    repo.upsert_aliases(
        [AliasRow(source_name="openrouter", alias="x/manual-model", model_id="manual-model")]
    )
    repo.upsert_prices(
        [PriceRow(model_id="manual-model", valid_from=date(2026, 12, 14), source_name="vendor",
                  input_cost_per_1m=0.3, output_cost_per_1m=1.2)]
    )  # fmt: skip
    for suffix in (*ALLOWED_FORECASTS, "cost:GPT-4", "backtest_cost:GPT-4"):
        repo.save_forecast(f"fc_1:{suffix}", run_id, "x", {}, {"suffix": suffix})
    alert = {"level": "info", "code": "x", "message": "openrouter/x"}
    t = datetime(2026, 12, 1)
    repo.save_pipeline_run("u1", t, t, "warning", [], [alert])
    repo.close()
    return {"root": root, "db": db, "run_id": run_id}


@pytest.fixture(scope="module")
def public(source, tmp_path_factory):
    out = tmp_path_factory.mktemp("pub") / "public.duckdb"
    with Repository.connect(out) as r:
        counts = r.export_public(source["db"])
    return {"path": out, "counts": counts}


def test_every_schema_table_is_classified():
    """Uusi taulu on luokiteltava julkiseksi tai pois jätettäväksi ennen kuin vienti toimii."""
    sql = files("forecaster.db").joinpath("schema.sql").read_text(encoding="utf-8")
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", sql))
    assert not set(PUBLIC_EXPORT_TABLES) & PUBLIC_EXPORT_EXCLUDED
    assert tables == set(PUBLIC_EXPORT_TABLES) | PUBLIC_EXPORT_EXCLUDED


def test_export_keeps_epoch_results_and_own_prices_only(public, source):
    with Repository.connect(public["path"], read_only=True) as r:
        counts = r.table_counts()
        # Hinnoista vain oma hintakanta (CC0), ei käsin lisätyn mallin rivejä
        sources = {s for (s,) in r._run("SELECT DISTINCT source_name FROM model_prices")}
        assert sources == set(OWN_PRICE_SOURCES)
        assert counts["model_prices"] == 5
        assert r._one("SELECT count(*) FROM model_prices WHERE model_id = 'manual-model'") == (0,)
        assert counts["model_retirements"] == 1
        assert counts["pipeline_runs"] == counts["ingest_runs"] == 0
        assert counts["evaluations"] > 0 and counts["capability_scores"] > 0
        assert r.get_theta_covariance(source["run_id"]) is not None
        assert r._run("SELECT DISTINCT source_name FROM model_aliases") == [("epoch_ai",)]
        assert r._one("SELECT count(*) FROM models WHERE model_id = 'manual-model'") == (0,)
        assert counts["models"] > 1
        kept = {k.split(":", 1)[0] for k in r.get_latest_forecasts()}
        assert kept == ALLOWED_FORECASTS
        info = r.public_export_info()
        assert info["schema_version"] > 0 and info["exported_at"].date() == date.today()
        assert info["irt_at"] == r.get_run_info(source["run_id"])["created_at"]
    with Repository.connect(source["db"], read_only=True) as r:
        assert r.public_export_info() is None


def test_export_refuses_non_empty_target(public, source):
    with Repository.connect(public["path"]) as r, pytest.raises(ValueError, match="tyhjän"):
        r.export_public(source["db"])


def test_export_refuses_other_schema_version(tmp_path, source):
    old = tmp_path / "old.duckdb"
    shutil.copy(source["db"], old)
    with Repository.connect(old) as r:
        r._run("DELETE FROM schema_version")
        r._run("INSERT INTO schema_version (version) VALUES (3)")
    with Repository.connect(tmp_path / "out.duckdb") as r, pytest.raises(SchemaVersionError):
        r.export_public(old)


def test_export_refuses_other_result_sources(tmp_path, source):
    """IRT-ajot kopioidaan kokonaan, joten muu tuloslähde estää viennin ("vain Epoch")."""
    mixed = tmp_path / "mixed.duckdb"
    shutil.copy(source["db"], mixed)
    with Repository.connect(mixed) as r:
        r._run("UPDATE evaluations SET source_name = 'internal' WHERE eval_id IN "
               "(SELECT eval_id FROM evaluations LIMIT 1)")  # fmt: skip
    with (
        Repository.connect(tmp_path / "out.duckdb") as r,
        pytest.raises(ValueError, match="internal"),
    ):
        r.export_public(mixed)


def test_export_fails_if_price_source_text_remains(tmp_path, source):
    """Varmistus: myös sallitun taulun tekstikentässä oleva hintalähteen nimi pysäyttää viennin."""
    leaky = tmp_path / "leaky.duckdb"
    shutil.copy(source["db"], leaky)
    with Repository.connect(leaky) as r:
        r.save_forecast("fc_2:capability", source["run_id"], "capability", {},
                        {"note": "hinnat lähteestä openrouter"})  # fmt: skip
    with (
        Repository.connect(tmp_path / "out.duckdb") as r,
        pytest.raises(ValueError, match="openrouter"),
    ):
        r.export_public(leaky)


def test_cli_export_public(source, tmp_path):
    out = tmp_path / "site" / "benchmark.duckdb"
    cmd = ["export-public", "--root", str(source["root"]), "--out"]
    res = CliRunner().invoke(app, [*cmd, str(out)])
    assert res.exit_code == 0, res.output
    assert out.is_file() and not out.with_name(out.name + ".tmp").exists()
    assert CliRunner().invoke(app, [*cmd, str(source["db"])]).exit_code == 1


def test_dashboard_public_mode(source, public, tmp_path, monkeypatch):
    """Ilman paikallista kantaa dashboard lukee public/benchmark.duckdb:n ja näyttää julkisen
    tilan: hinnat vain omasta hintakannasta, Epochin lisenssiteksti."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(source["root"] / "config", root / "config")
    (root / "public").mkdir()
    shutil.copy(public["path"], root / "public" / "benchmark.duckdb")
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    # simulaattori: lähdemaininta näkyy jo ennen uudelleensovitusta (sivu pysähtyy st.stop()iin)
    pages = ("dashboard.py", "views/models.py", "views/benchmarks.py", "views/simulator.py",
             "views/costs.py", "views/switch.py", "views/model.py")  # fmt: skip
    for page in pages:
        at = AppTest.from_file(str(PROJECT_ROOT / "app" / page), default_timeout=120)
        at.run()
        assert not at.exception, (page, at.exception)
        captions = " ".join(c.value for c in at.caption)
        assert "creativecommons.org/licenses/by/4.0" in captions, page
        assert "llm-prices" not in captions and "OpenRouter" not in captions
        if page == "dashboard.py":
            # oletuskieli julkisessa versiossa: englanti
            assert "Public version" in captions and "IRT fit 20" in captions
        if page == "views/costs.py":
            assert any("own price collection" in i.value for i in at.info)


def test_public_mode_defaults_to_english(source, public, tmp_path, monkeypatch):
    """julkisen version oletuskieli on englanti; lisenssiteksti säilyy englanniksi."""
    from streamlit.testing.v1 import AppTest

    root = tmp_path / "proj"
    shutil.copytree(source["root"] / "config", root / "config")
    (root / "public").mkdir()
    shutil.copy(public["path"], root / "public" / "benchmark.duckdb")
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "dashboard.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["lang"] == "en"
    captions = " ".join(c.value for c in at.caption)
    assert "Public version" in captions and "creativecommons.org/licenses/by/4.0" in captions


def test_public_pages_exclude_data_quality_only():
    from forecaster.dashboard.ui import page_files

    local, public = page_files(public=False), page_files(public=True)
    assert {"costs.py", "data_quality.py"} <= set(local)
    assert set(public) == set(local) - {"data_quality.py"}


def test_local_db_takes_precedence(source, public, tmp_path, monkeypatch):
    from forecaster.dashboard import ui

    root = tmp_path / "proj"
    (root / "data").mkdir(parents=True)
    (root / "public").mkdir()
    monkeypatch.setenv("FORECASTER_ROOT", str(root))
    shutil.copy(public["path"], root / "public" / "benchmark.duckdb")
    assert ui.db_path() == root / "public" / "benchmark.duckdb"
    shutil.copy(source["db"], root / "data" / "benchmark.duckdb")
    assert ui.db_path() == root / "data" / "benchmark.duckdb"
