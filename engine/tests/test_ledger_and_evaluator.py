"""GÖREV-16 değişmez tahmin defteri (ledger) ve prospektif karne (evaluator) birim testleri."""

from __future__ import annotations

import copy
import io
import json
import math
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from engine.backtest.metrics import (
    binary_brier_score,
    multiclass_brier_score,
    multiclass_log_loss,
    ranked_probability_score,
)
from engine.bulletin import export_bulletin_file
from engine.cli import main as cli_main
from engine.config import DEFAULT_SEASON, LEAGUES, PROJECT_ROOT, LeagueId
from engine.evaluator import build_track_record, save_track_record, settle_finished_matches
from engine.ledger import (
    CURRENT_MODEL_VERSION,
    canonical_match_key,
    freeze_bulletin_predictions,
    load_ledger_records,
    merge_jsonl_records,
)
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
from engine.scrapers.fusion import cross_validate_match_scores
from engine.scrapers.pipeline import LeaguePipelineResult
from engine.scrapers.sources.api_football import ApiFootballLeagueData
from engine.scrapers.sources.football_data import FootballDataLeagueData, FootballDataMatchRow


def _make_all_ht_ft(probs_by_code: dict[str, float] | None = None) -> list[dict[str, Any]]:
    default_probs: dict[str, float] = {
        "1/1": 0.28,
        "X/1": 0.22,
        "2/1": 0.05,
        "1/X": 0.06,
        "X/X": 0.14,
        "2/X": 0.05,
        "1/2": 0.03,
        "X/2": 0.07,
        "2/2": 0.10,
    }
    src = probs_by_code or default_probs
    return [
        {"code": code, "label": HT_FT_LABELS_TR[code], "prob": float(src[code])}
        for code in ALL_HT_FT_CODES
    ]


def _make_bulletin_match(
    *,
    match_id: int = 101,
    league_id: str = "super_lig",
    round_no: int = 14,
    home_name: str = "Galatasaray",
    away_name: str = "Fenerbahçe",
    match_date: str = "2026-12-05T17:00:00+00:00",
    status: str = "SCHEDULED",
    pred_home: int = 2,
    pred_away: int = 1,
    p_home: float = 0.55,
    p_draw: float = 0.25,
    p_away: float = 0.20,
    p_over25: float = 0.62,
    p_btts_yes: float = 0.58,
    ht_ft_prediction: str = "1/1",
    market_comparison: dict[str, Any] | None = None,
    all_ht_ft: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    ht_ft_rows = all_ht_ft or _make_all_ht_ft()
    sorted_top3 = sorted(ht_ft_rows, key=lambda x: -float(x["prob"]))[:3]
    return {
        "id": match_id,
        "league_id": league_id,
        "round": round_no,
        "match_date": match_date,
        "status": status,
        "home_team": {"id": 1, "league_id": league_id, "name": home_name, "short_name": home_name},
        "away_team": {"id": 2, "league_id": league_id, "name": away_name, "short_name": away_name},
        "prediction": {
            "id": match_id,
            "match_id": match_id,
            "predicted_home_score": pred_home,
            "predicted_away_score": pred_away,
            "predicted_ht_home_score": 1,
            "predicted_ht_away_score": 0,
            "ht_ft_prediction": ht_ft_prediction,
            "top_ht_ft_json": sorted_top3,
            "all_ht_ft_json": ht_ft_rows,
            "confidence_rate": 0.64,
            "top_scores_json": [{"score": f"{pred_home}-{pred_away}", "prob": 0.16}],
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


def _wrap_bulletin(
    matches_by_league: dict[str, list[dict[str, Any]]],
    *,
    season: str = DEFAULT_SEASON,
) -> dict[str, Any]:
    leagues_list: list[dict[str, Any]] = []
    total = 0
    for lid, meta in LEAGUES.items():
        m_list = matches_by_league.get(lid.value, [])
        total += len(m_list)
        leagues_list.append(
            {
                "id": lid.value,
                "name": meta.name,
                "country": meta.country,
                "season": season,
                "next_round": 14,
                "played_matches_count": 10,
                "matches_count": len(m_list),
                "injuries_count": 0,
                "matches": m_list,
                "injuries": [],
            }
        )
    return {
        "season": season,
        "total_matches": total,
        "leagues": leagues_list,
    }


class LedgerAndEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_canonical_match_key_determinism_and_club_variants(self) -> None:
        tz_plus3 = timezone(timedelta(hours=3))
        dt_local = datetime(2026, 12, 6, 1, 30, tzinfo=tz_plus3)  # UTC: 2026-12-05 22:30
        key_a = canonical_match_key(
            "SUPER_LIG",
            "2025-2026",
            "Galatasaray SK",
            "Fenerbahçe",
            dt_local,
        )
        key_b = canonical_match_key(
            "super_lig",
            "2025-2026",
            "Galatasaray",
            "Fenerbahce SK",
            "2026-12-05T22:30:00Z",
        )
        self.assertEqual(key_a, key_b)
        self.assertTrue(key_a.endswith("|2026-12-05"))

        key_psg_1 = canonical_match_key(
            "ligue_1", "2025-2026", "PSG", "Olympique de Marseille", "2026-12-07"
        )
        key_psg_2 = canonical_match_key(
            "ligue_1", "2025-2026", "Paris Saint-Germain", "Marsilya", "2026-12-07T20:00:00Z"
        )
        self.assertEqual(key_psg_1, key_psg_2)

    def test_strict_pre_kickoff_immutability_and_append_only_versions(self) -> None:
        ledger_path = self.tmp_dir / "predictions_ledger.jsonl"
        kickoff = datetime(2026, 12, 5, 17, 0, tzinfo=UTC)
        t0 = kickoff - timedelta(hours=12)
        t1 = kickoff - timedelta(hours=2)
        t2_started = kickoff + timedelta(minutes=5)

        m_initial = _make_bulletin_match(
            match_date=kickoff.isoformat(),
            p_home=0.55,
            p_draw=0.25,
            p_away=0.20,
        )
        bulletin_t0 = _wrap_bulletin({"super_lig": [m_initial]})
        frozen_t0 = freeze_bulletin_predictions(bulletin_t0, ledger_path, now_utc=t0)
        self.assertEqual(len(frozen_t0), 1)
        self.assertAlmostEqual(frozen_t0[0]["p_home"], 0.55)
        self.assertEqual(frozen_t0[0]["frozen_at"], t0.isoformat())

        # 1) Maç öncesi t1 anında olasılıklar değişse bile ilk dondurulmuş kayıt ASLA ezilmez
        m_changed_pre = copy.deepcopy(m_initial)
        m_changed_pre["prediction"]["p_home"] = 0.72
        m_changed_pre["prediction"]["p_draw"] = 0.18
        m_changed_pre["prediction"]["p_away"] = 0.10
        # Aynı hafta/fikstür için yayın saati hafif kaymış olsa dahi çift kayıt açılmaz
        m_changed_pre["match_date"] = (kickoff + timedelta(hours=8)).isoformat()
        frozen_t1 = freeze_bulletin_predictions(
            _wrap_bulletin({"super_lig": [m_changed_pre]}),
            ledger_path,
            now_utc=t1,
        )
        self.assertEqual(len(frozen_t1), 1)
        self.assertAlmostEqual(frozen_t1[0]["p_home"], 0.55)
        self.assertEqual(frozen_t1[0]["frozen_at"], t0.isoformat())

        # 2) Maç başladıktan sonra (t2 >= kickoff) ne mevcut kayıt değişir ne de başlamış yeni maç eklenir
        m_already_started_new = _make_bulletin_match(
            match_id=102,
            home_name="Beşiktaş",
            away_name="Trabzonspor",
            match_date=kickoff.isoformat(),
            p_home=0.48,
            p_draw=0.28,
            p_away=0.24,
        )
        frozen_t2 = freeze_bulletin_predictions(
            _wrap_bulletin({"super_lig": [m_changed_pre, m_already_started_new]}),
            ledger_path,
            now_utc=t2_started,
        )
        self.assertEqual(len(frozen_t2), 1)
        self.assertAlmostEqual(frozen_t2[0]["p_home"], 0.55)

        # 3) Farklı model_version ile maç başlamadan önce (t1 < kickoff) append-only ikinci satır eklenir
        frozen_v5 = freeze_bulletin_predictions(
            _wrap_bulletin({"super_lig": [m_initial]}),
            ledger_path,
            now_utc=t1,
            model_version="dc_mle_v5_exp",
        )
        self.assertEqual(len(frozen_v5), 2)
        disk_rows = load_ledger_records(ledger_path)
        self.assertEqual(len(disk_rows), 2)
        self.assertEqual(disk_rows[0]["model_version"], CURRENT_MODEL_VERSION)
        self.assertAlmostEqual(disk_rows[0]["p_home"], 0.55)
        self.assertEqual(disk_rows[1]["model_version"], "dc_mle_v5_exp")

    def test_merge_jsonl_records_keeps_earliest_freeze(self) -> None:
        primary = self.tmp_dir / "primary.jsonl"
        backup = self.tmp_dir / "backup.jsonl"
        later_rec = {
            "match_key": "super_lig|s|galatasaray|fenerbahce|2026-12-05",
            "model_version": CURRENT_MODEL_VERSION,
            "frozen_at": "2026-12-05T10:00:00+00:00",
            "p_home": 0.61,
        }
        earlier_rec = {
            "match_key": "super_lig|s|galatasaray|fenerbahce|2026-12-05",
            "model_version": CURRENT_MODEL_VERSION,
            "frozen_at": "2026-12-04T07:00:00+00:00",
            "p_home": 0.55,
        }
        extra_rec = {
            "match_key": "la_liga|s|real madrid|barcelona|2026-12-06",
            "model_version": CURRENT_MODEL_VERSION,
            "frozen_at": "2026-12-04T07:00:00+00:00",
            "p_home": 0.46,
        }
        primary.write_text(json.dumps(later_rec) + "\n", encoding="utf-8")
        backup.write_text(
            json.dumps(earlier_rec) + "\n" + json.dumps(extra_rec) + "\n",
            encoding="utf-8",
        )
        merged = merge_jsonl_records(primary, backup)
        self.assertEqual(len(merged), 2)
        by_k = {r["match_key"]: r for r in load_ledger_records(primary)}
        self.assertAlmostEqual(
            by_k["super_lig|s|galatasaray|fenerbahce|2026-12-05"]["p_home"],
            0.55,
        )
        self.assertEqual(
            by_k["super_lig|s|galatasaray|fenerbahce|2026-12-05"]["frozen_at"],
            "2026-12-04T07:00:00+00:00",
        )

    def test_ht_score_propagation_and_non_db_strip(self) -> None:
        teams = [
            Team(id=1, league_id=LeagueId.SUPER_LIG, name="Galatasaray"),
            Team(id=2, league_id=LeagueId.SUPER_LIG, name="Fenerbahçe"),
            Team(id=3, league_id=LeagueId.SUPER_LIG, name="Beşiktaş"),
        ]
        matches = [
            Match(
                id=10,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=1,
                away_team_id=2,
                match_date=datetime(2026, 11, 20, 17, 0, tzinfo=UTC),
                round=12,
                status=MatchStatus.FINISHED,
                home_score=2,
                away_score=1,
            ),
            Match(
                id=11,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=2,
                away_team_id=3,
                match_date=datetime(2026, 11, 21, 17, 0, tzinfo=UTC),
                round=12,
                status=MatchStatus.FINISHED,
                home_score=1,
                away_score=1,
            ),
        ]
        fd = FootballDataLeagueData(
            league_id=LeagueId.SUPER_LIG,
            season_code="2526",
            matches=[
                FootballDataMatchRow(
                    home_team="Galatasaray",
                    away_team="Fenerbahce",
                    match_date="2026-11-20",
                    fthg=2,
                    ftag=1,
                    hthg=0,
                    htag=0,
                )
            ],
        )
        af = ApiFootballLeagueData(
            league_id=LeagueId.SUPER_LIG,
            season_year=2025,
            ht_scores={("Fenerbahçe SK", "Beşiktaş JK"): (1, 0)},
        )
        updated, confirmed = cross_validate_match_scores(
            matches,
            teams,
            football_data=fd,
            api_football_data=af,
        )
        self.assertEqual(confirmed, 1)
        self.assertEqual((updated[0].ht_home_score, updated[0].ht_away_score), (0, 0))
        self.assertEqual((updated[1].ht_home_score, updated[1].ht_away_score), (1, 0))
        db_payload = updated[0].to_db_payload()
        self.assertNotIn("ht_home_score", db_payload)
        self.assertNotIn("ht_away_score", db_payload)

    def test_prospective_settlement_metrics_market_comparison_and_idempotency(self) -> None:
        ledger_path = self.tmp_dir / "ledger.jsonl"
        settled_path = self.tmp_dir / "settled.jsonl"
        t_freeze = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
        t_settle = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

        # Maç 1 (Süper Lig): FT + HT mevcut, piyasa kıyaslı, model piyasayı yeniyor
        # Gerçek skor: 2-1, İY: 0-0 -> actual_ht_ft = X/1 (2. sırada -> Top-1 False, Top-3 True)
        m1 = _make_bulletin_match(
            match_id=1,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            match_date="2026-12-05T17:00:00+00:00",
            pred_home=2,
            pred_away=1,
            p_home=0.60,
            p_draw=0.25,
            p_away=0.15,
            p_over25=0.65,
            p_btts_yes=0.60,
            ht_ft_prediction="1/1",
            market_comparison={
                "p_home": 0.45,
                "p_draw": 0.30,
                "p_away": 0.25,
                "bookmaker_count": 12,
            },
        )
        # Maç 2 (Premier League): Yalnızca FT mevcut (HT None), yayın günü 1 gün kaymış
        m2 = _make_bulletin_match(
            match_id=2,
            league_id="premier_league",
            home_name="Arsenal",
            away_name="Chelsea",
            match_date="2026-12-06T16:30:00+00:00",
            pred_home=1,
            pred_away=1,
            p_home=0.50,
            p_draw=0.30,
            p_away=0.20,
            p_over25=0.40,
            p_btts_yes=0.55,
            ht_ft_prediction="X/X",
        )
        # Maç 3 (La Liga): Henüz oynanmadı (pending kalmalı)
        m3_pending = _make_bulletin_match(
            match_id=3,
            league_id="la_liga",
            home_name="Real Madrid",
            away_name="Barcelona",
            match_date="2026-12-12T20:00:00+00:00",
        )

        bulletin = _wrap_bulletin(
            {
                "super_lig": [m1],
                "premier_league": [m2],
                "la_liga": [m3_pending],
            },
            season="2025-2026",
        )
        ledger_records = freeze_bulletin_predictions(bulletin, ledger_path, now_utc=t_freeze)
        self.assertEqual(len(ledger_records), 3)

        # Sahte sonradan dondurulmuş (frozen_at >= kickoff) kayıt prospektif kilit tarafından reddedilmeli
        retroactive_fake = dict(ledger_records[0])
        retroactive_fake["match_key"] = "ligue_1|2025-2026|psg|monaco|2026-12-05"
        retroactive_fake["league_id"] = "ligue_1"
        retroactive_fake["home_team"] = "PSG"
        retroactive_fake["away_team"] = "Monaco"
        retroactive_fake["kickoff_utc"] = "2026-12-05T19:00:00+00:00"
        retroactive_fake["frozen_at"] = "2026-12-05T19:05:00+00:00"
        all_ledger = [*ledger_records, retroactive_fake]

        finished_inputs = [
            {
                "league_id": "super_lig",
                "season": "2025-2026",
                "home_team": "Galatasaray SK",
                "away_team": "Fenerbahce SK",
                "match_date": "2026-12-05T17:00:00Z",
                "status": "FINISHED",
                "home_score": 2,
                "away_score": 1,
                "ht_home_score": 0,
                "ht_away_score": 0,
            },
            {
                "league_id": "premier_league",
                "season": "2025-2026",
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "match_date": "2026-12-07T20:00:00Z",  # +1 gün yayın kayması
                "status": "FINISHED",
                "home_score": 0,
                "away_score": 0,
                "ht_home_score": None,
                "ht_away_score": None,
            },
            {
                "league_id": "ligue_1",
                "season": "2025-2026",
                "home_team": "PSG",
                "away_team": "Monaco",
                "match_date": "2026-12-05T19:00:00Z",
                "status": "FINISHED",
                "home_score": 3,
                "away_score": 0,
            },
        ]

        settled_first = settle_finished_matches(
            all_ledger, finished_inputs, settled_path, now_utc=t_settle
        )
        self.assertEqual(len(settled_first), 2)

        # İdempotens testi: İkinci kez çalıştırıldığında satır çoğalmaz
        settled_second = settle_finished_matches(
            all_ledger, finished_inputs, settled_path, now_utc=t_settle + timedelta(hours=1)
        )
        self.assertEqual(len(settled_second), 2)
        self.assertEqual(len(load_ledger_records(settled_path)), 2)

        by_lg = {r["league_id"]: r for r in settled_second}
        sl_row = by_lg["super_lig"]
        expected_rps = ranked_probability_score(0.60, 0.25, 0.15, 2, 1)
        expected_brier = multiclass_brier_score(0.60, 0.25, 0.15, 2, 1)
        expected_ll = multiclass_log_loss(0.60, 0.25, 0.15, 2, 1)
        expected_o25_brier = binary_brier_score(0.65, True)

        self.assertAlmostEqual(sl_row["rps_1x2"], expected_rps, places=5)
        self.assertAlmostEqual(sl_row["brier_1x2"], expected_brier, places=5)
        self.assertAlmostEqual(sl_row["log_loss_1x2"], expected_ll, places=5)
        self.assertTrue(sl_row["hit_1x2"])
        self.assertTrue(sl_row["hit_over25"])
        self.assertAlmostEqual(sl_row["brier_over25"], expected_o25_brier, places=5)
        self.assertTrue(sl_row["hit_btts"])
        self.assertTrue(sl_row["hit_exact_score"])
        self.assertEqual(sl_row["actual_ht_ft"], "X/1")
        self.assertIs(sl_row["hit_ht_ft_top1"], False)
        self.assertIs(sl_row["hit_ht_ft_top3"], True)
        self.assertAlmostEqual(sl_row["log_loss_ht_ft"], -math.log(0.22), places=5)

        pl_row = by_lg["premier_league"]
        self.assertFalse(pl_row["hit_1x2"])
        self.assertTrue(pl_row["hit_over25"])  # p_over25=0.40 (<0.5) ve 0-0 (<3) -> True
        self.assertFalse(pl_row["hit_btts"])
        self.assertIsNone(pl_row["actual_ht_ft"])
        self.assertIsNone(pl_row["hit_ht_ft_top1"])
        self.assertIsNone(pl_row["hit_ht_ft_top3"])

        tr = build_track_record(ledger_records, settled_second, now_utc=t_settle)
        self.assertEqual(tr["schema_version"], 1)
        self.assertEqual(tr["pending_count"], 1)
        self.assertEqual(tr["settled_count"], 2)
        self.assertEqual(tr["ht_settled_count"], 1)
        self.assertEqual(tr["overall_metrics"]["matches_count"], 2)
        self.assertEqual(tr["overall_metrics"]["ht_matches_count"], 1)
        self.assertEqual(tr["overall_metrics"]["hit_1x2_rate"], 0.5)
        self.assertEqual(tr["overall_metrics"]["hit_ht_ft_top1_rate"], 0.0)
        self.assertEqual(tr["overall_metrics"]["hit_ht_ft_top3_rate"], 1.0)
        self.assertEqual(tr["vs_market_metrics"]["matches_count"], 1)
        self.assertLess(tr["vs_market_metrics"]["rps_delta"], 0.0)
        self.assertEqual(tr["by_league"]["super_lig"]["matches_count"], 1)
        self.assertEqual(tr["by_league"]["la_liga"]["pending_count"], 1)

        out_tr = save_track_record(tr, self.tmp_dir / "track_record.json")
        self.assertTrue(out_tr.is_file())

    def test_recent_settled_capped_at_fifteen_sorted_desc(self) -> None:
        settled_rows: list[dict[str, Any]] = []
        for idx in range(20):
            day = idx + 1
            settled_rows.append(
                {
                    "match_key": f"super_lig|s|t{idx}|t{idx + 30}|2026-12-{day:02d}",
                    "league_id": "super_lig",
                    "league_name": "Süper Lig",
                    "season": "2025-2026",
                    "round": idx + 1,
                    "kickoff_utc": f"2026-12-{day:02d}T18:00:00+00:00",
                    "frozen_at": f"2026-12-{day:02d}T08:00:00+00:00",
                    "settled_at": f"2026-12-{day:02d}T21:00:00+00:00",
                    "model_version": CURRENT_MODEL_VERSION,
                    "home_team": f"Ev {idx}",
                    "away_team": f"Dep {idx}",
                    "predicted_score": "1-0",
                    "actual_score": "1-0",
                    "predicted_ht_ft": "1/1",
                    "actual_ht_ft": None,
                    "predicted_1x2": "1",
                    "actual_1x2": "1",
                    "p_home": 0.55,
                    "p_draw": 0.25,
                    "p_away": 0.20,
                    "p_over25": 0.45,
                    "hit_1x2": True,
                    "hit_over25": True,
                    "hit_btts": True,
                    "hit_ht_ft_top1": None,
                    "hit_ht_ft_top3": None,
                    "hit_exact_score": True,
                    "rps_1x2": 0.12,
                    "brier_1x2": 0.24,
                    "log_loss_1x2": 0.59,
                    "brier_over25": 0.20,
                }
            )
        tr = build_track_record(settled_rows, settled_rows)
        self.assertEqual(len(tr["recent_settled"]), 15)
        self.assertEqual(tr["recent_settled"][0]["round"], 20)
        self.assertEqual(tr["recent_settled"][-1]["round"], 6)

    def test_recent_settled_enrichment_backfill_and_aligned_ht_ft_eval(self) -> None:
        ledger_path = self.tmp_dir / "ledger_enrich.jsonl"
        settled_path = self.tmp_dir / "settled_enrich.jsonl"
        t_freeze = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
        t_settle = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

        # Ham 9'lu dağılımda X/X (%24) 1. sırada iken FT-uyumlu ht_ft_prediction = X/1 (%22)
        custom_ht_ft = _make_all_ht_ft(
            {
                "1/1": 0.19,
                "X/1": 0.22,
                "2/1": 0.05,
                "1/X": 0.04,
                "X/X": 0.24,
                "2/X": 0.04,
                "1/2": 0.02,
                "X/2": 0.09,
                "2/2": 0.11,
            }
        )
        m_aligned_win = _make_bulletin_match(
            match_id=201,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Beşiktaş",
            match_date="2026-12-05T17:00:00+00:00",
            pred_home=1,
            pred_away=0,
            p_home=0.46,
            p_draw=0.32,
            p_away=0.22,
            p_over25=0.48,
            p_btts_yes=0.61,
            ht_ft_prediction="X/1",
            all_ht_ft=custom_ht_ft,
        )
        m_top3_only = _make_bulletin_match(
            match_id=202,
            league_id="premier_league",
            home_name="Arsenal",
            away_name="Liverpool",
            match_date="2026-12-06T16:30:00+00:00",
            pred_home=1,
            pred_away=0,
            p_home=0.46,
            p_draw=0.32,
            p_away=0.22,
            p_over25=0.52,
            p_btts_yes=0.44,
            ht_ft_prediction="X/1",
            all_ht_ft=custom_ht_ft,
        )
        bulletin = _wrap_bulletin(
            {"super_lig": [m_aligned_win], "premier_league": [m_top3_only]},
            season="2025-2026",
        )
        ledger_records = freeze_bulletin_predictions(bulletin, ledger_path, now_utc=t_freeze)

        finished_inputs = [
            {
                "league_id": "super_lig",
                "season": "2025-2026",
                "home_team": "Galatasaray",
                "away_team": "Beşiktaş",
                "match_date": "2026-12-05T17:00:00Z",
                "status": "FINISHED",
                "home_score": 1,
                "away_score": 0,
                "ht_home_score": 0,
                "ht_away_score": 0,  # Gerçek İY/MS: X/1 -> ht_ft_prediction == X/1 olduğu için Top-1 True!
            },
            {
                "league_id": "premier_league",
                "season": "2025-2026",
                "home_team": "Arsenal",
                "away_team": "Liverpool",
                "match_date": "2026-12-06T16:30:00Z",
                "status": "FINISHED",
                "home_score": 0,
                "away_score": 0,
                "ht_home_score": 0,
                "ht_away_score": 0,  # Gerçek İY/MS: X/X -> Top-1 False (X/1 idi), Top-3 True (X/X 1. sırada)!
            },
        ]
        settled = settle_finished_matches(
            ledger_records, finished_inputs, settled_path, now_utc=t_settle
        )
        by_lg = {r["league_id"]: r for r in settled}
        self.assertIs(by_lg["super_lig"]["hit_ht_ft_top1"], True)
        self.assertIs(by_lg["super_lig"]["hit_ht_ft_top3"], True)
        self.assertEqual(by_lg["super_lig"]["top_ht_ft_codes"], ["X/X", "X/1", "1/1"])
        self.assertAlmostEqual(by_lg["super_lig"]["p_btts_yes"], 0.61)

        self.assertIs(by_lg["premier_league"]["hit_ht_ft_top1"], False)
        self.assertIs(by_lg["premier_league"]["hit_ht_ft_top3"], True)

        # Yeni sonuçlanan satırlarda ve eski (p_btts_yes / top_ht_ft_codes olmayan) settled satırlarında geri doldurma
        legacy_settled_pl = dict(by_lg["premier_league"])
        legacy_settled_pl.pop("p_btts_yes", None)
        legacy_settled_pl.pop("top_ht_ft_codes", None)

        tr = build_track_record(
            ledger_records,
            [by_lg["super_lig"], legacy_settled_pl],
            now_utc=t_settle,
        )
        recent_by_lg = {r["league_id"]: r for r in tr["recent_settled"]}
        self.assertAlmostEqual(recent_by_lg["super_lig"]["p_btts_yes"], 0.61)
        self.assertEqual(recent_by_lg["super_lig"]["top_ht_ft_codes"], ["X/X", "X/1", "1/1"])
        self.assertAlmostEqual(recent_by_lg["premier_league"]["p_btts_yes"], 0.44)
        self.assertEqual(recent_by_lg["premier_league"]["top_ht_ft_codes"], ["X/X", "X/1", "1/1"])

    def test_recent_settled_missing_p_btts_yes_returns_none(self) -> None:
        ledger_path = self.tmp_dir / "ledger_missing_btts.jsonl"
        settled_path = self.tmp_dir / "settled_missing_btts.jsonl"
        t_freeze = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
        t_settle = datetime(2026, 12, 7, 6, 0, tzinfo=UTC)

        m1 = _make_bulletin_match(
            match_id=301,
            league_id="super_lig",
            home_name="Galatasaray",
            away_name="Beşiktaş",
            match_date="2026-12-05T17:00:00+00:00",
        )
        ledger_records = freeze_bulletin_predictions(
            _wrap_bulletin({"super_lig": [m1]}, season="2025-2026"),
            ledger_path,
            now_utc=t_freeze,
        )
        settled = settle_finished_matches(
            ledger_records,
            [
                {
                    "league_id": "super_lig",
                    "season": "2025-2026",
                    "home_team": "Galatasaray",
                    "away_team": "Beşiktaş",
                    "match_date": "2026-12-05T17:00:00Z",
                    "status": "FINISHED",
                    "home_score": 1,
                    "away_score": 0,
                    "ht_home_score": 0,
                    "ht_away_score": 0,
                }
            ],
            settled_path,
            now_utc=t_settle,
        )
        legacy_ledger = dict(ledger_records[0])
        legacy_ledger.pop("p_btts_yes", None)
        legacy_settled = dict(settled[0])
        legacy_settled.pop("p_btts_yes", None)

        tr_both_missing = build_track_record([legacy_ledger], [legacy_settled], now_utc=t_settle)
        self.assertIsNone(tr_both_missing["recent_settled"][0]["p_btts_yes"])
        self.assertNotEqual(tr_both_missing["recent_settled"][0]["p_btts_yes"], 0.0)

        tr_no_ledger = build_track_record([], [legacy_settled], now_utc=t_settle)
        self.assertIsNone(tr_no_ledger["recent_settled"][0]["p_btts_yes"])

    def test_zero_settled_initial_state_no_division_error(self) -> None:
        ledger_path = self.tmp_dir / "ledger_init.jsonl"
        t0 = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)
        m1 = _make_bulletin_match(match_date="2026-12-05T17:00:00+00:00")
        ledger_records = freeze_bulletin_predictions(
            _wrap_bulletin({"super_lig": [m1]}), ledger_path, now_utc=t0
        )
        tr = build_track_record(ledger_records, [], now_utc=t0)
        self.assertEqual(tr["pending_count"], 1)
        self.assertEqual(tr["settled_count"], 0)
        self.assertEqual(tr["ht_settled_count"], 0)
        self.assertEqual(tr["overall_metrics"]["matches_count"], 0)
        self.assertIsNone(tr["overall_metrics"]["hit_1x2_rate"])
        self.assertIsNone(tr["overall_metrics"]["rps_1x2"])
        self.assertIsNone(tr["overall_metrics"]["hit_ht_ft_top1_rate"])
        self.assertEqual(tr["vs_market_metrics"]["matches_count"], 0)
        self.assertIsNone(tr["vs_market_metrics"]["rps_delta"])
        self.assertEqual(tr["recent_settled"], [])

    def test_schema_sql_predictions_history_is_immutable_without_match_id_unique(self) -> None:
        sql_text = (PROJECT_ROOT / "engine" / "db" / "schema.sql").read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE IF NOT EXISTS predictions_history", sql_text)
        self.assertIn(
            "CONSTRAINT uq_predictions_history_match_model UNIQUE (match_key, model_version)",
            sql_text,
        )
        self.assertNotRegex(
            sql_text,
            re.compile(r"TRIGGER\s+\w+\s+BEFORE\s+UPDATE\s+ON\s+predictions_history", re.IGNORECASE),
        )
        block_match = re.search(
            r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+predictions_history\s*\((.*?)\);",
            sql_text,
            re.DOTALL | re.IGNORECASE,
        )
        self.assertIsNotNone(block_match)
        assert block_match is not None
        match_id_lines = [
            ln.strip()
            for ln in block_match.group(1).splitlines()
            if ln.strip().startswith("match_id ")
        ]
        self.assertEqual(len(match_id_lines), 1)
        self.assertNotIn("UNIQUE", match_id_lines[0].upper())

    def test_end_to_end_export_bulletin_and_cli_integration(self) -> None:
        now = datetime.now(UTC)
        future_kickoff = now + timedelta(days=3)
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
        self.assertIn("track_record", exported)
        self.assertEqual(exported["track_record"]["pending_count"], 4)
        self.assertEqual(exported["track_record"]["settled_count"], 0)
        self.assertTrue((out_dir / "track_record.json").is_file())
        self.assertTrue((ledger_dir / "predictions_ledger.jsonl").is_file())

        # CLI --export-bulletin --ledger-dir entegrasyonu
        cli_out_dir = self.tmp_dir / "cli_dist"
        cli_bulletin = cli_out_dir / "bulletin.json"
        cli_ledger = cli_out_dir / "ledger"
        buf = io.StringIO()
        with (
            patch("engine.cli.run_full_cycle", return_value=cycle),
            patch("engine.cli.save_snapshot", return_value=self.tmp_dir / "snap.json"),
            redirect_stdout(buf),
        ):
            rc = cli_main(
                [
                    "--export-bulletin",
                    str(cli_bulletin),
                    "--ledger-dir",
                    str(cli_ledger),
                    "--dry-run",
                ]
            )
        self.assertEqual(rc, 0)
        cli_summary = json.loads(buf.getvalue())
        self.assertEqual(cli_summary["pending_predictions"], 4)
        self.assertEqual(cli_summary["settled_predictions"], 0)
        self.assertTrue((cli_out_dir / "track_record.json").is_file())
        self.assertTrue((cli_ledger / "predictions_ledger.jsonl").is_file())


if __name__ == "__main__":
    unittest.main()
