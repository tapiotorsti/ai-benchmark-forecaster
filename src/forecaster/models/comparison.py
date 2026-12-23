"""A38: mallien tasoerot todennäköisyyksinä.

Kahden mallin ero lasketaan θ-kovarianssista, ei pelkistä keskivirheistä: samat testit ja
testiparametrit vaikuttavat molempiin θ:ihin, joten virheet korreloivat. P(θ_i > θ_j) =
Φ((θ̂_i − θ̂_j) / √(V_ii + V_jj − 2V_ij)) on normaaliapproksimaatio litteällä priorilla.

Se kuvaa tulosten rajallisuudesta johtuvaa epävarmuutta yhdellä kyvykkyysasteikolla. Se ei kata
sitä, että malli sopii dataan huonosti (yksiulotteisuus, kontaminaatio, testien valikoituminen),
eikä korjaa kärjen valikoitumista (voittajan kirous, A31).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import ndtr


def cautious_theta_se(
    model_ids: list[str], hc3: np.ndarray, cov: tuple[list[str], np.ndarray] | None
) -> np.ndarray | None:
    """Varovainen θ-keskivirhe näytettäväksi (ei käytössä ennusteissa, ks. menetelmäversio 2).

    Ottaa huomioon, että mallin tulokset saman osa-alueen testeillä poikkeavat yhdessä.
    hc3: ajon `theta_se` järjestyksessä model_ids. cov: tallennettu CR3-kovarianssi
    (`Repository.get_theta_covariance`), NaN yhden osa-alueen malleilla. Niille CR3:a ei voi
    laskea, joten HC3 kerrotaan muiden mallien mediaanisuhteella CR3/HC3. None, jos
    kovarianssi puuttuu tai ei vastaa ajoa. Simuloitu 80 %:n välin kattavuus on 0.84–0.87, kun
    riippuvuus vastaa dataa, HC3:n 0.74–0.75 (scripts/validate_theta_se.py)."""
    if cov is None or set(cov[0]) != set(model_ids):
        return None
    var = dict(zip(cov[0], np.diag(cov[1]), strict=True))
    cr3 = np.sqrt([var[m] for m in model_ids])
    known = np.isfinite(cr3)
    ok = known & (hc3 > 0)
    if not ok.any():
        return None
    return np.where(known, cr3, hc3 * float(np.median(cr3[ok] / hc3[ok])))


def difference_se(cov: np.ndarray) -> np.ndarray:
    """Parittaisten erotusten keskivirheet (N × N)."""
    v = np.diag(cov)
    return np.sqrt(np.clip(v[:, None] + v[None, :] - 2 * cov, 0.0, None))


def pairwise_prob(theta: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """P(θ_i > θ_j), N × N. Diagonaali 0.5; kahden kiinteän ankkurin järjestys on varma."""
    d = theta[:, None] - theta[None, :]
    se = difference_se(cov)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(se > 0, d / se, np.sign(d) * np.inf)
    return ndtr(np.where(d == 0, 0.0, z))


def rank_intervals(
    theta: np.ndarray, cov: np.ndarray, level: float, n_draws: int = 20_000, seed: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    """Sijojen alaraja ja yläraja (1 = paras). Väli on [1 − level, level] eli kummastakin
    päästä leikataan 1 − level, samalla tavalla kuin parittaisessa erottelussa."""
    rng = np.random.default_rng([seed, 8])
    draws = rng.multivariate_normal(theta, cov, size=n_draws, method="eigh")
    ranks = (-draws).argsort(axis=1).argsort(axis=1) + 1
    lo, hi = np.quantile(
        ranks, [1 - level, level], axis=0, method="inverted_cdf"
    )  # kokonaislukusijat
    return lo.astype(int), hi.astype(int)


def tiers(theta: np.ndarray, prob: np.ndarray, level: float) -> np.ndarray:
    """Ryhmät 1, 2, … θ-järjestyksessä. Ryhmä alkaa sen parhaasta mallista, ja siihen kuuluvat
    peräkkäiset mallit ensimmäiseen kärjestä erottuvaan asti (P ≥ level). Erottamattomuus ei
    ole transitiivinen, joten raja on osin sopimus: eri ryhmien reunamallit voivat olla
    erottamattomia."""
    order = np.argsort(-theta, kind="stable")
    out = np.zeros(len(theta), dtype=int)
    tier, head = 0, -1
    for i in order:
        if head < 0 or prob[head, i] >= level:
            tier, head = tier + 1, i
        out[i] = tier
    return out


@dataclass(frozen=True)
class Comparison:
    """Vertailu θ-järjestyksessä (paras ensin)."""

    model_ids: list[str]
    theta: np.ndarray
    prob: np.ndarray
    rank_lo: np.ndarray
    rank_hi: np.ndarray
    tier: np.ndarray
    level: float


def compare_models(
    model_ids: list[str],
    theta: np.ndarray,
    cov: np.ndarray,
    level: float = 0.95,
    max_se: float | None = None,
    seed: int = 0,
) -> Comparison:
    """max_se: heikosti määrätyt mallit (A18) jätetään pois, jotta ne eivät levitä muiden
    sijavälejä. Raja koskee CR3-keskivirhettä, ei ennusteiden HC3:a. Mallit, joiden varianssi
    on NaN (tulokset yhdeltä osa-alueelta, ks. covariance.py), jätetään aina pois."""
    if not 0.5 < level < 1:
        raise ValueError("level on oltava välillä (0.5, 1)")
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    keep = np.flatnonzero(np.isfinite(se) & (se <= (np.inf if max_se is None else max_se)))
    if not len(keep):
        raise ValueError("Ei vertailtavia malleja")
    # Tasapelissä tunnisteen mukaan, jotta tulos ei riipu rivien järjestyksestä
    keep = np.array(sorted(keep, key=lambda k: (-theta[k], model_ids[k])))
    th, c = np.asarray(theta, dtype=float)[keep], cov[np.ix_(keep, keep)]
    prob = pairwise_prob(th, c)
    lo, hi = rank_intervals(th, c, level, seed=seed)
    return Comparison([model_ids[k] for k in keep], th, prob, lo, hi, tiers(th, prob, level), level)
