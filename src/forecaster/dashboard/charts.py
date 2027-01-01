"""Plotly-kuvaajat. Värit dataviz-referenssipaletista roolin mukaan:
rintama/pääsarja = kategorinen 1 (sininen), muut mallit = vaimea harmaa,
ennustekaista = sininen läpikuultava, poikkeama = tilaväri "critical" (aina selitteen kanssa).
Teema (vaalea/tumma) tulee Streamlitista (`st.plotly_chart(theme="streamlit")`).
"""

from __future__ import annotations

from datetime import date

import plotly.graph_objects as go
import polars as pl

from forecaster.dashboard import arena
from forecaster.dashboard.i18n import tr

BLUE = "#2a78d6"
ORANGE = "#eb6834"
MUTED = "#898781"
CRITICAL = "#d03b3b"
ORANGE_DARK = "#b3470f"  # numeromerkin tausta: valkoinen teksti erottuu (kontrasti > 4.5)
# Kaistat: sisempi (trendi) täyteläisempi, ulompi (ennuste) vaaleampi + katkoviivareunat, jotta
# se erottuu myös tummasta taustasta (alfa yksin katoaa tummassa teemassa).
BAND_TREND = "rgba(42,120,214,0.45)"
BAND_PRED = "rgba(42,120,214,0.20)"
BAND_PRED_EDGE = "rgba(57,135,229,0.85)"

_LAYOUT = dict(
    margin=dict(l=8, r=8, t=40, b=8),
    hovermode="closest",
    dragmode=False,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
)

# Kosketusnäyttö: vetäminen/nipistys zoomasi kuvaajan vahingossa ja työkalupalkki peitti
# selitteen. Kuvaajat ovat staattisia (hover toimii napautuksella); näkymää vaihdetaan
# sivun ohjaimilla.
PLOTLY_CONFIG = {
    "displayModeBar": False,
    "scrollZoom": False,
    "doubleClick": False,
    "responsive": True,
}


def image_config(filename: str) -> dict:
    """PLOTLY_CONFIG ja työkalupalkkiin pelkkä kuvan tallennus (aina näkyvissä)."""
    return PLOTLY_CONFIG | {
        "displayModeBar": True,
        "displaylogo": False,
        "modeBarButtons": [["toImage"]],
        "toImageButtonOptions": {"format": "png", "filename": filename, "width": 1200,
                                 "height": 640, "scale": 2},
    }  # fmt: skip


def _titled(title: str) -> dict:
    """Otsikko kuvaajan yläreunaan ja selite sen alle: oletuksena Plotlyn otsikko ja
    vaakaselite (y = 1.02) osuivat päällekkäin (2026-11-23)."""
    return dict(
        title=dict(text=title, x=0, xanchor="left", y=0.98, yanchor="top"),
        margin=dict(l=8, r=8, t=80, b=8),
    )


def _static(fig: go.Figure) -> go.Figure:
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


_PRICE_TICKS = [m * 10.0**e for e in range(-4, 5) for m in (1, 2, 5)]


def _price_axis(fig: go.Figure, lang: str) -> None:
    """Hinta-akseli log-asteikolla kokonaisin luvuin (1–2–5): Plotlyn oletus näytti
    välimerkinnät katkaistuina ("5" = 50 tai 0,5), mikä luettiin väärin (2026-12-18)."""
    fig.update_yaxes(
        type="log",
        tickmode="array",
        tickvals=_PRICE_TICKS,
        ticktext=[f"{v:g}" for v in _PRICE_TICKS],
        title_text=tr(lang, "USD / 1M tokenia (blended, log)", "USD / 1M tokens (blended, log)"),
    )


def _band(fig: go.Figure, x, lo, hi, color: str, name: str, edge: str | None = None) -> None:
    line = dict(width=1, color=edge, dash="dot") if edge else dict(width=0)
    fig.add_trace(
        go.Scatter(x=x, y=hi, mode="lines", line=line, showlegend=False, hoverinfo="skip")
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=lo,
            mode="lines",
            line=line,
            fill="tonexty",
            fillcolor=color,
            name=name,
            hoverinfo="skip",
        )
    )


def _hit_groups(rows: pl.DataFrame, lang: str):
    """Osumat sinisinä ympyröinä ja hudit oransseina rasteina (muoto erottaa ilman väriäkin)."""
    for hit, name, color, symbol in (
        (True, tr(lang, "Osui välille", "Inside the interval"), BLUE, "circle"),
        (False, tr(lang, "Ohi", "Missed"), ORANGE, "x"),
    ):
        sub = rows.filter(pl.col("inside") == hit)
        if sub.height:
            yield sub, name, dict(color=color, symbol=symbol, line=dict(width=1, color="white"))


def scorecard_intervals(models: pl.DataFrame, lang: str = "fi") -> go.Figure:
    """Pistekirja (A41): ennustettu P10–P90-väli janana ja toteuma pisteenä, malli per rivi
    (vanhin ylimpänä). models: dashboard.scorecard.per_model."""
    fig = go.Figure()
    x, y = [], []
    for r in models.iter_rows(named=True):
        x += [r["p10"], r["p90"], None]
        y += [r["label"], r["label"], None]
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines", line=dict(color=BAND_TREND, width=10), hoverinfo="skip",
        name=tr(lang, "Ennusteväli P10–P90", "Prediction interval P10–P90"),
    ))  # fmt: skip
    for sub, name, marker in _hit_groups(models, lang):
        fig.add_trace(go.Scatter(
            x=sub["y"], y=sub["label"], mode="markers", name=name, marker=marker | {"size": 11},
            customdata=sub.select("p10", "p90", pl.col("date").cast(pl.String)).rows(),
            hovertemplate="<b>%{y}</b><br>"
            + tr(lang, "toteuma", "outcome") + " θ %{x:.2f}<br>"
            + tr(lang, "ennuste", "forecast") + " %{customdata[0]:.2f}–%{customdata[1]:.2f} "
            "(%{customdata[2]})<extra></extra>",
        ))  # fmt: skip
    fig.update_layout(**_LAYOUT, height=130 + 34 * models.height)
    fig.update_xaxes(title_text=tr(lang, "Kyvykkyys θ", "Capability θ"))
    fig.update_yaxes(
        categoryorder="array", categoryarray=models["label"].to_list(), autorange="reversed"
    )
    return _static(fig)


def scorecard_scatter(rows: pl.DataFrame, lang: str = "fi") -> go.Figure:
    """Pistekirja (A41): ennustettu ja toteutunut testitulos prosentteina. Lävistäjällä
    ennuste olisi täsmälleen oikea."""
    fig = go.Figure(go.Scatter(
        x=[0, 100], y=[0, 100], mode="lines", line=dict(color=MUTED, width=1, dash="dash"),
        name=tr(lang, "Ennuste = tulos", "Forecast = score"), hoverinfo="skip",
    ))  # fmt: skip
    for sub, name, marker in _hit_groups(rows, lang):
        fig.add_trace(go.Scatter(
            x=sub["p50"] * 100, y=sub["y"] * 100, mode="markers", name=name,
            marker=marker | {"size": 8, "opacity": 0.75},
            customdata=sub.select("model", "test", pl.col("p10", "p90") * 100).rows(),
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>"
            + tr(lang, "tulos", "score") + " %{y:.0f} %<br>"
            + tr(lang, "ennuste", "forecast")
            + " %{x:.0f} % (%{customdata[2]:.0f}–%{customdata[3]:.0f})<extra></extra>",
        ))  # fmt: skip
    fig.update_layout(**_LAYOUT, height=460)
    fig.update_xaxes(title_text=tr(lang, "Ennuste, %", "Forecast, %"), range=[-2, 102])
    fig.update_yaxes(title_text=tr(lang, "Tulos, %", "Score, %"), range=[-2, 102])
    return _static(fig)


def arena_scatter(rows: pl.DataFrame, slope: float, level: float, lang: str = "fi") -> go.Figure:
    """Arena-koe (A54): testeistä laskettu θ ja ihmisten äänistä lasketut pisteet."""
    ends = [rows["theta"].min(), rows["theta"].max()]
    fig = go.Figure(go.Scatter(
        x=ends, y=[level + slope * v for v in ends], mode="lines", showlegend=False,
        line=dict(color=MUTED, width=1, dash="dash"), hoverinfo="skip",
    ))  # fmt: skip
    for far, name, color, size in zip(
        (False, True), arena.group_names(lang), (MUTED, BLUE), (7, 10), strict=True
    ):
        sub = rows.filter(pl.col("far") == far)
        fig.add_trace(go.Scatter(
            x=sub["theta"], y=sub["rating"], mode="markers+text", name=name,
            text=[r["name"] if r["named"] else "" for r in sub.iter_rows(named=True)],
            textposition=["middle left" if z > 0 else "middle right" for z in sub["z"]],
            cliponaxis=False,
            marker=dict(color=color, size=size, line=dict(width=1, color="white")),
            customdata=sub["name"].to_list(),
            hovertemplate="<b>%{customdata}</b><br>θ %{x:.1f}<br>"
            + arena.axis_titles(lang)[1] + " %{y:.0f}<extra></extra>",
        ))  # fmt: skip
    fig.update_layout(**_LAYOUT, height=460)
    x_title, y_title = arena.axis_titles(lang)
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text=y_title)
    return _static(fig)


def overview(
    scores: pl.DataFrame,
    band: pl.DataFrame | None,
    as_of: date,
    x_start: date | None = None,
    x_end: date | None = None,
    ceiling: float | None = None,
    lang: str = "fi",
) -> go.Figure:
    """θ ajan funktiona: kaikki mallit, Pareto-rintama korostettuna, ennustekaistat.

    x_start, x_end: näytettävä aikaväli (sivun liukusäädin). y-akseli rajataan välin
    pisteisiin ja kaistaan, jotta tiheä kärki erottuu.
    ceiling: mitattavuusraja (A37) vaakaviivana; sen yläpuolella ennusteen
    tarkistaminen nykyisillä testeillä on epävarmaa.
    """
    fig = go.Figure()
    if band is not None and band.height:
        x = band["date"].to_list()
        _band(
            fig,
            x,
            band["pred_p10"],
            band["pred_p90"],
            BAND_PRED,
            # Selitteen viimeinen teksti katkesi tallennetussa kuvassa (eri fontti): tilaa perään
            tr(lang, "Ennusteväli P10–P90", "Prediction interval P10–P90") + "\u2003\u2003",
            edge=BAND_PRED_EDGE,
        )
        _band(fig, x, band["trend_p10"], band["trend_p90"], BAND_TREND,
              tr(lang, "Trendin väli P10–P90", "Trend interval P10–P90"))  # fmt: skip
        fig.add_trace(
            go.Scatter(
                x=x,
                y=band["trend_p50"],
                mode="lines",
                name=tr(lang, "Trendi (P50)", "Trend (P50)"),
                line=dict(color=BLUE, width=2, dash="dash"),
                hovertemplate="%{x|%Y-%m}: θ %{y:.2f}<extra>"
                + tr(lang, "trendi", "trend")
                + "</extra>",
            )
        )
    for is_f, name, color, size in (
        (False, tr(lang, "Muut mallit", "Other models"), MUTED, 7),
        (True, tr(lang, "Pareto-rintama", "Pareto frontier"), BLUE, 10),
    ):
        sub = scores.filter(pl.col("is_frontier") == is_f)
        if sub.is_empty():
            continue
        fig.add_trace(
            go.Scatter(
                x=sub["release_date"].to_list(),
                y=sub["theta"],
                mode="markers",
                name=name,
                marker=dict(
                    color=color,
                    size=size,
                    line=dict(width=1, color="white"),
                    opacity=1.0 if is_f else 0.6,
                ),
                error_y=dict(
                    type="data",
                    array=sub["theta_se"].fill_null(0).to_list(),
                    visible=is_f,
                    thickness=1,
                    color=color,
                ),
                customdata=sub.select("display_name", "theta_se").rows(),
                hovertemplate="<b>%{customdata[0]}</b><br>%{x|%Y-%m-%d}<br>"
                "θ %{y:.2f} ± %{customdata[1]:.2f}<extra></extra>",
            )
        )
    fig.add_vline(x=as_of, line=dict(color=MUTED, width=1, dash="dot"))
    if ceiling is not None:
        fig.add_hline(
            y=ceiling,
            line=dict(color=MUTED, width=1, dash="dashdot"),
            annotation_text=tr(lang, "mitattavuusraja", "measurability limit")
            + f" θ {ceiling:.1f}",
            annotation_position="top left",
        )
    fig.update_layout(
        **_LAYOUT,
        xaxis_title=tr(lang, "Julkaisupäivä", "Release date"),
        yaxis_title=tr(lang, "Kyvykkyys θ", "Capability θ"),
        height=520,
    )
    # Lähde kulkee mukana tallennetussa kuvassa
    fig.add_annotation(
        text=tr(lang, "Data: Epoch AI, CC BY 4.0, muokattu", "Data: Epoch AI, CC BY 4.0, modified"),
        xref="paper", yref="paper", x=1, y=0, xanchor="right", yanchor="bottom",
        showarrow=False, font=dict(size=10, color=MUTED),
    )  # fmt: skip
    if x_start is not None or x_end is not None:
        lo_d = x_start or scores["release_date"].min()
        hi_d = x_end or (band["date"].max() if band is not None and band.height else as_of)
        vis = scores.filter(pl.col("release_date").is_between(lo_d, hi_d))["theta"].to_list()
        if band is not None and band.height:
            b = band.filter(pl.col("date").is_between(lo_d, hi_d))
            vis += [v for v in b["pred_p10"].to_list() + b["pred_p90"].to_list() if v is not None]
        fig.update_xaxes(range=[lo_d, hi_d])
        if ceiling is not None and vis and min(vis) <= ceiling <= max(vis) + 1.0:
            vis.append(ceiling)  # raja näkyviin, kun se on kaistan lähellä
        if vis:
            fig.update_yaxes(range=[min(vis) - 0.5, max(vis) + 0.5])
    return _static(fig)


def help_scale(scores: pl.DataFrame, best_id: str, lang: str = "fi") -> go.Figure:
    """Ohjesivu: θ-asteikko janana. Kaikki mallit harmaina pisteinä, sovitut vertailukohdat
    (GPT-4 = 0, GPT-5 = 3.5) ja korkein θ-arvio nimettyinä."""
    best = scores.row(by_predicate=pl.col("model_id") == best_id, named=True)
    rest = scores.filter(pl.col("model_id") != best_id)
    fig = go.Figure(go.Scatter(
        x=rest["theta"], y=[0] * rest.height, mode="markers",
        marker=dict(color=MUTED, size=8, opacity=0.35), customdata=rest["display_name"],
        hovertemplate="%{customdata}: θ %{x:.2f}<extra></extra>",
    ))  # fmt: skip
    named = [
        (0.0, "GPT-4", MUTED, -1),
        (3.5, "GPT-5", MUTED, -1),
        (best["theta"], tr(lang, "Korkein arvio: ", "Highest estimate: ")
         + best["display_name"],
         BLUE, 1),
    ]  # fmt: skip
    for x, name, color, side in named:
        fig.add_trace(go.Scatter(
            x=[x], y=[0], mode="markers",
            marker=dict(color=color, size=14, line=dict(width=2, color="white")),
            hovertemplate=f"{name}: θ {x:.2f}<extra></extra>",
        ))  # fmt: skip
        fig.add_annotation(
            x=x, y=0, text=f"<b>{x:.1f}</b><br>{name}", showarrow=False, yshift=34 * side,
            xanchor="right" if color == BLUE else "center", xshift=12 if color == BLUE else 0,
        )  # fmt: skip
    fig.update_layout(
        hovermode="closest", dragmode=False, showlegend=False, height=220,
        margin=dict(l=8, r=8, t=8, b=8),
    )  # fmt: skip
    fig.update_xaxes(
        title_text=tr(lang, "Kyvykkyys θ (suurempi = kyvykkäämpi)",
                      "Capability θ (higher = more capable)"),
        zeroline=False,
    )  # fmt: skip
    fig.update_yaxes(visible=False, range=[-1, 1])
    return _static(fig)


def help_forecast(
    scores: pl.DataFrame, band: pl.DataFrame, as_of: date, x_start: date, lang: str = "fi"
) -> go.Figure:
    """Ohjesivu: Yleiskuvan kaavio pelkistettynä (ilman trendin omaa kaistaa). Merkit 1–4
    selitetään kuvan alla (guide.HELP, aihe forecast), jotta tekstit eivät peitä kuvaa
    kapeallakaan näytöllä."""
    b = band.filter(pl.col("date") >= x_start)
    f = scores.filter(pl.col("is_frontier") & pl.col("release_date").is_between(x_start, as_of))
    fig = go.Figure()
    # Väli vain tästä kuusta eteenpäin: menneisyydessä se ei ole silloin tehty ennuste
    future = b.filter(pl.col("date") >= as_of.replace(day=1))
    _band(fig, future["date"].to_list(), future["pred_p10"], future["pred_p90"], BAND_PRED, "",
          edge=BAND_PRED_EDGE)  # fmt: skip
    fig.add_trace(go.Scatter(
        x=b["date"].to_list(), y=b["trend_p50"], mode="lines",
        line=dict(color=BLUE, width=2, dash="dash"),
        hovertemplate="%{x|%Y-%m}: θ %{y:.2f}<extra></extra>",
    ))  # fmt: skip
    fig.add_trace(go.Scatter(
        x=f["release_date"].to_list(), y=f["theta"], mode="markers",
        marker=dict(color=BLUE, size=10, line=dict(width=1, color="white")),
        customdata=f["display_name"],
        hovertemplate="<b>%{customdata}</b><br>%{x|%Y-%m-%d}<br>θ %{y:.2f}<extra></extra>",
    ))  # fmt: skip
    fig.add_vline(x=as_of, line=dict(color=MUTED, width=1, dash="dot"))
    lo = min([b["trend_p50"].min(), *f["theta"].to_list()]) - 0.3
    hi = max([b["pred_p90"].max(), *f["theta"].to_list()]) + 0.3
    marks = [(as_of, hi - 0.25, 0)]
    if f.height:
        first = f.sort("release_date").row(0, named=True)
        marks.insert(0, (first["release_date"], first["theta"], 24))
    if future.height:
        mid = future.row(future.height // 2, named=True)
        late = future.row(future.height * 4 // 5, named=True)
        marks += [
            (mid["date"], mid["trend_p50"], 0),
            (late["date"], (late["trend_p50"] + 2 * late["pred_p90"]) / 3, 0),
        ]
    labels = ["1", "2", "3", "4"] if f.height else ["2", "3", "4"]
    for label, (mx, my, shift) in zip(labels, marks, strict=False):
        fig.add_annotation(
            x=mx, y=my, text=f"<b>{label}</b>", showarrow=False, yshift=shift, bgcolor=ORANGE_DARK,
            borderpad=4, font=dict(color="white", size=13),
        )  # fmt: skip
    fig.update_layout(
        hovermode="closest", dragmode=False, showlegend=False, height=300,
        margin=dict(l=8, r=8, t=8, b=8), yaxis_title=tr(lang, "Kyvykkyys θ", "Capability θ"),
    )  # fmt: skip
    fig.update_yaxes(range=[lo, hi])
    return _static(fig)


def model_detail(detail: pl.DataFrame, title: str, lang: str = "fi") -> go.Figure:
    """Havaittu vs. ennustettu normalisoitu tulos benchmarkeittain (vaikeusjärjestyksessä)."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=detail["name"],
            y=detail["y_pred"],
            mode="markers",
            name=tr(lang, "Ennustettu (IRT)", "Predicted (IRT)"),
            marker=dict(symbol="line-ew-open", size=14, color=BLUE, line=dict(width=2, color=BLUE)),
            hovertemplate="%{x}<br>"
            + tr(lang, "ennuste", "predicted")
            + " %{y:.2f}<extra></extra>",
        )
    )
    if "p10" in detail.columns:
        band = detail.filter(pl.col("p10").is_not_null() & pl.col("y_obs").is_null())
        if band.height:
            fig.add_trace(
                go.Scatter(
                    x=band["name"],
                    y=band["y_pred"],
                    mode="markers",
                    name=tr(lang, "80 %:n ennusteväli", "80% forecast interval"),
                    marker=dict(size=1, color=BLUE),
                    error_y=dict(
                        type="data",
                        symmetric=False,
                        array=(band["p90"] - band["y_pred"]).clip(0),
                        arrayminus=(band["y_pred"] - band["p10"]).clip(0),
                        color=BLUE,
                        thickness=1.5,
                        width=0,
                    ),
                    customdata=band.select("p10", "p90").to_numpy(),
                    hovertemplate="%{x}<br>P10–P90 %{customdata[0]:.2f}–%{customdata[1]:.2f}"
                    "<extra></extra>",
                )
            )
    seen = detail.filter(pl.col("y_obs").is_not_null())
    for flag, name, color in (
        (False, tr(lang, "Havaittu", "Observed"), ORANGE),
        (
            True,
            tr(
                lang,
                "Havaittu – poikkeama, poistettu sovituksesta",
                "Observed – outlier, removed from the fit",
            ),
            CRITICAL,
        ),
    ):
        sub = seen.filter(pl.col("is_outlier") == flag)
        if sub.height:
            fig.add_trace(
                go.Scatter(
                    x=sub["name"],
                    y=sub["y_obs"],
                    mode="markers",
                    name=name,
                    marker=dict(size=9, color=color, symbol="x" if flag else "circle"),
                    hovertemplate="%{x}<br>"
                    + tr(lang, "havaittu", "observed")
                    + " %{y:.2f}<extra></extra>",
                )
            )
    fig.update_layout(
        **(_LAYOUT | _titled(title)),
        yaxis_title=tr(lang, "Normalisoitu tulos", "Normalised score"),
        yaxis_range=[0, 1.02],
        height=460,
        xaxis_tickangle=-45,
    )
    return _static(fig)


def benchmarks(params: pl.DataFrame, lang: str = "fi") -> go.Figure:
    """Vaikeus b vs. erottelukyky a; pisteen koko = kattavuus, väri = saturaatio."""
    fig = go.Figure(
        go.Scatter(
            x=params["difficulty_b"],
            y=params["discrimination_a"],
            mode="markers",
            marker=dict(
                size=(params["n_models"].cast(float).sqrt() * 2.5 + 4).to_list(),
                color=params["saturation"],
                colorscale=[[0, "#cde2fb"], [1, "#104281"]],
                cmin=0,
                cmax=1,
                # otsikko asteikon sivulle: yläreunassa se leikkautui (2026-12-08)
                colorbar=dict(title=dict(text=tr(lang, "Saturaatio", "Saturation"), side="right")),
                line=dict(width=1, color="white"),
            ),
            customdata=params.select("name", "domain", "n_models", "saturation").rows(),
            hovertemplate="<b>%{customdata[0]}</b> (%{customdata[1]})<br>b %{x:.2f}, a %{y:.2f}"
            + tr(
                lang,
                "<br>malleja %{customdata[2]}, saturaatio %{customdata[3]:.2f}",
                "<br>models %{customdata[2]}, saturation %{customdata[3]:.2f}",
            )
            + "<extra></extra>",  # fmt: skip
        )
    )
    fig.update_layout(
        **_LAYOUT,
        xaxis_title=tr(lang, "Vaikeus b (θ-asteikko)", "Difficulty b (θ scale)"),
        yaxis_title=tr(lang, "Erottelukyky a", "Discrimination a"),
        height=480,
    )
    return _static(fig)


def cost(
    monthly: pl.DataFrame,
    horizons: pl.DataFrame,
    floor: float | None,
    title: str,
    lang: str = "fi",
) -> go.Figure:
    """Iso-kyvykkyyskäyrä: halvin hinta tason ylittäville malleille (log-asteikko) + ennuste."""
    fig = go.Figure()
    if monthly.height:
        fig.add_trace(
            go.Scatter(
                x=monthly["month"],
                y=monthly["cost"],
                mode="lines",
                line=dict(shape="hv", color=BLUE, width=2),
                name=tr(
                    lang, "Halvin tason ylittävä malli", "Cheapest model at or above the level"
                ),
                customdata=monthly.select("model_id").rows(),
                hovertemplate="%{x|%Y-%m}: %{y:.3g} $/1M (blended)<br>%{customdata[0]}"
                "<extra></extra>",
            )
        )
    if horizons.height:
        x = (
            [monthly["month"][-1], *horizons["date"].to_list()]
            if monthly.height
            else horizons["date"].to_list()
        )
        last = [monthly["cost"][-1]] if monthly.height else []
        _band(
            fig,
            x,
            last + horizons["p10"].to_list(),
            last + horizons["p90"].to_list(),
            BAND_TREND,
            tr(lang, "Ennuste P10–P90", "Forecast P10–P90"),
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=last + horizons["p50"].to_list(),
                mode="lines+markers",
                name=tr(lang, "Ennuste (P50)", "Forecast (P50)"),
                line=dict(color=BLUE, width=2, dash="dash"),
                hovertemplate="%{x|%Y-%m}: %{y:.3g} $/1M (blended)<extra>"
                + tr(lang, "ennuste", "forecast")
                + "</extra>",
            )
        )
    if floor:
        fig.add_hline(
            y=floor,
            line=dict(color=MUTED, width=1, dash="dot"),
            annotation_text=tr(lang, "markkinan lattia", "market price floor") + f" {floor:.3g} $",
            annotation_position="bottom right",
        )
    fig.update_layout(**(_LAYOUT | _titled(title)), height=480)
    _price_axis(fig, lang)
    return _static(fig)


def price_vs_capability(
    df: pl.DataFrame, selected: list[str], title: str, lang: str = "fi"
) -> go.Figure:
    """Nykyhinta (log) θ:n funktiona: muut mallit harmaina, kustannusrintama sinisenä
    porrasviivana, valitut mallit oranssina nimineen."""
    fig = go.Figure()
    hover = (
        "%{customdata[0]}<br>θ %{x:.2f}<br>%{y:.3g} $/1M (blended)"
        "<br>input %{customdata[1]} · output %{customdata[2]} $/1M<extra></extra>"
    )

    def _custom(sub: pl.DataFrame) -> list:
        def fmt(v):
            return "–" if v is None else f"{v:.3g}"

        ins = sub["input"].to_list() if "input" in sub.columns else [None] * sub.height
        outs = sub["output"].to_list() if "output" in sub.columns else [None] * sub.height
        return [
            [n, fmt(i), fmt(o)]
            for n, i, o in zip(sub["display_name"].to_list(), ins, outs, strict=True)
        ]

    def _points(sub: pl.DataFrame, name: str, color: str, size: int, text: bool = False):
        fig.add_trace(
            go.Scatter(
                x=sub["theta"],
                y=sub["blended"],
                mode="markers+text" if text else "markers",
                marker=dict(color=color, size=size),
                text=sub["display_name"] if text else None,
                textposition="top center",
                name=name,
                customdata=_custom(sub),
                hovertemplate=hover,
            )
        )

    front = df.filter(pl.col("on_cost_frontier")).sort("theta")
    _points(df.filter(~pl.col("on_cost_frontier")), tr(lang, "Muut mallit", "Other models"),
            MUTED, 7)  # fmt: skip
    if front.height:
        fig.add_trace(
            go.Scatter(
                x=front["theta"],
                y=front["blended"],
                mode="lines+markers",
                line=dict(shape="vh", color=BLUE, width=2),
                marker=dict(color=BLUE, size=8),
                name=tr(lang, "Kustannusrintama", "Cost frontier"),
                customdata=_custom(front),
                hovertemplate=hover,
            )
        )
    sel = df.filter(pl.col("model_id").is_in(selected))
    if sel.height:
        _points(sel, tr(lang, "Valitut", "Selected"), ORANGE, 11, text=True)
    fig.update_layout(
        **(_LAYOUT | _titled(title)),
        xaxis_title=tr(lang, "kyvykkyys θ", "capability θ"),
        height=520,
    )
    _price_axis(fig, lang)
    return _static(fig)


def price_history(hist: pl.DataFrame, names: dict[str, str], lang: str = "fi") -> go.Figure:
    """Valittujen mallien hinta ajan funktiona (porrasviivat, log-asteikko)."""
    fig = go.Figure()
    for (mid,), sub in hist.group_by("model_id", maintain_order=True):
        name = names.get(mid, mid)
        fig.add_trace(
            go.Scatter(
                x=sub["at"],
                y=sub["blended"],
                mode="lines+markers",
                line=dict(shape="hv", width=2),
                name=name,
                hovertemplate=f"{name}<br>"
                + "%{x|%Y-%m-%d}: %{y:.3g} $/1M (blended)<extra></extra>",
            )
        )
    fig.update_layout(**_LAYOUT, height=400)
    _price_axis(fig, lang)
    return _static(fig)


def sim_delta(cmp: pl.DataFrame, top: int = 30, lang: str = "fi") -> go.Figure:
    """Δθ (simuloitu − tallennettu) kärkimalleille, vaakapalkit."""
    sub = cmp.filter(pl.col("theta_sim").is_not_null()).head(top).reverse()
    colors = [BLUE if d >= 0 else ORANGE for d in sub["delta"]]
    fig = go.Figure(
        go.Bar(
            x=sub["delta"],
            y=sub["display_name"],
            orientation="h",
            marker=dict(color=colors),
            hovertemplate="%{y}: Δθ %{x:+.2f}<extra></extra>",
        )
    )
    fig.update_layout(
        **_LAYOUT,
        xaxis_title=tr(lang, "Δθ (simuloitu − tallennettu)", "Δθ (simulated − saved)"),
        height=max(320, 18 * sub.height + 80),
    )
    return _static(fig)
