"""Sivu 6: ingest-ajojen loki, karanteeni ja tuntemattomat nimet."""

import json

import polars as pl
import streamlit as st

from forecaster.dashboard import ui
from forecaster.dashboard.ui import tr

st.title(tr("Datan laatu", "Data quality"))
ui.page_guide("data_quality")
token = ui.require_db()
runs, quarantine, unknown = ui.ingest_log(token)

failed = runs.filter(pl.col("status") == "failed").height
started, status_label = tr("Aloitettu", "Started"), tr("Tila", "Status")
grid = ui.metrics_grid()
grid.metric(tr("Ingest-ajoja (viim. 50)", "Ingest runs (last 50)"), runs.height)
grid.metric(tr("Epäonnistuneita", "Failed"), failed)
grid.metric(tr("Karanteenissa", "In quarantine"), quarantine.height)

st.subheader(tr("Päivitysajot", "Update runs"))
pruns = ui.pipeline_runs(token)
if pruns.is_empty():
    st.write(
        tr(
            "Ei vielä päivitysajoja. Aja `forecaster update` tai ota ajastus käyttöön.",
            "No update runs yet. Run `forecaster update` or enable the schedule.",
        )
    )
else:
    ui.table(
        pruns.with_columns(
            n_alerts=pl.Series(
                [len(json.loads(a or "[]")) for a in pruns["alerts_json"]], dtype=pl.Int64
            )
        ).select("started_at", "status", "n_alerts", "finished_at", "run_id"),
        ["started_at", "status", "n_alerts"],
        "pipeline_runs",
        alt=tr("Automaattisten päivitysajojen loki", "Log of automatic update runs"),
        column_config={
            "started_at": started,
            "status": status_label,
            "n_alerts": tr("Hälytyksiä", "Alerts"),
            "finished_at": tr("Valmis", "Finished"),
            "run_id": tr("Ajo", "Run"),
        },
    )
    with st.expander(tr("Uusimman ajon vaiheet", "Steps of the latest run")):
        latest = pruns.row(0, named=True)
        rows = json.loads(latest["steps_json"] or "[]")
        if rows:
            steps = pl.DataFrame(rows)
            st.dataframe(
                steps,
                hide_index=True,
                alt=tr("Uusimman päivitysajon vaiheet", "Steps of the latest update run"),
            )

st.subheader(tr("Ingest-ajot", "Ingest runs"))
ui.table(
    runs.select(
        "source_name",
        "started_at",
        "status",
        "rows_fetched",
        "rows_upserted",
        "rows_quarantined",
        "message",
    ),
    ["source_name", "started_at", "status"],
    "ingest_runs",
    alt=tr("Datan tuontiajojen loki", "Log of data import runs"),
    column_config={
        "source_name": tr("Lähde", "Source"),
        "started_at": started,
        "status": status_label,
        "rows_fetched": tr("Haettu", "Fetched"),
        "rows_upserted": tr("Tallennettu", "Stored"),
        "rows_quarantined": tr("Karanteeniin", "Quarantined"),
        "message": tr("Viesti", "Message"),
    },
)

st.subheader(
    tr("Tuntemattomat nimet (uusin ajo per lähde)", "Unknown names (latest run per source)")
)
if unknown.is_empty():
    st.write(
        tr(
            "Ei tuntemattomia nimiä – tai ajot on tehty ennen skeemaversiota 2. "
            "Aja `forecaster ingest all`, niin nimet tallentuvat.",
            "No unknown names – or the runs were made before schema version 2. "
            "Run `forecaster ingest all` to store the names.",
        )
    )
else:
    src = st.selectbox(tr("Lähde", "Source"), sorted(unknown["source_name"].unique().to_list()))
    u = unknown.filter(pl.col("source_name") == src)
    st.dataframe(
        u.select("kind", "name"),
        hide_index=True,
        width="stretch",
        alt=tr("Tunnistamattomat nimet", "Unrecognised names"),
        column_config={"kind": tr("Tyyppi", "Type"), "name": tr("Nimi", "Name")},
    )
    st.caption(
        tr(
            "Mallien kohdistukset lisätään käsin tiedostoon config/model_aliases.yaml. "
            "Hintakannan tunnisteet: korjaa hintatiedosto tai lisää malli tiedostoon "
            "config/manual_models.yaml. "
            "Benchmarkit: config/epoch_benchmarks.yaml.",
            "Model mappings are added by hand to config/model_aliases.yaml. "
            "Price collection identifiers: correct the price file or add the model to "
            "config/manual_models.yaml. "
            "Benchmarks: config/epoch_benchmarks.yaml.",
        )
    )

st.subheader(tr("Karanteeni", "Quarantine"))
if quarantine.is_empty():
    st.write(tr("Karanteeni on tyhjä.", "The quarantine is empty."))
else:
    st.dataframe(
        quarantine, hide_index=True, alt=tr("Karanteenissa olevat rivit", "Quarantined rows")
    )
