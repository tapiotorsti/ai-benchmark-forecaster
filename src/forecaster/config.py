"""Projektin polut ja YAML-konfiguraation lataus Pydantic-malleiksi.

Konfiguraatio validoidaan latauksen yhteydessä, joten virheellinen YAML kaatuu
heti selkeään virheilmoitukseen eikä vasta laskennan keskellä.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Domain = Literal["coding", "math", "reasoning", "agentic", "general"]
MetricType = Literal["accuracy", "pass_at_1", "elo"]
ContaminationRisk = Literal["low", "medium", "high"]
AnchorMode = Literal["fixed", "post_hoc_linear"]

ROOT_ENV_VAR = "FORECASTER_ROOT"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Polut ----------------------------------------------------------------


class Paths(_Strict):
    root: Path

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "benchmark.duckdb"

    @property
    def public_db_path(self) -> Path:
        """Julkisen version kanta (`forecaster export-public`). Erillinen
        polku, jotta julkaisuhaaran tiedosto ei koskaan ylikirjoita paikallista kantaa."""
        return self.root / "public" / "benchmark.duckdb"


def find_project_root(start: Path | None = None) -> Path:
    """Projektin juuri: ympäristömuuttuja tai lähin `pyproject.toml` ylöspäin."""
    env = os.environ.get(ROOT_ENV_VAR)
    if env:
        return Path(env).resolve()
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / "config").is_dir():
            return candidate
    raise FileNotFoundError(
        f"Projektin juurta ei löytynyt hakemistosta {current} ylöspäin. "
        f"Aja komento projektikansiossa tai aseta {ROOT_ENV_VAR}."
    )


def get_paths(root: Path | None = None) -> Paths:
    return Paths(root=root.resolve() if root else find_project_root())


# --- Benchmarkit -----------------------------------------------------------


class BenchmarkConfig(_Strict):
    benchmark_id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    domain: Domain
    metric_type: MetricType
    raw_min: float = 0.0
    raw_max: float = 100.0
    guessing_floor: float = Field(default=0.0, ge=0.0, lt=1.0)
    contamination_risk: ContaminationRisk | None = None
    weight: float = Field(default=1.0, gt=0.0)
    release_date: date | None = None

    @model_validator(mode="after")
    def _check_range(self) -> BenchmarkConfig:
        if self.raw_max <= self.raw_min:
            raise ValueError(
                f"{self.benchmark_id}: raw_max ({self.raw_max}) pitää olla suurempi "
                f"kuin raw_min ({self.raw_min})"
            )
        return self


class BenchmarksFile(_Strict):
    benchmarks: list[BenchmarkConfig]

    @model_validator(mode="after")
    def _unique_ids(self) -> BenchmarksFile:
        ids = [b.benchmark_id for b in self.benchmarks]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"Toistuvat benchmark_id:t: {dupes}")
        return self


# --- Ankkurit --------------------------------------------------------------


class Anchor(_Strict):
    model_id: str
    theta: float


class AnchorsFile(_Strict):
    mode: AnchorMode = "fixed"
    anchors: list[Anchor]

    @model_validator(mode="after")
    def _check_anchors(self) -> AnchorsFile:
        if len(self.anchors) < 2:
            raise ValueError("Asteikon kiinnitys vaatii vähintään 2 ankkurimallia")
        ids = [a.model_id for a in self.anchors]
        if len(set(ids)) != len(ids):
            raise ValueError("Sama ankkurimalli on listattu useammin kuin kerran")
        if len({a.theta for a in self.anchors}) < 2:
            raise ValueError("Ankkureilla pitää olla vähintään kaksi eri θ-arvoa")
        return self


# --- Epoch AI -benchmarkien kuvaus (K3) -----------------------------------------


class EpochBenchmarkMap(_Strict):
    benchmark_id: str = Field(pattern=r"^[a-z0-9_]+$")
    domain: Domain
    weight: float = Field(default=1.0, gt=0.0)
    contamination_risk: ContaminationRisk | None = None
    include: bool = True
    # Pakollisia vain, jos Epochin metatiedoista puuttuu tiedosto (ECI:n ulkopuoliset testit)
    source_file: str | None = None
    score_column: str | None = None
    scale: float | None = Field(default=None, gt=0.0)
    # Todellinen katto raaka-asteikolla, jos se on julkaistusti alle Epochin score_ceilingin
    # (esim. ihmisten tarkkuus, kun osa tehtävistä on epäselviä). Lähde on pakollinen.
    score_ceiling: float | None = Field(default=None, gt=0.0)
    ceiling_source: str | None = None

    @model_validator(mode="after")
    def _ceiling_needs_source(self) -> EpochBenchmarkMap:
        if self.score_ceiling is not None and not (self.ceiling_source or "").strip():
            raise ValueError(f"{self.benchmark_id}: score_ceiling vaatii ceiling_source-lähteen")
        return self


class EpochBenchmarksFile(_Strict):
    benchmarks: dict[str, EpochBenchmarkMap]

    @model_validator(mode="after")
    def _unique_ids(self) -> EpochBenchmarksFile:
        ids = [b.benchmark_id for b in self.benchmarks.values()]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"Toistuvat benchmark_id:t epoch_benchmarks.yaml:ssa: {dupes}")
        return self


# --- Mallinimien aliakset ---------------------------------------------------------


class AliasConfig(_Strict):
    source_name: str = Field(min_length=1)
    alias: str = Field(min_length=1)
    model_id: str = Field(min_length=1)


class ModelAliasesFile(_Strict):
    aliases: list[AliasConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> ModelAliasesFile:
        keys = [(a.source_name, a.alias) for a in self.aliases]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise ValueError(f"Toistuvat aliakset: {dupes}")
        return self


class ManualModel(_Strict):
    """Käsin lisätty malli, jota Epochin datassa ei (vielä) ole. Ilman tuloksia mallilla ei
    ole θ:aa, mutta hinnat ja aliakset kohdistuvat siihen julkaisusta alkaen."""

    model_id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    display_name: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    release_date: date
    is_open_weights: bool | None = None  # None = ei tiedossa
    source: str = Field(pattern=r"^https?://")  # valmistajan julkaisutiedote
    checked: date
    note: str | None = None


class ManualModelsFile(_Strict):
    models: list[ManualModel] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> ManualModelsFile:
        ids = [m.model_id for m in self.models]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"Toistuvat model_id:t: {dupes}")
        return self


# --- Ennusteet (K5)----------------------------------------------------------------


class CostTarget(_Strict):
    label: str = Field(min_length=1)
    model_id: str = Field(min_length=1)


class ForecastFile(_Strict):
    fit_start: date
    horizons_months: list[int] = Field(min_length=1)
    n_boot: int = Field(default=1000, ge=50)
    seed: int = 0
    piecewise_window_months: int = Field(default=12, ge=3)
    piecewise_alpha: float = Field(default=0.05, gt=0, lt=1)
    backtest_holdout_months: int = Field(default=12, ge=1)
    # Liukuva backtest (A24): lähtöpäivät = as_of − k kk. Yksi lähtöpäivä on käytännössä yksi
    # havainto (virheet samanmerkkisiä), joten kalibraatio arvioidaan usealta lähtöpäivältä.
    backtest_origins_months: list[int] = Field(default_factory=lambda: [6, 12, 18, 24])
    max_theta_se: float = Field(default=1.0, gt=0)
    # Horisonttikohtainen hintalattia (A26): halvin malli, jolle taso − β·h/12 ≤ θ < taso
    # (β = rintaman kulmakerroin). False = koko markkinan halvin malli kaikilla horisonteilla.
    level_floor: bool = True
    # Pienen otoksen korjaus kyvykkyyden bootstrapiin (A27): none | inflate | auto
    # (auto = inflate, kun rintamassa on alle small_sample_max_points pistettä).
    small_sample: Literal["none", "inflate", "auto"] = "auto"
    small_sample_max_points: int = Field(default=12, ge=3)
    # Sovitusikkunan epävarmuus (A28): drawissa sovitus alkaa satunnaisesti fit_startista tai
    # as_of − w kk (w näistä). Tyhjä lista = pois.
    fit_windows_months: list[int] = Field(default_factory=list)
    # Vertailuennuste (2.6): kehitysvauhti k parhaasta mallista per vuosineljännes. 0 = pois.
    comparison_top_k: int = Field(default=0, ge=0)
    # Tulkinta (6.4, A37): vertailutestit, joilla θ-ennuste käännetään odotetuksi tulokseksi,
    # ja mitattavuusraja (suurin b + k/a testeistä, joilla a ≥ min_a ja ≥ min_models mallia).
    # Eivät muuta ennustetta (ei menetelmäversioon).
    reference_benchmarks: list[str] = Field(default_factory=list)
    measurability_k: float = Field(default=2.0, gt=0)
    measurability_min_a: float = Field(default=1.0, gt=0)
    measurability_min_models: int = Field(default=15, ge=1)
    # Mallien vertailu (A38): kaksi mallia on eroteltavissa, kun P(θ_i > θ_j) ≥ taso.
    # Ei muuta ennustetta (ei menetelmäversioon).
    comparison_level: float = Field(default=0.95, gt=0.5, lt=1)
    cost_targets: list[CostTarget] = Field(default_factory=list)


class ManualPrice(_Strict):
    model_id: str = Field(min_length=1)
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    valid_from: date | None = None
    note: str | None = None


class ManualPricesFile(_Strict):
    prices: list[ManualPrice] = Field(default_factory=list)


class VendorPrice(_Strict):
    """Oman hintakannan rivi: hinta valmistajan tai nimetyn isännän julkisesta
    hinnastosta tai julkaisutiedotteesta. USD / 1M tokenia."""

    model_id: str = Field(min_length=1)
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    # Alkupäivä on pakollinen, paitsi julkaisuhinnalle (launch: true → mallin julkaisupäivä).
    # Hinnastosta luettu nykyhinta ilman päivää siirtäisi hinnan julkaisuun ja vääristäisi
    # hintaennätykset.
    valid_from: date | None = None
    launch: bool = False
    source: str = Field(pattern=r"^https?://")  # alkuperäinen hinnasto tai tiedote
    archive: str | None = Field(default=None, pattern=r"^https?://")  # esim. Wayback-tilannekuva
    host: str | None = None  # isännän nimi; None = valmistajan oma rajapinta
    status: Literal["verified", "unverified"] = "unverified"
    # Milloin luku luettiin lähteestä tai saman tarjoajan elävästä hinnastosta (check-prices);
    # päättyneellä rivillä (ended) milloin päättyminen todettiin
    checked: date | None = None
    # Tämä tarjoaja ei enää myy mallia tästä päivästä alkaen (muut voivat myydä). Mallin
    # poistuminen kaikilta tarjoajilta kirjataan retirements-listaan.
    ended: date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _verified_needs_date(self) -> VendorPrice:
        if self.ended and self.valid_from and self.ended <= self.valid_from:
            raise ValueError(f"{self.model_id}: ended on oltava valid_from-päivän jälkeen")
        if self.status == "verified" and self.checked is None:
            raise ValueError(f"{self.model_id}: status verified vaatii checked-päivän")
        if (self.valid_from is None) != self.launch:
            raise ValueError(
                f"{self.model_id}: anna joko valid_from tai launch: true (ei molempia)"
            )
        return self


class VendorRetirement(_Strict):
    """Mallin poistuminen käytöstä: valmistajan rajapinta suljettu päivänä `retired`, joten
    malli jätetään siitä alkaen pois hintasarjasta (kaikista lähteistä). Avoimille malleille
    vain, jos mikään isäntä ei enää tarjoa mallia."""

    model_id: str = Field(min_length=1)
    retired: date
    source: str = Field(pattern=r"^https?://")
    status: Literal["verified", "unverified"] = "unverified"
    checked: date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _verified_needs_date(self) -> VendorRetirement:
        if self.status == "verified" and self.checked is None:
            raise ValueError(f"{self.model_id}: status verified vaatii checked-päivän")
        return self


class VendorGapCheck(_Strict):
    """Tarkistettu hintaero: avoimen mallin muiden lähteiden halpa hinta on todettu aidoksi
    (esim. halvempia tarjoajia kuin kirjatut isännät). `max_ratio` = karkea yläraja suhteelle
    oma hinta / muiden lähteiden hinta (kokonaisluku, jotta muun lähteen hintaa ei voi
    päätellä julkisesta tiedostosta). Viikkoajon varoitus open_price_gap vaikenee, kunnes
    suhde ylittää rajan tai kuittaus vanhenee."""

    model_id: str = Field(min_length=1)
    max_ratio: int = Field(gt=1)
    checked: date
    source: str = Field(pattern=r"^https?://")
    note: str = Field(min_length=1)


class VendorMismatchCheck(_Strict):
    """Tarkistettu poikkeama muihin lähteisiin (price_mismatch): oman hinnan rivi (model_id,
    valid_from) on todettu oikeaksi, ja ero selittyy esim. muiden lähteiden vanhentuneella
    hinnalla tai liukuvalla aliaksella. `own_lower` = oma hinta oli muita pienempi; muiden
    lähteiden hintaa ei kirjata. Ilmoitus palaa, kun suunta kääntyy, oma rivi vaihtuu (uusi
    valid_from) tai kuittaus on yli STALE_DAYS päivää vanha."""

    model_id: str = Field(min_length=1)
    valid_from: date
    own_lower: bool
    checked: date
    source: str | None = Field(default=None, pattern=r"^https?://")
    note: str = Field(min_length=1)


class VendorHostCheck(_Strict):
    """Avoin malli, jolle on vain valmistajan hinta: tarkistettu, ettei kirjattavilla
    isännillä ole hintaa mallille (`checked`). Mallia käsitellään avoimena, joten muiden
    lähteiden halvempi hinta menee oman edelle. Varoitus open_without_host vaikenee, kunnes
    kuittaus on yli STALE_DAYS päivää vanha."""

    model_id: str = Field(min_length=1)
    checked: date
    note: str = Field(min_length=1)


class VendorPricesFile(_Strict):
    provider: str = Field(min_length=1)
    prices: list[VendorPrice] = Field(default_factory=list)
    retirements: list[VendorRetirement] = Field(default_factory=list)
    gap_checks: list[VendorGapCheck] = Field(default_factory=list)
    mismatch_checks: list[VendorMismatchCheck] = Field(default_factory=list)
    host_checks: list[VendorHostCheck] = Field(default_factory=list)


class PricePage(_Strict):
    """Hinnastosivu, jolta check-prices lukee hinnat. Kentät: ks. config/price_pages.yaml."""

    table: str | None = Field(default=None, pattern=r"^https://")
    model: str | None = Field(default=None, pattern=r"^(source$|https://.*\{name\})")
    cached_first: bool = False
    window: int | None = Field(default=None, gt=0)
    gone_text: str | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> PricePage:
        if (self.table is None) == (self.model is None):
            raise ValueError("Hinnastosivu: anna joko table tai model")
        return self


class PricePageModel(_Strict):
    """Mallikohtainen poikkeus hinnastosivun lukemiseen."""

    model_id: str = Field(min_length=1)
    host: str | None = None
    name: str | None = None
    url: str | None = Field(default=None, pattern=r"^https://")
    text: list[str] = Field(default_factory=list)
    promo: bool = False
    manual: str | None = None  # syy, miksi hinta tarkistetaan käsin

    @model_validator(mode="after")
    def _url_needs_text(self) -> PricePageModel:
        if (self.url is None) != (not self.text):
            raise ValueError(f"{self.model_id}: url ja text annetaan yhdessä")
        if not (self.name or self.url or self.manual):
            raise ValueError(f"{self.model_id}: anna name, url + text tai manual")
        return self


class PricePagesFile(_Strict):
    pages: dict[str, list[PricePage]] = Field(default_factory=dict)
    models: list[PricePageModel] = Field(default_factory=list)


def load_price_pages(paths: Paths | None = None) -> PricePagesFile:
    paths = paths or get_paths()
    path = paths.config_dir / "price_pages.yaml"
    if not path.is_file():
        return PricePagesFile()
    return PricePagesFile.model_validate(_read_yaml(path))


def load_vendor_prices(paths: Paths | None = None) -> list[VendorPricesFile]:
    """Kaikki config/vendor_prices/*.yaml (yksi tiedosto valmistajaa tai isäntää kohden)."""
    paths = paths or get_paths()
    folder = paths.config_dir / "vendor_prices"
    if not folder.is_dir():
        return []
    return [VendorPricesFile.model_validate(_read_yaml(f)) for f in sorted(folder.glob("*.yaml"))]


def load_manual_prices(paths: Paths | None = None) -> ManualPricesFile:
    paths = paths or get_paths()
    path = paths.config_dir / "manual_prices.yaml"
    if not path.is_file():
        return ManualPricesFile()
    return ManualPricesFile.model_validate(_read_yaml(path))


def load_forecast(paths: Paths | None = None) -> ForecastFile:
    paths = paths or get_paths()
    return ForecastFile.model_validate(_read_yaml(paths.config_dir / "forecast.yaml"))


# --- Lataus ----------------------------------------------------------------


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Konfiguraatiotiedostoa ei löydy: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: odotettiin YAML-objektia, saatiin {type(data).__name__}")
    return data


def load_benchmarks(paths: Paths | None = None) -> BenchmarksFile:
    paths = paths or get_paths()
    return BenchmarksFile.model_validate(_read_yaml(paths.config_dir / "benchmarks.yaml"))


def load_anchors(paths: Paths | None = None) -> AnchorsFile:
    paths = paths or get_paths()
    return AnchorsFile.model_validate(_read_yaml(paths.config_dir / "anchors.yaml"))


def load_epoch_benchmarks(paths: Paths | None = None) -> EpochBenchmarksFile:
    paths = paths or get_paths()
    return EpochBenchmarksFile.model_validate(
        _read_yaml(paths.config_dir / "epoch_benchmarks.yaml")
    )


def load_model_aliases(paths: Paths | None = None) -> ModelAliasesFile:
    paths = paths or get_paths()
    path = paths.config_dir / "model_aliases.yaml"
    if not path.is_file():
        return ModelAliasesFile()
    return ModelAliasesFile.model_validate(_read_yaml(path))


def load_manual_models(paths: Paths | None = None) -> ManualModelsFile:
    paths = paths or get_paths()
    path = paths.config_dir / "manual_models.yaml"
    if not path.is_file():
        return ManualModelsFile()
    return ManualModelsFile.model_validate(_read_yaml(path))


def check_benchmark_id_conflicts(manual: BenchmarksFile, epoch: EpochBenchmarksFile) -> None:
    """benchmarks.yaml (omat testit) ja epoch_benchmarks.yaml eivät saa käyttää samaa id:tä,
    muuten ne ylikirjoittaisivat toistensa rajat tietokannassa."""
    clash = sorted(
        {b.benchmark_id for b in manual.benchmarks}
        & {b.benchmark_id for b in epoch.benchmarks.values()}
    )
    if clash:
        raise ValueError(
            f"Sama benchmark_id sekä benchmarks.yaml:ssa että epoch_benchmarks.yaml:ssa: {clash}"
        )
