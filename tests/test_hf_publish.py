"""Hugging Face -julkaisu (A46): tilojen sisältö ja lähetys ilman verkkoa."""

import tomllib

import polars as pl
import pytest
import yaml

from forecaster import front_site, hf_publish, open_data, release_gate
from forecaster.config import get_paths

FILES = {".nojekyll": "", "index.html": "a", "models/a.html": "a", "fi/models/a.html": "a",
         "2026-12-21.html": "a"}  # fmt: skip


def names(folder):
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def source(tmp_path):
    """Julkaisuhaaran työkansio, jossa on myös tiedostoja, joita ei saa viedä."""
    folder = tmp_path / "data" / "public_site"
    for name, text in {
        "app/dashboard.py": "x", "app/__pycache__/x.pyc": "x", "src/forecaster/a.py": "x",
        "src/forecaster/models/b.py": "x", "config/a.yaml": "x", "public/benchmark.duckdb": "x",
        ".streamlit/config.toml": "[theme]\nprimaryColor = '#2a78d6'\n", "pyproject.toml": "x",
        "LICENSE": "x", "CLAUDE.md": "x", "public/other.duckdb": "x",
        ".streamlit/secrets.toml": "x",
        "requirements.txt": "# otsikko\n--extra-index-url https://x\npyyaml>=6.0\n",
    }.items():  # fmt: skip
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def test_app_space_has_only_what_the_app_needs(source, tmp_path):
    out = tmp_path / "out"
    hf_publish.build_app(source, out)
    assert names(out) == {
        "app/dashboard.py", "src/forecaster/a.py", "src/forecaster/models/b.py", "config/a.yaml",
        "public/benchmark.duckdb", ".streamlit/config.toml", "pyproject.toml", "LICENSE",
        "requirements.txt", "Dockerfile", "README.md",
    }  # fmt: skip
    rows = (out / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert rows == ["--extra-index-url https://x", f"pyyaml=={yaml.__version__}"]
    config = tomllib.loads((out / ".streamlit/config.toml").read_text(encoding="utf-8"))
    assert config["theme"] and config["server"]["corsAllowedOrigins"] == [
        f"https://app.{hf_publish.DOMAIN}"
    ]


def test_assistant_space_runs_the_public_server(source, tmp_path):
    """Vain palvelimen tarvitsemat osat, ei käyttöliittymän kirjastoja; käynnistyskomento on
    olemassa oleva CLI-komento valitsimineen."""
    import json
    import re
    from importlib.metadata import version

    from typer.testing import CliRunner

    from forecaster.cli import app

    with (source / "requirements.txt").open("a", encoding="utf-8") as f:
        f.write("streamlit>=1.38\nplotly>=5.24\n")
    out = tmp_path / "out"
    hf_publish.build_assistant(source, out)
    assert names(out) == {
        "src/forecaster/a.py", "src/forecaster/models/b.py", "config/a.yaml",
        "public/benchmark.duckdb", "pyproject.toml", "LICENSE", "requirements.txt", "Dockerfile",
        "README.md",
    }  # fmt: skip
    rows = (out / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert rows == ["--extra-index-url https://x", f"pyyaml=={yaml.__version__}",
                    f"mcp=={version('mcp')}"]  # fmt: skip
    docker = (out / "Dockerfile").read_text(encoding="utf-8")
    assert "POLARS_MAX_THREADS=1" in docker and "PYTHONPATH=src" in docker
    cmd = json.loads(re.search(r"^CMD (.+)$", docker.replace("\\\n", ""), re.M)[1])
    assert cmd[:4] == ["python", "-m", "forecaster.cli", "assistant"]
    result = CliRunner().invoke(app, [*cmd[3:-1], f"--root={tmp_path}"])
    assert result.exit_code == 1 and "export-public" in result.output  # vain kanta puuttuu


def test_missing_public_database_stops_the_build(source, tmp_path):
    (source / "public/benchmark.duckdb").unlink()
    with pytest.raises(FileNotFoundError, match="benchmark.duckdb"):
        hf_publish.build_app(source, tmp_path / "out")


def test_site_space_keeps_model_pages(tmp_path):
    hf_publish.build_site(FILES, tmp_path)
    assert names(tmp_path) == set(FILES) - {".nojekyll"} | {"README.md"}


@pytest.mark.parametrize("readme", [hf_publish.SITE_README, hf_publish.APP_README,
                                    hf_publish.ASSISTANT_README])  # fmt: skip
def test_space_metadata_is_valid(readme):
    meta = yaml.safe_load(readme.split("---")[1])
    assert meta["sdk"] in ("static", "docker") and len(meta["short_description"]) <= 60


def test_upload_never_deletes_weekly_reviews(source, tmp_path, monkeypatch):
    calls = {}

    class Api:
        def whoami(self):
            return {"name": "owner"}

        def create_repo(self, repo, **kw):
            assert kw["exist_ok"]

        def upload_folder(self, *, repo_id, repo_type, folder_path, delete_patterns, **kw):
            calls[repo_id] = (names(folder_path), delete_patterns)
            assert repo_type == ("dataset" if repo_id.endswith("-data") else "space")

    monkeypatch.setattr(hf_publish, "_api", Api)
    monkeypatch.setattr(front_site, "load_public", lambda paths: None)
    monkeypatch.setattr(front_site, "build", lambda d: FILES)
    tables = {"models": pl.DataFrame({"model_id": ["a"]})}
    monkeypatch.setattr(open_data, "build", lambda paths, d: tables)
    done = hf_publish.publish(get_paths(tmp_path))
    assert done == ", ".join(calls) and len(calls) == 4
    data, delete = calls["owner/capability-forecast-data"]
    assert data == {"data/models.parquet", "README.md", "LICENSE"}
    assert delete == ["data/*.parquet"]  # poistuneet taulut pois myös datajoukosta
    files, delete = calls["owner/capability-forecast"]
    assert "models/a.html" in files
    assert delete == ["models/*.html", "fi/models/*.html"]


def test_blocked_data_is_not_published(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from forecaster.cli import app

    sent = []
    monkeypatch.setattr(hf_publish, "publish", lambda paths, only: sent.append(only) or "ok")
    monkeypatch.setattr(release_gate, "run_gate", lambda paths: [])
    monkeypatch.setattr(release_gate, "exit_code", lambda found: 3)
    args = ["publish-hf", "--only", "site", "--root", str(tmp_path)]
    assert CliRunner().invoke(app, args).exit_code == 1 and not sent
    monkeypatch.setattr(release_gate, "exit_code", lambda found: 0)
    assert CliRunner().invoke(app, args).exit_code == 0
    assert sent == ["site"]


def test_update_step_runs_in_its_own_process_with_a_time_limit(tmp_path, monkeypatch):
    import subprocess

    from forecaster import update

    paths = get_paths(tmp_path)
    result = subprocess.CompletedProcess([], 0, "[varoitus] x\nHugging Face: a, b\n", "")

    def run(cmd, **kw):
        assert cmd[2:4] == ["forecaster.cli", "publish-hf"] and kw["timeout"] > 0
        return result

    monkeypatch.setattr(subprocess, "run", run)
    assert update.publish_hugging_face(paths) == "a, b"
    result.returncode, result.stderr = 1, "ei verkkoa"
    with pytest.raises(RuntimeError, match="ei verkkoa"):
        update.publish_hugging_face(paths)
