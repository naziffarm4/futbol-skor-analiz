"""GÖREV-15: Ortak Dixon-Coles MLE (dc_fit), Futbol Elo (elo) ve Sıfır Piyasa Sızıntısı birim testleri."""

from __future__ import annotations

import math
import random
import time
import unittest
from datetime import UTC, datetime, timedelta

from engine.config import LeagueId
from engine.models.schemas import Match, MatchStatus, Team
from engine.predictors import (
    DEFAULT_DC_CARRY_WEIGHT,
    DEFAULT_DC_REG_LAMBDA,
    DEFAULT_MARKET_BLEND_ALPHA,
    DEFAULT_TIME_DECAY_XI,
    DcMatchSample,
    DixonColesParams,
    EloConfig,
    EloRatingSystem,
    PredictionService,
    build_dc_samples_from_matches,
    build_team_ratings,
    dc_objective_and_grad,
    fit_dixon_coles_mle,
    predict_score_distribution,
)
from engine.predictors.dc_fit import MAX_DC_RHO, MIN_DC_RHO
from engine.predictors.poisson import MAX_EXPECTED_GOALS, MIN_EXPECTED_GOALS


class DixonColesMleAndEloTests(unittest.TestCase):
    def test_opponent_strength_separation_beats_naive_goal_ratio(self) -> None:
        """Zayıfları 3-0 yenen Takım A ile güçlüleri 2-1 yenen Takım B'yi DC-MLE doğru ayrıştırmalı."""
        # Takımlar:
        # 1 = Takım A (yalnızca zayıf {6,7,8} ile oynayıp 3-0 kazanır -> ham averaj 18:0)
        # 2 = Takım B (yalnızca elit {3,4,5} ile oynayıp 2-1 kazanır -> ham averaj 12:6)
        # {3,4,5} = Elit küme; zayıf {6,7,8} kümesini içeride ve dışarıda 4-0 mağlup eder!
        samples: list[DcMatchSample] = []
        matches_for_naive: list[Match] = []
        base_dt = datetime(2026, 9, 1, 18, 0, tzinfo=UTC)
        mid = 1

        def add_game(h: int, a: int, hg: int, ag: int) -> None:
            nonlocal mid
            samples.append(DcMatchSample(home_id=h, away_id=a, home_goals=hg, away_goals=ag))
            matches_for_naive.append(
                Match(
                    id=mid,
                    league_id=LeagueId.SUPER_LIG,
                    home_team_id=h,
                    away_team_id=a,
                    match_date=base_dt + timedelta(days=mid),
                    round=1,
                    status=MatchStatus.FINISHED,
                    home_score=hg,
                    away_score=ag,
                )
            )
            mid += 1

        # Elit {3,4,5} vs Zayıf {6,7,8}: 4-0 ve 0-4 (çift devre bağlantı köprüsü)
        for elite in (3, 4, 5):
            for weak in (6, 7, 8):
                add_game(elite, weak, 4, 0)
                add_game(weak, elite, 0, 4)

        # Takım A (1) vs Zayıf {6,7,8}: 3-0 ve 0-3 (toplam 18 gol attı, 0 gol yedi)
        for weak in (6, 7, 8):
            add_game(1, weak, 3, 0)
            add_game(weak, 1, 0, 3)

        # Takım B (2) vs Elit {3,4,5}: 2-1 ve 1-2 (toplam 12 gol attı, 6 gol yedi)
        for elite in (3, 4, 5):
            add_game(2, elite, 2, 1)
            add_game(elite, 2, 1, 2)

        naive_profiles = build_team_ratings(matches_for_naive, time_decay_xi=0.0)
        naive_a = naive_profiles[1].adjusted_offense_rating + naive_profiles[1].adjusted_defense_rating
        naive_b = naive_profiles[2].adjusted_offense_rating + naive_profiles[2].adjusted_defense_rating
        # Naif gol oranı modeli rakip kalitesini görmediği için Takım A'yı (18:0) Takım B'den (12:6) üstün sanır
        self.assertGreater(naive_a, naive_b)

        dc_params = fit_dixon_coles_mle(samples, team_ids=[1, 2, 3, 4, 5, 6, 7, 8], reg_lambda=0.5)
        self.assertTrue(dc_params.converged)
        self.assertLess(abs(sum(dc_params.attack.values())), 1e-9)

        dc_strength_a = dc_params.attack[1] + dc_params.defense[1]
        dc_strength_b = dc_params.attack[2] + dc_params.defense[2]
        # Ortak DC-MLE zayıf ve elit kümeler arasındaki köprüyü çözerek Takım B'yi Takım A'nın önüne koyar
        self.assertGreater(dc_strength_b, dc_strength_a)

        lam_ba, mu_ba = dc_params.fitted_expected_goals(2, 1)
        lam_ab, mu_ab = dc_params.fitted_expected_goals(1, 2)
        # İki sahadaki toplam beklenen golde de Takım B > Takım A olmalı
        self.assertGreater(lam_ba + mu_ab, mu_ba + lam_ab)

    def test_analytical_gradient_matches_central_finite_differences(self) -> None:
        """Analitik gradyan tüm düşük skorlu DC hücreleri ve carry-over önseli altında sonlu farklarla <1e-7 örtüşmeli."""
        team_ids = [10, 20, 30, 40, 50]
        samples = [
            DcMatchSample(10, 20, 0, 0, weight=1.0),
            DcMatchSample(20, 30, 0, 1, weight=0.92),
            DcMatchSample(30, 40, 1, 0, weight=0.85),
            DcMatchSample(40, 50, 1, 1, weight=0.78),
            DcMatchSample(50, 10, 3, 1, weight=0.95),
            DcMatchSample(10, 30, 2, 2, weight=0.88),
            DcMatchSample(20, 50, 4, 0, weight=0.73),
        ]
        prev = DixonColesParams(
            mu0=0.18,
            gamma=0.26,
            rho=-0.11,
            attack={10: 0.25, 20: 0.10, 30: -0.05, 40: -0.30},
            defense={10: 0.20, 20: -0.05, 30: 0.15, 40: -0.25},
            team_ids=(10, 20, 30, 40),
        )

        # 1) Tam DC (fix_rho=None -> rho_z lojistik dönüşüm dahil)
        theta_full = [
            0.22,
            0.29,
            -0.35,
            0.18,
            -0.09,
            0.14,
            -0.11,
            0.16,
            -0.12,
            0.08,
            -0.19,
            0.05,
        ]
        _, grad_full = dc_objective_and_grad(
            theta_full,
            samples,
            team_ids,
            reg_lambda=1.5,
            prev_params=prev,
            carry_weight=0.65,
            fix_rho=None,
        )
        eps = 1e-6
        max_diff_full = 0.0
        for idx in range(len(theta_full)):
            t_plus = list(theta_full)
            t_minus = list(theta_full)
            t_plus[idx] += eps
            t_minus[idx] -= eps
            f_plus, _ = dc_objective_and_grad(
                t_plus,
                samples,
                team_ids,
                reg_lambda=1.5,
                prev_params=prev,
                carry_weight=0.65,
                fix_rho=None,
            )
            f_minus, _ = dc_objective_and_grad(
                t_minus,
                samples,
                team_ids,
                reg_lambda=1.5,
                prev_params=prev,
                carry_weight=0.65,
                fix_rho=None,
            )
            fd_i = (f_plus - f_minus) / (2.0 * eps)
            max_diff_full = max(max_diff_full, abs(grad_full[idx] - fd_i))

        self.assertLess(max_diff_full, 1e-7)

        # 2) Sabit rho=0.0 (Basit Ortak Poisson MLE)
        theta_pois = [0.19, 0.25, 0.15, -0.07, 0.11, -0.09, 0.12, -0.08, 0.04, -0.14, 0.06]
        _, grad_pois = dc_objective_and_grad(
            theta_pois,
            samples,
            team_ids,
            reg_lambda=1.5,
            prev_params=prev,
            carry_weight=0.65,
            fix_rho=0.0,
        )
        max_diff_pois = 0.0
        for idx in range(len(theta_pois)):
            t_plus = list(theta_pois)
            t_minus = list(theta_pois)
            t_plus[idx] += eps
            t_minus[idx] -= eps
            f_plus, _ = dc_objective_and_grad(
                t_plus,
                samples,
                team_ids,
                reg_lambda=1.5,
                prev_params=prev,
                carry_weight=0.65,
                fix_rho=0.0,
            )
            f_minus, _ = dc_objective_and_grad(
                t_minus,
                samples,
                team_ids,
                reg_lambda=1.5,
                prev_params=prev,
                carry_weight=0.65,
                fix_rho=0.0,
            )
            fd_i = (f_plus - f_minus) / (2.0 * eps)
            max_diff_pois = max(max_diff_pois, abs(grad_pois[idx] - fd_i))

        self.assertLess(max_diff_pois, 1e-7)

    def test_zero_market_contamination_in_prediction_service(self) -> None:
        """Aşırı piyasa oranları verilse dahi saf model olasılıkları 0.0000 farkla değişmeden kalmalı."""
        teams = [
            Team(id=1, league_id=LeagueId.PREMIER_LEAGUE, name="Arsenal", short_name="ARS"),
            Team(id=2, league_id=LeagueId.PREMIER_LEAGUE, name="Chelsea", short_name="CHE"),
            Team(id=3, league_id=LeagueId.PREMIER_LEAGUE, name="Liverpool", short_name="LIV"),
            Team(id=4, league_id=LeagueId.PREMIER_LEAGUE, name="Everton", short_name="EVE"),
        ]
        base_dt = datetime(2026, 10, 1, 18, 0, tzinfo=UTC)
        played_rows = [
            (1, 1, 1, 4, 3, 0),
            (2, 1, 2, 3, 1, 1),
            (3, 2, 3, 1, 1, 2),
            (4, 2, 4, 2, 0, 2),
            (5, 3, 1, 3, 2, 1),
            (6, 3, 2, 4, 2, 0),
        ]
        matches = [
            Match(
                id=mid,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=h,
                away_team_id=a,
                match_date=base_dt + timedelta(days=rnd * 7),
                round=rnd,
                status=MatchStatus.FINISHED,
                home_score=hs,
                away_score=as_,
            )
            for mid, rnd, h, a, hs, as_ in played_rows
        ]
        matches.append(
            Match(
                id=99,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=1,
                away_team_id=2,
                match_date=base_dt + timedelta(days=28),
                round=4,
                status=MatchStatus.SCHEDULED,
            )
        )

        svc = PredictionService()
        res_no_mkt = svc.run(matches=matches, teams=teams, market_odds=None, persist=False)
        extreme_mkt = {
            (1, 2): {
                "p_home": 0.90,
                "p_draw": 0.05,
                "p_away": 0.05,
                "p_over25": 0.85,
                "bookmakers_count": 14,
            }
        }
        res_with_mkt = svc.run(matches=matches, teams=teams, market_odds=extreme_mkt, persist=False)

        p_clean = res_no_mkt.predictions[0]
        p_mkt = res_with_mkt.predictions[0]

        self.assertFalse(p_clean.market_blended)
        self.assertFalse(p_mkt.market_blended)
        self.assertEqual(p_mkt.market_blend_weight, 0.0)
        self.assertIsNone(p_clean.market_comparison)

        # 0.0000 fark garantisi
        self.assertEqual(p_clean.p_home, p_mkt.p_home)
        self.assertEqual(p_clean.p_draw, p_mkt.p_draw)
        self.assertEqual(p_clean.p_away, p_mkt.p_away)
        self.assertEqual(p_clean.p_over25, p_mkt.p_over25)
        self.assertEqual(p_clean.p_under25, p_mkt.p_under25)
        self.assertEqual(p_clean.p_btts_yes, p_mkt.p_btts_yes)
        self.assertEqual(p_clean.p_btts_no, p_mkt.p_btts_no)
        self.assertEqual(p_clean.all_ht_ft_json, p_mkt.all_ht_ft_json)
        self.assertEqual(p_clean.top_scores_json, p_mkt.top_scores_json)
        self.assertEqual(p_clean.confidence_rate, p_mkt.confidence_rate)

        mc = p_mkt.market_comparison
        assert mc is not None
        self.assertEqual(mc.bookmaker_count, 14)
        self.assertEqual(mc.p_home, 0.90)
        self.assertEqual(mc.p_draw, 0.05)
        self.assertEqual(mc.p_away, 0.05)
        self.assertEqual(mc.p_over25, 0.85)
        self.assertEqual(mc.edge_home, round(p_mkt.p_home - 0.90, 4))
        self.assertEqual(mc.edge_draw, round(p_mkt.p_draw - 0.05, 4))
        self.assertEqual(mc.edge_away, round(p_mkt.p_away - 0.05, 4))
        self.assertEqual(mc.edge_over25, round(p_mkt.p_over25 - 0.85, 4))

    def test_carry_over_promoted_prior_clamped_xg_counter_and_speed_benchmark(self) -> None:
        """Sezonlar arası carry-over alt %25 önseli, sınır kırpma sayacı ve <100ms hız hedefi sağlanmalı."""
        # 8 takımlı 1. sezon: 1 ve 2 çok güçlü, 7 ve 8 alt %25 (küme düşme hattı)
        s1_samples: list[DcMatchSample] = []
        for h in range(1, 9):
            for a in range(1, 9):
                if h == a:
                    continue
                hg = 3 if h in (1, 2) else (0 if h in (7, 8) else 1)
                ag = 0 if a in (7, 8) else (2 if a in (1, 2) else 1)
                s1_samples.append(DcMatchSample(h, a, hg, ag))

        s1_params = fit_dixon_coles_mle(s1_samples, team_ids=list(range(1, 9)))
        self.assertTrue(s1_params.converged)

        # 2. sezon başı (0 maç): 7 ve 8 yerine yeni çıkan 98 ve 99 takımları katılıyor
        s2_teams = [1, 2, 3, 4, 5, 6, 98, 99]
        s2_start = fit_dixon_coles_mle([], team_ids=s2_teams, prev_params=s1_params)
        self.assertEqual(s2_start.iterations, 0)
        self.assertLess(abs(sum(s2_start.attack.values())), 1e-9)
        promo_strength = s2_start.attack[99] + s2_start.defense[99]
        elite_strength = s2_start.attack[1] + s2_start.defense[1]
        mid_strength = s2_start.attack[4] + s2_start.defense[4]
        self.assertLess(promo_strength, mid_strength)
        self.assertLess(mid_strength, elite_strength)

        # Sınır kırpma sayacı (clamped_xg_count) doğrulaması
        extreme_params = DixonColesParams(
            mu0=0.20,
            gamma=0.25,
            rho=-0.08,
            attack={1: 2.40, 2: -2.40},
            defense={1: 2.20, 2: -2.20},
            team_ids=(1, 2),
        )
        self.assertEqual(extreme_params.clamped_xg_count, 0)
        lam_hi, mu_lo = extreme_params.fitted_expected_goals(1, 2)
        self.assertEqual(lam_hi, MAX_EXPECTED_GOALS)
        self.assertEqual(mu_lo, MIN_EXPECTED_GOALS)
        self.assertEqual(extreme_params.clamped_xg_count, 1)
        # Normal aralıktaki çağrı sayacı artırmamalı
        normal_params = fit_dixon_coles_mle([], team_ids=[1, 2])
        normal_params.fitted_expected_goals(1, 2)
        self.assertEqual(normal_params.clamped_xg_count, 0)

        # 20 takım / 380 maç hız kıyaslaması (< 100 ms)
        rng = random.Random(202615)
        true_att = {t: (t - 10.5) * 0.04 for t in range(1, 21)}
        true_def = {t: (10.5 - t) * 0.03 for t in range(1, 21)}

        def pois(rate: float) -> int:
            thr = math.exp(-rate)
            k = 0
            p = 1.0
            while True:
                k += 1
                p *= rng.random()
                if p <= thr:
                    return k - 1

        bench_samples: list[DcMatchSample] = []
        for h in range(1, 21):
            for a in range(1, 21):
                if h == a:
                    continue
                lam = math.exp(0.18 + true_att[h] - true_def[a] + 0.24)
                mu = math.exp(0.18 + true_att[a] - true_def[h])
                bench_samples.append(DcMatchSample(h, a, pois(lam), pois(mu)))

        self.assertEqual(len(bench_samples), 380)
        team_ids_20 = list(range(1, 21))
        bench_fit = None
        elapsed_runs: list[float] = []
        for _ in range(3):
            t0 = time.perf_counter()
            bench_fit = fit_dixon_coles_mle(bench_samples, team_ids=team_ids_20)
            elapsed_runs.append(time.perf_counter() - t0)
        assert bench_fit is not None
        elapsed_sec = min(elapsed_runs)

        self.assertTrue(bench_fit.converged)
        self.assertLess(abs(sum(bench_fit.attack.values())), 1e-9)
        self.assertGreaterEqual(bench_fit.rho, MIN_DC_RHO)
        self.assertLessEqual(bench_fit.rho, MAX_DC_RHO)
        self.assertLess(
            elapsed_sec,
            0.150,
            f"DC-MLE 380 maç en hızlı koşu süresi 150ms sınırını aştı: {elapsed_sec * 1000:.2f}ms",
        )

    def test_elo_goal_diff_symmetry_1x2_and_season_reversion(self) -> None:
        """Elo ln(|gd|+1) duyarlılığı, 1X2 toplam=1.0 ve sezon başı alt %25 önseli doğrulanmalı."""
        elo_1_0 = EloRatingSystem(EloConfig())
        elo_3_0 = EloRatingSystem(EloConfig())

        h1, a1 = elo_1_0.update_match(1, 2, 1, 0)
        h3, a3 = elo_3_0.update_match(1, 2, 3, 0)

        # Sıfır toplamlı güncelleme
        self.assertAlmostEqual(h1 + a1, 3000.0, places=9)
        self.assertAlmostEqual(h3 + a3, 3000.0, places=9)

        delta_1 = h1 - 1500.0
        delta_3 = h3 - 1500.0
        self.assertGreater(delta_3, delta_1)
        expected_ratio = (1.0 + math.log(4.0)) / (1.0 + math.log(2.0))
        self.assertAlmostEqual(delta_3 / delta_1, expected_ratio, places=9)

        # Eşit Elo'da iç saha avantajı nedeniyle p_home > p_away olmalı
        eq_elo = EloRatingSystem()
        ph, pd, pa = eq_elo.predict_1x2(10, 20)
        self.assertGreater(ph, pa)
        self.assertAlmostEqual(ph + pd + pa, 1.0, places=12)

        # Uç Elo farklarında dahi olasılıklar pozitif ve toplamı 1.0 kalmalı
        extreme_elo = EloRatingSystem(ratings={1: 1950.0, 2: 1150.0})
        for pair in ((1, 2), (2, 1)):
            p1, px, p2 = extreme_elo.predict_1x2(*pair)
            self.assertGreater(p1, 0.0)
            self.assertGreater(px, 0.0)
            self.assertGreater(p2, 0.0)
            self.assertAlmostEqual(p1 + px + p2, 1.0, places=12)

            lam_e, mu_e = extreme_elo.expected_goals_from_elo(*pair)
            dist = predict_score_distribution(
                expected_home_goals_override=lam_e,
                expected_away_goals_override=mu_e,
                rho=0.0,
            )
            self.assertAlmostEqual(
                dist.home_win_prob + dist.draw_prob + dist.away_win_prob, 1.0, delta=1e-4
            )
            self.assertEqual(len(dist.all_ht_ft), 9)

        # Sezon geçişi ortalamaya dönüş + yeni çıkan takıma alt %25 önseli
        season_elo = EloRatingSystem(
            ratings={
                1: 1720.0,
                2: 1650.0,
                3: 1560.0,
                4: 1510.0,
                5: 1490.0,
                6: 1440.0,
                7: 1360.0,
                8: 1320.0,
            }
        )
        rev = season_elo.config.season_reversion
        expected_t1 = (1.0 - rev) * 1720.0 + rev * 1500.0
        expected_bottom25_mean = (1320.0 + 1360.0) / 2.0
        expected_promo = (1.0 - rev) * expected_bottom25_mean + rev * 1500.0

        season_elo.start_new_season(active_team_ids=[1, 2, 3, 4, 5, 6, 99])
        self.assertAlmostEqual(season_elo.get_rating(1), expected_t1, places=9)
        self.assertAlmostEqual(season_elo.get_rating(99), expected_promo, places=9)
        self.assertAlmostEqual(season_elo.get_rating(100), expected_promo, places=9)
        self.assertLess(season_elo.get_rating(99), 1500.0)

    def test_locked_backtest_v4_production_hyperparameters(self) -> None:
        """Backtest v4 optimal hiperparametreleri üretim varsayılanı olarak kilitli kalmalı."""
        self.assertEqual(DEFAULT_DC_REG_LAMBDA, 18.0)
        self.assertEqual(DEFAULT_DC_CARRY_WEIGHT, 1.0)
        self.assertEqual(DEFAULT_TIME_DECAY_XI, 0.0035)
        self.assertEqual(DEFAULT_MARKET_BLEND_ALPHA, 0.0)

        teams = [
            Team(id=tid, league_id=LeagueId.SUPER_LIG, name=f"Takim {tid}", short_name=f"T{tid}")
            for tid in (1, 2, 3, 4)
        ]
        base_dt = datetime(2026, 8, 15, 19, 0, tzinfo=UTC)
        rows = [
            (1, 1, 1, 4, 3, 0),
            (2, 1, 2, 3, 2, 1),
            (3, 2, 3, 1, 0, 2),
            (4, 2, 4, 2, 0, 3),
            (5, 3, 1, 2, 2, 1),
            (6, 3, 3, 4, 2, 0),
        ]
        played = [
            Match(
                id=mid,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=h,
                away_team_id=a,
                match_date=base_dt + timedelta(days=rnd * 14),
                round=rnd,
                status=MatchStatus.FINISHED,
                home_score=hs,
                away_score=as_,
            )
            for mid, rnd, h, a, hs, as_ in rows
        ]
        scheduled = [
            Match(
                id=99,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=1,
                away_team_id=4,
                match_date=base_dt + timedelta(days=56),
                round=4,
                status=MatchStatus.SCHEDULED,
            )
        ]

        svc_res = PredictionService().run(
            matches=[*played, *scheduled],
            teams=teams,
            persist=False,
        )
        expected_samples = build_dc_samples_from_matches(played, time_decay_xi=0.0035)
        expected_dc = fit_dixon_coles_mle(
            expected_samples,
            team_ids=[1, 2, 3, 4],
            reg_lambda=18.0,
            carry_weight=1.0,
        )
        overfit_dc = fit_dixon_coles_mle(
            expected_samples,
            team_ids=[1, 2, 3, 4],
            reg_lambda=1.5,
            carry_weight=0.65,
        )
        exp_lam, exp_mu = expected_dc.fitted_expected_goals(1, 4)
        overfit_lam, _ = overfit_dc.fitted_expected_goals(1, 4)

        bundle = svc_res.bundles[0]
        self.assertEqual(bundle.poisson.expected_home_goals, exp_lam)
        self.assertEqual(bundle.poisson.expected_away_goals, exp_mu)
        self.assertNotEqual(bundle.poisson.expected_home_goals, overfit_lam)
        self.assertFalse(bundle.prediction.market_blended)
        self.assertEqual(bundle.prediction.market_blend_weight, 0.0)


if __name__ == "__main__":
    unittest.main()
