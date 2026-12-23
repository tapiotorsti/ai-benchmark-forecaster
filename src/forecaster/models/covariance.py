"""A38: IRT-parametrien klusterirobusti kovarianssi (CR3) mallien vertailuun.

θ:n keskivirhe (irt_engine, HC3, A13) olettaa, että havainnot ovat toisistaan riippumattomia. Saman
mallin tulokset saman osa-alueen testeillä poikkeavat kuitenkin samaan suuntaan, jolloin mallien
erot näyttävät liian varmoilta. Tässä (malli, osa-alue) on yksi rypäs g:

    V = H⁻¹ (Σ_g s_g s_gᵀ) H⁻¹,   s_g = X_gᵀ (I − X_g H⁻¹ X_gᵀ)⁻¹ e_g,

missä X on √w-painotettu Gauss–Newton-suunnittelumatriisi ja e Pearson-jäännökset. H on
häviön täysi Hessian prioreineen, ja I − H_gg:n ominaisarvot rajataan vähintään 0.01:een.
Validointi:
scripts/validate_comparison.py. Laskenta ei muuta θ:ta, sen keskivirhettä eikä ennusteita.

Mallille, jonka kaikki tulokset ovat yhdeltä osa-alueelta, CR3 ei ole luotettava: optimiehto
pakottaa ryppään gradientin θ:n suunnassa (lähes) nollaan, joten oma kohina katoaisi varianssista.
Näiden mallien θ-rivit ovat NaN (pois vertailusta, päätös 2026-11-29). Niiden havainnot käsitellään
muiden parametrien varianssissa erillisinä ryppäinä (HC3).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import polars as pl
import torch

from forecaster.models.irt_engine import FULL_HESSIAN_MAX_PARAMS, IRTResult, _Problem

MIN_EIGENVALUE = 0.01  # sama vipuarvokatto 0.99 kuin HC3:ssa


@dataclass(frozen=True)
class ParamCovariance:
    """theta: N × N mallijärjestyksessä, kiinteiden ankkurien rivit nollia ja yhden osa-alueen
    mallien rivit ja sarakkeet NaN.
    items: M × 3 (Var b, Var a, Cov(a, b)) testijärjestyksessä."""

    theta: np.ndarray
    items: np.ndarray


def cluster_covariance(
    obs: pl.DataFrame, res: IRTResult, domains: dict[str, str], *, power: float = 1.0
) -> ParamCovariance | None:
    """obs: sovituksen havainnot. power: vipuarvokorjauksen (I − H_gg) eksponentti, 1 = CR3 ja
    0.5 = CR2 (θ-SE:n validointi). None, jos tapausta ei tueta: lineaarinen jälkiankkurointi
    (muunnoksen epävarmuus puuttuisi), kiinteät osiot, liian suuri ongelma tai Hessian, joka ei ole
    positiividefiniitti (varoitus; vertailu ei saa estää θ:n tallennusta)."""
    cfg = res.config
    if cfg.anchor_mode != "fixed" or cfg.fixed_items:
        return None
    anchors = {m: v for m, v in cfg.anchors.items() if m in set(res.model_ids)}
    prob = _Problem(obs, anchors, cfg)
    if prob.model_ids != res.model_ids or prob.benchmark_ids != res.benchmark_ids:
        raise ValueError("Havainnot eivät vastaa sovitusta")
    missing = set(res.benchmark_ids) - set(domains)
    if missing:
        raise ValueError(f"Osa-alue puuttuu testeiltä: {sorted(missing)}")
    a = torch.tensor(res.a, dtype=torch.float64)
    a_raw = a + torch.log(-torch.expm1(-a))  # softplus⁻¹
    theta = torch.tensor(res.theta, dtype=torch.float64)
    p = torch.cat([theta[prob.free_idx], torch.tensor(res.b, dtype=torch.float64), a_raw])
    if p.numel() > FULL_HESSIAN_MAX_PARAMS:
        return None

    h = _sym(torch.autograd.functional.hessian(prob.loss, p))
    chol, info = torch.linalg.cholesky_ex(h)
    if int(info) != 0 or not bool(torch.isfinite(chol).all()):
        warnings.warn("Vertailun kovarianssia ei laskettu: Hessian ei ole positiividefiniitti",
                      stacklevel=2)  # fmt: skip
        return None
    h_inv = torch.cholesky_inverse(chol)
    mu = prob.mean(p).detach()
    root_w = torch.sqrt(prob.w / (mu * (1 - mu)))
    x = torch.autograd.functional.jacobian(prob.mean, p, vectorize=True) * root_w[:, None]
    e = (prob.y - mu) * root_w
    meat = torch.zeros_like(h)
    clusters, single = _clusters(prob, domains)
    for rows in clusters:
        xg = x[rows]
        ev, q = torch.linalg.eigh(
            torch.eye(len(rows), dtype=torch.float64) - _sym(xg @ h_inv @ xg.T)
        )
        s = xg.T @ (q @ ((q.T @ e[rows]) / ev.clamp(min=MIN_EIGENVALUE) ** power))
        meat += torch.outer(s, s)
    full = _sym(h_inv @ meat @ h_inv).numpy()

    nf = prob.nf
    free = prob.free_idx.numpy()
    cov = np.zeros((prob.N, prob.N))
    cov[np.ix_(free, free)] = full[:nf, :nf]
    cov[single, :] = np.nan
    cov[:, single] = np.nan
    kb = nf + np.arange(prob.M)
    ka = kb + prob.M
    da = torch.sigmoid(a_raw).numpy()  # d softplus(ã)/dã
    items = np.column_stack([full[kb, kb], full[ka, ka] * da**2, full[kb, ka] * da])
    return ParamCovariance(cov, items)


def clustered_theta_se(hc3: np.ndarray, cov: ParamCovariance) -> np.ndarray:
    """θ-keskivirhe, joka ottaa huomioon saman osa-alueen tulosten yhteisen poikkeaman
    (menetelmäversion 2 ehdokas; hylättiin ennusteisiin 2026-12-23, ei käytössä tuotannossa).
    Varovainen: simuloitu 80 %:n välin kattavuus 0.84–0.87, kun riippuvuus vastaa dataa.

    hc3: sovituksen θ-SE (`IRTResult.theta_se`) samassa mallijärjestyksessä. Useamman osa-alueen
    malleille CR3. Yhden osa-alueen malleille CR3:a ei voi laskea, joten HC3 kerrotaan muiden
    mallien mediaanisuhteella CR3/HC3. Kiinteiden ankkurien SE on 0."""
    cr3 = np.sqrt(np.diag(cov.theta))  # NaN = yhden osa-alueen malli
    known = np.isfinite(cr3)
    ok = known & (hc3 > 0)
    if not ok.any():
        raise ValueError("Yhdelläkään mallilla ei ole tuloksia kahdelta osa-alueelta")
    return np.where(known, cr3, hc3 * float(np.median(cr3[ok] / hc3[ok])))


def _sym(m: torch.Tensor) -> torch.Tensor:
    return 0.5 * (m + m.T)


def _clusters(prob: _Problem, domains: dict[str, str]) -> tuple[list[list[int]], list[int]]:
    """(ryppäät havaintoriveinä, yhden osa-alueen vapaat mallit). Ankkurin θ on kiinteä, joten
    sen yksi osa-alue ei ole ongelma."""
    groups: dict[tuple[int, str], list[int]] = {}
    for k, (i, j) in enumerate(zip(prob.i.tolist(), prob.j.tolist(), strict=True)):
        groups.setdefault((i, domains[prob.benchmark_ids[j]]), []).append(k)
    n_domains: dict[int, int] = {}
    for i, _ in groups:
        n_domains[i] = n_domains.get(i, 0) + 1
    anchored = prob.anchor_mask.tolist()
    single = sorted(i for i, n in n_domains.items() if n == 1 and not anchored[i])
    out: list[list[int]] = []
    for (i, _), rows in groups.items():
        out.extend([[k] for k in rows] if i in single else [rows])
    return out, single
