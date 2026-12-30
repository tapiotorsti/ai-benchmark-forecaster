"""A52: tiedot tekoälyavustajille ja MCP-palvelin."""

import asyncio
import json
import shutil
from datetime import date, timedelta

import pytest

from forecaster import assistant
from forecaster.config import get_paths
from forecaster.dashboard import switch
from tests.test_dashboard import project, synth  # noqa: F401

NAMES = {"claude-opus-5": "Claude Opus 5", "claude-opus-5-6": "Claude Opus 5.6", "gpt-5": "GPT-5"}
ALIASES = [("claude-opus-5-20260724", "claude-opus-5"), ("gone-1", "gone")]


@pytest.mark.parametrize("query", ["claude opus 5", "Claude-Opus-5", "claude-opus-5-20260724"])
def test_find_accepts_only_exact_names(query):
    assert assistant.find(query, NAMES, ALIASES) == "claude-opus-5"


@pytest.mark.parametrize("query, words", [
    ("opus", "Claude Opus 5; Claude Opus 5.6"), ("opus 5.6 claude x", "No match"),
    ("gone-1", "No match"), ("!", "Give a name"),
])  # fmt: skip
def test_find_never_guesses(query, words):
    with pytest.raises(assistant.NotFound, match=words):
        assistant.find(query, NAMES, ALIASES)


def test_probability_is_rounded_down_and_capped():
    got = [assistant.probability(p) for p in (0.995, 0.799, 0.29, 0.004)]
    assert got == ["over 99%", "79%", "29%", "under 1%"]


@pytest.fixture(scope="module")
def loaded(project, tmp_path_factory):  # noqa: F811
    """Kaksi kärkimallia hintoineen (toisella kaksi myyjää), kallis vanha malli ja hinnaton."""
    root = tmp_path_factory.mktemp("assistant") / "proj"
    shutil.copytree(project["root"], root)
    folder = root / "config" / "vendor_prices"
    for f in folder.glob("*.yaml"):
        f.unlink()
    paths, db = get_paths(root), root / "data" / "benchmark.duckdb"
    ids = list(assistant.load(paths, db, date.today()).ranked)
    top, second, old, unpriced = ids[0], ids[1], ids[20], ids[2]
    rows = [(top, 1, 5, None), (second, 2, 10, None), (second, 1.5, 7.5, "HostX"),
            (old, 10, 50, None)]  # fmt: skip
    leaving = date.today() + timedelta(days=30)
    folder.joinpath("test.yaml").write_text(
        "provider: Test\nprices:\n" + "".join(
            f"  - {{model_id: {m}, input: {i}, output: {o}, launch: true, "
            f"source: 'https://x.test'{f', host: {h}' if h else ''}}}\n" for m, i, o, h in rows)
        + f"retirements:\n  - {{model_id: {top}, retired: {leaving}, source: 'https://x.test'}}\n",
        encoding="utf-8",
    )  # fmt: skip
    return assistant.load(paths, db, date.today()), (top, second, old, unpriced), leaving


def test_cheaper_models_match_the_switch_page(loaded):
    d, (top, second, old, _), leaving = loaded
    got = assistant.cheaper_models(d, d.names[old], monthly_bill_usd=500)
    first, other = got["cheapest_first"]
    assert (first["model"], first["saving_percent"]) == (d.names[top], 90)
    assert first["estimated_monthly_cost_usd"] == 50
    assert first["removal"] == {"date": leaving.isoformat(), "status": "announced"}
    assert (other["model"], other["price"]["provider"]) == (d.names[second], "HostX")
    cmp = d.view.result
    p = float(cmp.prob[cmp.model_ids.index(top), cmp.model_ids.index(old)])
    assert first["probability_at_least_as_capable"] == assistant.probability(p)
    assert got["caveats"] and got["capability_computed_on"] == d.fitted.isoformat()
    assert "removal" not in other and "cheapest recorded list price" in got["caveats"][0]


def test_cheaper_models_for_a_use(loaded):
    d, (*_, old, _), _ = loaded
    got = assistant.cheaper_models(d, old, use="coding")
    assert got["use"] == "coding"
    for x in got["cheapest_first"]:
        t = x["coding_tests"]
        assert t["shared"] == t["won"] + t["tied"] + t["lost"] > 0
        assert 2 * t["won"] + t["tied"] >= t["shared"]
    # synteettisessä datassa ei ole agenttitestejä: ehto ohitetaan ja siitä kerrotaan
    got = assistant.cheaper_models(d, old, use="agentic")
    assert got["use"] is None and "was ignored" in got["caveats"][0]


def test_cheaper_models_without_price_or_match(loaded):
    d, (top, _, _, unpriced), _ = loaded
    with pytest.raises(assistant.NotFound, match="no current price"):
        assistant.cheaper_models(d, unpriced)
    got = assistant.cheaper_models(d, unpriced, input_price=30, output_price=150,
                                   min_probability=0.5)  # fmt: skip
    assert got["current_price"]["provider"] == "price given by the user"
    with pytest.raises(assistant.NotFound, match="both"):
        assistant.cheaper_models(d, unpriced, input_price=30)
    got = assistant.cheaper_models(d, top)  # halvin ja paras: ei vaihdettavaa
    assert got["cheapest_first"] == [] and "staying" in got["caveats"][0]


def test_model_details_and_missing_price(loaded):
    d, (_, second, _, unpriced), _ = loaded
    got = assistant.model_details(d, second)
    assert [p["provider"] for p in got["prices"]][0] == "HostX"
    assert got["capability"]["theta"] == round(d.ranked[second]["theta"], 2)
    assert got["test_result_count"] >= sum(a["tests"] for a in got["areas"]) > 0
    got = assistant.model_details(d, unpriced)
    assert got["prices"] == [] and any("Do not guess" in c for c in got["caveats"])
    json.dumps(got)


def test_actual_result_and_forecast(loaded):
    from dataclasses import replace

    d, (top, *_), _ = loaded
    tid, y = d.obs.filter(d.obs["model_id"] == top).select("benchmark_id", "y").row(0)
    got = assistant.test_forecast(d, top, tid)
    assert (got["kind"], got["score"]) == ("actual result", round(y, 3))
    # Ennuste vain, kun tulosta ei ole
    empty = replace(d, obs=d.obs.filter(d.obs["model_id"] != top), forecasts=None)
    with pytest.raises(assistant.NotFound, match="Do not guess"):
        assistant.test_forecast(empty, top, tid)
    fc = {"forecasts": {top: {tid: [0.1, 0.2, 0.3]}}, "validation": {"coverage": 0.79}}
    got = assistant.test_forecast(replace(empty, forecasts=fc), top, tid)
    assert got["kind"] == "forecast"
    assert [got["forecasts"][0][k] for k in ("low", "forecast", "high")] == [0.1, 0.2, 0.3]
    assert any("79%" in c for c in got["caveats"])


def test_removed_model_is_explained(loaded):
    from dataclasses import replace

    from forecaster.config import VendorPricesFile

    d, (*_, unpriced), _ = loaded
    for checked, status in ((date.today(), "removed"), (None, "not confirmed")):
        f = VendorPricesFile(provider="P", prices=[], retirements=[
            {"model_id": unpriced, "retired": date.today() - timedelta(days=1),
             "source": "https://x.test", "checked": checked}])  # fmt: skip
        x = replace(d, files=[f])
        got = assistant.model_details(x, unpriced)
        assert status in got["removal"]["status"] and "no longer sold" in got["caveats"][0]
        with pytest.raises(assistant.NotFound, match="no longer sold.*no current price"):
            assistant.cheaper_models(x, unpriced)


def test_comparison_unavailable_or_too_uncertain(loaded):
    from dataclasses import replace

    d, (*_, old, _), _ = loaded
    with pytest.raises(assistant.NotFound, match="temporarily unavailable"):
        assistant.cheaper_models(replace(d, view=None), old)
    free = {"input_price": 0, "output_price": 5, "output_share_percent": 0}
    with pytest.raises(assistant.NotFound, match="cost is zero"):
        assistant.cheaper_models(d, old, **free)


def test_uses_have_domains_and_verdicts(loaded):
    d = loaded[0]
    assert set(assistant.VERDICTS) == {"few", "stronger", "weaker", "even"}
    assert switch.LIKELY == 0.8  # palvelimen oletus on sama kuin sivun
    assert set(d.tests["domain"]) & set(assistant.USES)


def test_server_over_the_protocol(loaded):
    """Työkalut toimivat MCP-asiakkaan läpi; virhe kertoo ehdokkaat eikä kaada palvelinta."""
    from mcp import Client

    from forecaster.mcp_server import build

    d, (_, second, old, _), _ = loaded

    async def run():
        async with Client(build(lambda: d)) as c:
            tools = (await c.list_tools()).tools
            ok = await c.call_tool("find_cheaper_models", {"current_model": d.names[old]})
            bad = await c.call_tool("get_model", {"model": "zzz"})
            return tools, ok, bad, await c.call_tool("get_model", {"model": second})

    tools, ok, bad, again = asyncio.run(run())
    assert {t.name for t in tools} == {"get_model", "find_cheaper_models", "get_test_score"}
    assert all(t.annotations.read_only_hint for t in tools)
    assert not ok.is_error and json.loads(ok.content[0].text)["cheapest_first"]
    assert bad.is_error and "No match" in bad.content[0].text
    assert not again.is_error


def test_data_is_reloaded_when_the_database_changes(tmp_path, monkeypatch):
    import os

    from forecaster import mcp_server

    db = tmp_path / "x.duckdb"
    db.touch()
    calls = []
    monkeypatch.setattr(assistant, "load", lambda *a: calls.append(a) or len(calls))
    get = mcp_server.cached(None, db)
    assert (get(), get()) == (1, 1)
    os.utime(db, (1, 1))
    assert get() == 2


def test_public_server_over_http(loaded):
    """Julkinen palvelin hyväksyy oman verkkotunnuksen, vastaa ilman istuntoa ja ohjaa selaimen."""
    from starlette.testclient import TestClient

    from forecaster.mcp_server import MAX_BODY, build
    from forecaster.weekly_site import ASSISTANT_URL

    d, (_, second, *_), _ = loaded
    http = build(lambda: d).streamable_http_app(
        host="0.0.0.0", stateless_http=True, json_response=True, max_request_body_size=MAX_BODY
    )
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "get_model", "arguments": {"model": second}}}  # fmt: skip
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(http, base_url=ASSISTANT_URL.removesuffix("/mcp")) as c:
        page = c.get("/")
        assert page.status_code == 200 and ASSISTANT_URL in page.text
        got = c.post("/mcp", json=call, headers=headers)
        assert got.status_code == 200 and not got.json()["result"].get("isError")
        assert c.post("/mcp", content=b"x" * (MAX_BODY + 1), headers=headers).status_code == 413


def test_simultaneous_questions_load_the_data_once(tmp_path, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor

    from forecaster import mcp_server

    db = tmp_path / "x.duckdb"
    db.touch()
    calls = []

    def load(*a):
        calls.append(a)
        time.sleep(0.05)
        return len(calls)

    monkeypatch.setattr(assistant, "load", load)
    get = mcp_server.cached(None, db)
    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(lambda _: get(), range(16))) == {1}
