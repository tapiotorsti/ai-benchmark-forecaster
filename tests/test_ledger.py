"""Ennustekirja: vain lisätään, muutokset havaitaan eikä hintoja julkaista. Git-testit käyttävät
paikallista bare-repoa originina (ei verkkoa)."""

import json
import os
import subprocess
from datetime import UTC, date, datetime, timedelta

import pytest

from forecaster import ledger
from forecaster.ledger import LedgerError, append_entries, forecast_entry, read_index, verify

CREATED = datetime(2026, 1, 5, 9, 0, 0)  # paikallinen aika, kuten kannassa
NOW = CREATED.astimezone(UTC) + timedelta(minutes=5)


def _row(day: int = 5, hour: int = 9, p50: float = 6.123456789, **extra) -> dict:
    result = {
        "as_of": f"2026-01-{day:02d}", "method_version": "1", "frontier_models": ["m1", "poissa"],
        "current_frontier_theta": 6.0, "slope_per_year": float("nan"),
        "monthly": [{"date": "2026-02-05", "prediction_p10_p50_p90": [5.5, p50, 6.7]}],
        "cheapest_price": 0.05, **extra,
    }  # fmt: skip
    return {"run_id": f"fc_202601{day:02d}_abc:capability", "irt_run_id": "irt_1",
            "created_at": datetime(2026, 1, day, hour), "result": result}  # fmt: skip


INFO = {"n_models": 3, "n_benchmarks": 2, "n_observations": 6, "params_json": "x"}
THETAS = {"m1": (date(2025, 12, 1), 6.0, 0.2)}


def _entries(*rows) -> dict:
    return dict(forecast_entry(r, INFO, THETAS) for r in rows)


def test_entry_publishes_only_allowed_fields():
    """Tuntemattomat kentät (esim. hinnat) eivät päädy kirjaan; NaN → null, luvut pyöristetään."""
    name, e = forecast_entry(_row(), INFO, THETAS)
    assert name.startswith("forecasts/20260105T") or name.startswith("forecasts/20260104T")
    assert "price" not in json.dumps(e) and set(e["forecast"]) <= set(ledger.FORECAST_FIELDS)
    assert e["forecast"]["slope_per_year"] is None
    assert e["forecast"]["monthly"][0]["prediction_p10_p50_p90"][1] == 6.123457
    assert [f["model_id"] for f in e["frontier"]] == ["m1"]
    assert e["irt_run"] == {"run_id": "irt_1", "n_models": 3, "n_benchmarks": 2,
                            "n_observations": 6}  # fmt: skip


def test_append_never_rewrites_existing(tmp_path):
    first = _entries(_row())
    [name] = append_entries(tmp_path, first, NOW)
    before = (tmp_path / name).read_bytes(), (tmp_path / "index.csv").read_bytes()
    changed = {k: v | {"as_of": "2020-01-01"} for k, v in first.items()}
    assert append_entries(tmp_path, changed, NOW) == []
    # Saman päivän uusinta-ajo on uusi ennuste, vaikka run_id on sama
    assert len(append_entries(tmp_path, changed | _entries(_row(hour=15)), NOW)) == 1
    assert (tmp_path / name).read_bytes() == before[0]
    assert (tmp_path / "index.csv").read_bytes().startswith(before[1])
    assert b"\r" not in (tmp_path / "index.csv").read_bytes()
    assert verify(tmp_path) == 2


def test_result_forecasts_are_recorded_and_protected(tmp_path):
    row = {"run_id": "res_1:result_forecasts", "irt_run_id": "irt_1", "created_at": CREATED,
           "result": {"as_of": "2026-01-05", "method_version": "R1b", "n_forecasts": 1,
                      "n_calibration": 60, "validation": {"coverage": 0.8}, "secret": 1,
                      "forecasts": {"m1": {"t": [0.1, 0.2, 0.3]}}}}  # fmt: skip
    name, e = ledger.result_entry(row)
    assert name.startswith("results/") and "secret" not in e
    append_entries(tmp_path, {name: e} | _entries(_row()), NOW)
    assert verify(tmp_path) == 2
    assert {r["method_version"] for r in read_index(tmp_path)} == {"1", "R1b"}
    (tmp_path / "results" / "x.json").write_text("{}")
    with pytest.raises(LedgerError, match="indeksoimattomia"):
        verify(tmp_path)


def test_retroactive_flag(tmp_path):
    past = _row(day=6, as_of="2025-06-01")  # laskettu menneelle päivälle
    append_entries(tmp_path, _entries(_row(), past), NOW + timedelta(hours=26))
    append_entries(tmp_path, _entries(_row(day=8)), datetime(2026, 1, 8, 10).astimezone(UTC))
    assert [r["retroactive"] for r in read_index(tmp_path)] == ["true", "true", "false"]


def test_verify_detects_tampering(tmp_path):
    [name] = append_entries(tmp_path, _entries(_row()), NOW)
    path = tmp_path / name
    original = path.read_bytes()
    path.write_bytes(original.replace(b"6.123457", b"6.900000"))
    with pytest.raises(LedgerError, match="muutettu"):
        verify(tmp_path)
    path.write_bytes(original)
    (path.parent / "ylimaarainen.json").write_text("{}")
    with pytest.raises(LedgerError, match="indeksoimattomia"):
        verify(tmp_path)
    (path.parent / "ylimaarainen.json").unlink()
    path.unlink()
    with pytest.raises(LedgerError, match="puuttuu"):
        verify(tmp_path)


def _git(cwd, *args) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()  # fmt: skip


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Projektin git-repo + bare origin; kannan ennusteet korvataan sanakirjalla."""
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(k)
    root, origin = tmp_path / "proj", tmp_path / "origin.git"
    (root / "data").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    _git(root, "init", "-q", "-b", "main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("core.autocrlf", "true")):
        _git(root, "config", k, v)
    _git(root, "remote", "add", "origin", str(origin))
    (root / "a.txt").write_text("a")
    (root / ".gitignore").write_text("data/\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "a")
    store: dict = {}
    monkeypatch.setattr(ledger, "collect_entries", lambda _repo: dict(store))
    from forecaster.config import get_paths
    from forecaster.db.repository import Repository

    paths = get_paths(root)
    with Repository.connect(paths.db_path) as r:
        r.init_db()
    return paths, origin, store


def test_branch_grows_without_force(repo):
    paths, origin, store = repo
    folder = paths.data_dir / "forecast_ledger"
    store |= _entries(_row())
    assert ledger.update_ledger(paths, push=True, now=NOW).startswith("1 uutta, yhteensä 1")
    first = _git(origin, "rev-parse", "forecast-ledger")
    # Ei uusia ennusteita → ei uutta commitia
    ledger.update_ledger(paths, push=True, now=NOW)
    assert _git(origin, "rev-parse", "forecast-ledger") == first
    store |= _entries(_row(day=6))
    ledger.update_ledger(paths, push=True, now=NOW + timedelta(days=1))
    _git(origin, "merge-base", "--is-ancestor", first, "forecast-ledger")
    assert _git(paths.root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(paths.root, "status", "--porcelain") == ""
    # Kadonnut työkansio ja paikallinen haara palautuvat julkaistusta, tiivisteet täsmäävät
    _git(paths.root, "worktree", "remove", "--force", str(folder))
    _git(paths.root, "branch", "-D", "forecast-ledger")
    assert "yhteensä 2" in ledger.update_ledger(paths, push=True, now=NOW)
    assert verify(folder) == 2


def test_rewriting_published_forecast_is_refused(repo):
    """Muutettu tiedosto ja sitä vastaava uusi tiiviste läpäisevät verify():n, mutta vertailu
    julkaistuun historiaan pysäyttää puskun."""
    paths, origin, store = repo
    folder = paths.data_dir / "forecast_ledger"
    store |= _entries(_row())
    ledger.update_ledger(paths, push=True, now=NOW)
    head = _git(origin, "rev-parse", "forecast-ledger")
    [name] = store
    (folder / name).unlink()
    (folder / "index.csv").unlink()
    append_entries(folder, _entries(_row(p50=9.0)), NOW)
    assert verify(folder) == 1
    _git(folder, "commit", "-qam", "muutos")
    with pytest.raises(LedgerError, match="muutettu tai poistettu"):
        ledger.update_ledger(paths, push=True, now=NOW)
    assert _git(origin, "rev-parse", "forecast-ledger") == head


def test_unreachable_remote_does_not_start_new_history(repo):
    paths, _origin, store = repo
    store |= _entries(_row())
    _git(paths.root, "remote", "set-url", "origin", str(paths.root / "puuttuu.git"))
    with pytest.raises(RuntimeError, match="ls-remote"):
        ledger.update_ledger(paths, push=True, now=NOW)
    assert not (paths.data_dir / "forecast_ledger").exists()


def test_rerun_keeps_both_versions(repo):
    """Paikallinen kirjaus ilman puskua säilyttää version, jonka uusinta-ajo korvaa kannassa, ja
    seuraava pusku vie molemmat."""
    paths, origin, store = repo
    store |= _entries(_row(hour=9))
    ledger.update_ledger(paths, push=False, now=NOW)
    assert _git(origin, "branch", "--list", "forecast-ledger") == ""
    store.clear()  # run_forecasts poistaa vanhan rivin
    store |= _entries(_row(hour=15, p50=7.0))
    assert "yhteensä 2" in ledger.update_ledger(paths, push=True, now=NOW + timedelta(hours=6))
    files = _git(origin, "ls-tree", "-r", "--name-only", "forecast-ledger")
    assert files.count("forecasts/") == 2


def test_experiment_is_recorded_once(tmp_path):
    """Lukittu koe saa kiinteän nimen, joten muutettu tiedosto ei tuota toista riviä."""
    path = tmp_path / ledger.INVESTMENT_FILE
    locked = {"locked": f"{date.today()}", "irt_run_id": "irt_1", "investments_read": "2026-12-30",
              "frontier": [["m1", "2025-12-01", 6.0]], "n_recent": 5,
              "forecast": [{"date": "2027-01-01", "time": 5.9, "recent_time": 6.1,
                            "investment": 6.5}]}  # fmt: skip
    path.write_text(json.dumps(locked), encoding="utf-8")
    book, now = tmp_path / "book", datetime.now(UTC)
    book.mkdir()
    assert append_entries(book, dict([ledger.experiment_entry(path)]), now) == [
        "experiments/investment_2027.json"
    ]
    before = (book / "experiments/investment_2027.json").read_bytes()
    assert json.loads(before)["forecast"] == locked["forecast"]
    path.write_text(json.dumps(locked | {"n_recent": 9}), encoding="utf-8")
    assert append_entries(book, dict([ledger.experiment_entry(path)]), now) == []
    assert (book / "experiments/investment_2027.json").read_bytes() == before
    assert verify(book) == 1 and read_index(book)[0]["retroactive"] == "false"
