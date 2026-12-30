"""Komentorivikäyttöliittymä: `forecaster <komento>`.

Komennot, joita ei ole vielä toteutettu, palauttavat virhekoodin 2 ja kertovat,
missä kokonaisuudessa ne toteutetaan.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from forecaster import __version__
from forecaster.config import (
    check_benchmark_id_conflicts,
    get_paths,
    load_anchors,
    load_benchmarks,
    load_epoch_benchmarks,
    load_manual_models,
    load_model_aliases,
    load_vendor_prices,
)

app = typer.Typer(
    help="AI Benchmark Aggregator & Forecaster",
    no_args_is_help=True,
    add_completion=False,
)

RootOption = Annotated[
    Path | None,
    typer.Option("--root", help="Projektin juurihakemisto (oletus: haetaan automaattisesti)."),
]


@app.callback()
def _setup_output() -> None:
    """Uudelleenohjattu tuloste (esim. ajastettu ajo → tiedosto) UTF-8:ksi: Windowsin
    oletusmerkistö cp1252 ei sisällä θ-merkkiä, ja tulostus kaatui UnicodeEncodeErroriin
    vasta onnistuneen päivityksen jälkeen. Konsoli (tty) kirjoittaa Unicodea jo valmiiksi."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # esim. testien CliRunner-virrat


def _not_implemented(command: str, milestone: str) -> None:
    typer.secho(
        f"'{command}' ei ole vielä toteutettu (kokonaisuus {milestone}).",
        fg=typer.colors.YELLOW,
        err=True,
    )
    raise typer.Exit(code=2)


@app.command()
def version() -> None:
    """Tulosta versio."""
    typer.echo(__version__)


@app.command("check-config")
def check_config(root: RootOption = None) -> None:
    """Validoi config/benchmarks.yaml ja config/anchors.yaml."""
    paths = get_paths(root)
    try:
        benchmarks = load_benchmarks(paths)
        anchors = load_anchors(paths)
        epoch = load_epoch_benchmarks(paths)
        aliases = load_model_aliases(paths)
        vendor = load_vendor_prices(paths)
        manual_models = load_manual_models(paths)
        check_benchmark_id_conflicts(benchmarks, epoch)
    except (FileNotFoundError, ValidationError, ValueError) as exc:
        typer.secho(f"Konfiguraatio virheellinen:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    domains = sorted({b.domain for b in epoch.benchmarks.values()})
    typer.echo(f"Projektin juuri: {paths.root}")
    typer.echo(f"Omat benchmarkit:  {len(benchmarks.benchmarks)}")
    typer.echo(f"Epoch-benchmarkit: {len(epoch.benchmarks)} ({', '.join(domains)})")
    typer.echo(f"Käsin aliakset:    {len(aliases.aliases)}")
    typer.echo(f"Käsin mallit:      {len(manual_models.models)}")
    n_vendor = sum(len(f.prices) for f in vendor)
    typer.echo(f"Omat hinnat:       {n_vendor} riviä, {len(vendor)} tiedostoa")
    typer.echo(
        f"Ankkurit:        {len(anchors.anchors)} (tila: {anchors.mode}) - "
        + ", ".join(f"{a.model_id}={a.theta:g}" for a in anchors.anchors)
    )
    typer.secho("OK", fg=typer.colors.GREEN)


@app.command("init-db")
def init_db(root: RootOption = None) -> None:
    """Alusta DuckDB-tietokanta ja synkronoi benchmarkit config/benchmarks.yaml:sta."""
    from forecaster.db.repository import Repository, SchemaVersionError

    paths = get_paths(root)
    try:
        benchmarks = load_benchmarks(paths)
    except (FileNotFoundError, ValidationError, ValueError) as exc:
        typer.secho(f"Konfiguraatio virheellinen:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    with Repository.connect(paths.db_path) as repo:
        try:
            version = repo.init_db()
        except SchemaVersionError as exc:
            typer.secho(str(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc
        n = repo.upsert_benchmarks(benchmarks.benchmarks)
        counts = repo.table_counts()

    typer.echo(f"Tietokanta: {paths.db_path} (skeemaversio {version})")
    typer.echo(f"Benchmarkeja synkronoitu: {n}")
    for table, count in counts.items():
        typer.echo(f"  {table:<22} {count}")
    typer.secho("OK", fg=typer.colors.GREEN)


@app.command()
def ingest(
    source: Annotated[
        str,
        typer.Argument(help="Lähde: epoch_ai | openrouter | llm_prices | vendor | internal | all"),
    ] = "all",
    from_path: Annotated[
        Path | None,
        typer.Option(
            "--from",
            help="Käytä paikallista tiedostoa verkon sijaan: epoch_ai = purettu kansio, "
            "openrouter/llm_prices = JSON, internal = CSV (pakollinen)",
        ),
    ] = None,
    root: RootOption = None,
) -> None:
    """Hae data lähteistä tietokantaan. 'all' = epoch_ai + openrouter + llm_prices + vendor.

    LiveBench-tulokset tulevat Epochin aineiston mukana (epoch_benchmarks.yaml).
    """
    from datetime import date

    from forecaster.db.repository import Repository
    from forecaster.ingest import epoch_ai, internal, llm_prices, openrouter, vendor_prices

    valid = {"epoch_ai", "openrouter", "llm_prices", "vendor", "internal", "all"}
    if source not in valid:
        typer.secho(f"Tuntematon lähde '{source}'. Vaihtoehdot: {sorted(valid)}", err=True)
        raise typer.Exit(code=1)
    if source == "internal" and from_path is None:
        typer.secho("internal vaatii --from <tiedosto.csv>", err=True)
        raise typer.Exit(code=1)
    if source == "all" and from_path is not None:
        typer.secho("--from ei toimi lähteen 'all' kanssa", err=True)
        raise typer.Exit(code=1)

    paths = get_paths(root)
    today = date.today()
    reports = []
    with Repository.connect(paths.db_path) as repo:
        repo.init_db()
        repo.upsert_benchmarks(load_benchmarks(paths).benchmarks)
        try:
            if source in ("epoch_ai", "all"):
                extracted = from_path or epoch_ai.fetch(paths, today)
                reports.append(epoch_ai.ingest(repo, paths, extracted))
            if source in ("openrouter", "all"):
                payload = from_path or openrouter.fetch(paths, today)
                reports.append(openrouter.ingest(repo, paths, payload, today))
            if source in ("llm_prices", "all"):
                hist = from_path or llm_prices.fetch(paths, today)
                reports.append(llm_prices.ingest(repo, paths, hist))
            if source in ("vendor", "all"):
                reports.append(vendor_prices.ingest(repo, paths))
            if source == "internal":
                reports.append(internal.ingest(repo, paths, from_path))
        except Exception as exc:
            for r in reports:
                typer.echo(r.summary())
            typer.secho(f"Ingest epäonnistui: {type(exc).__name__}: {exc}", fg="red", err=True)
            raise typer.Exit(code=1) from exc
    for r in reports:
        typer.echo(r.summary())
    typer.secho("OK", fg=typer.colors.GREEN)


@app.command()
def fit(
    domain: Annotated[str, typer.Option(help="'overall' tai yksittäinen osa-alue")] = "overall",
    no_anchors: Annotated[
        bool, typer.Option("--no-anchors", help="Sovita ilman anchors.yaml-kiinnitystä")
    ] = False,
    min_obs: Annotated[int, typer.Option(help="Mallin tulosten vähimmäismäärä")] = 3,
    no_outliers: Annotated[
        bool, typer.Option("--no-outliers", help="Ohita poikkeamien tunnistus")
    ] = False,
    report: Annotated[
        bool, typer.Option("--report/--no-report", help="Kirjoita docs/irt_diagnostiikka.md")
    ] = False,
    stability: Annotated[
        str, typer.Option(help="Vakaustesti raporttiin: none | key | all (hidas)")
    ] = "key",
    root: RootOption = None,
) -> None:
    """Sovita 2PL-IRT (karsinta → sovitus → poikkeamat → uudelleensovitus) ja tallenna θ.

    Domain-ajot linkitetään viimeisimmän overall-ajon asteikkoon.
    """
    import warnings

    from forecaster.db.repository import Repository
    from forecaster.models.diagnostics import write_report
    from forecaster.models.irt_engine import IRTConfig
    from forecaster.models.pipeline import PipelineConfig, run_fit

    if stability not in {"none", "key", "all"}:
        typer.secho("--stability: none | key | all", err=True)
        raise typer.Exit(code=1)
    paths = get_paths(root)
    anchors_cfg = load_anchors(paths)
    cfg = IRTConfig(
        anchors={} if no_anchors else {a.model_id: a.theta for a in anchors_cfg.anchors},
        anchor_mode=anchors_cfg.mode,
    )
    pcfg = PipelineConfig(min_model_obs=min_obs, detect_outliers=not no_outliers)
    with Repository.connect(paths.db_path) as repo:
        repo.init_db()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                summary = run_fit(repo, cfg, domain, pcfg)
            except ValueError as exc:
                typer.secho(f"Sovitus epäonnistui: {exc}", fg=typer.colors.RED, err=True)
                raise typer.Exit(code=1) from exc
        seen = list(dict.fromkeys(str(w.message) for w in caught))
        for w in seen:
            typer.secho(f"Varoitus: {w}", fg=typer.colors.YELLOW, err=True)
        run_id = summary.run_id
        typer.echo(
            f"Karsittu {len(summary.dropped_models)} mallia ja "
            f"{len(summary.dropped_benchmarks)} benchmarkia; "
            f"poikkeamia {summary.outliers.height} (sovituksesta poistettu "
            f"{int(summary.outliers['excluded'].sum()) if summary.outliers.height else 0})"
        )
        if report:
            out = write_report(repo, paths, summary, warnings_seen=seen, stability=stability)
            typer.echo(f"Raportti: {out}")
        info = repo._one(
            "SELECT n_models, n_benchmarks, n_observations, converged FROM irt_runs "
            "WHERE run_id = ?",
            [run_id],
        )
        top = repo._pl(
            "SELECT model_id, round(theta, 2) AS theta, round(theta_se, 2) AS se "
            "FROM capability_scores WHERE run_id = ? ORDER BY theta DESC LIMIT 10",
            [run_id],
        )
    n_models, n_bench, n_obs, converged = info
    typer.echo(f"Ajo: {run_id}")
    typer.echo(f"{n_models} mallia, {n_bench} benchmarkia, {n_obs} havaintoa")
    typer.secho(
        "Konvergoi" if converged else "EI KONVERGOINUT",
        fg=typer.colors.GREEN if converged else typer.colors.RED,
    )
    typer.echo("Top 10:")
    for model_id, theta, se in top.iter_rows():
        typer.echo(f"  {theta:>6} ± {se}  {model_id}")


@app.command()
def forecast(
    n_boot: Annotated[int | None, typer.Option(help="Ohita forecast.yaml:n n_boot")] = None,
    root: RootOption = None,
) -> None:
    """Laske kyvykkyys- ja kustannusennusteet + backtest → docs/ennusteet.md."""
    from forecaster.config import load_forecast
    from forecaster.db.repository import Repository
    from forecaster.models.forecast_run import run_forecasts, write_report
    from forecaster.update import record_forecasts

    paths = get_paths(root)
    ff = load_forecast(paths)
    if n_boot is not None:
        ff = ff.model_copy(update={"n_boot": n_boot})
    with Repository.connect(paths.db_path) as repo:
        repo.init_db()
        try:
            res = run_forecasts(repo, ff)
        except ValueError as exc:
            typer.secho(f"Ennuste epäonnistui: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc
    # Heti tallennuksen jälkeen: uusinta-ajo korvaisi kannan rivin. Ennuste on jo tallessa, joten
    # kirjauksen virhe on varoitus.
    try:
        typer.echo(f"Ennustekirja: {record_forecasts(paths)} – pusku: forecaster ledger --push")
    except (RuntimeError, OSError) as exc:
        typer.secho(f"Varoitus: ennustekirjaa ei päivitetty: {exc}", fg=typer.colors.YELLOW,
                    err=True)  # fmt: skip
    out = write_report(res, paths)
    c = res.capability
    full = c["slope_per_year_full_period"]
    typer.echo(f"Rintama: {c['slope_per_year']:.2f} θ/vuosi (mediaani; koko jakson sovitus "
               f"{c['model']} {full:.2f}; {c['n_frontier']} pistettä)")  # fmt: skip
    for h in c["horizons"]:
        p = h["prediction_p10_p50_p90"]
        typer.echo(f"  +{h['months']:>2} kk: θ {p[1]:.2f} [{p[0]:.2f} – {p[2]:.2f}]")
    for label, fc in res.costs.items():
        hm = fc.get("halving_months")
        ok = fc.get("status") == "ok" and hm
        typer.echo(f"Hinta {label}: " + (f"puoliintuu {hm:.1f} kk" if ok else fc["status"]))
    for w in res.warnings:
        typer.secho(f"Varoitus: {w}", fg=typer.colors.YELLOW, err=True)
    typer.echo(f"Raportti: {out}")


@app.command("price-audit")
def price_audit(
    n_draws: Annotated[int, typer.Option(help="θ-bootstrapin drawit")] = 200,
    root: RootOption = None,
) -> None:
    """Mitkä mallit ja kuukaudet vaikuttavat kustannusennusteeseen, ja vertailu omaan
    hintakantaan → docs/hinta_auditointi.md (vain paikallinen)."""
    from forecaster.config import load_forecast
    from forecaster.db.repository import Repository
    from forecaster.models.price_audit import run_price_audit, write_audit_report

    paths = get_paths(root)
    ff = load_forecast(paths)
    with Repository.connect(paths.db_path, read_only=True) as repo:
        try:
            res = run_price_audit(repo, ff, n_draws=n_draws)
        except ValueError as exc:
            typer.secho(f"Auditointi epäonnistui: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc
    out = paths.root / "docs" / "hinta_auditointi.md"
    write_audit_report(res, out)
    for prio in (1, 2, 3):
        sub = res.table.filter(res.table["priority"] == prio)
        typer.echo(f"Prioriteetti {prio}: {sub.height} mallia, omia hintoja "
                   f"{int(sub['has_own'].sum())}")  # fmt: skip
    typer.echo(f"Raportti: {out}")


@app.command()
def validate(
    folds: Annotated[int, typer.Option(help="Ristiinvalidoinnin osat")] = 5,
    n_cal: Annotated[int, typer.Option(help="Kylmäkäynnistyksen kalibrointimallit")] = 5,
    cold_start: Annotated[
        bool, typer.Option("--cold-start/--no-cold-start", help="Testi kerrallaan pois (~1.5 min)")
    ] = True,
    root: RootOption = None,
) -> None:
    """θ-asteikon validointi (6.3): ennustaa tuloksia, joita sovitus ei nähnyt →
    docs/validointi.md."""
    import warnings
    from datetime import date

    from forecaster.db.repository import Repository
    from forecaster.models.irt_engine import IRTConfig
    from forecaster.models.quality import prune_sparse
    from forecaster.models.validation import (
        ValidationConfig,
        holdout_cv,
        summarize_cold_start,
        summarize_holdout,
        write_report,
    )
    from forecaster.models.validation import (
        cold_start as run_cold_start,
    )

    paths = get_paths(root)
    anchors = load_anchors(paths)
    irt_cfg = IRTConfig(anchors={a.model_id: a.theta for a in anchors.anchors},
                        anchor_mode=anchors.mode)  # fmt: skip
    cfg = ValidationConfig(folds=folds, n_cal=n_cal)
    with Repository.connect(paths.db_path, read_only=True) as repo:
        raw = repo.get_observation_matrix("overall", exclude_outliers=True)
        domains = repo.get_benchmark_domains()
        irt_run = repo.latest_run_id("overall")
    if raw.is_empty():
        typer.secho("Ei havaintoja – aja ensin 'forecaster ingest'", err=True)
        raise typer.Exit(code=1)
    obs = prune_sparse(raw, cfg.min_model_obs, cfg.min_benchmark_obs).obs
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        hold = summarize_holdout(holdout_cv(obs, irt_cfg, cfg), domains)
        cold = (summarize_cold_start(run_cold_start(obs, irt_cfg, cfg),
                                     n_total=obs["benchmark_id"].n_unique())
                if cold_start else {})  # fmt: skip
    note = (f"Data: sama havaintomatriisi kuin tuotantoajossa (poikkeamat pois; viimeisin "
            f"IRT-ajo `{irt_run}`), {obs.height} havaintoa.")  # fmt: skip
    out = write_report(hold, cold, cfg, paths.root / "docs" / "validointi.md",
                       as_of=date.today(), data_note=note)  # fmt: skip
    o = hold["overall"]
    typer.echo(
        f"Pois jätetyt ({hold['n']}): RMSE IRT {o['irt']['rmse']:.3f}, 1PL-tyyppinen "
        f"{o['additive']['rmse']:.3f}, testin keskiarvo {o['bench_mean']['rmse']:.3f}"
    )
    if cold:
        m = cold["median_rmse"]
        typer.echo(f"Kylmäkäynnistys ({cold['n_benchmarks']} testiä): RMSE 2PL {m['2pl']:.3f}, "
                   f"vain b {m['b_only']:.3f}, keskiarvo {m['cal_mean']:.3f}")  # fmt: skip
    typer.echo(f"Raportti: {out}")


@app.command("backtest-vintage")
def backtest_vintage(
    fetch: Annotated[
        bool, typer.Option("--fetch/--no-fetch", help="Lataa puuttuvat arkistotilannekuvat")
    ] = True,
    origins: Annotated[
        str,
        typer.Option(
            help="'auto' = lähtöpäivinä tilannekuvien päivät (data ei vanhene eikä toistu), "
            "tai kk taaksepäin pilkuin (esim. 3,6,9)"
        ),
    ] = "auto",
    n_boot: Annotated[int | None, typer.Option(help="Ohita forecast.yaml:n n_boot")] = None,
    root: RootOption = None,
) -> None:
    """Ajankohtaan sidottu backtest (6.2): IRT jokaiselle lähtöpäivälle vain silloin
    julkaistuilla tuloksilla (Epochin arkistoidut tilannekuvat) → docs/backtest_ajankohta.md."""
    from datetime import date

    from forecaster.models.vintage import run_vintage

    paths = get_paths(root)
    if origins != "auto" and not all(x.strip().isdigit() for x in origins.split(",")):
        typer.secho("--origins: esim. 3,6,9 tai auto", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    try:
        res, out = run_vintage(paths, date.today(), fetch=fetch, origins=origins, n_boot=n_boot)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    for name in ("vintage", "lookahead", "vintage_mature", "lookahead_mature"):
        a = res[name]
        if a:
            typer.echo(
                f"{name}: sisällä {a['mean_origin_share']:.2f} (lähtöpäivät) / "
                f"{a['pooled_share']:.2f} (pisteet), virhe {a['mean_error']:+.2f}, "
                f"itseisvirhe {a['mean_abs_error']:.2f}, {a['n_points']} pistettä / "
                f"{a['n_unique_models']} mallia"
            )
    for o in res["origins"]:
        if o.get("status") != "ok":
            typer.secho(f"{o['cutoff']}: {o['status']} {o.get('note', '')}",
                        fg=typer.colors.YELLOW, err=True)  # fmt: skip
    typer.echo(f"Raportti: {out}")


@app.command()
def aliases(
    source: Annotated[str, typer.Option(help="Hintalähde: openrouter | llm_prices | all")] = "all",
    all_models: Annotated[
        bool, typer.Option("--all-models", help="Myös mallit, joilla on jo hinta")
    ] = False,
    top: Annotated[int, typer.Option(help="Ehdokkaita mallia kohden")] = 3,
    min_score: Annotated[float, typer.Option(help="Pienin hyväksytty pistemäärä (0–1)")] = 0.4,
    root: RootOption = None,
) -> None:
    """Ehdota aliaksia hintalähteiden tunnistamattomille nimille (tarkista käsin).

    Oletuksena vain mallit, joilla on θ mutta ei hintaa. Hyväksytyt rivit lisätään
    tiedostoon config/model_aliases.yaml, ja ne tulevat käyttöön seuraavassa tuonnissa.
    """
    from forecaster.db.repository import Repository
    from forecaster.ingest.alias_candidates import (
        PRICE_SOURCES,
        candidates,
        load_source_names,
        yaml_line,
    )

    if source != "all" and source not in PRICE_SOURCES:
        typer.secho(f"--source: {' | '.join(PRICE_SOURCES)} | all", err=True)
        raise typer.Exit(code=1)
    paths = get_paths(root)
    with Repository.connect(paths.db_path, read_only=True) as repo:
        run_id = repo.latest_run_id("overall")
        if run_id is None:
            typer.secho("IRT-ajoa ei ole – aja ensin 'forecaster fit'", err=True)
            raise typer.Exit(code=1)
        models = repo.get_models_with_price_status(run_id)
        unknown = repo.get_unknown_names()
    if source != "all":
        unknown = unknown.filter(unknown["source_name"] == source)
    names = load_source_names(paths, unknown)
    cand = candidates(names, models, only_unpriced=not all_models, top=top, min_score=min_score)
    n_target = models.height if all_models else int((~models["has_price"]).sum())
    typer.echo(
        f"Tunnistamattomia nimiä {len(names)}, kohdemalleja {n_target}, "
        f"ehdokkaita {cand.height} ({cand['model_id'].n_unique() if cand.height else 0} mallille)"
    )
    for (model_id,), g in cand.group_by("model_id", maintain_order=True):
        m = g.row(0, named=True)
        typer.secho(
            f"\n{m['malli']} [{model_id}] – {m['valmistaja']}, julkaistu {m['julkaistu']}, "
            f"θ {m['theta']}",
            bold=True,
        )
        for r in g.iter_rows(named=True):
            gap = f"{r['päivä_ero']:+d} pv" if r["päivä_ero"] is not None else "pvm ?"
            note = f"  ⚠ {r['huom']}" if r["huom"] else ""
            typer.echo(
                f"  {r['pisteet']:.2f}  {r['source_name']:<10} {r['alias']}  "
                f'"{r["nimi_lähteessä"]}" ({r["vendor"]}, {gap}){note}'
            )
            typer.echo(f"        {yaml_line(r)}")
    if cand.height:
        typer.echo(
            "\nTarkista valmistaja, versio, koko ja päivä ennen hyväksyntää. Hyväksytyt "
            "YAML-rivit → config/model_aliases.yaml, sitten 'forecaster update'."
        )


@app.command()
def update(
    no_domains: Annotated[
        bool, typer.Option("--no-domains", help="Ohita osa-aluekohtaiset IRT-ajot")
    ] = False,
    n_boot: Annotated[int | None, typer.Option(help="Ohita forecast.yaml:n n_boot")] = None,
    publish: Annotated[
        bool,
        typer.Option(
            "--publish",
            help="Puske ennustekirja (haara forecast-ledger) ja julkaise "
            "lopuksi julkinen data (scripts/publish_public.py --push), jos kriittisiä virheitä "
            "ei ollut",
        ),
    ] = False,
    no_vintage: Annotated[
        bool,
        typer.Option(
            "--no-vintage", help="Ohita ajankohtaan sidottu backtest ja testitulosennusteet"
        ),
    ] = False,
    root: RootOption = None,
) -> None:
    """Koko päivitys: haku → tuonti → IRT (overall + osa-alueet) → ennusteet → ajankohtaan
    sidottu backtest → testitulosennusteet → viikkokatsaus → laatuportti → julkaisu
    (valinnainen).

    Tarkoitettu ajastettavaksi (scripts/schedule_update.ps1). Loki: data/logs/.
    Paluukoodi 1, jos jokin kriittinen vaihe epäonnistui.
    """
    from forecaster.power import keep_awake
    from forecaster.release_gate import run_gate
    from forecaster.update import (
        publish_hugging_face,
        publish_public,
        publish_weekly_site,
        record_forecasts,
        run_result_forecasts,
        run_update,
        run_vintage_backtest,
        run_weekly_review,
        update_forecast_ledger,
    )

    paths = get_paths(root)
    with keep_awake():  # lepotila kesken ajon pitäisi kannan lukittuna tunteja
        res = run_update(
            paths,
            domains=not no_domains,
            n_boot=n_boot,
            publish=publish_public if publish else None,
            vintage=None if no_vintage else run_vintage_backtest,
            ledger=update_forecast_ledger if publish else record_forecasts,
            gate=run_gate if publish else None,
            results=None if no_vintage else run_result_forecasts,
            weekly=run_weekly_review,
            site=publish_weekly_site if publish else None,
            hugging_face=publish_hugging_face if publish else None,
        )
    color = {"ok": "green", "warning": "yellow"}.get(res.status, "red")
    typer.secho(res.summary(), fg=color)
    if res.status == "failed":
        raise typer.Exit(code=1)


@app.command()
def ledger(
    push: Annotated[
        bool, typer.Option("--push", help="Puske haara forecast-ledger GitHubiin (ei --force)")
    ] = False,
    root: RootOption = None,
) -> None:
    """Lisää tallennetut kyvykkyysennusteet ennustekirjaan (haara forecast-ledger).

    Vanhoja ennusteita ei muuteta. forecast ja update tekevät tämän itse; update --publish
    myös puskee.
    """
    from forecaster.ledger import update_ledger

    try:
        msg = update_ledger(get_paths(root), push=push)
    except RuntimeError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from e
    typer.echo(f"Ennustekirja: {msg}" + ("" if push else " – ei puskettu (--push)"))


@app.command("forecast-results")
def forecast_results(
    report: Annotated[
        bool, typer.Option("--report", help="Kirjoita docs/validointi_testitulokset.md")
    ] = False,
    root: RootOption = None,
) -> None:
    """Ennusta testitulokset, joita malleilla ei vielä ole, ja validoi välit (A40, noin 5 min).

    Käyttää jo ladattuja tilannekuvia. Tallentaa ennusteet kantaan ja kirjaa ne ennustekirjaan.
    """
    from datetime import date

    from forecaster.models.result_forecast import run_and_save
    from forecaster.update import record_forecasts

    paths = get_paths(root)
    try:
        r = run_and_save(paths, date.today(), report=report)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    v = r["validation"]
    typer.echo(f"{r['n_forecasts']} ennustetta. Validointi: {v['n']} tulosta, välin osuvuus "
               f"{v['coverage']:.2f} (tavoite 0.80), RMSE {v['rmse']['p50']:.3f}")  # fmt: skip
    try:
        typer.echo(f"Ennustekirja: {record_forecasts(paths)}")
    except RuntimeError as exc:
        typer.secho(f"Ennustekirjaa ei päivitetty: {exc}", fg=typer.colors.YELLOW, err=True)


@app.command()
def weekly(
    push: Annotated[
        bool, typer.Option("--push", help="Julkaise staattiset sivut ja RSS (gh-pages)")
    ] = False,
    root: RootOption = None,
) -> None:
    """Tallenna puuttuvat viikkokatsaukset (A42, noin minuutti per viikko)."""
    from datetime import date

    from forecaster.update import publish_weekly_site, run_weekly_review

    paths = get_paths(root)
    typer.echo(f"Viikkokatsaukset: {run_weekly_review(paths, date.today())}")
    if push:
        from forecaster.release_gate import exit_code, run_gate

        if exit_code(run_gate(paths)):  # sivuilla on samat luvut kuin julkisessa kannassa
            typer.secho("Sivuja ei julkaistu: laatuportti estää (ks. check-release).",
                        fg=typer.colors.RED, err=True)  # fmt: skip
            raise typer.Exit(code=1)
        try:
            typer.echo(f"Sivut: {publish_weekly_site(paths)}")
        except RuntimeError as exc:
            typer.secho(f"Sivuja ei julkaistu: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc


@app.command()
def site(
    out: Annotated[Path, typer.Option("--out", help="Kansio, johon sivut kirjoitetaan")],
    root: RootOption = None,
) -> None:
    """Rakenna staattinen sivusto (etusivu, mallisivut, viikot) kansioon esikatselua varten.

    Ei julkaise mitään: julkaisu on weekly --push tai update --publish.
    """
    from forecaster.front_site import render
    from forecaster.weekly_site import write_site

    files = render(get_paths(root))
    write_site(out, files)
    typer.echo(f"{len(files)} tiedostoa kansioon {out}")


@app.command("open-data")
def open_data_(
    out: Annotated[Path, typer.Option("--out", help="Kansio, johon tiedostot kirjoitetaan")],
    root: RootOption = None,
) -> None:
    """Kokoa avoimen datan taulut (Parquet) ja datakortti kansioon esikatselua varten (A48).

    Ei julkaise mitään: julkaisu on publish-hf tai update --publish.
    """
    from forecaster import open_data
    from forecaster.front_site import load_public

    paths = get_paths(root)
    tables = open_data.build(paths, load_public(paths))
    open_data.write(tables, out)
    for name, df in tables.items():
        typer.echo(f"{name}: {df.height} riviä, {df.width} saraketta")


@app.command("publish-hf")
def publish_hf(
    only: Annotated[
        str | None, typer.Option("--only", help="Vain yksi: site (sivut), app (sovellus) tai data")
    ] = None,
    root: RootOption = None,
) -> None:
    """Julkaise sivusto, sovellus ja avoin data Hugging Faceen (A46, A48). Vaatii: hf auth login.

    Sovellus otetaan publish_public.py:n työkansiosta, joten aja ensin publish_public.py --push.
    """
    from forecaster import hf_publish
    from forecaster.release_gate import exit_code, run_gate

    if only not in (None, *hf_publish.TARGETS):
        allowed = ", ".join(hf_publish.TARGETS)
        raise typer.BadParameter(f"Sallitut arvot: {allowed}", param_hint="--only")
    paths = get_paths(root)
    if exit_code(run_gate(paths)):
        typer.secho("Ei julkaistu: laatuportti estää (ks. check-release).",
                    fg=typer.colors.RED, err=True)  # fmt: skip
        raise typer.Exit(code=1)
    done = hf_publish.publish(paths, only)
    typer.echo(f"Hugging Face: {done}")


@app.command("check-prices")
def check_prices(
    write: Annotated[
        bool, typer.Option("--write", help="Päivitä ennallaan olevien rivien checked-päivä")
    ] = False,
    root: RootOption = None,
) -> None:
    """Vertaa oman hintakannan voimassa olevia hintoja tarjoajien hinnastosivuihin (A47).

    Hintoja ei muuteta: muutokset, kadonneet hinnat ja käsin tarkistettavat rivit listataan
    linkkeineen. Kesto noin puoli minuuttia.
    """
    from datetime import date

    from forecaster import price_check as pc

    paths, today = get_paths(root), date.today()
    results = pc.run(paths, today)
    for status, heading, color in (
        (pc.CHANGED, "MUUTTUNUT", typer.colors.RED),
        (pc.GONE, "HINTA POISTUNUT SIVULTA", typer.colors.YELLOW),
        (pc.MANUAL, "TARKISTA KÄSIN", typer.colors.YELLOW),
    ):
        found = [r for r in results if r.status == status]
        if not found:
            continue
        typer.secho(f"\n{heading} ({len(found)})", fg=color, bold=True)
        for r in sorted(found, key=lambda r: (r.row.seller, r.row.price.model_id)):
            typer.echo(f"  {r.row.price.model_id} ({r.row.seller}): {r.detail}\n    {r.url}")
    n_ok = sum(r.status == pc.OK for r in results)
    typer.secho(f"\nEnnallaan {n_ok}/{len(results)}", fg=typer.colors.GREEN)
    if write:
        n = pc.update_checked(paths.config_dir / "vendor_prices", results, today)
        typer.echo(f"Tarkistuspäivä päivitetty {n} riville. Katso muutokset: git diff")


@app.command("check-release")
def check_release(root: RootOption = None) -> None:
    """Laatuportti: vertaa kantaa viimeksi julkaistuun (haara public-data).

    Paluukoodi 3, jos julkaisu estyy muutoksen takia, jonka voi hyväksyä tarkistuksen jälkeen, ja 1,
    jos tila on rikki. update --publish ja publish_public.py ajavat tämän itse.
    """
    from forecaster.release_gate import exit_code, run_gate

    found = run_gate(get_paths(root))
    for f in found:
        blocked = f.level == "block"
        typer.secho(f"[{'ESTÄÄ' if blocked else 'varoitus'}] {f.code}: {f.message}",
                    fg=typer.colors.RED if blocked else typer.colors.YELLOW)  # fmt: skip
    if code := exit_code(found):
        raise typer.Exit(code=code)
    typer.echo("Laatuportti: julkaisua ei estetä.")


@app.command("export-public")
def export_public(
    out: Annotated[
        Path | None,
        typer.Option(help="Kohdetiedosto (oletus: public/benchmark.duckdb projektin juuressa)"),
    ] = None,
    root: RootOption = None,
) -> None:
    """Vie julkaistava osa kannasta: vain Epoch AI -data ja siitä johdetut tulokset.

    Ei hintoja, kustannusennusteita eikä päivityslokia. Dashboard tunnistaa
    viedyn kannan ja piilottaa Kustannukset- ja Datan laatu -sivut. Kohde korvataan.
    """
    from forecaster.db.repository import Repository, SchemaVersionError

    paths = get_paths(root)
    target = out or paths.public_db_path
    if target.resolve() == paths.db_path.resolve():
        typer.secho("Kohde ei voi olla lähdekanta.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    tmp = target.with_name(target.name + ".tmp")
    tmp.unlink(missing_ok=True)
    try:
        with Repository.connect(tmp) as repo:
            counts = repo.export_public(paths.db_path)
    except (SchemaVersionError, ValueError) as exc:
        tmp.unlink(missing_ok=True)
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    tmp.replace(target)
    typer.echo(f"Julkinen kanta: {target} ({target.stat().st_size / 1e6:.1f} Mt)")
    for table, n in counts.items():
        typer.echo(f"  {table:<26} {n}")
    typer.secho("OK", fg=typer.colors.GREEN)


@app.command()
def dashboard(
    port: Annotated[int, typer.Option(help="Portti")] = 8501,
    address: Annotated[
        str,
        typer.Option(
            help="Kuunneltava osoite. Oletus 127.0.0.1 = vain tämä kone (etäkäyttö Tailscale "
            "Servella, ks. README). 0.0.0.0 näkyy koko lähiverkkoon."
        ),
    ] = "127.0.0.1",
    root: RootOption = None,
) -> None:
    """Käynnistä Streamlit-dashboard (vaatii ui-riippuvuudet). Pysäytys: Ctrl+C."""
    import os

    paths = get_paths(root)
    script = paths.root / "app" / "dashboard.py"
    if not paths.db_path.is_file():
        typer.secho("Tietokantaa ei ole – aja ensin 'forecaster init-db', 'ingest all' ja 'fit'.",
                    fg=typer.colors.YELLOW, err=True)  # fmt: skip
    # POLARS_MAX_THREADS=1: ks. app/dashboard.py (Polars + OpenMP -kaatuminen säikeissä)
    env = os.environ | {"FORECASTER_ROOT": str(paths.root), "POLARS_MAX_THREADS": "1"}
    raise typer.Exit(
        subprocess.call(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(script),
                f"--server.port={port}",
                f"--server.address={address}",
                "--browser.gatherUsageStats=false",
            ],
            env=env,
        )  # fmt: skip
    )


if __name__ == "__main__":
    app()
