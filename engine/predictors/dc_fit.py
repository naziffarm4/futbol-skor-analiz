"""Saf Python L2-düzenlileştirmeli Ortak Dixon-Coles (1997) Maksimum Olabilirlik (MLE) çözücüsü."""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from operator import mul

from engine.models.schemas import Match, MatchStatus
from engine.predictors.poisson import MAX_EXPECTED_GOALS, MIN_EXPECTED_GOALS
from engine.predictors.ratings import DEFAULT_TIME_DECAY_XI

logger = logging.getLogger(__name__)

DEFAULT_DC_REG_LAMBDA: float = 1.5
DEFAULT_DC_CARRY_WEIGHT: float = 0.65
MIN_DC_RHO: float = -0.35
MAX_DC_RHO: float = 0.25

_DEFAULT_MU0_PRIOR: float = math.log(1.22)
_DEFAULT_GAMMA_PRIOR: float = 0.24
_DEFAULT_RHO_PRIOR: float = -0.08
_TAU_BARRIER_EPS: float = 1e-4
_ETA_EXP_CAP: float = 15.0

_CompiledSample = tuple[int, int, int, int, float]


@dataclass(slots=True)
class DcMatchSample:
    """Tek bir tamamlanmış maçın Dixon-Coles MLE eğitim örneği."""

    home_id: int | str
    away_id: int | str
    home_goals: int
    away_goals: int
    weight: float = 1.0


@dataclass(slots=True)
class DixonColesParams:
    """Ortak Dixon-Coles MLE tarafından tahmin edilen rakip-düzeltmeli lig ve takım parametreleri."""

    mu0: float
    gamma: float
    rho: float
    attack: dict[int | str, float]
    defense: dict[int | str, float]
    team_ids: tuple[int | str, ...]
    default_attack: float = 0.0
    default_defense: float = 0.0
    iterations: int = 0
    converged: bool = True
    log_likelihood: float = 0.0
    clamped_xg_count: int = 0

    def fitted_expected_goals(
        self,
        home_id: int | str,
        away_id: int | str,
        *,
        home_attack_mult: float = 1.0,
        away_defense_mult: float = 1.0,
        away_attack_mult: float = 1.0,
        home_defense_mult: float = 1.0,
        round_digits: int | None = 4,
    ) -> tuple[float, float]:
        """Rakip-düzeltmeli DC-MLE parametrelerinden ve sakatlık çarpanlarından (lambda, mu) üretir."""
        alpha_h = self.attack.get(home_id, self.default_attack)
        beta_h = self.defense.get(home_id, self.default_defense)
        alpha_a = self.attack.get(away_id, self.default_attack)
        beta_a = self.defense.get(away_id, self.default_defense)

        raw_lam = (
            math.exp(max(-4.0, min(3.0, self.mu0 + alpha_h - beta_a + self.gamma)))
            * home_attack_mult
            * away_defense_mult
        )
        raw_mu = (
            math.exp(max(-4.0, min(3.0, self.mu0 + alpha_a - beta_h)))
            * away_attack_mult
            * home_defense_mult
        )

        if (
            raw_lam < MIN_EXPECTED_GOALS
            or raw_lam > MAX_EXPECTED_GOALS
            or raw_mu < MIN_EXPECTED_GOALS
            or raw_mu > MAX_EXPECTED_GOALS
        ):
            self.clamped_xg_count += 1
            logger.debug(
                "DC beklenen gol sınıra kırpıldı (%s vs %s): raw_lam=%.4f, raw_mu=%.4f",
                home_id,
                away_id,
                raw_lam,
                raw_mu,
            )

        lam = min(MAX_EXPECTED_GOALS, max(MIN_EXPECTED_GOALS, raw_lam))
        mu = min(MAX_EXPECTED_GOALS, max(MIN_EXPECTED_GOALS, raw_mu))
        if round_digits is not None:
            return round(lam, round_digits), round(mu, round_digits)
        return lam, mu


def _to_utc_ts(val: datetime | date) -> float:
    if isinstance(val, datetime):
        dt = val if val.tzinfo is not None else val.replace(tzinfo=UTC)
        return dt.timestamp()
    return datetime(val.year, val.month, val.day, 0, 0, tzinfo=UTC).timestamp()


def build_dc_samples_from_matches(
    matches: Sequence[Match],
    *,
    reference_date: datetime | date | None = None,
    time_decay_xi: float = DEFAULT_TIME_DECAY_XI,
) -> list[DcMatchSample]:
    """Tamamlanmış Match nesnelerini üstel zaman sönümlemeli DcMatchSample listesine dönüştürür."""
    finished = [
        m
        for m in matches
        if m.status == MatchStatus.FINISHED
        and m.home_score is not None
        and m.away_score is not None
    ]
    if not finished:
        return []

    ref_ts = (
        _to_utc_ts(reference_date)
        if reference_date is not None
        else max(_to_utc_ts(m.match_date) for m in finished)
    )
    samples: list[DcMatchSample] = []
    for m in finished:
        if time_decay_xi > 0.0:
            days_ago = max(0.0, (ref_ts - _to_utc_ts(m.match_date)) / 86400.0)
            weight = math.exp(-time_decay_xi * days_ago)
        else:
            weight = 1.0
        samples.append(
            DcMatchSample(
                home_id=m.home_team_id,
                away_id=m.away_team_id,
                home_goals=int(m.home_score or 0),
                away_goals=int(m.away_score or 0),
                weight=weight,
            )
        )
    return samples


def _sigmoid(z: float) -> float:
    if z >= 0.0:
        ez = math.exp(-z) if z < 500.0 else 0.0
        return 1.0 / (1.0 + ez)
    ez = math.exp(z) if z > -500.0 else 0.0
    return ez / (1.0 + ez)


def _rho_from_z(z: float) -> tuple[float, float]:
    s = _sigmoid(z)
    span = MAX_DC_RHO - MIN_DC_RHO
    return MIN_DC_RHO + span * s, span * s * (1.0 - s)


def _z_from_rho(rho: float) -> float:
    clamped = min(MAX_DC_RHO - 1e-5, max(MIN_DC_RHO + 1e-5, rho))
    p = (clamped - MIN_DC_RHO) / (MAX_DC_RHO - MIN_DC_RHO)
    return math.log(p / (1.0 - p))


def _safe_exp_with_deriv(eta: float) -> tuple[float, float]:
    if eta <= _ETA_EXP_CAP:
        val = math.exp(eta) if eta > -500.0 else 0.0
        return val, val
    cap_val = math.exp(_ETA_EXP_CAP)
    return cap_val * (1.0 + (eta - _ETA_EXP_CAP)), cap_val


def _smooth_log_tau(tau: float) -> tuple[float, float]:
    if tau >= _TAU_BARRIER_EPS:
        return math.log(tau), 1.0 / tau
    delta = (tau - _TAU_BARRIER_EPS) / _TAU_BARRIER_EPS
    log_val = math.log(_TAU_BARRIER_EPS) + delta - 0.5 * delta * delta
    inv_val = (1.0 - delta) / _TAU_BARRIER_EPS
    return log_val, inv_val


def _build_priors(
    team_ids: Sequence[int | str],
    prev_params: DixonColesParams | None,
    carry_weight: float,
) -> tuple[list[float], list[float], float, float, float, float, float]:
    n = len(team_ids)
    if prev_params is not None and prev_params.attack:
        prev_teams = (
            list(prev_params.team_ids)
            if prev_params.team_ids
            else list(prev_params.attack.keys())
        )
        ranked_prev = sorted(
            prev_teams,
            key=lambda t: prev_params.attack.get(t, 0.0) + prev_params.defense.get(t, 0.0),
        )
        k = max(1, len(ranked_prev) // 4)
        bottom_teams = ranked_prev[:k]
        promo_alpha = sum(prev_params.attack.get(t, 0.0) for t in bottom_teams) / k
        promo_beta = sum(prev_params.defense.get(t, 0.0) for t in bottom_teams) / k

        raw_alpha: list[float] = []
        beta_prior: list[float] = []
        for tid in team_ids:
            if tid in prev_params.attack:
                raw_alpha.append(carry_weight * prev_params.attack[tid])
                beta_prior.append(carry_weight * prev_params.defense.get(tid, 0.0))
            else:
                raw_alpha.append(carry_weight * promo_alpha)
                beta_prior.append(carry_weight * promo_beta)

        mean_a0 = sum(raw_alpha) / n if n > 0 else 0.0
        alpha_prior = [a - mean_a0 for a in raw_alpha]
        default_att = carry_weight * promo_alpha - mean_a0
        default_def = carry_weight * promo_beta
        mu0_prior = prev_params.mu0
        gamma_prior = prev_params.gamma
        rho_prior = min(MAX_DC_RHO, max(MIN_DC_RHO, prev_params.rho))
        return (
            alpha_prior,
            beta_prior,
            mu0_prior,
            gamma_prior,
            rho_prior,
            default_att,
            default_def,
        )

    return (
        [0.0] * n,
        [0.0] * n,
        _DEFAULT_MU0_PRIOR,
        _DEFAULT_GAMMA_PRIOR,
        _DEFAULT_RHO_PRIOR,
        0.0,
        0.0,
    )


def _compile_samples(
    matches: Sequence[DcMatchSample],
    team_index: dict[int | str, int],
) -> tuple[list[_CompiledSample], float]:
    compiled: list[_CompiledSample] = []
    total_const_lg = 0.0
    for m in matches:
        if m.weight <= 0.0 or m.home_id == m.away_id:
            continue
        i = team_index.get(m.home_id)
        j = team_index.get(m.away_id)
        if i is None or j is None:
            continue
        x = max(0, int(m.home_goals))
        y = max(0, int(m.away_goals))
        w = float(m.weight)
        total_const_lg += w * (math.lgamma(x + 1) + math.lgamma(y + 1))
        compiled.append((i, j, x, y, w))
    return compiled, total_const_lg


def _eval_compiled(
    theta: Sequence[float],
    compiled: Sequence[_CompiledSample],
    total_const_lg: float,
    n_teams: int,
    *,
    reg_lambda: float,
    alpha_prior: Sequence[float],
    beta_prior: Sequence[float],
    mu0_prior: float,
    gamma_prior: float,
    rho_prior: float,
    z_rho_prior: float,
    fix_rho: float | None,
) -> tuple[float, list[float], float]:
    _exp = math.exp
    _log = math.log
    cap = _ETA_EXP_CAP
    tau_eps = _TAU_BARRIER_EPS

    mu0 = float(theta[0])
    gamma = float(theta[1])
    if fix_rho is None:
        rho_z = float(theta[2])
        rho, drho_dz = _rho_from_z(rho_z)
        u_offset = 3
    else:
        rho_z = 0.0
        rho = float(fix_rho)
        drho_dz = 0.0
        u_offset = 2

    beta_offset = u_offset + (n_teams - 1)
    u = [float(theta[u_offset + k]) for k in range(n_teams - 1)]
    alpha = [*u, -sum(u)]
    beta = [float(theta[beta_offset + i]) for i in range(n_teams)]

    total_ll = -total_const_lg
    dll_dmu0 = 0.0
    dll_dgamma = 0.0
    dll_drho = 0.0
    dll_dalpha = [0.0] * n_teams
    dll_dbeta = [0.0] * n_teams

    for i, j, x, y, w in compiled:
        eta_lam = mu0 + alpha[i] - beta[j] + gamma
        eta_mu = mu0 + alpha[j] - beta[i]

        if eta_lam <= cap:
            lam = dlam = _exp(eta_lam) if eta_lam > -500.0 else 0.0
        else:
            lam, dlam = _safe_exp_with_deriv(eta_lam)

        if eta_mu <= cap:
            mu = dmu = _exp(eta_mu) if eta_mu > -500.0 else 0.0
        else:
            mu, dmu = _safe_exp_with_deriv(eta_mu)

        match_ll = -lam + x * eta_lam - mu + y * eta_mu
        g_lam = w * (x - dlam)
        g_mu = w * (y - dmu)

        if x <= 1 and y <= 1:
            if x == 0 and y == 0:
                tau = 1.0 - lam * mu * rho
                dtau_lam = -dlam * mu * rho
                dtau_mu = -lam * dmu * rho
                dtau_rho = -lam * mu
            elif x == 0 and y == 1:
                tau = 1.0 + lam * rho
                dtau_lam = dlam * rho
                dtau_mu = 0.0
                dtau_rho = lam
            elif x == 1 and y == 0:
                tau = 1.0 + mu * rho
                dtau_lam = 0.0
                dtau_mu = dmu * rho
                dtau_rho = mu
            else:
                tau = 1.0 - rho
                dtau_lam = 0.0
                dtau_mu = 0.0
                dtau_rho = -1.0

            if tau >= tau_eps:
                match_ll += _log(tau)
                scale = w / tau
            else:
                log_tau, inv_tau = _smooth_log_tau(tau)
                match_ll += log_tau
                scale = w * inv_tau

            g_lam += scale * dtau_lam
            g_mu += scale * dtau_mu
            dll_drho += scale * dtau_rho

        total_ll += w * match_ll
        dll_dmu0 += g_lam + g_mu
        dll_dgamma += g_lam
        dll_dalpha[i] += g_lam
        dll_dalpha[j] += g_mu
        dll_dbeta[j] -= g_lam
        dll_dbeta[i] -= g_mu

    reg_global = 0.25 * reg_lambda
    pen_ab = sum(
        (alpha[i] - alpha_prior[i]) ** 2 + (beta[i] - beta_prior[i]) ** 2 for i in range(n_teams)
    )
    pen_global = (mu0 - mu0_prior) ** 2 + (gamma - gamma_prior) ** 2
    z_reg = 1e-3
    pen_rho = (
        0.5 * 2.0 * ((rho - rho_prior) ** 2) + 0.5 * z_reg * ((rho_z - z_rho_prior) ** 2)
        if fix_rho is None
        else 0.0
    )
    objective = (
        -total_ll
        + 0.5 * reg_lambda * pen_ab
        + 0.5 * reg_global * pen_global
        + pen_rho
    )

    g_mu0 = -dll_dmu0 + reg_global * (mu0 - mu0_prior)
    g_gamma = -dll_dgamma + reg_global * (gamma - gamma_prior)
    g_alpha = [
        -dll_dalpha[i] + reg_lambda * (alpha[i] - alpha_prior[i]) for i in range(n_teams)
    ]
    g_beta = [
        -dll_dbeta[i] + reg_lambda * (beta[i] - beta_prior[i]) for i in range(n_teams)
    ]
    g_last_alpha = g_alpha[n_teams - 1]
    g_u = [g_alpha[k] - g_last_alpha for k in range(n_teams - 1)]

    if fix_rho is None:
        g_rho = -dll_drho + 2.0 * (rho - rho_prior)
        g_rho_z = g_rho * drho_dz + z_reg * (rho_z - z_rho_prior)
        grad = [g_mu0, g_gamma, g_rho_z, *g_u, *g_beta]
    else:
        grad = [g_mu0, g_gamma, *g_u, *g_beta]

    return objective, grad, total_ll


def dc_objective_and_grad(
    theta: Sequence[float],
    matches: Sequence[DcMatchSample],
    team_ids: Sequence[int | str],
    *,
    reg_lambda: float = DEFAULT_DC_REG_LAMBDA,
    prev_params: DixonColesParams | None = None,
    carry_weight: float = DEFAULT_DC_CARRY_WEIGHT,
    fix_rho: float | None = None,
) -> tuple[float, list[float]]:
    """Verilen kısıtsız parametre vektörü theta için düzenlileştirilmiş eksi log-olabilirlik ve analitik gradyanı hesaplar."""
    ordered_teams = list(dict.fromkeys(team_ids))
    n_teams = len(ordered_teams)
    if n_teams < 2:
        raise ValueError("dc_objective_and_grad en az 2 benzersiz takım gerektirir.")
    expected_dim = (2 * n_teams + 2) if fix_rho is None else (2 * n_teams + 1)
    if len(theta) != expected_dim:
        raise ValueError(f"theta boyutu {expected_dim} olmalı, alınan: {len(theta)}.")

    (
        alpha_prior,
        beta_prior,
        mu0_prior,
        gamma_prior,
        rho_prior,
        _,
        _,
    ) = _build_priors(ordered_teams, prev_params, carry_weight)
    team_index = {tid: idx for idx, tid in enumerate(ordered_teams)}
    compiled, total_const_lg = _compile_samples(matches, team_index)
    obj, grad, _ = _eval_compiled(
        theta,
        compiled,
        total_const_lg,
        n_teams,
        reg_lambda=reg_lambda,
        alpha_prior=alpha_prior,
        beta_prior=beta_prior,
        mu0_prior=mu0_prior,
        gamma_prior=gamma_prior,
        rho_prior=rho_prior,
        z_rho_prior=_z_from_rho(rho_prior),
        fix_rho=fix_rho,
    )
    return obj, grad


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(map(mul, a, b))


def _lbfgs_two_loop(
    grad: Sequence[float],
    history: Sequence[tuple[list[float], list[float], float]],
    *,
    u_offset: int,
    n_teams: int,
    diag_h0: Sequence[float],
) -> list[float]:
    q = list(grad)
    alphas: list[float] = []
    for s_vec, y_vec, inv_ys in reversed(history):
        a_i = inv_ys * _dot(s_vec, q)
        alphas.append(a_i)
        q = [qk - a_i * yk for qk, yk in zip(q, y_vec, strict=False)]

    u_end = u_offset + (n_teams - 1)
    mean_qu = sum(q[u_offset:u_end]) / n_teams
    for idx in range(u_offset, u_end):
        q[idx] -= mean_qu

    if history:
        s_last, y_last, _ = history[-1]
        dy_last = [dk * yk for dk, yk in zip(diag_h0, y_last, strict=False)]
        mean_dyu = sum(dy_last[u_offset:u_end]) / n_teams
        for idx in range(u_offset, u_end):
            dy_last[idx] -= diag_h0[idx] * mean_dyu
        y_dy = _dot(y_last, dy_last)
        b_scale = (_dot(s_last, y_last) / y_dy) if y_dy > 1e-18 else 1.0
        b_scale = min(20.0, max(0.05, b_scale))
        r = [b_scale * dk * qk for dk, qk in zip(diag_h0, q, strict=False)]
    else:
        r = [dk * qk for dk, qk in zip(diag_h0, q, strict=False)]

    for (s_vec, y_vec, inv_ys), a_i in zip(history, reversed(alphas), strict=False):
        b_i = inv_ys * _dot(y_vec, r)
        diff = a_i - b_i
        r = [rk + diff * sk for rk, sk in zip(r, s_vec, strict=False)]

    return [-rk for rk in r]


def fit_dixon_coles_mle(
    matches: Sequence[DcMatchSample],
    *,
    team_ids: Sequence[int | str] | None = None,
    reg_lambda: float = DEFAULT_DC_REG_LAMBDA,
    prev_params: DixonColesParams | None = None,
    carry_weight: float = DEFAULT_DC_CARRY_WEIGHT,
    fix_rho: float | None = None,
    max_iter: int = 80,
    gtol: float = 1e-6,
) -> DixonColesParams:
    """Saf Python L-BFGS (m=7 + Armijo geri izleme) ile Ortak Dixon-Coles MLE parametrelerini tahmin eder."""
    if team_ids is not None:
        ordered_teams: list[int | str] = list(dict.fromkeys(team_ids))
        for m in matches:
            if m.home_id not in ordered_teams:
                ordered_teams.append(m.home_id)
            if m.away_id not in ordered_teams:
                ordered_teams.append(m.away_id)
    else:
        seen: dict[int | str, None] = {}
        for m in matches:
            seen.setdefault(m.home_id, None)
            seen.setdefault(m.away_id, None)
        if not seen and prev_params is not None:
            for tid in prev_params.team_ids:
                seen.setdefault(tid, None)
        ordered_teams = list(seen.keys())

    n_teams = len(ordered_teams)
    (
        alpha_prior,
        beta_prior,
        mu0_prior,
        gamma_prior,
        rho_prior,
        default_att,
        default_def,
    ) = _build_priors(ordered_teams, prev_params, carry_weight)

    team_index = {tid: idx for idx, tid in enumerate(ordered_teams)}
    compiled, total_const_lg = (
        _compile_samples(matches, team_index) if n_teams >= 2 else ([], 0.0)
    )

    if n_teams < 2 or not compiled:
        init_rho = (
            min(MAX_DC_RHO, max(MIN_DC_RHO, float(fix_rho)))
            if fix_rho is not None
            else rho_prior
        )
        return DixonColesParams(
            mu0=mu0_prior,
            gamma=gamma_prior,
            rho=init_rho,
            attack={tid: alpha_prior[i] for i, tid in enumerate(ordered_teams)},
            defense={tid: beta_prior[i] for i, tid in enumerate(ordered_teams)},
            team_ids=tuple(ordered_teams),
            default_attack=default_att,
            default_defense=default_def,
            iterations=0,
            converged=True,
            log_likelihood=0.0,
        )

    u0 = [alpha_prior[k] for k in range(n_teams - 1)]
    z_rho_prior = _z_from_rho(rho_prior)
    total_w = sum(item[4] for item in compiled)
    inv_h_mu0 = 1.0 / max(1.0, 2.6 * total_w + 0.25 * reg_lambda)
    inv_h_gamma = 1.0 / max(1.0, 1.4 * total_w + 0.25 * reg_lambda)
    inv_h_team = 1.0 / max(1.0, (2.6 * total_w / n_teams) + reg_lambda)

    if fix_rho is None:
        theta = [mu0_prior, gamma_prior, z_rho_prior, *u0, *beta_prior]
        u_offset = 3
        diag_h0 = [
            inv_h_mu0,
            inv_h_gamma,
            0.5,
            *([inv_h_team] * (2 * n_teams - 1)),
        ]
    else:
        theta = [mu0_prior, gamma_prior, *u0, *beta_prior]
        u_offset = 2
        diag_h0 = [
            inv_h_mu0,
            inv_h_gamma,
            *([inv_h_team] * (2 * n_teams - 1)),
        ]

    f_val, grad, raw_ll = _eval_compiled(
        theta,
        compiled,
        total_const_lg,
        n_teams,
        reg_lambda=reg_lambda,
        alpha_prior=alpha_prior,
        beta_prior=beta_prior,
        mu0_prior=mu0_prior,
        gamma_prior=gamma_prior,
        rho_prior=rho_prior,
        z_rho_prior=z_rho_prior,
        fix_rho=fix_rho,
    )

    history: list[tuple[list[float], list[float], float]] = []
    m_hist = 7
    c1 = 1e-4
    iterations = 0
    converged = max(abs(g) for g in grad) <= gtol

    while not converged and iterations < max_iter:
        iterations += 1
        direction = _lbfgs_two_loop(
            grad,
            history,
            u_offset=u_offset,
            n_teams=n_teams,
            diag_h0=diag_h0,
        )
        dg = _dot(grad, direction)
        if dg >= -1e-14:
            history.clear()
            direction = [-dk * gk for dk, gk in zip(diag_h0, grad, strict=False)]
            dg = _dot(grad, direction)

        max_dir = max(abs(d) for d in direction)
        step = min(1.0, 2.5 / max_dir) if max_dir > 2.5 else 1.0

        accepted = False
        theta_next = theta
        f_next = f_val
        grad_next = grad
        ll_next = raw_ll

        for _ in range(25):
            cand = [t + step * d for t, d in zip(theta, direction, strict=False)]
            f_cand, g_cand, ll_cand = _eval_compiled(
                cand,
                compiled,
                total_const_lg,
                n_teams,
                reg_lambda=reg_lambda,
                alpha_prior=alpha_prior,
                beta_prior=beta_prior,
                mu0_prior=mu0_prior,
                gamma_prior=gamma_prior,
                rho_prior=rho_prior,
                z_rho_prior=z_rho_prior,
                fix_rho=fix_rho,
            )
            if math.isfinite(f_cand) and f_cand <= f_val + c1 * step * dg:
                theta_next = cand
                f_next = f_cand
                grad_next = g_cand
                ll_next = ll_cand
                accepted = True
                break
            step *= 0.5

        if not accepted and history:
            history.clear()
            direction = [-dk * gk for dk, gk in zip(diag_h0, grad, strict=False)]
            dg = _dot(grad, direction)
            max_dir = max(abs(d) for d in direction)
            step = min(1.0, 1.5 / max_dir) if max_dir > 1.5 else 1.0
            for _ in range(25):
                cand = [t + step * d for t, d in zip(theta, direction, strict=False)]
                f_cand, g_cand, ll_cand = _eval_compiled(
                    cand,
                    compiled,
                    total_const_lg,
                    n_teams,
                    reg_lambda=reg_lambda,
                    alpha_prior=alpha_prior,
                    beta_prior=beta_prior,
                    mu0_prior=mu0_prior,
                    gamma_prior=gamma_prior,
                    rho_prior=rho_prior,
                    z_rho_prior=z_rho_prior,
                    fix_rho=fix_rho,
                )
                if math.isfinite(f_cand) and f_cand <= f_val + c1 * step * dg:
                    theta_next = cand
                    f_next = f_cand
                    grad_next = g_cand
                    ll_next = ll_cand
                    accepted = True
                    break
                step *= 0.5

        if not accepted:
            converged = max(abs(g) for g in grad) <= gtol * 100.0
            break

        s_vec = [tn - t for tn, t in zip(theta_next, theta, strict=True)]
        y_vec = [gn - g for gn, g in zip(grad_next, grad, strict=True)]
        ys = _dot(y_vec, s_vec)
        if ys > 1e-12:
            if len(history) >= m_hist:
                history.pop(0)
            history.append((s_vec, y_vec, 1.0 / ys))

        grad_inf = max(abs(g) for g in grad_next)
        step_inf = max(abs(s) for s in s_vec)
        f_rel = abs(f_val - f_next) / max(1.0, abs(f_val))
        theta = theta_next
        f_val = f_next
        grad = grad_next
        raw_ll = ll_next

        if grad_inf <= gtol or (f_rel <= 1e-11 and step_inf <= 1e-8):
            converged = True
            break

    mu0_fit = float(theta[0])
    gamma_fit = float(theta[1])
    if fix_rho is None:
        rho_fit, _ = _rho_from_z(float(theta[2]))
        u_offset = 3
    else:
        rho_fit = min(MAX_DC_RHO, max(MIN_DC_RHO, float(fix_rho)))
        u_offset = 2

    beta_offset = u_offset + (n_teams - 1)
    u_fit = [float(theta[u_offset + k]) for k in range(n_teams - 1)]
    alpha_fit = [*u_fit, -sum(u_fit)]
    beta_fit = [float(theta[beta_offset + i]) for i in range(n_teams)]

    return DixonColesParams(
        mu0=mu0_fit,
        gamma=gamma_fit,
        rho=rho_fit,
        attack={tid: alpha_fit[i] for i, tid in enumerate(ordered_teams)},
        defense={tid: beta_fit[i] for i, tid in enumerate(ordered_teams)},
        team_ids=tuple(ordered_teams),
        default_attack=default_att,
        default_defense=default_def,
        iterations=iterations,
        converged=converged,
        log_likelihood=raw_ll,
    )
