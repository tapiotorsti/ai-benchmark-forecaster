"""A42: viikkokatsaus, sen tekstit ja staattiset sivut."""

import subprocess
import xml.etree.ElementTree as ET
from datetime import date, datetime

import numpy as np
import polars as pl
import pytest

from forecaster import weekly, weekly_site
from forecaster.dashboard import weekly_text as wt
from forecaster.db.repository import WEEKLY_KIND, Repository
from forecaster.models.forecaster import ForecastConfig


def _run(day: str, created: str | None = None, version="1", run="r"):
    return {"run_id": run, "irt_run_id": run, "created_at": datetime.fromisoformat(created or day),
            "result": {"as_of": day, "method_version": version}}  # fmt: skip


def test_week_uses_first_day_and_its_last_run():
    history = [
        _run("2026-11-23", version=None),  # ennen menetelmäversiota
        _run("2026-11-30", run="a"),
        _run("2026-11-30", run="b"),  # saman päivän uusinta korvaa
        _run("2026-12-02", run="c"),
        _run("2026-12-07", created="2026-12-20", run="d"),  # takautuva
        _run("2026-12-09", run="e"),
    ]
    history[0]["result"].pop("method_version")
    assert [w["run_id"] for w in weekly.week_ends(history)] == ["b", "e"]


def _scores(n: int, shift: float = 0.0) -> pl.DataFrame:
    days = [date(2023, 1 + i % 12, 1).replace(year=2023 + i // 12) for i in range(n)]
    theta = np.linspace(0.0, n / 12, n) + shift
    return pl.DataFrame({"model_id": [f"m{i}" for i in range(n)], "release_date": days,
                         "theta": theta, "theta_se": [0.1] * n})  # fmt: skip


def test_forecast_change_parts_sum_and_point_to_the_cause():
    cfg = ForecastConfig(n_boot=100)
    day0, day1 = date(2026, 2, 2), date(2026, 2, 9)
    old = _scores(36)
    f = weekly.forecast_change(old, _scores(36, 0.5), day0, day1, cfg)
    parts = f["from_reestimation"] + f["from_time"] + f["from_new_models"]
    assert parts == pytest.approx(f["p50_after"] - f["p50_before"])
    assert f["from_reestimation"] == pytest.approx(0.5, abs=0.1) and f["from_new_models"] == 0
    assert f["target"] == date(2027, 2, 9)
    new = pl.DataFrame({"model_id": ["x"], "release_date": [date(2026, 2, 5)], "theta": [5.0],
                        "theta_se": [0.1]})  # fmt: skip
    g = weekly.forecast_change(old, pl.concat([old, new]), day0, day1, cfg)
    assert g["from_reestimation"] == 0 and g["from_new_models"] > 0.1
    # Aiemmin SE-rajalla karsittu malli ei ole uusi
    k = weekly.forecast_change(old, pl.concat([old, new]), day0, day1, cfg, {*old["model_id"], "x"})
    assert k["from_new_models"] == 0


def review(**kw) -> dict:
    r = {
        "start": "2026-12-14", "end": "2026-12-21", "compiled": "2026-12-22",
        "retrospective": False, "method_versions": ["1", "1", "1"],
        "leader_before": {"model_id": "a", "name": "A", "theta": 5.8, "se": 0.2},
        "leader_after": {"model_id": "b", "name": "B <1>", "theta": 6.1, "se": 0.25},
        "previous_leader_now": {"theta": 5.7, "se": 0.2}, "leader_was_known": False,
        "forecast": {"target": "2027-12-21", "p50_before": 7.6, "p50_after": 7.8,
                     "from_reestimation": 0.01, "from_time": -0.04, "from_new_models": 0.23},
        "new_models": [{"model_id": "b", "name": "B <1>", "provider": "X,Y", "theta": 6.1,
                        "se": 0.25, "release_date": "2026-12-11", "rank": 1, "record": True},
                       {"model_id": "c", "name": "C", "provider": "X", "theta": 2.0, "se": 1.4,
                        "release_date": "2026-12-12", "rank": None, "record": False}],
        "results": {"n": 1, "n_models": 1, "new_tests": ["t"],
                    "tests": [{"benchmark_id": "t", "name": "T", "n": 1}]},
        "moves": [], "n_moves": 0, "record_forecasts": [],
        "resolved_tests": {"n": 1, "hits": 1},
    }  # fmt: skip
    return r | kw


def test_texts_follow_the_numbers():
    r = review()
    assert wt.lead(r, "en") == (
        "B <1> took the lead (6.10 ± 0.25 θ). The previous leader, A, is now at 5.70 ± 0.20 θ. "
        "The forecast for 21 Dec 2027 rose by 0.20 θ to 7.8 θ."
    )
    body = dict(wt.sections(r, "en"))
    assert body["Why the forecast changed"] == [
        "Largest parts of the change: new models +0.23 θ and the passage of time -0.04 θ."
    ]
    assert body["New models"][1].endswith("too uncertain to rank, released 12 Dec 2026.")
    assert body["New test results"] == ["1 new result for 1 model on 1 test.",
                                        "New in the data: T (1)."]  # fmt: skip
    assert "1 test-result forecast was resolved, and 1 hit" in body["Resolved forecasts"][0]
    assert "jälkikäteen" not in wt.note(r, "fi") and "vaihtui" not in wt.note(r, "fi")
    assert "vaihtui" in wt.note(review(method_versions=["1", "2", "2"]), "fi")
    assert "varovainen" not in wt.note(r, "fi")  # vanha katsaus ilman kenttää
    assert "varovainen arvio" in wt.note(review(cautious_se=True), "fi")
    assert "jälkikäteen" in wt.note(review(retrospective=True), "fi")
    # Pieni muutos kerrotaan ennallaan pysyneenä, eikä sitä eritellä
    same = review(forecast=r["forecast"] | {"p50_after": 7.65}, leader_after=r["leader_before"])
    assert "edelleen kärjessä" in wt.lead(same, "fi") and "ennallaan" in wt.lead(same, "fi")
    assert "Miksi ennuste muuttui" not in dict(wt.sections(same, "fi"))
    # Molemmissa kielissä samat osiot ja rivimäärät
    assert [len(x) for _, x in wt.sections(r, "fi")] == [len(x) for _, x in wt.sections(r, "en")]
    assert wt.sections(review(results=None), "fi")
    unchecked = dict(wt.sections(review(resolved_tests=None), "en"))
    assert "not checked" in unchecked["Resolved forecasts"][0]


class FakeRepo:
    def __init__(self, scores: dict, results: dict | None):
        self.scores, self.results = scores, results
        self.converged = True
        self.cov: dict = {}  # run_id → (model_ids, kovarianssi)

    def get_capability_with_dates(self, run_id):
        return self.scores[run_id]

    def get_theta_covariance(self, run_id):
        return self.cov.get(run_id)

    def get_run_info(self, run_id):
        return {"converged": self.converged}

    def get_latest_result_forecasts(self):
        return self.results

    def get_model_labels(self):
        return {"x": ("Malli X", "Y")}


def test_review_counts_only_own_method_and_fresh_results(monkeypatch):
    from forecaster.config import get_paths

    monkeypatch.setattr(weekly, "new_results", lambda *a: None)
    monkeypatch.setattr(weekly, "N_SEEDS", 1)
    old = _scores(36)
    unsure = pl.DataFrame({"model_id": ["u"], "release_date": [date(2025, 6, 1)], "theta": [1.0],
                           "theta_se": [3.0]})  # fmt: skip
    new = pl.DataFrame({"model_id": ["x"], "release_date": [date(2026, 2, 5)], "theta": [3.5],
                        "theta_se": [0.1]})  # fmt: skip
    sure = unsure.with_columns(theta_se=pl.lit(0.2))

    def run(day, version, irt):
        h = _run(day, version=version, run=irt)
        band = [{"date": d, "prediction_p10_p50_p90": [2.0, 3.0, 4.0]}
                for d in ("2026-01-01", "2027-01-01")]  # fmt: skip
        h["result"] |= {"monthly": band, "current_frontier_theta": 2.9,
                        "frontier_models": ["x" if irt == "b" else "m35"]}  # fmt: skip
        return h

    history = [
        run("2026-01-26", "0", "a"),
        run("2026-02-02", "1", "a"),
        run("2026-02-09", "1", "b"),
    ]
    scores = {"a": pl.concat([old, unsure]), "b": pl.concat([old, sure, new])}
    hit = {"resolved": "2026-02-08", "p10": 0.1, "y": 0.2, "p90": 0.3}

    def build(created, resolved, cov=None, converged=True):
        res = {"created_at": datetime.fromisoformat(created), "result": {"resolved": resolved}}
        repo = FakeRepo(scores, res)
        repo.cov, repo.converged = cov or {}, converged
        return weekly.build_review(repo, get_paths(None), history, history[1],
                                   history[2], date(2026, 2, 9))  # fmt: skip

    r = build("2026-02-09", [hit, hit | {"resolved": "2026-02-01"}])
    assert r["record_forecasts"] == [{"model_id": "x", "name": "Malli X", "hits": 1, "n": 1}]
    assert r["resolved_tests"] == {"n": 1, "hits": 1} and not r["retrospective"]
    assert not r["cautious_se"] and r["leader_after"]["se"] == pytest.approx(0.1)
    # Varovainen SE vaihtaa vain näytettävän luvun: suodatus ja ennuste ennallaan
    ids = scores["b"]["model_id"].to_list()
    c = build("2026-02-09", [], {"b": (ids, np.eye(len(ids)) * 4.0)})
    assert c["cautious_se"] and c["leader_after"]["se"] == pytest.approx(2.0)
    assert c["new_models"][0]["se"] == pytest.approx(2.0) and c["new_models"][0]["rank"] == 1
    assert c["forecast"] == r["forecast"]
    failed = build("2026-02-09", [], {"b": (ids, np.eye(len(ids)))}, converged=False)
    assert not failed["cautious_se"]
    # SE-rajan alittanut vanha malli ei ole uusi
    assert [m["model_id"] for m in r["new_models"]] == ["x"] and r["leader_was_known"] is False
    # Vanha ajo tai puuttuva ennustekirja: ei tarkistettu (eikä nolla)
    assert build("2026-02-02", [])["resolved_tests"] is None
    assert build("2026-02-09", None)["resolved_tests"] is None


def test_new_results_compare_packages_of_the_two_days(tmp_path, monkeypatch):
    from forecaster.config import get_paths
    from forecaster.ingest import epoch_ai, epoch_archive

    paths = get_paths(tmp_path)
    contents = {"2026-02-01": {("t", "v1")},
                "2026-02-09": {("t", "v1"), ("t", "v2"), ("s", "v1"), ("t", "tuntematon")},
                "2026-02-12": {("t", "v3")}}  # fmt: skip
    for day in contents:
        d = paths.raw_dir / epoch_ai.SOURCE / day
        (d / "extracted").mkdir(parents=True)
        (d / "benchmark_data.zip").touch()
        (d / "extracted" / "benchmark_metadata.csv").write_text("a\n1\n")
    monkeypatch.setattr(weekly, "load_epoch_benchmarks", lambda p: None)
    monkeypatch.setattr(epoch_ai, "build_benchmarks", lambda *a: (None, [], None, None))
    monkeypatch.setattr(epoch_archive, "presence", lambda f, specs: contents[f.parent.name])

    class Repo:
        def get_evaluation_keys(self):
            rows = [("t", "v1", "m1"), ("t", "v2", "m2"), ("s", "v1", "m1"), ("t", "v3", "m3")]
            cols = ["benchmark_id", "model_version", "model_id"]
            df = pl.DataFrame(rows, schema=cols, orient="row")
            return df.with_columns(source_name=pl.lit("epoch_ai"))

        def get_benchmark_names(self):
            return {"t": "T"}

    r = weekly.new_results(paths, Repo(), date(2026, 2, 2), date(2026, 2, 10))
    assert (r["n"], r["n_models"], r["new_tests"]) == (2, 2, ["s"])
    assert r["by_model"] == {"m1": 1, "m2": 1}
    assert weekly.new_results(paths, Repo(), date(2026, 1, 1), date(2026, 2, 10)) is None


def test_site_has_valid_feeds_and_escaped_pages():
    files = weekly_site.site_files([review(), review(end="2026-12-14", start="2026-12-07")])
    assert {"index.html", "fi/index.html", "2026-12-21.html", "fi/2026-12-14.html"} <= set(files)
    assert "B &lt;1&gt; took the lead" in files["2026-12-21.html"]
    for lang, name in (("en", "feed.xml"), ("fi", "fi/feed.xml")):
        items = ET.fromstring(files[name].split("\n", 1)[1]).findall("channel/item")
        guids = [i.findtext("guid") for i in items]
        old = "https://tapiotorsti.github.io/ai-benchmark-forecaster/" + weekly_site.FOLDER[lang]
        assert guids == [f"{old}{d}.html" for d in ("2026-12-21", "2026-12-14")]  # ei saa muuttua
        links = [i.findtext("link") for i in items]
        assert links == [weekly_site.page_url(d, lang) for d in ("2026-12-21", "2026-12-14")]
        assert all(x.removeprefix(weekly_site.SITE_URL + "/") in files for x in links)
        assert items[0].findtext("pubDate") == "Mon, 21 Dec 2026 12:00:00 +0000"


def test_reviews_are_kept_and_do_not_hide_forecasts(tmp_path):
    with Repository.connect(tmp_path / "t.duckdb") as r:
        r.init_db()
        r._run("INSERT INTO irt_runs (run_id, domain) VALUES ('i', 'overall')")
        r.save_forecast("fc_1:capability", "i", "capability", {}, {"x": 1})
        for end in ("2026-12-14", "2026-12-21", "2026-12-21"):  # uusinta korvaa saman viikon
            r.save_weekly_review("i", review(end=end))
        assert [w["end"] for w in r.get_weekly_reviews()] == ["2026-12-21", "2026-12-14"]
        assert r.get_latest_forecasts() == {"capability": {"x": 1}}
        assert WEEKLY_KIND == "weekly_review"


def test_saved_weeks_are_not_recomputed(tmp_path, monkeypatch):
    from forecaster.config import get_paths

    paths = get_paths(tmp_path)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    with Repository.connect(paths.db_path) as r:
        r.init_db()
        r._run("INSERT INTO irt_runs (run_id, domain) VALUES ('i', 'overall')")
        for day in ("2026-12-07", "2026-12-14", "2026-12-21"):
            r.save_forecast(f"fc_{day}:capability", "i", "capability", {},
                            {"as_of": day, "method_version": "1"})  # fmt: skip
        r._run("UPDATE forecast_runs SET created_at = CAST(substr(run_id, 4, 10) AS TIMESTAMP)")
    monkeypatch.setattr(
        weekly, "build_review", lambda repo, p, h, a, b, today: review(end=b["result"]["as_of"])
    )
    monday = date(2026, 12, 21)
    assert weekly.run_weekly(paths, monday) == ["2026-12-14", "2026-12-21"]
    assert weekly.run_weekly(paths, monday) == ["2026-12-21"]  # saman päivän uusinta-ajo
    assert weekly.run_weekly(paths, date(2026, 12, 22)) == []


def test_site_branch_is_published_without_force(tmp_path, monkeypatch):
    import os

    from forecaster.config import get_paths

    def git(cwd, *args) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                              encoding="utf-8").stdout.strip()  # fmt: skip

    for k in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(k)
    root, origin = tmp_path / "proj", tmp_path / "origin.git"
    (root / "data").mkdir(parents=True)
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(root, "init", "-q", "-b", "main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com")):
        git(root, "config", k, v)
    git(root, "remote", "add", "origin", str(origin))
    (root / ".gitignore").write_text("data/\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "a")
    paths = get_paths(root)
    with Repository.connect(paths.db_path) as r:
        r.init_db()
        r._run("INSERT INTO irt_runs (run_id, domain) VALUES ('i', 'overall')")
        r.save_weekly_review("i", review())
    assert weekly_site.update_site(paths, push=True) == "1 katsausta, uusin 2026-12-21"
    first = git(origin, "rev-parse", "gh-pages")
    assert "fi/feed.xml" in git(origin, "ls-tree", "-r", "--name-only", "gh-pages")
    weekly_site.update_site(paths, push=True)  # ei muutoksia → ei uutta commitia
    assert git(origin, "rev-parse", "gh-pages") == first
    with Repository.connect(paths.db_path) as r:
        r.save_weekly_review("i", review(end="2026-12-28"))
    weekly_site.update_site(paths, push=True)
    git(origin, "merge-base", "--is-ancestor", first, "gh-pages")
    assert git(root, "status", "--porcelain") == ""
