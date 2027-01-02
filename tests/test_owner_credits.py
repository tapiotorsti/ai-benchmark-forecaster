"""Testien omistajien vaatimat lähdemerkinnät näkyvät siellä, missä tuloksia näytetään."""

import pytest

from forecaster import assistant, hf_publish, ledger
from forecaster.config import load_epoch_benchmarks
from forecaster.dashboard import sources
from forecaster.db.repository import Repository
from forecaster.models.diagnostics import EPOCH_ATTRIBUTION
from forecaster.owner_credits import OWNER_CREDITS, links


def test_credits_point_to_known_tests():
    known = {b.benchmark_id for b in load_epoch_benchmarks().benchmarks.values()}
    assert set(OWNER_CREDITS) <= known
    # Mercorin luvan ehto sanasta sanaan
    assert OWNER_CREDITS["apex_agents"].text == "Source: Mercor, APEX-Agents"


@pytest.mark.parametrize("lang", ["fi", "en"])
def test_credits_are_on_every_page_and_the_sources_page(lang):
    parts = sources.sections(lang, n_models=1, n_tests=1, results_at=None, prices_at=None)
    for link in links():
        assert link in sources.credit(lang)
        assert any(link in p for p in parts[0][1])


def test_credits_follow_the_scores_outside_the_site(tmp_path):
    for c in OWNER_CREDITS.values():
        assert c.text in assistant.SOURCES and c.url in assistant.SOURCES
    for readme in (hf_publish.APP_README, hf_publish.ASSISTANT_README, hf_publish.SITE_README):
        assert all(link in readme for link in links())
    assert all(link in ledger.README and link in EPOCH_ATTRIBUTION for link in links())
    with Repository.connect(tmp_path / "src.duckdb") as r:
        r.init_db()
    with Repository.connect(tmp_path / "public.duckdb") as r:
        r.export_public(tmp_path / "src.duckdb")
        rows = r.conn.sql("SELECT benchmark_id, credit, url FROM source_credits").fetchall()
    assert rows == [(b, c.text, c.url) for b, c in OWNER_CREDITS.items()]
