"""Sivu 4: iso-kyvykkyyskäyrä, θ_target-liukusäädin ja puoliintumisaika väleineen sekä
mallikohtainen näkymä (hinta vs. kyvykkyys, valittujen mallien hintahistoria)."""

from datetime import date

import polars as pl
import streamlit as st

from forecaster.dashboard import charts, data, ui
from forecaster.dashboard.ui import term, tr

lang = ui.lang()
mo = tr("kk", "mo")
st.title(tr("Kustannukset", "Costs"))
ui.page_guide("costs")
token = ui.require_db()
st.info(
    tr(
        "Hinnat ovat vain omasta hintakannasta (CC0), joka kattaa rajatun joukon malleja. "
        "Tason halvin hinta voi siksi olla todellista markkinahintaa korkeampi, ja "
        "puoliintumisaika ja tila voivat olla toiset kuin kattavammalla hinta-aineistolla. "
        "Markkinan lattia on tämän hintakannan halvin hinta.",
        "Prices come only from our own price collection (CC0), which covers a limited set of "
        "models. The cheapest price of a level can therefore be higher than the true market "
        "price, and the halving time and status can differ from what more complete price data "
        "would give. The market price floor is the cheapest price in this collection.",
    ),
    icon=":material/info:",
)
run_id = ui.overall_run(token)
models = ui.models(token, run_id, "overall")
ff = ui.forecast_file()
theta_of = dict(zip(models["model_id"], models["theta"], strict=True))

LEVEL, MODELS = tr("Hinta tasolla", "Price at a level"), tr("Mallit", "Models")
view = st.segmented_control(
    tr("Näkymä", "View"), [LEVEL, MODELS], default=LEVEL, key="cost_view",
    label_visibility="collapsed",
)  # fmt: skip

if view == MODELS:
    today = date.today()
    land = data.price_landscape(
        data.forecast_input(models, ff, today), ui.current_prices(token, today)
    )
    if land.is_empty():
        st.warning(
            tr(
                "Malleja, joilla on θ (θ-SE rajan sisällä) ja hinta, ei ole.",
                "There are no models with θ (θ-SE within the limit) and a price.",
            )
        )
        ui.license_note()
        st.stop()
    names = dict(zip(land["model_id"], land["display_name"], strict=True))
    selected = st.multiselect(
        tr("Valitse mallit vertailuun", "Select models to compare"),
        land.sort("display_name")["model_id"].to_list(),
        format_func=names.get,
        key="cost_models",
        placeholder=tr("Esim. kaksi kilpailijaa", "For example two competitors"),
    )
    ui.chart(
        charts.price_vs_capability(
            land, selected, tr("Nykyhinta ja kyvykkyys", "Current price and capability"), lang
        ),
        alt=tr(
            "Mallien nykyhinta kyvykkyyden funktiona, kustannusrintama korostettuna",
            "Current price of each model against capability, cost frontier highlighted",
        ),
    )
    st.caption(
        tr(
            f"{land.height} mallia, joilla on θ (θ-SE ≤ {ff.max_theta_se:g}) ja voimassa "
            f"oleva hinta {today}. Malli on kustannusrintamalla, jos mikään muu malli ei ole "
            "sitä parempi kyvykkyydessä tai hinnassa olematta huonompi toisessa. "
            "Hinta = (3 × input + output) / 4.",
            f"{land.height} models with θ (θ-SE ≤ {ff.max_theta_se:g}) and a price in effect "
            f"on {today}. A model is on the cost frontier if no other model beats it on "
            "capability or price without being worse on the other. "
            "Price = (3 × input + output) / 4.",
        )
    )
    if selected:
        hist = data.price_history(ui.prices(token, ff.fit_start, today), selected)
        now = land.filter(pl.col("model_id").is_in(selected)).select(
            pl.lit(today).alias("at"), "model_id", "blended"
        )
        hist = pl.concat([hist, now]).unique(["model_id", "at"], keep="last").sort("model_id", "at")
        st.subheader(tr("Hintahistoria", "Price history"))
        ui.chart(
            charts.price_history(hist, names, lang),
            alt=tr(
                "Valittujen mallien hinta ajan funktiona", "Price of the selected models over time"
            ),  # fmt: skip
        )
        st.caption(
            tr(
                "Hinta kunkin kuukauden alussa ja tänään. Kuukauden sisäiset muutokset näkyvät "
                "seuraavan kuun alussa (kuluvan kuun muutokset tämän päivän pisteessä).",
                "Price at the start of each month and today. Changes within a month show at "
                "the start of the next month (this month's changes in today's point).",
            )
        )
    shown = land.filter(pl.col("model_id").is_in(selected)) if selected else land
    table = shown.select(
        "display_name", "provider", "release_date", "theta", "theta_se", "blended", "input",
        "output", "on_cost_frontier",
    ).sort("theta", descending=True)  # fmt: skip
    ui.table(
        table,
        ["display_name", "theta", "blended", "input", "output", "on_cost_frontier"],
        "cost_models",
        alt=tr("Mallien hinnat ja kyvykkyys", "Prices and capability of the models"),
        column_config={
            "display_name": tr("Malli", "Model"),
            "provider": tr("Tarjoaja", "Provider"),
            "release_date": tr("Julkaistu", "Released"),
            "theta": st.column_config.NumberColumn("θ", format="%.2f"),
            "theta_se": st.column_config.NumberColumn("θ-SE", format="%.2f"),
            "blended": st.column_config.NumberColumn(
                tr("Blended $/1M", "Blended $/1M"),
                format="%.3g",
                help=tr(
                    "Yhdistetty hinta (3 × input + output) / 4",
                    "Combined price (3 × input + output) / 4",
                ),
            ),
            "input": st.column_config.NumberColumn("Input $/1M", format="%.3g"),
            "output": st.column_config.NumberColumn("Output $/1M", format="%.3g"),
            "on_cost_frontier": tr("Rintamalla", "On frontier"),
        },
    )
    ui.license_note()
    st.stop()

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
    tr("Halvin nyt ($/1M, blended)", "Cheapest now ($/1M, blended)"),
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
    st.dataframe(
        pl.DataFrame(fc["record_lows"]),
        hide_index=True,
        alt=tr("Hintaennätykset", "Price records"),
    )
with st.expander(tr("Ennuste horisonteittain", "Forecast by horizon")):
    st.dataframe(
        fc["horizons_df"],
        hide_index=True,
        alt=tr("Hintaennuste horisonteittain", "Price forecast by horizon"),
    )
ui.license_note()
