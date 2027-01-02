"""Julkaisu Hugging Faceen: sivusto ja sovellus omina Space-tiloinaan (A46), avoin data (A48)
ja avustajatyökalu (A52).

- Staattinen sivusto (`capability-forecast`): samat tiedostot kuin haarassa gh-pages.
- Sovellus (`capability-forecast-app`): Docker-tila, joka ajaa Streamlitiä. Tiedostot otetaan
  julkaisuhaaran työkansiosta (data/public_site), jonka publish_public.py rakentaa ajettuaan
  laatuportin (eston voi hyväksyä käsin). `publish-hf` tarkistaa portilla paikallisen kannan, ei
  kansion sisältöä.
- Avoin data (`capability-forecast-data`): datajoukko, jonka taulut kokoaa open_data.py.
- Avustajatyökalu (`capability-forecast-mcp`): Docker-tila, joka ajaa MCP-palvelinta samasta
  työkansiosta kuin sovellus.

Tunnukset tulevat komennosta `hf auth login`; niitä ei lueta eikä tallenneta täällä. Kirjasto
huggingface_hub (pip install -e ".[publish]") tuodaan vasta lähetettäessä.
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import date
from importlib.metadata import version
from pathlib import Path

from forecaster.config import Paths
from forecaster.owner_credits import links
from forecaster.weekly_site import ASSISTANT_URL, write_site

SITE_SPACE = "capability-forecast"
APP_SPACE = "capability-forecast-app"
ASSISTANT_SPACE = "capability-forecast-mcp"
DATASET = "capability-forecast-data"
DOMAIN = "capabilityforecast.com"
PORT = 8501
TARGETS = ("site", "app", "data", "assistant")
# Kaikki, mitä sovellus tarvitsee. Muuta ei viedä.
APP_PARTS = ("app", "src/forecaster", "config", "public/benchmark.duckdb",
             ".streamlit/config.toml", "pyproject.toml", "LICENSE")  # fmt: skip
ASSISTANT_PARTS = ("src/forecaster", "config", "public/benchmark.duckdb", "pyproject.toml",
                   "LICENSE")  # fmt: skip
CREDIT = (
    "- Benchmark results: [Epoch AI](https://epoch.ai/data), "
    "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified: scores were "
    "normalised, and the capability estimates and forecasts were computed from them.\n"
    + "".join(f"- {link}\n" for link in links())
    + "- Prices: this project's own collection, "
    "[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).\n"
    "- Code: MIT, https://github.com/tapiotorsti/ai-benchmark-forecaster\n"
)

SITE_README = f"""---
title: AI Capability Forecast
emoji: 📈
colorFrom: blue
colorTo: indigo
sdk: static
app_file: index.html
header: mini
short_description: AI model forecasts, scored in public
---

{CREDIT}"""

APP_README = f"""---
title: AI Capability Forecast – app
emoji: 📊
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: {PORT}
header: mini
short_description: Compare AI models, prices and forecasts
---

{CREDIT}"""

ASSISTANT_README = f"""---
title: AI Capability Forecast – MCP server
emoji: 💬
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: {PORT}
header: mini
short_description: AI model prices and capability for AI assistants
tags:
  - mcp-server
---

A read-only MCP server for AI assistants: model prices, capability estimates and test score
forecasts. Address: `{ASSISTANT_URL}` (streamable HTTP, no sign-in).

{CREDIT}"""

DOCKERFILE = f"""FROM python:3.12-slim
RUN useradd -m -u 1000 user
WORKDIR /home/user/app
# Riippuvuudet omana kerroksenaan: viikoittainen datapäivitys ei asenna niitä uudelleen
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user . .
USER user
ENV PYTHONUNBUFFERED=1 POLARS_MAX_THREADS=1
EXPOSE {PORT}
CMD ["streamlit", "run", "app/dashboard.py", "--server.port={PORT}", \
"--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]
"""

ASSISTANT_DOCKERFILE = f"""{DOCKERFILE.split("ENV ")[0]}\
ENV PYTHONUNBUFFERED=1 POLARS_MAX_THREADS=1 PYTHONPATH=src
EXPOSE {PORT}
CMD ["python", "-m", "forecaster.cli", "assistant", "--http", "--address=0.0.0.0", \
"--port={PORT}", "--root=."]
"""

# Välityspalvelimen takana Host-otsake voi poiketa selaimen osoitteesta, jolloin Streamlit
# hylkäisi websocket-yhteyden omasta verkkotunnuksesta.
SERVER_CONFIG = f"""
[server]
corsAllowedOrigins = ["https://app.{DOMAIN}"]
"""


def pinned(requirements: str) -> str:
    """Lukitsee riippuvuudet tämän koneen versioihin, joilla testit on ajettu."""
    rows = []
    for row in requirements.splitlines():
        name = row.split(">=")[0].strip()
        if ">=" in row and not row.startswith(("#", "-")):
            row = f"{name}=={version(name).split('+')[0]}"
        if not row.startswith("#"):
            rows.append(row)
    return "\n".join(rows) + "\n"


def _copy(source: Path, out: Path, parts: tuple[str, ...]) -> None:
    for part in parts:
        src, target = source / part, out / part
        if not src.exists():
            raise FileNotFoundError(f"Julkaisukansiosta puuttuu {part}. Aja publish_public.py.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, target, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, target)


def build_app(source: Path, out: Path) -> None:
    """Kokoaa sovelluksen tilan. source: julkaisuhaaran työkansio."""
    _copy(source, out, APP_PARTS)
    theme = out / ".streamlit" / "config.toml"
    text = theme.read_text(encoding="utf-8")
    if "[server]" in text:
        raise ValueError("config.toml: [server] on jo määritelty; yhdistä se SERVER_CONFIGiin.")
    requirements = (source / "requirements.txt").read_text(encoding="utf-8")
    write_site(out, {
        ".streamlit/config.toml": text + SERVER_CONFIG,
        "requirements.txt": pinned(requirements),
        "Dockerfile": DOCKERFILE,
        "README.md": APP_README,
    })  # fmt: skip


def build_assistant(source: Path, out: Path) -> None:
    """Kokoaa avustajatyökalun tilan. source: julkaisuhaaran työkansio."""
    _copy(source, out, ASSISTANT_PARTS)
    rows = (source / "requirements.txt").read_text(encoding="utf-8").splitlines()
    needed = [r for r in rows if not r.startswith(("streamlit", "plotly"))] + ["mcp>=2.4"]
    write_site(out, {
        "requirements.txt": pinned("\n".join(needed)),
        "Dockerfile": ASSISTANT_DOCKERFILE,
        "README.md": ASSISTANT_README,
    })  # fmt: skip


def build_site(files: dict[str, str], out: Path) -> None:
    """Kokoaa staattisen sivuston tilan. files: front_site.render()."""
    # Yhdellä kutsulla: write_site poistaa mallisivut, joita sen saamassa luettelossa ei ole
    pages = {k: v for k, v in files.items() if k != ".nojekyll"}
    write_site(out, pages | {"README.md": SITE_README})


def _api():
    """HfApi, joka käyttää IPv4:ää ja yrittää katkennutta yhteyttä uudelleen.

    Ajokoneen IPv6-yhteys Hugging Faceen katkesi 5 kertaa 12:sta (2026-12-29), IPv4 ei
    kertaakaan 12:sta. Koskee rajapinnan kutsuja: suuret tiedostot lähettää hf_xet, joka ei käytä
    tätä asiakasta. Koko vaiheen aikaraja on update.publish_hugging_facessa."""
    import httpx2
    from huggingface_hub import HfApi, set_client_factory

    set_client_factory(
        lambda: httpx2.Client(
            transport=httpx2.HTTPTransport(local_address="0.0.0.0", retries=3),
            follow_redirects=True,
            timeout=120.0,
        )
    )
    return HfApi()


def _upload(
    api, owner: str, name: str, sdk: str | None, folder: Path, delete: list[str] | None
) -> str:
    """sdk: tilan tyyppi, None = datajoukko. Palauttaa repon nimen."""
    repo, kind = f"{owner}/{name}", "space" if sdk else "dataset"
    api.create_repo(repo, repo_type=kind, space_sdk=sdk, exist_ok=True)
    api.upload_folder(repo_id=repo, repo_type=kind, folder_path=folder,
                      delete_patterns=delete,
                      commit_message=f"Publish ({date.today():%Y-%m-%d})")  # fmt: skip
    return repo


def publish(paths: Paths, only: str | None = None) -> str:
    """Lähettää kaikki kohteet (TARGETS) tai vain yhden niistä.
    Kutsujan on ajettava laatuportti ensin. Palauttaa yhteenvedon."""
    from forecaster import front_site, open_data

    todo = TARGETS if only is None else (only,)
    api = _api()
    owner = api.whoami()["name"]
    done = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        public = front_site.load_public(paths) if {"site", "data"} & set(todo) else None
        if "site" in todo:
            folder = Path(tmp) / "site"
            build_site(front_site.build(public), folder)
            # Vanhentuneet mallisivut pois; viikkokatsausten osoitteet säilyvät aina
            stale = ["models/*.html", "fi/models/*.html"]
            done.append(_upload(api, owner, SITE_SPACE, "static", folder, stale))
        if "app" in todo:
            folder = Path(tmp) / "app"
            build_app(paths.data_dir.resolve() / "public_site", folder)
            done.append(_upload(api, owner, APP_SPACE, "docker", folder, ["*"]))
        if "data" in todo:
            folder = Path(tmp) / "data"
            open_data.write(open_data.build(paths, public), folder)
            # Taulut, joita ei enää julkaista, poistuvat myös datajoukosta
            done.append(_upload(api, owner, DATASET, None, folder, ["data/*.parquet"]))
        if "assistant" in todo:
            folder = Path(tmp) / "assistant"
            build_assistant(paths.data_dir.resolve() / "public_site", folder)
            done.append(_upload(api, owner, ASSISTANT_SPACE, "docker", folder, ["*"]))
    return ", ".join(done)
