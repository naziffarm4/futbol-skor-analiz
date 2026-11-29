"""Türkiye İddaa MBS kurallı sanal kupon motoru, değişmez kupon defteri ve sanal kasa (%ROI) modülü."""

from __future__ import annotations

import copy
import importlib
import json
import logging
import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from engine.config import DEFAULT_SEASON, LEAGUES
from engine.ledger import (
    CURRENT_MODEL_VERSION,
    canonical_match_key,
    canonical_team_slug,
    load_ledger_records,
    parse_utc_datetime,
    seal_new_ledger_records,
)
from engine.models.schemas import ALL_HT_FT_CODES, Match, MatchStatus

logger = logging.getLogger(__name__)

COUPONS_SCHEMA_VERSION: int = 1
INITIAL_BANKROLL: float = 1000.0
UNIT_STAKE: float = 100.0
COUPON_DISCLAIMER: str = (
    "Sanal Simülasyon (Paper-Trading) — Gerçek para içermez; "
    "modelin Türkiye İddaa kurallarıyla canlı sınama karnesidir."
)

COUPON_TITLES: dict[str, str] = {
    "model_3fold": "Banko / Dengeli Model Kuponu",
    "value_ev": "Değer (Pozitif EV) Kuponu",
    "ht_ft_surprise": "İY/MS Sürpriz Kuponu",
}
COUPON_TYPE_ORDER: tuple[str, ...] = ("model_3fold", "value_ev", "ht_ft_surprise")
EXPERIMENTAL_MARKETS: frozenset[str] = frozenset({"OU25", "BTTS"})

_LEAGUE_NAMES: dict[str, str] = {lid.value: meta.name for lid, meta in LEAGUES.items()}
_MAX_FALLBACK_DATE_SHIFT_DAYS = 4
_SETTLED_COUPONS_DISPLAY_LIMIT = 30
_FALLBACK_MARKET_OVERROUND = 1.05


class CouponValidationError(ValueError):
    """Türkiye İddaa MBS, maç tekilliği veya oran geçerliliği ihlal edildiğinde fırlatılır."""


@dataclass(frozen=True, slots=True)
class _ResolvedScore:
    match_key: str
    norm_league: str
    canon_home: str
    canon_away: str
    kickoff_dt: datetime
    home_score: int
    away_score: int
    ht_home_score: int | None
    ht_away_score: int | None


@dataclass(slots=True)
class _EligibleMatch:
    match_key: str
    league_id: str
    league_name: str
    season: str
    canon_home: str
    canon_away: str
    home_team: str
    away_team: str
    kickoff_dt: datetime
    prediction: Mapping[str, Any]
    mbs: int
    odds_source: str
    odds_1x2: dict[str, float]
    odds_ou25: dict[str, float]
    odds_btts: dict[str, float]
    odds_ht_ft: dict[str, float]


def _norm_league_id(raw: Any) -> str:
    return str(raw or "").strip().lower().replace("-", "_")


def _outcome_code(home_goals: int, away_goals: int) -> str:
    if home_goals > away_goals:
        return "1"
    if home_goals == away_goals:
        return "X"
    return "2"


def _extract_team_name(raw_team: Any) -> str:
    if isinstance(raw_team, Mapping):
        return str(raw_team.get("name") or "").strip()
    return str(raw_team or "").strip()


def _clean_valid_odds_map(
    raw_map: Any,
    key_aliases: Mapping[str, str] | None = None,
) -> dict[str, float]:
    if not isinstance(raw_map, Mapping):
        return {}
    out: dict[str, float] = {}
    for raw_k, raw_v in raw_map.items():
        if raw_v is None or isinstance(raw_v, bool):
            continue
        try:
            val = float(raw_v)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(val) or val <= 1.0:
            continue
        k_str = str(raw_k).strip()
        canon_k = key_aliases.get(k_str, k_str) if key_aliases is not None else k_str
        out[canon_k] = round(val, 2)
    return out


_OU25_KEY_ALIASES: dict[str, str] = {
    "Üst": "Üst",
    "Ust": "Üst",
    "UST": "Üst",
    "ÜST": "Üst",
    "2.5 Üst": "Üst",
    "Over": "Üst",
    "over": "Üst",
    "Alt": "Alt",
    "ALT": "Alt",
    "2.5 Alt": "Alt",
    "Under": "Alt",
    "under": "Alt",
}

_BTTS_KEY_ALIASES: dict[str, str] = {
    "KG Var": "KG Var",
    "Var": "KG Var",
    "VAR": "KG Var",
    "Yes": "KG Var",
    "yes": "KG Var",
    "KG Yok": "KG Yok",
    "Yok": "KG Yok",
    "YOK": "KG Yok",
    "No": "KG Yok",
    "no": "KG Yok",
}


def validate_iddaa_coupon(selections: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Kupon seçimlerini Türkiye İddaa MBS, maç çakışması ve oran kurallarına göre doğrular."""
    if not selections:
        raise CouponValidationError("İddaa kuponu en az 1 seçim içermelidir.")

    seen_match_keys: set[str] = set()
    seen_fixtures: set[tuple[str, str, str, str]] = set()
    mbs_values: list[int] = []
    odds_values: list[float] = []

    for idx, sel in enumerate(selections):
        if not isinstance(sel, Mapping):
            raise CouponValidationError(f"Seçim #{idx + 1} sözlük formatında olmalıdır.")

        m_key = str(sel.get("match_key") or "").strip()
        if not m_key:
            raise CouponValidationError(f"Seçim #{idx + 1} için match_key boş olamaz.")
        if m_key in seen_match_keys:
            raise CouponValidationError(
                f"Aynı maç standart İddaa kuponunda birden fazla kez yer alamaz: {m_key}"
            )
        seen_match_keys.add(m_key)

        home_name = str(sel.get("home_team") or "").strip()
        away_name = str(sel.get("away_team") or "").strip()
        raw_kickoff = sel.get("kickoff_utc")
        if home_name and away_name and raw_kickoff:
            try:
                kickoff_iso_d = parse_utc_datetime(str(raw_kickoff)).date().isoformat()
            except (TypeError, ValueError):
                kickoff_iso_d = ""
            if kickoff_iso_d:
                fixture_sig = (
                    _norm_league_id(sel.get("league_id")),
                    canonical_team_slug(home_name),
                    canonical_team_slug(away_name),
                    kickoff_iso_d,
                )
                if fixture_sig in seen_fixtures:
                    raise CouponValidationError(
                        f"Aynı karşılaşma kuponda birden fazla kez yer alamaz: {home_name} - {away_name}"
                    )
                seen_fixtures.add(fixture_sig)

        raw_mbs = sel.get("mbs")
        if raw_mbs is None or isinstance(raw_mbs, bool):
            raise CouponValidationError(f"Seçim #{idx + 1} için geçersiz MBS değeri: {raw_mbs}")
        try:
            mbs_val = int(raw_mbs)
        except (TypeError, ValueError) as exc:
            raise CouponValidationError(
                f"Seçim #{idx + 1} için MBS tam sayı olmalıdır: {raw_mbs}"
            ) from exc
        if mbs_val < 1:
            raise CouponValidationError(f"MBS değeri en az 1 olmalıdır, bulunan: {mbs_val}")
        mbs_values.append(mbs_val)

        raw_odds = sel.get("odds")
        if raw_odds is None or isinstance(raw_odds, bool):
            raise CouponValidationError(f"Seçim #{idx + 1} için geçersiz oran: {raw_odds}")
        try:
            odds_val = float(raw_odds)
        except (TypeError, ValueError) as exc:
            raise CouponValidationError(
                f"Seçim #{idx + 1} için oran sayısal olmalıdır: {raw_odds}"
            ) from exc
        if not math.isfinite(odds_val) or odds_val <= 1.0:
            raise CouponValidationError(
                f"İddaa oranı 1.0'dan büyük sonlu bir sayı olmalıdır, bulunan: {odds_val}"
            )
        odds_values.append(odds_val)

        if "model_prob" in sel:
            raw_prob = sel.get("model_prob")
            if raw_prob is None or isinstance(raw_prob, bool):
                raise CouponValidationError(
                    f"Seçim #{idx + 1} için geçersiz model_prob: {raw_prob}"
                )
            try:
                prob_val = float(raw_prob)
            except (TypeError, ValueError) as exc:
                raise CouponValidationError(
                    f"Seçim #{idx + 1} için model_prob sayısal olmalıdır: {raw_prob}"
                ) from exc
            if not math.isfinite(prob_val) or prob_val <= 0.0 or prob_val > 1.0:
                raise CouponValidationError(
                    f"model_prob (0.0, 1.0] aralığında olmalıdır, bulunan: {prob_val}"
                )

    mbs_required = max(mbs_values)
    legs_count = len(selections)
    if legs_count < mbs_required:
        raise CouponValidationError(
            f"İddaa MBS kuralı ihlali: Kuponda {legs_count} maç var ancak en yüksek MBS={mbs_required}."
        )

    return {
        "legs_count": legs_count,
        "mbs_required": mbs_required,
        "mbs_satisfied": True,
        "total_odds": round(math.prod(odds_values), 2),
    }


def _prob_to_fallback_decimal_odds(prob: float) -> float | None:
    if not math.isfinite(prob) or prob <= 0.01 or prob >= 0.99:
        return None
    implied_with_margin = min(0.97, prob * _FALLBACK_MARKET_OVERROUND)
    odds = round(1.0 / implied_with_margin, 2)
    return odds if odds > 1.01 else 1.02


def _fallback_odds_from_market_comparison(
    pred: Mapping[str, Any],
    *,
    league_id: str,
    home_team: str,
    away_team: str,
    kickoff_iso: str,
) -> dict[str, Any] | None:
    mc = pred.get("market_comparison")
    if not isinstance(mc, Mapping):
        return None
    try:
        mp_h = float(mc["p_home"])
        mp_d = float(mc["p_draw"])
        mp_a = float(mc["p_away"])
    except (KeyError, TypeError, ValueError):
        return None

    o_1 = _prob_to_fallback_decimal_odds(mp_h)
    o_x = _prob_to_fallback_decimal_odds(mp_d)
    o_2 = _prob_to_fallback_decimal_odds(mp_a)
    if o_1 is None or o_x is None or o_2 is None:
        return None

    odds_ou25: dict[str, float] = {}
    if mc.get("p_over25") is not None:
        try:
            mp_o25 = float(mc["p_over25"])
        except (TypeError, ValueError):
            mp_o25 = -1.0
        o_over = _prob_to_fallback_decimal_odds(mp_o25)
        o_under = _prob_to_fallback_decimal_odds(1.0 - mp_o25)
        if o_over is not None and o_under is not None:
            odds_ou25 = {"Üst": o_over, "Alt": o_under}

    return {
        "league_id": league_id,
        "home_team": home_team,
        "away_team": away_team,
        "kickoff_utc": kickoff_iso,
        "mbs": 1,
        "odds_source": "TheOddsAPI-Fallback",
        "odds_1x2": {"1": o_1, "X": o_x, "2": o_2},
        "odds_ou25": odds_ou25,
        "odds_btts": {},
        "odds_ht_ft": {},
    }


def resolve_bulletin_iddaa_odds(
    bulletin: Mapping[str, Any],
    *,
    cycle_iddaa_odds: Mapping[Any, Any] | None = None,
    cycle_market_odds: Mapping[Any, Any] | None = None,
    allow_network: bool = True,
) -> dict[str, dict[str, Any]]:
    """iddaa_tr adaptörü mevcutsa çalıştırır; eksik kalan maçlarda dürüst TheOddsAPI yedeğine düşer."""
    resolved: dict[str, dict[str, Any]] = {}
    try:
        iddaa_mod = importlib.import_module("engine.scrapers.sources.iddaa_tr")
        resolver_fn = getattr(iddaa_mod, "resolve_iddaa_odds_for_bulletin", None)
        if callable(resolver_fn):
            raw_res = resolver_fn(
                bulletin,
                cycle_iddaa_odds=cycle_iddaa_odds,
                cycle_market_odds=cycle_market_odds,
                allow_network=allow_network,
            )
            if isinstance(raw_res, Mapping):
                resolved = {
                    str(k): dict(v)
                    for k, v in raw_res.items()
                    if isinstance(v, Mapping)
                }
    except ImportError:
        logger.debug("iddaa_tr modülü bulunamadı; TheOddsAPI-Fallback yedeği kullanılacak.")
    except Exception as exc:
        logger.warning("İddaa oran çözümlemesi sırasında hata oluştu, yedeğe düşülüyor: %s", exc)

    if not resolved and isinstance(cycle_iddaa_odds, Mapping):
        for k, v in cycle_iddaa_odds.items():
            if isinstance(v, Mapping):
                resolved[str(k)] = dict(v)

    leagues_raw = bulletin.get("leagues")
    leagues = leagues_raw if isinstance(leagues_raw, list) else []
    for lg in leagues:
        if not isinstance(lg, Mapping):
            continue
        league_id = str(lg.get("id") or "").strip()
        season = str(lg.get("season") or bulletin.get("season") or DEFAULT_SEASON).strip()
        for match in lg.get("matches") or ():
            if not isinstance(match, Mapping):
                continue
            pred = match.get("prediction")
            if not isinstance(pred, Mapping):
                continue
            home_team = _extract_team_name(match.get("home_team"))
            away_team = _extract_team_name(match.get("away_team"))
            raw_date = match.get("match_date")
            if not league_id or not home_team or not away_team or raw_date is None:
                continue
            try:
                kickoff_dt = parse_utc_datetime(raw_date)
            except (TypeError, ValueError):
                continue
            m_key = canonical_match_key(league_id, season, home_team, away_team, kickoff_dt)
            if _lookup_odds_entry(resolved, m_key, league_id, home_team, away_team, kickoff_dt) is not None:
                continue
            fb = _fallback_odds_from_market_comparison(
                pred,
                league_id=league_id,
                home_team=home_team,
                away_team=away_team,
                kickoff_iso=kickoff_dt.isoformat(),
            )
            if fb is not None:
                resolved[m_key] = fb
    return resolved


def _lookup_odds_entry(
    iddaa_odds: Mapping[str, Mapping[str, Any]] | None,
    match_key: str,
    league_id: str,
    home_team: str,
    away_team: str,
    kickoff_dt: datetime,
) -> Mapping[str, Any] | None:
    if not iddaa_odds:
        return None
    direct = iddaa_odds.get(match_key)
    if isinstance(direct, Mapping):
        return direct

    canon_home = canonical_team_slug(home_team)
    canon_away = canonical_team_slug(away_team)
    iso_date = kickoff_dt.date().isoformat()
    norm_lg = _norm_league_id(league_id)
    hyphen_lg = norm_lg.replace("_", "-")

    alt_keys = (
        f"{norm_lg}|{canon_home}|{canon_away}|{iso_date}",
        f"{hyphen_lg}|{canon_home}|{canon_away}|{iso_date}",
        f"{norm_lg}:{iso_date}:{canon_home}-vs-{canon_away}",
        f"{hyphen_lg}:{iso_date}:{canon_home}-vs-{canon_away}",
    )
    for ak in alt_keys:
        cand = iddaa_odds.get(ak)
        if isinstance(cand, Mapping):
            return cand

    for raw_k, entry in iddaa_odds.items():
        if not isinstance(entry, Mapping):
            continue
        e_home = str(entry.get("home_team") or "").strip()
        e_away = str(entry.get("away_team") or "").strip()
        if e_home and e_away:
            if canonical_team_slug(e_home) != canon_home or canonical_team_slug(e_away) != canon_away:
                continue
            e_lg = _norm_league_id(entry.get("league_id"))
            if e_lg and e_lg != norm_lg:
                continue
            e_kick = entry.get("kickoff_utc")
            if e_kick:
                try:
                    e_dt = parse_utc_datetime(e_kick)
                    if abs((e_dt.date() - kickoff_dt.date()).days) > _MAX_FALLBACK_DATE_SHIFT_DAYS:
                        continue
                except (TypeError, ValueError):
                    pass
            return entry

        k_str = str(raw_k).lower()
        if canon_home and canon_away and canon_home in k_str and canon_away in k_str:
            if k_str.find(canon_home) < k_str.find(canon_away):
                return entry

    return None


def _collect_eligible_matches(
    bulletin: Mapping[str, Any],
    iddaa_odds: Mapping[str, Mapping[str, Any]] | None,
    *,
    now: datetime,
) -> list[_EligibleMatch]:
    eligible: list[_EligibleMatch] = []
    leagues_raw = bulletin.get("leagues")
    leagues = leagues_raw if isinstance(leagues_raw, list) else []

    for lg in leagues:
        if not isinstance(lg, Mapping):
            continue
        league_id = str(lg.get("id") or "").strip()
        if not league_id:
            continue
        norm_lg = _norm_league_id(league_id)
        league_name = str(lg.get("name") or _LEAGUE_NAMES.get(norm_lg, league_id)).strip()
        season = str(lg.get("season") or bulletin.get("season") or DEFAULT_SEASON).strip()

        for match in lg.get("matches") or ():
            if not isinstance(match, Mapping):
                continue
            if str(match.get("status", "SCHEDULED")).strip().upper() != "SCHEDULED":
                continue
            pred = match.get("prediction")
            if not isinstance(pred, Mapping):
                continue
            raw_match_date = match.get("match_date")
            if raw_match_date is None:
                continue
            try:
                base_kickoff = parse_utc_datetime(raw_match_date)
            except (TypeError, ValueError):
                continue

            home_team = _extract_team_name(match.get("home_team"))
            away_team = _extract_team_name(match.get("away_team"))
            if not home_team or not away_team:
                continue

            m_key = canonical_match_key(league_id, season, home_team, away_team, base_kickoff)
            odds_entry = _lookup_odds_entry(
                iddaa_odds, m_key, league_id, home_team, away_team, base_kickoff
            )
            if odds_entry is None:
                odds_entry = _fallback_odds_from_market_comparison(
                    pred,
                    league_id=league_id,
                    home_team=home_team,
                    away_team=away_team,
                    kickoff_iso=base_kickoff.isoformat(),
                )
            if odds_entry is None:
                continue

            kickoff_dt = base_kickoff
            raw_date_str = str(raw_match_date).strip()
            if len(raw_date_str) == 10 and odds_entry.get("kickoff_utc"):
                try:
                    precise_dt = parse_utc_datetime(odds_entry["kickoff_utc"])
                    if precise_dt.date() == base_kickoff.date():
                        kickoff_dt = precise_dt
                except (TypeError, ValueError):
                    pass

            if kickoff_dt <= now:
                continue

            raw_mbs = odds_entry.get("mbs", 1)
            try:
                mbs = max(1, int(raw_mbs))
            except (TypeError, ValueError):
                mbs = 1

            odds_source = str(odds_entry.get("odds_source") or "Iddaa-TR").strip()
            odds_1x2 = _clean_valid_odds_map(odds_entry.get("odds_1x2"))
            odds_ou25 = _clean_valid_odds_map(odds_entry.get("odds_ou25"), _OU25_KEY_ALIASES)
            odds_btts = _clean_valid_odds_map(odds_entry.get("odds_btts"), _BTTS_KEY_ALIASES)
            odds_ht_ft = _clean_valid_odds_map(odds_entry.get("odds_ht_ft"))

            if not (odds_1x2 or odds_ou25 or odds_btts or odds_ht_ft):
                continue

            eligible.append(
                _EligibleMatch(
                    match_key=m_key,
                    league_id=league_id,
                    league_name=league_name,
                    season=season,
                    canon_home=canonical_team_slug(home_team),
                    canon_away=canonical_team_slug(away_team),
                    home_team=home_team,
                    away_team=away_team,
                    kickoff_dt=kickoff_dt,
                    prediction=pred,
                    mbs=mbs,
                    odds_source=odds_source,
                    odds_1x2=odds_1x2,
                    odds_ou25=odds_ou25,
                    odds_btts=odds_btts,
                    odds_ht_ft=odds_ht_ft,
                )
            )
    eligible.sort(key=lambda m: (m.kickoff_dt.isoformat(), m.match_key))
    return eligible


def _make_selection(
    em: _EligibleMatch,
    *,
    market: str,
    selection_label: str,
    selection_code: str,
    odds: float,
    model_prob: float,
) -> dict[str, Any]:
    prob_clamped = max(1e-6, min(1.0, float(model_prob)))
    odds_rounded = round(float(odds), 2)
    return {
        "match_key": em.match_key,
        "league_id": em.league_id,
        "league_name": em.league_name,
        "home_team": em.home_team,
        "away_team": em.away_team,
        "kickoff_utc": em.kickoff_dt.isoformat(),
        "market": market,
        "selection": selection_label,
        "selection_code": selection_code,
        "odds": odds_rounded,
        "model_prob": round(prob_clamped, 6),
        "edge_ev": round((prob_clamped * odds_rounded) - 1.0, 4),
        "mbs": em.mbs,
        "odds_source": em.odds_source,
        "leg_status": "PENDING",
        "actual_result": None,
    }


def _standard_market_options(em: _EligibleMatch) -> list[dict[str, Any]]:
    pred = em.prediction
    options: list[dict[str, Any]] = []

    p_1x2 = {
        "1": float(pred.get("p_home", 0.0)),
        "X": float(pred.get("p_draw", 0.0)),
        "2": float(pred.get("p_away", 0.0)),
    }
    for code in ("1", "X", "2"):
        if code in em.odds_1x2 and p_1x2[code] > 0.0:
            options.append(
                _make_selection(
                    em,
                    market="1X2",
                    selection_label=f"MS {code}",
                    selection_code=code,
                    odds=em.odds_1x2[code],
                    model_prob=p_1x2[code],
                )
            )

    if "OU25" not in EXPERIMENTAL_MARKETS:
        p_over = float(pred.get("p_over25", 0.0))
        p_under = float(pred.get("p_under25", max(0.0, 1.0 - p_over)))
        ou_probs = {"Üst": p_over, "Alt": p_under}
        for code in ("Üst", "Alt"):
            if code in em.odds_ou25 and ou_probs[code] > 0.0:
                options.append(
                    _make_selection(
                        em,
                        market="OU25",
                        selection_label=f"2.5 {code}",
                        selection_code=code,
                        odds=em.odds_ou25[code],
                        model_prob=ou_probs[code],
                    )
                )

    if "BTTS" not in EXPERIMENTAL_MARKETS:
        p_btts_yes = float(pred.get("p_btts_yes", 0.0))
        p_btts_no = float(pred.get("p_btts_no", max(0.0, 1.0 - p_btts_yes)))
        btts_probs = {"KG Var": p_btts_yes, "KG Yok": p_btts_no}
        for code in ("KG Var", "KG Yok"):
            if code in em.odds_btts and btts_probs[code] > 0.0:
                options.append(
                    _make_selection(
                        em,
                        market="BTTS",
                        selection_label=code,
                        selection_code=code,
                        odds=em.odds_btts[code],
                        model_prob=btts_probs[code],
                    )
                )

    return options


def _ht_ft_market_options(em: _EligibleMatch) -> list[dict[str, Any]]:
    if not em.odds_ht_ft:
        return []
    raw_all = em.prediction.get("all_ht_ft_json") or em.prediction.get("top_ht_ft_json") or []
    prob_by_code: dict[str, float] = {}
    for item in raw_all:
        if isinstance(item, Mapping) and item.get("code"):
            code = str(item["code"]).strip().upper()
            if code in ALL_HT_FT_CODES:
                prob_by_code[code] = float(item.get("prob", 0.0))

    options: list[dict[str, Any]] = []
    for code in ALL_HT_FT_CODES:
        prob = prob_by_code.get(code, 0.0)
        if code in em.odds_ht_ft and prob > 0.0:
            options.append(
                _make_selection(
                    em,
                    market="HT_FT",
                    selection_label=f"İY/MS {code}",
                    selection_code=code,
                    odds=em.odds_ht_ft[code],
                    model_prob=prob,
                )
            )
    return options


def _select_mbs_compliant_prefix(
    ranked_picks: Sequence[dict[str, Any]],
    *,
    preferred_legs: int,
    max_cap_first: int | None = None,
) -> list[dict[str, Any]] | None:
    if max_cap_first is not None:
        capped = [p for p in ranked_picks if int(p["mbs"]) <= max_cap_first]
        if len(capped) >= preferred_legs:
            chosen = list(capped[:preferred_legs])
            req = max(int(p["mbs"]) for p in chosen)
            if len(chosen) >= req:
                return chosen

    for cap in sorted({int(p["mbs"]) for p in ranked_picks}):
        need = max(preferred_legs, cap)
        pool = [p for p in ranked_picks if int(p["mbs"]) <= cap]
        if len(pool) >= need:
            return list(pool[:need])
    return None


def _assemble_coupon_object(
    *,
    coupon_type: str,
    round_key: str,
    model_version: str,
    frozen_at: str,
    selections: list[dict[str, Any]],
) -> dict[str, Any]:
    validated = validate_iddaa_coupon(selections)
    sources = {str(s["odds_source"]) for s in selections}
    if sources == {"Iddaa-TR"}:
        coupon_odds_source = "Iddaa-TR"
    elif sources == {"TheOddsAPI-Fallback"}:
        coupon_odds_source = "TheOddsAPI-Fallback"
    else:
        coupon_odds_source = "Karma (Iddaa-TR + Fallback)"

    earliest_kickoff = min(
        parse_utc_datetime(s["kickoff_utc"]) for s in selections
    ).isoformat()
    total_odds = float(validated["total_odds"])
    combined_prob = round(math.prod(float(s["model_prob"]) for s in selections), 6)
    combined_ev = round((combined_prob * total_odds) - 1.0, 4)
    potential_return = round(UNIT_STAKE * total_odds, 2)

    return {
        "coupon_id": f"{round_key}:{coupon_type}",
        "coupon_type": coupon_type,
        "title": COUPON_TITLES[coupon_type],
        "round_key": round_key,
        "model_version": model_version,
        "frozen_at": frozen_at,
        "earliest_kickoff_utc": earliest_kickoff,
        "status": "PENDING",
        "mbs_required": int(validated["mbs_required"]),
        "legs_count": int(validated["legs_count"]),
        "mbs_satisfied": True,
        "odds_source": coupon_odds_source,
        "stake": UNIT_STAKE,
        "total_odds": total_odds,
        "combined_model_prob": combined_prob,
        "combined_ev": combined_ev,
        "potential_return": potential_return,
        "net_profit": 0.0,
        "settled_at": None,
        "selections": selections,
    }


def _build_model_3fold_selections(eligible: Sequence[_EligibleMatch]) -> list[dict[str, Any]] | None:
    best_per_match: list[dict[str, Any]] = []
    for em in eligible:
        opts = [o for o in _standard_market_options(em) if float(o["odds"]) >= 1.25]
        if not opts:
            continue
        opts.sort(
            key=lambda o: (
                1 if (float(o["model_prob"]) * float(o["odds"])) >= 0.90 else 0,
                float(o["model_prob"]),
                float(o["edge_ev"]),
                str(o["selection_code"]),
            ),
            reverse=True,
        )
        best_per_match.append(opts[0])

    best_per_match.sort(
        key=lambda o: (
            1 if int(o["mbs"]) <= 3 else 0,
            1 if (float(o["model_prob"]) * float(o["odds"])) >= 0.90 else 0,
            float(o["model_prob"]),
            float(o["edge_ev"]),
        ),
        reverse=True,
    )
    return _select_mbs_compliant_prefix(best_per_match, preferred_legs=3, max_cap_first=3)


def _combined_ev_of(legs: Sequence[Mapping[str, Any]]) -> float:
    total_odds = round(math.prod(float(s["odds"]) for s in legs), 2)
    comb_prob = round(math.prod(float(s["model_prob"]) for s in legs), 6)
    return round((comb_prob * total_odds) - 1.0, 4)


def _build_value_ev_selections(eligible: Sequence[_EligibleMatch]) -> list[dict[str, Any]] | None:
    best_per_match: list[dict[str, Any]] = []
    for em in eligible:
        opts = [
            o
            for o in _standard_market_options(em)
            if float(o["model_prob"]) >= 0.22 and float(o["odds"]) <= 6.50
        ]
        if not opts:
            continue
        opts.sort(
            key=lambda o: (float(o["edge_ev"]), float(o["model_prob"]), str(o["selection_code"])),
            reverse=True,
        )
        best_per_match.append(opts[0])

    best_per_match.sort(
        key=lambda o: (float(o["edge_ev"]), float(o["model_prob"])),
        reverse=True,
    )
    pos_picks = [o for o in best_per_match if float(o["edge_ev"]) > 0.0]
    if not pos_picks:
        return None

    strong_pos = [o for o in pos_picks if float(o["edge_ev"]) > 0.02]
    preferred_count = min(3, max(1, len(strong_pos)))

    for target_len in range(preferred_count, 0, -1):
        pool = [o for o in pos_picks if int(o["mbs"]) <= target_len]
        if len(pool) >= target_len:
            cand = pool[:target_len]
            if len(cand) >= max(int(o["mbs"]) for o in cand) and _combined_ev_of(cand) > 0.0:
                return cand

    for cap in sorted({int(o["mbs"]) for o in pos_picks}):
        pool_all = [o for o in best_per_match if int(o["mbs"]) <= cap]
        if len(pool_all) >= cap:
            cand = pool_all[:cap]
            if _combined_ev_of(cand) > 0.0:
                return cand

    return None


def _build_ht_ft_surprise_selections(
    eligible: Sequence[_EligibleMatch],
) -> list[dict[str, Any]] | None:
    scored_picks: list[tuple[tuple[int, float, float], dict[str, Any]]] = []
    for em in eligible:
        opts = _ht_ft_market_options(em)
        if not opts:
            continue
        primary = [
            o
            for o in opts
            if float(o["model_prob"]) >= 0.14
            and (float(o["model_prob"]) * float(o["odds"])) >= 0.85
        ]
        if primary:
            primary.sort(
                key=lambda o: (
                    float(o["model_prob"]),
                    float(o["edge_ev"]),
                    str(o["selection_code"]),
                ),
                reverse=True,
            )
            chosen_opt = primary[0]
            tier = 1
        else:
            by_prob = sorted(
                opts,
                key=lambda o: (float(o["model_prob"]), str(o["selection_code"])),
                reverse=True,
            )[:3]
            by_prob.sort(
                key=lambda o: (float(o["edge_ev"]), float(o["model_prob"])),
                reverse=True,
            )
            chosen_opt = by_prob[0]
            tier = 0
        rank_key = (
            tier,
            round(float(chosen_opt["model_prob"]) * float(chosen_opt["odds"]), 4),
            float(chosen_opt["model_prob"]),
        )
        scored_picks.append((rank_key, chosen_opt))

    scored_picks.sort(key=lambda pair: pair[0], reverse=True)
    ordered = [pair[1] for pair in scored_picks]
    return _select_mbs_compliant_prefix(ordered, preferred_legs=2, max_cap_first=2)


def build_weekly_iddaa_coupons(
    bulletin: Mapping[str, Any],
    iddaa_odds: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    now_utc: datetime | None = None,
    model_version: str = CURRENT_MODEL_VERSION,
) -> list[dict[str, Any]]:
    """Bültendeki başlamamış maçlardan MBS uyumlu en fazla 3 haftalık sanal İddaa kuponu üretir."""
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    eligible = _collect_eligible_matches(bulletin, iddaa_odds, now=now)
    if not eligible:
        return []

    earliest_dt = min(m.kickoff_dt for m in eligible)
    iso_year, iso_week, _ = earliest_dt.isocalendar()
    round_key = f"{iso_year}-W{iso_week:02d}"
    frozen_iso = now.isoformat()

    builders = (
        ("model_3fold", _build_model_3fold_selections),
        ("value_ev", _build_value_ev_selections),
        ("ht_ft_surprise", _build_ht_ft_surprise_selections),
    )

    coupons: list[dict[str, Any]] = []
    for coupon_type, builder_fn in builders:
        selections = builder_fn(eligible)
        if not selections:
            continue
        coupons.append(
            _assemble_coupon_object(
                coupon_type=coupon_type,
                round_key=round_key,
                model_version=model_version,
                frozen_at=frozen_iso,
                selections=selections,
            )
        )
    return coupons


def freeze_coupons(
    coupons: Sequence[Mapping[str, Any]],
    ledger_path: Path,
    *,
    now_utc: datetime | None = None,
) -> list[dict[str, Any]]:
    """Maçları henüz başlamamış yeni kuponları append-only coupons_ledger.jsonl dosyasına dondurur."""
    target = Path(ledger_path)
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    existing = load_ledger_records(target)

    existing_keys: set[tuple[str, str]] = {
        (
            str(rec.get("coupon_id") or "").strip(),
            str(rec.get("model_version") or CURRENT_MODEL_VERSION).strip(),
        )
        for rec in existing
        if str(rec.get("coupon_id") or "").strip()
    }

    newly_appended: list[dict[str, Any]] = []
    for raw_coupon in coupons:
        if not isinstance(raw_coupon, Mapping):
            continue
        coupon_id = str(raw_coupon.get("coupon_id") or "").strip()
        model_ver = str(raw_coupon.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if not coupon_id or (coupon_id, model_ver) in existing_keys:
            continue

        raw_selections = raw_coupon.get("selections")
        if not isinstance(raw_selections, Sequence) or not raw_selections:
            continue
        selections = [copy.deepcopy(dict(s)) for s in raw_selections if isinstance(s, Mapping)]
        if len(selections) != len(raw_selections):
            continue

        validate_iddaa_coupon(selections)

        try:
            leg_kickoffs = [parse_utc_datetime(s["kickoff_utc"]) for s in selections]
        except (KeyError, TypeError, ValueError):
            continue

        # Değişmezlik kilidi: Herhangi bir bacağı başlamış (<= now) yeni kupon dondurulamaz.
        if min(leg_kickoffs) <= now:
            continue

        frozen_record = copy.deepcopy(dict(raw_coupon))
        frozen_record["coupon_id"] = coupon_id
        frozen_record["model_version"] = model_ver
        frozen_record["frozen_at"] = now.isoformat()
        frozen_record["earliest_kickoff_utc"] = min(leg_kickoffs).isoformat()
        frozen_record["status"] = "PENDING"
        frozen_record["net_profit"] = 0.0
        frozen_record["settled_at"] = None
        frozen_record["selections"] = selections

        existing_keys.add((coupon_id, model_ver))
        newly_appended.append(frozen_record)

    target.parent.mkdir(parents=True, exist_ok=True)
    if newly_appended:
        newly_appended = seal_new_ledger_records(existing, newly_appended)
        with target.open("a", encoding="utf-8") as handle:
            for rec in newly_appended:
                handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    elif not target.exists():
        target.touch()

    return existing + newly_appended


def _extract_optional_int(mapping: Mapping[str, Any], *keys: str) -> int | None:
    for k in keys:
        val = mapping.get(k)
        if val is not None and not isinstance(val, bool):
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    return None


def _build_score_index(
    settled_matches: Sequence[Mapping[str, Any]],
    finished_matches: Sequence[Any],
    *,
    teams_by_id: Mapping[int, str] | None = None,
    season_by_league: Mapping[str, str] | None = None,
) -> tuple[dict[str, _ResolvedScore], dict[tuple[str, str, str], list[_ResolvedScore]]]:
    team_map = teams_by_id or {}
    season_map = season_by_league or {}
    collected: list[_ResolvedScore] = []

    for sm in settled_matches:
        if not isinstance(sm, Mapping):
            continue
        hs = _extract_optional_int(sm, "home_score", "actual_home_score")
        as_ = _extract_optional_int(sm, "away_score", "actual_away_score")
        if (hs is None or as_ is None) and isinstance(sm.get("actual_score"), str):
            parts = str(sm["actual_score"]).split("-")
            if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
                hs = int(parts[0].strip())
                as_ = int(parts[1].strip())
        if hs is None or as_ is None:
            continue

        hth = _extract_optional_int(sm, "ht_home_score", "actual_ht_home_score")
        hta = _extract_optional_int(sm, "ht_away_score", "actual_ht_away_score")
        if hth is None or hta is None or not (0 <= hth <= hs and 0 <= hta <= as_):
            hth = None
            hta = None

        raw_dt = sm.get("kickoff_utc") or sm.get("match_date")
        if raw_dt is None:
            continue
        try:
            kickoff_dt = parse_utc_datetime(raw_dt)
        except (TypeError, ValueError):
            continue

        lg_id = str(sm.get("league_id") or "").strip()
        season = str(sm.get("season") or season_map.get(lg_id) or DEFAULT_SEASON).strip()
        home_name = _extract_team_name(sm.get("home_team") or sm.get("home_name"))
        away_name = _extract_team_name(sm.get("away_team") or sm.get("away_name"))
        m_key = str(sm.get("match_key") or "").strip()
        if not m_key and lg_id and home_name and away_name:
            m_key = canonical_match_key(lg_id, season, home_name, away_name, kickoff_dt)
        if not m_key:
            continue

        collected.append(
            _ResolvedScore(
                match_key=m_key,
                norm_league=_norm_league_id(lg_id),
                canon_home=canonical_team_slug(home_name) if home_name else "",
                canon_away=canonical_team_slug(away_name) if away_name else "",
                kickoff_dt=kickoff_dt,
                home_score=hs,
                away_score=as_,
                ht_home_score=hth,
                ht_away_score=hta,
            )
        )

    for raw in finished_matches:
        if isinstance(raw, Match):
            if raw.status != MatchStatus.FINISHED or raw.home_score is None or raw.away_score is None:
                continue
            lg_id = raw.league_id.value
            season = str(season_map.get(lg_id) or DEFAULT_SEASON).strip()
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
            hs_opt = _extract_optional_int(raw, "home_score", "actual_home_score")
            as_opt = _extract_optional_int(raw, "away_score", "actual_away_score")
            if hs_opt is None or as_opt is None:
                continue
            hs = hs_opt
            as_ = as_opt
            lg_id = str(raw.get("league_id") or "").strip()
            season = str(raw.get("season") or season_map.get(lg_id) or DEFAULT_SEASON).strip()
            home_name = _extract_team_name(raw.get("home_team") or raw.get("home_name"))
            away_name = _extract_team_name(raw.get("away_team") or raw.get("away_name"))
            raw_dt = raw.get("match_date") or raw.get("kickoff_utc")
            if raw_dt is None:
                continue
            try:
                kickoff_dt = parse_utc_datetime(raw_dt)
            except (TypeError, ValueError):
                continue
            hth = _extract_optional_int(raw, "ht_home_score", "actual_ht_home_score")
            hta = _extract_optional_int(raw, "ht_away_score", "actual_ht_away_score")
        else:
            continue

        if hth is None or hta is None or not (0 <= hth <= hs and 0 <= hta <= as_):
            hth = None
            hta = None

        raw_m_key = str(raw.get("match_key") or "").strip() if isinstance(raw, Mapping) else ""
        m_key = (
            raw_m_key
            if raw_m_key
            else (
                canonical_match_key(lg_id, season, home_name, away_name, kickoff_dt)
                if lg_id and home_name and away_name
                else ""
            )
        )
        if not m_key:
            continue

        collected.append(
            _ResolvedScore(
                match_key=m_key,
                norm_league=_norm_league_id(lg_id),
                canon_home=canonical_team_slug(home_name) if home_name else "",
                canon_away=canonical_team_slug(away_name) if away_name else "",
                kickoff_dt=kickoff_dt,
                home_score=hs,
                away_score=as_,
                ht_home_score=hth,
                ht_away_score=hta,
            )
        )

    by_key: dict[str, _ResolvedScore] = {}
    by_pair: dict[tuple[str, str, str], list[_ResolvedScore]] = {}
    for item in collected:
        existing = by_key.get(item.match_key)
        if existing is None or (existing.ht_home_score is None and item.ht_home_score is not None):
            by_key[item.match_key] = item
        if item.norm_league and item.canon_home and item.canon_away:
            pair_list = by_pair.setdefault(
                (item.norm_league, item.canon_home, item.canon_away), []
            )
            pair_list.append(item)

    return by_key, by_pair


def _match_leg_score(
    leg: Mapping[str, Any],
    frozen_dt: datetime,
    by_key: Mapping[str, _ResolvedScore],
    by_pair: Mapping[tuple[str, str, str], list[_ResolvedScore]],
) -> _ResolvedScore | None:
    try:
        leg_kickoff = parse_utc_datetime(leg["kickoff_utc"])
    except (KeyError, TypeError, ValueError):
        return None
    if frozen_dt >= leg_kickoff:
        return None

    m_key = str(leg.get("match_key") or "").strip()
    exact = by_key.get(m_key)
    if exact is not None and frozen_dt < exact.kickoff_dt:
        return exact

    norm_lg = _norm_league_id(leg.get("league_id"))
    c_home = canonical_team_slug(str(leg.get("home_team") or ""))
    c_away = canonical_team_slug(str(leg.get("away_team") or ""))
    if not (norm_lg and c_home and c_away):
        return None

    candidates = [
        cand
        for cand in by_pair.get((norm_lg, c_home, c_away), ())
        if abs((cand.kickoff_dt.date() - leg_kickoff.date()).days) <= _MAX_FALLBACK_DATE_SHIFT_DAYS
        and frozen_dt < cand.kickoff_dt
    ]
    if not candidates:
        return None

    candidates.sort(
        key=lambda c: (
            0 if c.ht_home_score is not None else 1,
            abs((c.kickoff_dt - leg_kickoff).total_seconds()),
        )
    )
    return candidates[0]


def _evaluate_single_leg(
    leg: Mapping[str, Any],
    score: _ResolvedScore | None,
) -> dict[str, Any]:
    updated = copy.deepcopy(dict(leg))
    if score is None:
        updated["leg_status"] = "PENDING"
        updated["actual_result"] = None
        return updated

    hs = score.home_score
    as_ = score.away_score
    hth = score.ht_home_score
    hta = score.ht_away_score
    ft_code = _outcome_code(hs, as_)

    if hth is not None and hta is not None:
        updated["actual_result"] = f"{hs}-{as_} (İY {hth}-{hta})"
    else:
        updated["actual_result"] = f"{hs}-{as_}"

    market = str(leg.get("market") or "").strip().upper()
    code = str(leg.get("selection_code") or "").strip()

    if market == "1X2":
        updated["leg_status"] = "WON" if code == ft_code else "LOST"
    elif market == "OU25":
        is_over = (hs + as_) >= 3
        if code == "Üst":
            updated["leg_status"] = "WON" if is_over else "LOST"
        else:
            updated["leg_status"] = "WON" if not is_over else "LOST"
    elif market == "BTTS":
        is_btts = hs > 0 and as_ > 0
        if code == "KG Var":
            updated["leg_status"] = "WON" if is_btts else "LOST"
        else:
            updated["leg_status"] = "WON" if not is_btts else "LOST"
    elif market == "HT_FT" and "/" in code:
        expected_ht, expected_ft = code.split("/", 1)
        if hth is not None and hta is not None:
            actual_ht_ft = f"{_outcome_code(hth, hta)}/{ft_code}"
            updated["leg_status"] = "WON" if actual_ht_ft == code else "LOST"
        elif ft_code != expected_ft:
            updated["leg_status"] = "LOST"
        else:
            updated["leg_status"] = "PENDING"
    else:
        updated["leg_status"] = "PENDING"

    return updated


def settle_coupons(
    frozen_coupons: Sequence[Mapping[str, Any]],
    settled_matches: Sequence[Mapping[str, Any]],
    finished_matches: Sequence[Any],
    settled_coupons_path: Path,
    *,
    teams_by_id: Mapping[int, str] | None = None,
    season_by_league: Mapping[str, str] | None = None,
    now_utc: datetime | None = None,
) -> list[dict[str, Any]]:
    """Tüm bacakları tamamlanan dondurulmuş kuponları WON/LOST olarak sonuçlandırıp kaydeder."""
    target = Path(settled_coupons_path)
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    existing_settled = load_ledger_records(target)
    settled_keys: set[tuple[str, str]] = {
        (
            str(r.get("coupon_id") or "").strip(),
            str(r.get("model_version") or CURRENT_MODEL_VERSION).strip(),
        )
        for r in existing_settled
        if str(r.get("coupon_id") or "").strip()
    }

    by_key, by_pair = _build_score_index(
        settled_matches,
        finished_matches,
        teams_by_id=teams_by_id,
        season_by_league=season_by_league,
    )

    newly_settled: list[dict[str, Any]] = []
    for raw_coupon in frozen_coupons:
        if not isinstance(raw_coupon, Mapping):
            continue
        coupon_id = str(raw_coupon.get("coupon_id") or "").strip()
        model_ver = str(raw_coupon.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if not coupon_id or (coupon_id, model_ver) in settled_keys:
            continue

        try:
            frozen_dt = parse_utc_datetime(raw_coupon["frozen_at"])
        except (KeyError, TypeError, ValueError):
            continue

        raw_legs = raw_coupon.get("selections")
        if not isinstance(raw_legs, Sequence) or not raw_legs:
            continue

        evaluated_legs = [
            _evaluate_single_leg(leg, _match_leg_score(leg, frozen_dt, by_key, by_pair))
            for leg in raw_legs
            if isinstance(leg, Mapping)
        ]
        if len(evaluated_legs) != len(raw_legs):
            continue

        leg_statuses = [str(leg["leg_status"]) for leg in evaluated_legs]
        if any(st not in ("WON", "LOST") for st in leg_statuses):
            continue

        stake = float(raw_coupon.get("stake", UNIT_STAKE))
        total_odds = float(raw_coupon.get("total_odds", 1.0))
        potential_return = round(float(raw_coupon.get("potential_return", stake * total_odds)), 2)

        all_won = all(st == "WON" for st in leg_statuses)
        coupon_status = "WON" if all_won else "LOST"
        net_profit = round(potential_return - stake, 2) if all_won else round(-stake, 2)

        settled_coupon = copy.deepcopy(dict(raw_coupon))
        settled_coupon["coupon_id"] = coupon_id
        settled_coupon["model_version"] = model_ver
        settled_coupon["status"] = coupon_status
        settled_coupon["net_profit"] = net_profit
        settled_coupon["settled_at"] = now.isoformat()
        settled_coupon["selections"] = evaluated_legs

        settled_keys.add((coupon_id, model_ver))
        newly_settled.append(settled_coupon)

    target.parent.mkdir(parents=True, exist_ok=True)
    if newly_settled:
        newly_settled = seal_new_ledger_records(existing_settled, newly_settled)
        with target.open("a", encoding="utf-8") as handle:
            for item in newly_settled:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    elif not target.exists():
        target.touch()

    return existing_settled + newly_settled


def _deduplicate_coupons(
    records: Sequence[Mapping[str, Any]],
    *,
    model_version: str,
    sort_field: str,
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for raw in records:
        ver = str(raw.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if ver != model_version:
            continue
        cid = str(raw.get("coupon_id") or "").strip()
        if not cid:
            continue
        rec_dict = copy.deepcopy(dict(raw))
        existing = by_id.get(cid)
        if existing is None:
            by_id[cid] = rec_dict
            continue
        cand_ts = str(rec_dict.get(sort_field) or "")
        exist_ts = str(existing.get(sort_field) or "")
        if cand_ts and (not exist_ts or cand_ts < exist_ts):
            by_id[cid] = rec_dict
    return list(by_id.values())


def summarize_coupon_bankroll(
    active_coupons: Sequence[Mapping[str, Any]] = (),
    settled_coupons: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """1.000 başlangıç puanlı sanal kasa özeti, net kâr/zarar, %ROI ve isabet oranını üretir."""
    won_cnt = sum(1 for c in settled_coupons if str(c.get("status")) == "WON")
    lost_cnt = sum(1 for c in settled_coupons if str(c.get("status")) == "LOST")
    settled_cnt = won_cnt + lost_cnt
    pending_cnt = len(active_coupons)

    total_staked = round(
        sum(
            float(c.get("stake", UNIT_STAKE))
            for c in settled_coupons
            if str(c.get("status")) in ("WON", "LOST")
        ),
        2,
    )
    total_returned = round(
        sum(
            float(c.get("potential_return", 0.0))
            for c in settled_coupons
            if str(c.get("status")) == "WON"
        ),
        2,
    )
    net_profit = round(total_returned - total_staked, 2)
    current_bankroll = round(INITIAL_BANKROLL + net_profit, 2)
    roi_pct = round((net_profit / total_staked) * 100.0, 2) if total_staked > 0.0 else None
    win_rate = round(won_cnt / settled_cnt, 4) if settled_cnt > 0 else None

    return {
        "initial_bankroll": INITIAL_BANKROLL,
        "unit_stake": UNIT_STAKE,
        "current_bankroll": current_bankroll,
        "net_profit": net_profit,
        "total_staked": total_staked,
        "total_returned": total_returned,
        "roi_pct": roi_pct,
        "won_coupons_count": won_cnt,
        "lost_coupons_count": lost_cnt,
        "settled_coupons_count": settled_cnt,
        "pending_coupons_count": pending_cnt,
        "win_rate": win_rate,
        "disclaimer": COUPON_DISCLAIMER,
    }


def build_coupons_payload(
    frozen_coupons: Sequence[Mapping[str, Any]],
    settled_coupons: Sequence[Mapping[str, Any]],
    *,
    settled_matches: Sequence[Mapping[str, Any]] = (),
    finished_matches: Sequence[Any] = (),
    teams_by_id: Mapping[int, str] | None = None,
    season_by_league: Mapping[str, str] | None = None,
    model_version: str = CURRENT_MODEL_VERSION,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Dondurulmuş ve sonuçlanmış kuponlardan dist/coupons.json ve bulletin['coupons'] ağacını kurar."""
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    dedup_frozen = _deduplicate_coupons(
        frozen_coupons, model_version=model_version, sort_field="frozen_at"
    )
    dedup_settled = _deduplicate_coupons(
        settled_coupons, model_version=model_version, sort_field="settled_at"
    )
    settled_ids = {str(c["coupon_id"]) for c in dedup_settled}

    by_key, by_pair = _build_score_index(
        settled_matches,
        finished_matches,
        teams_by_id=teams_by_id,
        season_by_league=season_by_league,
    )

    active_out: list[dict[str, Any]] = []
    for coupon in dedup_frozen:
        if str(coupon["coupon_id"]) in settled_ids:
            continue
        live_copy = copy.deepcopy(coupon)
        try:
            frozen_dt = parse_utc_datetime(coupon["frozen_at"])
        except (KeyError, TypeError, ValueError):
            frozen_dt = now
        raw_legs = coupon.get("selections")
        if isinstance(raw_legs, Sequence):
            live_copy["selections"] = [
                _evaluate_single_leg(leg, _match_leg_score(leg, frozen_dt, by_key, by_pair))
                for leg in raw_legs
                if isinstance(leg, Mapping)
            ]
        live_copy["status"] = "PENDING"
        live_copy["net_profit"] = 0.0
        live_copy["settled_at"] = None
        active_out.append(live_copy)

    type_rank = {t: idx for idx, t in enumerate(COUPON_TYPE_ORDER)}
    active_out.sort(
        key=lambda c: (
            str(c.get("earliest_kickoff_utc") or ""),
            type_rank.get(str(c.get("coupon_type") or ""), 99),
            str(c.get("coupon_id") or ""),
        )
    )

    sorted_settled = sorted(
        dedup_settled,
        key=lambda c: (
            str(c.get("settled_at") or ""),
            str(c.get("earliest_kickoff_utc") or ""),
            str(c.get("coupon_id") or ""),
        ),
        reverse=True,
    )

    bankroll = summarize_coupon_bankroll(active_out, dedup_settled)
    return {
        "schema_version": COUPONS_SCHEMA_VERSION,
        "generated_at": now.isoformat(),
        "model_version": model_version,
        "disclaimer": COUPON_DISCLAIMER,
        "bankroll": bankroll,
        "active_coupons": active_out,
        "settled_coupons": sorted_settled[:_SETTLED_COUPONS_DISPLAY_LIMIT],
    }


def save_coupons_payload(payload: Mapping[str, Any], output_path: Path) -> Path:
    """Sanal kuponlar JSON sözlüğünü UTF-8 olarak atomik biçimde diske yazar."""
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
            json.dump(dict(payload), handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return target
