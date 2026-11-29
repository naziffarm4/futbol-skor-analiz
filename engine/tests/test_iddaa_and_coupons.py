"""GÖREV-18 Türkiye İddaa MBS kurallı sanal kupon motoru, kupon defteri ve %ROI karne testleri."""

from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from engine.bulletin import export_bulletin_file
from engine.cli import main as cli_main
from engine.config import DEFAULT_SEASON, LEAGUES, LeagueId
from engine.coupons import (
    COUPON_DISCLAIMER,
    EXPERIMENTAL_MARKETS,
    INITIAL_BANKROLL,
    UNIT_STAKE,
    CouponValidationError,
    build_coupons_payload,
    build_weekly_iddaa_coupons,
    freeze_coupons,
    load_ledger_records,
    resolve_bulletin_iddaa_odds,
    save_coupons_payload,
    settle_coupons,
    summarize_coupon_bankroll,
    validate_iddaa_coupon,
)
from engine.evaluator import build_track_record
from engine.ledger import CURRENT_MODEL_VERSION, canonical_match_key, merge_jsonl_records
from engine.models.schemas import (
    ALL_HT_FT_CODES,
    HT_FT_LABELS_TR,
    League,
    Match,
    MatchStatus,
    Team,
)
from engine.predictors.service import PredictionService
from engine.runner import RunnerStatus, run_full_cycle
from engine.scrapers.pipeline import LeaguePipelineResult


def _make_ht_ft_dist(overrides: dict[str, float] | None = None) -> list[dict[str, Any]]:
    probs: dict[str, float] = {
        "1/1": 0.27,
        "X/1": 0.21,
        "2/1": 0.05,
        "1/X": 0.06,
        "X/X": 0.15,
        "2/X": 0.05,
        "1/2": 0.03,
        "X/2": 0.07,
        "2/2": 0.11,
    }
    if overrides:
        probs.update(overrides)
    return [
        {"code": code, "label": HT_FT_LABELS_TR[code], "prob": float(probs[code])}
        for code in ALL_HT_FT_CODES
    ]


def _make_match(
    *,
    match_id: int,
    league_id: str,
    home_name: str,
    away_name: str,
    kickoff_iso: str,
    status: str = "SCHEDULED",
    p_home: float = 0.58,
    p_draw: float = 0.24,
    p_away: float = 0.18,
    p_over25: float = 0.62,
    p_btts_yes: float = 0.57,
    ht_ft_overrides: dict[str, float] | None = None,
    market_comparison: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ht_ft = _make_ht_ft_dist(ht_ft_overrides)
    top3 = sorted(ht_ft, key=lambda x: -float(x["prob"]))[:3]
    return {
        "id": match_id,
        "league_id": league_id,
        "round": 16,
        "match_date": kickoff_iso,
        "status": status,
        "home_team": {"id": match_id * 2, "league_id": league_id, "name": home_name},
        "away_team": {"id": match_id * 2 + 1, "league_id": league_id, "name": away_name},
        "prediction": {
            "id": match_id,
            "match_id": match_id,
            "predicted_home_score": 2,
            "predicted_away_score": 1,
            "predicted_ht_home_score": 1,
            "predicted_ht_away_score": 0,
            "ht_ft_prediction": str(top3[0]["code"]),
            "top_ht_ft_json": top3,
            "all_ht_ft_json": ht_ft,
            "confidence_rate": 0.65,
            "top_scores_json": [{"score": "2-1", "prob": 0.15}],
            "p_home": p_home,
            "p_draw": p_draw,
            "p_away": p_away,
            "p_over25": p_over25,
            "p_under25": round(1.0 - p_over25, 4),
            "p_btts_yes": p_btts_yes,
            "p_btts_no": round(1.0 - p_btts_yes, 4),
            "market_blended": False,
            "market_blend_weight": 0.0,
            "market_comparison": market_comparison,
        },
    }


def _make_bulletin(
    matches_by_league: dict[str, list[dict[str, Any]]],
    *,
    season: str = DEFAULT_SEASON,
) -> dict[str, Any]:
    leagues_payload: list[dict[str, Any]] = []
    total = 0
    for lid, meta in LEAGUES.items():
        ms = matches_by_league.get(lid.value, [])
        total += len(ms)
        leagues_payload.append(
            {
                "id": lid.value,
                "name": meta.name,
                "country": meta.country,
                "season": season,
                "next_round": 16,
                "played_matches_count": 12,
                "matches_count": len(ms),
                "injuries_count": 0,
                "matches": ms,
                "injuries": [],
            }
        )
    return {
        "season": season,
        "total_matches": total,
        "leagues": leagues_payload,
    }


def _make_iddaa_odds_entry(
    *,
    league_id: str,
    home_team: str,
    away_team: str,
    kickoff_utc: str,
    mbs: int = 1,
    odds_source: str = "Iddaa-TR",
    o1: float = 1.85,
    ox: float = 3.40,
    o2: float = 3.90,
) -> dict[str, Any]:
    return {
        "league_id": league_id,
        "home_team": home_team,
        "away_team": away_team,
        "kickoff_utc": kickoff_utc,
        "mbs": mbs,
        "odds_source": odds_source,
        "odds_1x2": {"1": o1, "X": ox, "2": o2},
        "odds_ou25": {"Alt": 1.92, "Üst": 1.76},
        "odds_btts": {"KG Var": 1.72, "KG Yok": 1.90},
        "odds_ht_ft": {
            "1/1": 2.75,
            "1/X": 13.0,
            "1/2": 28.0,
            "X/1": 4.50,
            "X/X": 5.10,
            "X/2": 8.50,
            "2/1": 22.0,
            "2/X": 13.0,
            "2/2": 6.40,
        },
    }


class IddaaAndCouponsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_validate_iddaa_coupon_mbs_violation_rejected(self) -> None:
        two_legs_with_mbs3 = [
            {
                "match_key": "super_lig|2025-2026|galatasaray|fenerbahce|2026-04-19",
                "mbs": 3,
                "odds": 1.85,
                "model_prob": 0.58,
            },
            {
                "match_key": "la_liga|2025-2026|real madrid|barcelona|2026-04-19",
                "mbs": 1,
                "odds": 2.10,
                "model_prob": 0.50,
            },
        ]
        with self.assertRaises(CouponValidationError):
            validate_iddaa_coupon(two_legs_with_mbs3)

        with self.assertRaises(CouponValidationError):
            validate_iddaa_coupon([])

        with self.assertRaises(CouponValidationError):
            validate_iddaa_coupon(
                [{"match_key": "m1", "mbs": 0, "odds": 1.80, "model_prob": 0.55}]
            )

    def test_validate_iddaa_coupon_duplicate_match_and_invalid_odds_rejected(self) -> None:
        dup_legs = [
            {
                "match_key": "super_lig|2025-2026|galatasaray|fenerbahce|2026-04-19",
                "mbs": 2,
                "odds": 1.85,
                "model_prob": 0.58,
            },
            {
                "match_key": "super_lig|2025-2026|galatasaray|fenerbahce|2026-04-19",
                "mbs": 2,
                "odds": 1.76,
                "model_prob": 0.62,
            },
        ]
        with self.assertRaises(CouponValidationError):
            validate_iddaa_coupon(dup_legs)

        for bad_odds in (1.0, 0.95, -2.0, float("nan"), float("inf")):
            with self.assertRaises(CouponValidationError):
                validate_iddaa_coupon(
                    [{"match_key": "m1", "mbs": 1, "odds": bad_odds, "model_prob": 0.55}]
                )

        for bad_prob in (0.0, -0.1, 1.05):
            with self.assertRaises(CouponValidationError):
                validate_iddaa_coupon(
                    [{"match_key": "m1", "mbs": 1, "odds": 1.85, "model_prob": bad_prob}]
                )

        valid_res = validate_iddaa_coupon(
            [
                {"match_key": "m1", "mbs": 2, "odds": 1.80, "model_prob": 0.56},
                {"match_key": "m2", "mbs": 1, "odds": 2.00, "model_prob": 0.52},
            ]
        )
        self.assertTrue(valid_res["mbs_satisfied"])
        self.assertEqual(valid_res["mbs_required"], 2)
        self.assertEqual(valid_res["total_odds"], 3.60)

    def test_build_weekly_coupons_generates_three_valid_coupons_and_skips_started(self) -> None:
        now = datetime(2026, 4, 17, 7, 0, tzinfo=UTC)
        started_iso = (now - timedelta(minutes=30)).isoformat()
        k1 = "2026-04-18T16:00:00+00:00"
        k2 = "2026-04-18T19:00:00+00:00"
        k3 = "2026-04-19T16:30:00+00:00"

        m_started = _make_match(
            match_id=1,
            league_id="super_lig",
            home_name="Beşiktaş",
            away_name="Trabzonspor",
            kickoff_iso=started_iso,
            p_home=0.75,
            p_draw=0.15,
            p_away=0.10,
        )
        m1 = _make_match(
            match_id=2,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            kickoff_iso=k1,
            p_home=0.60,
            p_draw=0.22,
            p_away=0.18,
            p_over25=0.64,
        )
        m2 = _make_match(
            match_id=3,
            league_id="premier_league",
            home_name="Arsenal",
            away_name="Chelsea",
            kickoff_iso=k2,
            p_home=0.59,
            p_draw=0.23,
            p_away=0.18,
            p_over25=0.61,
        )
        m3 = _make_match(
            match_id=4,
            league_id="la_liga",
            home_name="Real Madrid",
            away_name="Barcelona",
            kickoff_iso=k3,
            p_home=0.56,
            p_draw=0.24,
            p_away=0.20,
            p_over25=0.66,
        )

        bulletin = _make_bulletin(
            {
                "super_lig": [m_started, m1],
                "premier_league": [m2],
                "la_liga": [m3],
            }
        )
        odds_map = {
            canonical_match_key("super_lig", DEFAULT_SEASON, "Beşiktaş", "Trabzonspor", started_iso): (
                _make_iddaa_odds_entry(
                    league_id="super-lig",
                    home_team="Beşiktaş",
                    away_team="Trabzonspor",
                    kickoff_utc=started_iso,
                    mbs=1,
                )
            ),
            "super-lig:2026-04-18:galatasaray-vs-fenerbahce": _make_iddaa_odds_entry(
                league_id="super-lig",
                home_team="Galatasaray",
                away_team="Fenerbahçe",
                kickoff_utc=k1,
                mbs=2,
            ),
            "premier-league:2026-04-18:arsenal-vs-chelsea": _make_iddaa_odds_entry(
                league_id="premier-league",
                home_team="Arsenal",
                away_team="Chelsea",
                kickoff_utc=k2,
                mbs=2,
            ),
            "la-liga:2026-04-19:real-madrid-vs-barcelona": _make_iddaa_odds_entry(
                league_id="la-liga",
                home_team="Real Madrid",
                away_team="Barcelona",
                kickoff_utc=k3,
                mbs=3,
                odds_source="TheOddsAPI-Fallback",
            ),
        }

        coupons = build_weekly_iddaa_coupons(bulletin, odds_map, now_utc=now)
        self.assertEqual(len(coupons), 3)
        by_type = {c["coupon_type"]: c for c in coupons}
        self.assertEqual(set(by_type.keys()), {"model_3fold", "value_ev", "ht_ft_surprise"})

        started_key = canonical_match_key(
            "super_lig", DEFAULT_SEASON, "Beşiktaş", "Trabzonspor", started_iso
        )
        for c in coupons:
            validate_iddaa_coupon(c["selections"])
            self.assertTrue(c["mbs_satisfied"])
            self.assertGreaterEqual(c["legs_count"], c["mbs_required"])
            self.assertEqual(c["stake"], UNIT_STAKE)
            self.assertEqual(c["round_key"], "2026-W16")
            for sel in c["selections"]:
                self.assertNotEqual(sel["match_key"], started_key)
                self.assertEqual(sel["leg_status"], "PENDING")
                self.assertIsNone(sel["actual_result"])

        self.assertEqual(by_type["model_3fold"]["legs_count"], 3)
        self.assertEqual(by_type["model_3fold"]["odds_source"], "Karma (Iddaa-TR + Fallback)")
        self.assertGreater(by_type["value_ev"]["combined_ev"], 0.0)
        self.assertEqual(by_type["ht_ft_surprise"]["legs_count"], 2)
        self.assertTrue(
            all(s["market"] == "HT_FT" for s in by_type["ht_ft_surprise"]["selections"])
        )

    def test_fallback_odds_from_market_comparison_without_iddaa_tr(self) -> None:
        now = datetime(2026, 4, 17, 7, 0, tzinfo=UTC)
        matches: dict[str, list[dict[str, Any]]] = {"super_lig": []}
        for i, (h, a) in enumerate(
            [("Galatasaray", "Fenerbahçe"), ("Beşiktaş", "Trabzonspor"), ("Başakşehir", "Samsunspor")],
            start=1,
        ):
            matches["super_lig"].append(
                _make_match(
                    match_id=i,
                    league_id="super_lig",
                    home_name=h,
                    away_name=a,
                    kickoff_iso="2026-04-19T17:00:00+00:00",
                    p_home=0.60,
                    p_draw=0.22,
                    p_away=0.18,
                    market_comparison={
                        "p_home": 0.50,
                        "p_draw": 0.28,
                        "p_away": 0.22,
                        "p_over25": 0.54,
                        "bookmaker_count": 8,
                    },
                )
            )
        coupons = build_weekly_iddaa_coupons(_make_bulletin(matches), None, now_utc=now)
        self.assertGreaterEqual(len(coupons), 2)
        for c in coupons:
            self.assertEqual(c["odds_source"], "TheOddsAPI-Fallback")
            validate_iddaa_coupon(c["selections"])

    def test_freeze_coupons_pre_kickoff_lock_and_append_only_immutability(self) -> None:
        ledger_path = self.tmp_dir / "coupons_ledger.jsonl"
        kickoff = datetime(2026, 4, 18, 16, 0, tzinfo=UTC)
        t_pre1 = kickoff - timedelta(hours=10)
        t_pre2 = kickoff - timedelta(hours=2)
        t_post = kickoff + timedelta(minutes=1)

        m1 = _make_match(
            match_id=1,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            kickoff_iso=kickoff.isoformat(),
        )
        bulletin = _make_bulletin({"super_lig": [m1]})
        odds_initial = {
            canonical_match_key("super_lig", DEFAULT_SEASON, "Galatasaray", "Fenerbahçe", kickoff): (
                _make_iddaa_odds_entry(
                    league_id="super_lig",
                    home_team="Galatasaray",
                    away_team="Fenerbahçe",
                    kickoff_utc=kickoff.isoformat(),
                    mbs=1,
                    o1=1.90,
                )
            )
        }
        coupons_t1 = build_weekly_iddaa_coupons(bulletin, odds_initial, now_utc=t_pre1)
        self.assertEqual(len(coupons_t1), 1)
        self.assertEqual(coupons_t1[0]["coupon_type"], "value_ev")
        orig_odds = coupons_t1[0]["total_odds"]

        frozen_1 = freeze_coupons(coupons_t1, ledger_path, now_utc=t_pre1)
        self.assertEqual(len(frozen_1), 1)
        self.assertEqual(frozen_1[0]["frozen_at"], t_pre1.isoformat())

        # Oranlar daha sonra değişse bile dondurulmuş kupon ASLA ezilmez
        mutated = copy.deepcopy(coupons_t1)
        mutated[0]["total_odds"] = 4.99
        mutated[0]["selections"][0]["odds"] = 4.99
        frozen_2 = freeze_coupons(mutated, ledger_path, now_utc=t_pre2)
        self.assertEqual(len(frozen_2), 1)
        self.assertEqual(frozen_2[0]["total_odds"], orig_odds)
        self.assertEqual(frozen_2[0]["frozen_at"], t_pre1.isoformat())

        # Başlama düdüğü çalmış (kickoff <= now) yeni kupon dondurma kesin reddedilir
        late_new = copy.deepcopy(coupons_t1[0])
        late_new["coupon_id"] = "2026-W16:late_attempt"
        frozen_post = freeze_coupons([late_new], ledger_path, now_utc=t_post)
        self.assertEqual(len(frozen_post), 1)
        self.assertEqual(len(load_ledger_records(ledger_path)), 1)

        # merge_jsonl_records kupon defterinde en erken frozen_at kaydını korur
        backup_path = self.tmp_dir / "backup_coupons.jsonl"
        earlier = copy.deepcopy(frozen_1[0])
        earlier["frozen_at"] = (t_pre1 - timedelta(hours=3)).isoformat()
        backup_path.write_text(json.dumps(earlier) + "\n", encoding="utf-8")
        merged = merge_jsonl_records(
            ledger_path,
            backup_path,
            key_fields=("coupon_id", "model_version"),
            sort_field="frozen_at",
        )
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["frozen_at"], earlier["frozen_at"])

    def test_settle_coupons_won_lost_bankroll_and_roi_math(self) -> None:
        ledger_path = self.tmp_dir / "coupons_ledger.jsonl"
        settled_path = self.tmp_dir / "settled_coupons.jsonl"
        t_freeze = datetime(2026, 4, 17, 8, 0, tzinfo=UTC)
        t_settle = datetime(2026, 4, 20, 9, 0, tzinfo=UTC)
        k1 = "2026-04-18T16:00:00+00:00"
        k2 = "2026-04-19T18:00:00+00:00"
        k3 = "2026-04-25T19:00:00+00:00"

        mk1 = canonical_match_key("super_lig", DEFAULT_SEASON, "Galatasaray", "Fenerbahçe", k1)
        mk2 = canonical_match_key("premier_league", DEFAULT_SEASON, "Arsenal", "Chelsea", k2)
        mk3 = canonical_match_key("la_liga", DEFAULT_SEASON, "Real Madrid", "Barcelona", k3)

        won_coupon: dict[str, Any] = {
            "coupon_id": "2026-W16:value_ev",
            "coupon_type": "value_ev",
            "title": "Değer (Pozitif EV) Kuponu",
            "round_key": "2026-W16",
            "model_version": CURRENT_MODEL_VERSION,
            "frozen_at": t_freeze.isoformat(),
            "earliest_kickoff_utc": k1,
            "status": "PENDING",
            "mbs_required": 2,
            "legs_count": 2,
            "mbs_satisfied": True,
            "odds_source": "Iddaa-TR",
            "stake": 100.0,
            "total_odds": 3.50,
            "combined_model_prob": 0.34,
            "combined_ev": 0.19,
            "potential_return": 350.0,
            "net_profit": 0.0,
            "settled_at": None,
            "selections": [
                {
                    "match_key": mk1,
                    "league_id": "super_lig",
                    "league_name": "Süper Lig",
                    "home_team": "Galatasaray",
                    "away_team": "Fenerbahçe",
                    "kickoff_utc": k1,
                    "market": "1X2",
                    "selection": "MS 1",
                    "selection_code": "1",
                    "odds": 2.00,
                    "model_prob": 0.58,
                    "edge_ev": 0.16,
                    "mbs": 2,
                    "odds_source": "Iddaa-TR",
                    "leg_status": "PENDING",
                    "actual_result": None,
                },
                {
                    "match_key": mk2,
                    "league_id": "premier_league",
                    "league_name": "Premier League",
                    "home_team": "Arsenal",
                    "away_team": "Chelsea",
                    "kickoff_utc": k2,
                    "market": "OU25",
                    "selection": "2.5 Üst",
                    "selection_code": "Üst",
                    "odds": 1.75,
                    "model_prob": 0.5862,
                    "edge_ev": 0.0259,
                    "mbs": 1,
                    "odds_source": "Iddaa-TR",
                    "leg_status": "PENDING",
                    "actual_result": None,
                },
            ],
        }
        lost_coupon = copy.deepcopy(won_coupon)
        lost_coupon["coupon_id"] = "2026-W16:model_3fold"
        lost_coupon["coupon_type"] = "model_3fold"
        lost_coupon["selections"][1]["market"] = "BTTS"
        lost_coupon["selections"][1]["selection"] = "KG Yok"
        lost_coupon["selections"][1]["selection_code"] = "KG Yok"

        pending_coupon = copy.deepcopy(won_coupon)
        pending_coupon["coupon_id"] = "2026-W17:value_ev"
        pending_coupon["selections"][1]["match_key"] = mk3
        pending_coupon["selections"][1]["home_team"] = "Real Madrid"
        pending_coupon["selections"][1]["away_team"] = "Barcelona"
        pending_coupon["selections"][1]["league_id"] = "la_liga"
        pending_coupon["selections"][1]["kickoff_utc"] = k3

        frozen = freeze_coupons(
            [won_coupon, lost_coupon, pending_coupon], ledger_path, now_utc=t_freeze
        )
        self.assertEqual(len(frozen), 3)

        finished = [
            {
                "match_key": mk1,
                "league_id": "super_lig",
                "home_team": "Galatasaray",
                "away_team": "Fenerbahçe",
                "match_date": k1,
                "status": "FINISHED",
                "home_score": 2,
                "away_score": 0,
                "ht_home_score": 1,
                "ht_away_score": 0,
            },
            {
                "match_key": mk2,
                "league_id": "premier_league",
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "match_date": k2,
                "status": "FINISHED",
                "home_score": 2,
                "away_score": 1,
                "ht_home_score": 1,
                "ht_away_score": 1,
            },
        ]

        settled_1 = settle_coupons(frozen, [], finished, settled_path, now_utc=t_settle)
        self.assertEqual(len(settled_1), 2)
        # İdempotens kontrolü
        settled_2 = settle_coupons(
            frozen, [], finished, settled_path, now_utc=t_settle + timedelta(hours=2)
        )
        self.assertEqual(len(settled_2), 2)
        self.assertEqual(len(load_ledger_records(settled_path)), 2)

        by_cid = {c["coupon_id"]: c for c in settled_2}
        self.assertEqual(by_cid["2026-W16:value_ev"]["status"], "WON")
        self.assertEqual(by_cid["2026-W16:value_ev"]["net_profit"], 250.0)
        self.assertEqual(by_cid["2026-W16:model_3fold"]["status"], "LOST")
        self.assertEqual(by_cid["2026-W16:model_3fold"]["net_profit"], -100.0)

        payload = build_coupons_payload(
            frozen, settled_2, finished_matches=finished, now_utc=t_settle
        )
        self.assertEqual(len(payload["active_coupons"]), 1)
        # Aktif kuponun biten ilk bacağı canlı WON olarak güncellenirken 2. bacak PENDING kalır
        active_legs = payload["active_coupons"][0]["selections"]
        self.assertEqual(active_legs[0]["leg_status"], "WON")
        self.assertEqual(active_legs[0]["actual_result"], "2-0 (İY 1-0)")
        self.assertEqual(active_legs[1]["leg_status"], "PENDING")

        bankroll = payload["bankroll"]
        self.assertEqual(bankroll["initial_bankroll"], INITIAL_BANKROLL)
        self.assertEqual(bankroll["unit_stake"], UNIT_STAKE)
        self.assertEqual(bankroll["won_coupons_count"], 1)
        self.assertEqual(bankroll["lost_coupons_count"], 1)
        self.assertEqual(bankroll["settled_coupons_count"], 2)
        self.assertEqual(bankroll["pending_coupons_count"], 1)
        self.assertEqual(bankroll["total_staked"], 200.0)
        self.assertEqual(bankroll["total_returned"], 350.0)
        self.assertEqual(bankroll["net_profit"], 150.0)
        self.assertEqual(bankroll["current_bankroll"], 1150.0)
        self.assertEqual(bankroll["roi_pct"], 75.0)
        self.assertEqual(bankroll["win_rate"], 0.5)
        self.assertEqual(bankroll["disclaimer"], COUPON_DISCLAIMER)

        tr = build_track_record([], [], coupon_bankroll=bankroll, now_utc=t_settle)
        self.assertEqual(tr["coupon_bankroll"]["current_bankroll"], 1150.0)
        saved_path = save_coupons_payload(payload, self.tmp_dir / "coupons.json")
        self.assertTrue(saved_path.is_file())

    def test_ht_ft_coupon_settlement_with_and_without_ht_scores(self) -> None:
        ledger_path = self.tmp_dir / "htft_ledger.jsonl"
        settled_path = self.tmp_dir / "htft_settled.jsonl"
        t_freeze = datetime(2026, 4, 17, 7, 0, tzinfo=UTC)
        t_settle = datetime(2026, 4, 20, 8, 0, tzinfo=UTC)
        k1 = "2026-04-18T17:00:00+00:00"
        k2 = "2026-04-19T17:00:00+00:00"

        mk1 = canonical_match_key("super_lig", DEFAULT_SEASON, "Galatasaray", "Fenerbahçe", k1)
        mk2 = canonical_match_key("la_liga", DEFAULT_SEASON, "Real Madrid", "Barcelona", k2)

        htft_coupon: dict[str, Any] = {
            "coupon_id": "2026-W16:ht_ft_surprise",
            "coupon_type": "ht_ft_surprise",
            "title": "İY/MS Sürpriz Kuponu",
            "round_key": "2026-W16",
            "model_version": CURRENT_MODEL_VERSION,
            "frozen_at": t_freeze.isoformat(),
            "earliest_kickoff_utc": k1,
            "status": "PENDING",
            "mbs_required": 2,
            "legs_count": 2,
            "mbs_satisfied": True,
            "odds_source": "Iddaa-TR",
            "stake": 100.0,
            "total_odds": 12.38,
            "combined_model_prob": 0.0567,
            "combined_ev": -0.2981,
            "potential_return": 1238.0,
            "net_profit": 0.0,
            "settled_at": None,
            "selections": [
                {
                    "match_key": mk1,
                    "league_id": "super_lig",
                    "league_name": "Süper Lig",
                    "home_team": "Galatasaray",
                    "away_team": "Fenerbahçe",
                    "kickoff_utc": k1,
                    "market": "HT_FT",
                    "selection": "İY/MS X/1",
                    "selection_code": "X/1",
                    "odds": 4.50,
                    "model_prob": 0.21,
                    "edge_ev": -0.055,
                    "mbs": 2,
                    "odds_source": "Iddaa-TR",
                    "leg_status": "PENDING",
                    "actual_result": None,
                },
                {
                    "match_key": mk2,
                    "league_id": "la_liga",
                    "league_name": "La Liga",
                    "home_team": "Real Madrid",
                    "away_team": "Barcelona",
                    "kickoff_utc": k2,
                    "market": "HT_FT",
                    "selection": "İY/MS 1/1",
                    "selection_code": "1/1",
                    "odds": 2.75,
                    "model_prob": 0.27,
                    "edge_ev": -0.2575,
                    "mbs": 2,
                    "odds_source": "Iddaa-TR",
                    "leg_status": "PENDING",
                    "actual_result": None,
                },
            ],
        }
        frozen = freeze_coupons([htft_coupon], ledger_path, now_utc=t_freeze)

        # 1. Aşama: MS her iki bacakta da '1' bitti ama ilk maçın İY skoru henüz yok -> PENDING beklemeli!
        settled_matches_no_ht: list[dict[str, Any]] = [
            {
                "match_key": mk1,
                "league_id": "super_lig",
                "home_team": "Galatasaray",
                "away_team": "Fenerbahçe",
                "kickoff_utc": k1,
                "home_score": 2,
                "away_score": 1,
                "actual_ht_home_score": None,
                "actual_ht_away_score": None,
            },
            {
                "match_key": mk2,
                "league_id": "la_liga",
                "home_team": "Real Madrid",
                "away_team": "Barcelona",
                "kickoff_utc": k2,
                "home_score": 3,
                "away_score": 0,
                "actual_ht_home_score": 2,
                "actual_ht_away_score": 0,
            },
        ]
        settled_hold = settle_coupons(
            frozen, settled_matches_no_ht, [], settled_path, now_utc=t_settle
        )
        self.assertEqual(len(settled_hold), 0)

        # 2. Aşama: İY 1-1 skoru geldiğinde X/1 ve 1/1 ikisi de tutar -> WON!
        settled_matches_with_ht = copy.deepcopy(settled_matches_no_ht)
        settled_matches_with_ht[0]["actual_ht_home_score"] = 1
        settled_matches_with_ht[0]["actual_ht_away_score"] = 1
        settled_won = settle_coupons(
            frozen, settled_matches_with_ht, [], settled_path, now_utc=t_settle
        )
        self.assertEqual(len(settled_won), 1)
        self.assertEqual(settled_won[0]["status"], "WON")
        self.assertEqual(settled_won[0]["net_profit"], 1138.0)
        self.assertEqual(settled_won[0]["selections"][0]["actual_result"], "2-1 (İY 1-1)")

        # 3. Aşama: MS zaten ters bittiyse (örn. 1/1 seçildi ama MS 0-2 bitti) İY skoru olmasa da LOST sonuçlanır!
        settled_path_lost = self.tmp_dir / "htft_lost.jsonl"
        ft_contradicts: list[dict[str, Any]] = [
            {
                "match_key": mk1,
                "league_id": "super_lig",
                "home_team": "Galatasaray",
                "away_team": "Fenerbahçe",
                "kickoff_utc": k1,
                "home_score": 0,
                "away_score": 2,
                "ht_home_score": None,
                "ht_away_score": None,
            },
            settled_matches_with_ht[1],
        ]
        settled_lost = settle_coupons(
            frozen, ft_contradicts, [], settled_path_lost, now_utc=t_settle
        )
        self.assertEqual(len(settled_lost), 1)
        self.assertEqual(settled_lost[0]["status"], "LOST")
        self.assertEqual(settled_lost[0]["net_profit"], -100.0)

    def test_export_bulletin_and_cli_emit_coupons_and_bankroll(self) -> None:
        now = datetime.now(UTC)
        future_kickoff = now + timedelta(days=2)
        past_kickoff = now - timedelta(days=4)

        def _mock_league_res(lid: LeagueId, idx: int) -> LeaguePipelineResult:
            meta = LEAGUES[lid]
            base = idx * 10
            lg = League(id=lid, name=meta.name, country=meta.country, season=meta.season)
            teams = [
                Team(id=base + 1, league_id=lid, name=f"{meta.name} Ev", short_name="EV"),
                Team(id=base + 2, league_id=lid, name=f"{meta.name} Dep", short_name="DEP"),
            ]
            matches = [
                Match(
                    id=base + 101,
                    league_id=lid,
                    home_team_id=base + 1,
                    away_team_id=base + 2,
                    match_date=past_kickoff,
                    round=1,
                    status=MatchStatus.FINISHED,
                    home_score=2,
                    away_score=1,
                    ht_home_score=1,
                    ht_away_score=0,
                ),
                Match(
                    id=base + 102,
                    league_id=lid,
                    home_team_id=base + 2,
                    away_team_id=base + 1,
                    match_date=future_kickoff,
                    round=2,
                    status=MatchStatus.SCHEDULED,
                ),
            ]
            return LeaguePipelineResult(
                league=lg,
                teams=teams,
                matches=matches,
                injuries=[],
                market_odds={(base + 2, base + 1): {"p_home": 0.45, "p_draw": 0.28, "p_away": 0.27}},
                persisted=False,
            )

        pipeline = MagicMock()
        pipeline.run_league.side_effect = lambda lid, *, persist=True: _mock_league_res(
            lid, list(LEAGUES.keys()).index(lid) + 1
        )
        cycle = run_full_cycle(
            leagues=None,
            persist=False,
            only_next_round=True,
            status_tracker=RunnerStatus(),
            ingestion_pipeline=pipeline,
            prediction_service=PredictionService(),
        )

        out_dir = self.tmp_dir / "dist"
        bulletin_path = out_dir / "bulletin.json"
        ledger_dir = out_dir / "ledger"

        exported = export_bulletin_file(cycle, bulletin_path, ledger_dir=ledger_dir)
        self.assertIn("coupons", exported)
        self.assertIn("coupon_bankroll", exported["track_record"])
        self.assertTrue((out_dir / "coupons.json").is_file())
        self.assertTrue((ledger_dir / "coupons_ledger.jsonl").is_file())
        self.assertGreaterEqual(len(exported["coupons"]["active_coupons"]), 1)

        cli_dir = self.tmp_dir / "cli_dist"
        buf = io.StringIO()
        with (
            patch("engine.cli.run_full_cycle", return_value=cycle),
            patch("engine.cli.save_snapshot", return_value=self.tmp_dir / "snap.json"),
            redirect_stdout(buf),
        ):
            rc = cli_main(
                [
                    "--export-bulletin",
                    str(cli_dir / "bulletin.json"),
                    "--ledger-dir",
                    str(cli_dir / "ledger"),
                    "--dry-run",
                ]
            )
        self.assertEqual(rc, 0)
        cli_out = json.loads(buf.getvalue())
        self.assertIn("active_coupons", cli_out)
        self.assertIn("settled_coupons", cli_out)
        self.assertGreaterEqual(cli_out["active_coupons"], 1)

    def test_empty_bankroll_summary_defaults(self) -> None:
        summary = summarize_coupon_bankroll()
        self.assertEqual(summary["initial_bankroll"], 1000.0)
        self.assertEqual(summary["current_bankroll"], 1000.0)
        self.assertIsNone(summary["roi_pct"])
        self.assertIsNone(summary["win_rate"])

    def test_resolve_bulletin_iddaa_odds_integrates_with_iddaa_tr_contract(self) -> None:
        k1 = "2026-04-19T16:00:00+00:00"
        m1 = _make_match(
            match_id=1,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            kickoff_iso=k1,
        )
        bulletin = _make_bulletin({"super_lig": [m1]})
        expected_entry = _make_iddaa_odds_entry(
            league_id="super-lig",
            home_team="Galatasaray",
            away_team="Fenerbahçe",
            kickoff_utc=k1,
            mbs=2,
        )
        fake_mod = types.ModuleType("engine.scrapers.sources.iddaa_tr")

        def _fake_resolver(
            bul: Any,
            *,
            cycle_iddaa_odds: Any = None,
            cycle_market_odds: Any = None,
            allow_network: bool = True,
        ) -> dict[str, dict[str, Any]]:
            return {"super-lig:2026-04-19:galatasaray-vs-fenerbahce": expected_entry}

        fake_mod.resolve_iddaa_odds_for_bulletin = _fake_resolver  # type: ignore[attr-defined]
        with patch.dict(sys.modules, {"engine.scrapers.sources.iddaa_tr": fake_mod}):
            resolved = resolve_bulletin_iddaa_odds(bulletin, allow_network=False)
        self.assertIn("super-lig:2026-04-19:galatasaray-vs-fenerbahce", resolved)

    def test_experimental_markets_excluded_from_generated_standard_and_ev_coupons(self) -> None:
        self.assertEqual(EXPERIMENTAL_MARKETS, frozenset({"OU25", "BTTS"}))
        now = datetime(2026, 4, 17, 7, 0, tzinfo=UTC)
        k1 = "2026-04-18T16:00:00+00:00"
        k2 = "2026-04-18T19:00:00+00:00"
        k3 = "2026-04-19T16:30:00+00:00"

        # OU25 ve BTTS kasıtlı olarak çok yüksek olasılık/EV'ye sahip olsa dahi yeni kuponlara giremez
        m1 = _make_match(
            match_id=11,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            kickoff_iso=k1,
            p_home=0.58,
            p_draw=0.24,
            p_away=0.18,
            p_over25=0.88,
            p_btts_yes=0.86,
        )
        m2 = _make_match(
            match_id=12,
            league_id="premier_league",
            home_name="Arsenal",
            away_name="Chelsea",
            kickoff_iso=k2,
            p_home=0.57,
            p_draw=0.25,
            p_away=0.18,
            p_over25=0.85,
            p_btts_yes=0.84,
        )
        m3 = _make_match(
            match_id=13,
            league_id="la_liga",
            home_name="Real Madrid",
            away_name="Barcelona",
            kickoff_iso=k3,
            p_home=0.56,
            p_draw=0.24,
            p_away=0.20,
            p_over25=0.87,
            p_btts_yes=0.85,
        )
        bulletin = _make_bulletin(
            {"super_lig": [m1], "premier_league": [m2], "la_liga": [m3]}
        )
        odds_map = {}
        for lg_id, h_name, a_name, kick in (
            ("super_lig", "Galatasaray", "Fenerbahçe", k1),
            ("premier_league", "Arsenal", "Chelsea", k2),
            ("la_liga", "Real Madrid", "Barcelona", k3),
        ):
            entry = _make_iddaa_odds_entry(
                league_id=lg_id,
                home_team=h_name,
                away_team=a_name,
                kickoff_utc=kick,
                mbs=2,
                o1=1.90,
            )
            entry["odds_ou25"] = {"Üst": 2.40, "Alt": 1.60}
            entry["odds_btts"] = {"KG Var": 2.35, "KG Yok": 1.62}
            odds_map[canonical_match_key(lg_id, DEFAULT_SEASON, h_name, a_name, kick)] = entry

        coupons = build_weekly_iddaa_coupons(bulletin, odds_map, now_utc=now)
        by_type = {c["coupon_type"]: c for c in coupons}
        self.assertEqual(set(by_type.keys()), {"model_3fold", "value_ev", "ht_ft_surprise"})
        for ctype in ("model_3fold", "value_ev"):
            for leg in by_type[ctype]["selections"]:
                self.assertEqual(leg["market"], "1X2")
                self.assertNotIn(leg["market"], EXPERIMENTAL_MARKETS)
        for leg in by_type["ht_ft_surprise"]["selections"]:
            self.assertEqual(leg["market"], "HT_FT")


if __name__ == "__main__":
    unittest.main()
