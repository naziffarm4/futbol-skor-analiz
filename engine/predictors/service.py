"""Fikstür ve sakatlık verilerinden Prediction ve TeamAnalysis üreten ve kaydeden ana servis."""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from supabase import Client

from engine.config import LeagueId
from engine.db.client import DatabaseConfigError, execute_query, get_supabase_client
from engine.models.schemas import (
    Injury,
    MarketComparison,
    Match,
    MatchStatus,
    Prediction,
    Team,
    TeamAnalysis,
)
from engine.predictors.analyst import generate_match_analysis_texts
from engine.predictors.dc_fit import build_dc_samples_from_matches, fit_dixon_coles_mle
from engine.predictors.poisson import (
    DEFAULT_DIXON_COLES_RHO,
    PoissonPredictionResult,
    _round_basis_points,
    predict_score_distribution,
)
from engine.predictors.ratings import (
    DEFAULT_TIME_DECAY_XI,
    TeamRatingProfile,
    apply_injuries_to_profile,
    build_team_ratings,
    defense_vulnerability_to_rating,
    offense_ratio_to_rating,
)
from engine.scrapers.fixtures import select_next_round
from engine.scrapers.sources.the_odds_api import devig_power, devig_two_way

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class MatchPredictionBundle:
    """Tek bir sıradaki maç için üretilen tahmin, analiz ve ara model çıktıları."""

    match: Match
    prediction: Prediction
    team_analysis: TeamAnalysis
    poisson: PoissonPredictionResult
    home_profile: TeamRatingProfile
    away_profile: TeamRatingProfile


@dataclass(slots=True)
class PredictionServiceResult:
    """Toplu tahmin ve analiz çalıştırmasının çıktısı."""

    persisted: bool
    predictions: list[Prediction] = field(default_factory=list)
    team_analyses: list[TeamAnalysis] = field(default_factory=list)
    bundles: list[MatchPredictionBundle] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "persisted": self.persisted,
            "predictions": [p.to_db_payload() for p in self.predictions],
            "team_analyses": [ta.to_db_payload() for ta in self.team_analyses],
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


_TR_TRANSLATION = str.maketrans("ıİğĞüÜşŞöÖçÇ", "iiggüüssoocc")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _norm_team_name(raw: str) -> str:
    folded = unicodedata.normalize("NFKD", raw.translate(_TR_TRANSLATION)).casefold()
    ascii_only = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return _NON_ALNUM_RE.sub(" ", ascii_only).strip()


def _opt_odd_from_map(probs: Mapping[str, Any], key: str) -> float | None:
    val = probs.get(key)
    if val is None or isinstance(val, bool):
        return None
    fv = float(val)
    return round(fv, 4) if math.isfinite(fv) and fv > 1.0 else None


def _calc_ev(prob: float, odd: float | None) -> float | None:
    return round(prob * odd - 1.0, 4) if odd is not None else None


def _coerce_market_probs_entry(raw_entry: Any) -> dict[str, Any] | None:
    if raw_entry is None:
        return None
    if isinstance(raw_entry, (tuple, list)) and len(raw_entry) >= 3:
        try:
            th, td, ta = float(raw_entry[0]), float(raw_entry[1]), float(raw_entry[2])
        except (TypeError, ValueError):
            return None
        if th > 0.0 and td > 0.0 and ta > 0.0 and math.isfinite(th + td + ta):
            ts = th + td + ta
            return {"p_home": th / ts, "p_draw": td / ts, "p_away": ta / ts, "bookmaker_count": 0}
        return None

    def _read(*keys: str) -> float | None:
        for k in keys:
            val = raw_entry.get(k) if isinstance(raw_entry, Mapping) else getattr(raw_entry, k, None)
            if val is None or isinstance(val, bool):
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            if math.isfinite(fval):
                return fval
        return None

    def _read_odd(*keys: str) -> float | None:
        fval = _read(*keys)
        return round(fval, 4) if fval is not None and fval > 1.0 else None

    def _read_nested_odd(dict_key: str, *subkeys: str) -> float | None:
        nested = (
            raw_entry.get(dict_key)
            if isinstance(raw_entry, Mapping)
            else getattr(raw_entry, dict_key, None)
        )
        if not isinstance(nested, Mapping):
            return None
        for sk in subkeys:
            val = nested.get(sk)
            if val is None or isinstance(val, bool):
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            if math.isfinite(fval) and fval > 1.0:
                return round(fval, 4)
        return None

    oh = _read_odd("odds_home", "odd_home", "home_odd", "ms1", "ms_1") or _read_nested_odd(
        "odds_1x2", "1"
    )
    od = _read_odd("odds_draw", "odd_draw", "draw_odd", "msx", "ms_x") or _read_nested_odd(
        "odds_1x2", "X", "0"
    )
    oa = _read_odd("odds_away", "odd_away", "away_odd", "ms2", "ms_2") or _read_nested_odd(
        "odds_1x2", "2"
    )
    oo = _read_odd("odds_over25", "odd_over25", "over25_odd") or _read_nested_odd(
        "odds_ou25", "Üst", "Over"
    )
    ou = _read_odd("odds_under25", "odd_under25", "under25_odd") or _read_nested_odd(
        "odds_ou25", "Alt", "Under"
    )
    oby = _read_odd("odds_btts_yes", "odd_btts_yes", "btts_yes_odd", "kg_var") or _read_nested_odd(
        "odds_btts", "KG Var", "Var", "Yes"
    )
    obn = _read_odd("odds_btts_no", "odd_btts_no", "btts_no_odd", "kg_yok") or _read_nested_odd(
        "odds_btts", "KG Yok", "Yok", "No"
    )

    ph = _read("p_home", "home_prob", "prob_home")
    pd = _read("p_draw", "draw_prob", "prob_draw")
    pa = _read("p_away", "away_prob", "prob_away")
    if ph is None or pd is None or pa is None:
        if oh is not None and od is not None and oa is not None:
            ph, pd, pa = devig_power((oh, od, oa))
    if ph is None or pd is None or pa is None or ph <= 0.0 or pd <= 0.0 or pa <= 0.0:
        return None

    s = ph + pd + pa
    bm_raw = _read("bookmaker_count", "bookmakers_count")
    bm_count = max(0, int(round(bm_raw))) if bm_raw is not None else (1 if oh is not None else 0)
    out: dict[str, Any] = {
        "p_home": ph / s,
        "p_draw": pd / s,
        "p_away": pa / s,
        "bookmaker_count": bm_count,
    }
    po25 = _read("p_over25", "over_25_prob", "over25_prob", "p_over_2_5")
    if po25 is None and oo is not None and ou is not None:
        ou_probs = devig_two_way(oo, ou)
        if ou_probs is not None:
            po25 = ou_probs[0]
    if po25 is not None and 0.0 < po25 < 1.0:
        out["p_over25"] = po25
        out["p_under25"] = 1.0 - po25
    pbtts = _read("p_btts_yes", "btts_yes_prob")
    if pbtts is not None and 0.0 < pbtts < 1.0:
        out["p_btts_yes"] = pbtts

    for src_k in ("odds_source", "source"):
        raw_src = raw_entry.get(src_k) if isinstance(raw_entry, Mapping) else getattr(raw_entry, src_k, None)
        if isinstance(raw_src, str) and raw_src.strip():
            out["odds_source"] = raw_src.strip()
            break

    mbs_raw = _read("mbs")
    if mbs_raw is not None:
        mbs_int = int(round(mbs_raw))
        if 1 <= mbs_int <= 5:
            out["mbs"] = mbs_int

    for odd_key, odd_val in (
        ("odds_home", oh),
        ("odds_draw", od),
        ("odds_away", oa),
        ("odds_over25", oo),
        ("odds_under25", ou),
        ("odds_btts_yes", oby),
        ("odds_btts_no", obn),
    ):
        if odd_val is not None:
            out[odd_key] = odd_val
    return out


def _resolve_match_market_probs(
    market_odds: Mapping[Any, Any] | None,
    *,
    match: Match,
    resolved_id: int,
    home_name: str,
    away_name: str,
) -> dict[str, Any] | None:
    if not market_odds:
        return None

    nh = _norm_team_name(home_name)
    na = _norm_team_name(away_name)
    ch = home_name.strip().casefold()
    ca = away_name.strip().casefold()

    candidate_keys: list[Any] = [
        (match.home_team_id, match.away_team_id),
    ]
    if match.id is not None:
        candidate_keys.extend([match.id, str(match.id)])
    candidate_keys.extend(
        [
            resolved_id,
            str(resolved_id),
            (home_name, away_name),
            (ch, ca),
            (nh, na),
            f"{nh}|{na}",
            f"{nh}:{na}",
            f"{nh}-{na}",
            f"{nh} vs {na}",
        ]
    )

    for key in candidate_keys:
        if key in market_odds:
            coerced = _coerce_market_probs_entry(market_odds[key])
            if coerced is not None:
                return coerced

    for raw_key, raw_val in market_odds.items():
        if (
            isinstance(raw_key, tuple)
            and len(raw_key) == 2
            and isinstance(raw_key[0], str)
            and isinstance(raw_key[1], str)
            and _norm_team_name(raw_key[0]) == nh
            and _norm_team_name(raw_key[1]) == na
        ):
            coerced = _coerce_market_probs_entry(raw_val)
            if coerced is not None:
                return coerced
    return None


def _resolve_team_names(
    teams: Sequence[Team] | Mapping[int, Team | str] | None,
) -> dict[int, str]:
    if teams is None:
        return {}
    if isinstance(teams, Mapping):
        out: dict[int, str] = {}
        for tid, val in teams.items():
            out[int(tid)] = val.name if isinstance(val, Team) else str(val)
        return out
    return {t.id: t.name for t in teams if t.id is not None}


def _resolve_league_team_metrics(
    team_metrics: Mapping[Any, Any] | None,
    lg_team_ids: set[int],
    team_names: Mapping[int, str],
) -> dict[int, Any] | None:
    if not team_metrics:
        return None
    name_to_id = {
        name.strip().casefold(): tid for tid, name in team_names.items() if tid in lg_team_ids
    }
    resolved: dict[int, Any] = {}
    for raw_key, metric_obj in team_metrics.items():
        if isinstance(raw_key, int) and raw_key in lg_team_ids:
            resolved[raw_key] = metric_obj
        elif isinstance(raw_key, str):
            stripped = raw_key.strip()
            if stripped.isdigit() and int(stripped) in lg_team_ids:
                resolved[int(stripped)] = metric_obj
            else:
                matched_tid = name_to_id.get(stripped.casefold())
                if matched_tid is not None and matched_tid not in resolved:
                    resolved[matched_tid] = metric_obj
    return resolved or None


class PredictionService:
    """Oynanmış maçlar ve sakatlıklardan sıradaki maçların skor tahmin ve analizlerini üretir."""

    def __init__(self, *, supabase_client: Client | None = None) -> None:
        self._explicit_client = supabase_client

    def _resolve_db_client(self, persist: bool) -> Client | None:
        if not persist:
            return None
        if self._explicit_client is not None:
            return self._explicit_client
        try:
            return get_supabase_client(use_service_role=True)
        except DatabaseConfigError:
            logger.info(
                "Supabase yapılandırılmamış; tahmin ve analizler yerel model/dict modunda döndürülecek."
            )
            return None

    def _backfill_missing_match_ids(
        self,
        client: Client,
        league_id: LeagueId,
        scheduled: list[Match],
    ) -> dict[tuple[int, int, int], int]:
        if all(m.id is not None for m in scheduled):
            return {}
        resp = execute_query(
            lambda: client.table("matches")
            .select("id,round,home_team_id,away_team_id")
            .eq("league_id", league_id.value)
            .execute(),
            context=f"select_match_ids:{league_id.value}",
        )
        lookup: dict[tuple[int, int, int], int] = {}
        for row in resp.data or []:
            key = (int(row["round"]), int(row["home_team_id"]), int(row["away_team_id"]))
            lookup[key] = int(row["id"])
        return lookup

    def run(
        self,
        *,
        matches: Sequence[Match] = (),
        played_matches: Sequence[Match] | None = None,
        scheduled_matches: Sequence[Match] | None = None,
        injuries: Sequence[Injury] = (),
        teams: Sequence[Team] | Mapping[int, Team | str] | None = None,
        team_metrics: Mapping[Any, Any] | None = None,
        market_odds: Mapping[Any, Any] | None = None,
        round_filter: int | None = None,
        only_next_round: bool = False,
        persist: bool = False,
        rho: float | None = None,
        time_decay_xi: float | None = None,
        market_blend_alpha: float | None = None,
        calibration_temperature: float = 1.0,
    ) -> PredictionServiceResult:
        """Verilen fikstür ve sakatlıklarla her SCHEDULED maç için Prediction ve TeamAnalysis üretir."""
        finished_list = (
            list(played_matches)
            if played_matches is not None
            else [m for m in matches if m.status == MatchStatus.FINISHED]
        )
        scheduled_list = (
            list(scheduled_matches)
            if scheduled_matches is not None
            else [m for m in matches if m.status == MatchStatus.SCHEDULED]
        )

        if round_filter is not None:
            scheduled_list = [m for m in scheduled_list if m.round == round_filter]

        team_names = _resolve_team_names(teams)
        client = self._resolve_db_client(persist=persist)

        # Lig bazında grupla (her ligin gol ortalaması ve ev avantajı kendi içinde hesaplanır)
        leagues_seen: list[LeagueId] = []
        for m in (*finished_list, *scheduled_list):
            if m.league_id not in leagues_seen:
                leagues_seen.append(m.league_id)

        used_ids = {
            m.id for m in (*finished_list, *scheduled_list) if m.id is not None
        }
        next_local_id = max(used_ids, default=0) + 1

        result = PredictionServiceResult(persisted=client is not None)

        for lid in leagues_seen:
            lg_finished = [m for m in finished_list if m.league_id == lid]
            lg_scheduled = [m for m in scheduled_list if m.league_id == lid]
            if not lg_scheduled:
                continue

            if only_next_round:
                target_round = select_next_round(lg_finished, lg_scheduled)
                lg_scheduled = [m for m in lg_scheduled if m.round == target_round]

            lg_scheduled.sort(key=lambda m: (m.round, m.match_date, m.home_team_id))

            lg_all_matches = [*lg_finished, *lg_scheduled]
            lg_team_ids = {m.home_team_id for m in lg_all_matches} | {
                m.away_team_id for m in lg_all_matches
            }
            lg_injuries = [inj for inj in injuries if inj.team_id in lg_team_ids]
            lg_metrics = _resolve_league_team_metrics(team_metrics, lg_team_ids, team_names)

            effective_xi = DEFAULT_TIME_DECAY_XI if time_decay_xi is None else time_decay_xi
            dc_samples = build_dc_samples_from_matches(lg_finished, time_decay_xi=effective_xi)
            dc_params = fit_dixon_coles_mle(
                dc_samples,
                team_ids=sorted(lg_team_ids),
            )
            profiles = build_team_ratings(
                lg_all_matches,
                lg_injuries,
                team_ids=lg_team_ids,
                team_metrics=lg_metrics,
                time_decay_xi=effective_xi,
            )

            if len(lg_finished) >= 6:
                dc_home_adv = round(math.exp(max(-1.0, min(1.0, dc_params.gamma))), 4)
                for tid, prof in profiles.items():
                    alpha_i = dc_params.attack.get(tid, dc_params.default_attack)
                    beta_i = dc_params.defense.get(tid, dc_params.default_defense)
                    att_ratio = round(math.exp(max(-2.5, min(2.5, alpha_i))), 4)
                    concede_ratio = round(math.exp(max(-2.5, min(2.5, -beta_i))), 4)
                    prof.base_attack = att_ratio
                    prof.home_attack = att_ratio
                    prof.away_attack = att_ratio
                    prof.base_defense = concede_ratio
                    prof.home_defense = concede_ratio
                    prof.away_defense = concede_ratio
                    prof.home_advantage = dc_home_adv
                    prof.base_offense_rating = offense_ratio_to_rating(att_ratio)
                    prof.base_defense_rating = defense_vulnerability_to_rating(concede_ratio)
                    apply_injuries_to_profile(prof, list(prof.injuries))

            effective_rho = (
                float(rho)
                if rho is not None
                else (dc_params.rho if len(lg_finished) >= 20 else DEFAULT_DIXON_COLES_RHO)
            )
            avg_home_dc = round(math.exp(max(-2.0, min(2.0, dc_params.mu0 + dc_params.gamma))), 4)
            avg_away_dc = round(math.exp(max(-2.0, min(2.0, dc_params.mu0))), 4)

            db_id_lookup = (
                self._backfill_missing_match_ids(client, lid, lg_scheduled)
                if client is not None
                else {}
            )

            for match in lg_scheduled:
                resolved_id = match.id
                if resolved_id is None and client is not None:
                    resolved_id = db_id_lookup.get(
                        (match.round, match.home_team_id, match.away_team_id)
                    )
                if resolved_id is None:
                    resolved_id = next_local_id
                    next_local_id += 1

                home_prof = profiles[match.home_team_id]
                away_prof = profiles[match.away_team_id]
                sample_depth = min(home_prof.played, away_prof.played)

                home_name = team_names.get(match.home_team_id, f"Takım #{match.home_team_id}")
                away_name = team_names.get(match.away_team_id, f"Takım #{match.away_team_id}")
                match_market_probs = _resolve_match_market_probs(
                    market_odds,
                    match=match,
                    resolved_id=resolved_id,
                    home_name=home_name,
                    away_name=away_name,
                )

                lam_no_inj, mu_no_inj = dc_params.fitted_expected_goals(
                    match.home_team_id,
                    match.away_team_id,
                    home_attack_mult=1.0,
                    away_defense_mult=1.0,
                    away_attack_mult=1.0,
                    home_defense_mult=1.0,
                )
                shadow_poisson_res = predict_score_distribution(
                    home_attack=home_prof.home_attack,
                    away_defense=away_prof.away_defense,
                    away_attack=away_prof.away_attack,
                    home_defense=home_prof.home_defense,
                    avg_home_goals=avg_home_dc,
                    avg_away_goals=avg_away_dc,
                    expected_home_goals_override=lam_no_inj,
                    expected_away_goals_override=mu_no_inj,
                    sample_matches=sample_depth,
                    rho=effective_rho,
                    home_ht_attack_share=home_prof.first_half_attack_share,
                    away_ht_concede_share=away_prof.first_half_concede_share,
                    away_ht_attack_share=away_prof.first_half_attack_share,
                    home_ht_concede_share=home_prof.first_half_concede_share,
                    market_probs=None,
                    market_blend_alpha=0.0,
                    temperature=calibration_temperature,
                )
                shadow_no_injury: dict[str, float] = {
                    "lambda_home": float(shadow_poisson_res.expected_home_goals),
                    "lambda_away": float(shadow_poisson_res.expected_away_goals),
                    "prob_home_win": float(shadow_poisson_res.home_win_prob),
                    "prob_draw": float(shadow_poisson_res.draw_prob),
                    "prob_away_win": float(shadow_poisson_res.away_win_prob),
                    "prob_over_25": float(shadow_poisson_res.over_25_prob),
                    "prob_btts_yes": float(shadow_poisson_res.btts_yes_prob),
                }

                lam_dc, mu_dc = dc_params.fitted_expected_goals(
                    match.home_team_id,
                    match.away_team_id,
                    home_attack_mult=1.0 - home_prof.injury_attack_degradation,
                    away_defense_mult=1.0 + away_prof.injury_defense_degradation,
                    away_attack_mult=1.0 - away_prof.injury_attack_degradation,
                    home_defense_mult=1.0 + home_prof.injury_defense_degradation,
                )

                poisson_res = predict_score_distribution(
                    home_attack=home_prof.adjusted_home_attack,
                    away_defense=away_prof.adjusted_away_defense,
                    away_attack=away_prof.adjusted_away_attack,
                    home_defense=home_prof.adjusted_home_defense,
                    avg_home_goals=avg_home_dc,
                    avg_away_goals=avg_away_dc,
                    expected_home_goals_override=lam_dc,
                    expected_away_goals_override=mu_dc,
                    sample_matches=sample_depth,
                    rho=effective_rho,
                    home_ht_attack_share=home_prof.first_half_attack_share,
                    away_ht_concede_share=away_prof.first_half_concede_share,
                    away_ht_attack_share=away_prof.first_half_attack_share,
                    home_ht_concede_share=home_prof.first_half_concede_share,
                    market_probs=match_market_probs,
                    market_blend_alpha=market_blend_alpha,
                    temperature=calibration_temperature,
                )

                market_comp: MarketComparison | None = None
                if match_market_probs is not None:
                    bp_mh, bp_md, bp_ma = _round_basis_points(
                        (
                            float(match_market_probs["p_home"]),
                            float(match_market_probs["p_draw"]),
                            float(match_market_probs["p_away"]),
                        ),
                        10000,
                        (0, 1, 2),
                    )
                    m_ph = round(bp_mh / 10000.0, 4)
                    m_pd = round(bp_md / 10000.0, 4)
                    m_pa = round(bp_ma / 10000.0, 4)
                    raw_m_o25 = match_market_probs.get("p_over25")
                    m_po25 = round(float(raw_m_o25), 4) if raw_m_o25 is not None else None
                    bm_count = max(0, int(match_market_probs.get("bookmaker_count", 0)))

                    o_home = _opt_odd_from_map(match_market_probs, "odds_home")
                    o_draw = _opt_odd_from_map(match_market_probs, "odds_draw")
                    o_away = _opt_odd_from_map(match_market_probs, "odds_away")
                    o_over25 = _opt_odd_from_map(match_market_probs, "odds_over25")
                    o_under25 = _opt_odd_from_map(match_market_probs, "odds_under25")
                    o_btts_y = _opt_odd_from_map(match_market_probs, "odds_btts_yes")
                    o_btts_n = _opt_odd_from_map(match_market_probs, "odds_btts_no")
                    raw_src = match_market_probs.get("odds_source")
                    odds_src = str(raw_src).strip() if isinstance(raw_src, str) and raw_src.strip() else None
                    raw_mbs = match_market_probs.get("mbs")
                    mbs_val = (
                        int(raw_mbs)
                        if isinstance(raw_mbs, int)
                        and not isinstance(raw_mbs, bool)
                        and 1 <= raw_mbs <= 5
                        else None
                    )

                    market_comp = MarketComparison(
                        p_home=m_ph,
                        p_draw=m_pd,
                        p_away=m_pa,
                        p_over25=m_po25,
                        bookmaker_count=bm_count,
                        edge_home=round(poisson_res.home_win_prob - m_ph, 4),
                        edge_draw=round(poisson_res.draw_prob - m_pd, 4),
                        edge_away=round(poisson_res.away_win_prob - m_pa, 4),
                        edge_over25=(
                            round(poisson_res.over_25_prob - m_po25, 4)
                            if m_po25 is not None
                            else None
                        ),
                        odds_source=odds_src,
                        mbs=mbs_val,
                        odds_home=o_home,
                        odds_draw=o_draw,
                        odds_away=o_away,
                        odds_over25=o_over25,
                        odds_under25=o_under25,
                        odds_btts_yes=o_btts_y,
                        odds_btts_no=o_btts_n,
                        ev_home=_calc_ev(poisson_res.home_win_prob, o_home),
                        ev_draw=_calc_ev(poisson_res.draw_prob, o_draw),
                        ev_away=_calc_ev(poisson_res.away_win_prob, o_away),
                        ev_over25=_calc_ev(poisson_res.over_25_prob, o_over25),
                        ev_under25=_calc_ev(poisson_res.under_25_prob, o_under25),
                        ev_btts_yes=_calc_ev(poisson_res.btts_yes_prob, o_btts_y),
                        ev_btts_no=_calc_ev(poisson_res.btts_no_prob, o_btts_n),
                    )

                texts = generate_match_analysis_texts(
                    home_name=home_name,
                    away_name=away_name,
                    home_profile=home_prof,
                    away_profile=away_prof,
                    poisson_result=poisson_res,
                    round_number=match.round,
                    market_probs=match_market_probs,
                )

                prediction = Prediction(
                    match_id=resolved_id,
                    predicted_home_score=poisson_res.predicted_home_score,
                    predicted_away_score=poisson_res.predicted_away_score,
                    predicted_ht_home_score=poisson_res.predicted_ht_home_score,
                    predicted_ht_away_score=poisson_res.predicted_ht_away_score,
                    ht_ft_prediction=poisson_res.ht_ft_prediction,
                    top_ht_ft_json=poisson_res.top_ht_ft,
                    all_ht_ft_json=poisson_res.all_ht_ft,
                    confidence_rate=poisson_res.confidence_rate,
                    top_scores_json=poisson_res.top_scores,
                    p_home=poisson_res.home_win_prob,
                    p_draw=poisson_res.draw_prob,
                    p_away=poisson_res.away_win_prob,
                    p_over25=poisson_res.over_25_prob,
                    p_under25=poisson_res.under_25_prob,
                    p_btts_yes=poisson_res.btts_yes_prob,
                    p_btts_no=poisson_res.btts_no_prob,
                    market_blended=poisson_res.market_blended,
                    market_blend_weight=poisson_res.market_blend_weight,
                    market_comparison=market_comp,
                    shadow_no_injury=shadow_no_injury,
                )
                analysis = TeamAnalysis(
                    match_id=resolved_id,
                    match_overview_text=texts.match_overview_text,
                    home_analysis_text=texts.home_analysis_text,
                    away_analysis_text=texts.away_analysis_text,
                    ht_ft_reasoning_text=texts.ht_ft_reasoning_text,
                    home_offense_rating=home_prof.adjusted_offense_rating,
                    home_defense_rating=home_prof.adjusted_defense_rating,
                    away_offense_rating=away_prof.adjusted_offense_rating,
                    away_defense_rating=away_prof.adjusted_defense_rating,
                )

                result.predictions.append(prediction)
                result.team_analyses.append(analysis)
                result.bundles.append(
                    MatchPredictionBundle(
                        match=match,
                        prediction=prediction,
                        team_analysis=analysis,
                        poisson=poisson_res,
                        home_profile=home_prof,
                        away_profile=away_prof,
                    )
                )

        if client is not None and result.predictions:
            pred_payloads = [p.to_db_payload() for p in result.predictions]
            execute_query(
                lambda: client.table("predictions")
                .upsert(pred_payloads, on_conflict="match_id")
                .execute(),
                context="upsert_predictions",
            )
            analysis_payloads = [ta.to_db_payload() for ta in result.team_analyses]
            execute_query(
                lambda: client.table("team_analyses")
                .upsert(analysis_payloads, on_conflict="match_id")
                .execute(),
                context="upsert_team_analyses",
            )

        return result


def run_prediction_pipeline(
    *,
    matches: Sequence[Match] = (),
    played_matches: Sequence[Match] | None = None,
    scheduled_matches: Sequence[Match] | None = None,
    injuries: Sequence[Injury] = (),
    teams: Sequence[Team] | Mapping[int, Team | str] | None = None,
    team_metrics: Mapping[Any, Any] | None = None,
    market_odds: Mapping[Any, Any] | None = None,
    round_filter: int | None = None,
    only_next_round: bool = False,
    persist: bool = False,
    as_dict: bool = False,
    time_decay_xi: float | None = None,
    market_blend_alpha: float | None = None,
    calibration_temperature: float = 1.0,
) -> PredictionServiceResult | dict[str, Any]:
    """Tek çağrımlık tahmin ve analiz orkestratör fonksiyonu."""
    service = PredictionService()
    res = service.run(
        matches=matches,
        played_matches=played_matches,
        scheduled_matches=scheduled_matches,
        injuries=injuries,
        teams=teams,
        team_metrics=team_metrics,
        market_odds=market_odds,
        round_filter=round_filter,
        only_next_round=only_next_round,
        persist=persist,
        time_decay_xi=time_decay_xi,
        market_blend_alpha=market_blend_alpha,
        calibration_temperature=calibration_temperature,
    )
    return res.to_dict() if as_dict else res
