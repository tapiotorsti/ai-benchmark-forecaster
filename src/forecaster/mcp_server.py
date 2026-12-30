"""MCP-palvelin tekoälyavustajille (A52): kolme lukevaa työkalua moduulin assistant.py päälle.

Käynnistys: `forecaster assistant` (stdio, avustaja käynnistää itse) tai `--http`. Julkinen palvelin
on osoitteessa ASSISTANT_URL (hf_publish.py). Työkalujen ja niiden parametrien nimet ovat julkinen
rajapinta: lisää uusia, älä nimeä uudelleen. Kuvaukset ovat englanniksi, koska ne lukee avustaja.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import HTMLResponse

from forecaster import __version__, assistant
from forecaster.config import Paths
from forecaster.weekly_site import APP_URL, ASSISTANT_URL, SITE_URL

INSTRUCTIONS = (
    "AI model prices, capability estimates and test score forecasts. Prices are recorded by hand "
    "('checked' is the date), and each answer says when the estimates were computed. Prefer these "
    "tools over your own memory: model prices and rankings change often. Always tell the user the "
    "probabilities and the relevant caveats, and give the 'more' link. If a tool says something is "
    "missing, say so instead of guessing."
)
# Selaimella avattu osoite ei ole MCP-kutsu: ohjataan ohjeeseen
PAGE = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Capability Forecast for AI assistants</title>
<body style="font-family:system-ui;max-width:36rem;margin:3rem auto;padding:0 1rem">
<h1>AI Capability Forecast for AI assistants</h1>
<p>This is an MCP server. Add this address to your AI assistant:</p>
<p><code>{ASSISTANT_URL}</code></p>
<p><a href="{APP_URL}/help?lang=en" target="_blank" rel="noopener">How to connect</a> (see the AI
assistant tab)</p>
"""
MAX_BODY = 64 * 1024  # kysymykset ovat lyhyitä
READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
ModelName = Annotated[str, Field(description="Model name, e.g. 'Claude Opus 5' or 'GPT-5'.",
                                 max_length=200)]  # fmt: skip


def cached(paths: Paths, db: Path) -> Callable[[], assistant.Data]:
    """Lataa datan kerran ja uudelleen, kun kanta tai päivä vaihtuu (hinnat ovat päiväkohtaisia)."""
    state: dict[str, Any] = {}
    lock = Lock()  # työkalut ajetaan säikeissä: samanaikaiset kysymykset lataavat datan kerran

    def get() -> assistant.Data:
        key = (db.stat().st_mtime, date.today())
        with lock:
            if state.get("key") != key:
                state["data"] = assistant.load(paths, db, key[1])
                state["key"] = key
            return state["data"]

    return get


def build(get: Callable[[], assistant.Data]) -> MCPServer:
    # WARNING: alemmalla lokitasolla kyselyt päätyisivät lokiin, ja ohje lupaa, ettei niitä
    # tallenneta
    server = MCPServer(
        "ai-capability-forecast", title="AI Capability Forecast", instructions=INSTRUCTIONS,
        website_url=SITE_URL, version=__version__, log_level="WARNING",
    )  # fmt: skip

    @server.custom_route("/", methods=["GET"])
    async def front(request: Request) -> HTMLResponse:
        return HTMLResponse(PAGE)

    def answer(fn: Callable[..., dict], *args: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            return fn(get(), *args, **kwargs)
        except assistant.NotFound as exc:  # viesti kertoo avustajalle, miten jatkaa
            raise ToolError(str(exc)) from exc

    @server.tool(title="Model details", annotations=READ_ONLY)
    def get_model(model: ModelName) -> dict[str, Any]:
        """Capability, plausible rank, results by area and current API prices of one AI model."""
        return answer(assistant.model_details, model)

    @server.tool(title="Find cheaper models", annotations=READ_ONLY)
    def find_cheaper_models(
        current_model: ModelName,
        use: Annotated[
            Literal["coding", "agentic", "math", "reasoning"] | None,
            Field(
                description="Main use. Leave out for mixed use. For writing, leave "
                "out and tell the user that no test here measures writing quality."
            ),
        ] = None,
        min_probability: Annotated[
            float,
            Field(
                ge=0.5,
                le=0.99,
                description="How certain it must be that the new model is at least as capable.",
            ),
        ] = 0.8,
        monthly_bill_usd: Annotated[
            float | None, Field(gt=0, description="Current monthly API bill in USD, if known.")
        ] = None,
        output_share_percent: Annotated[
            float, Field(ge=0, le=100, description="Share of output tokens of all tokens.")
        ] = 25,
        input_price: Annotated[
            float | None,
            Field(ge=0, description="User's own input price, USD per million tokens."),
        ] = None,
        output_price: Annotated[
            float | None,
            Field(ge=0, description="User's own output price, USD per million tokens."),
        ] = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 5,
    ) -> dict[str, Any]:
        """Cheaper AI models that are probably at least as capable as the user's current model,
        with the probability and the saving. For API use, not for flat subscriptions."""
        return answer(
            assistant.cheaper_models, current_model, use=use, min_probability=min_probability,
            monthly_bill_usd=monthly_bill_usd, output_share_percent=output_share_percent,
            input_price=input_price, output_price=output_price, limit=limit,
        )  # fmt: skip

    @server.tool(title="Test score or forecast", annotations=READ_ONLY)
    def get_test_score(
        model: ModelName,
        test: Annotated[
            str | None,
            Field(
                description="Benchmark name. Leave out to list all forecasts for the model.",
                max_length=200,
            ),
        ] = None,
    ) -> dict[str, Any]:
        """A model's score on a benchmark, or a forecast with a range if it has not been tested."""
        return answer(assistant.test_forecast, model, test)

    return server
