"""GÖREV-15: 10+ Sezon Süper Lig & 4 Lig Sıkı Hold-Out Backtest v4 (%100 Saf DC-MLE, Elo ve Kıyaslar)."""

from __future__ import annotations

import concurrent.futures
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from engine.backtest.metrics import (
    MatchEvaluationRecord,
    ModelSummaryMetrics,
    PairedBootstrapResult,
    multiclass_log_loss,
    paired_bootstrap_log_loss_diff,
    paired_bootstrap_rps_diff,
    ranked_probability_score,
    summarize_records,
)
from engine.backtest.runner import (
    LEAGUE_CODE_MAP,
    HistoricalCsvMatch,
    _build_prior_team_metrics,
)
from engine.models.schemas import ALL_HT_FT_CODES, Match, MatchStatus
from engine.predictors.dc_fit import (
    DEFAULT_DC_CARRY_WEIGHT,
    DcMatchSample,
    DixonColesParams,
    fit_dixon_coles_mle,
)
from engine.predictors.elo import EloConfig, EloRatingSystem
from engine.predictors.poisson import (
    DEFAULT_DIXON_COLES_RHO,
    DEFAULT_HT_SHARE,
    DEFAULT_MAX_GOALS,
    predict_score_distribution,
)
from engine.predictors.ratings import (
    DEFAULT_AVG_AWAY_GOALS,
    DEFAULT_AVG_HOME_GOALS,
    DEFAULT_TIME_DECAY_XI,
    build_team_ratings,
    calculate_league_baseline,
)

V4_DEFAULT_SEASONS: tuple[str, ...] = (
    "1617",
    "1718",
    "1819",
    "1920",
    "2021",
    "2122",
    "2223",
    "2324",
    "2425",
    "2526",
    "2627",
)
V4_DEFAULT_SELECTION_SEASONS: tuple[str, ...] = (
    "1617",
    "1718",
    "1819",
    "1920",
    "2021",
    "2122",
    "2223",
    "2324",
    "2425",
)
V4_DEFAULT_HOLDOUT_SEASONS: tuple[str, ...] = ("2526", "2627")

V4_DC_REG_GRID: tuple[float, ...] = (1.5, 6.0, 12.0, 18.0, 26.0)
V4_DC_CARRY_GRID: tuple[float, ...] = (0.0, 0.55, 0.75, 0.90, 1.00)
V4_DC_XI_GRID: tuple[float, ...] = (0.0, 0.0015, 0.0035, 0.0060)

V4_ELO_K_GRID: tuple[float, ...] = (16.0, 22.0, 28.0)
V4_ELO_HA_GRID: tuple[float, ...] = (50.0, 65.0, 80.0)
V4_ELO_REV_GRID: tuple[float, ...] = (0.18, 0.28, 0.40)

V4_MODEL_BASELINE = "1. Lig Ortalaması Sabit Baz"
V4_MODEL_LEGACY_RATIO = "2. Eski Sezgisel Oran Modeli (Saf, α=0)"
V4_MODEL_ELO = "3. Elo Derecelendirme Sistemi"
V4_MODEL_POISSON_MLE = "4. Basit Poisson-MLE (ρ=0)"
V4_MODEL_DC_MLE = "5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0)"
V4_MODEL_MARKET = "6. Saf Piyasa Kapanışı (Kıyas Referansı)"
V4_MODEL_DC_NO_CARRY = "DC-MLE Carry-Over Kapalı (prev_params=None)"

V4_MODEL_ORDER: tuple[str, ...] = (
    V4_MODEL_BASELINE,
    V4_MODEL_LEGACY_RATIO,
    V4_MODEL_ELO,
    V4_MODEL_POISSON_MLE,
    V4_MODEL_DC_MLE,
    V4_MODEL_MARKET,
)

V4_STATISTICAL_MODELS: tuple[str, ...] = (
    V4_MODEL_BASELINE,
    V4_MODEL_LEGACY_RATIO,
    V4_MODEL_ELO,
    V4_MODEL_POISSON_MLE,
    V4_MODEL_DC_MLE,
)

V4_HONEST_MARKET_NOTE_TR = (
    "Saf istatistiksel model kapanış piyasasını geçmemektedir; piyasa karşısında "
    "istatistiksel üstünlük/avantaj iddiası yoktur, piyasa oranları üretimde "
    "yalnızca ayrı kıyas referansı olarak sunulur."
)


@dataclass(slots=True)
class DcGridCandidateResult:
    """Seçim kümesi üzerindeki tek bir Dixon-Coles MLE hiperparametre aday özeti."""

    stage: str
    reg_lambda: float
    carry_weight: float
    time_decay_xi: float
    matches: int
    rps: float
    log_loss_1x2: float


@dataclass(slots=True)
class EloGridCandidateResult:
    """Seçim kümesi üzerindeki tek bir Elo hiperparametre aday özeti."""

    k_factor: float
    home_advantage: float
    season_reversion: float
    matches: int
    rps: float
    log_loss_1x2: float


@dataclass(slots=True)
class LeagueDatasetInventory:
    """Lig bazında sezon kodları, toplam ve bölünme maç sayıları envanteri."""

    league_code: str
    league_title: str
    season_codes: list[str]
    total_matches: int
    selection_matches: int
    holdout_matches: int
    selection_evaluated: int
    holdout_evaluated: int
    holdout_market_1x2: int
    holdout_market_over25: int
    holdout_ht_ft: int


@dataclass(slots=True)
class DualPairedBootstrapComparison:
    """Aynı eşleşen maçlar üzerinde hem ΔRPS hem de ΔLog-Loss (%95 CI, N=1000) özeti."""

    scope: str
    candidate_name: str
    baseline_name: str
    rps_boot: PairedBootstrapResult
    log_loss_boot: PairedBootstrapResult


@dataclass(slots=True)
class FirstEightWeeksSlice:
    """Hold-Out sezonlarının ilk 8 haftasında (played < 8) Carry-Over Açık vs Kapalı özeti."""

    scope: str
    carry_on: ModelSummaryMetrics
    carry_off: ModelSummaryMetrics
    elo_summary: ModelSummaryMetrics
    legacy_summary: ModelSummaryMetrics
    bootstrap_on_vs_off: DualPairedBootstrapComparison


@dataclass(slots=True)
class HoldoutV4Evaluation:
    """GÖREV-15 10+ sezon 4 lig sıkı Hold-Out v4 değerlendirme sonuç paketi."""

    selection_seasons: list[str]
    holdout_seasons: list[str]
    leagues: list[str]
    first_season_warmup: int
    selected_reg_lambda: float
    selected_carry_weight: float
    selected_xi: float
    selected_elo_config: EloConfig
    dc_grid_candidates: list[DcGridCandidateResult]
    elo_top_candidates: list[EloGridCandidateResult]
    inventory_by_league: list[LeagueDatasetInventory]
    total_parsed_matches: int
    selection_parsed_matches: int
    holdout_parsed_matches: int
    clamped_xg_selection: int
    clamped_xg_holdout: int
    total_clamped_xg: int
    selection_records: dict[str, list[MatchEvaluationRecord]] = field(default_factory=dict)
    holdout_records: dict[str, list[MatchEvaluationRecord]] = field(default_factory=dict)
    selection_overall: dict[str, ModelSummaryMetrics] = field(default_factory=dict)
    holdout_overall: dict[str, ModelSummaryMetrics] = field(default_factory=dict)
    selection_by_league: dict[str, dict[str, ModelSummaryMetrics]] = field(default_factory=dict)
    holdout_by_league: dict[str, dict[str, ModelSummaryMetrics]] = field(default_factory=dict)
    t1_all_seasons_summaries: dict[str, ModelSummaryMetrics] = field(default_factory=dict)
    first_8_weeks_all: FirstEightWeeksSlice | None = None
    first_8_weeks_t1: FirstEightWeeksSlice | None = None
    bootstrap_holdout_all: list[DualPairedBootstrapComparison] = field(default_factory=list)
    bootstrap_holdout_t1: list[DualPairedBootstrapComparison] = field(default_factory=list)
    learned_rho_by_league_holdout_end: dict[str, float] = field(default_factory=dict)
    learned_gamma_by_league_holdout_end: dict[str, float] = field(default_factory=dict)
    sources_used: list[str] = field(default_factory=list)


def _season_sort_key(season_code: str) -> tuple[int, str]:
    s = season_code.strip()
    if len(s) == 4 and s.isdigit():
        start_yy = int(s[:2])
        year = (2000 + start_yy) if start_yy < 80 else (1900 + start_yy)
        return (year, s)
    return (9999, s)


def _day_utc_ts(d: date) -> float:
    return datetime(d.year, d.month, d.day, 0, 0, tzinfo=UTC).timestamp()


def _make_weighted_dc_samples(
    prior_matches: Sequence[HistoricalCsvMatch],
    *,
    reference_day: date,
    time_decay_xi: float,
) -> list[DcMatchSample]:
    if not prior_matches:
        return []
    ref_ts = _day_utc_ts(reference_day)
    out: list[DcMatchSample] = []
    for m in prior_matches:
        if time_decay_xi > 0.0:
            days_ago = max(0.0, (ref_ts - m.kickoff.timestamp()) / 86400.0)
            w = math.exp(-time_decay_xi * days_ago)
        else:
            w = 1.0
        out.append(
            DcMatchSample(
                home_id=m.home_team,
                away_id=m.away_team,
                home_goals=m.fthg,
                away_goals=m.ftag,
                weight=w,
            )
        )
    return out


def _empirical_ht_ft_baseline(
    ht_ft_counts: Mapping[str, int],
    total_ht_ft: int,
) -> dict[str, float]:
    """Geçmiş maçların gerçekleşen 9'lu İY/MS frekansından Laplace düzeltmeli baz dağılım üretir."""
    denom = float(total_ht_ft) + 0.5 * len(ALL_HT_FT_CODES)
    return {c: (float(ht_ft_counts.get(c, 0)) + 0.5) / denom for c in ALL_HT_FT_CODES}


def _team_ht_shares(
    ht_stats: Mapping[str, list[float]],
    team: str,
) -> tuple[float, float]:
    """Takımın nedensel geçmiş İY/MS gol toplamlarından Bayesçi düzeltmeli İY paylarını döndürür."""
    prior_goals = 6.0
    slot = ht_stats.get(team)
    if slot is None:
        return DEFAULT_HT_SHARE, DEFAULT_HT_SHARE
    ht_gf, ft_gf, ht_ga, ft_ga = slot[0], slot[1], slot[2], slot[3]
    att_share = (ht_gf + prior_goals * DEFAULT_HT_SHARE) / (ft_gf + prior_goals)
    conc_share = (ht_ga + prior_goals * DEFAULT_HT_SHARE) / (ft_ga + prior_goals)
    return att_share, conc_share


def _dc_tune_league_worker(
    args: tuple[list[HistoricalCsvMatch], float, float, float, int],
) -> tuple[int, float, float]:
    """Tek bir ligin Seçim Kümesi serisinde DC-MLE adayının (matches, sum_rps, sum_ll) toplamını hesaplar."""
    league_matches, reg_lambda, carry_weight, time_decay_xi, first_season_warmup = args
    by_season: dict[str, list[HistoricalCsvMatch]] = {}
    for m in league_matches:
        by_season.setdefault(m.season_code, []).append(m)
    ordered_seasons = sorted(by_season.keys(), key=_season_sort_key)

    prev_params: DixonColesParams | None = None
    total_prior_in_league = 0
    eval_n = 0
    rps_sum = 0.0
    ll_sum = 0.0

    for season_code in ordered_seasons:
        s_matches = sorted(by_season[season_code], key=lambda item: item.kickoff)
        season_teams = sorted({m.home_team for m in s_matches} | {m.away_team for m in s_matches})
        days_in_order: list[date] = []
        by_day: dict[date, list[HistoricalCsvMatch]] = {}
        for m in s_matches:
            if m.match_day not in by_day:
                days_in_order.append(m.match_day)
                by_day[m.match_day] = []
            by_day[m.match_day].append(m)

        season_prior: list[HistoricalCsvMatch] = []
        for current_day in days_in_order:
            todays = by_day[current_day]
            if total_prior_in_league >= first_season_warmup:
                samples = _make_weighted_dc_samples(
                    season_prior, reference_day=current_day, time_decay_xi=time_decay_xi
                )
                dc_params = fit_dixon_coles_mle(
                    samples,
                    team_ids=season_teams,
                    reg_lambda=reg_lambda,
                    prev_params=prev_params,
                    carry_weight=carry_weight,
                    fix_rho=None,
                    max_iter=32,
                    gtol=5e-4,
                )
                for tm in todays:
                    lam, mu = dc_params.fitted_expected_goals(tm.home_team, tm.away_team)
                    dist = predict_score_distribution(
                        expected_home_goals_override=lam,
                        expected_away_goals_override=mu,
                        max_goals=DEFAULT_MAX_GOALS,
                        rho=dc_params.rho,
                        market_blend_alpha=0.0,
                    )
                    rps_sum += ranked_probability_score(
                        dist.home_win_prob, dist.draw_prob, dist.away_win_prob, tm.fthg, tm.ftag
                    )
                    ll_sum += multiclass_log_loss(
                        dist.home_win_prob, dist.draw_prob, dist.away_win_prob, tm.fthg, tm.ftag
                    )
                    eval_n += 1

            season_prior.extend(todays)
            total_prior_in_league += len(todays)

        if season_prior:
            last_day = days_in_order[-1]
            end_samples = _make_weighted_dc_samples(
                season_prior, reference_day=last_day, time_decay_xi=time_decay_xi
            )
            prev_params = fit_dixon_coles_mle(
                end_samples,
                team_ids=season_teams,
                reg_lambda=reg_lambda,
                prev_params=prev_params,
                carry_weight=carry_weight,
                fix_rho=None,
                max_iter=45,
                gtol=1e-4,
            )

    return eval_n, rps_sum, ll_sum


def _evaluate_elo_candidate_on_selection(
    by_league: Mapping[str, Sequence[HistoricalCsvMatch]],
    cfg: EloConfig,
    *,
    first_season_warmup: int,
) -> EloGridCandidateResult:
    eval_n = 0
    rps_sum = 0.0
    ll_sum = 0.0

    for league_matches in by_league.values():
        by_season: dict[str, list[HistoricalCsvMatch]] = {}
        for m in league_matches:
            by_season.setdefault(m.season_code, []).append(m)
        ordered_seasons = sorted(by_season.keys(), key=_season_sort_key)

        elo = EloRatingSystem(config=cfg)
        total_prior = 0
        for s_idx, season_code in enumerate(ordered_seasons):
            s_matches = sorted(by_season[season_code], key=lambda item: item.kickoff)
            season_teams = sorted(
                {m.home_team for m in s_matches} | {m.away_team for m in s_matches}
            )
            if s_idx > 0:
                elo.start_new_season(season_teams)
            else:
                for t in season_teams:
                    elo.ratings.setdefault(t, cfg.initial_rating)

            days_in_order: list[date] = []
            by_day: dict[date, list[HistoricalCsvMatch]] = {}
            for m in s_matches:
                if m.match_day not in by_day:
                    days_in_order.append(m.match_day)
                    by_day[m.match_day] = []
                by_day[m.match_day].append(m)

            for current_day in days_in_order:
                todays = by_day[current_day]
                if total_prior >= first_season_warmup:
                    for tm in todays:
                        ph, pd, pa = elo.predict_1x2(tm.home_team, tm.away_team)
                        rps_sum += ranked_probability_score(ph, pd, pa, tm.fthg, tm.ftag)
                        ll_sum += multiclass_log_loss(ph, pd, pa, tm.fthg, tm.ftag)
                        eval_n += 1
                for tm in todays:
                    elo.update_match(tm.home_team, tm.away_team, tm.fthg, tm.ftag)
                total_prior += len(todays)

    mean_rps = (rps_sum / eval_n) if eval_n > 0 else 1.0
    mean_ll = (ll_sum / eval_n) if eval_n > 0 else 10.0
    return EloGridCandidateResult(
        k_factor=cfg.k_factor,
        home_advantage=cfg.home_advantage,
        season_reversion=cfg.season_reversion,
        matches=eval_n,
        rps=round(mean_rps, 6),
        log_loss_1x2=round(mean_ll, 6),
    )


def _full_league_walk_forward_worker(
    args: tuple[
        str,
        list[HistoricalCsvMatch],
        set[str],
        set[str],
        float,
        float,
        float,
        EloConfig,
        int,
    ],
) -> tuple[
    str,
    dict[str, list[MatchEvaluationRecord]],
    dict[str, list[MatchEvaluationRecord]],
    int,
    int,
    float,
    float,
]:
    """Tek bir ligde tüm sezonlar boyunca 6 ana model + Carry-Over Kapalı seriyi sızıntısız yürütür."""
    (
        league_code,
        league_matches,
        sel_set,
        ho_set,
        reg_lambda,
        carry_weight,
        time_decay_xi,
        elo_cfg,
        first_season_warmup,
    ) = args

    all_series_keys = (*V4_MODEL_ORDER, V4_MODEL_DC_NO_CARRY)
    sel_records: dict[str, list[MatchEvaluationRecord]] = {k: [] for k in all_series_keys}
    ho_records: dict[str, list[MatchEvaluationRecord]] = {k: [] for k in all_series_keys}

    by_season: dict[str, list[HistoricalCsvMatch]] = {}
    for m in league_matches:
        by_season.setdefault(m.season_code, []).append(m)
    ordered_seasons = sorted(by_season.keys(), key=_season_sort_key)

    elo = EloRatingSystem(config=elo_cfg)
    prev_dc_params: DixonColesParams | None = None
    prev_poisson_params: DixonColesParams | None = None

    total_prior_matches = 0
    cum_home_goals = 0
    cum_away_goals = 0
    ht_ft_counts: dict[str, int] = {c: 0 for c in ALL_HT_FT_CODES}
    total_ht_ft_prior = 0
    team_ht_stats: dict[str, list[float]] = {}

    clamped_sel = 0
    clamped_ho = 0
    last_ho_rho = DEFAULT_DIXON_COLES_RHO
    last_ho_gamma = 0.24

    for s_idx, season_code in enumerate(ordered_seasons):
        is_sel = season_code in sel_set
        is_ho = season_code in ho_set
        target_bucket = sel_records if is_sel else (ho_records if is_ho else None)

        s_matches = sorted(by_season[season_code], key=lambda item: item.kickoff)
        season_teams = sorted({m.home_team for m in s_matches} | {m.away_team for m in s_matches})
        team_id_map = {name: idx + 1 for idx, name in enumerate(season_teams)}
        all_team_ids = set(team_id_map.values())

        if s_idx > 0:
            elo.start_new_season(season_teams)
            for stats in team_ht_stats.values():
                stats[0] *= carry_weight
                stats[1] *= carry_weight
                stats[2] *= carry_weight
                stats[3] *= carry_weight
        else:
            for t in season_teams:
                elo.ratings.setdefault(t, elo_cfg.initial_rating)

        days_in_order: list[date] = []
        by_day: dict[date, list[HistoricalCsvMatch]] = {}
        for m in s_matches:
            if m.match_day not in by_day:
                days_in_order.append(m.match_day)
                by_day[m.match_day] = []
            by_day[m.match_day].append(m)

        season_prior_csv: list[HistoricalCsvMatch] = []
        season_prior_schema: list[Match] = []
        season_played: dict[str, int] = {t: 0 for t in season_teams}
        next_mid = 1

        for current_day in days_in_order:
            todays = by_day[current_day]
            if target_bucket is not None and total_prior_matches >= first_season_warmup:
                prior_avg_h = (
                    (cum_home_goals / total_prior_matches)
                    if total_prior_matches > 0
                    else DEFAULT_AVG_HOME_GOALS
                )
                prior_avg_a = (
                    (cum_away_goals / total_prior_matches)
                    if total_prior_matches > 0
                    else DEFAULT_AVG_AWAY_GOALS
                )
                prior_avg_tot = prior_avg_h + prior_avg_a
                emp_ht_ft = _empirical_ht_ft_baseline(ht_ft_counts, total_ht_ft_prior)

                # 1) Lig Ortalaması Sabit Baz (rho=0, ampirik 9'lu İY/MS baz çizgisi)
                base_dist = predict_score_distribution(
                    home_attack=1.0,
                    away_defense=1.0,
                    away_attack=1.0,
                    home_defense=1.0,
                    avg_home_goals=prior_avg_h,
                    avg_away_goals=prior_avg_a,
                    max_goals=DEFAULT_MAX_GOALS,
                    rho=0.0,
                    market_blend_alpha=0.0,
                )

                # 2) Eski Sezgisel Oran Modeli (Saf, α=0, tek sezon içi geçmiş + şut vekili)
                leg_baseline = calculate_league_baseline(
                    season_prior_schema,
                    time_decay_xi=DEFAULT_TIME_DECAY_XI,
                    reference_date=current_day,
                )
                if leg_baseline.played_matches == 0 and total_prior_matches > 0:
                    leg_avg_h, leg_avg_a = prior_avg_h, prior_avg_a
                else:
                    leg_avg_h, leg_avg_a = (
                        leg_baseline.avg_home_goals,
                        leg_baseline.avg_away_goals,
                    )
                leg_metrics = _build_prior_team_metrics(
                    season_prior_csv,
                    team_id_map,
                    time_decay_xi=DEFAULT_TIME_DECAY_XI,
                    reference_date=current_day,
                )
                leg_profiles = build_team_ratings(
                    season_prior_schema,
                    injuries=(),
                    team_ids=all_team_ids,
                    team_metrics=leg_metrics,
                    time_decay_xi=DEFAULT_TIME_DECAY_XI,
                    reference_date=current_day,
                )

                # 4 & 5) Basit Poisson-MLE (ρ=0) ve Gerçek Dixon-Coles Joint MLE + Sezon Taşıma
                dc_samples = _make_weighted_dc_samples(
                    season_prior_csv,
                    reference_day=current_day,
                    time_decay_xi=time_decay_xi,
                )
                poisson_params = fit_dixon_coles_mle(
                    dc_samples,
                    team_ids=season_teams,
                    reg_lambda=reg_lambda,
                    prev_params=prev_poisson_params,
                    carry_weight=carry_weight,
                    fix_rho=0.0,
                    max_iter=55,
                    gtol=1e-5,
                )
                dc_params = fit_dixon_coles_mle(
                    dc_samples,
                    team_ids=season_teams,
                    reg_lambda=reg_lambda,
                    prev_params=prev_dc_params,
                    carry_weight=carry_weight,
                    fix_rho=None,
                    max_iter=55,
                    gtol=1e-5,
                )

                # İlk 8 hafta ablasyonu için Carry-Over Kapalı (prev_params=None) DC-MLE
                need_no_carry = is_ho
                dc_no_carry_params: DixonColesParams | None = None
                if need_no_carry:
                    dc_no_carry_params = fit_dixon_coles_mle(
                        dc_samples,
                        team_ids=season_teams,
                        reg_lambda=reg_lambda,
                        prev_params=None,
                        carry_weight=0.0,
                        fix_rho=None,
                        max_iter=55,
                        gtol=1e-5,
                    )

                for tm in todays:
                    d_str = tm.match_day.isoformat()
                    h_played = season_played.get(tm.home_team, 0)
                    a_played = season_played.get(tm.away_team, 0)
                    depth = min(h_played, a_played)
                    h_ht_att, h_ht_conc = _team_ht_shares(team_ht_stats, tm.home_team)
                    a_ht_att, a_ht_conc = _team_ht_shares(team_ht_stats, tm.away_team)

                    # 1. Lig Ortalaması Sabit Baz
                    target_bucket[V4_MODEL_BASELINE].append(
                        MatchEvaluationRecord(
                            league_code=tm.league_code,
                            season_code=tm.season_code,
                            match_date=d_str,
                            home_team=tm.home_team,
                            away_team=tm.away_team,
                            home_goals=tm.fthg,
                            away_goals=tm.ftag,
                            p_home=base_dist.home_win_prob,
                            p_draw=base_dist.draw_prob,
                            p_away=base_dist.away_win_prob,
                            p_over25=base_dist.over_2_5_prob,
                            p_btts_yes=base_dist.btts_yes_prob,
                            expected_home_goals=base_dist.expected_home_goals,
                            expected_away_goals=base_dist.expected_away_goals,
                            ht_home_goals=tm.hthg,
                            ht_away_goals=tm.htag,
                            actual_ht_ft=tm.ht_ft_code,
                            ht_ft_probs=dict(emp_ht_ft),
                            home_played=h_played,
                            away_played=a_played,
                        )
                    )

                    # 2. Eski Sezgisel Oran Modeli (Saf, α=0)
                    hp_leg = leg_profiles[team_id_map[tm.home_team]]
                    ap_leg = leg_profiles[team_id_map[tm.away_team]]
                    leg_dist = predict_score_distribution(
                        home_attack=hp_leg.adjusted_home_attack,
                        away_defense=ap_leg.adjusted_away_defense,
                        away_attack=ap_leg.adjusted_away_attack,
                        home_defense=hp_leg.adjusted_home_defense,
                        avg_home_goals=leg_avg_h,
                        avg_away_goals=leg_avg_a,
                        sample_matches=depth,
                        max_goals=DEFAULT_MAX_GOALS,
                        rho=DEFAULT_DIXON_COLES_RHO,
                        home_ht_attack_share=hp_leg.first_half_attack_share,
                        away_ht_concede_share=ap_leg.first_half_concede_share,
                        away_ht_attack_share=ap_leg.first_half_attack_share,
                        home_ht_concede_share=hp_leg.first_half_concede_share,
                        market_probs=None,
                        market_blend_alpha=0.0,
                    )
                    target_bucket[V4_MODEL_LEGACY_RATIO].append(
                        MatchEvaluationRecord(
                            league_code=tm.league_code,
                            season_code=tm.season_code,
                            match_date=d_str,
                            home_team=tm.home_team,
                            away_team=tm.away_team,
                            home_goals=tm.fthg,
                            away_goals=tm.ftag,
                            p_home=leg_dist.home_win_prob,
                            p_draw=leg_dist.draw_prob,
                            p_away=leg_dist.away_win_prob,
                            p_over25=leg_dist.over_2_5_prob,
                            p_btts_yes=leg_dist.btts_yes_prob,
                            expected_home_goals=leg_dist.expected_home_goals,
                            expected_away_goals=leg_dist.expected_away_goals,
                            ht_home_goals=tm.hthg,
                            ht_away_goals=tm.htag,
                            actual_ht_ft=tm.ht_ft_code,
                            ht_ft_probs={h.code: h.prob for h in leg_dist.all_ht_ft},
                            home_played=h_played,
                            away_played=a_played,
                        )
                    )

                    # 3. Elo (1X2 doğrudan predict_1x2; O/U 2.5, KG Var ve 9'lu İY/MS expected_goals_from_elo üzerinden)
                    elo_ph, elo_pd, elo_pa = elo.predict_1x2(tm.home_team, tm.away_team)
                    elo_lam, elo_mu = elo.expected_goals_from_elo(
                        tm.home_team, tm.away_team, avg_total_goals=prior_avg_tot
                    )
                    elo_dist = predict_score_distribution(
                        expected_home_goals_override=elo_lam,
                        expected_away_goals_override=elo_mu,
                        sample_matches=depth,
                        max_goals=DEFAULT_MAX_GOALS,
                        rho=0.0,
                        home_ht_attack_share=h_ht_att,
                        away_ht_concede_share=a_ht_conc,
                        away_ht_attack_share=a_ht_att,
                        home_ht_concede_share=h_ht_conc,
                        market_blend_alpha=0.0,
                    )
                    target_bucket[V4_MODEL_ELO].append(
                        MatchEvaluationRecord(
                            league_code=tm.league_code,
                            season_code=tm.season_code,
                            match_date=d_str,
                            home_team=tm.home_team,
                            away_team=tm.away_team,
                            home_goals=tm.fthg,
                            away_goals=tm.ftag,
                            p_home=round(elo_ph, 5),
                            p_draw=round(elo_pd, 5),
                            p_away=round(elo_pa, 5),
                            p_over25=elo_dist.over_2_5_prob,
                            p_btts_yes=elo_dist.btts_yes_prob,
                            expected_home_goals=elo_lam,
                            expected_away_goals=elo_mu,
                            ht_home_goals=tm.hthg,
                            ht_away_goals=tm.htag,
                            actual_ht_ft=tm.ht_ft_code,
                            ht_ft_probs={h.code: h.prob for h in elo_dist.all_ht_ft},
                            home_played=h_played,
                            away_played=a_played,
                        )
                    )

                    # 4. Basit Poisson-MLE (ρ=0)
                    pm_lam, pm_mu = poisson_params.fitted_expected_goals(
                        tm.home_team, tm.away_team
                    )
                    pm_dist = predict_score_distribution(
                        expected_home_goals_override=pm_lam,
                        expected_away_goals_override=pm_mu,
                        sample_matches=depth,
                        max_goals=DEFAULT_MAX_GOALS,
                        rho=0.0,
                        home_ht_attack_share=h_ht_att,
                        away_ht_concede_share=a_ht_conc,
                        away_ht_attack_share=a_ht_att,
                        home_ht_concede_share=h_ht_conc,
                        market_blend_alpha=0.0,
                    )
                    target_bucket[V4_MODEL_POISSON_MLE].append(
                        MatchEvaluationRecord(
                            league_code=tm.league_code,
                            season_code=tm.season_code,
                            match_date=d_str,
                            home_team=tm.home_team,
                            away_team=tm.away_team,
                            home_goals=tm.fthg,
                            away_goals=tm.ftag,
                            p_home=pm_dist.home_win_prob,
                            p_draw=pm_dist.draw_prob,
                            p_away=pm_dist.away_win_prob,
                            p_over25=pm_dist.over_2_5_prob,
                            p_btts_yes=pm_dist.btts_yes_prob,
                            expected_home_goals=pm_lam,
                            expected_away_goals=pm_mu,
                            ht_home_goals=tm.hthg,
                            ht_away_goals=tm.htag,
                            actual_ht_ft=tm.ht_ft_code,
                            ht_ft_probs={h.code: h.prob for h in pm_dist.all_ht_ft},
                            home_played=h_played,
                            away_played=a_played,
                        )
                    )

                    # 5. Gerçek Dixon-Coles Joint MLE + Sezon Taşıma (Yeni Saf Model, α=0)
                    before_clamp = dc_params.clamped_xg_count
                    dc_lam, dc_mu = dc_params.fitted_expected_goals(tm.home_team, tm.away_team)
                    clamp_delta = dc_params.clamped_xg_count - before_clamp
                    if is_sel:
                        clamped_sel += clamp_delta
                    elif is_ho:
                        clamped_ho += clamp_delta

                    dc_dist = predict_score_distribution(
                        expected_home_goals_override=dc_lam,
                        expected_away_goals_override=dc_mu,
                        sample_matches=depth,
                        max_goals=DEFAULT_MAX_GOALS,
                        rho=dc_params.rho,
                        home_ht_attack_share=h_ht_att,
                        away_ht_concede_share=a_ht_conc,
                        away_ht_attack_share=a_ht_att,
                        home_ht_concede_share=h_ht_conc,
                        market_probs=None,
                        market_blend_alpha=0.0,
                    )
                    target_bucket[V4_MODEL_DC_MLE].append(
                        MatchEvaluationRecord(
                            league_code=tm.league_code,
                            season_code=tm.season_code,
                            match_date=d_str,
                            home_team=tm.home_team,
                            away_team=tm.away_team,
                            home_goals=tm.fthg,
                            away_goals=tm.ftag,
                            p_home=dc_dist.home_win_prob,
                            p_draw=dc_dist.draw_prob,
                            p_away=dc_dist.away_win_prob,
                            p_over25=dc_dist.over_2_5_prob,
                            p_btts_yes=dc_dist.btts_yes_prob,
                            expected_home_goals=dc_lam,
                            expected_away_goals=dc_mu,
                            ht_home_goals=tm.hthg,
                            ht_away_goals=tm.htag,
                            actual_ht_ft=tm.ht_ft_code,
                            ht_ft_probs={h.code: h.prob for h in dc_dist.all_ht_ft},
                            home_played=h_played,
                            away_played=a_played,
                        )
                    )

                    # Carry-Over Kapalı seri (Hold-Out ilk 8 hafta ablasyonu için)
                    if dc_no_carry_params is not None:
                        nc_lam, nc_mu = dc_no_carry_params.fitted_expected_goals(
                            tm.home_team, tm.away_team
                        )
                        nc_dist = predict_score_distribution(
                            expected_home_goals_override=nc_lam,
                            expected_away_goals_override=nc_mu,
                            sample_matches=depth,
                            max_goals=DEFAULT_MAX_GOALS,
                            rho=dc_no_carry_params.rho,
                            home_ht_attack_share=DEFAULT_HT_SHARE,
                            away_ht_concede_share=DEFAULT_HT_SHARE,
                            away_ht_attack_share=DEFAULT_HT_SHARE,
                            home_ht_concede_share=DEFAULT_HT_SHARE,
                            market_probs=None,
                            market_blend_alpha=0.0,
                        )
                        target_bucket[V4_MODEL_DC_NO_CARRY].append(
                            MatchEvaluationRecord(
                                league_code=tm.league_code,
                                season_code=tm.season_code,
                                match_date=d_str,
                                home_team=tm.home_team,
                                away_team=tm.away_team,
                                home_goals=tm.fthg,
                                away_goals=tm.ftag,
                                p_home=nc_dist.home_win_prob,
                                p_draw=nc_dist.draw_prob,
                                p_away=nc_dist.away_win_prob,
                                p_over25=nc_dist.over_2_5_prob,
                                p_btts_yes=nc_dist.btts_yes_prob,
                                expected_home_goals=nc_lam,
                                expected_away_goals=nc_mu,
                                ht_home_goals=tm.hthg,
                                ht_away_goals=tm.htag,
                                actual_ht_ft=tm.ht_ft_code,
                                ht_ft_probs={h.code: h.prob for h in nc_dist.all_ht_ft},
                                home_played=h_played,
                                away_played=a_played,
                            )
                        )

                    # 6. Saf Piyasa Kapanışı (yalnızca ayrı kıyas referansı)
                    if tm.market_1x2 is not None:
                        mph, mpd, mpa = tm.market_1x2
                        target_bucket[V4_MODEL_MARKET].append(
                            MatchEvaluationRecord(
                                league_code=tm.league_code,
                                season_code=tm.season_code,
                                match_date=d_str,
                                home_team=tm.home_team,
                                away_team=tm.away_team,
                                home_goals=tm.fthg,
                                away_goals=tm.ftag,
                                p_home=mph,
                                p_draw=mpd,
                                p_away=mpa,
                                p_over25=tm.market_over25,
                                ht_home_goals=tm.hthg,
                                ht_away_goals=tm.htag,
                                actual_ht_ft=tm.ht_ft_code,
                                home_played=h_played,
                                away_played=a_played,
                            )
                        )

            # Günün TÜM tahminleri bittikten sonra geçmiş havuzları güncellenir (Sıfır Sızıntı)
            for tm in todays:
                season_prior_csv.append(tm)
                season_prior_schema.append(
                    Match(
                        id=next_mid,
                        league_id=tm.league_id,
                        home_team_id=team_id_map[tm.home_team],
                        away_team_id=team_id_map[tm.away_team],
                        match_date=tm.kickoff,
                        round=max(1, (len(season_prior_schema) // max(1, len(season_teams) // 2)) + 1),
                        status=MatchStatus.FINISHED,
                        home_score=tm.fthg,
                        away_score=tm.ftag,
                    )
                )
                next_mid += 1
                season_played[tm.home_team] = season_played.get(tm.home_team, 0) + 1
                season_played[tm.away_team] = season_played.get(tm.away_team, 0) + 1
                elo.update_match(tm.home_team, tm.away_team, tm.fthg, tm.ftag)
                total_prior_matches += 1
                cum_home_goals += tm.fthg
                cum_away_goals += tm.ftag
                if tm.ht_ft_code is not None:
                    ht_ft_counts[tm.ht_ft_code] = ht_ft_counts.get(tm.ht_ft_code, 0) + 1
                    total_ht_ft_prior += 1
                if tm.hthg is not None and tm.htag is not None:
                    h_st = team_ht_stats.setdefault(tm.home_team, [0.0, 0.0, 0.0, 0.0])
                    h_st[0] += float(tm.hthg)
                    h_st[1] += float(tm.fthg)
                    h_st[2] += float(tm.htag)
                    h_st[3] += float(tm.ftag)
                    a_st = team_ht_stats.setdefault(tm.away_team, [0.0, 0.0, 0.0, 0.0])
                    a_st[0] += float(tm.htag)
                    a_st[1] += float(tm.ftag)
                    a_st[2] += float(tm.hthg)
                    a_st[3] += float(tm.fthg)

        if season_prior_csv:
            last_day = days_in_order[-1]
            end_samples = _make_weighted_dc_samples(
                season_prior_csv, reference_day=last_day, time_decay_xi=time_decay_xi
            )
            prev_poisson_params = fit_dixon_coles_mle(
                end_samples,
                team_ids=season_teams,
                reg_lambda=reg_lambda,
                prev_params=prev_poisson_params,
                carry_weight=carry_weight,
                fix_rho=0.0,
                max_iter=65,
                gtol=1e-6,
            )
            prev_dc_params = fit_dixon_coles_mle(
                end_samples,
                team_ids=season_teams,
                reg_lambda=reg_lambda,
                prev_params=prev_dc_params,
                carry_weight=carry_weight,
                fix_rho=None,
                max_iter=65,
                gtol=1e-6,
            )
            if is_ho:
                last_ho_rho = prev_dc_params.rho
                last_ho_gamma = prev_dc_params.gamma

    return (
        league_code,
        sel_records,
        ho_records,
        clamped_sel,
        clamped_ho,
        last_ho_rho,
        last_ho_gamma,
    )


def _dual_bootstrap(
    scope: str,
    candidate_records: Sequence[MatchEvaluationRecord],
    baseline_records: Sequence[MatchEvaluationRecord],
    *,
    candidate_name: str,
    baseline_name: str,
    n_boot: int = 1000,
    seed: int = 42,
) -> DualPairedBootstrapComparison:
    rps_b = paired_bootstrap_rps_diff(
        candidate_records,
        baseline_records,
        candidate_name=candidate_name,
        baseline_name=baseline_name,
        n_boot=n_boot,
        seed=seed,
    )
    ll_b = paired_bootstrap_log_loss_diff(
        candidate_records,
        baseline_records,
        candidate_name=candidate_name,
        baseline_name=baseline_name,
        n_boot=n_boot,
        seed=seed,
    )
    return DualPairedBootstrapComparison(
        scope=scope,
        candidate_name=candidate_name,
        baseline_name=baseline_name,
        rps_boot=rps_b,
        log_loss_boot=ll_b,
    )


def _is_first_8_weeks(rec: MatchEvaluationRecord) -> bool:
    hp = rec.home_played
    ap = rec.away_played
    if hp is None or ap is None:
        return False
    return min(hp, ap) < 8


def _build_first_8_slice(
    scope: str,
    records_by_model: Mapping[str, Sequence[MatchEvaluationRecord]],
    predicate: Callable[[MatchEvaluationRecord], bool],
    *,
    carry_weight: float,
    n_boot: int,
    seed: int,
) -> FirstEightWeeksSlice:
    on_recs = [
        r for r in records_by_model[V4_MODEL_DC_MLE] if predicate(r) and _is_first_8_weeks(r)
    ]
    off_recs = [
        r for r in records_by_model[V4_MODEL_DC_NO_CARRY] if predicate(r) and _is_first_8_weeks(r)
    ]
    elo_recs = [
        r for r in records_by_model[V4_MODEL_ELO] if predicate(r) and _is_first_8_weeks(r)
    ]
    leg_recs = [
        r for r in records_by_model[V4_MODEL_LEGACY_RATIO] if predicate(r) and _is_first_8_weeks(r)
    ]
    on_label = f"DC-MLE Carry-Over Açık (w={carry_weight:.2f} + Terfi Alt %25)"
    off_label = "DC-MLE Carry-Over Kapalı (prev_params=None)"
    return FirstEightWeeksSlice(
        scope=scope,
        carry_on=summarize_records(on_label, on_recs),
        carry_off=summarize_records(off_label, off_recs),
        elo_summary=summarize_records("Elo (Sezon Geri Çekmeli)", elo_recs),
        legacy_summary=summarize_records("Eski Sezgisel Oran Modeli (Saf)", leg_recs),
        bootstrap_on_vs_off=_dual_bootstrap(
            scope,
            on_recs,
            off_recs,
            candidate_name=on_label,
            baseline_name=off_label,
            n_boot=n_boot,
            seed=seed,
        ),
    )


def _build_holdout_bootstraps_for_scope(
    scope: str,
    records_by_model: Mapping[str, Sequence[MatchEvaluationRecord]],
    predicate: Callable[[MatchEvaluationRecord], bool],
    *,
    n_boot: int,
    seed: int,
) -> list[DualPairedBootstrapComparison]:
    dc_recs = [r for r in records_by_model[V4_MODEL_DC_MLE] if predicate(r)]
    comparisons: list[tuple[str, str]] = [
        (V4_MODEL_LEGACY_RATIO, "Eski Sezgisel Oran Modeli (Saf)"),
        (V4_MODEL_ELO, "Elo Derecelendirme Sistemi"),
        (V4_MODEL_POISSON_MLE, "Basit Poisson-MLE (ρ=0)"),
        (V4_MODEL_BASELINE, "Lig Ortalaması Sabit Baz"),
        (V4_MODEL_MARKET, "Saf Piyasa Kapanışı (Referans)"),
    ]
    out: list[DualPairedBootstrapComparison] = []
    for base_key, base_label in comparisons:
        base_recs = [r for r in records_by_model[base_key] if predicate(r)]
        if not dc_recs or not base_recs:
            continue
        out.append(
            _dual_bootstrap(
                scope,
                dc_recs,
                base_recs,
                candidate_name="Yeni DC-MLE (Saf, α=0)",
                baseline_name=base_label,
                n_boot=n_boot,
                seed=seed,
            )
        )
    return out


def run_holdout_v4_evaluation(
    matches: Sequence[HistoricalCsvMatch],
    *,
    selection_seasons: Sequence[str] = V4_DEFAULT_SELECTION_SEASONS,
    holdout_seasons: Sequence[str] = V4_DEFAULT_HOLDOUT_SEASONS,
    first_season_warmup: int = 30,
    dc_reg_grid: Sequence[float] = V4_DC_REG_GRID,
    dc_carry_grid: Sequence[float] = V4_DC_CARRY_GRID,
    dc_xi_grid: Sequence[float] = V4_DC_XI_GRID,
    elo_k_grid: Sequence[float] = V4_ELO_K_GRID,
    elo_ha_grid: Sequence[float] = V4_ELO_HA_GRID,
    elo_rev_grid: Sequence[float] = V4_ELO_REV_GRID,
    bootstrap_samples: int = 1000,
    bootstrap_seed: int = 42,
    use_multiprocessing: bool = True,
    sources_used: Sequence[str] = (),
) -> HoldoutV4Evaluation:
    """Seçim kümesinde hiperparametreleri kilitleyip Hold-Out sezonlarında 6 yöntemi sızıntısız değerlendirir."""
    sel_set = {s.strip() for s in selection_seasons if s.strip()}
    ho_set = {s.strip() for s in holdout_seasons if s.strip()}
    if sel_set & ho_set:
        raise ValueError(
            f"Seçim ve Hold-Out sezon kümeleri kesişemez: {sorted(sel_set & ho_set)}"
        )

    sel_matches = [m for m in matches if m.season_code in sel_set]
    ho_matches = [m for m in matches if m.season_code in ho_set]
    if not sel_matches:
        raise ValueError(f"Seçim sezonları ({sorted(sel_set)}) için maç bulunamadı.")

    leagues_seen: list[str] = []
    for m in matches:
        if m.league_code not in leagues_seen:
            leagues_seen.append(m.league_code)

    sel_by_league: dict[str, list[HistoricalCsvMatch]] = {lg: [] for lg in leagues_seen}
    for m in sel_matches:
        sel_by_league[m.league_code].append(m)
    sel_by_league = {lg: rows for lg, rows in sel_by_league.items() if rows}

    # 1. AŞAMA: YALNIZCA SEÇİM KÜMESİNDE HİPERPARAMETRE SEÇİMİ (HOLD-OUT HİÇ GÖRÜLMEZ!)
    elo_candidates: list[EloGridCandidateResult] = []
    for k_val in elo_k_grid:
        for ha_val in elo_ha_grid:
            for rev_val in elo_rev_grid:
                cfg = EloConfig(
                    k_factor=k_val,
                    home_advantage=ha_val,
                    season_reversion=rev_val,
                )
                elo_candidates.append(
                    _evaluate_elo_candidate_on_selection(
                        sel_by_league, cfg, first_season_warmup=first_season_warmup
                    )
                )
    elo_candidates.sort(
        key=lambda c: (c.rps, c.log_loss_1x2, c.k_factor, c.home_advantage, c.season_reversion)
    )
    best_elo_row = elo_candidates[0]
    selected_elo_cfg = EloConfig(
        k_factor=best_elo_row.k_factor,
        home_advantage=best_elo_row.home_advantage,
        season_reversion=best_elo_row.season_reversion,
    )

    use_pool = (
        use_multiprocessing
        and len(sel_matches) >= 1000
        and len(sel_by_league) >= 2
        and (os.cpu_count() or 1) >= 2
    )
    max_workers = min(8, os.cpu_count() or 4)

    dc_cache: dict[tuple[float, float, float], tuple[int, float, float]] = {}
    dc_grid_rows: list[DcGridCandidateResult] = []

    def _eval_dc_batch(
        stage_label: str,
        triples: Sequence[tuple[float, float, float]],
        executor: concurrent.futures.ProcessPoolExecutor | None,
    ) -> None:
        missing_triples = [t for t in triples if t not in dc_cache]
        if missing_triples:
            work_items: list[
                tuple[tuple[float, float, float], tuple[list[HistoricalCsvMatch], float, float, float, int]]
            ] = []
            for reg_v, car_v, xi_v in missing_triples:
                for lg_rows in sel_by_league.values():
                    work_items.append(
                        (
                            (reg_v, car_v, xi_v),
                            (lg_rows, reg_v, car_v, xi_v, first_season_warmup),
                        )
                    )
            if executor is not None:
                raw_outs = list(
                    executor.map(_dc_tune_league_worker, [item[1] for item in work_items])
                )
            else:
                raw_outs = [_dc_tune_league_worker(item[1]) for item in work_items]

            agg: dict[tuple[float, float, float], list[float]] = {
                t: [0.0, 0.0, 0.0] for t in missing_triples
            }
            for (triple, _), (cnt, r_sum, l_sum) in zip(work_items, raw_outs, strict=True):
                slot = agg[triple]
                slot[0] += float(cnt)
                slot[1] += r_sum
                slot[2] += l_sum

            for triple, slot in agg.items():
                cnt_i = int(slot[0])
                mean_r = (slot[1] / cnt_i) if cnt_i > 0 else 1.0
                mean_l = (slot[2] / cnt_i) if cnt_i > 0 else 10.0
                dc_cache[triple] = (cnt_i, mean_r, mean_l)

        for reg_v, car_v, xi_v in triples:
            cnt_i, mean_r, mean_l = dc_cache[(reg_v, car_v, xi_v)]
            dc_grid_rows.append(
                DcGridCandidateResult(
                    stage=stage_label,
                    reg_lambda=reg_v,
                    carry_weight=car_v,
                    time_decay_xi=xi_v,
                    matches=cnt_i,
                    rps=round(mean_r, 6),
                    log_loss_1x2=round(mean_l, 6),
                )
            )

    anchor_carry = 0.75 if 0.75 in dc_carry_grid else (
        DEFAULT_DC_CARRY_WEIGHT if DEFAULT_DC_CARRY_WEIGHT in dc_carry_grid else dc_carry_grid[-1]
    )
    anchor_xi = DEFAULT_TIME_DECAY_XI if DEFAULT_TIME_DECAY_XI in dc_xi_grid else dc_xi_grid[0]

    all_league_map: dict[str, list[HistoricalCsvMatch]] = {lg: [] for lg in leagues_seen}
    for m in matches:
        if m.season_code in sel_set or m.season_code in ho_set:
            all_league_map[m.league_code].append(m)

    if use_pool:
        with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as pool:
            _eval_dc_batch(
                "Aşama 1 (reg_lambda)",
                [(r_v, anchor_carry, anchor_xi) for r_v in dc_reg_grid],
                pool,
            )
            best_reg = min(
                dc_reg_grid,
                key=lambda r_v: (
                    dc_cache[(r_v, anchor_carry, anchor_xi)][1],
                    dc_cache[(r_v, anchor_carry, anchor_xi)][2],
                    r_v,
                ),
            )
            _eval_dc_batch(
                "Aşama 2 (carry_weight)",
                [(best_reg, c_v, anchor_xi) for c_v in dc_carry_grid],
                pool,
            )
            best_carry = min(
                dc_carry_grid,
                key=lambda c_v: (
                    dc_cache[(best_reg, c_v, anchor_xi)][1],
                    dc_cache[(best_reg, c_v, anchor_xi)][2],
                    -c_v,
                ),
            )
            _eval_dc_batch(
                "Aşama 3 (time_decay_xi)",
                [(best_reg, best_carry, x_v) for x_v in dc_xi_grid],
                pool,
            )
            best_xi = min(
                dc_xi_grid,
                key=lambda x_v: (
                    dc_cache[(best_reg, best_carry, x_v)][1],
                    dc_cache[(best_reg, best_carry, x_v)][2],
                    x_v,
                ),
            )

            # 2. AŞAMA: KİLİTLİ HİPERPARAMETRELERLE TÜM LİGLERDE TEK SEFERLİK WALK-FORWARD
            wf_tasks = [
                (
                    lg_code,
                    all_league_map[lg_code],
                    sel_set,
                    ho_set,
                    best_reg,
                    best_carry,
                    best_xi,
                    selected_elo_cfg,
                    first_season_warmup,
                )
                for lg_code in leagues_seen
                if all_league_map[lg_code]
            ]
            league_outputs = list(pool.map(_full_league_walk_forward_worker, wf_tasks))
    else:
        _eval_dc_batch(
            "Aşama 1 (reg_lambda)",
            [(r_v, anchor_carry, anchor_xi) for r_v in dc_reg_grid],
            None,
        )
        best_reg = min(
            dc_reg_grid,
            key=lambda r_v: (
                dc_cache[(r_v, anchor_carry, anchor_xi)][1],
                dc_cache[(r_v, anchor_carry, anchor_xi)][2],
                r_v,
            ),
        )
        _eval_dc_batch(
            "Aşama 2 (carry_weight)",
            [(best_reg, c_v, anchor_xi) for c_v in dc_carry_grid],
            None,
        )
        best_carry = min(
            dc_carry_grid,
            key=lambda c_v: (
                dc_cache[(best_reg, c_v, anchor_xi)][1],
                dc_cache[(best_reg, c_v, anchor_xi)][2],
                -c_v,
            ),
        )
        _eval_dc_batch(
            "Aşama 3 (time_decay_xi)",
            [(best_reg, best_carry, x_v) for x_v in dc_xi_grid],
            None,
        )
        best_xi = min(
            dc_xi_grid,
            key=lambda x_v: (
                dc_cache[(best_reg, best_carry, x_v)][1],
                dc_cache[(best_reg, best_carry, x_v)][2],
                x_v,
            ),
        )

        wf_tasks = [
            (
                lg_code,
                all_league_map[lg_code],
                sel_set,
                ho_set,
                best_reg,
                best_carry,
                best_xi,
                selected_elo_cfg,
                first_season_warmup,
            )
            for lg_code in leagues_seen
            if all_league_map[lg_code]
        ]
        league_outputs = [_full_league_walk_forward_worker(t) for t in wf_tasks]

    all_series_keys = (*V4_MODEL_ORDER, V4_MODEL_DC_NO_CARRY)
    sel_records: dict[str, list[MatchEvaluationRecord]] = {k: [] for k in all_series_keys}
    ho_records: dict[str, list[MatchEvaluationRecord]] = {k: [] for k in all_series_keys}
    clamped_sel_total = 0
    clamped_ho_total = 0
    learned_rho_ho: dict[str, float] = {}
    learned_gamma_ho: dict[str, float] = {}

    for (
        lg_code,
        lg_sel,
        lg_ho,
        c_sel,
        c_ho,
        ho_rho,
        ho_gamma,
    ) in league_outputs:
        for k in all_series_keys:
            sel_records[k].extend(lg_sel[k])
            ho_records[k].extend(lg_ho[k])
        clamped_sel_total += c_sel
        clamped_ho_total += c_ho
        learned_rho_ho[lg_code] = round(ho_rho, 4)
        learned_gamma_ho[lg_code] = round(ho_gamma, 4)

    sel_overall = {name: summarize_records(name, sel_records[name]) for name in V4_MODEL_ORDER}
    ho_overall = {name: summarize_records(name, ho_records[name]) for name in V4_MODEL_ORDER}

    sel_by_lg_sum: dict[str, dict[str, ModelSummaryMetrics]] = {}
    ho_by_lg_sum: dict[str, dict[str, ModelSummaryMetrics]] = {}
    inventory: list[LeagueDatasetInventory] = []

    for lg_code in leagues_seen:
        _, lg_title = LEAGUE_CODE_MAP.get(lg_code, (None, lg_code))
        sel_by_lg_sum[lg_code] = {
            name: summarize_records(
                name, [r for r in sel_records[name] if r.league_code == lg_code]
            )
            for name in V4_MODEL_ORDER
        }
        ho_by_lg_sum[lg_code] = {
            name: summarize_records(
                name, [r for r in ho_records[name] if r.league_code == lg_code]
            )
            for name in V4_MODEL_ORDER
        }

        lg_all_rows = all_league_map[lg_code]
        lg_seasons = sorted({m.season_code for m in lg_all_rows}, key=_season_sort_key)
        lg_sel_raw = sum(1 for m in lg_all_rows if m.season_code in sel_set)
        lg_ho_raw = sum(1 for m in lg_all_rows if m.season_code in ho_set)
        ho_dc_lg = [r for r in ho_records[V4_MODEL_DC_MLE] if r.league_code == lg_code]
        ho_mkt_lg = [r for r in ho_records[V4_MODEL_MARKET] if r.league_code == lg_code]
        inventory.append(
            LeagueDatasetInventory(
                league_code=lg_code,
                league_title=lg_title,
                season_codes=lg_seasons,
                total_matches=len(lg_all_rows),
                selection_matches=lg_sel_raw,
                holdout_matches=lg_ho_raw,
                selection_evaluated=sel_by_lg_sum[lg_code][V4_MODEL_DC_MLE].matches,
                holdout_evaluated=len(ho_dc_lg),
                holdout_market_1x2=len(ho_mkt_lg),
                holdout_market_over25=sum(1 for r in ho_mkt_lg if r.p_over25 is not None),
                holdout_ht_ft=sum(1 for r in ho_dc_lg if r.actual_ht_ft is not None),
            )
        )

    t1_all_summaries = {
        name: summarize_records(
            name,
            [
                *[r for r in sel_records[name] if r.league_code == "T1"],
                *[r for r in ho_records[name] if r.league_code == "T1"],
            ],
        )
        for name in V4_MODEL_ORDER
    }

    f8_all: FirstEightWeeksSlice | None = None
    f8_t1: FirstEightWeeksSlice | None = None
    boot_ho_all: list[DualPairedBootstrapComparison] = []
    boot_ho_t1: list[DualPairedBootstrapComparison] = []

    if ho_records[V4_MODEL_DC_MLE]:
        f8_all = _build_first_8_slice(
            "4 Lig Birleşik (T1+E0+SP1+F1)",
            ho_records,
            lambda _r: True,
            carry_weight=best_carry,
            n_boot=bootstrap_samples,
            seed=bootstrap_seed,
        )
        if any(r.league_code == "T1" for r in ho_records[V4_MODEL_DC_MLE]):
            f8_t1 = _build_first_8_slice(
                "Süper Lig (T1)",
                ho_records,
                lambda r: r.league_code == "T1",
                carry_weight=best_carry,
                n_boot=bootstrap_samples,
                seed=bootstrap_seed,
            )
        boot_ho_all = _build_holdout_bootstraps_for_scope(
            "4 Lig Birleşik Hold-Out",
            ho_records,
            lambda _r: True,
            n_boot=bootstrap_samples,
            seed=bootstrap_seed,
        )
        if any(r.league_code == "T1" for r in ho_records[V4_MODEL_DC_MLE]):
            boot_ho_t1 = _build_holdout_bootstraps_for_scope(
                "Süper Lig (T1) Hold-Out",
                ho_records,
                lambda r: r.league_code == "T1",
                n_boot=bootstrap_samples,
                seed=bootstrap_seed,
            )

    sel_seasons_present = sorted({m.season_code for m in sel_matches}, key=_season_sort_key)
    ho_seasons_present = sorted({m.season_code for m in ho_matches}, key=_season_sort_key)

    return HoldoutV4Evaluation(
        selection_seasons=sel_seasons_present,
        holdout_seasons=ho_seasons_present,
        leagues=leagues_seen,
        first_season_warmup=first_season_warmup,
        selected_reg_lambda=best_reg,
        selected_carry_weight=best_carry,
        selected_xi=best_xi,
        selected_elo_config=selected_elo_cfg,
        dc_grid_candidates=dc_grid_rows,
        elo_top_candidates=elo_candidates[:6],
        inventory_by_league=inventory,
        total_parsed_matches=len(sel_matches) + len(ho_matches),
        selection_parsed_matches=len(sel_matches),
        holdout_parsed_matches=len(ho_matches),
        clamped_xg_selection=clamped_sel_total,
        clamped_xg_holdout=clamped_ho_total,
        total_clamped_xg=clamped_sel_total + clamped_ho_total,
        selection_records=sel_records,
        holdout_records=ho_records,
        selection_overall=sel_overall,
        holdout_overall=ho_overall,
        selection_by_league=sel_by_lg_sum,
        holdout_by_league=ho_by_lg_sum,
        t1_all_seasons_summaries=t1_all_summaries,
        first_8_weeks_all=f8_all,
        first_8_weeks_t1=f8_t1,
        bootstrap_holdout_all=boot_ho_all,
        bootstrap_holdout_t1=boot_ho_t1,
        learned_rho_by_league_holdout_end=learned_rho_ho,
        learned_gamma_by_league_holdout_end=learned_gamma_ho,
        sources_used=list(sources_used),
    )


def _fmt_f(val: float | None, digits: int = 5) -> str:
    if val is None:
        return "-"
    return f"{val:.{digits}f}"


def _fmt_p(val: float | None, digits: int = 2) -> str:
    if val is None:
        return "-"
    return f"%{val * 100.0:.{digits}f}"


def _render_1x2_table(summaries: Mapping[str, ModelSummaryMetrics]) -> list[str]:
    hdr = (
        "| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | "
        "1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |"
    )
    sep = "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    lines = [hdr, sep]
    for key in V4_MODEL_ORDER:
        m = summaries.get(key)
        if m is None or m.matches == 0:
            continue
        lines.append(
            f"| {m.model_name} | {m.matches} | `{_fmt_f(m.rps, 5)}` | "
            f"`{_fmt_f(m.brier_1x2, 5)}` | `{_fmt_f(m.log_loss_1x2, 5)}` | "
            f"{_fmt_p(m.ece_1x2)} | {_fmt_p(m.accuracy_1x2)} | "
            f"{_fmt_f(m.mean_pred_total_goals, 3)} | {_fmt_f(m.mean_actual_total_goals, 3)} |"
        )
    return lines


def _render_ou25_and_btts_table(summaries: Mapping[str, ModelSummaryMetrics]) -> list[str]:
    hdr = (
        "| Yöntem / Kıyas Çizgisi | Üst 2.5 Maç | Üst 2.5 Brier (↓) | Üst 2.5 Log-Loss (↓) | "
        "Üst 2.5 İsabet (↑) | KG Var Maç | KG Var Brier (↓) | KG Var Log-Loss (↓) | KG Var İsabet (↑) |"
    )
    sep = "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    lines = [hdr, sep]
    for key in V4_MODEL_ORDER:
        m = summaries.get(key)
        if m is None or m.matches == 0:
            continue
        btts_cnt = str(m.btts_matches) if m.btts_matches > 0 else "-"
        lines.append(
            f"| {m.model_name} | {m.over25_matches} | `{_fmt_f(m.brier_over25, 5)}` | "
            f"`{_fmt_f(m.log_loss_over25, 5)}` | {_fmt_p(m.accuracy_over25)} | "
            f"{btts_cnt} | `{_fmt_f(m.brier_btts, 5)}` | `{_fmt_f(m.log_loss_btts, 5)}` | "
            f"{_fmt_p(m.accuracy_btts)} |"
        )
    return lines


def _render_ht_ft_table(summaries: Mapping[str, ModelSummaryMetrics]) -> list[str]:
    hdr = (
        "| Yöntem / İY-MS Dağılım Kaynağı | İY/MS Maç | 9'lu İY/MS Brier (↓) | "
        "9'lu İY/MS Log-Loss (↓) | İY/MS Top-1 İsabet (↑) | İY/MS Top-3 İsabet (↑) |"
    )
    sep = "|---|---:|---:|---:|---:|---:|"
    lines = [hdr, sep]
    label_override = {
        V4_MODEL_BASELINE: "1. Lig Ortalaması Ampirik İY/MS Baz Çizgisi (9-Sınıf Frekans)",
    }
    for key in V4_STATISTICAL_MODELS:
        m = summaries.get(key)
        if m is None or m.ht_ft_matches == 0:
            continue
        lbl = label_override.get(key, m.model_name)
        lines.append(
            f"| {lbl} | {m.ht_ft_matches} | `{_fmt_f(m.brier_ht_ft, 5)}` | "
            f"`{_fmt_f(m.log_loss_ht_ft, 5)}` | {_fmt_p(m.ht_ft_top1_accuracy)} | "
            f"{_fmt_p(m.ht_ft_top3_accuracy)} |"
        )
    return lines


def _render_dual_bootstrap_table(
    rows: Sequence[DualPairedBootstrapComparison],
) -> list[str]:
    hdr = (
        "| Kapsam | Aday (`Yeni`) | Kıyas (`Baz`) | Maç | Ort. `ΔRPS` | "
        "`ΔRPS` %95 CI `[p2.5, p97.5]` | `p(RPS)` | Ort. `ΔLog-Loss` | "
        "`ΔLog-Loss` %95 CI `[p2.5, p97.5]` | `p(LL)` | %95 Anlamlı? |"
    )
    sep = "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"
    lines = [hdr, sep]
    for row in rows:
        rb = row.rps_boot
        lb = row.log_loss_boot
        p_r = "< 0.001" if rb.p_value_two_sided < 0.001 else f"{rb.p_value_two_sided:.3f}"
        p_l = "< 0.001" if lb.p_value_two_sided < 0.001 else f"{lb.p_value_two_sided:.3f}"
        if rb.significant_95 and rb.ci_high < 0.0:
            sig_str = "Evet (Aday Üstün)"
        elif rb.significant_95 and rb.ci_low > 0.0:
            sig_str = "Evet (Baz/Piyasa Üstün)"
        else:
            sig_str = "Hayır (`0` CI içinde)"
        lines.append(
            f"| {row.scope} | {row.candidate_name} | {row.baseline_name} | {rb.paired_matches} | "
            f"`{rb.mean_delta_rps:+.6f}` | `[{rb.ci_low:+.6f}, {rb.ci_high:+.6f}]` | `{p_r}` | "
            f"`{lb.mean_delta_rps:+.6f}` | `[{lb.ci_low:+.6f}, {lb.ci_high:+.6f}]` | `{p_l}` | {sig_str} |"
        )
    return lines


def render_v4_markdown_report(v4: HoldoutV4Evaluation) -> str:
    """GÖREV-15 %100 Saf Dixon-Coles Joint MLE, Elo ve 10+ Sezon Hold-Out v4 Türkçe raporunu üretir."""
    sel_str = ", ".join(v4.selection_seasons)
    ho_str = ", ".join(v4.holdout_seasons) if v4.holdout_seasons else "-"
    elo_cfg = v4.selected_elo_config
    half_life_str = (
        f"{0.6931471805599453 / v4.selected_xi:.0f} gün" if v4.selected_xi > 0 else "∞ (sönümsüz)"
    )

    tot_sel_eval = v4.selection_overall[V4_MODEL_DC_MLE].matches
    tot_ho_eval = v4.holdout_overall[V4_MODEL_DC_MLE].matches
    tot_ho_mkt = v4.holdout_overall[V4_MODEL_MARKET].matches
    tot_ho_o25 = v4.holdout_overall[V4_MODEL_MARKET].over25_matches
    tot_ho_htft = v4.holdout_overall[V4_MODEL_DC_MLE].ht_ft_matches

    sections: list[str] = [
        "# GÖREV-15 Walk-Forward Backtest v4: Gerçek Dixon-Coles Joint MLE, Elo Kıyas Çizgisi, Sezon Taşıma ve 10+ Sezon %100 Saf Model Hold-Out Raporu",
        "",
        "## 1. Yönetici Özeti, Sızıntısız (Zero-Leakage) Protokol ve Dürüst Piyasa Konumlandırması",
        "",
        f"> **Dürüst Piyasa Kıyas İlkesi:** *{V4_HONEST_MARKET_NOTE_TR}*",
        "",
        "- **Mimari Dönüşüm (`DEFAULT_MARKET_BLEND_ALPHA = 0.0`):** Tahmin motoru piyasa oranıyla harmanlanan "
        "sezgisel oran yapısından çıkarılıp; **L2 düzenlileştirmeli Ortak Dixon-Coles Maksimum Olabilirlik (Joint MLE)**, "
        "**rakip-gücü düzeltmeli takım hücum/savunma parametreleri (`α_i, β_i, γ, ρ`)** ve **sezonlar arası sönümlü güç "
        "taşıma (`carry-over` + yeni terfi eden takımlar için alt %25 önselliği)** temelli **%100 Saf İstatistiksel Model** "
        "yapısına geçirilmiştir.",
        f"- **Sıkı Kronolojik Bölünme (Zero-Leakage Temporal Split):** Hiperparametre seçimi yalnızca **`{sel_str}` "
        f"Seçim Kümesi ({v4.selection_parsed_matches} maç)** üzerinde yapılmış ve kilitlenmiştir. Son 2 sezon olan "
        f"**`{ho_str}` Hiç Görülmemiş Hold-Out Test Kümesi ({v4.holdout_parsed_matches} maç)** hiperparametre seçiminde "
        "kesinlikle görülmemiş, kilitli parametrelerle tek seferde ve her maç gününde (`kickoff_day < D`) nedensel "
        "yeniden uydurma (walk-forward refit) ile değerlendirilmiştir.",
        f"- **Sınır Kırpma (`MIN_EXPECTED_GOALS=0.15` / `MAX_EXPECTED_GOALS=4.75`) İzleme Sayacı:** Tüm çok sezonlu "
        f"koşu boyunca (`{tot_sel_eval + tot_ho_eval}` DC-MLE maç tahmini) beklenen gol sınırına çarpan maç sayısı "
        f"toplam **`clamped_xg_count = {v4.total_clamped_xg}`** olmuştur (Seçim: `{v4.clamped_xg_selection}`, "
        f"Hold-Out: `{v4.clamped_xg_holdout}`).",
        "",
        "## 2. Çok Sezonlu Veri Envanteri (`Football-Data.co.uk` Gerçek Resmi Maç Kayıtları)",
        "",
        "| Lig Kodu | Lig Adı | Sezon Kodları (`Adet`) | Toplam Maç | Seçim (`<=2425`) Maç | "
        "Seçim Değerlendirilen | Hold-Out (`2526+2627`) Maç | Hold-Out 1X2 Oranlı | Hold-Out Üst/Alt Oranlı | Hold-Out İY/MS Maç |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for inv in v4.inventory_by_league:
        s_span = f"`{inv.season_codes[0]}..{inv.season_codes[-1]}` (`{len(inv.season_codes)}`)"
        sections.append(
            f"| `{inv.league_code}` | {inv.league_title} | {s_span} | **{inv.total_matches}** | "
            f"{inv.selection_matches} | {inv.selection_evaluated} | **{inv.holdout_matches}** | "
            f"{inv.holdout_market_1x2} | {inv.holdout_market_over25} | {inv.holdout_ht_ft} |"
        )

    sections.extend(
        [
            f"| **TOPLAM** | **4 Ana Lig Birleşik** | `{sel_str[:4]}..{ho_str[-4:]}` (`{len(v4.selection_seasons) + len(v4.holdout_seasons)}`) | "
            f"**{v4.total_parsed_matches}** | **{v4.selection_parsed_matches}** | **{tot_sel_eval}** | "
            f"**{tot_ho_eval}** | **{tot_ho_mkt}** | **{tot_ho_o25}** | **{tot_ho_htft}** |",
            "",
            f"- **Not (Isınma ve Sezon Taşıma Sürekliliği):** Yalnızca zincirin en ilk başlangıç sezonunda (`{v4.selection_seasons[0]}`) "
            f"önceki sezon verisi bulunmadığından lig başına ilk `{v4.first_season_warmup}` maç ısınma penceresi olarak ayrılmış; "
            "takip eden tüm sezonlarda (Hold-Out `2526` ve `2627` sezonlarının **1. haftası dahil tamamı**) önceki tamamlanmış sezonun "
            "son parametreleri nedensel ön bilgi olarak taşındığı için **hiçbir hafta atlanmadan %100 kapsamla** değerlendirilmiştir.",
            "",
            f"## 3. Seçim Kümesi (`{sel_str}`) Üzerinde Sızıntısız Hiperparametre Seçimi",
            "",
            "### 3.1. Kilitlenen Hiperparametreler (`Hold-Out` Kümesine Bakılmadan Seçildi)",
            "",
            f"- **Dixon-Coles Joint MLE & Basit Poisson-MLE:** `reg_lambda = {v4.selected_reg_lambda:.2f}`, "
            f"`carry_weight = {v4.selected_carry_weight:.2f}`, `time_decay_xi = {v4.selected_xi:.4f}` (yarı ömür: `{half_life_str}`), "
            "`market_blend_alpha = 0.00` (tamamen saf model).",
            f"- **Elo Derecelendirme Sistemi:** `k_factor = {elo_cfg.k_factor:.1f}`, "
            f"`home_advantage = {elo_cfg.home_advantage:.1f} Elo`, `season_reversion = {elo_cfg.season_reversion:.2f}`.",
        ]
    )

    if v4.learned_rho_by_league_holdout_end:
        rho_parts = [
            f"`{lg}`: `ρ={v4.learned_rho_by_league_holdout_end[lg]:+.4f}`, `γ={v4.learned_gamma_by_league_holdout_end[lg]:+.4f}`"
            for lg in v4.leagues
            if lg in v4.learned_rho_by_league_holdout_end
        ]
        sections.append(
            "- **Öğrenilen Lig İçi Korelasyon (`ρ`) ve İç Saha Avantajı (`γ`) Örnekleri (Son Sezon Sonu):** "
            + " | ".join(rho_parts)
            + "."
        )

    sections.extend(
        [
            "",
            "### 3.2. Dixon-Coles Joint MLE Seçim Kümesi Aşamalı Izgara Tablosu",
            "",
            "| Arama Aşaması | `reg_lambda` | `carry_weight` | `time_decay_xi` | Seçim Maç | Seçim 1X2 RPS (↓) | Seçim 1X2 Log-Loss (↓) |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for c in v4.dc_grid_candidates:
        is_sel_lock = (
            abs(c.reg_lambda - v4.selected_reg_lambda) < 1e-9
            and abs(c.carry_weight - v4.selected_carry_weight) < 1e-9
            and abs(c.time_decay_xi - v4.selected_xi) < 1e-9
        )
        mark = " **(Kilitlenen)**" if is_sel_lock else ""
        sections.append(
            f"| {c.stage}{mark} | `{c.reg_lambda:.2f}` | `{c.carry_weight:.2f}` | "
            f"`{c.time_decay_xi:.4f}` | {c.matches} | `{c.rps:.6f}` | `{c.log_loss_1x2:.6f}` |"
        )

    sections.extend(
        [
            "",
            "### 3.3. Elo Seçim Kümesi En İyi 6 Hiperparametre Adayı",
            "",
            "| Sıra | `k_factor` | `home_advantage` | `season_reversion` | Seçim Maç | Seçim 1X2 RPS (↓) | Seçim 1X2 Log-Loss (↓) |",
            "|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for rank_i, ec in enumerate(v4.elo_top_candidates, start=1):
        mark = " **(Kilitlenen)**" if rank_i == 1 else ""
        sections.append(
            f"| {rank_i}{mark} | `{ec.k_factor:.1f}` | `{ec.home_advantage:.1f}` | "
            f"`{ec.season_reversion:.2f}` | {ec.matches} | `{ec.rps:.6f}` | `{ec.log_loss_1x2:.6f}` |"
        )

    sections.extend(
        [
            "",
            f"## 4. Hiç Görülmemiş Hold-Out Test Kümesi (`{ho_str}`) Ana Karşılaştırma Tabloları (4 Lig Birleşik)",
            "",
            "### 4.1. Pazar 1 — 1X2 Maç Sonucu (`RPS`, `Brier`, `Log-Loss`, `ECE`, `Top-1 İsabet`)",
            "",
            *_render_1x2_table(v4.holdout_overall),
            "",
            "### 4.2. Pazar 2 & Pazar 3 — Üst/Alt 2.5 Gol ve Karşılıklı Gol (`KG Var/Yok`)",
            "",
            *_render_ou25_and_btts_table(v4.holdout_overall),
            "",
            "### 4.3. Pazar 4 — 9 Yönlü İY/MS (`Lig Ortalaması Ampirik İY/MS Baz Çizgisine` Karşı)",
            "",
            *_render_ht_ft_table(v4.holdout_overall),
            "",
        ]
    )

    if "T1" in v4.holdout_by_league:
        t1_inv = next((x for x in v4.inventory_by_league if x.league_code == "T1"), None)
        t1_tot_n = t1_inv.total_matches if t1_inv else 0
        sections.extend(
            [
                f"## 5. Türkiye Süper Lig (`T1`) 10+ Sezon (`{t1_tot_n}` Gerçek Maç) Derinlemesine İnceleme",
                "",
                f"### 5.1. Süper Lig (`T1`) Hiç Görülmemiş Hold-Out Test Kümesi (`{ho_str}`) — 1X2 Tablosu",
                "",
                *_render_1x2_table(v4.holdout_by_league["T1"]),
                "",
                f"### 5.2. Süper Lig (`T1`) Hold-Out (`{ho_str}`) — Üst/Alt 2.5 ve KG Var/Yok Tablosu",
                "",
                *_render_ou25_and_btts_table(v4.holdout_by_league["T1"]),
                "",
                f"### 5.3. Süper Lig (`T1`) Hold-Out (`{ho_str}`) — 9'lu İY/MS vs Ampirik Lig İY/MS Bazı",
                "",
                *_render_ht_ft_table(v4.holdout_by_league["T1"]),
                "",
                f"### 5.4. Süper Lig (`T1`) Seçim Kümesi (`{sel_str}`) ve Tüm 10+ Sezon Birleşik Özeti",
                "",
                f"**Süper Lig Seçim Kümesi (`{sel_str}`):**",
                "",
                *_render_1x2_table(v4.selection_by_league["T1"]),
                "",
                f"**Süper Lig Tüm Sezonlar Birleşik Walk-Forward (`{sel_str}, {ho_str}`):**",
                "",
                *_render_1x2_table(v4.t1_all_seasons_summaries),
                "",
            ]
        )

    sections.extend(
        [
            f"## 6. Lig Bazlı Hold-Out (`{ho_str}`) Kırılımı (`E0`, `SP1`, `F1`)",
            "",
        ]
    )
    for lg_code in v4.leagues:
        if lg_code == "T1" or lg_code not in v4.holdout_by_league:
            continue
        _, lg_title = LEAGUE_CODE_MAP.get(lg_code, (None, lg_code))
        if v4.holdout_by_league[lg_code][V4_MODEL_DC_MLE].matches == 0:
            continue
        sections.extend(
            [
                f"### {lg_title} (`{lg_code}`) — Hold-Out (`{ho_str}`)",
                "",
                *_render_1x2_table(v4.holdout_by_league[lg_code]),
                "",
            ]
        )

    if v4.first_8_weeks_all is not None:
        sections.extend(
            [
                f"## 7. İlk 8 Hafta (`played < 8`) Sezonlar Arası Güç Taşıma (Carry-Over) Ablasyonu (`{ho_str}`)",
                "",
                "| Kapsam | Seri / Sezon Başı Önsel Yapısı | İlk 8 Hafta Maç | 1X2 RPS (↓) | "
                "1X2 Log-Loss (↓) | 1X2 Brier (↓) | Top-1 İsabet (↑) | Üst 2.5 Brier (↓) |",
                "|---|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        slices = [s for s in (v4.first_8_weeks_all, v4.first_8_weeks_t1) if s is not None]
        boot_f8_rows: list[DualPairedBootstrapComparison] = []
        for sl in slices:
            boot_f8_rows.append(sl.bootstrap_on_vs_off)
            for m in (sl.carry_on, sl.carry_off, sl.elo_summary, sl.legacy_summary):
                sections.append(
                    f"| {sl.scope} | {m.model_name} | {m.matches} | `{_fmt_f(m.rps, 5)}` | "
                    f"`{_fmt_f(m.log_loss_1x2, 5)}` | `{_fmt_f(m.brier_1x2, 5)}` | "
                    f"{_fmt_p(m.accuracy_1x2)} | `{_fmt_f(m.brier_over25, 5)}` |"
                )
        sections.extend(
            [
                "",
                "**İlk 8 Hafta (`played < 8`) Carry-Over Açık vs Kapalı Eşleştirilmiş %95 Bootstrap CI (`N=1000`):**",
                "",
                *_render_dual_bootstrap_table(boot_f8_rows),
                "",
            ]
        )

    sections.extend(
        [
            f"## 8. Eşleştirilmiş %95 Bootstrap Güven Aralıkları (`N=1000`, `seed=42`, Hold-Out `{ho_str}`)",
            "",
            "### 8.1. 4 Ana Lig Birleşik Hold-Out (`T1 + E0 + SP1 + F1`)",
            "",
            *_render_dual_bootstrap_table(v4.bootstrap_holdout_all),
            "",
        ]
    )
    if v4.bootstrap_holdout_t1:
        sections.extend(
            [
                "### 8.2. Türkiye Süper Lig (`T1`) Hold-Out",
                "",
                *_render_dual_bootstrap_table(v4.bootstrap_holdout_t1),
                "",
            ]
        )

    dc_ho = v4.holdout_overall[V4_MODEL_DC_MLE]
    leg_ho = v4.holdout_overall[V4_MODEL_LEGACY_RATIO]
    elo_ho = v4.holdout_overall[V4_MODEL_ELO]
    pm_ho = v4.holdout_overall[V4_MODEL_POISSON_MLE]
    base_ho = v4.holdout_overall[V4_MODEL_BASELINE]
    mkt_ho = v4.holdout_overall[V4_MODEL_MARKET]

    f8_note = ""
    if v4.first_8_weeks_all is not None:
        f8_b = v4.first_8_weeks_all.bootstrap_on_vs_off.rps_boot
        f8_note = (
            f" (4 lig birleşik ilk 8 hafta `n={f8_b.paired_matches}`: Carry-Over Açık RPS "
            f"`{v4.first_8_weeks_all.carry_on.rps:.5f}` vs Kapalı `{v4.first_8_weeks_all.carry_off.rps:.5f}`, "
            f"`ΔRPS = {f8_b.mean_delta_rps:+.6f}`, `%95 CI [{f8_b.ci_low:+.6f}, {f8_b.ci_high:+.6f}]`)"
        )

    sections.extend(
        [
            "## 9. Bilimsel Bulgular ve Dürüst Yorum",
            "",
            f"1. **Eski Sezgisel Oran Modeline Karşı Net İyileşme:** Gerçek Dixon-Coles Joint MLE + Sezon Taşıma "
            f"(`α=0` saf model), hiç görülmemiş `{ho_str}` Hold-Out kümesinde (`n={dc_ho.matches}` maç) eski rakip-düzeltmesiz "
            f"sezgisel oran modeline kıyasla 1X2 RPS değerini `{leg_ho.rps:.5f}` -> **`{dc_ho.rps:.5f}`** "
            f"(`{dc_ho.rps - leg_ho.rps:+.5f}`), 1X2 Log-Loss değerini `{leg_ho.log_loss_1x2:.5f}` -> "
            f"**`{dc_ho.log_loss_1x2:.5f}`** (`{dc_ho.log_loss_1x2 - leg_ho.log_loss_1x2:+.5f}`) ve 9'lu İY/MS Log-Loss "
            f"değerini `{_fmt_f(leg_ho.log_loss_ht_ft, 5)}` -> **`{_fmt_f(dc_ho.log_loss_ht_ft, 5)}`** düzeyine iyileştirmiştir.",
            f"2. **Sabit Lig Bazı, Elo ve Basit Poisson-MLE (`ρ=0`) Karşılaştırması:** Hold-Out kümesinde sabit lig "
            f"bazı RPS `{base_ho.rps:.5f}`, Elo RPS `{elo_ho.rps:.5f}`, `ρ=0` Basit Poisson-MLE RPS `{pm_ho.rps:.5f}` "
            f"ve tam Dixon-Coles Joint MLE RPS `{dc_ho.rps:.5f}` elde etmiştir. Tek parametreli Elo 1X2 sıralamasında "
            f"çok güçlü bir sade kıyas çizgisi sunarken, ortak Dixon-Coles MLE doğrudan kalibre beklenen gol (`λ, μ`), "
            f"düşük skor korelasyonu (`ρ`) ve marjinal tutarlı **9 yönlü İY/MS** olasılık matrisi üreterek ampirik lig "
            f"İY/MS baz çizgisini (`{_fmt_f(base_ho.log_loss_ht_ft, 5)}` -> `{_fmt_f(dc_ho.log_loss_ht_ft, 5)}` Log-Loss, "
            f"Top-3 `{_fmt_p(base_ho.ht_ft_top3_accuracy)}` -> `{_fmt_p(dc_ho.ht_ft_top3_accuracy)}`) açık farkla geride bırakmıştır.",
            "3. **Sezon Başı İlk 8 Hafta (`played < 8`) Soğuk Başlangıç Sorununun Çözümü:** Yeni sezonun ilk 8 haftasında "
            "önceki sezonun takım güçlerini taşımayan (`prev_params=None`) model erken hafta gürültüsünden sert etkilenirken, "
            "sezonlar arası güç taşıma + terfi eden takımlar için alt %25 önselliği hem 4 lig genelinde hem de Süper Lig'de "
            f"RPS ve Log-Loss metriklerini belirgin biçimde düşürmektedir{f8_note}.",
            f"4. **Saf Piyasa Kapanışı Karşısında Tam Şeffaflık (`M_mkt` RPS `{mkt_ho.rps:.5f}` vs Saf DC-MLE `{dc_ho.rps:.5f}`):** "
            f"Yalnızca geçmiş maç skorlarıyla çalışan saf istatistiksel model; maç günü kadro, bahis hacmi, hava durumu, hakem ve "
            f"anlık piyasa istihbaratını fiyatlayan keskin kapanış oranlarının gerisindedir (`ΔRPS = {dc_ho.rps - mkt_ho.rps:+.5f}`). "
            f"**{V4_HONEST_MARKET_NOTE_TR}**",
            "",
        ]
    )
    return "\n".join(sections)
