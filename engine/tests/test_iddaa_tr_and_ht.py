"""Türkiye İddaa adaptörü (MBS + 4 pazar + 6s önbellek + dürüst yedek) ve canlı İY skoru birim testleri."""

from __future__ import annotations

import gzip
import json
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

from engine.config import LeagueId
from engine.ledger import canonical_match_key
from engine.models.schemas import Match, MatchStatus, Team
from engine.scrapers.base import BaseScraper
from engine.scrapers.fixtures import FixturesScraper
from engine.scrapers.fusion import (
    TeamAliasResolver,
    build_market_odds_map,
    cross_validate_match_scores,
)
from engine.scrapers.injuries import InjuriesScraper
from engine.scrapers.pipeline import IngestionPipeline
from engine.scrapers.sources import (
    ESPNAdapter,
    FootballDataAdapter,
    IddaaMatchOdds,
    IddaaTrAdapter,
    SecondaryCheckAdapter,
    TheOddsLeagueData,
    UnderstatAdapter,
    build_the_odds_fallback,
    parse_the_odds_events,
    resolve_iddaa_odds_for_bulletin,
)
from engine.scrapers.sources.espn import parse_espn_scoreboard_json
from engine.tests.test_scrapers import MOCK_FIXTURES_HTML, MOCK_INJURIES_HTML
from engine.tests.test_sources_and_fusion import MOCK_ESPN_STANDINGS, MOCK_SPORTSGAMBLER_HTML


def _make_iddaa_v2_event(
    *,
    ci: int,
    hn: str,
    an: str,
    epoch_sec: int = 1795957200,
    mbc: int = 1,
) -> dict[str, Any]:
    return {
        "i": 990001 + ci,
        "sid": 1,
        "il": True,
        "ci": ci,
        "hn": hn,
        "an": an,
        "d": epoch_sec,
        "mbc": mbc,
        "m": [
            {
                "t": 1,
                "st": 1,
                "mbc": mbc,
                "o": [
                    {"no": 1, "odd": 2.15, "wodd": 2.08, "n": "1"},
                    {"no": 2, "odd": 3.35, "wodd": 3.25, "n": "0"},
                    {"no": 3, "odd": 2.85, "wodd": 2.76, "n": "2"},
                ],
            },
            {
                "t": 2,
                "st": 60,
                "sov": "1.5",
                "o": [
                    {"no": 1, "odd": 1.42, "n": "Alt"},
                    {"no": 2, "odd": 2.18, "n": "Üst"},
                ],
            },
            {
                "t": 2,
                "st": 101,
                "sov": "2.5",
                "o": [
                    {"no": 1, "odd": 1.98, "wodd": 1.92, "n": "Alt"},
                    {"no": 2, "odd": 1.56, "wodd": 1.51, "n": "Üst"},
                ],
            },
            {
                "t": 2,
                "st": 89,
                "o": [
                    {"no": 1, "odd": 1.52, "wodd": 1.48, "n": "Var"},
                    {"no": 2, "odd": 1.95, "wodd": 1.90, "n": "Yok"},
                ],
            },
            {
                "t": 2,
                "st": 90,
                "mbc": 1,
                "o": [
                    {"no": 1, "odd": 3.40, "n": "1/1"},
                    {"no": 2, "odd": 12.80, "n": "1/0"},
                    {"no": 3, "odd": 24.50, "n": "1/2"},
                    {"no": 4, "odd": 5.20, "n": "0/1"},
                    {"no": 5, "odd": 5.10, "n": "0/0"},
                    {"no": 6, "odd": 6.40, "n": "0/2"},
                    {"no": 7, "odd": 23.00, "n": "2/1"},
                    {"no": 8, "odd": 13.10, "n": "2/0"},
                    {"no": 9, "odd": 4.65, "n": "2/2"},
                ],
            },
        ],
    }


MOCK_IDDAA_V2_PAYLOAD: dict[str, Any] = {
    "isSuccess": True,
    "data": {
        "events": [
            _make_iddaa_v2_event(ci=584, hn="Beşiktaş", an="Galatasaray", mbc=1),
            _make_iddaa_v2_event(ci=43, hn="Arsenal", an="Manchester City", mbc=1),
            _make_iddaa_v2_event(ci=129, hn="Deportivo La Coruna", an="Barcelona", mbc=2),
            _make_iddaa_v2_event(ci=381, hn="AJ Auxerre", an="Marsilya", mbc=3),
            # Yanlış pozitif olmaması gereken alt/kupa/genç/özel marketler:
            _make_iddaa_v2_event(ci=33472, hn="Arsenal U21", an="Chelsea U21", mbc=3),
            _make_iddaa_v2_event(ci=1951, hn="Cadiz", an="Zaragoza", mbc=3),
            _make_iddaa_v2_event(ci=151, hn="Liverpool", an="Everton", mbc=1),
            _make_iddaa_v2_event(ci=80675, hn="Fenerbahçe Özel", an="Süper Lig", mbc=1),
        ]
    },
}


class IddaaTrAdapterAndFallbackTests(unittest.TestCase):
    def test_iddaa_v2_parsing_competition_filtering_and_6h_cache_hit_expiry(self) -> None:
        clock = [1_700_000_000.0]
        http_calls = 0

        raw_gzipped = gzip.compress(json.dumps(MOCK_IDDAA_V2_PAYLOAD).encode("utf-8"))

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal http_calls
            http_calls += 1
            if "sportsbookv2.iddaa.com/sportsbook/events" in str(req.url):
                return httpx.Response(
                    200,
                    content=raw_gzipped,
                    headers={"Content-Type": "application/json"},
                )
            return httpx.Response(404)

        with (
            tempfile.TemporaryDirectory() as tmp,
            httpx.Client(transport=httpx.MockTransport(handler)) as client,
        ):
            cache_file = Path(tmp) / "iddaa_tr_cache.json"
            adapter = IddaaTrAdapter(
                client=client,
                cache_path=cache_file,
                cache_ttl_seconds=21600.0,
                now_fn=lambda: clock[0],
            )

            matches, diag = adapter.fetch_program()
            self.assertTrue(diag["ok"])
            self.assertEqual(http_calls, 1)
            self.assertEqual(len(matches), 4)
            self.assertTrue(cache_file.is_file())

            by_lg = {m.league_id: m for m in matches}
            self.assertEqual(
                set(by_lg.keys()),
                {"super_lig", "premier_league", "la_liga", "ligue_1"},
            )
            sl_m = by_lg["super_lig"]
            self.assertEqual(sl_m.odds_source, "Iddaa-TR")
            self.assertEqual(sl_m.mbs, 1)
            self.assertEqual(sl_m.odds_1x2, {"1": 2.15, "X": 3.35, "2": 2.85})
            self.assertEqual(sl_m.odds_ou25, {"Alt": 1.98, "Üst": 1.56})
            self.assertEqual(sl_m.odds_btts, {"KG Var": 1.52, "KG Yok": 1.95})
            self.assertEqual(len(sl_m.odds_ht_ft), 9)
            self.assertEqual(sl_m.odds_ht_ft["1/X"], 12.80)
            self.assertEqual(sl_m.odds_ht_ft["X/X"], 5.10)
            self.assertEqual(by_lg["la_liga"].mbs, 2)
            self.assertEqual(by_lg["ligue_1"].mbs, 3)

            # 6 saat dolmadan (t + 3600s) ikinci çağrı: ağa çıkmadan disk önbelleğinden dönmeli
            clock[0] += 3600.0
            cached_lg, lg_diag = adapter.fetch_league(LeagueId.SUPER_LIG)
            self.assertEqual(http_calls, 1)
            self.assertTrue(lg_diag["ok"])
            self.assertEqual(len(cached_lg), 1)

            # 6 saat aşıldığında (t + 21601s): önbellek süresi dolar ve taze HTTP çağrısı yapılır
            clock[0] += 21601.0
            refreshed, _ = adapter.fetch_program()
            self.assertEqual(http_calls, 2)
            self.assertEqual(len(refreshed), 4)

    def test_nesine_secondary_fallback_when_iddaa_v2_blocked(self) -> None:
        nesine_payload = {
            "sg": {
                "EA": [
                    {
                        "LC": 43,
                        "TYPE": 1,
                        "GT": 1,
                        "HN": "Arsenal",
                        "AN": "Man. City",
                        "ESD": 1795969800000,
                        "EMBS": 1,
                        "MA": [
                            {
                                "MT": 1,
                                "MST": 1,
                                "MBS": 1,
                                "OCA": [
                                    {"N": 1, "O": 1.77},
                                    {"N": 2, "O": 3.29},
                                    {"N": 3, "O": 3.13},
                                ],
                            },
                            {
                                "MT": 2,
                                "MST": 101,
                                "SOV": 2.5,
                                "OCA": [{"N": 1, "O": 2.00}, {"N": 2, "O": 1.46}],
                            },
                            {
                                "MT": 2,
                                "MST": 89,
                                "OCA": [{"N": 1, "O": 1.41}, {"N": 2, "O": 2.11}],
                            },
                            {
                                "MT": 2,
                                "MST": 90,
                                "OCA": [
                                    {"N": 1, "O": 2.67},
                                    {"N": 2, "O": 12.6},
                                    {"N": 3, "O": 32.0},
                                    {"N": 4, "O": 4.98},
                                    {"N": 5, "O": 5.35},
                                    {"N": 6, "O": 7.66},
                                    {"N": 7, "O": 22.1},
                                    {"N": 8, "O": 13.3},
                                    {"N": 9, "O": 5.22},
                                ],
                            },
                        ],
                    }
                ]
            }
        }

        def handler(req: httpx.Request) -> httpx.Response:
            if "sportsbookv2.iddaa.com" in str(req.url):
                return httpx.Response(403, text="Geo Blocked")
            if "bulten.nesine.com" in str(req.url):
                return httpx.Response(200, json=nesine_payload)
            return httpx.Response(404)

        with (
            tempfile.TemporaryDirectory() as tmp,
            httpx.Client(transport=httpx.MockTransport(handler)) as client,
        ):
            adapter = IddaaTrAdapter(client=client, cache_path=Path(tmp) / "cache.json")
            matches, diag = adapter.fetch_league("premier-league")

        self.assertTrue(diag["ok"])
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].odds_source, "Iddaa-TR")
        self.assertEqual(matches[0].odds_1x2, {"1": 1.77, "X": 3.29, "2": 3.13})
        self.assertEqual(matches[0].odds_ht_ft["X/X"], 5.35)

    def test_turkish_team_alias_resolver_across_four_leagues(self) -> None:
        resolver = TeamAliasResolver(
            [
                "İstanbul Başakşehir FK",
                "Fatih Karagümrük",
                "Gaziantep FK",
                "Manchester City",
                "Manchester United",
                "Atlético de Madrid",
                "Real Sociedad",
                "RC Deportivo de La Coruña",
                "Paris Saint-Germain",
                "Paris FC",
                "Olympique de Marseille",
                "Borussia Mönchengladbach",
            ]
        )
        pairs = [
            ("Man. City", "Manchester City"),
            ("Man. United", "Manchester United"),
            ("Atl. Madrid", "Atlético de Madrid"),
            ("R. Sociedad", "Real Sociedad"),
            ("Dep. La Coruna", "RC Deportivo de La Coruña"),
            ("PSG", "Paris Saint-Germain"),
            ("Paris SG", "Paris Saint-Germain"),
            ("Marsilya", "Olympique de Marseille"),
            ("Başakşehir", "İstanbul Başakşehir FK"),
            ("F. Karagümrük", "Fatih Karagümrük"),
            ("G.Antep", "Gaziantep FK"),
            ("M'gladbach", "Borussia Mönchengladbach"),
        ]
        for left, right in pairs:
            self.assertTrue(resolver.same_team(left, right), f"{left!r} != {right!r}")

        self.assertFalse(resolver.same_team("Man. City", "Man. United"))
        self.assertFalse(resolver.same_team("PSG", "Paris FC"))
        self.assertFalse(resolver.same_team("Atl. Madrid", "Real Madrid"))

    def test_the_odds_fallback_and_resolve_iddaa_odds_for_bulletin(self) -> None:
        # 1) The Odds API ham konsensüs ondalık oranları korunmalı
        raw_events = [
            {
                "home_team": "Sunderland",
                "away_team": "Tottenham Hotspur",
                "commence_time": "2026-11-29T15:00:00Z",
                "bookmakers": [
                    {
                        "key": "pinnacle",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Sunderland", "price": 3.80},
                                    {"name": "Draw", "price": 3.60},
                                    {"name": "Tottenham Hotspur", "price": 1.95},
                                ],
                            },
                            {
                                "key": "totals",
                                "outcomes": [
                                    {"name": "Over", "point": 2.5, "price": 1.75},
                                    {"name": "Under", "point": 2.5, "price": 2.10},
                                ],
                            },
                        ],
                    }
                ],
            }
        ]
        parsed_odds = parse_the_odds_events(raw_events)
        self.assertEqual(len(parsed_odds), 1)
        self.assertAlmostEqual(parsed_odds[0].odds_home or 0.0, 3.80, places=2)
        self.assertAlmostEqual(parsed_odds[0].odds_over25 or 0.0, 1.75, places=2)

        teams = [
            Team(id=10, league_id=LeagueId.PREMIER_LEAGUE, name="Sunderland"),
            Team(id=11, league_id=LeagueId.PREMIER_LEAGUE, name="Tottenham Hotspur"),
        ]
        m_map = build_market_odds_map(
            teams,
            odds_data=TheOddsLeagueData(
                league_id=LeagueId.PREMIER_LEAGUE,
                sport_key="soccer_epl",
                matches=parsed_odds,
            ),
        )
        self.assertIn("odds_home", m_map[(10, 11)])

        # 2) Boş / eksik market_data için asla sahte oran uydurulmamalı -> None
        self.assertIsNone(
            build_the_odds_fallback("premier_league", "Arsenal", "Chelsea", None, {})
        )
        self.assertIsNone(
            build_the_odds_fallback(
                "premier_league",
                "Arsenal",
                "Chelsea",
                None,
                {"p_home": 0.0, "p_draw": 0.0, "p_away": 0.0},
            )
        )

        # 3) Bülten çözümlemesi: 1. maç Iddaa-TR, 2. maç TheOddsAPI-Fallback, 3. maç oransız (atlanır)
        bulletin = {
            "season": "2026-2027",
            "leagues": [
                {
                    "id": "premier_league",
                    "season": "2026-2027",
                    "matches": [
                        {
                            "status": "SCHEDULED",
                            "match_date": "2026-11-29T16:30:00Z",
                            "home_team": {"id": 1, "name": "Arsenal"},
                            "away_team": {"id": 2, "name": "Manchester City"},
                            "prediction": {"p_home": 0.48, "p_draw": 0.26, "p_away": 0.26},
                        },
                        {
                            "status": "SCHEDULED",
                            "match_date": "2026-11-29T15:00:00Z",
                            "home_team": {"id": 10, "name": "Sunderland"},
                            "away_team": {"id": 11, "name": "Tottenham Hotspur"},
                            "prediction": {
                                "p_home": 0.25,
                                "p_draw": 0.26,
                                "p_away": 0.49,
                                "market_comparison": {
                                    "p_home": parsed_odds[0].p_home,
                                    "p_draw": parsed_odds[0].p_draw,
                                    "p_away": parsed_odds[0].p_away,
                                    "p_over25": parsed_odds[0].p_over25,
                                    "bookmaker_count": 1,
                                },
                            },
                        },
                        {
                            "status": "SCHEDULED",
                            "match_date": "2026-11-30T20:00:00Z",
                            "home_team": {"id": 12, "name": "Everton"},
                            "away_team": {"id": 13, "name": "Liverpool"},
                            "prediction": {"p_home": 0.22, "p_draw": 0.25, "p_away": 0.53},
                        },
                    ],
                }
            ],
        }

        official_list = [
            IddaaMatchOdds(
                league_id="premier_league",
                home_team="Arsenal",
                away_team="Man. City",
                kickoff_utc="2026-11-29T16:30:00+00:00",
                mbs=2,
                odds_source="Iddaa-TR",
                odds_1x2={"1": 1.85, "X": 3.30, "2": 3.10},
                odds_ou25={"Alt": 1.95, "Üst": 1.55},
                odds_btts={"KG Var": 1.48, "KG Yok": 2.02},
                odds_ht_ft={
                    "1/1": 2.80,
                    "1/X": 12.5,
                    "1/2": 28.0,
                    "X/1": 4.90,
                    "X/X": 5.30,
                    "X/2": 7.40,
                    "2/1": 22.0,
                    "2/X": 13.0,
                    "2/2": 5.10,
                },
            )
        ]

        resolved = resolve_iddaa_odds_for_bulletin(
            bulletin,
            cycle_market_odds=m_map,
            raw_iddaa_matches=official_list,
            allow_network=False,
        )

        k_ars = canonical_match_key(
            "premier_league", "2026-2027", "Arsenal", "Manchester City", "2026-11-29T16:30:00Z"
        )
        k_sun = canonical_match_key(
            "premier_league",
            "2026-2027",
            "Sunderland",
            "Tottenham Hotspur",
            "2026-11-29T15:00:00Z",
        )
        k_eve = canonical_match_key(
            "premier_league", "2026-2027", "Everton", "Liverpool", "2026-11-30T20:00:00Z"
        )

        self.assertIn(k_ars, resolved)
        self.assertEqual(resolved[k_ars]["odds_source"], "Iddaa-TR")
        self.assertEqual(resolved[k_ars]["mbs"], 2)

        self.assertIn(k_sun, resolved)
        self.assertEqual(resolved[k_sun]["odds_source"], "TheOddsAPI-Fallback")
        self.assertEqual(resolved[k_sun]["mbs"], 1)
        self.assertAlmostEqual(resolved[k_sun]["odds_1x2"]["1"], 3.80, places=2)
        self.assertEqual(len(resolved[k_sun]["odds_ht_ft"]), 9)
        self.assertTrue(all(v > 1.0 for v in resolved[k_sun]["odds_ht_ft"].values()))
        self.assertTrue(all(v > 1.0 for v in resolved[k_sun]["odds_btts"].values()))

        # Ne Iddaa-TR ne TheOddsAPI verisi olmayan Everton - Liverpool için uydurma oran üretilmez
        self.assertNotIn(k_eve, resolved)


class EspnAndPipelineHtEnrichmentTests(unittest.TestCase):
    def test_espn_ht_zero_zero_stoppage_goal_and_summary_enrichment(self) -> None:
        sb_payload = {
            "events": [
                # 1) 0-0 biten ve details=[] boş olan maç -> İY skoru kesin (0, 0) olmalı
                {
                    "id": "5001",
                    "date": "2026-11-22T17:00Z",
                    "status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                    "competitions": [
                        {
                            "competitors": [
                                {
                                    "homeAway": "home",
                                    "score": "0",
                                    "team": {"id": "1", "displayName": "Everton"},
                                },
                                {
                                    "homeAway": "away",
                                    "score": "0",
                                    "team": {"id": "2", "displayName": "Fulham"},
                                },
                            ],
                            "details": [],
                        }
                    ],
                },
                # 2) 45'+2' ilk yarı uzatma golü + 46' ikinci yarı golü + kendi kalesine gol
                {
                    "id": "5002",
                    "date": "2026-11-22T19:30Z",
                    "status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                    "competitions": [
                        {
                            "competitors": [
                                {
                                    "homeAway": "home",
                                    "score": "2",
                                    "team": {"id": "10", "displayName": "Coventry City"},
                                },
                                {
                                    "homeAway": "away",
                                    "score": "1",
                                    "team": {"id": "20", "displayName": "Crystal Palace"},
                                },
                            ],
                            "details": [
                                {
                                    "scoringPlay": True,
                                    "clock": {"value": 2700.0, "displayValue": "45'+2'"},
                                    "team": {"id": "10"},
                                },
                                {
                                    "scoringPlay": True,
                                    "clock": {"value": 2736.0, "displayValue": "46'"},
                                    "team": {"id": "20"},
                                },
                                {
                                    "scoringPlay": True,
                                    "ownGoal": True,
                                    "clock": {"value": 5072.0, "displayValue": "85'"},
                                    "team": {"id": "10"},
                                },
                            ],
                        }
                    ],
                },
                # 3) 2-1 bitip details=[] boş gelen maç -> sahte 0-0 yazmamalı, summary'den (1, 1) çekmeli
                {
                    "id": "5003",
                    "date": "2026-11-22T21:00Z",
                    "status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                    "competitions": [
                        {
                            "competitors": [
                                {
                                    "homeAway": "home",
                                    "score": "2",
                                    "team": {"id": "30", "displayName": "Arsenal"},
                                },
                                {
                                    "homeAway": "away",
                                    "score": "1",
                                    "team": {"id": "40", "displayName": "Chelsea"},
                                },
                            ],
                            "details": [],
                        }
                    ],
                },
            ]
        }

        parsed = parse_espn_scoreboard_json(sb_payload)
        self.assertEqual((parsed[0].ht_home_score, parsed[0].ht_away_score), (0, 0))
        self.assertEqual((parsed[1].ht_home_score, parsed[1].ht_away_score), (1, 0))
        self.assertEqual((parsed[2].ht_home_score, parsed[2].ht_away_score), (None, None))

        def summary_handler(req: httpx.Request) -> httpx.Response:
            if "summary" in req.url.path and req.url.params.get("event") == "5003":
                return httpx.Response(
                    200,
                    json={
                        "header": {
                            "competitions": [
                                {
                                    "competitors": [
                                        {
                                            "homeAway": "home",
                                            "linescores": [{"displayValue": "1"}, {"displayValue": "1"}],
                                        },
                                        {
                                            "homeAway": "away",
                                            "linescores": [{"displayValue": "1"}, {"displayValue": "0"}],
                                        },
                                    ]
                                }
                            ]
                        }
                    },
                )
            return httpx.Response(404)

        with httpx.Client(transport=httpx.MockTransport(summary_handler)) as client:
            enriched = ESPNAdapter(client=client).enrich_missing_ht_scores(
                LeagueId.PREMIER_LEAGUE, parsed
            )
        self.assertEqual((enriched[2].ht_home_score, enriched[2].ht_away_score), (1, 1))

    def test_cross_validate_and_pipeline_backfill_ht_onto_transfermarkt_finished_matches(self) -> None:
        # 1) Doğrudan cross_validate_match_scores testi (ESPN İY + 0-0 İY geri doldurma)
        teams = [
            Team(id=1, league_id=LeagueId.SUPER_LIG, name="Galatasaray SK"),
            Team(id=2, league_id=LeagueId.SUPER_LIG, name="Beşiktaş JK"),
            Team(id=3, league_id=LeagueId.SUPER_LIG, name="Fenerbahçe"),
            Team(id=4, league_id=LeagueId.SUPER_LIG, name="Trabzonspor"),
        ]
        matches = [
            Match(
                league_id=LeagueId.SUPER_LIG,
                home_team_id=1,
                away_team_id=2,
                match_date=datetime(2026, 11, 20, 20, 0, tzinfo=UTC),
                round=12,
                status=MatchStatus.FINISHED,
                home_score=3,
                away_score=1,
            ),
            Match(
                league_id=LeagueId.SUPER_LIG,
                home_team_id=3,
                away_team_id=4,
                match_date=datetime(2026, 11, 21, 19, 0, tzinfo=UTC),
                round=12,
                status=MatchStatus.FINISHED,
                home_score=0,
                away_score=0,
            ),
        ]

        espn_records = parse_espn_scoreboard_json(
            {
                "events": [
                    {
                        "id": "901",
                        "date": "2026-11-20T20:00Z",
                        "status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                        "competitions": [
                            {
                                "competitors": [
                                    {
                                        "homeAway": "home",
                                        "score": "3",
                                        "team": {"id": "101", "displayName": "Galatasaray"},
                                    },
                                    {
                                        "homeAway": "away",
                                        "score": "1",
                                        "team": {"id": "102", "displayName": "Beşiktaş"},
                                    },
                                ],
                                "details": [
                                    {"scoringPlay": True, "clock": {"displayValue": "22'"}, "team": {"id": "101"}},
                                    {"scoringPlay": True, "clock": {"displayValue": "45'+1'"}, "team": {"id": "101"}},
                                    {"scoringPlay": True, "clock": {"displayValue": "71'"}, "team": {"id": "102"}},
                                ],
                            }
                        ],
                    }
                ]
            }
        )
        from engine.scrapers.sources import ESPNLeagueData

        espn_league = ESPNLeagueData(league_id=LeagueId.SUPER_LIG, fixtures=espn_records)
        updated, confirmed = cross_validate_match_scores(matches, teams, espn_data=espn_league)
        self.assertEqual(confirmed, 1)
        self.assertEqual((updated[0].ht_home_score, updated[0].ht_away_score), (2, 0))
        self.assertEqual((updated[1].ht_home_score, updated[1].ht_away_score), (0, 0))

        # 2) Tam IngestionPipeline.run_league testi: Transfermarkt bitmiş maçlarına (20 Kas) ESPN
        #    takvim geri bakışıyla İY skoru doldurulmalı ve IddaaTrAdapter iddaa_odds üretmeli
        def tm_handler(req: httpx.Request) -> httpx.Response:
            if "gesamtspielplan" in req.url.path:
                return httpx.Response(200, text=MOCK_FIXTURES_HTML)
            if "sperrenundverletzungen" in req.url.path:
                return httpx.Response(200, text=MOCK_INJURIES_HTML)
            return httpx.Response(404)

        def ext_handler(req: httpx.Request) -> httpx.Response:
            url_s = str(req.url)
            if "sportsbookv2.iddaa.com/sportsbook/events" in url_s:
                return httpx.Response(200, json=MOCK_IDDAA_V2_PAYLOAD)
            if "espn.com" in url_s and "scoreboard" in url_s:
                if req.url.params.get("dates") == "20261120":
                    return httpx.Response(
                        200,
                        json={
                            "events": [
                                {
                                    "id": "910",
                                    "date": "2026-11-20T20:00Z",
                                    "status": {"type": {"name": "STATUS_FINAL", "completed": True}},
                                    "competitions": [
                                        {
                                            "competitors": [
                                                {
                                                    "homeAway": "home",
                                                    "score": "3",
                                                    "team": {"id": "101", "displayName": "Galatasaray"},
                                                },
                                                {
                                                    "homeAway": "away",
                                                    "score": "1",
                                                    "team": {"id": "102", "displayName": "Beşiktaş"},
                                                },
                                            ],
                                            "details": [
                                                {
                                                    "scoringPlay": True,
                                                    "clock": {"displayValue": "14'"},
                                                    "team": {"id": "101"},
                                                },
                                                {
                                                    "scoringPlay": True,
                                                    "clock": {"displayValue": "45'+3'"},
                                                    "team": {"id": "102"},
                                                },
                                            ],
                                        }
                                    ],
                                }
                            ]
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "leagues": [{"calendar": [{"value": "2026-11-20T00:00Z"}]}],
                        "events": [],
                    },
                )
            if "espn.com" in url_s and "standings" in url_s:
                return httpx.Response(200, json=MOCK_ESPN_STANDINGS)
            if "football-data.co.uk" in url_s:
                # CSV henüz güncellenmemiş gibi boş dönülsün -> ESPN İY skoru devreye girmeli
                return httpx.Response(200, text="Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG\n")
            if "sportsgambler.com" in url_s:
                return httpx.Response(200, text=MOCK_SPORTSGAMBLER_HTML)
            return httpx.Response(404)

        with (
            tempfile.TemporaryDirectory() as tmp,
            httpx.Client(base_url="https://mock.tm.local", transport=httpx.MockTransport(tm_handler)) as tm_c,
            httpx.Client(transport=httpx.MockTransport(ext_handler)) as ext_c,
        ):
            base_http = BaseScraper(
                base_url="https://mock.tm.local",
                min_delay=0.0,
                max_delay=0.0,
                client=tm_c,
            )
            pipeline = IngestionPipeline(
                http=base_http,
                fixtures_scraper=FixturesScraper(base_http),
                injuries_scraper=InjuriesScraper(base_http),
                enable_multi_source=True,
                espn_adapter=ESPNAdapter(client=ext_c),
                football_data_adapter=FootballDataAdapter(client=ext_c, allow_mirror_fallback=False),
                understat_adapter=UnderstatAdapter(client=ext_c, allow_opta_bridge=False),
                secondary_adapter=SecondaryCheckAdapter(client=ext_c, allow_live_fallbacks=False),
                iddaa_adapter=IddaaTrAdapter(client=ext_c, cache_path=Path(tmp) / "iddaa.json"),
            )
            res = pipeline.run_league(
                LeagueId.SUPER_LIG,
                reference_date=date(2026, 11, 25),
                persist=False,
            )

        self.assertIn("Iddaa-TR", res.sources_used)
        self.assertEqual(len(res.iddaa_odds), 1)
        iddaa_entry = next(iter(res.iddaa_odds.values()))
        self.assertEqual(iddaa_entry["odds_source"], "Iddaa-TR")

        id_by_name = {t.name: t.id for t in res.teams}
        gs_bjk = next(
            m
            for m in res.matches
            if m.home_team_id == id_by_name["Galatasaray SK"]
            and m.away_team_id == id_by_name["Beşiktaş JK"]
        )
        self.assertEqual((gs_bjk.ht_home_score, gs_bjk.ht_away_score), (1, 1))

    def test_settle_finished_matches_backfills_late_ht_score(self) -> None:
        from engine.evaluator import build_track_record, settle_finished_matches
        from engine.ledger import CURRENT_MODEL_VERSION, canonical_match_key

        m_key = canonical_match_key(
            "super-lig", "2026-2027", "Galatasaray", "Beşiktaş", "2026-11-20T17:00:00Z"
        )
        ledger_rec = {
            "match_key": m_key,
            "league_id": "super-lig",
            "league_name": "Süper Lig",
            "season": "2026-2027",
            "round": 12,
            "home_team": "Galatasaray",
            "away_team": "Beşiktaş",
            "kickoff_utc": "2026-11-20T17:00:00+00:00",
            "frozen_at": "2026-11-19T12:00:00+00:00",
            "model_version": CURRENT_MODEL_VERSION,
            "predicted_score": "2-1",
            "ht_ft_prediction": "X/1",
            "all_ht_ft_json": [
                {"code": "X/1", "label": "Beraberlik / Ev", "prob": 0.25},
                {"code": "1/1", "label": "Ev / Ev", "prob": 0.20},
                {"code": "X/X", "label": "Beraberlik / Beraberlik", "prob": 0.15},
            ],
            "p_home": 0.52,
            "p_draw": 0.26,
            "p_away": 0.22,
            "p_over25": 0.60,
            "p_btts_yes": 0.58,
        }
        with tempfile.TemporaryDirectory() as tmp:
            settled_path = Path(tmp) / "settled_results.jsonl"
            # 1) İlk sonuçlandırmada İY skoru henüz gelmemiş (None)
            fx_no_ht = {
                "league_id": "super-lig",
                "season": "2026-2027",
                "home_team": "Galatasaray",
                "away_team": "Beşiktaş",
                "match_date": "2026-11-20T17:00:00+00:00",
                "status": "FINISHED",
                "home_score": 2,
                "away_score": 1,
                "ht_home_score": None,
                "ht_away_score": None,
            }
            s1 = settle_finished_matches([ledger_rec], [fx_no_ht], settled_path)
            self.assertIsNone(s1[0]["actual_ht_ft"])
            orig_settled_at = s1[0]["settled_at"]

            # 2) Sonraki çalışmada İY skoru (1-1 -> X/1) ulaştığında eksik İY alanları dolmalı
            fx_with_ht = {**fx_no_ht, "ht_home_score": 1, "ht_away_score": 1}
            s2 = settle_finished_matches([ledger_rec], [fx_with_ht], settled_path)
            self.assertEqual(len(s2), 1)
            self.assertEqual(s2[0]["settled_at"], orig_settled_at)
            self.assertEqual(s2[0]["actual_ht_ft"], "X/1")
            self.assertTrue(s2[0]["hit_ht_ft_top1"])
            tr = build_track_record([ledger_rec], s2)
            self.assertEqual(tr["ht_settled_count"], 1)

    def test_iddaa_tr_to_market_comparison_bridge_ev_and_pure_model_invariants(self) -> None:
        from engine.models.schemas import League, Prediction
        from engine.predictors.poisson import DEFAULT_MARKET_BLEND_ALPHA
        from engine.predictors.service import PredictionService
        from engine.runner import run_full_cycle
        from engine.scrapers.pipeline import LeaguePipelineResult, enrich_market_odds_with_iddaa
        from engine.scrapers.sources import build_iddaa_odds_map
        from engine.scrapers.sources.the_odds_api import devig_power, devig_two_way

        self.assertEqual(DEFAULT_MARKET_BLEND_ALPHA, 0.0)
        self.assertIn("market_comparison", Prediction._non_db_fields)

        teams = [
            Team(id=1, league_id=LeagueId.PREMIER_LEAGUE, name="Arsenal"),
            Team(id=2, league_id=LeagueId.PREMIER_LEAGUE, name="Manchester City"),
            Team(id=3, league_id=LeagueId.PREMIER_LEAGUE, name="Liverpool"),
            Team(id=4, league_id=LeagueId.PREMIER_LEAGUE, name="Chelsea"),
            Team(id=5, league_id=LeagueId.PREMIER_LEAGUE, name="Tottenham Hotspur"),
            Team(id=6, league_id=LeagueId.PREMIER_LEAGUE, name="Brighton"),
        ]

        # Maç (3, 4): TheOddsAPI çoklu büro verisi MEVCUT + Iddaa-TR MEVCUT
        # Maç (1, 2): TheOddsAPI EKSİK, yalnızca resmi Iddaa-TR MEVCUT
        # Maç (5, 6): Yalnızca TheOddsAPI MEVCUT -> iddaa_odds içinde TheOddsAPI-Fallback üretilir,
        #             enrich_market_odds_with_iddaa bu fallback kaydını market_odds içine geri beslememeli!
        raw_odds_events = [
            {
                "id": "epl_liv_che",
                "sport_key": "soccer_epl",
                "commence_time": "2026-11-29T16:30:00Z",
                "home_team": "Liverpool",
                "away_team": "Chelsea",
                "bookmakers": [
                    {
                        "key": "pinnacle",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Liverpool", "price": 1.95},
                                    {"name": "Draw", "price": 3.70},
                                    {"name": "Chelsea", "price": 3.90},
                                ],
                            },
                            {
                                "key": "totals",
                                "outcomes": [
                                    {"name": "Over", "point": 2.5, "price": 1.72},
                                    {"name": "Under", "point": 2.5, "price": 2.18},
                                ],
                            },
                        ],
                    },
                    {
                        "key": "betfair_ex_eu",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Liverpool", "price": 2.00},
                                    {"name": "Draw", "price": 3.75},
                                    {"name": "Chelsea", "price": 4.00},
                                ],
                            },
                            {
                                "key": "totals",
                                "outcomes": [
                                    {"name": "Over", "point": 2.5, "price": 1.75},
                                    {"name": "Under", "point": 2.5, "price": 2.20},
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "id": "epl_tot_bha",
                "sport_key": "soccer_epl",
                "commence_time": "2026-11-29T19:00:00Z",
                "home_team": "Tottenham Hotspur",
                "away_team": "Brighton",
                "bookmakers": [
                    {
                        "key": "pinnacle",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Tottenham Hotspur", "price": 2.10},
                                    {"name": "Draw", "price": 3.60},
                                    {"name": "Brighton", "price": 3.40},
                                ],
                            }
                        ],
                    }
                ],
            },
        ]
        parsed_the_odds = parse_the_odds_events(raw_odds_events)
        base_market_odds = build_market_odds_map(
            teams,
            odds_data=TheOddsLeagueData(
                league_id=LeagueId.PREMIER_LEAGUE,
                sport_key="soccer_epl",
                matches=parsed_the_odds,
            ),
        )
        orig_liv_che = dict(base_market_odds[(3, 4)])

        iddaa_matches = [
            IddaaMatchOdds(
                league_id="premier_league",
                home_team="Arsenal",
                away_team="Manchester City",
                kickoff_utc="2026-11-29T16:30:00+00:00",
                mbs=1,
                odds_source="Iddaa-TR",
                odds_1x2={"1": 1.92, "X": 3.30, "2": 3.45},
                odds_ou25={"Üst": 1.68, "Alt": 1.88},
                odds_btts={"KG Var": 1.62, "KG Yok": 1.94},
            ),
            IddaaMatchOdds(
                league_id="premier_league",
                home_team="Liverpool",
                away_team="Chelsea",
                kickoff_utc="2026-11-29T16:30:00+00:00",
                mbs=2,
                odds_source="Iddaa-TR",
                odds_1x2={"1": 1.78, "X": 3.40, "2": 3.60},
                odds_ou25={"Üst": 1.58, "Alt": 1.96},
                odds_btts={"KG Var": 1.55, "KG Yok": 2.02},
            ),
        ]
        iddaa_map = build_iddaa_odds_map(
            teams,
            league_id=LeagueId.PREMIER_LEAGUE,
            iddaa_matches=iddaa_matches,
            market_odds=base_market_odds,
        )
        self.assertEqual(iddaa_map[(5, 6)]["odds_source"], "TheOddsAPI-Fallback")

        enriched_market = enrich_market_odds_with_iddaa(base_market_odds, iddaa_map)

        # 1) TheOddsAPI eksik olan (1, 2) Arsenal - Man City maçı Iddaa-TR Power de-vig ile dolmalı
        ars_mc_mkt = enriched_market[(1, 2)]
        exp_ph, exp_pd, exp_pa = devig_power((1.92, 3.30, 3.45))
        exp_ou = devig_two_way(1.68, 1.88)
        assert exp_ou is not None
        self.assertEqual(ars_mc_mkt["odds_source"], "Iddaa-TR")
        self.assertEqual(ars_mc_mkt["bookmaker_count"], 1)
        self.assertEqual(ars_mc_mkt["mbs"], 1)
        self.assertAlmostEqual(ars_mc_mkt["p_home"], exp_ph, places=5)
        self.assertAlmostEqual(ars_mc_mkt["p_draw"], exp_pd, places=5)
        self.assertAlmostEqual(ars_mc_mkt["p_away"], exp_pa, places=5)
        self.assertAlmostEqual(ars_mc_mkt["p_over25"], exp_ou[0], places=5)
        self.assertEqual(ars_mc_mkt["odds_home"], 1.92)
        self.assertEqual(ars_mc_mkt["odds_btts_yes"], 1.62)

        # 2) Hem TheOddsAPI hem Iddaa-TR olan (3, 4) maçında çoklu büro olasılıkları korunmalı, resmi oranlar eklenmeli
        liv_che_mkt = enriched_market[(3, 4)]
        self.assertEqual(liv_che_mkt["odds_source"], "TheOddsAPI+Iddaa-TR")
        self.assertEqual(liv_che_mkt["bookmakers_count"], 2.0)
        self.assertEqual(liv_che_mkt["p_home"], orig_liv_che["p_home"])
        self.assertEqual(liv_che_mkt["p_draw"], orig_liv_che["p_draw"])
        self.assertEqual(liv_che_mkt["p_away"], orig_liv_che["p_away"])
        self.assertEqual(liv_che_mkt["p_over25"], orig_liv_che["p_over25"])
        self.assertEqual(liv_che_mkt["mbs"], 2)
        self.assertEqual(liv_che_mkt["odds_home"], 1.78)
        self.assertEqual(liv_che_mkt["odds_draw"], 3.40)
        self.assertEqual(liv_che_mkt["odds_away"], 3.60)
        self.assertEqual(liv_che_mkt["odds_btts_no"], 2.02)

        # 3) TheOddsAPI-Fallback olan (5, 6) maçı sadece TheOddsAPI olarak kalmalı (Iddaa-TR olarak işaretlenmemeli)
        self.assertEqual(enriched_market[(5, 6)]["odds_source"], "TheOddsAPI")
        self.assertNotIn("mbs", enriched_market[(5, 6)])

        # 4) PredictionService EV hesabı + %100 saf model (market_blended=False) kontrolü
        matches = [
            Match(
                id=10,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=1,
                away_team_id=3,
                match_date=datetime(2026, 11, 15, 15, 0, tzinfo=UTC),
                round=11,
                status=MatchStatus.FINISHED,
                home_score=2,
                away_score=1,
                ht_home_score=1,
                ht_away_score=0,
            ),
            Match(
                id=11,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=4,
                away_team_id=2,
                match_date=datetime(2026, 11, 15, 17, 30, tzinfo=UTC),
                round=11,
                status=MatchStatus.FINISHED,
                home_score=1,
                away_score=2,
                ht_home_score=0,
                ht_away_score=1,
            ),
            Match(
                id=101,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=1,
                away_team_id=2,
                match_date=datetime(2026, 11, 29, 16, 30, tzinfo=UTC),
                round=12,
                status=MatchStatus.SCHEDULED,
            ),
            Match(
                id=102,
                league_id=LeagueId.PREMIER_LEAGUE,
                home_team_id=3,
                away_team_id=4,
                match_date=datetime(2026, 11, 29, 16, 30, tzinfo=UTC),
                round=12,
                status=MatchStatus.SCHEDULED,
            ),
        ]
        svc = PredictionService()
        pure_no_mkt = svc.run(matches=matches, teams=teams, market_odds=None, persist=False)
        with_mkt = svc.run(matches=matches, teams=teams, market_odds=enriched_market, persist=False)

        by_id_pure = {p.match_id: p for p in pure_no_mkt.predictions}
        by_id_mkt = {p.match_id: p for p in with_mkt.predictions}

        for mid in (101, 102):
            p0 = by_id_pure[mid]
            pm = by_id_mkt[mid]
            self.assertFalse(pm.market_blended)
            self.assertEqual(pm.market_blend_weight, 0.0)
            self.assertEqual(pm.p_home, p0.p_home)
            self.assertEqual(pm.p_draw, p0.p_draw)
            self.assertEqual(pm.p_away, p0.p_away)
            self.assertEqual(pm.p_over25, p0.p_over25)
            self.assertEqual(pm.p_under25, p0.p_under25)
            self.assertEqual(pm.p_btts_yes, p0.p_btts_yes)
            self.assertEqual(pm.p_btts_no, p0.p_btts_no)
            self.assertEqual(
                (pm.predicted_home_score, pm.predicted_away_score),
                (p0.predicted_home_score, p0.predicted_away_score),
            )
            self.assertEqual(pm.ht_ft_prediction, p0.ht_ft_prediction)
            self.assertNotIn("market_comparison", pm.to_db_payload())

        mc_ars = by_id_mkt[101].market_comparison
        assert mc_ars is not None
        p_ars = by_id_mkt[101]
        self.assertEqual(mc_ars.odds_source, "Iddaa-TR")
        self.assertEqual(mc_ars.bookmaker_count, 1)
        self.assertEqual(mc_ars.mbs, 1)
        self.assertEqual(mc_ars.ev_home, round(p_ars.p_home * 1.92 - 1.0, 4))
        self.assertEqual(mc_ars.ev_draw, round(p_ars.p_draw * 3.30 - 1.0, 4))
        self.assertEqual(mc_ars.ev_away, round(p_ars.p_away * 3.45 - 1.0, 4))
        self.assertEqual(mc_ars.ev_over25, round(p_ars.p_over25 * 1.68 - 1.0, 4))
        self.assertEqual(mc_ars.ev_under25, round(p_ars.p_under25 * 1.88 - 1.0, 4))
        self.assertEqual(mc_ars.ev_btts_yes, round(p_ars.p_btts_yes * 1.62 - 1.0, 4))
        self.assertEqual(mc_ars.ev_btts_no, round(p_ars.p_btts_no * 1.94 - 1.0, 4))

        mc_liv = by_id_mkt[102].market_comparison
        assert mc_liv is not None
        self.assertEqual(mc_liv.odds_source, "TheOddsAPI+Iddaa-TR")
        self.assertEqual(mc_liv.bookmaker_count, 2)
        self.assertEqual(mc_liv.mbs, 2)
        self.assertEqual(mc_liv.odds_home, 1.78)

        # 5) runner.run_full_cycle combined_ingestion.iddaa_odds aktarım doğrulaması
        class _FakePipeline:
            def run_league(self, lid: LeagueId, *, persist: bool = True) -> LeaguePipelineResult:
                return LeaguePipelineResult(
                    league=League(
                        id=lid,
                        name="Premier League",
                        country="England",
                        season="2026-2027",
                    ),
                    teams=teams,
                    matches=matches,
                    injuries=[],
                    persisted=False,
                    market_odds=enriched_market,
                    iddaa_odds=iddaa_map,
                    sources_used=["Transfermarkt", "Iddaa-TR"],
                )

            def close(self) -> None:
                pass

        cycle = run_full_cycle(
            LeagueId.PREMIER_LEAGUE,
            persist=False,
            ingestion_pipeline=_FakePipeline(),  # type: ignore[arg-type]
            prediction_service=svc,
        )
        self.assertEqual(cycle.status, "success")
        self.assertEqual(cycle.ingestion.iddaa_odds[(1, 2)]["odds_source"], "Iddaa-TR")
        self.assertEqual(len(cycle.ingestion.iddaa_odds), 3)

    def test_merge_scraped_teams_prevents_phantom_injury_duplicates_under_tm_fallback(self) -> None:
        from engine.scrapers.fixtures import ScrapedTeam
        from engine.scrapers.pipeline import IngestionPipeline

        pipe = IngestionPipeline(enable_multi_source=False)
        try:
            fixture_teams = [
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Arsenal", short_name="Arsenal"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Manchester City", short_name="Manchester City"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Manchester United", short_name="Manchester United"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Tottenham Hotspur", short_name="Tottenham Hotspur"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="AFC Bournemouth", short_name="AFC Bournemouth"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Brighton & Hove Albion", short_name="Brighton & Hove Albion"),
                ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Newcastle United", short_name="Newcastle United"),
            ]
            merged, key_map = pipe._merge_scraped_teams(
                LeagueId.PREMIER_LEAGUE,
                fixture_teams,
                ["Man City", "Man Utd", "Spurs", "Bournemouth", "Brighton", "Newcastle"],
            )
            self.assertEqual(len(merged), 7)
            self.assertEqual(key_map["man city"], "Manchester City")
            self.assertEqual(key_map["man utd"], "Manchester United")
            self.assertEqual(key_map["spurs"], "Tottenham Hotspur")
            self.assertEqual(key_map["bournemouth"], "AFC Bournemouth")
            self.assertEqual(key_map["brighton"], "Brighton & Hove Albion")
            self.assertEqual(key_map["newcastle"], "Newcastle United")

            # Kısmi kadroda aynı şehirdeki farklı kulüp yanlış birleştirilmemeli
            partial_merged, _ = pipe._merge_scraped_teams(
                LeagueId.PREMIER_LEAGUE,
                [ScrapedTeam(league_id=LeagueId.PREMIER_LEAGUE, name="Manchester City", short_name="Manchester City")],
                ["Manchester United"],
            )
            self.assertEqual([t.name for t in partial_merged], ["Manchester City", "Manchester United"])
        finally:
            pipe.close()


if __name__ == "__main__":
    unittest.main()
