"""Sivu 4: iso-kyvykkyyskäyrä, θ_target-liukusäädin ja puoliintumisaika väleineen."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, ui
from forecaster.dashboard.ui import term, tr

lang = ui.lang()
mo = tr("kk", "mo")
st.title(tr("Kustannukset", "Costs"))
ui.page_guide("costs")
token = ui.require_db()
if ui.public_info() is not None:
    st.info(
        tr(
            "Hinnat ovat vain omasta hintakannasta (CC0), joka kattaa rajatun joukon malleja. "
            "Luvut voivat siksi poiketa versiosta, jossa on mukana kaikki hintalähteet: tason "
            "halvin hinta voi olla korkeampi, ja puoliintumisaika ja tila voivat erota kumpaan "
            "suuntaan tahansa. Markkinan lattia on tämän hintakannan halvin hinta.",
            "Prices come only from our own price collection (CC0), which covers a limited set "
            "of models. The figures can therefore differ from a version with all price sources: "
            "the cheapest price of a level can be higher, and the halving time and status can "
            "differ in either direction. The market price floor is the cheapest price in this "
            "collection.",
        ),
        icon=":material/info:",
    )
run_id = ui.overall_run(token)
models = ui.models(token, run_id, "overall")
ff = ui.forecast_file()
theta_of = dict(zip(models["model_id"], models["theta"], strict=True))

presets = {
    f"{t.label} (θ {theta_of[t.model_id]:.2f})": theta_of[t.model_id]
    for t in ff.cost_targets
    if t.model_id in theta_of
}
own = tr("(oma arvo)", "(custom value)")
c1, c2 = st.columns([1, 2])
preset = c1.selectbox(tr("Viitetaso", "Reference level"), [own, *presets])
lo, hi = float(models["theta"].quantile(0.05)), float(models["theta"].max())
default = presets.get(preset, 0.0)
target = c2.slider(
    tr("θ_target: halvin malli, jonka θ ≥ tämä", "θ_target: cheapest model with θ ≥ this"),
    min_value=round(lo, 1),
    max_value=round(hi, 1),
    value=float(round(default, 2)),
    step=0.05,
)

fc = ui.cost_view(token, run_id, round(target, 2), date.today())
if fc.get("status") == "insufficient":
    st.warning(tr("Ei laskettavissa: ", "Cannot be computed: ") + str(fc.get("note")))
    ui.license_note()
    st.stop()

status_badge = {
    "ok": (tr("Hinta laskee", "Price falling"), "green", ":material/trending_down:"),
    "plateau": (tr("Lasku pysähtynyt", "Decline stalled"), "orange", ":material/trending_flat:"),
    "not_declining": (tr("Hinta ei laske", "Price not falling"), "gray",
                      ":material/trending_flat:"),
    "at_floor": (tr("Markkinan lattialla", "At the market price floor"), "blue",
                 ":material/vertical_align_bottom:"),
}  # fmt: skip
h = fc["halving_months_p10_p50_p90"]


def _hl(v):
    return "∞" if v is None else f"{v:.1f}"


# Tila merkkinä: pitkä teksti katkesi mittarin isolla fontilla ("Lasku p…", 2026-11-23)
label, color, icon = status_badge.get(fc["status"], (fc["status"], "gray", None))
st.badge(label, color=color, icon=icon, help=term("cost_status"))
grid = ui.metrics_grid()
grid.metric(
    tr("Puoliintumisaika nyt", "Halving time now"),
    f"{fc['halving_months']:.1f} {mo}" if fc["halving_months"] else "–",
    help=f"{term('halving')} Bootstrap P10–P90: {_hl(h[0])} – {_hl(h[2])} {mo}.",
)
grid.metric(
    tr("Historiallinen T½", "Historical T½"),
    f"{fc['historical_halving_months']:.1f} {mo}" if fc["historical_halving_months"] else "–",
    help=term("historical_halving"),
)
cur = fc.get("current_cheapest") or {}
grid.metric(
    tr("Halvin nyt ($/1M)", "Cheapest now ($/1M)"),
    f"{cur.get('cost', float('nan')):.3g}",
    help=f"{cur.get('model_id', '–')}. {term('cheapest')}",
)
history_months = len(fc.get("monthly_cheapest") or [])
if history_months < 12:
    st.warning(
        tr(
            f"Tasolla on hintoja vain {history_months} kk, joten puoliintumisaika ja ennuste "
            "ovat hyvin epävarmoja: lyhyt jakso ei kerro, jatkuuko lasku samaa vauhtia. Välit "
            "eivät sisällä tätä epävarmuutta.",
            f"The level has prices for only {history_months} months, so the halving time and "
            "the forecast are very uncertain: a short period does not tell whether the decline "
            "continues at the same rate. The intervals do not include this uncertainty.",
        ),
        title=tr("Lyhyt hintahistoria", "Short price history"),
    )

ui.chart(
    charts.cost(
        fc["monthly_df"],
        fc["horizons_df"],
        fc.get("market_floor"),
        tr("Iso-kyvykkyyskäyrä", "Iso-capability curve") + f", θ ≥ {target:.2f}",
        lang,
    ),
    alt=tr(
        "Halvimman riittävän mallin hinta ajan funktiona ja ennuste",
        "Price of the cheapest sufficient model over time and forecast",
    ),
)
notes = []
if fc["status"] == "at_floor":
    notes.append(
        tr(
            "Taso on markkinan hintalattialla: hinta ei voi enää juuri laskea, joten "
            "kehitys näkyy kyvykkyyden nousuna samalla hinnalla.",
            "The level is at the market price floor: the price can hardly fall any further, so "
            "progress shows as rising capability at the same price.",
        )
    )
if fc.get("months_to_floor"):
    notes.append(
        tr(
            f"Nykyvauhdilla lattia saavutetaan noin {fc['months_to_floor']:.0f} kk kuluttua.",
            f"At the current rate the floor is reached in about {fc['months_to_floor']:.0f} "
            "months.",
        )
    )
model_label = tr("Malli", "Model")
notes.append(
    f"{model_label}: {fc['model']} ("
    + tr("palaisuus-/lattiatesti", "piecewise/floor test")
    + f" p = {fc['piecewise_p_value']:.3f})."
    if fc.get("piecewise_p_value") is not None
    else f"{model_label}: {fc['model']}."
)
st.caption(
    " ".join(notes)
    + tr(
        " Hinta = (3 × input + output) / 4. Ennuste on rajattu väliin "
        "[markkinan lattia, nykyinen halvin] (A17).",
        " Price = (3 × input + output) / 4. The forecast is bounded to "
        "[market price floor, current cheapest] (A17).",
    )
)

with st.expander(tr("Hintaennätykset", "Price records")):
    st.dataframe(pl.DataFrame(fc["record_lows"]), hide_index=True, width="stretch")
with st.expander(tr("Ennuste horisonteittain", "Forecast by horizon")):
    st.dataframe(fc["horizons_df"], hide_index=True, width="stretch")
ui.license_note()
