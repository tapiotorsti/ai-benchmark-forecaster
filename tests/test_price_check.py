"""Hintojen tarkistus sivuilta ja rajapinnoista (A47, A51) keksityllä datalla, ilman verkkoa."""

import json
from datetime import UTC, date, datetime

import pytest

from forecaster import price_check as pc
from forecaster.config import PricePagesFile, VendorPrice, load_price_pages

DAY = date(2026, 6, 1)
TABLE = "https://a.example/pricing"


def row(model="acme-5-1", i=1.0, o=4.0, seller="Acme", **kw):
    kw = {"valid_from": date(2026, 1, 1), "source": "https://a.example/news"} | kw
    return pc.Row(seller, VendorPrice(model_id=model, input=i, output=o, **kw))


def check(rows, html, **page):
    cfg = PricePagesFile(pages={"Acme": [{"table": TABLE} | page]})
    return pc.check(rows, cfg, lambda url: (200, html))


def statuses(results):
    return [r.status for r in results]


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(pc, "PAUSE_S", 0)


def test_price_next_to_the_name_is_confirmed():
    page = "<tr><td>Acme 5.1</td><td>1024k</td><td>$1.00 / $0.10 cached</td><td>$4</td></tr>"
    assert statuses(check([row()], page)) == [pc.OK]


def test_changed_price_is_reported_with_the_shown_values():
    [r] = check([row()], "<td>ACME-5.1</td><td>$0.80</td><td>$3.20</td>")
    assert r.status == pc.CHANGED and "$0.8 / $3.2" in r.detail and r.url == TABLE


@pytest.mark.parametrize(
    "page",
    [
        # Oikeat luvut ovat toisen mallin rivillä tai pidemmän nimen perässä
        "Acme 5.1 sold out. Acme 5.2 $1 $4",
        "Acme 5.1 Mini $1 $4",
        "Acme 5.1.2 $1 $4",
        "Superacme 5.1 $1 $4",
        "<script>Acme 5.1 $1 $4</script>",
    ],
)
def test_prices_of_other_models_do_not_confirm(page):
    others = [row("acme-5-2", 9, 9), row("acme-5-1-mini", 9, 9)]
    assert check([row(), *others], page)[0].status == pc.GONE


def test_version_after_a_space_is_a_different_model():
    page = "Acme Spark 1.3 $1 $4 Acme Spark $2 $8"
    assert statuses(check([row("acme-spark"), row("acme-spark", 2, 8)], page)) == [
        pc.CHANGED,
        pc.OK,
    ]


def test_struck_out_price_is_ignored():
    page = "Acme 5.1 <del>$1</del> <del>$4</del> $0.5 $2"
    assert statuses(check([row()], page)) == [pc.CHANGED]


def test_match_only_in_a_later_table_is_left_for_a_person():
    # Vakiohinta puolittui, ja Priority-hinta on nyt sama kuin vanha vakiohinta
    page = "Standard: Acme 5.1 $0.5 $2 Priority: Acme 5.1 $1 $4"
    assert statuses(check([row()], page)) == [pc.MANUAL]


def test_disagreeing_pages_are_left_for_a_person():
    pages = {
        TABLE: "Acme 5.1 $1 $4",
        "https://a.example/news": "<title>Acme 5.1</title> $0.5 in $2 out",
    }
    cfg = PricePagesFile(pages={"Acme": [{"table": TABLE}, {"model": "source"}]})
    [r] = pc.check([row()], cfg, lambda url: (200, pages[url]))
    assert r.status == pc.MANUAL and "$0.5 / $2" in r.detail


def test_cached_price_first():
    page = "Acme 5.1 Cached input $0.1 Input $1 Output $4"
    assert statuses(check([row()], page)) == [pc.CHANGED]
    assert statuses(check([row()], page, cached_first=True)) == [pc.OK]


def test_model_page_needs_the_name_in_its_title():
    cfg = PricePagesFile(pages={"Acme": [{"model": "https://a.example/{name}"}]})
    seen = []

    def fetch(url):
        seen.append(url)
        return 200, f"<title>{title}</title> $1 in $4 out"

    title = "Acme 5.1 API"
    assert statuses(pc.check([row()], cfg, fetch)) == [pc.OK]
    title = "Acme 6 API"  # vanha osoite ohjattu uuteen malliin
    assert statuses(pc.check([row()], cfg, fetch)) == [pc.MANUAL]
    assert seen == ["https://a.example/acme-5.1"] * 2


def test_missing_and_unreadable_pages_are_never_confirmed():
    pages = {
        "https://a.example/gone": (404, "Acme 5.1 $1 $4"),
        "https://a.example/busy": (503, "Acme 5.1 $1 $4"),
        "https://a.example/stop": (200, "<title>Acme 5.1</title> Serverless Not Supported $1 $4"),
    }
    page = {"model": "source", "gone_text": "Serverless Not Supported"}
    cfg = PricePagesFile(pages={"Acme": [page]})
    rows = [row(source=u) for u in pages]
    assert statuses(pc.check(rows, cfg, pages.__getitem__)) == [pc.GONE, pc.MANUAL, pc.GONE]

    def broken(url):
        raise RuntimeError("robots.txt kieltää haun")

    [r] = pc.check(rows[:1], cfg, broken)
    assert r.status == pc.MANUAL and "robots" in r.detail
    assert statuses(pc.check([row(seller="Muu")], cfg, broken)) == [pc.MANUAL]


def test_exact_text_exception():
    text = "PEAK $1 OUT PEAK $4"
    cfg = PricePagesFile(models=[{"model_id": "acme-5-1", "url": TABLE, "text": [text]}])
    assert statuses(pc.check([row()], cfg, lambda u: (200, f"<b>PEAK</b> $1 OUT {text}"))) == [
        pc.OK
    ]
    assert statuses(pc.check([row()], cfg, lambda u: (200, "PEAK $2 OUT PEAK $4"))) == [pc.CHANGED]


VENDOR = """provider: Acme
prices:
  # kommentti säilyy
  - model_id: acme-5-1
    input: 1
    output: 4
    valid_from: 2026-01-01
    source: https://a.example/news
    status: verified
    checked: 2026-01-02  # luettu
    note: "checked: 2026-01-02"
  - model_id: acme-5-1
    input: 2
    output: 8
    valid_from: 2026-07-01
    source: https://a.example/news
    status: verified
    checked: 2026-01-02
  - model_id: acme-4
    input: 1
    output: 4
    valid_from: 2025-01-01
    ended: 2026-05-01
    source: https://a.example/news
retirements:
  - model_id: acme-3
    retired: 2026-01-01
    source: https://a.example/news
"""


def test_only_todays_confirmed_row_gets_a_new_check_date(tmp_path):
    from forecaster.config import get_paths

    folder = tmp_path / "config" / "vendor_prices"
    folder.mkdir(parents=True)
    (folder / "acme.yaml").write_bytes(VENDOR.replace("\n", "\r\n").encode())
    rows = pc.current_rows(get_paths(tmp_path), DAY)
    assert [(r.price.model_id, r.price.input) for r in rows] == [("acme-5-1", 1)]
    changed = [pc.Result(rows[0], pc.CHANGED)]
    assert pc.update_checked(folder, changed, DAY) == 0
    assert pc.update_checked(folder, [pc.Result(rows[0], pc.OK)], DAY) == 1
    expected = VENDOR.replace("checked: 2026-01-02  # luettu", "checked: 2026-06-01  # luettu")
    assert (folder / "acme.yaml").read_bytes().decode() == expected.replace("\n", "\r\n")


def test_exceptions_match_the_recorded_prices():
    """price_pages.yaml: jokainen poikkeus koskee voimassa olevaa riviä, ja kirjatut hinnat ovat
    vertailuteksteissä. Muuten vanhentunut teksti vahvistaisi väärän hinnan."""
    from forecaster.config import get_paths

    cfg, rows = load_price_pages(), pc.current_rows(get_paths(), date.max)
    prices = {(r.price.model_id, r.price.host): r.price for r in rows}
    sellers = {r.seller for r in rows}
    for m in cfg.models:
        p = prices[(m.model_id, m.host)]
        if m.text:
            shown = pc.prices_in(" ".join(m.text))
            assert p.input in shown and p.output in shown, m.model_id
    assert set(cfg.pages) <= sellers


def test_pages_that_forbid_automated_access_are_not_fetched():
    """Alibaba Cloudin ja Qwen Cloudin sivuja ei haeta (perustelu: price_pages.yaml)."""
    from forecaster.config import get_paths

    urls: list[str] = []

    def fetch(url: str) -> tuple[int, str]:
        urls.append(url)
        return 404, ""

    pc.PAUSE_S, pause = 0, pc.PAUSE_S
    try:
        pc.check(pc.current_rows(get_paths(), date.max), load_price_pages(), fetch)
    finally:
        pc.PAUSE_S = pause
    assert urls
    assert not [u for u in urls if "alibabacloud" in u or "qwencloud" in u or "aliyun" in u]


API = "https://api.a.example/models"
NOW = datetime(2026, 6, 1, tzinfo=UTC)


def deepinfra(name, i=1.0, o=4.0, deprecated=None, **pricing):
    prices = {"type": "tokens", "cents_per_input_token": i / 1e4, "cents_per_output_token": o / 1e4}
    return {"model_name": name, "deprecated": deprecated, "pricing": prices | pricing}


def check_api(body, fmt="deepinfra", rows=None):
    cfg = PricePagesFile(pages={"Acme": [{"api": API, "format": fmt}]})
    return pc.check(rows or [row()], cfg, lambda url: (200, body), NOW)


def test_api_price_needs_the_exact_model():
    ok = [
        deepinfra("acme/Acme-5.1"),
        deepinfra("acme/Acme-5.1-Mini", 9, 9),
        {"model_name": "acme/Acme-5.1-Image", "pricing": {"type": "image_units"}},
    ]
    assert statuses(check_api(json.dumps(ok))) == [pc.OK]
    assert statuses(check_api(json.dumps(ok[1:]))) == [pc.GONE]
    two = [deepinfra("acme/Acme-5.1"), deepinfra("other/Acme-5.1", 9, 9)]
    assert statuses(check_api(json.dumps(two))) == [pc.MANUAL]
    [r] = check_api(json.dumps([deepinfra("acme/Acme-5.1", 0.8, 3.2)]))
    assert r.status == pc.CHANGED and "$0.8 / $3.2" in r.detail


def test_api_discount_and_end_of_sale_are_shown():
    [r] = check_api(json.dumps([deepinfra("acme/Acme-5.1", discount=0.2)]))
    assert r.status == pc.OK and "20%" in r.detail and "$0.8 / $3.2" in r.detail
    [r] = check_api(
        json.dumps([deepinfra("acme/Acme-5.1", discount=0.2, discount_ends_at="2026-07-01")])
    )
    assert r.status == pc.OK and "päättyy 2026-07-01" in r.detail
    day = NOW.timestamp() + 86400
    [r] = check_api(json.dumps([deepinfra("acme/Acme-5.1", deprecated=day)]))
    assert r.status == pc.OK and "2026-06-02" in r.detail
    [r] = check_api(json.dumps([deepinfra("acme/Acme-5.1", deprecated=day - 2 * 86400)]))
    assert r.status == pc.GONE


def test_api_wafer_format_and_unreadable_answers():
    prices = {"input_microcents_per_million": 17900000, "output_microcents_per_million": 140000000}
    body = json.dumps({"data": [{"id": "Acme-5.1", "wafer": {"pricing": prices}}]})
    assert statuses(check_api(body, "wafer", [row(i=0.179, o=1.4)])) == [pc.OK]
    for broken in ("<html>", "{}", "[]"):
        assert statuses(check_api(broken, "wafer")) == [pc.MANUAL]
        assert statuses(check_api(broken)) == [pc.MANUAL]
    renamed = [deepinfra("acme/Acme-5.1", type="token")]  # ei näytä mallin poistumiselta
    assert statuses(check_api(json.dumps(renamed))) == [pc.MANUAL]
    [r] = check_api(json.dumps([deepinfra("acme/Acme-5.1", 2, 8, discount=0.5)]))
    assert r.status == pc.CHANGED and "alennus 50%" in r.detail


def test_api_page_needs_its_format():
    with pytest.raises(ValueError, match="format"):
        PricePagesFile(pages={"Acme": [{"api": API}]})
