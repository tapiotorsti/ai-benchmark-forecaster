"""Arena-koe (A54): ovatko testeistä laskettu θ ja ihmisten äänet samaa mieltä?

Säännöt ovat TOTEUTUSSUUNNITELMA.md:n rivillä A54, ja ne kirjattiin ennen kuin Arenan pisteitä
verrattiin θ:aan. Tulos ei vaikuta θ:aan eikä ennusteisiin.

    python scripts/arena_comparison.py --simulate   keksityllä datalla: osuuko väli ja päätös
    python scripts/arena_comparison.py --names      nimien kohdistus ja mallien tiedot lukkoon
                                                    (ei lue pisteitä)
    python scripts/arena_comparison.py --run        koe; ajetaan kerran, tallennettu tulos jää
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data/raw/arena/2026-12-28"
SNAPSHOT = FOLDER / "text_style_control.parquet"
NAMES = FOLDER / "names.csv"
INPUTS = FOLDER / "models.csv"
RESULT = FOLDER / "comparison.json"
SNAPSHOT_SHA = "bf736a89dd4354f2b783595e4f6fce0e69f6acd2cf14a4441a80352d3cc3666b"
NAMES_SHA = "6247b4a38bcc80945471fb2fcc9818c326a7acfbea893e2fd5498ec25f6d8619"
INPUTS_SHA = "e44f100f7062d45ac751cdce22b78a63bba4bd5eb473c97ca1c8c028ff1075c6"
RUN_ID = "irt_overall_20261229T181013523082_10254d05"  # viimeisin ajo sääntöjä kirjattaessa
MIN_VOTES = 1000
MAX_SE = 1.0
START = date(2023, 1, 1)
LIMIT = 0.3  # osittaiskorrelaation raja päätökselle
N_BOOT = 4000
SEED = 20270101
# Saman mallin ajotapa. Muita lisäsanoja (esim. preview, mini, päivämäärä) ei poisteta, vaan ne
# tarkoittavat eri mallia, ellei kohdistus ole aliaksissa tai luettelossa BY_HAND.
MODE = re.compile(
    r"[-_ ]*\(?\b(no[- ]?thinking|thinking|reasoning|minimal|low|medium|high|xhigh|max)"
    r"([- ]?\d+k)?\)?$"
)

# Saman yhtiön eri nimet Epochin aineistossa: bootstrap ei saa pitää niitä riippumattomina.
SAME_COMPANY = {"Google": "Google DeepMind", "Microsoft Research": "Microsoft"}
# Epochin aineistossa valmistaja puuttuu
COMPANY_OF = {"c4ai-command-r-08-2024": "Cohere", "chatglm2-6b": "Z.ai (Zhipu AI)"}

# Käsin kohdistetut: sama malli, eri merkintätapa (päiväys, koko tai tarkkuus nimessä).
BY_HAND = {
    "Amazon Nova Lite 1.0": "amazon-nova-lite",
    "Amazon Nova Pro 1.0": "amazon-nova-pro",
    "Beam 1.0 501B A23B": "beam-1-0",
    "Command A (03-2025)": "cohere-command-a",
    "Command R (08-2024)": "c4ai-command-r-08-2024",
    "DeepSeek-V4-Pro (High, 20260813)": "deepseek-v4-pro-0813",
    "Falcon 180B Chat": "falcon-180b",
    "GPT-4 Turbo Preview (1106)": "gpt-4-turbo-nov-2023",
    "Gemini 2.5 Flash-Lite Preview (Thinking, 06-17)": "gemini-2-5-flash-lite-jun-2025",
    "Gemini 3.1 Flash-Lite Preview": "gemini-3-1-flash-lite",
    "Gemini Pro": "gemini-1-0-pro",
    "Gemma 2B IT": "gemma-2b",
    "Gemma 4 31B": "gemma-4-31b-it",
    "Gemma 7B IT": "gemma-7b",
    "Kimi K2 Preview (0711)": "kimi-k2-jul-2025",
    "Kimi K2 Preview (0905)": "kimi-k2-sep-2025",
    "Llama 3 70B Instruct": "llama-3-70b",
    "Llama 3 8B Instruct": "llama-3-8b",
    "Llama 3.1 405B Instruct (BF16)": "llama-3-1-405b",
    "Llama 3.1 Tulu 3 70B": "tulu-3-tulu-3-70b",
    "Mistral Large 2 (2407)": "mistral-large-2-jul-2024",
    "Mistral Medium 3 (2505)": "mistral-medium-3",
    "Mistral Medium 3.1 (2508)": "mistral-medium-3-1",
    "Mistral Small 24B Instruct (2501)": "mistral-small-3",
    "Mistral Small 3.1 24B Instruct (2503)": "mistral-small-3-1",
    "NVIDIA-Nemotron-3-Ultra-550B-A55B (NVFP4)": "nemotron-3-ultra",
    "Phi-3 Medium 4K Instruct": "phi-3-medium-14b",
    "Qwen-Plus (0125)": "qwen-plus-jan-2025",
    "o1 (2024-12-17)": "o1",
    "o3 (2025-04-16)": "o3",
    "o4-mini (2025-04-16)": "o4-mini",
    # Ei samaa mallia: GPT-5 Chat on eri malli kuin GPT-5, ja command-r:n aliaksissa on R+
    "Command R": None,
    "Command R+": None,
    "GPT-5 Chat": None,
}


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("+", "plus"))


def match(name: str, known: dict[str, str]) -> str | None:
    """Mallin tunniste täsmällisestä nimestä. Jos sitä ei ole, ajotapa poistetaan lopusta."""
    if name in BY_HAND:
        return BY_HAND[name]
    text = name.lower().strip()
    while text:
        if found := known.get(key(text)):
            return found
        shorter = MODE.sub("", text).strip()
        if shorter == text:
            return None
        text = shorter
    return None


def partial_spearman(a, b, control) -> float:
    """Järjestyskorrelaatio, josta kontrollin (julkaisupäivän) vaikutus on poistettu."""
    ra, rb, rc = (rankdata(x) - (len(x) + 1) / 2 for x in (a, b, control))
    left = [r - rc * (r @ rc) / (rc @ rc) for r in (ra, rb)]
    return float(left[0] @ left[1] / np.sqrt((left[0] @ left[0]) * (left[1] @ left[1])))


def interval(a, b, control, groups, n_boot: int, seed: int) -> tuple[float, float]:
    """95 %:n väli: bootstrap poimii valmistajia, koska saman valmistajan mallit muistuttavat
    toisiaan."""
    a, b, control, groups = map(np.asarray, (a, b, control, groups))
    members = [np.flatnonzero(groups == g) for g in np.unique(groups)]
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        rows = np.concatenate([members[i] for i in rng.integers(len(members), size=len(members))])
        if len(np.unique(control[rows])) > 2:
            out.append(partial_spearman(a[rows], b[rows], control[rows]))
    return tuple(float(x) for x in np.nanpercentile(out, [2.5, 97.5]))


def company(provider: str) -> str:
    first = provider.split(",")[0].strip()
    return SAME_COMPANY.get(first, first)


def verdict(low: float, high: float) -> str:
    return "supports" if low > LIMIT else "does_not_support" if high < LIMIT else "unclear"


def pair_agreement(theta, rating, half_width, released, max_days: int = 183) -> tuple[int, int]:
    """(samassa järjestyksessä, pareja): parit, jotka julkaistiin eri päivinä enintään puolen
    vuoden välein ja joiden Arena-välit eivät osu päällekkäin."""
    same = pairs = 0
    for i in range(len(theta)):
        for j in range(i):
            gap = rating[i] - rating[j]
            if (
                1 <= abs((released[i] - released[j]).days) <= max_days
                and abs(gap) > half_width[i] + half_width[j]
            ):
                pairs += 1
                same += gap * (theta[i] - theta[j]) > 0
    return int(same), pairs


SIZES = [42, 34, 27, 25, 19, 14, 11, 7, 7, 7, 4, 4, 3, 3, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1]


def world(rng, share: float, company_part: float, groups: np.ndarray):
    """Keksitty aineisto. share = θ:n ja Arenan yhteinen osa, company_part = valmistajan osuus
    vaihtelusta. Kukin valmistaja julkaisee omalla, rajatulla jaksollaan, ja kehitys kiihtyy."""
    m, k = len(groups), groups.max() + 1
    first = rng.uniform(0, 2.5, k)
    day = first[groups] + rng.uniform(0, 1, m) * (4 - first[groups])

    def noise():
        own = np.sqrt(company_part) * rng.normal(size=k)[groups]
        return own + np.sqrt(1 - company_part) * rng.normal(size=m)

    common = noise()
    a, b = (np.sqrt(share) * common + np.sqrt(1 - share) * noise() for _ in range(2))
    return 0.35 * day**2 + a, 0.35 * day**2 + b, day


def _repeat(job: tuple[float, float, int, int]) -> dict:
    share, company_part, n_rep, n_boot = job
    rng = np.random.default_rng([SEED, int(share * 100), int(company_part * 100)])
    groups = np.repeat(np.arange(len(SIZES)), SIZES)
    truth = partial_spearman(*world(rng, share, company_part, np.repeat(np.arange(8000), 5)))
    hits, votes = 0, {"supports": 0, "unclear": 0, "does_not_support": 0}
    for _ in range(n_rep):
        a, b, day = world(rng, share, company_part, groups)
        lo, hi = interval(a, b, day, groups, n_boot, int(rng.integers(2**31)))
        hits += lo <= truth <= hi
        votes[verdict(lo, hi)] += 1
    shares = {k: round(v / n_rep, 3) for k, v in votes.items()}
    return {
        "company_part": company_part,
        "true": round(truth, 2),
        "coverage": hits / n_rep,
    } | shares


def simulate(n_rep: int = 600, n_boot: int = 200) -> None:
    jobs = [(s, c, n_rep, n_boot) for c in (0.2, 0.5) for s in (0.1, 0.3, 0.5, 0.65)]
    print(f"{sum(SIZES)} mallia, {len(SIZES)} valmistajaa, {n_rep} toistoa")
    with ProcessPoolExecutor(max_workers=6) as pool:
        for row in pool.map(_repeat, jobs):
            print(row)


def our_models() -> tuple[pl.DataFrame, dict[str, str]]:
    from forecaster.config import get_paths
    from forecaster.db.repository import Repository

    with Repository.connect(get_paths().db_path, read_only=True) as repo:
        scores = repo.get_models_overview(RUN_ID, "overall")
        pairs = repo.get_model_aliases()
    for r in scores.iter_rows(named=True):
        pairs += [(r["model_id"], r["model_id"]), (r["display_name"], r["model_id"])]
    found: dict[str, set[str]] = {}
    for name, model in pairs:
        found.setdefault(key(name), set()).add(model)
    # Kahteen malliin viittaava nimi jätetään pois eikä arvata
    known = {k: next(iter(v)) for k, v in found.items() if len(v) == 1}
    return scores, known


def one_row_per_model(arena: pl.DataFrame) -> pl.DataFrame:
    """Saman mallin ajotavoista se, jolla on eniten ääniä (ei parasta pistettä)."""
    return arena.sort(["vote_count", "model_name"], descending=[True, False]).unique(
        "model_id", keep="first", maintain_order=True
    )


def compare(d: pl.DataFrame) -> dict:
    """d: model_id, provider, release_date, theta, rating, rating_lower, rating_upper."""
    theta, rating = d["theta"].to_numpy(), d["rating"].to_numpy()
    day = d["release_date"].to_physical().to_numpy().astype(float)
    maker = d["provider"].to_numpy()
    low, high = interval(theta, rating, day, maker, N_BOOT, SEED)
    half = ((d["rating_upper"] - d["rating_lower"]) / 2).to_numpy()
    released = d["release_date"].to_list()
    same, pairs = pair_agreement(theta, rating, half, released)
    newer, _ = pair_agreement(day, rating, half, released)
    # Arenan pisteiden pienimmän neliösumman suora θ:aan
    slope, level = np.polyfit(theta, rating, 1)
    left = rating - (level + slope * theta)
    z = left / left.std(ddof=2)
    far = [
        {"model_id": m, "z": round(float(v), 2)}
        for v, m in sorted(zip(z, d["model_id"], strict=True))
        if abs(v) > 2
    ]
    return {
        "n_models": d.height,
        "n_providers": len(np.unique(maker)),
        "partial_spearman": partial_spearman(theta, rating, day),
        "interval": [low, high],
        "verdict": verdict(low, high),
        "spearman": float(np.corrcoef(rankdata(theta), rankdata(rating))[0, 1]),
        "pairs": pairs,
        "pairs_same_order": same,
        "pairs_newer_is_better": newer,
        "far_from_line": far,
    }


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock_names() -> None:
    """Nimet ja mallien tiedot tiedostoihin ennen kuin yhtään pistettä on luettu."""
    scores, known = our_models()
    rows = pl.read_parquet(SNAPSHOT, columns=["model_name", "category", "vote_count"])
    rows = rows.filter(pl.col("category") == "overall").sort("model_name")
    ids = [match(n, known) for n in rows["model_name"]]
    names = rows.select("model_name", model_id=pl.Series(ids, dtype=pl.String))
    names = names.drop_nulls("model_id")
    enough = rows.filter(pl.col("vote_count") >= MIN_VOTES)["model_name"]
    used = names.filter(pl.col("model_name").is_in(enough.to_list()))["model_id"].unique()
    ours = scores.filter(
        (pl.col("theta_se") <= MAX_SE)
        & (pl.col("release_date") >= START)
        & pl.col("model_id").is_in(used.to_list())
    ).select(
        "model_id",
        pl.col("model_id")
        .replace_strict(COMPANY_OF, default=pl.col("provider"))
        .map_elements(company, return_dtype=pl.String)
        .alias("provider"),
        "release_date",
        "theta",
        "theta_se",
    )
    names.write_csv(NAMES)
    ours.sort("model_id").write_csv(INPUTS)
    print(f"{ours.height} mallia, {ours['provider'].n_unique()} valmistajaa")
    print(f'NAMES_SHA = "{sha(NAMES)}"\nINPUTS_SHA = "{sha(INPUTS)}"')


def run() -> None:
    if RESULT.exists():
        raise SystemExit("Koe on jo ajettu. Tulosta ei lasketa uudelleen (A54).")
    for path, expected in ((SNAPSHOT, SNAPSHOT_SHA), (NAMES, NAMES_SHA), (INPUTS, INPUTS_SHA)):
        if sha(path) != expected:
            raise SystemExit(f"{path.name} ei ole se tiedosto, johon säännöt viittaavat.")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    script = Path(__file__).relative_to(ROOT).as_posix()
    if git("status", "--porcelain", "--", script, "TOTEUTUSSUUNNITELMA.md"):
        raise SystemExit("Commitoi säännöt ja skripti ennen koetta.")
    arena = pl.read_parquet(SNAPSHOT).filter(
        (pl.col("category") == "overall") & (pl.col("vote_count") >= MIN_VOTES)
    )
    joined = arena.join(pl.read_csv(NAMES), on="model_name")
    d = one_row_per_model(joined).join(pl.read_csv(INPUTS, try_parse_dates=True), on="model_id")
    d = d.sort("model_id")
    recent = compare(d.filter(pl.col("release_date") >= date(2025, 1, 1)))
    del recent["verdict"]  # päätös tehdään vain koko aineistosta
    out = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "rules_commit": git("rev-parse", "HEAD"),
        "irt_run": RUN_ID,
        "arena_sha256": SNAPSHOT_SHA,
        "names_sha256": NAMES_SHA,
        "models_sha256": INPUTS_SHA,
        "main": compare(d),
        "released_since_2025": recent,
        "models": d.select("model_id", "model_name", "theta", "rating", "vote_count").to_dicts(),
    }
    RESULT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "models"}, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    for name in ("simulate", "names", "run"):
        g.add_argument(f"--{name}", action="store_true")
    args = p.parse_args()
    if args.simulate:
        return simulate()
    return lock_names() if args.names else run()


if __name__ == "__main__":
    main()
