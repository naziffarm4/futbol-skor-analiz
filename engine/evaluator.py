"""Prospektif (ileri-yönlü) maç sonuçlandırma ve canlı performans karnesi (track_record.json) modülü."""

from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from engine.backtest.metrics import (
    binary_brier_score,
    is_1x2_hit,
    multiclass_brier_score,
    multiclass_log_loss,
    ranked_probability_score,
)
from engine.calibration import resolve_calibration_state
from engine.config import DEFAULT_SEASON, LEAGUES
from engine.coupons import summarize_coupon_bankroll
from engine.ledger import (
    CURRENT_MODEL_VERSION,
    DEFAULT_PARAMS_SNAPSHOT,
    _write_jsonl_atomic,
    canonical_match_key,
    canonical_team_slug,
    load_ledger_records,
    parse_utc_datetime,
    rechain_records_preserving_legacy,
    seal_new_ledger_records,
)
from engine.models.schemas import Match, MatchStatus

_LEAGUE_NAMES: dict[str, str] = {lid.value: meta.name for lid, meta in LEAGUES.items()}
_CANONICAL_LEAGUE_ORDER: tuple[str, ...] = tuple(lid.value for lid in LEAGUES)
_MAX_FALLBACK_DATE_SHIFT_DAYS = 4
_RECENT_SETTLED_LIMIT = 15
_MIN_SIGNIFICANT_SAMPLES = 30
_FIXED_BINARY_BASELINE_PROB = 0.50


@dataclass(frozen=True, slots=True)
class _FinishedFixture:
    match_key: str
    league_id: str
    season: str
    canon_home: str
    canon_away: str
    kickoff_dt: datetime
    home_score: int
    away_score: int
    ht_home_score: int | None
    ht_away_score: int | None


def _outcome_code(home_goals: int, away_goals: int) -> str:
    if home_goals > away_goals:
        return "1"
    if home_goals == away_goals:
        return "X"
    return "2"


def _predicted_1x2_code(p_home: float, p_draw: float, p_away: float) -> str:
    best_code = "1"
    best_prob = p_home
    if p_draw > best_prob:
        best_code = "X"
        best_prob = p_draw
    if p_away > best_prob:
        best_code = "2"
    return best_code


def _extract_name(raw: Any) -> str:
    if isinstance(raw, Mapping):
        return str(raw.get("name") or "").strip()
    return str(raw or "").strip()


def _normalize_finished_matches(
    finished_matches: Sequence[Any],
    *,
    teams_by_id: Mapping[int, str] | None = None,
    season_by_league: Mapping[str, str] | None = None,
) -> list[_FinishedFixture]:
    items: list[_FinishedFixture] = []
    team_map = teams_by_id or {}
    season_map = season_by_league or {}

    for raw in finished_matches:
        if isinstance(raw, Match):
            if raw.status != MatchStatus.FINISHED or raw.home_score is None or raw.away_score is None:
                continue
            league_id = raw.league_id.value
            season = str(season_map.get(league_id) or DEFAULT_SEASON).strip()
            home_name = str(team_map.get(raw.home_team_id, "")).strip()
            away_name = str(team_map.get(raw.away_team_id, "")).strip()
            if not home_name or not away_name:
                continue
            kickoff_dt = parse_utc_datetime(raw.match_date)
            hs = int(raw.home_score)
            as_ = int(raw.away_score)
            hth = raw.ht_home_score
            hta = raw.ht_away_score
        elif isinstance(raw, Mapping):
            status = str(raw.get("status", "FINISHED")).strip().upper()
            if status != "FINISHED":
                continue
            if raw.get("home_score") is None or raw.get("away_score") is None:
                continue
            league_id = str(raw.get("league_id", "")).strip()
            season = str(
                raw.get("season") or season_map.get(league_id) or DEFAULT_SEASON
            ).strip()
            home_raw = raw.get("home_team") if raw.get("home_team") is not None else raw.get("home_name")
            away_raw = raw.get("away_team") if raw.get("away_team") is not None else raw.get("away_name")
            home_name = _extract_name(home_raw)
            away_name = _extract_name(away_raw)
            raw_date = raw.get("match_date")
            if not league_id or not home_name or not away_name or raw_date is None:
                continue
            try:
                kickoff_dt = parse_utc_datetime(raw_date)
            except (TypeError, ValueError):
                continue
            hs = int(raw["home_score"])
            as_ = int(raw["away_score"])
            hth = int(raw["ht_home_score"]) if raw.get("ht_home_score") is not None else None
            hta = int(raw["ht_away_score"]) if raw.get("ht_away_score") is not None else None
        else:
            continue

        c_home = canonical_team_slug(home_name)
        c_away = canonical_team_slug(away_name)
        m_key = canonical_match_key(league_id, season, home_name, away_name, kickoff_dt)
        items.append(
            _FinishedFixture(
                match_key=m_key,
                league_id=league_id.lower(),
                season=season,
                canon_home=c_home,
                canon_away=c_away,
                kickoff_dt=kickoff_dt,
                home_score=hs,
                away_score=as_,
                ht_home_score=hth,
                ht_away_score=hta,
            )
        )
    return items


def _extract_top_ht_ft_codes(rec: Mapping[str, Any] | None) -> list[str]:
    if rec is None:
        return []
    existing_codes = rec.get("top_ht_ft_codes")
    if isinstance(existing_codes, Sequence) and not isinstance(existing_codes, (str, bytes)):
        cleaned = [str(c).strip() for c in existing_codes if str(c).strip()]
        if cleaned:
            return cleaned[:3]
    raw_ht_ft = rec.get("all_ht_ft_json") or rec.get("top_ht_ft_json") or []
    valid_ht_ft = [
        item for item in raw_ht_ft if isinstance(item, Mapping) and item.get("code")
    ]
    sorted_ht_ft = sorted(valid_ht_ft, key=lambda x: -float(x.get("prob", 0.0)))
    return [str(x["code"]) for x in sorted_ht_ft[:3]]


def _compute_ht_ft_eval(
    hth: int | None,
    hta: int | None,
    hs: int,
    as_: int,
    actual_1x2: str,
    rec: Mapping[str, Any],
) -> tuple[int | None, int | None, str | None, bool | None, bool | None, float | None]:
    if hth is not None and hta is not None and 0 <= hth <= hs and 0 <= hta <= as_:
        actual_ht_ft = f"{_outcome_code(hth, hta)}/{actual_1x2}"
        raw_ht_ft = rec.get("all_ht_ft_json") or rec.get("top_ht_ft_json") or []
        valid_ht_ft = [
            item for item in raw_ht_ft if isinstance(item, Mapping) and item.get("code")
        ]
        sorted_ht_ft = sorted(valid_ht_ft, key=lambda x: -float(x.get("prob", 0.0)))
        pred_ht_ft_str = str(
            rec.get("ht_ft_prediction") or rec.get("predicted_ht_ft") or ""
        ).strip()
        top1_code = (
            pred_ht_ft_str
            if pred_ht_ft_str
            else (str(sorted_ht_ft[0]["code"]) if sorted_ht_ft else "X/X")
        )
        top3_codes = (
            [str(x["code"]) for x in sorted_ht_ft[:3]] if sorted_ht_ft else [top1_code]
        )
        hit_ht_ft_top1 = actual_ht_ft == top1_code
        hit_ht_ft_top3 = actual_ht_ft in top3_codes
        if valid_ht_ft:
            actual_ht_ft_prob = next(
                (
                    float(x["prob"])
                    for x in valid_ht_ft
                    if str(x.get("code")) == actual_ht_ft
                ),
                1e-6,
            )
            log_loss_ht_ft: float | None = round(
                -math.log(max(1e-6, min(1.0, actual_ht_ft_prob))), 6
            )
        else:
            log_loss_ht_ft = None
        return hth, hta, actual_ht_ft, hit_ht_ft_top1, hit_ht_ft_top3, log_loss_ht_ft
    return None, None, None, None, None, None


def settle_finished_matches(
    ledger_records: Sequence[Mapping[str, Any]],
    finished_matches: Sequence[Any],
    settled_path: Path,
    *,
    teams_by_id: Mapping[int, str] | None = None,
    season_by_league: Mapping[str, str] | None = None,
    now_utc: datetime | None = None,
) -> list[dict[str, Any]]:
    """Maç öncesi dondurulmuş tahminleri biten maç sonuçlarıyla eşleştirip append-only sonuçlandırır."""
    target = Path(settled_path)
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    existing_settled = load_ledger_records(target)
    settled_pairs: set[tuple[str, str]] = {
        (
            str(r.get("match_key", "")).strip(),
            str(r.get("model_version") or CURRENT_MODEL_VERSION).strip(),
        )
        for r in existing_settled
        if str(r.get("match_key", "")).strip()
    }

    normalized_finished = _normalize_finished_matches(
        finished_matches,
        teams_by_id=teams_by_id,
        season_by_league=season_by_league,
    )
    by_exact_key: dict[str, _FinishedFixture] = {fx.match_key: fx for fx in normalized_finished}
    by_pair: dict[tuple[str, str, str, str], list[_FinishedFixture]] = {}
    for fx in normalized_finished:
        by_pair.setdefault((fx.league_id, fx.season, fx.canon_home, fx.canon_away), []).append(fx)

    ledger_by_pair: dict[tuple[str, str], Mapping[str, Any]] = {
        (
            str(r.get("match_key", "")).strip(),
            str(r.get("model_version") or CURRENT_MODEL_VERSION).strip(),
        ): r
        for r in ledger_records
        if str(r.get("match_key", "")).strip()
    }

    def _find_matching_fixture(rec_map: Mapping[str, Any], m_key_str: str) -> _FinishedFixture | None:
        try:
            f_dt = parse_utc_datetime(rec_map["frozen_at"])
            k_dt = parse_utc_datetime(rec_map["kickoff_utc"])
        except (KeyError, TypeError, ValueError):
            return None
        if f_dt >= k_dt:
            return None
        fx = by_exact_key.get(m_key_str)
        if fx is not None and f_dt >= fx.kickoff_dt:
            fx = None
        if fx is None:
            lg_id = str(rec_map.get("league_id", "")).strip().lower()
            seas = str(rec_map.get("season", "")).strip()
            c_home = str(rec_map.get("canon_home") or canonical_team_slug(str(rec_map.get("home_team", ""))))
            c_away = str(rec_map.get("canon_away") or canonical_team_slug(str(rec_map.get("away_team", ""))))
            cands = [
                cand
                for cand in by_pair.get((lg_id, seas, c_home, c_away), ())
                if abs((cand.kickoff_dt.date() - k_dt.date()).days) <= _MAX_FALLBACK_DATE_SHIFT_DAYS
                and f_dt < cand.kickoff_dt
            ]
            if cands:
                fx = min(cands, key=lambda c: abs((c.kickoff_dt - k_dt).total_seconds()))
        return fx

    ht_backfilled = False
    first_backfilled_idx: int | None = None
    for idx_exist, exist_rec in enumerate(existing_settled):
        if exist_rec.get("actual_ht_ft") is not None:
            continue
        em_key = str(exist_rec.get("match_key", "")).strip()
        em_ver = str(exist_rec.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if not em_key:
            continue
        source_rec = ledger_by_pair.get((em_key, em_ver), exist_rec)
        fx_ht = _find_matching_fixture(source_rec, em_key)
        if fx_ht is None or fx_ht.ht_home_score is None or fx_ht.ht_away_score is None:
            continue
        try:
            e_hs = int(exist_rec["home_score"])
            e_as = int(exist_rec["away_score"])
        except (KeyError, TypeError, ValueError):
            continue
        if fx_ht.home_score != e_hs or fx_ht.away_score != e_as:
            continue
        e_actual_1x2 = str(exist_rec.get("actual_1x2") or _outcome_code(e_hs, e_as))
        hth_b, hta_b, act_ht_ft_b, hit_t1_b, hit_t3_b, ll_ht_ft_b = _compute_ht_ft_eval(
            fx_ht.ht_home_score, fx_ht.ht_away_score, e_hs, e_as, e_actual_1x2, source_rec
        )
        if act_ht_ft_b is not None:
            exist_rec["ht_home_score"] = hth_b
            exist_rec["ht_away_score"] = hta_b
            exist_rec["actual_ht_ft"] = act_ht_ft_b
            exist_rec["hit_ht_ft_top1"] = hit_t1_b
            exist_rec["hit_ht_ft_top3"] = hit_t3_b
            exist_rec["log_loss_ht_ft"] = ll_ht_ft_b
            if not exist_rec.get("top_ht_ft_codes"):
                exist_rec["top_ht_ft_codes"] = _extract_top_ht_ft_codes(source_rec)
            ht_backfilled = True
            if first_backfilled_idx is None:
                first_backfilled_idx = idx_exist

    newly_settled: list[dict[str, Any]] = []

    for rec in ledger_records:
        m_key = str(rec.get("match_key", "")).strip()
        m_ver = str(rec.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if not m_key or (m_key, m_ver) in settled_pairs:
            continue

        try:
            frozen_dt = parse_utc_datetime(rec["frozen_at"])
        except (KeyError, TypeError, ValueError):
            continue

        matched = _find_matching_fixture(rec, m_key)
        if matched is None:
            continue

        hs = matched.home_score
        as_ = matched.away_score
        p_home = float(rec.get("p_home", 0.0))
        p_draw = float(rec.get("p_draw", 0.0))
        p_away = float(rec.get("p_away", 0.0))
        p_over25 = float(rec.get("p_over25", 0.0))
        p_btts_yes = float(rec.get("p_btts_yes", 0.0))

        rps_1x2 = round(ranked_probability_score(p_home, p_draw, p_away, hs, as_), 6)
        brier_1x2 = round(multiclass_brier_score(p_home, p_draw, p_away, hs, as_), 6)
        log_loss_1x2 = round(multiclass_log_loss(p_home, p_draw, p_away, hs, as_), 6)
        hit_1x2 = bool(is_1x2_hit(p_home, p_draw, p_away, hs, as_))
        predicted_1x2 = _predicted_1x2_code(p_home, p_draw, p_away)
        actual_1x2 = _outcome_code(hs, as_)

        actual_over25 = (hs + as_) >= 3
        predicted_over25 = p_over25 >= 0.5
        hit_over25 = predicted_over25 == actual_over25
        brier_over25 = round(binary_brier_score(p_over25, actual_over25), 6)

        actual_btts = hs > 0 and as_ > 0
        predicted_btts = p_btts_yes >= 0.5
        hit_btts = predicted_btts == actual_btts
        brier_btts = round(binary_brier_score(p_btts_yes, actual_btts), 6)

        predicted_score = str(
            rec.get("predicted_score")
            or f"{int(rec.get('predicted_home_score', 0))}-{int(rec.get('predicted_away_score', 0))}"
        )
        actual_score = f"{hs}-{as_}"
        hit_exact_score = predicted_score == actual_score

        hth, hta, actual_ht_ft, hit_ht_ft_top1, hit_ht_ft_top3, log_loss_ht_ft = (
            _compute_ht_ft_eval(
                matched.ht_home_score, matched.ht_away_score, hs, as_, actual_1x2, rec
            )
        )

        mc = rec.get("market_comparison")
        market_rps_1x2: float | None = None
        market_brier_1x2: float | None = None
        market_log_loss_1x2: float | None = None
        market_hit_1x2: bool | None = None
        if (
            isinstance(mc, Mapping)
            and mc.get("p_home") is not None
            and mc.get("p_draw") is not None
            and mc.get("p_away") is not None
        ):
            mp_h = float(mc["p_home"])
            mp_d = float(mc["p_draw"])
            mp_a = float(mc["p_away"])
            market_rps_1x2 = round(ranked_probability_score(mp_h, mp_d, mp_a, hs, as_), 6)
            market_brier_1x2 = round(multiclass_brier_score(mp_h, mp_d, mp_a, hs, as_), 6)
            market_log_loss_1x2 = round(multiclass_log_loss(mp_h, mp_d, mp_a, hs, as_), 6)
            market_hit_1x2 = bool(is_1x2_hit(mp_h, mp_d, mp_a, hs, as_))

        raw_shadow = rec.get("shadow_no_injury")
        shadow_no_injury: dict[str, float] | None = None
        shadow_rps: float | None = None
        shadow_log_loss: float | None = None
        shadow_brier_1x2: float | None = None
        if (
            isinstance(raw_shadow, Mapping)
            and raw_shadow.get("prob_home_win") is not None
            and raw_shadow.get("prob_draw") is not None
            and raw_shadow.get("prob_away_win") is not None
        ):
            sp_h = float(raw_shadow["prob_home_win"])
            sp_d = float(raw_shadow["prob_draw"])
            sp_a = float(raw_shadow["prob_away_win"])
            shadow_no_injury = {
                str(k): float(v)
                for k, v in raw_shadow.items()
                if v is not None and not isinstance(v, bool)
            }
            shadow_rps = round(ranked_probability_score(sp_h, sp_d, sp_a, hs, as_), 6)
            shadow_log_loss = round(multiclass_log_loss(sp_h, sp_d, sp_a, hs, as_), 6)
            shadow_brier_1x2 = round(multiclass_brier_score(sp_h, sp_d, sp_a, hs, as_), 6)

        lg_id_str = str(rec.get("league_id", matched.league_id))
        settled_entry: dict[str, Any] = {
            "match_key": m_key,
            "league_id": lg_id_str,
            "league_name": str(
                rec.get("league_name") or _LEAGUE_NAMES.get(lg_id_str, lg_id_str)
            ),
            "season": str(rec.get("season", matched.season)),
            "round": int(rec.get("round") or 0),
            "home_team": str(rec.get("home_team", "")),
            "away_team": str(rec.get("away_team", "")),
            "kickoff_utc": str(rec.get("kickoff_utc", matched.kickoff_dt.isoformat())),
            "frozen_at": str(rec.get("frozen_at", frozen_dt.isoformat())),
            "settled_at": now.isoformat(),
            "model_version": m_ver,
            "predicted_score": predicted_score,
            "actual_score": actual_score,
            "home_score": hs,
            "away_score": as_,
            "ht_home_score": hth,
            "ht_away_score": hta,
            "predicted_ht_ft": str(rec.get("ht_ft_prediction", "X/X")),
            "top_ht_ft_codes": _extract_top_ht_ft_codes(rec),
            "actual_ht_ft": actual_ht_ft,
            "predicted_1x2": predicted_1x2,
            "actual_1x2": actual_1x2,
            "p_home": p_home,
            "p_draw": p_draw,
            "p_away": p_away,
            "p_over25": p_over25,
            "p_btts_yes": p_btts_yes,
            "rps_1x2": rps_1x2,
            "brier_1x2": brier_1x2,
            "log_loss_1x2": log_loss_1x2,
            "hit_1x2": hit_1x2,
            "actual_over25": actual_over25,
            "predicted_over25": predicted_over25,
            "hit_over25": hit_over25,
            "brier_over25": brier_over25,
            "actual_btts": actual_btts,
            "predicted_btts": predicted_btts,
            "hit_btts": hit_btts,
            "brier_btts": brier_btts,
            "hit_exact_score": hit_exact_score,
            "hit_ht_ft_top1": hit_ht_ft_top1,
            "hit_ht_ft_top3": hit_ht_ft_top3,
            "log_loss_ht_ft": log_loss_ht_ft,
            "market_rps_1x2": market_rps_1x2,
            "market_brier_1x2": market_brier_1x2,
            "market_log_loss_1x2": market_log_loss_1x2,
            "market_hit_1x2": market_hit_1x2,
            "shadow_no_injury": shadow_no_injury,
            "shadow_rps": shadow_rps,
            "shadow_log_loss": shadow_log_loss,
            "shadow_brier_1x2": shadow_brier_1x2,
        }
        settled_pairs.add((m_key, m_ver))
        newly_settled.append(settled_entry)

    target.parent.mkdir(parents=True, exist_ok=True)
    if ht_backfilled:
        existing_settled = rechain_records_preserving_legacy(
            existing_settled,
            start_index=first_backfilled_idx or 0,
        )
        newly_settled = seal_new_ledger_records(existing_settled, newly_settled)
        all_settled = existing_settled + newly_settled
        _write_jsonl_atomic(target, all_settled)
    elif newly_settled:
        newly_settled = seal_new_ledger_records(existing_settled, newly_settled)
        all_settled = existing_settled + newly_settled
        with target.open("a", encoding="utf-8") as handle:
            for item in newly_settled:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    else:
        all_settled = existing_settled
        if not target.exists():
            target.touch()

    return all_settled


def _deduplicate_by_match_key(
    records: Sequence[Mapping[str, Any]],
    *,
    model_version: str,
    sort_field: str,
) -> list[dict[str, Any]]:
    by_key: dict[str, dict[str, Any]] = {}
    for raw in records:
        ver = str(raw.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if ver != model_version:
            continue
        m_key = str(raw.get("match_key", "")).strip()
        if not m_key:
            continue
        rec_dict = dict(raw)
        existing = by_key.get(m_key)
        if existing is None:
            by_key[m_key] = rec_dict
            continue
        cand_ts = str(rec_dict.get(sort_field) or "")
        exist_ts = str(existing.get(sort_field) or "")
        if cand_ts and (not exist_ts or cand_ts < exist_ts):
            by_key[m_key] = rec_dict
    return list(by_key.values())


def _summarize_slice(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    ht_rows = [r for r in rows if r.get("actual_ht_ft") is not None]
    ht_n = len(ht_rows)

    hit_1x2_cnt = sum(1 for r in rows if bool(r.get("hit_1x2")))
    hit_o25_cnt = sum(1 for r in rows if bool(r.get("hit_over25")))
    hit_btts_cnt = sum(1 for r in rows if bool(r.get("hit_btts")))
    exact_cnt = sum(1 for r in rows if bool(r.get("hit_exact_score")))
    ht_t1_cnt = sum(1 for r in ht_rows if bool(r.get("hit_ht_ft_top1")))
    ht_t3_cnt = sum(1 for r in ht_rows if bool(r.get("hit_ht_ft_top3")))

    return {
        "matches_count": n,
        "ht_matches_count": ht_n,
        "hit_1x2_count": hit_1x2_cnt,
        "hit_1x2_rate": round(hit_1x2_cnt / n, 4) if n > 0 else None,
        "rps_1x2": round(sum(float(r.get("rps_1x2", 0.0)) for r in rows) / n, 4) if n > 0 else None,
        "brier_1x2": (
            round(sum(float(r.get("brier_1x2", 0.0)) for r in rows) / n, 4) if n > 0 else None
        ),
        "log_loss_1x2": (
            round(sum(float(r.get("log_loss_1x2", 0.0)) for r in rows) / n, 4) if n > 0 else None
        ),
        "hit_over25_count": hit_o25_cnt,
        "hit_over25_rate": round(hit_o25_cnt / n, 4) if n > 0 else None,
        "brier_over25": (
            round(sum(float(r.get("brier_over25", 0.0)) for r in rows) / n, 4) if n > 0 else None
        ),
        "hit_btts_count": hit_btts_cnt,
        "hit_btts_rate": round(hit_btts_cnt / n, 4) if n > 0 else None,
        "hit_ht_ft_top1_count": ht_t1_cnt,
        "hit_ht_ft_top1_rate": round(ht_t1_cnt / ht_n, 4) if ht_n > 0 else None,
        "hit_ht_ft_top3_count": ht_t3_cnt,
        "hit_ht_ft_top3_rate": round(ht_t3_cnt / ht_n, 4) if ht_n > 0 else None,
        "log_loss_ht_ft": (
            round(sum(float(r.get("log_loss_ht_ft", 0.0)) for r in ht_rows) / ht_n, 4)
            if ht_n > 0
            else None
        ),
        "exact_score_count": exact_cnt,
        "exact_score_rate": round(exact_cnt / n, 4) if n > 0 else None,
    }


def _summarize_vs_market(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    paired = [r for r in rows if r.get("market_rps_1x2") is not None]
    m = len(paired)
    if m == 0:
        return {
            "matches_count": 0,
            "model_rps_1x2": None,
            "market_rps_1x2": None,
            "rps_delta": None,
            "model_brier_1x2": None,
            "market_brier_1x2": None,
            "model_log_loss_1x2": None,
            "market_log_loss_1x2": None,
            "model_hit_1x2_rate": None,
            "market_hit_1x2_rate": None,
        }

    mean_model_rps = sum(float(r.get("rps_1x2", 0.0)) for r in paired) / m
    mean_market_rps = sum(float(r.get("market_rps_1x2", 0.0)) for r in paired) / m
    return {
        "matches_count": m,
        "model_rps_1x2": round(mean_model_rps, 4),
        "market_rps_1x2": round(mean_market_rps, 4),
        "rps_delta": round(mean_model_rps - mean_market_rps, 4),
        "model_brier_1x2": round(sum(float(r.get("brier_1x2", 0.0)) for r in paired) / m, 4),
        "market_brier_1x2": round(
            sum(float(r.get("market_brier_1x2", 0.0)) for r in paired) / m, 4
        ),
        "model_log_loss_1x2": round(
            sum(float(r.get("log_loss_1x2", 0.0)) for r in paired) / m, 4
        ),
        "market_log_loss_1x2": round(
            sum(float(r.get("market_log_loss_1x2", 0.0)) for r in paired) / m, 4
        ),
        "model_hit_1x2_rate": round(
            sum(1 for r in paired if bool(r.get("hit_1x2"))) / m, 4
        ),
        "market_hit_1x2_rate": round(
            sum(1 for r in paired if bool(r.get("market_hit_1x2"))) / m, 4
        ),
    }


def _summarize_shadow_ab(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    paired = [
        r
        for r in rows
        if r.get("shadow_rps") is not None
        and r.get("shadow_log_loss") is not None
        and r.get("rps_1x2") is not None
        and r.get("log_loss_1x2") is not None
    ]
    n = len(paired)
    significant = n >= _MIN_SIGNIFICANT_SAMPLES
    if n == 0:
        return {
            "sample_count": 0,
            "production_rps": None,
            "shadow_no_injury_rps": None,
            "delta_rps": None,
            "production_log_loss": None,
            "shadow_no_injury_log_loss": None,
            "delta_log_loss": None,
            "statistically_significant": False,
            "note": (
                "Gölge (sakatlıksız) A/B karşılaştırması için henüz örneklem bulunmuyor "
                f"(n=0 < {_MIN_SIGNIFICANT_SAMPLES}; istatistiksel anlamlılık sağlanmadı)."
            ),
        }

    prod_rps = round(sum(float(r["rps_1x2"]) for r in paired) / n, 4)
    shad_rps = round(sum(float(r["shadow_rps"]) for r in paired) / n, 4)
    prod_ll = round(sum(float(r["log_loss_1x2"]) for r in paired) / n, 4)
    shad_ll = round(sum(float(r["shadow_log_loss"]) for r in paired) / n, 4)
    note = (
        f"Örneklem büyüklüğü yeterli (n={n} >= {_MIN_SIGNIFICANT_SAMPLES}). "
        "Negatif delta değerleri sakatlık duyarlı üretim modelinin sakatlıksız gölge modele "
        "göre daha düşük (daha iyi) hata ürettiğini gösterir."
        if significant
        else (
            f"Örneklem sayısı henüz yetersiz (n={n} < {_MIN_SIGNIFICANT_SAMPLES}); "
            "istatistiksel anlamlılık sağlanmadı. Negatif delta değerleri sakatlık duyarlı "
            "üretim modelinin sakatlıksız gölge modele göre daha düşük (daha iyi) hata "
            "ürettiğini gösterir."
        )
    )
    return {
        "sample_count": n,
        "production_rps": prod_rps,
        "shadow_no_injury_rps": shad_rps,
        "delta_rps": round(prod_rps - shad_rps, 4),
        "production_log_loss": prod_ll,
        "shadow_no_injury_log_loss": shad_ll,
        "delta_log_loss": round(prod_ll - shad_ll, 4),
        "statistically_significant": significant,
        "note": note,
    }


def _summarize_single_binary_market_vs_baseline(
    pairs: Sequence[tuple[float, bool]],
) -> dict[str, Any]:
    n = len(pairs)
    significant = n >= _MIN_SIGNIFICANT_SAMPLES
    if n == 0:
        return {
            "model_brier": None,
            "baseline_brier": None,
            "brier_diff": None,
            "baseline_prob": _FIXED_BINARY_BASELINE_PROB,
            "sample_count": 0,
            "experimental": True,
            "statistically_significant": False,
        }

    model_brier = round(
        sum(binary_brier_score(prob, actual) for prob, actual in pairs) / n,
        4,
    )
    baseline_brier = round(
        sum(binary_brier_score(_FIXED_BINARY_BASELINE_PROB, actual) for _, actual in pairs) / n,
        4,
    )
    return {
        "model_brier": model_brier,
        "baseline_brier": baseline_brier,
        "brier_diff": round(model_brier - baseline_brier, 4),
        "baseline_prob": _FIXED_BINARY_BASELINE_PROB,
        "sample_count": n,
        "experimental": True,
        "statistically_significant": significant,
    }


def _summarize_experimental_markets(
    rows: Sequence[Mapping[str, Any]],
    ledger_by_key: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    ou25_pairs: list[tuple[float, bool]] = []
    btts_pairs: list[tuple[float, bool]] = []

    for row in rows:
        m_key = str(row.get("match_key", "")).strip()
        ledger_row = ledger_by_key.get(m_key)
        hs_raw = row.get("home_score")
        as_raw = row.get("away_score")
        has_scores = (
            hs_raw is not None
            and as_raw is not None
            and not isinstance(hs_raw, bool)
            and not isinstance(as_raw, bool)
        )

        raw_po25 = row.get("p_over25")
        if raw_po25 is None and ledger_row is not None:
            raw_po25 = ledger_row.get("p_over25")
        act_o25: bool | None = None
        if row.get("actual_over25") is not None:
            act_o25 = bool(row["actual_over25"])
        elif has_scores:
            act_o25 = (int(hs_raw) + int(as_raw)) >= 3  # type: ignore[arg-type]
        if raw_po25 is not None and not isinstance(raw_po25, bool) and act_o25 is not None:
            ou25_pairs.append((float(raw_po25), act_o25))

        raw_pbtts = row.get("p_btts_yes")
        if raw_pbtts is None and ledger_row is not None:
            raw_pbtts = ledger_row.get("p_btts_yes")
        act_btts: bool | None = None
        if row.get("actual_btts") is not None:
            act_btts = bool(row["actual_btts"])
        elif has_scores:
            act_btts = int(hs_raw) > 0 and int(as_raw) > 0  # type: ignore[arg-type]
        if raw_pbtts is not None and not isinstance(raw_pbtts, bool) and act_btts is not None:
            btts_pairs.append((float(raw_pbtts), act_btts))

    return {
        "ou25": _summarize_single_binary_market_vs_baseline(ou25_pairs),
        "btts": _summarize_single_binary_market_vs_baseline(btts_pairs),
    }


def _format_recent_settled_item(
    row: Mapping[str, Any],
    ledger_row: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    lg_id = str(row.get("league_id", ""))
    raw_btts = row.get("p_btts_yes")
    if raw_btts is None and ledger_row is not None:
        raw_btts = ledger_row.get("p_btts_yes")
    p_btts_yes: float | None = float(raw_btts) if raw_btts is not None else None
    top_ht_ft_codes = _extract_top_ht_ft_codes(row) or _extract_top_ht_ft_codes(ledger_row)
    return {
        "match_key": str(row.get("match_key", "")),
        "league_id": lg_id,
        "league_name": str(row.get("league_name") or _LEAGUE_NAMES.get(lg_id, lg_id)),
        "season": str(row.get("season", "")),
        "round": int(row.get("round") or 0),
        "kickoff_utc": str(row.get("kickoff_utc", "")),
        "frozen_at": str(row.get("frozen_at", "")),
        "settled_at": str(row.get("settled_at", "")),
        "model_version": str(row.get("model_version") or CURRENT_MODEL_VERSION),
        "home_team": str(row.get("home_team", "")),
        "away_team": str(row.get("away_team", "")),
        "predicted_score": str(row.get("predicted_score", "")),
        "actual_score": str(row.get("actual_score", "")),
        "predicted_ht_ft": str(
            row.get("predicted_ht_ft") or row.get("ht_ft_prediction") or "X/X"
        ),
        "top_ht_ft_codes": top_ht_ft_codes,
        "actual_ht_ft": str(row["actual_ht_ft"]) if row.get("actual_ht_ft") is not None else None,
        "predicted_1x2": str(row.get("predicted_1x2", "1")),
        "actual_1x2": str(row.get("actual_1x2", "1")),
        "p_home": float(row.get("p_home", 0.0)),
        "p_draw": float(row.get("p_draw", 0.0)),
        "p_away": float(row.get("p_away", 0.0)),
        "p_over25": float(row.get("p_over25", 0.0)),
        "p_btts_yes": p_btts_yes,
        "hit_1x2": bool(row.get("hit_1x2")),
        "hit_over25": bool(row.get("hit_over25")),
        "hit_btts": bool(row.get("hit_btts")),
        "hit_ht_ft_top1": (
            bool(row["hit_ht_ft_top1"]) if row.get("hit_ht_ft_top1") is not None else None
        ),
        "hit_ht_ft_top3": (
            bool(row["hit_ht_ft_top3"]) if row.get("hit_ht_ft_top3") is not None else None
        ),
        "hit_exact_score": bool(row.get("hit_exact_score")),
        "rps_1x2": round(float(row.get("rps_1x2", 0.0)), 4),
    }


def build_track_record(
    ledger_records: Sequence[Mapping[str, Any]],
    settled_records: Sequence[Mapping[str, Any]],
    *,
    model_version: str = CURRENT_MODEL_VERSION,
    now_utc: datetime | None = None,
    calibration: Mapping[str, Any] | None = None,
    coupon_bankroll: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Dondurulmuş ve sonuçlanmış kayıtlardan mobil uyumlu track_record.json ağacını üretir."""
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    ledger = _deduplicate_by_match_key(
        ledger_records, model_version=model_version, sort_field="frozen_at"
    )
    settled = _deduplicate_by_match_key(
        settled_records, model_version=model_version, sort_field="settled_at"
    )
    settled_keys = {r["match_key"] for r in settled}
    pending = [r for r in ledger if r["match_key"] not in settled_keys]
    ht_settled_count = sum(1 for r in settled if r.get("actual_ht_ft") is not None)
    cal_dict = (
        dict(calibration)
        if calibration is not None
        else resolve_calibration_state(settled, model_version=model_version).to_dict()
    )
    bankroll_dict = (
        dict(coupon_bankroll)
        if coupon_bankroll is not None
        else summarize_coupon_bankroll()
    )
    params_snap = dict(DEFAULT_PARAMS_SNAPSHOT)
    params_snap["calibration_temperature"] = float(cal_dict.get("temperature", 1.0))

    by_league: dict[str, dict[str, Any]] = {}
    for lid_str in _CANONICAL_LEAGUE_ORDER:
        lg_settled = [r for r in settled if str(r.get("league_id", "")).lower() == lid_str]
        lg_pending_cnt = sum(
            1 for r in pending if str(r.get("league_id", "")).lower() == lid_str
        )
        by_league[lid_str] = {
            **_summarize_slice(lg_settled),
            "league_id": lid_str,
            "league_name": _LEAGUE_NAMES.get(lid_str, lid_str),
            "pending_count": lg_pending_cnt,
        }

    ledger_by_key = {r["match_key"]: r for r in ledger}
    sorted_recent = sorted(
        settled,
        key=lambda r: (str(r.get("kickoff_utc") or ""), str(r.get("settled_at") or "")),
        reverse=True,
    )[:_RECENT_SETTLED_LIMIT]

    return {
        "schema_version": 1,
        "model_version": model_version,
        "generated_at": now.isoformat(),
        "pending_count": len(pending),
        "settled_count": len(settled),
        "ht_settled_count": ht_settled_count,
        "params_snapshot": params_snap,
        "calibration": cal_dict,
        "coupon_bankroll": bankroll_dict,
        "overall_metrics": _summarize_slice(settled),
        "vs_market_metrics": _summarize_vs_market(settled),
        "shadow_ab_summary": _summarize_shadow_ab(settled),
        "experimental_market_comparison": _summarize_experimental_markets(
            settled, ledger_by_key
        ),
        "by_league": by_league,
        "recent_settled": [
            _format_recent_settled_item(r, ledger_by_key.get(r["match_key"]))
            for r in sorted_recent
        ],
    }


def save_track_record(track_record: Mapping[str, Any], output_path: Path) -> Path:
    """Performans karnesi sözlüğünü UTF-8 olarak atomik biçimde diske yazar."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}_",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(dict(track_record), handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return target
