"""Streamlit-välimuisti ja yhteiset apufunktiot sivuille.

Välimuistiavaimena on tietokantatiedoston (ja WAL:n) muokkausaika: uusi `forecaster fit` tai
`ingest` mitätöi välimuistin automaattisesti. Yhteys avataan aina vain lukutilassa.

Välimuisti on `st.cache_resource` eikä `st.cache_data`: tulosta ei sarjallisteta picklellä
joka latauksella (nopeampi). Polars-taulut ovat muuttumattomia, joten saman olion jakaminen
on turvallista. Sivut eivät saa muokata palautettuja dict-olioita paikallaan.
Huom: POLARS_MAX_THREADS=1 asetetaan app/dashboard.py:ssä (säiekaatuminen, ks. siellä).
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import polars as pl
import streamlit as st

from forecaster.config import ForecastFile, Paths, get_paths, load_anchors, load_forecast
from forecaster.dashboard import data
from forecaster.db.repository import Repository

ROOT_ENV = "FORECASTER_ROOT"


def paths() -> Paths:
    root = os.environ.get(ROOT_ENV)
    return get_paths(Path(root) if root else None)


def db_path() -> Path:
    """Paikallinen kanta, tai julkinen kanta, jos paikallista ei ole (Streamlit Cloud)."""
    p = paths()
    return p.public_db_path if not p.db_path.exists() and p.public_db_path.exists() else p.db_path


def db_token() -> tuple[str, float]:
    """(polku, muokkausaika) – muuttuu, kun kantaan kirjoitetaan."""
    p = db_path()
    mtimes = [f.stat().st_mtime for f in (p, p.with_name(p.name + ".wal")) if f.exists()]
    return str(p), max(mtimes, default=0.0)


def _repo(token: tuple[str, float]) -> Repository:
    return Repository.connect(token[0], read_only=True)


def require_db() -> tuple[str, float]:
    token = db_token()
    if token[1] == 0.0:
        st.error("Tietokantaa ei löydy. Aja ensin `forecaster init-db`, `forecaster ingest all` "
                 "ja `forecaster fit`.")  # fmt: skip
        st.stop()
    return token


@st.cache_resource(show_spinner=False)
def _public_info_cached(token) -> dict | None:
    with _repo(token) as r:
        return r.public_export_info()


# Sivut: tiedosto (app/pages/) → (otsikko, ikoni). Julkisesta versiosta pois hintasivu ja
# ylläpitosivu.
PAGES = {
    "overview.py": ("Yleiskuva", ":material/show_chart:"),
    "models.py": ("Mallit", ":material/smart_toy:"),
    "benchmarks.py": ("Benchmarkit", ":material/quiz:"),
    "costs.py": ("Kustannukset", ":material/payments:"),
    "simulator.py": ("Simulaattori", ":material/tune:"),
    "data_quality.py": ("Datan laatu", ":material/fact_check:"),
}
LOCAL_ONLY_PAGES = {"costs.py", "data_quality.py"}


def page_files(public: bool) -> dict[str, tuple[str, str]]:
    return {f: v for f, v in PAGES.items() if not (public and f in LOCAL_ONLY_PAGES)}


def public_info() -> dict | None:
    """Julkisen kannan vientitiedot, tai None (paikallinen kanta tai ei kantaa).

    Julkisessa tilassa ei ole hintoja eikä ylläpitosivuja."""
    token = db_token()
    return None if token[1] == 0.0 else _public_info_cached(token)


@st.cache_resource(show_spinner=False)
def runs(token) -> dict[str, str]:
    with _repo(token) as r:
        return r.latest_runs_by_domain()


@st.cache_resource(show_spinner=False)
def run_info(token, run_id: str) -> dict | None:
    with _repo(token) as r:
        return r.get_run_info(run_id)


@st.cache_resource(show_spinner=False)
def models(token, run_id: str, domain: str) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_models_overview(run_id, domain)


@st.cache_resource(show_spinner=False)
def benchmark_params(token, run_id: str, score_run_id: str | None = None) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_benchmark_params(run_id, score_run_id)


@st.cache_resource(show_spinner=False)
def _comparison_cached(token, run_id: str, level: float, max_se: float, seed: int):
    """Asetukset ovat avaimessa, jotta niiden muutos mitätöi välimuistin."""
    with _repo(token) as r:
        cov = r.get_theta_covariance(run_id)
        info = r.get_run_info(run_id)
    ff = forecast_file()
    return data.comparison(models(token, run_id, "overall"), cov, info and info["converged"], ff)


def comparison(token, run_id: str) -> data.ComparisonView | None:
    ff = forecast_file()
    return _comparison_cached(token, run_id, ff.comparison_level, ff.max_theta_se, ff.seed)


@st.cache_resource(show_spinner=False)
def observations(token, exclude_outliers: bool) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_observation_matrix("overall", exclude_outliers=exclude_outliers)


@st.cache_resource(show_spinner=False)
def outliers(token) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_outliers()


@st.cache_resource(show_spinner=False)
def prices(token, fit_start: date, as_of: date) -> pl.DataFrame:
    ff = forecast_file()
    ff = ff.model_copy(update={"fit_start": fit_start})
    with _repo(token) as r:
        return data.price_grid(r.get_price_at_dates, ff, as_of)


@st.cache_resource(show_spinner=False)
def latest_forecasts(token) -> dict[str, dict]:
    with _repo(token) as r:
        return r.get_latest_forecasts()


@st.cache_resource(show_spinner=False)
def ingest_log(token) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    with _repo(token) as r:
        return r.get_ingest_runs(), r.get_quarantine(), r.get_unknown_names()


@st.cache_resource(show_spinner="Lasketaan ennustekaistaa…")
def forecast_band(token, run_id: str, domain: str, as_of: date):
    return data.forecast_band(models(token, run_id, domain), forecast_file(), as_of)


@st.cache_resource(show_spinner="Lasketaan kustannusennustetta…")
def cost_view(token, run_id: str, target: float, as_of: date) -> dict:
    ff = forecast_file()
    # A29: lattian kehitysvauhti samasta kyvykkyysennusteesta kuin Yleiskuva-sivulla (välimuisti)
    band = forecast_band(token, run_id, "overall", as_of)
    slope = band[1]["slope_per_year"] if band else None
    return data.cost_view(models(token, run_id, "overall"), prices(token, ff.fit_start, as_of),
                          target, ff, as_of, frontier_slope=slope)  # fmt: skip


@st.cache_resource(show_spinner=False, max_entries=32)
def simulate(token, settings_key: str, _settings: data.SimSettings):
    """Välimuisti painojen hashilla (settings_key); _settings ei ole osa avainta."""
    obs = observations(token, _settings.exclude_outliers)
    with _repo(token) as r:
        bench = r.get_benchmark_params(r.latest_run_id("overall"))
    anchors = {a.model_id: a.theta for a in load_anchors(paths()).anchors}
    res, used = data.simulate(obs, bench, anchors, _settings)
    return res, used.height


@st.cache_resource(show_spinner=False)
def _forecast_file_cached(mtime: float) -> ForecastFile:
    return load_forecast(paths())


def forecast_file() -> ForecastFile:
    f = paths().config_dir / "forecast.yaml"
    return _forecast_file_cached(f.stat().st_mtime if f.exists() else 0.0)


def overall_run(token) -> str:
    r = runs(token).get("overall")
    if r is None:
        st.error("IRT-ajoa ei ole. Aja ensin `forecaster fit`.")
        st.stop()
    return r


@st.cache_resource(show_spinner=False)
def pipeline_runs(token) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_pipeline_runs()


def status_banner() -> None:
    """Uusimman päivitysajon hälytykset ja datan ikä jokaisen sivun yläreunaan (K7)."""
    from forecaster.update import health_alerts

    token = db_token()
    if token[1] == 0.0:
        return
    if (pub := public_info()) is not None:
        st.caption(
            "Julkinen versio: vain Epoch AI:n benchmark-data, ei hintoja eikä "
            "kustannusennusteita. "
            + (f"IRT-sovitus {pub['irt_at']:%Y-%m-%d}, " if pub["irt_at"] else "")
            + f"julkinen kanta viety {pub['exported_at']:%Y-%m-%d}."
        )
        return
    show = {
        "critical": lambda m: st.error(m, icon=":material/error:"),
        "warning": lambda m: st.warning(m, icon=":material/warning:"),
        "info": lambda m: st.info(m, icon=":material/info:"),
    }
    for a in health_alerts(pipeline_runs(token)):
        show[a.level](a.message)


def chart(fig, alt: str) -> None:
    """Kuvaaja koko leveydelle ilman zoomia/työkalupalkkia (kosketusnäytöt)."""
    from forecaster.dashboard.charts import PLOTLY_CONFIG

    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, alt=alt)


def metrics_grid():
    """Tunnuslukurivi: st.grid rivittää kortit kapealla näytöllä 2 + 2 (st.columns pinoaisi
    kaikki allekkain ≤ 640 px)."""
    return st.grid(min_column_width=150)


def table(
    df: pl.DataFrame,
    compact: list[str],
    key: str,
    *,
    alt: str,
    column_config: dict | None = None,
    editor: bool = False,
    **kwargs,
):
    """Taulukko, joka näyttää oletuksena vain `compact`-sarakkeet (puhelimella luettava).
    Kytkin "Näytä kaikki sarakkeet" tuo loput; ensimmäinen sarake on kiinnitetty, joten se
    pysyy näkyvissä vaakavierityksessä. Piilotetut sarakkeet säilyvät datassa
    (data_editorin palautusarvossa on kaikki sarakkeet)."""
    full = st.toggle("Näytä kaikki sarakkeet", key=f"cols_{key}")
    cfg = dict(column_config or {})
    first = cfg.get(compact[0])
    if first is None or isinstance(first, str):
        cfg[compact[0]] = st.column_config.Column(first or compact[0], pinned=True)
    fn = st.data_editor if editor else st.dataframe
    extra = {"key": f"tbl_{key}"} if editor else {}
    return fn(
        df,
        column_order=None if full else compact,
        hide_index=True,
        width="stretch",
        column_config=cfg,
        alt=alt,
        **extra,
        **kwargs,
    )


def page_guide(page: str) -> None:
    """Sivun "Miten tätä luetaan" -osio (5.1), oletuksena suljettuna."""
    from forecaster.dashboard.guide import PAGE_GUIDES

    with st.expander("Miten tätä luetaan", icon=":material/help:"):
        st.markdown(PAGE_GUIDES[page])


def license_note() -> None:
    if public_info() is not None:
        st.caption(
            "Data: Epoch AI, https://epoch.ai/data, lisenssi CC BY 4.0 "
            "(https://creativecommons.org/licenses/by/4.0/). Tulokset on normalisoitu, ja "
            "θ-arvot, ennusteet ja vertailut on laskettu tästä datasta (IRT-sovitus). "
            "θ-asteikko: GPT-4 (kesäkuu 2023) = 0, GPT-5 = 3.5."
        )
        return
    st.caption(
        "Data: Epoch AI (CC BY 4.0), OpenRouter, simonw/llm-prices (ei lisenssiä – vain "
        "paikalliseen käyttöön). θ-asteikko: GPT-4 (kesäkuu 2023) = 0, GPT-5 = 3.5."
    )
