"""Ennustekirja: julkinen kirja tallennetuista kyvykkyysennusteista, johon vain lisätään.

Jokainen kantaan tallennettu kyvykkyysennuste kirjoitetaan omaksi JSON-tiedostokseen haaraan
`forecast-ledger` (työkansio data/forecast_ledger). Haaraa ei koskaan pusketa --force-valinnalla
eikä vanhoja tiedostoja muuteta, joten ulkopuolinen voi tarkistaa, mitä ennustettiin ja milloin.

- Kirjaan menevät kyvykkyysennuste (forecasts/) ja puuttuvien testitulosten ennusteet
  (results/, A40). Kustannusennusteita ei kirjata: ennen 2026-12-30 ne nojasivat
  hintalähteisiin, joita ei saa julkaista (A49).
  Kentät poimitaan sallittujen luettelosta (FORECAST_FIELDS).
- Tunnisteessa on luontiaika: uusinta-ajo samalla IRT-ajolla ja päivällä korvaa kannan rivin
  (run_forecasts), mutta kirjaan jäävät molemmat, koska `forecast` ja `update` kirjaavat
  tuloksensa heti (pusku voi tulla myöhemmin).
- `index.csv` sisältää tiedostojen SHA-256-tiivisteet. `retroactive` = kirjattu yli vuorokausi
  ennusteen laskemisen jälkeen (tai ennuste laskettu yli vuorokauden takaiselle päivälle),
  jolloin julkaisuaika ei todista, että ennuste tehtiin etukäteen.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from forecaster.config import Paths
from forecaster.db.repository import Repository

BRANCH = "forecast-ledger"
LEDGER_URL = f"https://github.com/tapiotorsti/ai-benchmark-forecaster/tree/{BRANCH}"
FORMAT_VERSION = 1
GIT_TIMEOUT_S = 180
FOLDERS = ("forecasts", "results")
RETROACTIVE_AFTER = timedelta(days=1)
INDEX_FIELDS = ["file", "as_of", "created_at_utc", "recorded_at_utc", "retroactive",
                "method_version", "sha256"]  # fmt: skip
# Ennusteen kentät, jotka julkaistaan. Uusi kenttä lisätään vain, jos se perustuu pelkkään
# Epochin dataan (ei hintoja).
FORECAST_FIELDS = ["fit_start", "n_frontier", "model", "current_frontier_theta", "slope_per_year",
                   "slope_per_year_p10_p50_p90", "horizons", "monthly",
                   "true_capability_horizons"]  # fmt: skip

README = """# Forecast ledger

Append-only record of the overall capability forecasts and test-result forecasts made by
[AI Benchmark Aggregator & Forecaster](https://github.com/tapiotorsti/ai-benchmark-forecaster)
([dashboard](https://app.capabilityforecast.com/)). Every such
forecast that the project's `forecast`, `forecast-results` and `update` commands save is added
here, whether or not it later turns out to be right.

- `forecasts/*.json`: one file per forecast. `prediction_p10_p50_p90` is the interval for a single
  new frontier model, `trend_p10_p50_p90` the interval for the trend line. `monthly` gives the
  same by month (not stored before 2026-11-19).
- `results/*.json`: one file per run of the test-result forecasts (from 2026-12-22). For models in
  the IRT fit that were released in the past 12 months and have a θ standard error of at most 1,
  `forecasts` gives `[P10, P50, P90]` for the tests on which Epoch AI's data package of `data_date`
  had no result for the model yet (`data_date` is missing from the first file, where it was
  2026-12-22). Scores are on a 0-1 scale (share of the test's maximum), and the target coverage of
  the interval is 80%. A forecast is resolved by the first result that appears in the data package;
  tests that are never run stay unresolved. `validation` is the result on earlier data packages.
  These forecasts have their own method version (`R1b`). `baselines` (missing from the first files)
  gives the simple comparison values known at the time: the mean score on each test and the score
  of the same provider's previous model.
- `index.csv`: one row per file with its SHA-256.
- θ is a relative capability scale: GPT-4 (June 2023) = 0, GPT-5 = 3.5. `frontier` lists the
  record-setting models and their θ as estimated when the forecast was made. Their release dates are
  those in the project's database when the forecast was recorded.
- `method_version` 0 means the forecast was made before method versioning (2026-11-24).

## What this proves and what it does not

- Forecast files and existing rows of `index.csv` are never changed or removed; only this README may
  be updated. The project's tool does not force-push, and it stops if a published forecast has been
  changed.
- The commit history shows when each forecast was recorded, but commit dates and `recorded_at_utc`
  come from the project's own computer, and the push can be later. They are not independent proof of
  the publication time. A clone, fork or web archive copy made by someone else at the time is.
- Rows with `retroactive = true` were recorded more than a day after the forecast was computed, or
  the forecast was computed for a date more than one day in the past. They come from the project's
  own database, and this ledger does not prove that they were made in advance. The ledger was
  started on 2026-12-22, so this applies to the forecasts made before that day.
- Rerunning a forecast on the same day with the same model fit replaces the earlier one in the
  project's database, and only the latest test-result forecasts are kept there. Versions replaced
  before the ledger was started are therefore missing. If recording fails, a version can also be
  missing later.
- Cost forecasts are not included. Those made before 2026-12-30 used price sources that may not
  be republished.

## Checking a file

`sha256sum <file>` (`<file>` as in `index.csv`) must match the row in `index.csv`.

## Source

Benchmark data: [Epoch AI](https://epoch.ai/data), licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: scores were normalised, and the
θ values and forecasts were computed from them.
"""


class LedgerError(RuntimeError):
    """Kirja on ristiriidassa indeksin tai julkaistun historian kanssa."""


def _utc(local: datetime) -> datetime:
    """Kannan aikaleimat ovat paikallista aikaa ilman vyöhykettä."""
    return local.astimezone(UTC)


def _iso(dt: datetime) -> str:
    return f"{dt:%Y-%m-%dT%H:%M:%SZ}"


def _clean(x):
    """Pyöristää liukuluvut, jotta tiedosto on luettava. NaN ja ∞ eivät ole JSONia → null."""
    if isinstance(x, float):
        return round(x, 6) if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def forecast_entry(row: dict, run_info: dict | None, thetas: dict[str, tuple]) -> tuple[str, dict]:
    """(tiedostonimi, sisältö) yhdelle ennusteelle.

    row: Repository.get_capability_forecast_history()-alkio; thetas: model_id → (julkaisupäivä,
    θ, SE) ennusteen omasta IRT-ajosta."""
    result, created = row["result"], _utc(row["created_at"])
    suffix = re.sub(r"[^0-9A-Za-z]", "", row["run_id"].split(":", 1)[0].rsplit("_", 1)[-1])
    entry = {
        "ledger_format": FORMAT_VERSION,
        "forecast_id": row["run_id"],
        "as_of": str(result["as_of"])[:10],
        "created_at_utc": _iso(created),
        "method_version": str(result.get("method_version", "0")),
        "irt_run": {"run_id": row["irt_run_id"]}
        | {k: run_info[k] for k in ("n_models", "n_benchmarks", "n_observations") if run_info},
        "frontier": [
            {"model_id": m, "release_date": str(thetas[m][0]), "theta": thetas[m][1],
             "theta_se": thetas[m][2]}
            for m in result.get("frontier_models", []) if m in thetas
        ],
        "forecast": {k: result[k] for k in FORECAST_FIELDS if k in result},
    }  # fmt: skip
    return f"forecasts/{created:%Y%m%dT%H%M%SZ}_{suffix}.json", _clean(entry)


def result_entry(row: dict) -> tuple[str, dict]:
    """(tiedostonimi, sisältö) puuttuvien testitulosten ennusteille (A40)."""
    result, created = row["result"], _utc(row["created_at"])
    entry = {
        "ledger_format": FORMAT_VERSION,
        "forecast_id": row["run_id"],
        "as_of": result["as_of"],
        "created_at_utc": _iso(created),
        "method_version": result["method_version"],
        "irt_run": {"run_id": row["irt_run_id"]},
        **{
            k: result[k]
            for k in (
                "data_date",
                "n_forecasts",
                "n_calibration",
                "validation",
                "forecasts",
                "baselines",
            )
            if result.get(k) is not None
        },
    }
    return f"results/{created:%Y%m%dT%H%M%SZ}.json", _clean(entry)


def collect_entries(repo: Repository) -> dict[str, dict]:
    """Kaikki kannan julkaistavat ennusteet: tiedostonimi → sisältö."""
    out: dict[str, dict] = {}
    cache: dict[str, tuple] = {}
    for row in repo.get_capability_forecast_history():
        run = row["irt_run_id"]
        if run not in cache:
            scores = repo.get_capability_with_dates(run)
            cache[run] = (repo.get_run_info(run),
                          {m: (d, t, s) for m, d, t, s in scores.iter_rows()})  # fmt: skip
        name, entry = forecast_entry(row, *cache[run])
        out[name] = entry
    if results := repo.get_latest_result_forecasts():
        name, entry = result_entry(results)
        out[name] = entry
    return out


def read_index(folder: Path) -> list[dict]:
    path = folder / "index.csv"
    if not path.exists():
        return []
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8"))))


def verify(folder: Path) -> int:
    """Tarkistaa, että tiedostot vastaavat indeksiä. Palauttaa ennusteiden määrän."""
    rows = read_index(folder)
    names = [r["file"] for r in rows]
    if len(names) != len(set(names)):
        raise LedgerError("Ennustekirjan indeksissä on sama tiedosto kahdesti")
    for r in rows:
        path = folder / r["file"]
        if not path.exists():
            raise LedgerError(f"Ennustekirjasta puuttuu tiedosto {r['file']}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
            raise LedgerError(f"Ennustekirjan tiedostoa on muutettu: {r['file']}")
    extra = {f"{d}/{p.name}" for d in FOLDERS for p in (folder / d).glob("*")} - set(names)
    if extra:
        raise LedgerError(f"Ennustekirjassa on indeksoimattomia tiedostoja: {sorted(extra)}")
    return len(rows)


def append_entries(folder: Path, entries: dict[str, dict], now: datetime) -> list[str]:
    """Lisää puuttuvat ennusteet. Olemassa olevia tiedostoja ja indeksirivejä ei kirjoiteta
    uudelleen, vaikka koodi muotoilisi ne nyt toisin. now: aikavyöhykkeellinen aika."""
    known = {r["file"] for r in read_index(folder)}
    new = sorted(set(entries) - known)
    if not new:
        return []
    buf = io.StringIO()
    writer = csv.DictWriter(buf, INDEX_FIELDS, lineterminator="\n")
    if not known:
        writer.writeheader()
    for name in new:
        e = entries[name]
        # Testitulosennusteita on tuhansia, joten ne kirjoitetaan tiiviisti
        layout = {"separators": (",", ":")} if name.startswith("results/") else {"indent": 1}
        text = json.dumps(e, ensure_ascii=False, allow_nan=False, **layout) + "\n"
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        (folder / name).write_bytes(data)
        created = datetime.strptime(e["created_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        late = (created.date() - date.fromisoformat(e["as_of"])).days > 1
        writer.writerow({
            "file": name, "as_of": e["as_of"], "created_at_utc": e["created_at_utc"],
            "recorded_at_utc": _iso(now.astimezone(UTC)),
            "retroactive": str(now - created > RETROACTIVE_AFTER or late).lower(),
            "method_version": e["method_version"],
            "sha256": hashlib.sha256(data).hexdigest(),
        })  # fmt: skip
    with (folder / "index.csv").open("ab") as f:
        f.write(buf.getvalue().encode("utf-8"))
    return new


def git(cwd: Path, *args: str, check: bool = True) -> str:
    # GIT_TERMINAL_PROMPT=0: ajastettu ajo ei saa jäädä odottamaan tunnuksia.
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=False,
                             timeout=GIT_TIMEOUT_S)  # fmt: skip
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"git {args[0]} keskeytettiin {GIT_TIMEOUT_S} s jälkeen") from e
    if res.returncode and check:
        raise RuntimeError(f"git {args[0]} epäonnistui: {res.stderr.strip()[-300:]}")
    return res.stdout.strip() if not res.returncode else ""


def _check_append_only(folder: Path, base: str) -> None:
    """Julkaistuun versioon (base) nähden saa vain lisätä ennusteita ja indeksirivejä."""
    changed = git(folder, "diff", "--name-status", "--no-renames", base, "HEAD", "--", *FOLDERS)
    bad = [ln for ln in changed.splitlines() if not ln.startswith("A")]
    if bad:
        raise LedgerError(f"Julkaistuja ennusteita on muutettu tai poistettu: {bad[:5]}")
    removed = [ln for ln in git(folder, "diff", "--no-color", base, "HEAD", "--", "index.csv")
               .splitlines() if ln.startswith("-") and not ln.startswith("---")]  # fmt: skip
    if removed:
        raise LedgerError("Julkaistuja indeksirivejä on muutettu tai poistettu")


def open_worktree(root: Path, folder: Path, remote: bool, branch: str = BRANCH) -> None:
    """Avaa haaran työkansion, johon on haettu julkaistu tila. Pääkansioon ei kosketa."""
    if remote:
        git(
            root, "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
        )
    if not folder.exists():
        git(root, "worktree", "prune")
        if git(root, "branch", "--list", branch):
            git(root, "worktree", "add", str(folder), branch)
        elif remote:
            git(root, "worktree", "add", "-b", branch, str(folder), f"origin/{branch}")
        else:
            git(root, "worktree", "add", "--orphan", "-b", branch, str(folder))
    if git(folder, "rev-parse", "--abbrev-ref", "HEAD", check=False) not in ("", "HEAD", branch):
        raise LedgerError(f"Työkansiossa {folder.name} on väärä haara")
    if git(folder, "rev-parse", "--verify", "--quiet", "HEAD", check=False):
        git(folder, "reset", "--quiet", "--hard")  # keskeytyneen ajon jäänteet
    git(folder, "clean", "-fdq")
    if remote:
        git(folder, "merge", "--quiet", "--ff-only", f"origin/{branch}")


def update_ledger(paths: Paths, *, push: bool = False, now: datetime | None = None) -> str:
    """Lisää kannan uudet kyvykkyysennusteet kirjaan, commitoi ja (push) puskee haaran.

    Pusku on aina tavallinen (ei --force). Jos aiempi pusku epäonnistui, sen commitit menevät
    seuraavalla kerralla mukana."""
    now = now or datetime.now(UTC)
    root, folder = paths.root.resolve(), paths.data_dir.resolve() / "forecast_ledger"
    with Repository.connect(paths.db_path, read_only=True, wait_seconds=120.0) as repo:
        entries = collect_entries(repo)
    # ls-remote erottaa puuttuvan haaran (tyhjä tulos) verkkovirheestä (poikkeus): muuten
    # verkkokatko aloittaisi uuden, tyhjän historian.
    remote = bool(git(root, "ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}"))
    open_worktree(root, folder, remote)
    verify(folder)
    new = append_entries(folder, entries, now)
    # -text: tiivisteet lasketaan tavuista, joten rivinvaihtoja ei saa muuntaa
    for name, text in ((".gitattributes", "* -text\n"), ("README.md", README)):
        (folder / name).write_bytes(text.encode("utf-8"))
    total = verify(folder)
    git(folder, "add", "-A")
    if git(folder, "status", "--porcelain"):
        msg = f"Add {len(new)} forecast{'s' if len(new) != 1 else ''}" if new else "Update README"
        git(folder, "commit", "--quiet", "-m", f"{msg} ({now:%Y-%m-%d})")
    if remote:
        _check_append_only(folder, f"origin/{BRANCH}")
    if push:
        git(folder, "push", "--quiet", "origin", f"{BRANCH}:{BRANCH}")
    head = git(folder, "rev-parse", "--short", "HEAD")
    return f"{len(new)} uutta, yhteensä {total} ennustetta ({head})"
