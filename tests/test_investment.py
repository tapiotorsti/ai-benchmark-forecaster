"""Investointikokeen (A53) laskenta: neljännekset kertymistä ja suoran ennuste."""

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import simulate_investment_test as sim  # noqa: E402


def test_daily_flow_fills_quarters_from_totals(tmp_path):
    rows = [("2025-01-01", "2025-03-31", 90, "2025-04-20"),
            ("2025-01-01", "2025-06-30", 272, "2025-07-20"),
            ("2025-01-01", "2025-03-31", 180, "2025-07-20"),
            ("2025-01-01", "2025-12-31", 824, "2026-02-01")]  # fmt: skip
    data = [dict(zip(("start", "end", "val", "filed"), r, strict=True)) for r in rows]
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"units": {"USD": data}}))
    flow = sim.daily_flow(path, date(2025, 1, 1), 400)
    # Oikaistu 180 korvaa luvun 90; toinen neljännes 272 − 180; loppuvuosi 824 − 272
    assert np.allclose(flow[:90], 2.0)
    assert np.allclose(flow[90:181], 92 / 91)
    assert np.allclose(flow[181:365], 3.0)
    assert np.isnan(flow[365:]).all()


def test_line_is_exact_on_a_line():
    x = np.array([1.0, 2.0, 4.0])
    assert np.allclose(sim.predict(x, 3 * x + 1, np.array([5.0, 0.0])), [16.0, 1.0])
