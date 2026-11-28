"""GÖREV-17: 4-lig oyuncu istatistik adaptörü, katkı ağırlıklı sakatlık motoru ve analiz testleri."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from engine.config import LeagueId
from engine.models.schemas import (
    ImpactLevel,
    Injury,
    Match,
    MatchStatus,
    PlayerPosition,
    Team,
)
from engine.predictors.analyst import generate_match_analysis_texts
from engine.predictors.poisson import predict_score_distribution
from engine.predictors.ratings import build_team_ratings, calculate_injury_degradation
from engine.scrapers.base import BaseScraper
from engine.scrapers.fixtures import FixturesScraper
from engine.scrapers.fusion import enrich_injuries_with_player_stats, fuse_team_metrics
from engine.scrapers.injuries import InjuriesScraper
from engine.scrapers.pipeline import IngestionPipeline
from engine.scrapers.sources import (
    ESPN_PLAYER_SOURCE_NAME,
    FOTMOB_PLAYER_SOURCE_NAME,
    FPL_SOURCE_NAME,
    PLAYER_STATS_USER_AGENT,
    ROLE_BENCH,
    ROLE_ROTATION,
    ROLE_STAR,
    ROLE_STARTER,
    UNDERSTAT_PLAYER_SOURCE_NAME,
    ESPNAdapter,
    FootballDataAdapter,
    PlayerSeasonStats,
    PlayerStatsAdapter,
    PlayerStatsLeagueData,
    SecondaryCheckAdapter,
    UnderstatAdapter,
    compute_player_importance,
    compute_squad_quality_score,
    parse_espn_roster_players,
    parse_fotmob_stat_lists,
    parse_fpl_bootstrap_players,
    parse_understat_players_data,
)
from engine.tests.test_scrapers import MOCK_FIXTURES_HTML, MOCK_INJURIES_HTML

MOCK_FPL_BOOTSTRAP: dict[str, Any] = {
    "teams": [
        {"id": 1, "name": "Arsenal"},
        {"id": 2, "name": "Man City"},
    ],
    "elements": [
        {
            "first_name": "Bukayo",
            "second_name": "Saka",
            "web_name": "Saka",
            "team": 1,
            "element_type": 3,
            "minutes": 1020,
            "starts": 12,
            "goals_scored": 7,
            "assists": 8,
            "expected_goals": "6.45",
        },
        {
            "first_name": "David",
            "second_name": "Raya Martin",
            "web_name": "Raya",
            "team": 1,
            "element_type": 1,
            "minutes": 1080,
            "starts": 12,
            "goals_scored": 0,
            "assists": 0,
            "expected_goals": "0.00",
        },
        {
            "first_name": "Rodrigo",
            "second_name": "Hernandez Cascante",
            "web_name": "Rodri",
            "team": 2,
            "element_type": 3,
            "minutes": 990,
            "starts": 11,
            "goals_scored": 2,
            "assists": 3,
            "expected_goals": "1.80",
        },
        {
            "first_name": "Academy",
            "second_name": "Striker",
            "web_name": "A.Striker",
            "team": 1,
            "element_type": 4,
            "minutes": 35,
            "starts": 0,
            "goals_scored": 0,
            "assists": 0,
            "expected_goals": "0.05",
        },
        {
            "first_name": "Other",
            "second_name": "Scorer",
            "web_name": "Scorer",
            "team": 1,
            "element_type": 4,
            "minutes": 800,
            "starts": 9,
            "goals_scored": 13,
            "assists": 2,
            "expected_goals": "10.10",
        },
    ],
}

MOCK_UNDERSTAT_JSON: dict[str, Any] = {
    "players": [
        {
            "id": "10",
            "player_name": "Raphinha",
            "games": "14",
            "time": "1180",
            "goals": "11",
            "xG": "9.40",
            "assists": "6",
            "position": "F M",
            "team_title": "Barcelona",
        },
        {
            "id": "11",
            "player_name": "Inaki Pena",
            "games": "14",
            "time": "1260",
            "goals": "0",
            "xG": "0.00",
            "assists": "0",
            "position": "GK",
            "team_title": "Barcelona",
        },
        {
            "id": "12",
            "player_name": "Pablo Torre",
            "games": "3",
            "time": "75",
            "goals": "0",
            "xG": "0.15",
            "assists": "0",
            "position": "M S",
            "team_title": "Girona, Barcelona",
        },
    ]
}

MOCK_FOTMOB_MINS: dict[str, Any] = {
    "TopLists": [
        {
            "StatList": [
                {
                    "ParticipantName": "Mauro Icardi",
                    "ParticiantId": 101,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 910,
                    "MatchesPlayed": 11,
                    "StatValue": 910.0,
                    "Positions": [115],
                },
                {
                    "ParticipantName": "Fernando Muslera",
                    "ParticiantId": 102,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 1080,
                    "MatchesPlayed": 12,
                    "StatValue": 1080.0,
                    "Positions": [11],
                },
                {
                    "ParticipantName": "Çağlar Söyüncü",
                    "ParticiantId": 201,
                    "TeamName": "Fenerbahçe",
                    "MinutesPlayed": 900,
                    "MatchesPlayed": 10,
                    "StatValue": 900.0,
                    "Positions": [36],
                },
                {
                    "ParticipantName": "Genç Forvet",
                    "ParticiantId": 103,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 50,
                    "MatchesPlayed": 2,
                    "StatValue": 50.0,
                    "Positions": [115],
                },
            ]
        }
    ]
}

MOCK_FOTMOB_GOALS: dict[str, Any] = {
    "TopLists": [
        {
            "StatList": [
                {
                    "ParticipantName": "Mauro Icardi",
                    "ParticiantId": 101,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 910,
                    "MatchesPlayed": 11,
                    "StatValue": 9.0,
                    "Positions": [115],
                },
                {
                    "ParticipantName": "Victor Osimhen",
                    "ParticiantId": 104,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 850,
                    "MatchesPlayed": 10,
                    "StatValue": 11.0,
                    "Positions": [115],
                },
            ]
        }
    ]
}

MOCK_FOTMOB_ASSISTS: dict[str, Any] = {
    "TopLists": [
        {
            "StatList": [
                {
                    "ParticipantName": "Mauro Icardi",
                    "ParticiantId": 101,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 910,
                    "MatchesPlayed": 11,
                    "StatValue": 4.0,
                    "Positions": [115],
                }
            ]
        }
    ]
}

MOCK_FOTMOB_RATING: dict[str, Any] = {
    "TopLists": [
        {
            "StatList": [
                {
                    "ParticipantName": "Mauro Icardi",
                    "ParticiantId": 101,
                    "TeamName": "Galatasaray",
                    "MinutesPlayed": 910,
                    "MatchesPlayed": 11,
                    "StatValue": 7.85,
                    "Positions": [115],
                }
            ]
        }
    ]
}

MOCK_ESPN_ROSTER: dict[str, Any] = {
    "athletes": [
        {
            "displayName": "Ousmane Dembele",
            "shortName": "O. Dembele",
            "position": {"abbreviation": "F"},
            "statistics": {
                "splits": {
                    "categories": [
                        {
                            "name": "general",
                            "stats": [
                                {"name": "appearances", "value": 12.0},
                                {"name": "subIns", "value": 1.0},
                                {"name": "totalGoals", "value": 8.0},
                                {"name": "goalAssists", "value": 5.0},
                            ],
                        }
                    ]
                }
            },
        },
        {
            "displayName": "Yedek Kaleci",
            "shortName": "Y. Kaleci",
            "position": {"abbreviation": "G"},
            "statistics": {
                "splits": {
                    "categories": [
                        {
                            "name": "general",
                            "stats": [
                                {"name": "appearances", "value": 0.0},
                                {"name": "subIns", "value": 0.0},
                                {"name": "totalGoals", "value": 0.0},
                                {"name": "goalAssists", "value": 0.0},
                            ],
                        }
                    ]
                }
            },
        },
    ]
}


class PlayerStatsAndInjuryEngineTests(unittest.TestCase):
    def test_compute_player_importance_boundaries_and_monotonicity(self) -> None:
        # Yedek oyuncu: minute_share < 0.15 ve goal_contribution_share < 0.10 -> [0.10, 0.25], "Yedek"
        s_zero, r_zero = compute_player_importance(0.0, 0.0, appearances=0)
        s_bench, r_bench = compute_player_importance(0.05, 0.0, appearances=2)
        s_edge_bench, r_edge_bench = compute_player_importance(0.14, 0.08, appearances=4)
        for sc, rl in ((s_zero, r_zero), (s_bench, r_bench), (s_edge_bench, r_edge_bench)):
            self.assertGreaterEqual(sc, 0.10)
            self.assertLessEqual(sc, 0.25)
            self.assertEqual(rl, ROLE_BENCH)
        self.assertLessEqual(s_zero, s_bench)
        self.assertLessEqual(s_bench, s_edge_bench)

        # Ara bölge: Rotasyon ve İlk 11 geçişi
        s_rot, r_rot = compute_player_importance(0.28, 0.04, appearances=7)
        s_xi, r_xi = compute_player_importance(0.52, 0.06, appearances=10)
        self.assertGreaterEqual(s_rot, 0.30)
        self.assertLessEqual(s_rot, 0.78)
        self.assertEqual(r_rot, ROLE_ROTATION)
        self.assertGreater(s_xi, s_rot)
        self.assertEqual(r_xi, ROLE_STARTER)

        # Yıldız / As ve düzenli İlk 11: [0.80, 1.00]
        s_reg_xi, r_reg_xi = compute_player_importance(0.68, 0.02, appearances=11)
        s_star, r_star = compute_player_importance(0.88, 0.38, appearances=14, rating=7.9)
        self.assertGreaterEqual(s_reg_xi, 0.80)
        self.assertLessEqual(s_reg_xi, 1.00)
        self.assertEqual(r_reg_xi, ROLE_STARTER)
        self.assertGreaterEqual(s_star, 0.90)
        self.assertLessEqual(s_star, 1.00)
        self.assertEqual(r_star, ROLE_STAR)

    def test_parsers_fpl_understat_fotmob_and_espn(self) -> None:
        # 1) FPL ayrıştırıcısı
        fpl_players = parse_fpl_bootstrap_players(MOCK_FPL_BOOTSTRAP)
        self.assertEqual(len(fpl_players), 5)
        saka = next(p for p in fpl_players if "Saka" in p.player_name)
        self.assertIsInstance(saka, PlayerSeasonStats)
        acad = next(p for p in fpl_players if "Academy" in p.player_name)
        rodri = next(p for p in fpl_players if "Rodrigo" in p.player_name)
        self.assertEqual(saka.position, "MID")
        self.assertEqual(saka.role_label, ROLE_STAR)
        self.assertGreaterEqual(saka.importance_score, 0.88)
        self.assertEqual(acad.role_label, ROLE_BENCH)
        self.assertLessEqual(acad.importance_score, 0.25)
        self.assertIn("Rodri", rodri.aliases)

        # 2) Understat JSON ve HTML gömülü playersData ayrıştırıcısı
        us_players = parse_understat_players_data(MOCK_UNDERSTAT_JSON)
        self.assertEqual(len(us_players), 3)
        raphinha = next(p for p in us_players if p.player_name == "Raphinha")
        torre = next(p for p in us_players if p.player_name == "Pablo Torre")
        self.assertEqual(raphinha.role_label, ROLE_STAR)
        self.assertEqual(torre.team_name, "Barcelona")
        self.assertEqual(torre.role_label, ROLE_BENCH)

        escaped_js = json.dumps(MOCK_UNDERSTAT_JSON["players"]).replace("'", "\\'")
        html_blob = f"<script>var playersData = JSON.parse('{escaped_js}');</script>"
        self.assertEqual(len(parse_understat_players_data(html_blob)), 3)

        # 3) FotMob stat listeleri birleştirme ayrıştırıcısı
        fm_players = parse_fotmob_stat_lists(
            mins_payload=MOCK_FOTMOB_MINS,
            goals_payload=MOCK_FOTMOB_GOALS,
            assists_payload=MOCK_FOTMOB_ASSISTS,
            rating_payload=MOCK_FOTMOB_RATING,
        )
        icardi = next(p for p in fm_players if p.player_name == "Mauro Icardi")
        genc = next(p for p in fm_players if p.player_name == "Genç Forvet")
        self.assertEqual(icardi.goals, 9)
        self.assertEqual(icardi.assists, 4)
        self.assertAlmostEqual(icardi.rating or 0.0, 7.85, places=2)
        self.assertEqual(icardi.role_label, ROLE_STAR)
        self.assertEqual(genc.role_label, ROLE_BENCH)

        # 4) ESPN kadro ayrıştırıcısı
        espn_players = parse_espn_roster_players([("Paris Saint-Germain", MOCK_ESPN_ROSTER)])
        dembele = next(p for p in espn_players if "Dembele" in p.player_name)
        yedek_gk = next(p for p in espn_players if "Yedek" in p.player_name)
        self.assertEqual(dembele.role_label, ROLE_STAR)
        self.assertEqual(yedek_gk.minutes, 0)
        self.assertEqual(yedek_gk.role_label, ROLE_BENCH)

    def test_adapter_user_agent_and_fallback_chain_without_network(self) -> None:
        seen_uas: list[str] = []

        def mock_handler(request: httpx.Request) -> httpx.Response:
            seen_uas.append(request.headers.get("User-Agent", ""))
            url = str(request.url)
            if "fantasy.premierleague.com" in url:
                return httpx.Response(200, json=MOCK_FPL_BOOTSTRAP)
            if "understat.com" in url:
                return httpx.Response(200, text="<html><link href='/css/errors.css'></html>")
            if "fotmob.com/leagues/87/" in url:
                nd = {
                    "props": {
                        "pageProps": {
                            "stats": {
                                "seasonStatLinks": [{"Name": "2026/2027", "TournamentId": 38843}]
                            }
                        }
                    }
                }
                return httpx.Response(
                    200,
                    text=f'<script id="__NEXT_DATA__">{json.dumps(nd)}</script>',
                )
            if "data.fotmob.com/stats/87/season/38843/mins_played.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_MINS)
            if "data.fotmob.com/stats/87/season/38843/goals.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_GOALS)
            if "data.fotmob.com/stats/87/season/38843/" in url:
                return httpx.Response(200, json={"TopLists": [{"StatList": []}]})
            if "site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/100/roster" in url:
                return httpx.Response(200, json=MOCK_ESPN_ROSTER)
            if "site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams" in url:
                return httpx.Response(
                    200,
                    json={
                        "sports": [
                            {
                                "leagues": [
                                    {
                                        "teams": [
                                            {"team": {"id": "100", "displayName": "PSG"}}
                                        ]
                                    }
                                ]
                            }
                        ]
                    },
                )
            return httpx.Response(503)

        # Varsayılan istemcinin tekil açık kimlikli User-Agent kullandığını doğrula
        default_adapter = PlayerStatsAdapter()
        try:
            self.assertEqual(
                default_adapter._client.headers.get("User-Agent"),
                PLAYER_STATS_USER_AGENT,
            )
            self.assertNotIn("Mozilla", PLAYER_STATS_USER_AGENT)
        finally:
            default_adapter.close()

        with httpx.Client(
            headers={"User-Agent": PLAYER_STATS_USER_AGENT},
            transport=httpx.MockTransport(mock_handler),
        ) as mock_client:
            adapter = PlayerStatsAdapter(client=mock_client)
            pl_data, pl_diag = adapter.fetch_league(LeagueId.PREMIER_LEAGUE, season="2026-2027")
            ll_data, ll_diag = adapter.fetch_league(LeagueId.LA_LIGA, season="2026-2027")
            l1_data, l1_diag = adapter.fetch_league(LeagueId.LIGUE_1, season="2026-2027")

        self.assertTrue(pl_diag["ok"])
        self.assertEqual(pl_data.source_name, FPL_SOURCE_NAME)
        self.assertTrue(ll_diag["ok"])
        self.assertEqual(ll_data.source_name, FOTMOB_PLAYER_SOURCE_NAME)
        self.assertTrue(l1_diag["ok"])
        self.assertEqual(l1_data.source_name, ESPN_PLAYER_SOURCE_NAME)
        self.assertTrue(all(ua == PLAYER_STATS_USER_AGENT for ua in seen_uas))
        self.assertNotEqual(UNDERSTAT_PLAYER_SOURCE_NAME, "")

    def test_star_vs_third_choice_striker_produces_at_least_3x_attack_drop(self) -> None:
        star_imp, star_role = compute_player_importance(
            minute_share=0.88, goal_contribution_share=0.38, appearances=14
        )
        bench_imp, bench_role = compute_player_importance(
            minute_share=0.05, goal_contribution_share=0.0, appearances=2
        )
        self.assertEqual(star_role, ROLE_STAR)
        self.assertEqual(bench_role, ROLE_BENCH)

        star_fw = Injury(
            team_id=1,
            player_name="Yıldız Santrafor",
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
        bench_fw = Injury(
            team_id=1,
            player_name="Üçüncü Yedek Forvet",
            position=PlayerPosition.FW,
            reason="Ayak bileği burkulması",
            impact_level=ImpactLevel.LOW,
            verified_by_multiple_sources=True,
            minutes_share=0.05,
            goals=0,
            assists=0,
            goal_contribution_share=0.0,
            importance_score=bench_imp,
            player_role_label=bench_role,
        )

        deg_star = calculate_injury_degradation([star_fw])
        deg_bench = calculate_injury_degradation([bench_fw])

        self.assertGreater(deg_bench.attack_drop_pct, 0.0)
        self.assertGreaterEqual(deg_star.attack_drop_pct, 3.0 * deg_bench.attack_drop_pct)
        self.assertGreater(deg_star.attack_drop_pct / deg_bench.attack_drop_pct, 5.0)

        # Eşleşmeyen (importance_score=None) sakatlık mevcut ImpactLevel cezasını %100 korumalı
        unmatched_high_fw = Injury(
            team_id=1,
            player_name="Eşleşmeyen Forvet",
            position=PlayerPosition.FW,
            reason="Çapraz bağ",
            impact_level=ImpactLevel.HIGH,
            verified_by_multiple_sources=True,
        )
        unmatched_med_mid = Injury(
            team_id=1,
            player_name="Eşleşmeyen Orta Saha",
            position=PlayerPosition.MID,
            reason="Cezalı",
            impact_level=ImpactLevel.MEDIUM,
            verified_by_multiple_sources=True,
        )
        self.assertIsNone(unmatched_high_fw.importance_score)
        self.assertAlmostEqual(
            calculate_injury_degradation([unmatched_high_fw]).attack_drop_pct, 16.0, places=2
        )
        deg_mid = calculate_injury_degradation([unmatched_med_mid])
        self.assertAlmostEqual(deg_mid.attack_drop_pct, 6.0, places=2)
        self.assertAlmostEqual(deg_mid.defense_vulnerability_pct, 5.0, places=2)

        # DB payload SQL dışı alanları sızdırmamalı
        db_payload = star_fw.to_db_payload()
        for non_db in (
            "minutes_share",
            "goals",
            "assists",
            "goal_contribution_share",
            "importance_score",
            "player_role_label",
        ):
            self.assertNotIn(non_db, db_payload)

    def test_enrichment_fuzzy_matching_squad_quality_and_turkish_analyst(self) -> None:
        teams = [
            Team(id=1, league_id=LeagueId.SUPER_LIG, name="Galatasaray SK", short_name="GS"),
            Team(id=2, league_id=LeagueId.SUPER_LIG, name="Fenerbahçe", short_name="FB"),
        ]
        fm_players = parse_fotmob_stat_lists(
            mins_payload=MOCK_FOTMOB_MINS,
            goals_payload=MOCK_FOTMOB_GOALS,
            assists_payload=MOCK_FOTMOB_ASSISTS,
            rating_payload=MOCK_FOTMOB_RATING,
        )
        ps_data = PlayerStatsLeagueData(
            league_id=LeagueId.SUPER_LIG,
            players=fm_players,
            source_name=FOTMOB_PLAYER_SOURCE_NAME,
        )

        raw_injuries = [
            Injury(
                team_id=1,
                player_name="M. Icardi",
                position=PlayerPosition.FW,
                reason="Arka adale sakatlığı",
                impact_level=ImpactLevel.MEDIUM,
                verified_by_multiple_sources=True,
            ),
            Injury(
                team_id=2,
                player_name="Caglar Soyuncu",
                position=PlayerPosition.DEF,
                reason="Kas zorlanması",
                impact_level=ImpactLevel.MEDIUM,
            ),
            Injury(
                team_id=2,
                player_name="Genç Forvet",  # Galatasaray oyuncusu, Fenerbahçe'de eşleşmemeli!
                position=PlayerPosition.FW,
                reason="Hafif ağrı",
                impact_level=ImpactLevel.MEDIUM,
            ),
            Injury(
                team_id=2,
                player_name="Tamamen Bilinmeyen Oyuncu",
                position=PlayerPosition.MID,
                reason="Sarı kart cezası",
                impact_level=ImpactLevel.HIGH,
            ),
        ]

        enriched, matched_cnt = enrich_injuries_with_player_stats(raw_injuries, teams, ps_data)
        self.assertEqual(matched_cnt, 2)
        self.assertEqual(enriched[0].goals, 9)
        self.assertEqual(enriched[0].assists, 4)
        self.assertEqual(enriched[0].player_role_label, ROLE_STAR)
        self.assertEqual(enriched[0].impact_level, ImpactLevel.HIGH)
        self.assertIsNotNone(enriched[1].importance_score)
        # Farklı takımdaki aynı isim ve bilinmeyen oyuncu eşleşmemeli, ImpactLevel korunmalı
        self.assertIsNone(enriched[2].importance_score)
        self.assertEqual(enriched[2].impact_level, ImpactLevel.MEDIUM)
        self.assertIsNone(enriched[3].importance_score)
        self.assertEqual(enriched[3].impact_level, ImpactLevel.HIGH)

        # Sağlam ilk 11 kadro kalitesi sakatlık arttıkça düşmeli
        gs_only = [p for p in fm_players if p.team_name == "Galatasaray"]
        sq_healthy = compute_squad_quality_score(gs_only, frozenset())
        sq_injured = compute_squad_quality_score(gs_only, {"Mauro Icardi", "Victor Osimhen"})
        self.assertGreater(sq_healthy, sq_injured)
        self.assertGreater(sq_healthy, 0.0)
        self.assertLessEqual(sq_healthy, 100.0)

        fused_metrics = fuse_team_metrics(
            teams,
            player_stats_data=ps_data,
            injuries=[enriched[0]],
        )
        self.assertIsNotNone(fused_metrics[1].squad_quality_score)

        # Türkçe analiz metni: yıldız vs yedek ayrımı ve kadro kalite puanı kontrolü
        bench_only_inj = Injury(
            team_id=2,
            player_name="Üçüncü Yedek",
            position=PlayerPosition.FW,
            reason="Kas ağrısı",
            impact_level=ImpactLevel.LOW,
            minutes_share=0.06,
            goals=0,
            assists=0,
            goal_contribution_share=0.0,
            importance_score=0.14,
            player_role_label=ROLE_BENCH,
        )
        base_dt = datetime(2026, 10, 1, 17, 0, tzinfo=UTC)
        matches = [
            Match(
                id=1,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=1,
                away_team_id=2,
                match_date=base_dt,
                round=1,
                status=MatchStatus.FINISHED,
                home_score=2,
                away_score=1,
            ),
            Match(
                id=2,
                league_id=LeagueId.SUPER_LIG,
                home_team_id=2,
                away_team_id=1,
                match_date=base_dt + timedelta(days=7),
                round=2,
                status=MatchStatus.SCHEDULED,
            ),
        ]
        profiles = build_team_ratings(
            matches,
            injuries=[enriched[0], bench_only_inj],
            team_metrics=fused_metrics,
        )
        self.assertEqual(profiles[1].squad_quality_score, fused_metrics[1].squad_quality_score)

        poisson_res = predict_score_distribution(
            home_attack=profiles[1].adjusted_home_attack,
            away_defense=profiles[2].adjusted_away_defense,
            away_attack=profiles[2].adjusted_away_attack,
            home_defense=profiles[1].adjusted_home_defense,
            sample_matches=4,
        )
        texts = generate_match_analysis_texts(
            home_name="Galatasaray",
            away_name="Fenerbahçe",
            home_profile=profiles[1],
            away_profile=profiles[2],
            poisson_result=poisson_res,
            round_number=2,
        )

        self.assertIn("takım gollerinin %", texts.home_analysis_text)
        self.assertIn("9G 4A", texts.home_analysis_text)
        self.assertIn("%84 süre", texts.home_analysis_text)
        self.assertIn("/100", texts.home_analysis_text)
        self.assertIn("süre payı %6 olan yedek oyuncu", texts.away_analysis_text)
        self.assertIn("ilk 11 kurgusunu sınırlı etkiliyor", texts.away_analysis_text)
        self.assertEqual(len(texts.home_analysis_text.split("\n\n")), 2)
        self.assertEqual(len(texts.away_analysis_text.split("\n\n")), 2)

    def test_pipeline_integrates_mock_player_stats_and_respects_both_mocked(self) -> None:
        def tm_handler(req: httpx.Request) -> httpx.Response:
            if "gesamtspielplan" in str(req.url):
                return httpx.Response(200, text=MOCK_FIXTURES_HTML)
            return httpx.Response(200, text=MOCK_INJURIES_HTML)

        def ext_handler(req: httpx.Request) -> httpx.Response:
            url = str(req.url)
            if "fotmob.com/leagues/71/" in url:
                nd = {
                    "props": {
                        "pageProps": {
                            "stats": {
                                "seasonStatLinks": [
                                    {"Name": "2026/2027", "TournamentId": 1000000512}
                                ]
                            }
                        }
                    }
                }
                return httpx.Response(
                    200, text=f'<script id="__NEXT_DATA__">{json.dumps(nd)}</script>'
                )
            if "mins_played.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_MINS)
            if "goals.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_GOALS)
            if "goal_assist.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_ASSISTS)
            if "rating.json" in url:
                return httpx.Response(200, json=MOCK_FOTMOB_RATING)
            if "expected_goals.json" in url:
                return httpx.Response(200, json={"TopLists": [{"StatList": []}]})
            return httpx.Response(404)

        with (
            httpx.Client(
                base_url="https://mock.tm.local", transport=httpx.MockTransport(tm_handler)
            ) as tm_c,
            httpx.Client(
                headers={"User-Agent": PLAYER_STATS_USER_AGENT},
                transport=httpx.MockTransport(ext_handler),
            ) as ext_c,
        ):
            base_http = BaseScraper(
                base_url="https://mock.tm.local", min_delay=0.0, max_delay=0.0, client=tm_c
            )
            # 1) both_mocked=True iken multi-source ve player_stats_adapter kapalı kalmalı (ağa çıkmamalı)
            offline_pipe = IngestionPipeline(
                http=base_http,
                fixtures_scraper=FixturesScraper(base_http),
                injuries_scraper=InjuriesScraper(base_http),
            )
            self.assertIsNone(offline_pipe.player_stats_adapter)
            offline_res = offline_pipe.run_league(
                LeagueId.SUPER_LIG, reference_date=date(2026, 11, 28), persist=False
            )
            self.assertTrue(all(i.importance_score is None for i in offline_res.injuries))

            # 2) player_stats_adapter verildiğinde sakatlıkları ve squad_quality_score alanını zenginleştirmeli
            enriched_pipe = IngestionPipeline(
                http=base_http,
                fixtures_scraper=FixturesScraper(base_http),
                injuries_scraper=InjuriesScraper(base_http),
                enable_multi_source=True,
                espn_adapter=ESPNAdapter(client=ext_c),
                football_data_adapter=FootballDataAdapter(
                    client=ext_c, allow_mirror_fallback=False
                ),
                understat_adapter=UnderstatAdapter(client=ext_c, allow_opta_bridge=False),
                secondary_adapter=SecondaryCheckAdapter(client=ext_c, allow_live_fallbacks=False),
                player_stats_adapter=PlayerStatsAdapter(client=ext_c),
            )
            res = enriched_pipe.run_league(
                LeagueId.SUPER_LIG, reference_date=date(2026, 11, 28), persist=False
            )

        self.assertIn(FOTMOB_PLAYER_SOURCE_NAME, res.sources_used)
        icardi = next(i for i in res.injuries if "Icardi" in i.player_name)
        self.assertEqual(icardi.goals, 9)
        self.assertEqual(icardi.assists, 4)
        self.assertEqual(icardi.player_role_label, ROLE_STAR)
        gs_team = next(t for t in res.teams if "Galatasaray" in t.name)
        assert gs_team.id is not None
        self.assertIsNotNone(res.team_metrics[gs_team.id].squad_quality_score)


if __name__ == "__main__":
    unittest.main()
