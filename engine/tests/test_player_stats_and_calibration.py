"""GÖREV-17 sıcaklık ölçekleme (Temperature Scaling) ve karne geri beslemesi birim testleri."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from engine.calibration import (
    DEFAULT_IMPROVEMENT_THRESHOLD,
    DEFAULT_MIN_SAMPLES,
    MAX_TEMPERATURE,
    MIN_TEMPERATURE,
    apply_temperature_scaling,
    fit_temperature_from_records,
    rescale_ht_ft_marginals,
    resolve_calibration_state,
)
from engine.cli import main as cli_main
from engine.config import LEAGUES, LeagueId
from engine.evaluator import build_track_record
from engine.ledger import CURRENT_MODEL_VERSION
from engine.models.schemas import (
    ALL_HT_FT_CODES,
    ImpactLevel,
    Injury,
    League,
    Match,
    MatchStatus,
    PlayerPosition,
    Team,
)
from engine.predictors.poisson import (
    normalized_shannon_entropy_1x2,
    predict_score_distribution,
)
from engine.predictors.ratings import calculate_injury_degradation
from engine.predictors.service import PredictionService
from engine.runner import RunnerStatus, run_full_cycle
from engine.scrapers.pipeline import LeaguePipelineResult
from engine.scrapers.sources import compute_player_importance

REQUIRED_CALIBRATION_KEYS: frozenset[str] = frozenset(
    {
        "temperature",
        "active",
        "source",
        "settled_matches_used",
        "min_samples_required",
        "improvement_threshold",
        "log_loss_before",
        "log_loss_after",
        "log_loss_improvement",
    }
)


def _make_settled_row(
    idx: int,
    *,
    p_home: float,
    p_draw: float,
    p_away: float,
    home_score: int,
    away_score: int,
    kickoff_base: datetime,
    match_key: str | None = None,
) -> dict[str, Any]:
    kickoff = kickoff_base + timedelta(days=idx)
    settled = kickoff + timedelta(hours=3)
    return {
        "match_key": match_key or f"super_lig|2025-2026|home_{idx}|away_{idx}|{kickoff.date().isoformat()}",
        "league_id": "super_lig",
        "season": "2025-2026",
        "round": (idx // 9) + 1,
        "home_team": f"Home {idx}",
        "away_team": f"Away {idx}",
        "kickoff_utc": kickoff.isoformat(),
        "frozen_at": (kickoff - timedelta(hours=12)).isoformat(),
        "settled_at": settled.isoformat(),
        "model_version": CURRENT_MODEL_VERSION,
        "p_home": p_home,
        "p_draw": p_draw,
        "p_away": p_away,
        "home_score": home_score,
        "away_score": away_score,
    }


def _mock_league_result(league_id: LeagueId, offset: int) -> LeaguePipelineResult:
    meta = LEAGUES[league_id]
    t1_id = offset * 10 + 1
    t2_id = offset * 10 + 2
    t3_id = offset * 10 + 3
    teams = [
        Team(id=t1_id, league_id=league_id, name=f"{meta.name} Lider"),
        Team(id=t2_id, league_id=league_id, name=f"{meta.name} Konuk"),
        Team(id=t3_id, league_id=league_id, name=f"{meta.name} Üçüncü"),
    ]
    base_dt = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)
    matches = [
        Match(
            id=offset * 100 + 1,
            league_id=league_id,
            home_team_id=t1_id,
            away_team_id=t3_id,
            match_date=base_dt - timedelta(days=14),
            round=1,
            status=MatchStatus.FINISHED,
            home_score=3,
            away_score=0,
        ),
        Match(
            id=offset * 100 + 2,
            league_id=league_id,
            home_team_id=t3_id,
            away_team_id=t2_id,
            match_date=base_dt - timedelta(days=7),
            round=2,
            status=MatchStatus.FINISHED,
            home_score=2,
            away_score=0,
        ),
        Match(
            id=offset * 100 + 3,
            league_id=league_id,
            home_team_id=t1_id,
            away_team_id=t2_id,
            match_date=base_dt + timedelta(days=3),
            round=3,
            status=MatchStatus.SCHEDULED,
        ),
    ]
    return LeaguePipelineResult(
        league=League(id=league_id, name=meta.name, country=meta.country, season="2025-2026"),
        teams=teams,
        matches=matches,
        injuries=[],
        persisted=False,
    )


class CalibrationAndFeedbackTests(unittest.TestCase):
    """Sıcaklık ölçekleme, 9'lu İY/MS marjinal tutarlılığı ve aşırı-uyum kalkanı testleri."""

    def test_star_vs_third_choice_striker_at_least_3x_impact(self) -> None:
        star_imp, star_role = compute_player_importance(
            minute_share=0.88, goal_contribution_share=0.38, appearances=14
        )
        bench_imp, bench_role = compute_player_importance(
            minute_share=0.05, goal_contribution_share=0.0, appearances=2
        )
        self.assertEqual(star_role, "Yıldız / As")
        self.assertEqual(bench_role, "Yedek")
        star_inj = Injury(
            team_id=1,
            player_name="Yıldız Forvet",
            position=PlayerPosition.FW,
            reason="Kas yırtığı",
            impact_level=ImpactLevel.HIGH,
            verified_by_multiple_sources=True,
            minutes_share=0.88,
            goals=12,
            assists=4,
            goal_contribution_share=0.38,
            importance_score=star_imp,
            player_role_label=star_role,
        )
        bench_inj = Injury(
            team_id=1,
            player_name="3. Yedek Forvet",
            position=PlayerPosition.FW,
            reason="Hafif ağrı",
            impact_level=ImpactLevel.LOW,
            verified_by_multiple_sources=True,
            minutes_share=0.05,
            goals=0,
            assists=0,
            goal_contribution_share=0.0,
            importance_score=bench_imp,
            player_role_label=bench_role,
        )
        deg_star = calculate_injury_degradation([star_inj])
        deg_bench = calculate_injury_degradation([bench_inj])
        self.assertGreater(deg_bench.attack_drop_pct, 0.0)
        self.assertGreaterEqual(deg_star.attack_drop_pct, 3.0 * deg_bench.attack_drop_pct)

    def test_apply_temperature_scaling_identity_entropy_and_bounds(self) -> None:
        base = (0.62, 0.23, 0.15)
        ident = apply_temperature_scaling(*base, temperature=1.0)
        self.assertAlmostEqual(sum(ident), 1.0, places=12)
        for got, exp in zip(ident, base, strict=True):
            self.assertAlmostEqual(got, exp, places=9)

        softened = apply_temperature_scaling(*base, temperature=1.25)
        sharpened = apply_temperature_scaling(*base, temperature=0.85)
        self.assertAlmostEqual(sum(softened), 1.0, places=12)
        self.assertAlmostEqual(sum(sharpened), 1.0, places=12)

        ent_base = normalized_shannon_entropy_1x2(*ident)
        ent_soft = normalized_shannon_entropy_1x2(*softened)
        ent_sharp = normalized_shannon_entropy_1x2(*sharpened)
        self.assertGreater(ent_soft, ent_base)
        self.assertLess(ent_sharp, ent_base)
        self.assertLess(softened[0], ident[0])
        self.assertGreater(sharpened[0], ident[0])

        clamped_hi = apply_temperature_scaling(*base, temperature=9.0)
        exact_hi = apply_temperature_scaling(*base, temperature=MAX_TEMPERATURE)
        clamped_lo = apply_temperature_scaling(*base, temperature=0.10)
        exact_lo = apply_temperature_scaling(*base, temperature=MIN_TEMPERATURE)
        invalid_nan = apply_temperature_scaling(*base, temperature=float("nan"))
        for g, e in zip(clamped_hi, exact_hi, strict=True):
            self.assertAlmostEqual(g, e, places=12)
        for g, e in zip(clamped_lo, exact_lo, strict=True):
            self.assertAlmostEqual(g, e, places=12)
        for g, e in zip(invalid_nan, ident, strict=True):
            self.assertAlmostEqual(g, e, places=12)

    def test_poisson_and_ht_ft_marginal_consistency_under_temperature(self) -> None:
        base_res = predict_score_distribution(
            expected_home_goals_override=1.95,
            expected_away_goals_override=0.90,
            rho=-0.10,
        )
        explicit_one = predict_score_distribution(
            expected_home_goals_override=1.95,
            expected_away_goals_override=0.90,
            rho=-0.10,
            temperature=1.0,
        )
        self.assertEqual(base_res.home_win_prob, explicit_one.home_win_prob)
        self.assertEqual(base_res.draw_prob, explicit_one.draw_prob)
        self.assertEqual(base_res.away_win_prob, explicit_one.away_win_prob)
        self.assertEqual(base_res.confidence_rate, explicit_one.confidence_rate)
        self.assertEqual(
            [(x.code, x.prob) for x in base_res.all_ht_ft],
            [(x.code, x.prob) for x in explicit_one.all_ht_ft],
        )

        for temp in (0.80, 0.90, 1.00, 1.15, 1.35):
            for lam, mu in ((1.95, 0.90), (1.30, 1.30), (0.85, 2.10)):
                res = predict_score_distribution(
                    expected_home_goals_override=lam,
                    expected_away_goals_override=mu,
                    rho=-0.10,
                    temperature=temp,
                )
                self.assertAlmostEqual(
                    res.home_win_prob + res.draw_prob + res.away_win_prob,
                    1.0,
                    places=4,
                )
                ht_map = {item.code: item.prob for item in res.all_ht_ft}
                self.assertEqual(set(ht_map.keys()), set(ALL_HT_FT_CODES))
                self.assertAlmostEqual(sum(ht_map.values()), 1.0, places=4)
                self.assertAlmostEqual(
                    round(ht_map["1/1"] + ht_map["X/1"] + ht_map["2/1"], 4),
                    res.home_win_prob,
                    places=4,
                )
                self.assertAlmostEqual(
                    round(ht_map["1/X"] + ht_map["X/X"] + ht_map["2/X"], 4),
                    res.draw_prob,
                    places=4,
                )
                self.assertAlmostEqual(
                    round(ht_map["1/2"] + ht_map["X/2"] + ht_map["2/2"], 4),
                    res.away_win_prob,
                    places=4,
                )

        raw_ht_ft = {item.code: item.prob for item in base_res.all_ht_ft}
        scaled_3 = apply_temperature_scaling(
            base_res.home_win_prob, base_res.draw_prob, base_res.away_win_prob, 1.28
        )
        rescaled = rescale_ht_ft_marginals(raw_ht_ft, scaled_3)
        self.assertAlmostEqual(sum(rescaled.values()), 1.0, places=4)

    def test_overfit_shield_under_thirty_samples_and_deduplication(self) -> None:
        t0 = datetime(2026, 9, 1, 18, 0, tzinfo=UTC)
        rows_29 = [
            _make_settled_row(
                i,
                p_home=0.85,
                p_draw=0.10,
                p_away=0.05,
                home_score=0,
                away_score=1,
                kickoff_base=t0,
            )
            for i in range(29)
        ]
        st_fit = fit_temperature_from_records(rows_29)
        self.assertFalse(st_fit.active)
        self.assertEqual(st_fit.temperature, 1.0)
        self.assertEqual(st_fit.source, "neutral")
        self.assertEqual(st_fit.settled_matches_used, 29)
        self.assertIsNone(st_fit.log_loss_before)

        # Aynı 25 maç ikişer kez verildiğinde (50 ham satır, 25 tekil maç) yine <30 kalkanı çalışmalı
        duplicated_50 = [*rows_29[:25], *rows_29[:25]]
        st_dedup = resolve_calibration_state(duplicated_50)
        self.assertFalse(st_dedup.active)
        self.assertEqual(st_dedup.temperature, 1.0)
        self.assertEqual(st_dedup.source, "neutral")
        self.assertEqual(st_dedup.settled_matches_used, 25)

        st_prior = resolve_calibration_state(rows_29[:12], historical_prior_temp=1.08)
        self.assertTrue(st_prior.active)
        self.assertEqual(st_prior.temperature, 1.08)
        self.assertEqual(st_prior.source, "historical_prior")
        self.assertEqual(st_prior.settled_matches_used, 12)

    def test_overfit_shield_locks_neutral_when_validation_gain_insufficient(self) -> None:
        t0 = datetime(2026, 9, 1, 18, 0, tzinfo=UTC)
        records: list[dict[str, Any]] = []
        # Eğitim dilimi (ilk 24 maç): model aşırı özgüvenli görünüyor (T > 1.0 seçtirir)
        for i in range(24):
            hs, as_ = (1, 0) if (i % 3 == 0) else ((1, 1) if i % 3 == 1 else (0, 1))
            records.append(
                _make_settled_row(
                    i,
                    p_home=0.80,
                    p_draw=0.12,
                    p_away=0.08,
                    home_score=hs,
                    away_score=as_,
                    kickoff_base=t0,
                )
            )
        # Doğrulama dilimi (son 16 maç): favoriler kazanıyor -> T > 1.0 doğrulamada Log-Loss'u kötüleştirir
        for i in range(24, 40):
            records.append(
                _make_settled_row(
                    i,
                    p_home=0.80,
                    p_draw=0.12,
                    p_away=0.08,
                    home_score=2,
                    away_score=0,
                    kickoff_base=t0,
                )
            )

        state = resolve_calibration_state(records)
        self.assertFalse(state.active)
        self.assertEqual(state.temperature, 1.0)
        self.assertEqual(state.source, "live_ledger_neutral_locked")
        self.assertEqual(state.settled_matches_used, 40)
        self.assertEqual(state.min_samples_required, DEFAULT_MIN_SAMPLES)
        self.assertEqual(state.improvement_threshold, DEFAULT_IMPROVEMENT_THRESHOLD)
        self.assertIsNotNone(state.log_loss_before)
        self.assertIsNotNone(state.log_loss_after)
        self.assertIsNotNone(state.log_loss_improvement)
        assert state.log_loss_improvement is not None
        self.assertLess(state.log_loss_improvement, DEFAULT_IMPROVEMENT_THRESHOLD)

    def test_overconfident_synthetic_ledger_activates_temperature_above_one(self) -> None:
        t0 = datetime(2026, 8, 15, 18, 0, tzinfo=UTC)
        outcomes = [(2, 0), (1, 1), (0, 1), (1, 0), (0, 0)]
        chronological = [
            _make_settled_row(
                i,
                p_home=0.84,
                p_draw=0.10,
                p_away=0.06,
                home_score=outcomes[i % len(outcomes)][0],
                away_score=outcomes[i % len(outcomes)][1],
                kickoff_base=t0,
            )
            for i in range(50)
        ]
        # Sırasız verildiğinde de kickoff_utc'ye göre sıkı kronolojik sıralamalı
        shuffled = [chronological[i] for i in range(49, -1, -1)]
        state = resolve_calibration_state(shuffled)

        self.assertTrue(state.active)
        self.assertEqual(state.source, "live_ledger_feedback")
        self.assertEqual(state.settled_matches_used, 50)
        self.assertGreater(state.temperature, 1.05)
        self.assertLessEqual(state.temperature, MAX_TEMPERATURE)
        assert state.log_loss_before is not None
        assert state.log_loss_after is not None
        assert state.log_loss_improvement is not None
        self.assertGreaterEqual(state.log_loss_improvement, DEFAULT_IMPROVEMENT_THRESHOLD)
        self.assertLess(state.log_loss_after, state.log_loss_before)

    def test_track_record_service_and_cli_feedback_integration(self) -> None:
        t0 = datetime(2026, 8, 15, 18, 0, tzinfo=UTC)
        outcomes = [(2, 0), (1, 1), (0, 1), (1, 0), (0, 0)]
        settled_50 = [
            _make_settled_row(
                i,
                p_home=0.84,
                p_draw=0.10,
                p_away=0.06,
                home_score=outcomes[i % len(outcomes)][0],
                away_score=outcomes[i % len(outcomes)][1],
                kickoff_base=t0,
            )
            for i in range(50)
        ]

        tr_empty = build_track_record([], [], now_utc=t0)
        self.assertEqual(set(tr_empty["calibration"].keys()), REQUIRED_CALIBRATION_KEYS)
        self.assertFalse(tr_empty["calibration"]["active"])
        self.assertEqual(tr_empty["calibration"]["temperature"], 1.0)
        self.assertEqual(tr_empty["calibration"]["source"], "neutral")

        tr_live = build_track_record(settled_50, settled_50, now_utc=t0 + timedelta(days=60))
        self.assertEqual(set(tr_live["calibration"].keys()), REQUIRED_CALIBRATION_KEYS)
        self.assertTrue(tr_live["calibration"]["active"])
        self.assertEqual(tr_live["calibration"]["source"], "live_ledger_feedback")
        self.assertGreater(tr_live["calibration"]["temperature"], 1.05)
        self.assertEqual(
            tr_live["params_snapshot"]["calibration_temperature"],
            tr_live["calibration"]["temperature"],
        )

        # PredictionService sıcaklık geçişi kontrolü
        lg_data = _mock_league_result(LeagueId.SUPER_LIG, 1)
        svc = PredictionService()
        res_neutral = svc.run(
            matches=lg_data.matches,
            teams=lg_data.teams,
            only_next_round=True,
            persist=False,
            calibration_temperature=1.0,
        )
        res_soft = svc.run(
            matches=lg_data.matches,
            teams=lg_data.teams,
            only_next_round=True,
            persist=False,
            calibration_temperature=1.30,
        )
        p_neutral = res_neutral.predictions[0]
        p_soft = res_soft.predictions[0]
        assert p_neutral.p_home is not None and p_soft.p_home is not None
        self.assertLess(p_soft.p_home, p_neutral.p_home)
        self.assertAlmostEqual(sum(x.prob for x in p_soft.all_ht_ft_json), 1.0, places=4)

        # CLI --export-bulletin mevcut settled_results.jsonl'dan aktif sıcaklığı okuyup run_full_cycle'a iletmeli
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            ledger_dir = tmp_dir / "ledger"
            ledger_dir.mkdir(parents=True, exist_ok=True)
            settled_file = ledger_dir / "settled_results.jsonl"
            settled_file.write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in settled_50) + "\n",
                encoding="utf-8",
            )
            out_bulletin = tmp_dir / "bulletin.json"

            mock_pipe = MagicMock()
            mock_pipe.run_league.side_effect = lambda lid, *, persist=True: _mock_league_result(
                lid, list(LEAGUES.keys()).index(lid) + 1
            )
            real_cycle = run_full_cycle(
                leagues=None,
                persist=False,
                only_next_round=True,
                status_tracker=RunnerStatus(),
                ingestion_pipeline=mock_pipe,
                prediction_service=PredictionService(),
                calibration_temperature=tr_live["calibration"]["temperature"],
                calibration_state=tr_live["calibration"],
            )
            self.assertEqual(
                real_cycle.calibration["temperature"],
                tr_live["calibration"]["temperature"],
            )

            buf = io.StringIO()
            with (
                patch("engine.cli.run_full_cycle", return_value=real_cycle) as mocked_cycle,
                patch("engine.cli.save_snapshot", return_value=tmp_dir / "snap.json"),
                redirect_stdout(buf),
            ):
                rc = cli_main(
                    [
                        "--export-bulletin",
                        str(out_bulletin),
                        "--ledger-dir",
                        str(ledger_dir),
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc, 0)
            mocked_cycle.assert_called_once()
            passed_temp = mocked_cycle.call_args.kwargs["calibration_temperature"]
            passed_state = mocked_cycle.call_args.kwargs["calibration_state"]
            self.assertEqual(passed_temp, tr_live["calibration"]["temperature"])
            self.assertTrue(passed_state["active"])
            self.assertEqual(passed_state["source"], "live_ledger_feedback")

    def test_resolve_calibration_state_filters_out_mismatched_model_version(self) -> None:
        t0 = datetime(2026, 8, 15, 18, 0, tzinfo=UTC)
        outcomes = [(2, 0), (1, 1), (0, 1), (1, 0), (0, 0)]
        legacy_rows: list[dict[str, Any]] = []
        for i in range(40):
            row = _make_settled_row(
                i,
                p_home=0.84,
                p_draw=0.10,
                p_away=0.06,
                home_score=outcomes[i % len(outcomes)][0],
                away_score=outcomes[i % len(outcomes)][1],
                kickoff_base=t0,
            )
            row["model_version"] = "dc_mle_v3_legacy"
            legacy_rows.append(row)

        current_rows = [
            _make_settled_row(
                40 + j,
                p_home=0.84,
                p_draw=0.10,
                p_away=0.06,
                home_score=outcomes[j % len(outcomes)][0],
                away_score=outcomes[j % len(outcomes)][1],
                kickoff_base=t0,
            )
            for j in range(10)
        ]
        mixed = [*legacy_rows, *current_rows]

        # Varsayılan olarak yalnızca CURRENT_MODEL_VERSION (10 kayıt < 30) havuza alınır
        st_filtered = resolve_calibration_state(mixed)
        self.assertFalse(st_filtered.active)
        self.assertEqual(st_filtered.temperature, 1.0)
        self.assertEqual(st_filtered.source, "neutral")
        self.assertEqual(st_filtered.settled_matches_used, 10)

        # model_version=None tüm sürümleri kabul eder (50 kayıt >= 30)
        st_unfiltered = resolve_calibration_state(mixed, model_version=None)
        self.assertTrue(st_unfiltered.active)
        self.assertEqual(st_unfiltered.settled_matches_used, 50)
        self.assertEqual(st_unfiltered.source, "live_ledger_feedback")


if __name__ == "__main__":
    unittest.main()
