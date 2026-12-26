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
from forecaster.dashboard import data, i18n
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
        st.error(tr("Tietokantaa ei löydy. Aja ensin `forecaster init-db`, "
                    "`forecaster ingest all` ja `forecaster fit`.",
                    "Database not found. Run `forecaster init-db`, `forecaster ingest all` "
                    "and `forecaster fit` first."))  # fmt: skip
        st.stop()
    return token


@st.cache_resource(show_spinner=False)
def _public_info_cached(token) -> dict | None:
    with _repo(token) as r:
        return r.public_export_info()


# Sivut: tiedosto (app/views/) → (otsikko suomeksi, englanniksi, ikoni). Julkisesta versiosta
# pois ylläpitosivu. Kustannukset-sivu on julkinen, koska julkisessa kannassa on vain oman
# hintakannan (CC0) hinnat; sivu, joka tarvitsee muita hintalähteitä, kuuluu LOCAL_ONLY_PAGESiin.
PAGES = {
    "overview.py": ("Yleiskuva", "Overview", ":material/show_chart:"),
    "weekly.py": ("Viikkokatsaus", "Weekly review", ":material/newspaper:"),
    "models.py": ("Mallit", "Models", ":material/smart_toy:"),
    "model.py": ("Mallin tiedot", "Model details", ":material/manage_search:"),
    "switch.py": ("Mallin vaihto", "Switch models", ":material/swap_horiz:"),
    "scorecard.py": ("Pistekirja", "Scorecard", ":material/scoreboard:"),
    "benchmarks.py": ("Benchmarkit", "Benchmarks", ":material/quiz:"),
    "costs.py": ("Kustannukset", "Costs", ":material/payments:"),
    "simulator.py": ("Simulaattori", "Simulator", ":material/tune:"),
    "data_quality.py": ("Datan laatu", "Data quality", ":material/fact_check:"),
    "help.py": ("Ohje", "Guide", ":material/menu_book:"),
}
LOCAL_ONLY_PAGES = {"data_quality.py"}


def page_files(public: bool, lang: str = i18n.DEFAULT) -> dict[str, tuple[str, str]]:
    """Näytettävät sivut: tiedosto → (otsikko valitulla kielellä, ikoni)."""
    return {
        f: (i18n.tr(lang, fi, en), icon)
        for f, (fi, en, icon) in PAGES.items()
        if not (public and f in LOCAL_ONLY_PAGES)
    }


def public_info() -> dict | None:
    """Julkisen kannan vientitiedot, tai None (paikallinen kanta tai ei kantaa).

    Julkisessa tilassa hinnat ovat vain omasta hintakannasta, eikä ylläpitosivuja ole."""
    token = db_token()
    return None if token[1] == 0.0 else _public_info_cached(token)


def is_public() -> bool:
    """Julkinen tila. Jos kanta on lukittu (päivitys käynnissä), julkinen on se, jos
    paikallista kantaa ei ole."""
    import duckdb

    try:
        return public_info() is not None
    except duckdb.IOException:
        return db_path() != paths().db_path


def default_lang() -> str:
    """Julkisessa versiossa oletuskieli on englanti, paikallisesti suomi."""
    return "en" if is_public() else i18n.DEFAULT


def language_selector() -> str:
    """Kielivalinta sivupalkkiin. Valinta tallentuu osoitteeseen (?lang=English tai
    ?lang=Suomi; oletuskielellä parametri puuttuu), joten linkin voi jakaa valitulla kielellä."""
    return st.sidebar.segmented_control(
        "Kieli / Language",
        list(i18n.LANGS),
        format_func=i18n.LANGS.get,
        default=default_lang(),
        required=True,
        key="lang",
        bind="query-params",
    )


def lang() -> str:
    """Valittu kieli. Kun sivu ajetaan ilman pääsivua (testit), oletuskieli."""
    value = st.session_state.get("lang")
    return value if value in i18n.LANGS else default_lang()


def tr(fi: str, en: str) -> str:
    """Teksti valitulla kielellä."""
    return i18n.tr(lang(), fi, en)


def term(key: str) -> str:
    """Termin selite help=-parametriin valitulla kielellä."""
    from forecaster.dashboard.guide import term as guide_term

    return guide_term(key, lang())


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


@st.cache_resource(show_spinner=False)
def models_with_cautious_se(token, run_id: str) -> tuple[pl.DataFrame, bool]:
    with _repo(token) as r:
        cov = r.get_theta_covariance(run_id)
        info = r.get_run_info(run_id)
    return data.with_cautious_se(models(token, run_id, "overall"), cov, info and info["converged"])


def comparison(token, run_id: str) -> data.ComparisonView | None:
    ff = forecast_file()
    return _comparison_cached(token, run_id, ff.comparison_level, ff.max_theta_se, ff.seed)


@st.cache_resource(show_spinner=False)
def observations(token, exclude_outliers: bool) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_observation_matrix("overall", exclude_outliers=exclude_outliers)


@st.cache_resource(show_spinner=False)
def benchmark_domains(token) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_benchmark_domains()


@st.cache_resource(show_spinner=False)
def model_catalog(token) -> pl.DataFrame:
    with _repo(token) as r:
        return r.get_model_catalog()


@st.cache_resource(show_spinner=False, max_entries=2)
def _vendor_files_cached(mtimes: tuple) -> list:
    from forecaster.config import load_vendor_prices

    return load_vendor_prices(paths())


def vendor_files() -> list:
    """Oma hintakanta (YAML). Välimuisti mitätöityy, kun tiedostot muuttuvat."""
    files = sorted((paths().config_dir / "vendor_prices").glob("*.yaml"))
    return _vendor_files_cached(tuple((str(f), f.stat().st_mtime) for f in files))


@st.cache_resource(show_spinner=False, max_entries=8)
def _host_prices_cached(token, run_id: str, today: date, mtimes: tuple) -> dict:
    from forecaster.config import load_vendor_prices
    from forecaster.dashboard.switch import host_prices as compute

    released = dict(models(token, run_id, "overall").select("model_id", "release_date").iter_rows())
    return compute(load_vendor_prices(paths()), released, today)


def host_prices(token, run_id: str, today: date) -> dict[str, dict[str, tuple[float, float]]]:
    """Voimassa olevat hinnat palveluntarjoajittain omasta hintakannasta (YAML, sillä kannassa
    ei ole isäntää). Välimuisti mitätöityy, kun tiedostot muuttuvat."""
    files = sorted((paths().config_dir / "vendor_prices").glob("*.yaml"))
    return _host_prices_cached(token, run_id, today, tuple(f.stat().st_mtime for f in files))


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
def current_prices(token, as_of: date) -> pl.DataFrame:
    """Voimassa oleva hinta päivänä as_of (kuukausisarjassa näkyy vasta kuun alun hinta):
    model_id, blended, input, output."""
    with _repo(token) as r:
        return r.get_price_components_at(as_of)


@st.cache_resource(show_spinner=False)
def latest_forecasts(token) -> dict[str, dict]:
    with _repo(token) as r:
        return r.get_latest_forecasts()


@st.cache_resource(show_spinner=False)
def vintage_backtest(token) -> dict | None:
    with _repo(token) as r:
        return r.get_latest_vintage_backtest()


@st.cache_resource(show_spinner=False)
def result_forecasts(token, run_id: str) -> dict | None:
    """Testitulosten ennusteet (A40), jos ne on laskettu samasta IRT-ajosta kuin sivu."""
    with _repo(token) as r:
        row = r.get_latest_result_forecasts()
    return row["result"] if row and row["irt_run_id"] == run_id else None


@st.cache_resource(show_spinner=False)
def latest_result_forecasts(token) -> dict | None:
    """Pistekirjaan (A41): uusin testitulosennusteiden ajo, vaikka IRT olisi sovitettu sen
    jälkeen uudelleen (toteumat eivät riipu θ:sta)."""
    with _repo(token) as r:
        row = r.get_latest_result_forecasts()
    return row["result"] if row else None


@st.cache_resource(show_spinner=False)
def weekly_reviews(token) -> list[dict]:
    """Viikkokatsaukset (A42) uusimmasta vanhimpaan."""
    with _repo(token) as r:
        return r.get_weekly_reviews()


@st.cache_resource(show_spinner=False)
def frontier_scorecard(token, run_id: str) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Pistekirjan rintamarivit (A41): etukäteen tehdyt ennusteet ja backtest (A35). Samat
    ennusteet, mallit ja päivä kuin tallennetussa toteumaseurannassa (A30)."""
    from forecaster.models.forecaster import prospective_calibration
    from forecaster.models.scorecard import frontier_rows, vintage_rows

    stored = latest_forecasts(token).get("prospective") or {}
    as_of = date.fromisoformat(stored["as_of"]) if stored.get("as_of") else date.today()
    used = data.forecast_input(models(token, run_id, "overall"), forecast_file(), as_of)
    live = prospective_calibration(forecast_history(token), used, as_of)
    vb = vintage_backtest(token)
    return frontier_rows(live), vintage_rows(vb["result"] if vb else {})


@st.cache_resource(show_spinner=False)
def forecast_history(token) -> list[dict]:
    with _repo(token) as r:
        return r.get_capability_forecast_history()


def register_pages(pages: dict) -> None:
    """Pääsivu tallentaa navigaation sivut (tiedosto → st.Page), jotta sivut voivat linkittää
    toisiinsa (page_link)."""
    st.session_state["_pages"] = pages


def page_link(
    file: str, label: str, icon: str | None = None, query: dict[str, str] | None = None
) -> None:
    """Linkki toiseen sivuun. query = sivun valinnat osoitteessa (Streamlit säilyttää
    kielen itse). Ilman pääsivua (testit) sivuja ei ole rekisteröity, eikä linkkiä näytetä."""
    page = st.session_state.get("_pages", {}).get(file)
    if page is not None:
        st.page_link(page, label=label, icon=icon, query_params=query)


def header_search() -> None:
    """Mallihaku jokaisen sivun yläreunaan: valinta avaa Mallin tiedot -sivun. Valinta ei jää
    kenttään, koska kenttää ei ole Mallin tiedot -sivulla (sillä on oma hakunsa)."""
    token = db_token()
    page = st.session_state.get("_pages", {}).get("model.py")
    if token[1] == 0.0 or page is None:
        return
    names = dict(model_catalog(token).select("model_id", "display_name").iter_rows())
    if not names:
        return
    picked = st.selectbox(
        tr("Hae mallia", "Search for a model"), names, index=None, format_func=names.get,
        placeholder=tr("Hae mallia, esim. gpt5 tai claude opus",
                       "Search for a model, e.g. gpt5 or claude opus"),
        key="header_search", label_visibility="collapsed", icon=":material/search:",
    )  # fmt: skip
    if picked is not None:
        st.switch_page(page, query_params={"model": names[picked]})


@st.cache_resource(show_spinner=False)
def ingest_log(token) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    with _repo(token) as r:
        return r.get_ingest_runs(), r.get_quarantine(), r.get_unknown_names()


@st.cache_resource(show_spinner=False)
def _forecast_band_cached(token, run_id: str, domain: str, as_of: date):
    return data.forecast_band(models(token, run_id, domain), forecast_file(), as_of)


def forecast_band(token, run_id: str, domain: str, as_of: date):
    with st.spinner(tr("Lasketaan ennustekaistaa…", "Computing the forecast band…")):
        return _forecast_band_cached(token, run_id, domain, as_of)


def cost_view(token, run_id: str, target: float, as_of: date) -> dict:
    with st.spinner(tr("Lasketaan kustannusennustetta…", "Computing the cost forecast…")):
        return _cost_view_cached(token, run_id, target, as_of)


@st.cache_resource(show_spinner=False)
def _cost_view_cached(token, run_id: str, target: float, as_of: date) -> dict:
    ff = forecast_file()
    # A29: lattian kehitysvauhti samasta kyvykkyysennusteesta kuin Yleiskuva-sivulla (välimuisti)
    band = _forecast_band_cached(token, run_id, "overall", as_of)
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
        st.error(tr("IRT-ajoa ei ole. Aja ensin `forecaster fit`.",
                    "No IRT run found. Run `forecaster fit` first."))  # fmt: skip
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
        irt = f"{pub['irt_at']:%Y-%m-%d}" if pub["irt_at"] else None
        exported = f"{pub['exported_at']:%Y-%m-%d}"
        st.caption(
            tr(
                "Julkinen versio: benchmark-data vain Epoch AI:lta ja hinnat vain omasta "
                "hintakannasta (CC0). "
                + (f"IRT-sovitus {irt}, " if irt else "")
                + f"julkinen kanta viety {exported}.",
                "Public version: benchmark data from Epoch AI only, and prices from our own "
                "price collection (CC0) only. "
                + (f"IRT fit {irt}, " if irt else "")
                + f"public database exported {exported}.",
            )
        )
        return
    show = {
        "critical": lambda m: st.error(m, icon=":material/error:"),
        "warning": lambda m: st.warning(m, icon=":material/warning:"),
        "info": lambda m: st.info(m, icon=":material/info:"),
    }
    for a in health_alerts(pipeline_runs(token)):
        show[a.level](a.message)


def chart(fig, alt: str, image_name: str | None = None) -> None:
    """Kuvaaja koko leveydelle ilman zoomia/työkalupalkkia (kosketusnäytöt). image_name:
    kuvan tallennuspainike ja tiedoston nimi."""
    from forecaster.dashboard.charts import PLOTLY_CONFIG, image_config

    config = image_config(image_name) if image_name else PLOTLY_CONFIG
    st.plotly_chart(fig, width="stretch", config=config, alt=alt)


def csv_button(df: pl.DataFrame, label: str, file_name: str, key: str) -> None:
    """Näkyvä CSV-lataus; sivua ei ajeta uudelleen. BOM, jotta Excel lukee merkit oikein.
    Sarake source säilyttää lähteen, kun tiedosto irtoaa sivusta (CC BY 4.0)."""
    from forecaster.dashboard.data import CSV_SOURCE

    st.download_button(
        label,
        df.with_columns(source=pl.lit(CSV_SOURCE)).write_csv(include_bom=True, float_precision=4),
        file_name=file_name,
        mime="text/csv",
        key=key,
        icon=":material/download:",
        on_click="ignore",
    )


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
    full = st.toggle(tr("Näytä kaikki sarakkeet", "Show all columns"), key=f"cols_{key}")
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
    """Sivun "Miten tätä luetaan" -osio, oletuksena suljettuna."""
    from forecaster.dashboard.guide import page_guide_text

    with st.expander(tr("Miten tätä luetaan", "How to read this"), icon=":material/help:"):
        st.markdown(page_guide_text(page, lang()))


def license_note() -> None:
    if public_info() is not None:
        st.caption(
            tr(
                "Data: Epoch AI, https://epoch.ai/data, lisenssi CC BY 4.0 "
                "(https://creativecommons.org/licenses/by/4.0/). Tulokset on normalisoitu, ja "
                "θ-arvot, ennusteet ja vertailut on laskettu tästä datasta (IRT-sovitus). "
                "Hinnat: oma hintakanta (config/vendor_prices, CC0 1.0), joka on koottu "
                "valmistajien ja isäntien hinnastoista; lähde on merkitty jokaiselle riville. "
                "θ-asteikko: GPT-4 (kesäkuu 2023) = 0, GPT-5 = 3.5.",
                "Data: Epoch AI, https://epoch.ai/data, licence CC BY 4.0 "
                "(https://creativecommons.org/licenses/by/4.0/). Scores are normalised, and the "
                "θ values, forecasts and comparisons are computed from this data (IRT fit). "
                "Prices: our own price collection (config/vendor_prices, CC0 1.0), compiled "
                "from the price lists of model makers and hosts, with the source recorded on "
                "every row. θ scale: GPT-4 (June 2023) = 0, GPT-5 = 3.5.",
            )
        )
        return
    st.caption(
        tr(
            "Data: Epoch AI (CC BY 4.0), OpenRouter, oma hintakanta (CC0), simonw/llm-prices "
            "(ei lisenssiä – vain paikalliseen käyttöön). θ-asteikko: GPT-4 (kesäkuu 2023) = 0, "
            "GPT-5 = 3.5.",
            "Data: Epoch AI (CC BY 4.0), OpenRouter, own price collection (CC0), "
            "simonw/llm-prices (no licence – local use only). θ scale: GPT-4 (June 2023) = 0, "
            "GPT-5 = 3.5.",
        )
    )
