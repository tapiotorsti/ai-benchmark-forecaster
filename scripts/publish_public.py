"""Julkisen dashboardin julkaisu: haara public-data = main + julkinen kanta.

Streamlit Community Cloud ajaa haaraa public-data (pääskripti app/dashboard.py), ja
`forecaster publish-hf` kokoaa Hugging Facen sovelluksen samasta työkansiosta. Skripti
0. ajaa laatuportin (`forecaster check-release`) ja pysähtyy, jos se estää julkaisun,
1. vie julkisen kannan (`forecaster export-public`: Epoch AI -data ja vain oman hintakannan hinnat),
2. asettaa haaran public-data mainin kohdalle erillisessä työkansiossa data/public_site
   (pääkansion työpuuhun ei kosketa, joten ajastettu päivitys ei häiriinny),
3. lisää kannan (public/benchmark.duckdb) ja Streamlit Cloudin requirements.txt:n yhdeksi
   commitiksi.

Haaran historiaa ei säilytetä (yksi datacommit mainin päällä), joten pusku on --force.
Pusku tehdään vain valitsimella --push.

Käyttö:  .venv\\Scripts\\python.exe scripts\\publish_public.py [--push] [--accept-changes]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "data" / "public_site"
BRANCH = "public-data"
GATE_ACCEPTABLE = 3  # forecaster.release_gate.EXIT_ACCEPTABLE
# Linuxin oletus-torch vetää CUDA-kirjastot (gigatavuja); dashboard tarvitsee vain CPU:n.
TORCH_INDEX = "https://download.pytorch.org/whl/cpu"


def git(*args: str, cwd: Path = ROOT) -> str:
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if res.returncode:
        sys.exit(f"git {' '.join(args)} epäonnistui:\n{res.stderr.strip()}")
    return res.stdout.strip()


def requirements() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    deps = [*project["dependencies"], *project["optional-dependencies"]["ui"]]
    return (
        "# Streamlit Community Cloud (haara public-data). Generoitu: scripts/publish_public.py\n"
        f"--extra-index-url {TORCH_INDEX}\n" + "\n".join(deps) + "\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--push", action="store_true", help="Puske haara GitHubiin (--force)")
    ap.add_argument("--accept-changes", action="store_true",
                    help="Ohita laatuportin esto, kun muutos on tarkistettu aidoksi")  # fmt: skip
    args = ap.parse_args()

    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        sys.exit("Aja main-haarassa: julkaisuhaara rakennetaan mainin päälle.")
    if git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("Työpuussa on committaamattomia muutoksia. Julkaisu käyttää mainin commitia.")

    gate = subprocess.run([sys.executable, "-m", "forecaster.cli", "check-release"],
                          cwd=ROOT, check=False)  # fmt: skip
    if gate.returncode not in (0, GATE_ACCEPTABLE):
        sys.exit("Laatuportti: tila on rikki tai portti ei toiminut. Tätä ei voi ohittaa.")
    if gate.returncode and not args.accept_changes:
        sys.exit("Laatuportti esti julkaisun. Jos muutos on tarkistettu aidoksi: --accept-changes.")

    tmp = ROOT / "data" / "public_export.duckdb"
    subprocess.run(
        [sys.executable, "-m", "forecaster.cli", "export-public", "--out", str(tmp)],
        cwd=ROOT,
        check=True,
    )

    if not SITE.exists():
        git("worktree", "add", "-B", BRANCH, str(SITE), "main")
    else:
        git("checkout", "-B", BRANCH, "main", cwd=SITE)
        git("reset", "--hard", "main", cwd=SITE)
    (SITE / "public").mkdir(exist_ok=True)
    shutil.move(tmp, SITE / "public" / "benchmark.duckdb")
    (SITE / "requirements.txt").write_text(requirements(), encoding="utf-8")
    git("add", "-f", "public/benchmark.duckdb", "requirements.txt", cwd=SITE)
    git("commit", "-m", f"Publish public data ({date.today():%Y-%m-%d})", cwd=SITE)
    print(f"Haara {BRANCH}: {git('log', '-1', '--format=%h %s', cwd=SITE)}")

    if args.push:
        git("push", "--force", "origin", BRANCH, cwd=SITE)
        print(f"Puskettu: origin/{BRANCH}")
    else:
        print(f"Ei puskettu. Puskeminen: git -C data/public_site push --force origin {BRANCH}")


if __name__ == "__main__":
    main()
