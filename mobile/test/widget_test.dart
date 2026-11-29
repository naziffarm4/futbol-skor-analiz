import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'package:futbol_skor_bulteni/config/constants.dart';
import 'package:futbol_skor_bulteni/config/glossary.dart';
import 'package:futbol_skor_bulteni/config/theme.dart';
import 'package:futbol_skor_bulteni/main.dart';
import 'package:futbol_skor_bulteni/models/analysis_model.dart';
import 'package:futbol_skor_bulteni/models/coupon_model.dart';
import 'package:futbol_skor_bulteni/models/injury_model.dart';
import 'package:futbol_skor_bulteni/models/league_model.dart';
import 'package:futbol_skor_bulteni/models/match_model.dart';
import 'package:futbol_skor_bulteni/models/prediction_model.dart';
import 'package:futbol_skor_bulteni/models/track_record_model.dart';
import 'package:futbol_skor_bulteni/screens/coupons_screen.dart';
import 'package:futbol_skor_bulteni/screens/match_detail_screen.dart';
import 'package:futbol_skor_bulteni/screens/track_record_screen.dart';
import 'package:futbol_skor_bulteni/services/bulletin_api_service.dart';
import 'package:futbol_skor_bulteni/widgets/analysis_section.dart';
import 'package:futbol_skor_bulteni/widgets/data_transparency_banner.dart';
import 'package:futbol_skor_bulteni/widgets/injuries_list.dart';
import 'package:futbol_skor_bulteni/widgets/match_card.dart';
import 'package:futbol_skor_bulteni/widgets/rating_comparison_bar.dart';
import 'package:futbol_skor_bulteni/widgets/score_probability_bar.dart';

String _buildCiFallbackBulletinJson() {
  Map<String, dynamic> buildLeague({
    required String id,
    required String name,
    required String country,
    required int matchId,
    required String homeName,
    required String homeShort,
    required String awayName,
    required String awayShort,
    required String injuredPlayer,
  }) {
    return <String, dynamic>{
      'id': id,
      'name': name,
      'country': country,
      'season': '2026-2027',
      'next_round': 14,
      'played_matches_count': 110,
      'matches_count': 1,
      'injuries_count': 1,
      'matches': <Map<String, dynamic>>[
        <String, dynamic>{
          'id': matchId,
          'league_id': id,
          'round': 14,
          'match_date': '2026-11-29T17:00:00Z',
          'status': 'SCHEDULED',
          'home_team': <String, dynamic>{
            'id': matchId * 10 + 1,
            'name': homeName,
            'short_name': homeShort,
          },
          'away_team': <String, dynamic>{
            'id': matchId * 10 + 2,
            'name': awayName,
            'short_name': awayShort,
          },
          'prediction': <String, dynamic>{
            'id': matchId,
            'match_id': matchId,
            'predicted_ht_home_score': 1,
            'predicted_ht_away_score': 0,
            'predicted_home_score': 2,
            'predicted_away_score': 1,
            'ht_ft_prediction': '1/1',
            'confidence_rate': 62.0,
            'top_scores_json': <Map<String, dynamic>>[
              <String, dynamic>{'score': '2-1', 'prob': 0.145},
              <String, dynamic>{'score': '1-0', 'prob': 0.118},
              <String, dynamic>{'score': '1-1', 'prob': 0.105},
            ],
          },
          'team_analysis': <String, dynamic>{
            'id': matchId,
            'match_id': matchId,
            'match_overview_text': 'İç saha hücum temposu ev sahibini öne çıkarıyor.',
            'ht_ft_reasoning_text': 'İlk yarı ön alan baskısı 1/1 senaryosunu destekliyor.',
            'home_analysis_text': 'Ev sahibi kenar organizasyonlarında etkili.',
            'away_analysis_text': 'Deplasman ekibi geçiş hücumlarıyla şans arıyor.',
            'home_offense_rating': 72.5,
            'home_defense_rating': 68.0,
            'away_offense_rating': 64.0,
            'away_defense_rating': 61.5,
          },
          'home_injuries': <Map<String, dynamic>>[
            <String, dynamic>{
              'id': matchId * 100 + 1,
              'team_id': matchId * 10 + 1,
              'player_name': injuredPlayer,
              'position': 'FW',
              'reason': 'Kas sakatlığı',
              'return_date': '2026-12-15',
              'impact_level': 'HIGH',
            },
          ],
          'away_injuries': const <dynamic>[],
        },
      ],
    };
  }

  return jsonEncode(<String, dynamic>{
    'data_source': 'Transfermarkt',
    'generated_at': '2026-11-27T18:00:00Z',
    'season': '2026-2027',
    'total_matches': 4,
    'total_injuries': 4,
    'total_played_matches': 440,
    'leagues': <Map<String, dynamic>>[
      buildLeague(
        id: 'super_lig',
        name: 'Süper Lig',
        country: 'Turkey',
        matchId: 1,
        homeName: 'Galatasaray',
        homeShort: 'GS',
        awayName: 'Fenerbahçe',
        awayShort: 'FB',
        injuredPlayer: 'Mauro Icardi',
      ),
      buildLeague(
        id: 'premier_league',
        name: 'Premier League',
        country: 'England',
        matchId: 2,
        homeName: 'Arsenal',
        homeShort: 'ARS',
        awayName: 'Liverpool',
        awayShort: 'LIV',
        injuredPlayer: 'Bukayo Saka',
      ),
      buildLeague(
        id: 'la_liga',
        name: 'La Liga',
        country: 'Spain',
        matchId: 3,
        homeName: 'Real Madrid',
        homeShort: 'RMA',
        awayName: 'Barcelona',
        awayShort: 'BAR',
        injuredPlayer: 'Dani Carvajal',
      ),
      buildLeague(
        id: 'ligue_1',
        name: 'Ligue 1',
        country: 'France',
        matchId: 4,
        homeName: 'Paris Saint-Germain',
        homeShort: 'PSG',
        awayName: 'Marsilya',
        awayShort: 'OM',
        injuredPlayer: 'Gonçalo Ramos',
      ),
    ],
  });
}

String _loadRealBulletinJson() {
  for (final path in <String>[
    '../engine/data/bulletin_cache.json',
    'E:/apk/futbol/engine/data/bulletin_cache.json',
  ]) {
    final file = File(path);
    if (file.existsSync()) {
      return file.readAsStringSync(encoding: utf8);
    }
  }
  return _buildCiFallbackBulletinJson();
}

BulletinApiService _createSuccessService(List<int> bodyBytes) {
  final client = MockClient((_) async {
    return http.Response.bytes(
      bodyBytes,
      200,
      headers: const {'content-type': 'application/json; charset=utf-8'},
    );
  });
  return BulletinApiService(client: client);
}

void main() {
  late String realBulletinRaw;
  late List<int> realBulletinBytes;
  late Map<String, dynamic> realBulletinMap;

  setUpAll(() async {
    GoogleFonts.config.allowRuntimeFetching = false;
    await initializeDateFormatting('tr_TR', null);
    realBulletinRaw = _loadRealBulletinJson();
    realBulletinBytes = utf8.encode(realBulletinRaw);
    realBulletinMap = Map<String, dynamic>.from(
      jsonDecode(realBulletinRaw) as Map,
    );
  });

  group('Canlı Bülten Modelleri ve HTTP Servis Testleri', () {
    test(
      'Test 1: PredictionModel, TeamAnalysisModel, InjuryModel, MatchModel.fromJson ve resolveBulletinUri',
      () {
        final leagues = realBulletinMap['leagues'] as List<dynamic>;
        final firstLeague = Map<String, dynamic>.from(leagues.first as Map);
        final firstMatchRaw = Map<String, dynamic>.from(
          (firstLeague['matches'] as List<dynamic>).first as Map,
        );

        final prediction = PredictionModel.fromJson(
          Map<String, dynamic>.from(firstMatchRaw['prediction'] as Map),
        );
        expect(prediction.formattedScore, contains(' - '));
        expect(prediction.htScoreDisplay, startsWith('İY '));
        expect(prediction.ftScoreDisplay, startsWith('MS '));
        expect(prediction.htFtPrediction, contains('/'));
        expect(prediction.confidencePercentage, inInclusiveRange(1, 100));
        expect(
          prediction.confidenceLabel,
          'Model Netliği: %${prediction.confidencePercentage}',
        );
        expect(prediction.confidenceLabel.contains('Güven'), isFalse);
        expect(prediction.topScores.length, 3);

        final analysis = TeamAnalysisModel.fromJson(
          Map<String, dynamic>.from(firstMatchRaw['team_analysis'] as Map),
        );
        expect(analysis.matchOverviewText, isNotEmpty);
        expect(analysis.homeOffenseRating, greaterThan(0));
        expect(analysis.awayDefenseRating, greaterThan(0));

        final homeInjuriesRaw = firstMatchRaw['home_injuries'] as List<dynamic>;
        if (homeInjuriesRaw.isNotEmpty) {
          final injury = InjuryModel.fromJson(
            Map<String, dynamic>.from(homeInjuriesRaw.first as Map),
          );
          expect(injury.playerName, isNotEmpty);
          expect(PlayerPosition.values, contains(injury.position));
          expect(ImpactLevel.values, contains(injury.impactLevel));
          expect(injury.formattedReturnDate, isNotEmpty);
        }

        final match = MatchModel.fromJson(firstMatchRaw);
        expect(match.id, greaterThan(0));
        expect(match.leagueId, (firstLeague['id'] ?? 'super_lig').toString());
        expect(
          match.homeTeam.name,
          (firstMatchRaw['home_team'] as Map)['name'],
        );
        expect(
          match.awayTeam.name,
          (firstMatchRaw['away_team'] as Map)['name'],
        );
        expect(
          match.totalMissingPlayers,
          match.homeInjuries.length + match.awayInjuries.length,
        );

        expect(
          AppConstants.apiUrl,
          'https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json',
        );
        expect(
          AppConstants.apiBaseUrl,
          'https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json',
        );

        final service = BulletinApiService();
        expect(service.allowsUsbFallback, isFalse);
        expect(
          service.resolveBulletinUri(null, 1700000000000).toString(),
          'https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json?_ts=1700000000000',
        );
        expect(
          service.resolveBulletinUri('https://example.hf.space').toString(),
          'https://example.hf.space/api/v1/bulletin',
        );
        expect(
          service.resolveBulletinUri('https://example.hf.space/').toString(),
          'https://example.hf.space/api/v1/bulletin',
        );
        expect(
          service
              .resolveBulletinUri('http://127.0.0.1:7860/api/v1/bulletin')
              .toString(),
          'http://127.0.0.1:7860/api/v1/bulletin',
        );
      },
    );

    test(
      'Test 2: Gerçek bulletin_cache.json ile fetchBulletin 4 lig, maçları ve sakatlıkları ayrıştırır',
      () async {
        final service = _createSuccessService(realBulletinBytes);
        final bulletin = await service.fetchBulletin();

        expect(bulletin.totalMatches, greaterThan(0));
        expect(bulletin.totalInjuries, greaterThan(0));

        const expectedLeagueIds = <String>[
          'super_lig',
          'premier_league',
          'la_liga',
          'ligue_1',
        ];
        var parsedMatchesCount = 0;
        var parsedInjuriesCount = 0;

        for (final leagueId in expectedLeagueIds) {
          final matches = bulletin.matchesByLeague[leagueId];
          expect(matches, isNotNull);
          expect(matches, isNotEmpty);
          parsedMatchesCount += matches!.length;
          for (final m in matches) {
            parsedInjuriesCount += m.totalMissingPlayers;
          }
        }

        final rawMap = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        expect(parsedMatchesCount, rawMap['total_matches']);
        expect(bulletin.totalInjuries, rawMap['total_injuries']);
        expect(parsedInjuriesCount, greaterThan(0));
      },
    );

    test(
      'Test 8: GÖREV-09 statik .json ve klasik FastAPI URL çözümleme ile CDN önbellek kırma (_ts)',
      () {
        final service = BulletinApiService(
          apiUrl: 'https://user.github.io/futbol/bulletin.json',
        );
        expect(service.allowsUsbFallback, isFalse);

        final explicitTsUri = service.resolveBulletinUri(
          'https://user.github.io/futbol/bulletin.json',
          1700000000000,
        );
        expect(explicitTsUri.path, '/futbol/bulletin.json');
        expect(explicitTsUri.queryParameters['_ts'], '1700000000000');
        expect(
          explicitTsUri.toString(),
          'https://user.github.io/futbol/bulletin.json?_ts=1700000000000',
        );

        final mergedQueryUri = service.resolveBulletinUri(
          'https://user.github.io/futbol/bulletin.json/?env=prod',
          1700000000000,
        );
        expect(mergedQueryUri.path, '/futbol/bulletin.json');
        expect(mergedQueryUri.queryParameters['env'], 'prod');
        expect(mergedQueryUri.queryParameters['_ts'], '1700000000000');

        final autoTsUri = service.resolveBulletinUri(
          'https://user.github.io/futbol/bulletin.json',
        );
        expect(autoTsUri.path, '/futbol/bulletin.json');
        final parsedAutoTs =
            int.tryParse(autoTsUri.queryParameters['_ts'] ?? '');
        expect(parsedAutoTs, isNotNull);
        expect(parsedAutoTs, greaterThan(0));

        expect(
          service.resolveBulletinUri('https://example.hf.space').toString(),
          'https://example.hf.space/api/v1/bulletin',
        );
      },
    );

    test(
      'Test 9: GÖREV-09 GitHub Pages statik .json fetchBulletin başlıkları, ayrıştırma ve USB yedek devre dışılığı',
      () async {
        const cloudJsonUrl = 'https://user.github.io/futbol/bulletin.json';
        final capturedRequests = <http.Request>[];

        final okClient = MockClient((request) async {
          capturedRequests.add(request);
          return http.Response.bytes(
            realBulletinBytes,
            200,
            headers: const {'content-type': 'application/json; charset=utf-8'},
          );
        });

        final okService = BulletinApiService(
          client: okClient,
          apiUrl: cloudJsonUrl,
        );
        expect(okService.allowsUsbFallback, isFalse);

        final bulletin = await okService.fetchBulletin();
        expect(capturedRequests, hasLength(1));
        final req = capturedRequests.single;
        expect(req.url.scheme, 'https');
        expect(req.url.host, 'user.github.io');
        expect(req.url.path, '/futbol/bulletin.json');
        expect(
          int.tryParse(req.url.queryParameters['_ts'] ?? ''),
          greaterThan(0),
        );
        expect(req.headers['Cache-Control'], 'no-cache');
        expect(req.headers['Accept'], 'application/json');
        expect(bulletin.totalMatches, realBulletinMap['total_matches']);
        expect(bulletin.matchesByLeague['super_lig'], isNotEmpty);
        expect(bulletin.matchesByLeague['ligue_1'], isNotEmpty);

        final failedUris = <Uri>[];
        final failingClient = MockClient((request) async {
          failedUris.add(request.url);
          throw const SocketException('GitHub Pages CDN erişim hatası');
        });
        final failingService = BulletinApiService(
          client: failingClient,
          apiUrl: cloudJsonUrl,
        );
        expect(failingService.allowsUsbFallback, isFalse);

        await expectLater(
          failingService.fetchBulletin(),
          throwsA(isA<BulletinApiException>()),
        );
        expect(failedUris, hasLength(1));
        expect(failedUris.single.host, 'user.github.io');
        expect(failedUris.any((u) => u.host == '127.0.0.1'), isFalse);
      },
    );

    test(
      'Test 10: GÖREV-11 Dinamik sezon hesaplama (Haziran -> önceki sezon, Temmuz -> yeni sezon)',
      () {
        expect(
          AppConstants.computeCurrentSeason(DateTime(2026, 6, 30)),
          '2025-2026',
        );
        expect(
          AppConstants.computeCurrentSeason(DateTime(2025, 1, 15)),
          '2024-2025',
        );
        expect(
          AppConstants.computeCurrentSeason(DateTime(2026, 7, 1)),
          '2026-2027',
        );
        expect(
          AppConstants.computeCurrentSeason(DateTime(2027, 11, 20)),
          '2027-2028',
        );
        expect(AppConstants.defaultSeason, AppConstants.computeCurrentSeason());

        final leagueWithoutSeason = LeagueModel.fromJson(const {
          'id': 'super_lig',
          'name': 'Süper Lig',
          'country': 'Türkiye',
        });
        expect(leagueWithoutSeason.season, AppConstants.defaultSeason);
      },
    );

    test(
      'Test 11: GÖREV-11 5 kaynak füzyonu, İY/MS olasılıkları ve çoklu kaynaklı sakatlık ayrıştırma',
      () {
        final season = AppConstants.defaultSeason;
        const fiveSources = <String>[
          'ESPN',
          'Football-Data',
          'Understat',
          'Transfermarkt',
          'SportsGambler',
        ];

        final v2Payload = <String, dynamic>{
          'data_source':
              '5 Kaynak Füzyonu (ESPN, Football-Data, Understat, Transfermarkt, SportsGambler)',
          'sources_used': fiveSources,
          'sources_count': 5,
          'sources_total': 5,
          'source_diagnostics': <String, dynamic>{
            'ESPN': <String, dynamic>{'status': 'ok'},
            'Transfermarkt': <String, dynamic>{'status': 'ok'},
          },
          'generated_at': '2026-11-27T18:00:00Z',
          'season': season,
          'total_matches': 1,
          'total_injuries': 55,
          'total_played_matches': 450,
          'leagues': <Map<String, dynamic>>[
            <String, dynamic>{
              'id': 'super_lig',
              'name': 'Süper Lig',
              'country': 'Turkey',
              'season': season,
              'played_matches_count': 117,
              'injuries_count': 55,
              'sources_used': fiveSources,
              'sources_count': 5,
              'sources_total': 5,
              'matches': <Map<String, dynamic>>[
                <String, dynamic>{
                  'id': 101,
                  'league_id': 'super_lig',
                  'round': 14,
                  'match_date': '2026-11-29T16:00:00Z',
                  'home_team': <String, dynamic>{
                    'id': 1,
                    'name': 'Galatasaray',
                    'short_name': 'GS',
                  },
                  'away_team': <String, dynamic>{
                    'id': 2,
                    'name': 'Eyüpspor',
                    'short_name': 'EYP',
                  },
                  'prediction': <String, dynamic>{
                    'id': 1,
                    'match_id': 101,
                    'predicted_ht_home_score': 1,
                    'predicted_ht_away_score': 0,
                    'predicted_home_score': 2,
                    'predicted_away_score': 1,
                    'ht_ft_prediction': '1/1',
                    'confidence_rate': 64.5,
                    'top_scores_json': <Map<String, dynamic>>[
                      <String, dynamic>{'score': '2-1', 'prob': 0.145},
                      <String, dynamic>{'score': '1-0', 'prob': 0.118},
                      <String, dynamic>{'score': '2-0', 'prob': 0.102},
                    ],
                    'top_ht_ft_json': <Map<String, dynamic>>[
                      <String, dynamic>{
                        'code': '1/1',
                        'label': 'Ev / Ev',
                        'prob': 0.342,
                      },
                      <String, dynamic>{
                        'code': 'X/1',
                        'label': 'Beraberlik / Ev',
                        'prob': 0.198,
                      },
                      <String, dynamic>{
                        'code': 'X/X',
                        'label': 'Beraberlik / Beraberlik',
                        'prob': 0.141,
                      },
                    ],
                  },
                  'team_analysis': <String, dynamic>{
                    'id': 1,
                    'match_id': 101,
                    'match_overview_text': 'Ev sahibi üstün.',
                    'ht_ft_reasoning_text':
                        'İlk yarı önde başlangıç ve ikinci yarı skor koruma senaryosu öne çıkıyor.',
                    'home_analysis_text': 'Ev sahibi iç saha baskısı yüksek.',
                    'away_analysis_text': 'Deplasman geçiş arıyor.',
                    'home_offense_rating': 74.2,
                    'home_defense_rating': 68.5,
                    'away_offense_rating': 61.0,
                    'away_defense_rating': 58.3,
                  },
                  'home_injuries': <Map<String, dynamic>>[
                    <String, dynamic>{
                      'id': 10,
                      'team_id': 1,
                      'player_name': 'Mauro Icardi',
                      'position': 'FW',
                      'reason': 'Çapraz bağ yırtığı',
                      'return_date': '2027-03-01',
                      'impact_level': 'HIGH',
                      'verified_by_multiple_sources': true,
                      'sources': <String>['Transfermarkt', 'SportsGambler'],
                    },
                  ],
                  'away_injuries': const <dynamic>[],
                },
              ],
            },
          ],
        };

        final bulletin = BulletinData.fromJson(v2Payload);
        expect(bulletin.sourcesUsed, fiveSources);
        expect(bulletin.sourcesCount, 5);
        expect(bulletin.sourcesTotal, 5);
        expect(bulletin.sourceDiagnostics, contains('ESPN'));

        final league = bulletin.leaguesById['super_lig']!;
        expect(league.sourcesUsed, fiveSources);
        expect(league.sourcesCount, 5);
        expect(league.sourcesTotal, 5);
        expect(bulletin.effectiveInjuriesCount('super_lig'), 55);

        final match = bulletin.matchesByLeague['super_lig']!.single;
        expect(match.prediction.predictedHtHomeScore, 1);
        expect(match.prediction.predictedHtAwayScore, 0);
        expect(match.prediction.htFtPrediction, '1/1');
        expect(match.prediction.htScoreDisplay, 'İY 1 - 0');
        expect(match.prediction.ftScoreDisplay, 'MS 2 - 1');
        expect(match.prediction.compactHtFtBadge, 'İY 1-0 • İY/MS: 1/1');
        expect(match.prediction.topHtFt, hasLength(3));
        expect(match.prediction.topHtFt.first.code, '1/1');
        expect(match.prediction.topHtFt.first.label, 'Ev / Ev');
        expect(match.prediction.topHtFt.first.percentText, '%34.2');
        expect(
          match.analysis.htFtReasoningText,
          contains('İlk yarı önde başlangıç'),
        );
        expect(match.homeInjuries.single.verifiedByMultipleSources, isTrue);
        expect(
          match.homeInjuries.single.sources,
          equals(<String>['Transfermarkt', 'SportsGambler']),
        );

        // ht_ft_prediction eksik olduğunda İY ve MS skorlarından otomatik türetme kontrolü
        final fallbackPred = PredictionModel.fromJson(const {
          'predicted_ht_home_score': 0,
          'predicted_ht_away_score': 0,
          'predicted_home_score': 2,
          'predicted_away_score': 1,
        });
        expect(fallbackPred.htFtPrediction, 'X/1');
      },
    );
  });

  group('Canlı Bülten UI, Hata Yönetimi ve Duyarlılık Testleri', () {
    testWidgets(
      'Test 3: HTTP 500 veya ağ hatasında sahte veri göstermez, yeniden denemede canlı veriyi yükler',
      (WidgetTester tester) async {
        var attempt = 0;
        final client = MockClient((_) async {
          attempt++;
          if (attempt == 1) {
            return http.Response('Internal Server Error', 500);
          }
          if (attempt == 2) {
            throw const SocketException('Bağlantı reddedildi');
          }
          return http.Response.bytes(
            realBulletinBytes,
            200,
            headers: const {'content-type': 'application/json; charset=utf-8'},
          );
        });

        final service = BulletinApiService(client: client);

        final firstLeague =
            (realBulletinMap['leagues'] as List<dynamic>).first as Map;
        final firstMatch =
            (firstLeague['matches'] as List<dynamic>).first as Map;
        final expectedHomeName =
            (firstMatch['home_team'] as Map)['name'].toString();
        final expectedAwayName =
            (firstMatch['away_team'] as Map)['name'].toString();

        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();

        expect(
          find.text('Sunucuya bağlanılamadı, tekrar dene'),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('retry_bulletin_button')),
          findsOneWidget,
        );
        expect(find.byType(MatchCard), findsNothing);
        expect(find.text('Canlı'), findsNothing);

        await tester.tap(find.byKey(const ValueKey('retry_bulletin_button')));
        await tester.pumpAndSettle();
        expect(
          find.text('Sunucuya bağlanılamadı, tekrar dene'),
          findsOneWidget,
        );
        expect(find.byType(MatchCard), findsNothing);

        await tester.tap(find.byKey(const ValueKey('retry_bulletin_button')));
        await tester.pumpAndSettle();
        expect(
          find.text('Sunucuya bağlanılamadı, tekrar dene'),
          findsNothing,
        );
        expect(find.text('Canlı'), findsOneWidget);
        expect(find.byType(MatchCard), findsWidgets);
        expect(find.text(expectedHomeName), findsWidgets);
        expect(find.text(expectedAwayName), findsWidgets);
      },
    );

    testWidgets(
      'Test 4: 4 lig sekmesi geçişleri ve MatchDetailScreen tüm analiz/sakatlık bileşenleriyle açılır',
      (WidgetTester tester) async {
        final service = _createSuccessService(realBulletinBytes);
        final bulletin = await service.fetchBulletin();

        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();

        expect(find.text(AppConstants.appTitle), findsOneWidget);
        expect(find.text('Canlı'), findsOneWidget);

        for (final league in AppConstants.supportedLeagues) {
          final tabFinder = find.byKey(ValueKey('league_tab_${league.id}'));
          await tester.ensureVisible(tabFinder);
          await tester.tap(tabFinder);
          await tester.pumpAndSettle();

          final firstMatch = bulletin.matchesByLeague[league.id]!.first;
          expect(find.byType(MatchCard), findsWidgets);
          expect(find.text(firstMatch.homeTeam.name), findsWidgets);
          expect(find.text(firstMatch.awayTeam.name), findsWidgets);
        }

        final superLigTab = find.byKey(
          const ValueKey('league_tab_super_lig'),
        );
        await tester.ensureVisible(superLigTab);
        await tester.tap(superLigTab);
        await tester.pumpAndSettle();

        final firstSuperLigMatch = bulletin.matchesByLeague['super_lig']!.first;
        await tester.tap(
          find.byKey(ValueKey('match_card_${firstSuperLigMatch.id}')),
        );
        await tester.pumpAndSettle();

        expect(find.byType(MatchDetailScreen), findsOneWidget);
        expect(find.text('ANA SKOR TAHMİNİ'), findsOneWidget);
        expect(find.byType(ScoreProbabilityBar), findsOneWidget);
        expect(find.byType(AnalysisSection), findsOneWidget);

        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -500));
        await tester.pumpAndSettle();
        expect(find.byType(RatingComparisonBar), findsOneWidget);

        await tester.drag(detailScroll, const Offset(0, -600));
        await tester.pumpAndSettle();
        expect(find.byType(InjuriesList), findsOneWidget);
        if (firstSuperLigMatch.homeInjuries.isNotEmpty) {
          expect(
            find.text(firstSuperLigMatch.homeInjuries.first.playerName),
            findsOneWidget,
          );
        }
      },
    );

    testWidgets(
      'Test 5: Dar telefon ekranında (360x800) ana ekran ve detay ekranı taşma olmadan render edilir',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final service = _createSuccessService(realBulletinBytes);
        final bulletin = await service.fetchBulletin();
        final firstMatch = bulletin.matchesByLeague['super_lig']!.first;

        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(MatchCard), findsWidgets);
        expect(find.textContaining('Model Netliği: %'), findsWidgets);
        expect(
          find.text(
            'İstatistiksel analiz amaçlıdır; kesin sonuç garantisi veya bahis tavsiyesi değildir.',
          ),
          findsOneWidget,
        );

        await tester.tap(find.byKey(ValueKey('match_card_${firstMatch.id}')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(MatchDetailScreen), findsOneWidget);
        expect(find.byType(ScoreProbabilityBar), findsOneWidget);
        expect(find.textContaining('Model Netliği: %'), findsWidgets);
        expect(
          find.text(
            'İstatistiksel analiz amaçlıdır; kesin sonuç garantisi veya bahis tavsiyesi değildir.',
          ),
          findsOneWidget,
        );

        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -700));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(InjuriesList), findsOneWidget);
      },
    );

    test(
      'Test 6: GÖREV-08 BulletinData yeni JSON alanları, eski JSON varsayılanları ve paragraf ayrıştırma',
      () {
        final season = AppConstants.defaultSeason;
        final legacyPayload = <String, dynamic>{
          'generated_at': '2026-11-26T18:15:00Z',
          'season': season,
          'leagues': <Map<String, dynamic>>[
            <String, dynamic>{
              'id': 'super_lig',
              'matches': <dynamic>[],
            },
          ],
        };
        final legacyData = BulletinData.fromJson(legacyPayload);
        expect(legacyData.dataSource, 'Transfermarkt');
        expect(legacyData.sourcesUsed, equals(<String>['Transfermarkt']));
        expect(legacyData.sourcesCount, 1);
        expect(legacyData.sourcesTotal, 5);
        expect(legacyData.totalPlayedMatches, 0);
        expect(legacyData.playedMatchesByLeague['super_lig'], 0);
        expect(legacyData.effectivePlayedMatches('super_lig'), 0);

        final contractPayload = <String, dynamic>{
          'data_source': 'Transfermarkt',
          'generated_at': '2026-11-26T18:15:00Z',
          'season': season,
          'leagues': <Map<String, dynamic>>[
            <String, dynamic>{
              'id': 'super_lig',
              'played_matches_count': 108,
              'matches': <dynamic>[],
            },
            <String, dynamic>{
              'id': 'premier_league',
              'played_matches_count': 120,
              'matches': <dynamic>[],
            },
          ],
        };
        final contractData = BulletinData.fromJson(contractPayload);
        expect(contractData.dataSource, 'Transfermarkt');
        expect(contractData.playedMatchesByLeague['super_lig'], 108);
        expect(contractData.playedMatchesByLeague['premier_league'], 120);
        expect(contractData.totalPlayedMatches, 228);
        expect(contractData.effectivePlayedMatches('super_lig'), 108);
        expect(contractData.effectivePlayedMatches('la_liga'), 228);

        final localSample = DateTime(2026, 11, 26, 21, 15);
        expect(
          AppConstants.formatShortTimestampTr(localSample),
          '26 Kas 21:15',
        );

        final paragraphs = AnalysisSection.splitParagraphs(
          'İlk paragraf taktik özeti.\n\nİkinci paragraf kadro ve form detayı.',
        );
        expect(paragraphs, hasLength(2));
        expect(
          AnalysisSection.splitParagraphs('Tek paragraf metni.'),
          hasLength(1),
        );
      },
    );

    testWidgets(
      'Test 7: 360x800 dar ekranda 5/5 Kaynak Doğruladı, İY/MS rozeti, En Olası 3 İY/MS, Neden Bu İY/MS ve Onaylı rozeti sıfır taşma ile görünür',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final season = AppConstants.defaultSeason;
        const fiveSources = <String>[
          'ESPN',
          'Football-Data',
          'Understat',
          'Transfermarkt',
          'SportsGambler',
        ];

        final enrichedMap = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        enrichedMap['data_source'] =
            '5 Kaynak Füzyonu (ESPN, Football-Data, Understat, Transfermarkt, SportsGambler)';
        enrichedMap['sources_used'] = fiveSources;
        enrichedMap['sources_count'] = 5;
        enrichedMap['sources_total'] = 5;
        enrichedMap['generated_at'] = '2026-11-27T18:15:00Z';
        enrichedMap['season'] = season;
        enrichedMap['total_played_matches'] = 450;

        final leagues = enrichedMap['leagues'] as List<dynamic>;
        for (var i = 0; i < leagues.length; i++) {
          final league = leagues[i] as Map<String, dynamic>;
          league['season'] = season;
          league['played_matches_count'] = i == 0 ? 117 : 114;
          league['injuries_count'] = i == 0 ? 55 : 42;
          league['sources_used'] = fiveSources;
          league['sources_count'] = 5;
          league['sources_total'] = 5;
        }

        final firstLeagueMatches =
            (leagues.first as Map<String, dynamic>)['matches'] as List<dynamic>;
        final firstMatchMap = firstLeagueMatches.first as Map<String, dynamic>;
        final firstMatchId = (firstMatchMap['id'] as num).toInt();

        final predictionMap =
            firstMatchMap['prediction'] as Map<String, dynamic>;
        predictionMap['predicted_ht_home_score'] = 1;
        predictionMap['predicted_ht_away_score'] = 0;
        predictionMap['predicted_home_score'] = 2;
        predictionMap['predicted_away_score'] = 1;
        predictionMap['ht_ft_prediction'] = '1/1';
        predictionMap['confidence_rate'] = 64.5;
        predictionMap['top_ht_ft_json'] = <Map<String, dynamic>>[
          <String, dynamic>{'code': '1/1', 'label': 'Ev / Ev', 'prob': 0.342},
          <String, dynamic>{
            'code': 'X/1',
            'label': 'Beraberlik / Ev',
            'prob': 0.198,
          },
          <String, dynamic>{
            'code': 'X/X',
            'label': 'Beraberlik / Beraberlik',
            'prob': 0.141,
          },
        ];

        final teamAnalysis =
            firstMatchMap['team_analysis'] as Map<String, dynamic>;
        teamAnalysis['match_overview_text'] =
            'Poisson dağılımı ve saha içi güç dengesi ev sahibini bir adım öne çıkarıyor.\n\nSon haftalardaki gol beklentisi ve geçiş hücumu verimliliği bu skoru destekliyor.';
        teamAnalysis['ht_ft_reasoning_text'] =
            'Ev sahibi ilk 45 dakikada yüksek ön alan baskısıyla erken gol bulma eğiliminde.\n\nİkinci yarıda ise topa sahip olma üstünlüğüyle 1/1 senaryosunu koruma olasılığı yüksek.';
        teamAnalysis['home_analysis_text'] =
            'Ev sahibi iç sahada yüksek baskı ve kenar ortalarıyla pozisyon üretiyor.\n\nSavunma hattındaki yerleşim disiplini rakibe az net şans tanıyor.';
        teamAnalysis['away_analysis_text'] =
            'Deplasman ekibi hızlı hücumlarla skora tutunmayı hedefliyor.\n\nEksik oyuncular orta saha direncini kısmen sınırlayabilir.';

        firstMatchMap['home_injuries'] = <Map<String, dynamic>>[
          <String, dynamic>{
            'id': 10,
            'team_id': 1,
            'player_name': 'Mauro Emanuel Icardi Rivero',
            'position': 'FW',
            'reason': 'Çapraz bağ yırtığı',
            'return_date': '2027-03-01',
            'impact_level': 'HIGH',
            'verified_by_multiple_sources': true,
            'sources': <String>['Transfermarkt', 'SportsGambler'],
          },
        ];

        final enrichedBytes = utf8.encode(jsonEncode(enrichedMap));
        final service = _createSuccessService(enrichedBytes);

        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // HomeScreen 5/5 Kaynak Doğruladı + aktif kaynaklar + kompakt İY/MS rozeti
        expect(find.byType(DataTransparencyBanner), findsOneWidget);
        expect(find.text('5/5 Kaynak Doğruladı'), findsOneWidget);
        expect(
          find.textContaining(
            'ESPN, Football-Data, Understat, Transfermarkt, SportsGambler',
          ),
          findsOneWidget,
        );
        expect(find.text('Sezon: $season'), findsOneWidget);
        expect(find.text('117 gerçek maç analizi'), findsOneWidget);
        expect(find.text('55 eksik kaydı'), findsOneWidget);
        expect(find.textContaining('Güncelleme:'), findsOneWidget);
        expect(find.text('İY 1-0 • İY/MS: 1/1'), findsOneWidget);
        expect(find.text('Model Netliği: %65'), findsWidgets);
        expect(
          find.text(AppConstants.statisticalDisclaimer),
          findsOneWidget,
        );

        // Detay ekranına geçiş (360x800)
        await tester.tap(find.byKey(ValueKey('match_card_$firstMatchId')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Hero kartında İY, MS ve İY/MS rozetleri + En Olası 3 İY/MS kartı
        expect(find.text('İY 1 - 0'), findsOneWidget);
        expect(find.text('MS 2 - 1'), findsOneWidget);
        expect(find.text('İY/MS: 1/1'), findsWidgets);
        expect(find.text('Model Netliği: %65'), findsWidgets);
        expect(find.byType(HtFtProbabilityBar), findsOneWidget);
        expect(find.text('En Olası 3 İY/MS Senaryosu'), findsOneWidget);
        expect(find.text('Ev / Ev'), findsOneWidget);
        expect(find.text('%34.2'), findsOneWidget);
        expect(find.text('Beraberlik / Ev'), findsOneWidget);
        expect(find.text('%19.8'), findsOneWidget);

        // Analiz kartlarına kaydırma
        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -450));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('Neden Bu Skor?'), findsOneWidget);
        expect(
          find.text('Kapsamlı Durum Değerlendirmesi & Neden Bu İY/MS?'),
          findsOneWidget,
        );
        expect(
          find.textContaining('Ev sahibi ilk 45 dakikada yüksek ön alan'),
          findsOneWidget,
        );

        // Sakatlıklar ve en alttaki şeffaflık kartına kaydırma
        await tester.drag(detailScroll, const Offset(0, -1300));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('✓ Onaylı'), findsOneWidget);
        expect(
          find.byKey(const ValueKey('detail_transparency_banner')),
          findsOneWidget,
        );
        expect(find.text('5/5 Kaynak Doğruladı'), findsOneWidget);
        expect(
          find.text(AppConstants.statisticalDisclaimer),
          findsOneWidget,
        );
      },
    );

    test(
      'Test 12: GÖREV-13 PredictionModel 9 senaryolu all_ht_ft_json, 1X2/Üst-Alt/KG harmanı ve eski JSON yedekleme uyumluluğu',
      () {
        final fullPred = PredictionModel.fromJson(const <String, dynamic>{
          'id': 1,
          'match_id': 1,
          'predicted_home_score': 2,
          'predicted_away_score': 1,
          'predicted_ht_home_score': 1,
          'predicted_ht_away_score': 0,
          'ht_ft_prediction': '1/1',
          'top_ht_ft_json': <Map<String, dynamic>>[
            <String, dynamic>{'code': '1/1', 'label': 'Ev / Ev', 'prob': 0.362},
            <String, dynamic>{
              'code': 'X/1',
              'label': 'Beraberlik / Ev',
              'prob': 0.184,
            },
            <String, dynamic>{
              'code': 'X/X',
              'label': 'Beraberlik / Beraberlik',
              'prob': 0.141,
            },
          ],
          'all_ht_ft_json': <Map<String, dynamic>>[
            <String, dynamic>{'code': '1/1', 'label': 'Ev / Ev', 'prob': 0.362},
            <String, dynamic>{
              'code': 'X/1',
              'label': 'Beraberlik / Ev',
              'prob': 0.184,
            },
            <String, dynamic>{
              'code': 'X/X',
              'label': 'Beraberlik / Beraberlik',
              'prob': 0.141,
            },
            <String, dynamic>{
              'code': '2/2',
              'label': 'Dep / Dep',
              'prob': 0.095,
            },
            <String, dynamic>{
              'code': '1/X',
              'label': 'Ev / Beraberlik',
              'prob': 0.068,
            },
            <String, dynamic>{
              'code': 'X/2',
              'label': 'Beraberlik / Dep',
              'prob': 0.062,
            },
            <String, dynamic>{
              'code': '2/X',
              'label': 'Dep / Beraberlik',
              'prob': 0.041,
            },
            <String, dynamic>{
              'code': '2/1',
              'label': 'Dep / Ev',
              'prob': 0.026,
            },
            <String, dynamic>{
              'code': '1/2',
              'label': 'Ev / Dep',
              'prob': 0.021,
            },
          ],
          'p_home': 0.572,
          'p_draw': 0.250,
          'p_away': 0.178,
          'p_over25': 0.585,
          'p_under25': 0.415,
          'p_btts_yes': 0.542,
          'p_btts_no': 0.458,
          'market_blended': true,
          'confidence_rate': 0.42,
          'top_scores_json': <Map<String, dynamic>>[
            <String, dynamic>{'score': '2-1', 'prob': 0.142},
            <String, dynamic>{'score': '1-0', 'prob': 0.118},
            <String, dynamic>{'score': '1-1', 'prob': 0.109},
          ],
        });

        expect(fullPred.allHtFt, hasLength(9));
        for (final code in PredictionModel.canonicalHtFtCodes) {
          final opt = fullPred.htFtProbFor(code);
          expect(opt.code, code);
          expect(opt.prob, greaterThan(0.0));
        }
        expect(fullPred.bestHtFt.code, '1/1');
        expect(fullPred.bestHtFt.percentText, '%36.2');
        expect(fullPred.htFtOptionFor('2/1').percentText, '%2.6');
        expect(fullPred.htFtOptionFor('1/2').percentText, '%2.1');
        expect(fullPred.pHomeText, '%57.2');
        expect(fullPred.pDrawText, '%25.0');
        expect(fullPred.pAwayText, '%17.8');
        expect(fullPred.pOver25Text, '%58.5');
        expect(fullPred.pUnder25Text, '%41.5');
        expect(fullPred.pBttsYesText, '%54.2');
        expect(fullPred.pBttsNoText, '%45.8');
        expect(fullPred.marketBlended, isTrue);
        expect(fullPred.bestHtFtBadge, 'İY/MS 1/1 %36');
        expect(fullPred.compactProbSummary, 'İY/MS 1/1 %36 • 1:%57 X:%25 2:%18');

        // Eski önbellek JSON (all_ht_ft_json ve p_home/p_over25/p_btts_yes eksik)
        final legacyPred = PredictionModel.fromJson(const <String, dynamic>{
          'id': 9,
          'match_id': 99,
          'predicted_ht_home_score': 1,
          'predicted_ht_away_score': 0,
          'predicted_home_score': 2,
          'predicted_away_score': 0,
          'confidence_rate': 0.51,
        });

        expect(legacyPred.allHtFt, hasLength(9));
        for (final code in PredictionModel.canonicalHtFtCodes) {
          expect(legacyPred.htFtProbFor(code).prob, greaterThan(0.0));
        }
        expect(legacyPred.pHome, greaterThan(legacyPred.pAway));
        expect(legacyPred.pHomeShort, isNot('%0'));
        expect(legacyPred.pDrawShort, isNot('%0'));
        expect(legacyPred.pAwayShort, isNot('%0'));
        expect(
          (legacyPred.pHome + legacyPred.pDraw + legacyPred.pAway),
          closeTo(1.0, 1e-6),
        );
        expect(
          (legacyPred.pOver25 + legacyPred.pUnder25),
          closeTo(1.0, 1e-6),
        );
        expect(
          (legacyPred.pBttsYes + legacyPred.pBttsNo),
          closeTo(1.0, 1e-6),
        );
        expect(legacyPred.marketBlended, isFalse);

        // cacheFilePath enjeksiyonu ve varsayılan systemTemp yedeklemesi kontrolü
        final customCacheService = BulletinApiService(
          cacheFilePath: '${Directory.systemTemp.path}/custom_bulten_test.json',
        );
        expect(customCacheService.isOfflineCacheEnabled, isTrue);
      },
    );

    testWidgets(
      'Test 13: 360x800 ekranda MatchCard 1/X/2 + İY/MS yüzdelerini ve MatchDetailScreen Olasılık Özeti + 3x3 İY/MS matrisini taşmasız çizer',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final payload = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        final firstLeague =
            (payload['leagues'] as List<dynamic>).first as Map<String, dynamic>;
        final firstMatch = (firstLeague['matches'] as List<dynamic>).first
            as Map<String, dynamic>;
        final firstMatchId = (firstMatch['id'] as num).toInt();
        firstMatch['prediction'] = <String, dynamic>{
          'id': 1,
          'match_id': firstMatchId,
          'predicted_home_score': 2,
          'predicted_away_score': 1,
          'predicted_ht_home_score': 1,
          'predicted_ht_away_score': 0,
          'ht_ft_prediction': '1/1',
          'top_ht_ft_json': <Map<String, dynamic>>[
            <String, dynamic>{'code': '1/1', 'label': 'Ev / Ev', 'prob': 0.362},
            <String, dynamic>{
              'code': 'X/1',
              'label': 'Beraberlik / Ev',
              'prob': 0.184,
            },
            <String, dynamic>{
              'code': 'X/X',
              'label': 'Beraberlik / Beraberlik',
              'prob': 0.141,
            },
          ],
          'all_ht_ft_json': <Map<String, dynamic>>[
            <String, dynamic>{'code': '1/1', 'label': 'Ev / Ev', 'prob': 0.362},
            <String, dynamic>{
              'code': 'X/1',
              'label': 'Beraberlik / Ev',
              'prob': 0.184,
            },
            <String, dynamic>{
              'code': 'X/X',
              'label': 'Beraberlik / Beraberlik',
              'prob': 0.141,
            },
            <String, dynamic>{
              'code': '2/2',
              'label': 'Dep / Dep',
              'prob': 0.095,
            },
            <String, dynamic>{
              'code': '1/X',
              'label': 'Ev / Beraberlik',
              'prob': 0.068,
            },
            <String, dynamic>{
              'code': 'X/2',
              'label': 'Beraberlik / Dep',
              'prob': 0.062,
            },
            <String, dynamic>{
              'code': '2/X',
              'label': 'Dep / Beraberlik',
              'prob': 0.041,
            },
            <String, dynamic>{
              'code': '2/1',
              'label': 'Dep / Ev',
              'prob': 0.026,
            },
            <String, dynamic>{
              'code': '1/2',
              'label': 'Ev / Dep',
              'prob': 0.021,
            },
          ],
          'p_home': 0.572,
          'p_draw': 0.250,
          'p_away': 0.178,
          'p_over25': 0.585,
          'p_under25': 0.415,
          'p_btts_yes': 0.542,
          'p_btts_no': 0.458,
          'market_blended': true,
          'confidence_rate': 0.42,
          'top_scores_json': <Map<String, dynamic>>[
            <String, dynamic>{'score': '2-1', 'prob': 0.142},
            <String, dynamic>{'score': '1-0', 'prob': 0.118},
            <String, dynamic>{'score': '1-1', 'prob': 0.109},
          ],
        };
        (firstMatch['team_analysis']
                as Map<String, dynamic>)['ht_ft_reasoning_text'] =
            'İlk yarı baskısı ve ikinci yarı denge kontrolü 1/1 olasılığını destekliyor.';

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // MatchCard 1/X/2 + en olası İY/MS yüzdesi kontrolü
        expect(find.text('İY/MS 1/1 %36'), findsWidgets);
        expect(find.text('1:%57'), findsWidgets);
        expect(find.text('X:%25'), findsWidgets);
        expect(find.text('2:%18'), findsWidgets);

        await tester.tap(find.byKey(ValueKey('match_card_$firstMatchId')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Olasılık Özeti Paneli (1X2 + 2.5 Üst/Alt + KG Var/Yok + Piyasa Harmanı)
        expect(find.byType(MatchOutcomeSummaryCard), findsOneWidget);
        expect(find.text('Piyasa + Poisson Harmanı'), findsOneWidget);
        expect(find.text('%57.2'), findsOneWidget);
        expect(find.text('%25.0'), findsOneWidget);
        expect(find.text('%17.8'), findsOneWidget);
        expect(find.text('2.5 Üst'), findsOneWidget);
        expect(find.text('%58.5'), findsOneWidget);
        expect(find.text('2.5 Alt'), findsOneWidget);
        expect(find.text('%41.5'), findsOneWidget);
        expect(find.text('KG Var'), findsOneWidget);
        expect(find.text('%54.2'), findsOneWidget);
        expect(find.text('KG Yok'), findsOneWidget);
        expect(find.text('%45.8'), findsOneWidget);

        // 3x3 İY/MS Tam Matris (tüm 9 hücre + satır/sütun başlıkları)
        expect(
          find.text('İlk Yarı / Maç Sonucu Tam Yüzdelik Matrisi (3×3)'),
          findsOneWidget,
        );
        for (final code in PredictionModel.canonicalHtFtCodes) {
          expect(find.byKey(ValueKey('ht_ft_cell_$code')), findsOneWidget);
          expect(find.textContaining(code), findsWidgets);
        }
        expect(find.textContaining('%2.6'), findsOneWidget);
        expect(find.textContaining('%2.1'), findsOneWidget);

        // Tüm taktik analiz kartlarının korunması ve 360x800 kaydırmada sıfır taşma
        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -700));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Neden Bu Skor?'), findsOneWidget);
        expect(
          find.text('Kapsamlı Durum Değerlendirmesi & Neden Bu İY/MS?'),
          findsOneWidget,
        );
        expect(find.text('Ev Sahibi Durumu'), findsOneWidget);
        expect(find.text('Deplasman Durumu'), findsOneWidget);

        await tester.drag(detailScroll, const Offset(0, -900));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(RatingComparisonBar), findsOneWidget);
        expect(find.byType(InjuriesList), findsOneWidget);
      },
    );

    testWidgets(
      'Test 14: BulletinApiService başarılı bülteni diske kaydeder ve ağ kesildiğinde HomeScreen Çevrimdışı Önbellek bandıyla açılır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        final tempDir = Directory.systemTemp.createTempSync(
          'futbol_offline_cache_test_',
        );
        const storageChannel = MethodChannel('com.futbol.bulten/storage');
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(storageChannel, (call) async {
          if (call.method == 'getFilesDir') {
            return tempDir.path;
          }
          return null;
        });

        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
              .setMockMethodCallHandler(storageChannel, null);
          if (tempDir.existsSync()) {
            tempDir.deleteSync(recursive: true);
          }
        });

        // 1. Canlı HTTP 200 yanıtı yerel önbellek dosyasına kaydedilir
        var shouldFail = false;
        final client = MockClient((_) async {
          if (shouldFail) {
            throw const SocketException('İnternet bağlantısı yok');
          }
          return http.Response.bytes(
            realBulletinBytes,
            200,
            headers: const {'content-type': 'application/json; charset=utf-8'},
          );
        });

        final service = BulletinApiService(
          client: client,
          enableOfflineCache: true,
        );
        final liveData = await service.fetchBulletin();
        expect(liveData.isOfflineCache, isFalse);

        final savedCacheFile = File(
          '${tempDir.path}/${BulletinApiService.defaultCacheFileName}',
        );
        expect(savedCacheFile.existsSync(), isTrue);
        expect(savedCacheFile.readAsStringSync(), isNotEmpty);

        // 2. Ağ kesildiğinde hata ekranı yerine önbellekteki bülten ve Çevrimdışı Önbellek bandı gösterilir
        shouldFail = true;
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('offline_cache_banner')),
          findsOneWidget,
        );
        expect(
          find.textContaining('Çevrimdışı Önbellek • Son güncelleme:'),
          findsOneWidget,
        );
        expect(find.text('Çevrimdışı'), findsOneWidget);
        expect(find.byType(MatchCard), findsWidgets);
        expect(
          find.text('Sunucuya bağlanılamadı, tekrar dene'),
          findsNothing,
        );

        // 3. Ağ geri geldiğinde Yenile butonu canlı bültene geçirir
        shouldFail = false;
        await tester.tap(find.byKey(const ValueKey('offline_retry_button')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('offline_cache_banner')),
          findsNothing,
        );
        expect(find.text('Canlı'), findsOneWidget);
      },
    );

    testWidgets(
      'Test 15: GÖREV-14 DataTransparencyBanner bayat bülten (>36 saat) turuncu uyarısı, <=36 saat gizliliği ve FotMob-xG / ShotProxy-xG kaynakları',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        // Geçersiz/boş ISO-8601 güvenli ayrıştırma kontrolü
        expect(BulletinData.parseGeneratedAt(null), isNull);
        expect(BulletinData.parseGeneratedAt(''), isNull);
        expect(BulletinData.parseGeneratedAt('gecersiz-tarih'), isNull);
        final parsedUtc =
            BulletinData.parseGeneratedAt('2026-11-26T21:00:00+03:00');
        expect(parsedUtc, DateTime.utc(2026, 11, 26, 18, 0));

        final fixedNow = DateTime.utc(2026, 11, 28, 18, 0);
        const superLigSources = <String>[
          'ESPN',
          'API-Football',
          'FotMob-xG',
          'ShotProxy-xG',
          'Transfermarkt',
          'SportsGambler',
        ];

        // 1. Güncel bülten (4 saat önce <= 36 saat): uyarı gösterilmez
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: DataTransparencyBanner(
                sourcesUsed: superLigSources,
                sourcesCount: 5,
                sourcesTotal: 5,
                generatedAt: fixedNow.subtract(const Duration(hours: 4)),
                now: fixedNow,
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('stale_bulletin_warning')),
          findsNothing,
        );
        expect(find.textContaining('Bülten güncel değil'), findsNothing);
        expect(find.textContaining('FotMob-xG'), findsOneWidget);
        expect(find.textContaining('ShotProxy-xG'), findsOneWidget);

        // 2. Tam sınır (36 saat 0 dk) ve null generatedAt: uyarı gösterilmez
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: Column(
                children: [
                  DataTransparencyBanner(
                    generatedAt: fixedNow.subtract(const Duration(hours: 36)),
                    now: fixedNow,
                  ),
                  DataTransparencyBanner(
                    generatedAt: null,
                    now: fixedNow,
                  ),
                ],
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.textContaining('Bülten güncel değil'), findsNothing);

        // 3. Bayat bülten (48 saat önce > 36 saat): turuncu kutu, ikon ve metin gösterilir
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: DataTransparencyBanner(
                sourcesUsed: superLigSources,
                sourcesCount: 5,
                sourcesTotal: 5,
                generatedAt: fixedNow.subtract(const Duration(hours: 48)),
                now: fixedNow,
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final warningBoxFinder = find.byKey(
          const ValueKey('stale_bulletin_warning'),
        );
        expect(warningBoxFinder, findsOneWidget);
        expect(
          find.text('Bülten güncel değil (48 saat önce)'),
          findsOneWidget,
        );

        final warningContainer = tester.widget<Container>(warningBoxFinder);
        final boxDecoration = warningContainer.decoration! as BoxDecoration;
        expect(
          boxDecoration.border,
          Border.all(color: AppColors.neonOrange.withValues(alpha: 0.45)),
        );

        final warningIcon = tester.widget<Icon>(
          find.descendant(
            of: warningBoxFinder,
            matching: find.byIcon(Icons.warning_amber_rounded),
          ),
        );
        expect(warningIcon.color, AppColors.neonOrange);

        final warningText = tester.widget<Text>(
          find.text('Bülten güncel değil (48 saat önce)'),
        );
        expect(warningText.style?.color, AppColors.neonOrange);

        // 4. Sınır üstü (36 saat 1 dk > 36 saat): uyarı tetiklenir
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: DataTransparencyBanner(
                generatedAt: fixedNow.subtract(
                  const Duration(hours: 36, minutes: 1),
                ),
                now: fixedNow,
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.text('Bülten güncel değil (36 saat önce)'),
          findsOneWidget,
        );
      },
    );

    test(
      'Test 16: GÖREV-15 MarketComparisonModel ayrıştırma, işaretli puan farkı (formatEdgePoints) ve geri uyumluluk',
      () {
        expect(MarketComparisonModel.formatEdgePoints(0.035), '+3.5p');
        expect(MarketComparisonModel.formatEdgePoints(-0.02), '-2.0p');
        expect(MarketComparisonModel.formatEdgePoints(0.0004), '0.0p');
        expect(MarketComparisonModel.formatEdgePoints(-0.0004), '0.0p');
        expect(MarketComparisonModel.formatEdgePoints(0.0), '0.0p');

        final predWithMarket = PredictionModel.fromJson(const <String, dynamic>{
          'id': 15,
          'match_id': 150,
          'predicted_ht_home_score': 1,
          'predicted_ht_away_score': 0,
          'predicted_home_score': 2,
          'predicted_away_score': 1,
          'ht_ft_prediction': '1/1',
          'confidence_rate': 0.54,
          'p_home': 0.520,
          'p_draw': 0.250,
          'p_away': 0.230,
          'p_over25': 0.568,
          'p_under25': 0.432,
          'p_btts_yes': 0.530,
          'p_btts_no': 0.470,
          'market_blended': false,
          'market_comparison': <String, dynamic>{
            'p_home': 0.485,
            'p_draw': 0.265,
            'p_away': 0.250,
            'p_over25': 0.540,
            'bookmaker_count': 12,
            'edge_home': 0.035,
            'edge_draw': -0.015,
            'edge_away': -0.020,
            'edge_over25': 0.028,
          },
          'top_scores_json': <Map<String, dynamic>>[
            <String, dynamic>{'score': '2-1', 'prob': 0.145},
            <String, dynamic>{'score': '1-0', 'prob': 0.118},
            <String, dynamic>{'score': '1-1', 'prob': 0.105},
          ],
        });

        expect(predWithMarket.marketBlended, isFalse);
        final mc = predWithMarket.marketComparison;
        expect(mc, isNotNull);
        expect(mc!.pHome, closeTo(0.485, 1e-6));
        expect(mc.pDraw, closeTo(0.265, 1e-6));
        expect(mc.pAway, closeTo(0.250, 1e-6));
        expect(mc.pOver25, closeTo(0.540, 1e-6));
        expect(mc.bookmakerCount, 12);
        expect(mc.pHomeText, '%48.5');
        expect(mc.pDrawText, '%26.5');
        expect(mc.pAwayText, '%25.0');
        expect(mc.pOver25Text, '%54.0');
        expect(mc.edgeHomeText, '+3.5p');
        expect(mc.edgeDrawText, '-1.5p');
        expect(mc.edgeAwayText, '-2.0p');
        expect(mc.edgeOver25Text, '+2.8p');

        // edge_* eksik olduğunda model - piyasa farkı otomatik hesaplanır
        final predFallbackEdges =
            PredictionModel.fromJson(const <String, dynamic>{
          'id': 16,
          'match_id': 160,
          'predicted_home_score': 2,
          'predicted_away_score': 1,
          'p_home': 0.520,
          'p_draw': 0.250,
          'p_away': 0.230,
          'p_over25': 0.568,
          'p_under25': 0.432,
          'market_comparison': <String, dynamic>{
            'p_home': 0.485,
            'p_draw': 0.265,
            'p_away': 0.250,
          },
        });
        expect(predFallbackEdges.marketComparison, isNotNull);
        expect(predFallbackEdges.marketComparison!.edgeHomeText, '+3.5p');
        expect(predFallbackEdges.marketComparison!.edgeDrawText, '-1.5p');
        expect(predFallbackEdges.marketComparison!.edgeAwayText, '-2.0p');
        expect(predFallbackEdges.marketComparison!.pOver25, isNull);
        expect(predFallbackEdges.marketComparison!.edgeOver25Text, isNull);

        // Omitted / null / bozuk market_comparison -> null döner (geri uyumlu)
        final predOmitted = PredictionModel.fromJson(const <String, dynamic>{
          'id': 17,
          'match_id': 170,
          'predicted_home_score': 1,
          'predicted_away_score': 1,
        });
        expect(predOmitted.marketComparison, isNull);
        expect(MarketComparisonModel.tryParse(null), isNull);
        expect(MarketComparisonModel.tryParse(<String, dynamic>{}), isNull);
        expect(
          MarketComparisonModel.tryParse(const <String, dynamic>{
            'p_home': -0.2,
            'p_draw': 0.6,
            'p_away': 0.6,
          }),
          isNull,
        );
      },
    );

    testWidgets(
      'Test 17: GÖREV-15 360x800 dar ekranda Saf Model rozeti ve MarketComparisonCard ikili görünümü taşmasız çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final league = LeagueModel.fromJson(const <String, dynamic>{
          'id': 'super_lig',
          'name': 'Süper Lig',
          'country': 'Turkey',
        });

        Map<String, dynamic> buildMatchRaw({
          Map<String, dynamic>? marketComparison,
        }) {
          return <String, dynamic>{
            'id': 501,
            'league_id': 'super_lig',
            'round': 14,
            'match_date': '2026-11-29T17:00:00Z',
            'status': 'SCHEDULED',
            'home_team': const <String, dynamic>{
              'id': 1,
              'name': 'Galatasaray',
              'short_name': 'GS',
            },
            'away_team': const <String, dynamic>{
              'id': 2,
              'name': 'Fenerbahçe',
              'short_name': 'FB',
            },
            'prediction': <String, dynamic>{
              'id': 501,
              'match_id': 501,
              'predicted_ht_home_score': 1,
              'predicted_ht_away_score': 0,
              'predicted_home_score': 2,
              'predicted_away_score': 1,
              'ht_ft_prediction': '1/1',
              'confidence_rate': 0.58,
              'p_home': 0.520,
              'p_draw': 0.250,
              'p_away': 0.230,
              'p_over25': 0.568,
              'p_under25': 0.432,
              'p_btts_yes': 0.540,
              'p_btts_no': 0.460,
              'market_blended': false,
              'market_comparison': marketComparison,
              'top_scores_json': const <Map<String, dynamic>>[
                <String, dynamic>{'score': '2-1', 'prob': 0.145},
                <String, dynamic>{'score': '1-0', 'prob': 0.118},
                <String, dynamic>{'score': '1-1', 'prob': 0.105},
              ],
            },
            'team_analysis': const <String, dynamic>{
              'id': 501,
              'match_id': 501,
              'match_overview_text': 'Dixon-Coles MLE beklentisi ev sahibini öne çıkarıyor.',
              'ht_ft_reasoning_text': 'İlk yarı baskısı 1/1 senaryosunu destekliyor.',
              'home_analysis_text': 'Ev sahibi hücum verimliliği yüksek.',
              'away_analysis_text': 'Deplasman geçiş arıyor.',
              'home_offense_rating': 74.0,
              'home_defense_rating': 69.0,
              'away_offense_rating': 68.0,
              'away_defense_rating': 65.0,
            },
            'home_injuries': const <dynamic>[],
            'away_injuries': const <dynamic>[],
          };
        }

        // 1. market_comparison mevcutken Saf Model rozeti + Piyasa Kıyas kartı görünür
        final matchWithMarket = MatchModel.fromJson(
          buildMatchRaw(
            marketComparison: const <String, dynamic>{
              'p_home': 0.485,
              'p_draw': 0.265,
              'p_away': 0.250,
              'p_over25': 0.540,
              'bookmaker_count': 12,
              'edge_home': 0.035,
              'edge_draw': -0.015,
              'edge_away': -0.020,
              'edge_over25': 0.028,
            },
          ),
        );

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: MatchDetailScreen(match: matchWithMarket, league: league),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('pure_model_badge')),
          findsOneWidget,
        );
        expect(find.text('Saf Model • Dixon-Coles MLE'), findsOneWidget);
        expect(find.text('Piyasa + Poisson Harmanı'), findsNothing);

        final comparisonCardFinder = find.byKey(
          const ValueKey('market_comparison_card'),
        );
        expect(comparisonCardFinder, findsOneWidget);
        expect(find.text('Piyasa Kıyas / Fark (Value)'), findsOneWidget);
        expect(find.text('12 kaynak'), findsOneWidget);
        expect(
          find.text('Modele karıştırılmaz • Saf Model vs Piyasa konsensüsü'),
          findsOneWidget,
        );
        expect(find.text('Model: %52.0'), findsOneWidget);
        expect(find.text('Piyasa: %48.5'), findsOneWidget);
        expect(find.text('+3.5p'), findsOneWidget);
        expect(find.text('-1.5p'), findsOneWidget);
        expect(find.text('-2.0p'), findsOneWidget);
        expect(find.text('Model: %56.8 • Piyasa: %54.0'), findsOneWidget);
        expect(find.text('+2.8p'), findsOneWidget);

        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -700));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.drag(detailScroll, const Offset(0, -900));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // 2. market_comparison null olduğunda MarketComparisonCard gizlenir
        final matchWithoutMarket = MatchModel.fromJson(
          buildMatchRaw(marketComparison: null),
        );
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: MatchDetailScreen(match: matchWithoutMarket, league: league),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('pure_model_badge')),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('market_comparison_card')),
          findsNothing,
        );
      },
    );

    test(
      'Test 18: GÖREV-16 TrackRecordModel savunmacı JSON ayrıştırma ve eski bülten geri uyumluluğu',
      () {
        final legacyBulletin = BulletinData.fromJson(const <String, dynamic>{
          'generated_at': '2026-11-28T12:00:00Z',
          'season': '2026-2027',
          'leagues': <dynamic>[],
        });
        expect(legacyBulletin.trackRecord.pendingCount, 0);
        expect(legacyBulletin.trackRecord.settledCount, 0);
        expect(legacyBulletin.trackRecord.overallMetrics.hit1x2Rate, isNull);
        expect(legacyBulletin.trackRecord.recentSettled, isEmpty);

        final emptyParsed = TrackRecordModel.fromJson(null);
        expect(emptyParsed.modelVersion, 'dc_mle_v4_pure');
        expect(emptyParsed.settledCount, 0);

        final malformed = TrackRecordModel.fromJson(const <String, dynamic>{
          'schema_version': '1',
          'pending_count': -5,
          'settled_count': 'bozuk',
          'overall_metrics': 'gecersiz',
          'by_league': <String, dynamic>{
            'super_lig': <String, dynamic>{
              'pending_count': '9',
              'matches_count': 0,
              'hit_1x2_rate': null,
            },
          },
        });
        expect(malformed.pendingCount, 0);
        expect(malformed.settledCount, 0);
        expect(malformed.byLeague['super_lig']!.pendingCount, 9);
        expect(malformed.byLeague['super_lig']!.hit1x2Rate, isNull);
      },
    );

    testWidgets(
      'Test 19: GÖREV-16 360x800 ekranda Karne butonu ve settled_count == 0 (36 bekleyen maç) durumu taşmasız açılır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final payload = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        payload['track_record'] = <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'generated_at': '2026-11-28T12:00:00+00:00',
          'pending_count': 36,
          'settled_count': 0,
          'ht_settled_count': 0,
          'overall_metrics': const <String, dynamic>{
            'matches_count': 0,
            'ht_matches_count': 0,
            'hit_1x2_rate': null,
            'rps_1x2': null,
          },
          'vs_market_metrics': const <String, dynamic>{
            'matches_count': 0,
          },
          'by_league': const <String, dynamic>{
            'super_lig': <String, dynamic>{
              'league_id': 'super_lig',
              'league_name': 'Süper Lig',
              'pending_count': 9,
              'matches_count': 0,
            },
            'premier_league': <String, dynamic>{
              'league_id': 'premier_league',
              'league_name': 'Premier League',
              'pending_count': 10,
              'matches_count': 0,
            },
          },
          'recent_settled': const <dynamic>[],
        };

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final openBtn = find.byKey(const ValueKey('open_track_record_button'));
        expect(openBtn, findsOneWidget);
        await tester.tap(openBtn);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.byType(TrackRecordScreen), findsOneWidget);
        expect(find.text('Canlı Performans Karnesi'), findsOneWidget);
        expect(
          find.byKey(const ValueKey('track_record_summary_card')),
          findsOneWidget,
        );
        expect(find.text('36'), findsOneWidget);
        expect(
          find.byKey(const ValueKey('track_record_empty_state_card')),
          findsOneWidget,
        );
        expect(find.text('Prospektif Kanıt Döngüsü Aktif'), findsOneWidget);
        expect(
          find.textContaining('36 maçın tahmini maç başlamadan önce'),
          findsOneWidget,
        );
        expect(find.textContaining('Süper Lig: 9 bekleyen'), findsOneWidget);
        expect(
          find.textContaining('Premier League: 10 bekleyen'),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('track_record_metrics_card')),
          findsNothing,
        );
      },
    );

    testWidgets(
      'Test 20: GÖREV-16 360x800 ekranda dolu canlı karne (metrikler, piyasa kıyas, ligler ve sonuçlanan maçlar) sıfır taşma ile görünür',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final payload = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        payload['track_record'] = <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'generated_at': '2026-11-28T12:00:00+00:00',
          'pending_count': 36,
          'settled_count': 12,
          'ht_settled_count': 10,
          'params_snapshot': const <String, dynamic>{
            'reg_lambda': 18.0,
            'carry_weight': 1.0,
            'time_decay_xi': 0.0035,
            'default_rho': -0.08,
          },
          'overall_metrics': const <String, dynamic>{
            'matches_count': 12,
            'ht_matches_count': 10,
            'hit_1x2_count': 7,
            'hit_1x2_rate': 0.5833,
            'rps_1x2': 0.1942,
            'brier_1x2': 0.5610,
            'log_loss_1x2': 0.9412,
            'hit_over25_count': 8,
            'hit_over25_rate': 0.6667,
            'brier_over25': 0.2145,
            'hit_btts_count': 7,
            'hit_btts_rate': 0.5833,
            'hit_ht_ft_top1_count': 3,
            'hit_ht_ft_top1_rate': 0.3000,
            'hit_ht_ft_top3_count': 6,
            'hit_ht_ft_top3_rate': 0.6000,
            'log_loss_ht_ft': 1.9850,
            'exact_score_count': 2,
            'exact_score_rate': 0.1667,
          },
          'vs_market_metrics': const <String, dynamic>{
            'matches_count': 8,
            'model_rps_1x2': 0.1910,
            'market_rps_1x2': 0.1935,
            'rps_delta': -0.0025,
            'model_brier_1x2': 0.5520,
            'market_brier_1x2': 0.5580,
            'model_log_loss_1x2': 0.9310,
            'market_log_loss_1x2': 0.9390,
            'model_hit_1x2_rate': 0.6250,
            'market_hit_1x2_rate': 0.6250,
          },
          'by_league': const <String, dynamic>{
            'super_lig': <String, dynamic>{
              'league_id': 'super_lig',
              'league_name': 'Süper Lig',
              'pending_count': 9,
              'matches_count': 3,
              'ht_matches_count': 3,
              'hit_1x2_count': 2,
              'hit_1x2_rate': 0.6667,
              'rps_1x2': 0.1820,
            },
          },
          'recent_settled': const <Map<String, dynamic>>[
            <String, dynamic>{
              'match_key':
                  'super_lig|2026-2027|galatasaray|fenerbahce|2026-11-28',
              'league_id': 'super_lig',
              'league_name': 'Süper Lig',
              'season': '2026-2027',
              'round': 14,
              'kickoff_utc': '2026-11-28T17:00:00+00:00',
              'frozen_at': '2026-11-27T07:02:11+00:00',
              'settled_at': '2026-11-28T20:05:00+00:00',
              'model_version': 'dc_mle_v4_pure',
              'home_team': 'Galatasaray',
              'away_team': 'Fenerbahçe',
              'predicted_score': '2-1',
              'actual_score': '2-0',
              'predicted_ht_ft': '1/1',
              'actual_ht_ft': '1/1',
              'predicted_1x2': '1',
              'actual_1x2': '1',
              'p_home': 0.5210,
              'p_draw': 0.2490,
              'p_away': 0.2300,
              'p_over25': 0.5840,
              'hit_1x2': true,
              'hit_over25': false,
              'hit_btts': false,
              'hit_ht_ft_top1': true,
              'hit_ht_ft_top3': true,
              'hit_exact_score': false,
              'rps_1x2': 0.1152,
            },
          ],
        };

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.tap(find.byKey(const ValueKey('open_track_record_button')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('track_record_summary_card')),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('track_record_metrics_card')),
          findsOneWidget,
        );
        expect(find.text('%58.3'), findsWidgets);
        expect(find.text('0.1942'), findsOneWidget);
        expect(find.text('%66.7'), findsWidgets);
        expect(find.text('%30.0'), findsOneWidget);
        expect(find.text('%60.0'), findsOneWidget);
        expect(find.text('%16.7'), findsOneWidget);

        final scroll = find.byKey(const ValueKey('track_record_scroll'));
        await tester.drag(scroll, const Offset(0, -450));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('track_record_vs_market_card')),
          findsOneWidget,
        );
        expect(find.text('0.1910'), findsOneWidget);
        expect(find.text('0.1935'), findsOneWidget);
        expect(find.textContaining('-0.0025'), findsOneWidget);

        expect(
          find.byKey(const ValueKey('track_record_leagues_card')),
          findsOneWidget,
        );
        expect(
          find.text('Bekleyen: 9 • Sonuçlanan: 3'),
          findsOneWidget,
        );

        await tester.drag(scroll, const Offset(0, -550));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('track_record_recent_list')),
          findsOneWidget,
        );
        expect(find.text('Galatasaray vs Fenerbahçe'), findsOneWidget);
        expect(find.text('Ana Tahmin: MS 1 (%52)'), findsOneWidget);
        expect(find.text('En Olası Skor: 2-1 • İY/MS: 1/1'), findsOneWidget);
        expect(find.text('Gerçek: 2-0 (MS 1)'), findsOneWidget);
        expect(find.text('✓ 1X2'), findsOneWidget);
        expect(find.text('✗ 2.5 Üst'), findsOneWidget);
        expect(find.text('✗ KG'), findsOneWidget);
        expect(find.text('✓ İY/MS'), findsOneWidget);
        expect(find.text('RPS 0.1152'), findsOneWidget);
      },
    );

    test(
      'Test 21: GÖREV-17 InjuryModel oyuncu katkı alanları ve CalibrationStatusModel JSON sözleşmesi / geri uyumluluğu',
      () {
        final starInjury = InjuryModel.fromJson(const <String, dynamic>{
          'id': 1,
          'team_id': 10,
          'player_name': 'Mauro Icardi',
          'position': 'FW',
          'reason': 'Diz sakatlığı',
          'return_date': '2025-05-01',
          'impact_level': 'HIGH',
          'verified_by_multiple_sources': true,
          'sources': <String>['Transfermarkt', 'ESPN'],
          'minutes_share': 0.84,
          'goals': 9,
          'assists': 4,
          'goal_contribution_share': 0.34,
          'importance_score': 0.94,
          'player_role_label': 'Yıldız / As',
        });
        expect(starInjury.hasPlayerStats, isTrue);
        expect(starInjury.minutesShare, closeTo(0.84, 1e-6));
        expect(starInjury.goals, 9);
        expect(starInjury.assists, 4);
        expect(starInjury.goalContributionShare, closeTo(0.34, 1e-6));
        expect(starInjury.importanceScore, closeTo(0.94, 1e-6));
        expect(starInjury.playerRoleLabel, 'Yıldız / As');
        expect(
          starInjury.formattedStatsSummary,
          '%84 süre • 9G 4A • %34 gol payı',
        );

        final benchInjury = InjuryModel.fromJson(const <String, dynamic>{
          'id': 2,
          'team_id': 10,
          'player_name': 'Genç Oyuncu',
          'position': 'DEF',
          'reason': 'Kas ağrısı',
          'impact_level': 'LOW',
          'minutes_share': 0.06,
          'goals': 0,
          'assists': 0,
          'player_role_label': 'Yedek',
        });
        expect(benchInjury.hasPlayerStats, isTrue);
        expect(benchInjury.formattedStatsSummary, '%6 süre');

        final legacyInjury = InjuryModel.fromJson(const <String, dynamic>{
          'id': 3,
          'team_id': 10,
          'player_name': 'Eski Kayıt',
          'position': 'MID',
          'reason': 'Sakatlık',
          'impact_level': 'MEDIUM',
        });
        expect(legacyInjury.hasPlayerStats, isFalse);
        expect(legacyInjury.formattedStatsSummary, isNull);
        expect(legacyInjury.playerRoleLabel, isNull);

        expect(
          const CalibrationStatusModel.empty().sourceLabelTr,
          'Veri Biriktiriliyor (Nötr T=1.00)',
        );
        expect(
          CalibrationStatusModel.fromJson(const <String, dynamic>{
            'source': 'live_ledger_feedback',
            'active': true,
            'temperature': 1.12,
          }).sourceLabelTr,
          'Canlı Karne Geri Beslemesi (Aktif)',
        );
        expect(
          CalibrationStatusModel.fromJson(const <String, dynamic>{
            'source': 'live_ledger_neutral_locked',
          }).sourceLabelTr,
          'Aşırı-Uyum Kalkanı (T=1.00 Kilitli)',
        );
        expect(
          CalibrationStatusModel.fromJson(const <String, dynamic>{
            'source': 'historical_prior',
          }).sourceLabelTr,
          'Tarihsel Öncel Kalibrasyon',
        );
      },
    );

    testWidgets(
      'Test 22: GÖREV-17 InjuriesList oyuncu rol rozetleri (Yıldız / As, İlk 11, Rotasyon, Yedek) 360x800 ekranda sıfır taşmayla çizilir',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final homeInjuries = <InjuryModel>[
          InjuryModel.fromJson(const <String, dynamic>{
            'id': 1,
            'team_id': 10,
            'player_name': 'Mauro Emanuel Icardi Rivero',
            'position': 'FW',
            'reason': 'Diz çapraz bağ sakatlığı',
            'return_date': '2027-05-01',
            'impact_level': 'HIGH',
            'verified_by_multiple_sources': true,
            'sources': <String>['Transfermarkt', 'ESPN'],
            'minutes_share': 0.84,
            'goals': 9,
            'assists': 4,
            'goal_contribution_share': 0.34,
            'importance_score': 0.94,
            'player_role_label': 'Yıldız / As',
          }),
          InjuryModel.fromJson(const <String, dynamic>{
            'id': 2,
            'team_id': 10,
            'player_name': 'Lucas Torreira Di Pascua',
            'position': 'MID',
            'reason': 'Sarı kart cezası',
            'return_date': '2026-12-06',
            'impact_level': 'HIGH',
            'verified_by_multiple_sources': true,
            'minutes_share': 0.91,
            'goals': 1,
            'assists': 2,
            'player_role_label': 'İlk 11',
          }),
        ];

        final awayInjuries = <InjuryModel>[
          InjuryModel.fromJson(const <String, dynamic>{
            'id': 3,
            'team_id': 20,
            'player_name': 'İrfan Can Kahveci',
            'position': 'MID',
            'reason': 'Arka adale gerilmesi',
            'return_date': '2026-12-12',
            'impact_level': 'MEDIUM',
            'minutes_share': 0.38,
            'goals': 2,
            'assists': 3,
            'player_role_label': 'Rotasyon',
          }),
          InjuryModel.fromJson(const <String, dynamic>{
            'id': 4,
            'team_id': 20,
            'player_name': 'Ertuğrul Çetin',
            'position': 'GK',
            'reason': 'Omuz ağrısı',
            'impact_level': 'LOW',
            'minutes_share': 0.06,
            'player_role_label': 'Yedek',
          }),
        ];

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: InjuriesList(
                  homeTeamName: 'Galatasaray',
                  awayTeamName: 'Fenerbahçe',
                  homeInjuries: homeInjuries,
                  awayInjuries: awayInjuries,
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('Yıldız / As'), findsOneWidget);
        expect(
          find.textContaining('%84 süre • 9G 4A'),
          findsOneWidget,
        );
        expect(find.text('İlk 11'), findsOneWidget);
        expect(find.text('Rotasyon'), findsOneWidget);
        expect(find.text('Yedek'), findsOneWidget);
        expect(find.text('%6 süre'), findsOneWidget);

        final ilk11Text = tester.widget<Text>(find.text('İlk 11'));
        expect(ilk11Text.style?.color, AppColors.neonOrange);
        final rotasyonText = tester.widget<Text>(find.text('Rotasyon'));
        expect(rotasyonText.style?.color, AppColors.neonBlue);
      },
    );

    testWidgets(
      'Test 23: GÖREV-17 TrackRecordScreen Otomatik Kalibrasyon kartı (<30 maç eşik ilerlemesi ve >=30 maç aktif kalibrasyon) 360x800 ekranda sıfır taşmayla çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        // 1. < 30 maç (8/30 eşik ilerlemesi, nötr T = 1.00)
        final warmingRecord = TrackRecordModel.fromJson(const <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'pending_count': 28,
          'settled_count': 8,
          'calibration': <String, dynamic>{
            'temperature': 1.0,
            'active': false,
            'source': 'insufficient_live_samples',
            'settled_matches_used': 8,
            'min_samples_required': 30,
            'improvement_threshold': 0.002,
            'log_loss_before': null,
            'log_loss_after': null,
            'log_loss_improvement': null,
          },
          'overall_metrics': <String, dynamic>{
            'matches_count': 8,
            'hit_1x2_count': 5,
            'hit_1x2_rate': 0.625,
            'rps_1x2': 0.1890,
          },
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: warmingRecord),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('track_record_calibration_card')),
          findsOneWidget,
        );
        expect(
          find.text('Otomatik Kalibrasyon (Karneden Öğrenme)'),
          findsOneWidget,
        );
        expect(find.text('T = 1.00'), findsOneWidget);
        expect(find.text('Nötr Kilitli'), findsOneWidget);
        expect(
          find.text('Veri Biriktiriliyor (Nötr T=1.00)'),
          findsOneWidget,
        );
        expect(find.byType(LinearProgressIndicator), findsOneWidget);
        expect(
          find.text(
            'Eşik İlerlemesi: 8/30 sonuçlanan maç (Aşırı-uyum kalkanı aktif)',
          ),
          findsOneWidget,
        );

        // 2. >= 30 maç aktif kalibrasyon (T = 1.12, live_ledger_feedback, Log-Loss önce/sonra)
        final activeRecord = TrackRecordModel.fromJson(const <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'pending_count': 32,
          'settled_count': 42,
          'calibration': <String, dynamic>{
            'temperature': 1.12,
            'active': true,
            'source': 'live_ledger_feedback',
            'settled_matches_used': 42,
            'min_samples_required': 30,
            'improvement_threshold': 0.002,
            'log_loss_before': 0.9845,
            'log_loss_after': 0.9712,
            'log_loss_improvement': 0.0133,
          },
          'overall_metrics': <String, dynamic>{
            'matches_count': 42,
            'hit_1x2_count': 24,
            'hit_1x2_rate': 0.5714,
            'rps_1x2': 0.1920,
          },
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: activeRecord),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.byKey(const ValueKey('track_record_calibration_card')),
          findsOneWidget,
        );
        expect(find.text('T = 1.12'), findsOneWidget);
        expect(find.text('Aktif'), findsOneWidget);
        expect(
          find.text('Canlı Karne Geri Beslemesi (Aktif)'),
          findsOneWidget,
        );
        expect(find.byType(LinearProgressIndicator), findsNothing);
        expect(
          find.text('Önce: 0.9845 -> Sonra: 0.9712'),
          findsOneWidget,
        );
      },
    );

    test(
      'Test 24: GÖREV-18 CouponModel, CouponBankrollModel, TrackRecord.couponBankroll ve fetchCoupons sözleşme/geri uyumluluk testi',
      () async {
        // 1. Eksik kupon verisinde eski bülten geriye dönük uyumluluğu
        final legacyBulletin = BulletinData.fromJson(const <String, dynamic>{
          'generated_at': '2026-11-28T12:00:00Z',
          'season': '2026-2027',
          'leagues': <dynamic>[],
        });
        expect(legacyBulletin.coupons.activeCoupons, isEmpty);
        expect(legacyBulletin.coupons.settledCoupons, isEmpty);
        expect(legacyBulletin.coupons.bankroll.initialBankroll, 1000.0);
        expect(legacyBulletin.coupons.bankroll.currentBankroll, 1000.0);
        expect(legacyBulletin.coupons.bankroll.formattedRoi, 'Bekleniyor');
        expect(legacyBulletin.trackRecord.couponBankroll.currentBankroll, 1000.0);

        // 2. Oran kaynağı rozetleri, EV ve MBS biçimlendirme
        final legIddaa = CouponLegModel.fromJson(const <String, dynamic>{
          'match_key': 'super-lig:2026-04-19:galatasaray-vs-fenerbahce',
          'league_id': 'super-lig',
          'league_name': 'Süper Lig',
          'home_team': 'Galatasaray',
          'away_team': 'Fenerbahçe',
          'kickoff_utc': '2026-04-19T16:00:00+00:00',
          'market': '1X2',
          'selection': 'MS 1',
          'selection_code': '1',
          'odds': 1.85,
          'model_prob': 0.582,
          'edge_ev': 0.0767,
          'mbs': 1,
          'odds_source': 'Iddaa-TR',
          'leg_status': 'PENDING',
        });
        expect(legIddaa.normalizedLeagueId, 'super_lig');
        expect(legIddaa.formattedOdds, 'Oran: 1.85');
        expect(legIddaa.formattedModelProb, 'Saf Model: %58.2');
        expect(legIddaa.formattedEv, 'EV: +%7.7');
        expect(legIddaa.mbsLabel, 'MBS 1');
        expect(legIddaa.oddsSourceLabelTr, 'Resmi İddaa');

        final legFallback = CouponLegModel.fromJson(const <String, dynamic>{
          'match_key': 'la-liga:2026-04-19:real-vs-barca',
          'league_id': 'la-liga',
          'league_name': 'La Liga',
          'home_team': 'Real Madrid',
          'away_team': 'Barcelona',
          'kickoff_utc': '2026-04-19T19:00:00+00:00',
          'market': 'OU25',
          'selection': '2.5 Üst',
          'selection_code': 'O2.5',
          'odds': 1.65,
          'model_prob': 0.587,
          'edge_ev': -0.0314,
          'mbs': 2,
          'odds_source': 'TheOddsAPI-Fallback',
          'leg_status': 'LOST',
          'actual_result': '1-0',
        });
        expect(legFallback.formattedEv, 'EV: -%3.1');
        expect(legFallback.oddsSourceLabelTr, 'Avrupa Yedeği');
        expect(legFallback.statusLabelTr, 'Kaybetti');

        expect(
          CouponModel.resolveOddsSourceLabel(
            'Iddaa-TR',
            <CouponLegModel>[legIddaa, legFallback],
          ),
          'Karma Kaynak',
        );

        // 3. couponsUrl, resolveCouponsUri ve fetchCoupons HTTP akışı
        expect(
          BulletinApiService.couponsUrl,
          'https://naziffarm4.github.io/futbol-skor-analiz/coupons.json',
        );
        final mockCouponsClient = MockClient((request) async {
          expect(request.url.path, '/futbol-skor-analiz/coupons.json');
          expect(request.url.queryParameters['_ts'], isNotEmpty);
          return http.Response.bytes(
            utf8.encode(
              jsonEncode(<String, dynamic>{
                'schema_version': 1,
                'model_version': 'dc-v4.1',
                'bankroll': <String, dynamic>{
                  'initial_bankroll': 1000.0,
                  'unit_stake': 100.0,
                  'current_bankroll': 1442.0,
                  'net_profit': 442.0,
                  'total_staked': 200.0,
                  'total_returned': 642.0,
                  'roi_pct': 221.0,
                  'won_coupons_count': 1,
                  'lost_coupons_count': 1,
                  'settled_coupons_count': 2,
                  'pending_coupons_count': 3,
                  'win_rate': 0.5,
                },
                'active_coupons': const <dynamic>[],
                'settled_coupons': const <dynamic>[],
              }),
            ),
            200,
            headers: const {'content-type': 'application/json; charset=utf-8'},
          );
        });
        final couponsSvc = BulletinApiService(client: mockCouponsClient);
        final fetchedCoupons = await couponsSvc.fetchCoupons();
        expect(fetchedCoupons.bankroll.formattedCurrentBankroll, '1.442 Puan');
        expect(fetchedCoupons.bankroll.formattedNetProfit, '+442 Puan');
        expect(fetchedCoupons.bankroll.formattedRoi, '+%221.0');
        expect(fetchedCoupons.bankroll.formattedWinRate, '%50.0');
      },
    );

    testWidgets(
      'Test 25: GÖREV-18 360x800 ekranda AppBar Kuponlar+Karne, CouponsScreen aktif/sonuçlanmış kuponlar ve Sanal Kasa sıfır taşmayla çizilir',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final payload = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        const bankrollMap = <String, dynamic>{
          'initial_bankroll': 1000.0,
          'unit_stake': 100.0,
          'current_bankroll': 1342.0,
          'net_profit': 342.0,
          'total_staked': 200.0,
          'total_returned': 542.0,
          'roi_pct': 171.0,
          'won_coupons_count': 1,
          'lost_coupons_count': 1,
          'settled_coupons_count': 2,
          'pending_coupons_count': 3,
          'win_rate': 0.5,
          'disclaimer':
              'Sanal Simülasyon (Paper-Trading) — Gerçek para içermez; modelin Türkiye İddaa kurallarıyla canlı sınama karnesidir.',
        };
        payload['track_record'] = <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc-v4.1',
          'pending_count': 36,
          'settled_count': 5,
          'coupon_bankroll': bankrollMap,
        };
        payload['coupons'] = <String, dynamic>{
          'schema_version': 1,
          'generated_at': '2026-04-17T07:00:00+00:00',
          'model_version': 'dc-v4.1',
          'disclaimer':
              'Sanal Simülasyon (Paper-Trading) — Gerçek para içermez; modelin Türkiye İddaa kurallarıyla canlı sınama karnesidir.',
          'bankroll': bankrollMap,
          'active_coupons': <Map<String, dynamic>>[
            <String, dynamic>{
              'coupon_id': '2026-W16:model_3fold',
              'coupon_type': 'model_3fold',
              'title': 'Banko / Dengeli Model Kuponu',
              'round_key': '2026-W16',
              'model_version': 'dc-v4.1',
              'frozen_at': '2026-04-17T07:00:00+00:00',
              'earliest_kickoff_utc': '2026-04-18T13:30:00+00:00',
              'status': 'PENDING',
              'mbs_required': 2,
              'legs_count': 3,
              'mbs_satisfied': true,
              'odds_source': 'Iddaa-TR',
              'stake': 100.0,
              'total_odds': 5.42,
              'combined_model_prob': 0.214,
              'combined_ev': 0.1599,
              'potential_return': 542.0,
              'net_profit': 0.0,
              'settled_at': null,
              'selections': <Map<String, dynamic>>[
                <String, dynamic>{
                  'match_key': 'super-lig:2026-04-19:galatasaray-vs-fenerbahce',
                  'league_id': 'super-lig',
                  'league_name': 'Süper Lig',
                  'home_team': 'Galatasaray',
                  'away_team': 'Fenerbahçe',
                  'kickoff_utc': '2026-04-19T16:00:00+00:00',
                  'market': '1X2',
                  'selection': 'MS 1',
                  'selection_code': '1',
                  'odds': 1.85,
                  'model_prob': 0.582,
                  'edge_ev': 0.0767,
                  'mbs': 1,
                  'odds_source': 'Iddaa-TR',
                  'leg_status': 'PENDING',
                  'actual_result': null,
                },
                <String, dynamic>{
                  'match_key': 'premier-league:2026-04-19:arsenal-vs-liverpool',
                  'league_id': 'premier-league',
                  'league_name': 'Premier League',
                  'home_team': 'Arsenal',
                  'away_team': 'Liverpool',
                  'kickoff_utc': '2026-04-19T15:30:00+00:00',
                  'market': 'OU25',
                  'selection': '2.5 Üst',
                  'selection_code': 'O2.5',
                  'odds': 1.72,
                  'model_prob': 0.610,
                  'edge_ev': 0.0492,
                  'mbs': 2,
                  'odds_source': 'Iddaa-TR',
                  'leg_status': 'PENDING',
                  'actual_result': null,
                },
              ],
            },
            <String, dynamic>{
              'coupon_id': '2026-W16:htft_surprise',
              'coupon_type': 'htft_surprise',
              'title': 'İY/MS Sürpriz Kuponu',
              'round_key': '2026-W16',
              'model_version': 'dc-v4.1',
              'frozen_at': '2026-04-17T07:00:00+00:00',
              'status': 'PENDING',
              'mbs_required': 2,
              'legs_count': 2,
              'mbs_satisfied': true,
              'odds_source': 'TheOddsAPI-Fallback',
              'stake': 100.0,
              'total_odds': 14.80,
              'combined_model_prob': 0.078,
              'combined_ev': 0.1544,
              'potential_return': 1480.0,
              'selections': <Map<String, dynamic>>[
                <String, dynamic>{
                  'match_key': 'ligue-1:2026-04-19:psg-vs-marseille',
                  'league_id': 'ligue-1',
                  'league_name': 'Ligue 1',
                  'home_team': 'Paris Saint-Germain',
                  'away_team': 'Marsilya',
                  'kickoff_utc': '2026-04-19T18:45:00+00:00',
                  'market': 'HTFT',
                  'selection': 'İY/MS X/1',
                  'selection_code': 'X/1',
                  'odds': 4.10,
                  'model_prob': 0.236,
                  'edge_ev': -0.0314,
                  'mbs': 2,
                  'odds_source': 'TheOddsAPI-Fallback',
                  'leg_status': 'PENDING',
                },
              ],
            },
          ],
          'settled_coupons': <Map<String, dynamic>>[
            <String, dynamic>{
              'coupon_id': '2026-W15:model_3fold',
              'coupon_type': 'model_3fold',
              'title': 'Banko / Dengeli Model Kuponu',
              'round_key': '2026-W15',
              'frozen_at': '2026-04-10T07:00:00+00:00',
              'settled_at': '2026-04-12T22:00:00+00:00',
              'status': 'WON',
              'mbs_required': 2,
              'legs_count': 2,
              'mbs_satisfied': true,
              'odds_source': 'Iddaa-TR',
              'stake': 100.0,
              'total_odds': 5.42,
              'combined_model_prob': 0.220,
              'combined_ev': 0.1924,
              'potential_return': 542.0,
              'net_profit': 442.0,
              'selections': <Map<String, dynamic>>[
                <String, dynamic>{
                  'match_key': 'super-lig:2026-04-12:besiktas-vs-trabzonspor',
                  'league_id': 'super-lig',
                  'league_name': 'Süper Lig',
                  'home_team': 'Beşiktaş',
                  'away_team': 'Trabzonspor',
                  'kickoff_utc': '2026-04-12T16:00:00+00:00',
                  'market': '1X2',
                  'selection': 'MS 1',
                  'selection_code': '1',
                  'odds': 2.10,
                  'model_prob': 0.510,
                  'edge_ev': 0.071,
                  'mbs': 2,
                  'odds_source': 'Iddaa-TR',
                  'leg_status': 'WON',
                  'actual_result': '2-1',
                },
              ],
            },
            <String, dynamic>{
              'coupon_id': '2026-W15:value_ev',
              'coupon_type': 'value_ev',
              'title': 'Değer (Pozitif EV) Kuponu',
              'round_key': '2026-W15',
              'frozen_at': '2026-04-10T07:00:00+00:00',
              'settled_at': '2026-04-12T22:00:00+00:00',
              'status': 'LOST',
              'mbs_required': 1,
              'legs_count': 1,
              'mbs_satisfied': true,
              'odds_source': 'Mixed',
              'stake': 100.0,
              'total_odds': 2.45,
              'combined_model_prob': 0.440,
              'combined_ev': 0.078,
              'potential_return': 245.0,
              'net_profit': -100.0,
              'selections': <Map<String, dynamic>>[
                <String, dynamic>{
                  'match_key': 'la-liga:2026-04-12:sevilla-vs-betis',
                  'league_id': 'la-liga',
                  'league_name': 'La Liga',
                  'home_team': 'Sevilla',
                  'away_team': 'Real Betis',
                  'kickoff_utc': '2026-04-12T19:00:00+00:00',
                  'market': 'BTTS',
                  'selection': 'KG Var',
                  'selection_code': 'BTTS_YES',
                  'odds': 2.45,
                  'model_prob': 0.440,
                  'edge_ev': 0.078,
                  'mbs': 1,
                  'odds_source': 'Iddaa-TR',
                  'leg_status': 'LOST',
                  'actual_result': '1-0',
                },
              ],
            },
          ],
        };

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // 1. HomeScreen AppBar'da hem Kuponlar hem Karne 360x800'de sıfır taşmayla görünür
        final couponsBtn = find.byKey(const ValueKey('open_coupons_button'));
        final trackBtn = find.byKey(const ValueKey('open_track_record_button'));
        expect(couponsBtn, findsOneWidget);
        expect(trackBtn, findsOneWidget);
        expect(find.text('Kuponlar'), findsOneWidget);
        expect(find.text('Karne'), findsOneWidget);

        // 2. Kuponlar ekranını aç ve tüm bileşenleri doğrula
        await tester.tap(couponsBtn);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.byType(CouponsScreen), findsOneWidget);
        expect(
          find.byKey(const ValueKey('coupons_disclaimer_banner')),
          findsOneWidget,
        );
        expect(
          find.textContaining('Sanal Simülasyon (Paper-Trading)'),
          findsOneWidget,
        );
        expect(find.text('1.000 Puan'), findsOneWidget);
        expect(find.text('1.342 Puan'), findsOneWidget);
        expect(find.text('+342 Puan'), findsOneWidget);
        expect(find.text('+%171.0'), findsOneWidget);

        // Aktif dondurulmuş kuponlar, MBS rozeti, kaynak rozetleri ve bacak detayları
        expect(find.text('Banko / Dengeli Model Kuponu'), findsWidgets);
        expect(find.text('İY/MS Sürpriz Kuponu'), findsOneWidget);
        expect(find.text('MBS 2 ✓'), findsWidgets);
        expect(find.text('Resmi İddaa'), findsWidgets);
        expect(find.text('Avrupa Yedeği'), findsOneWidget);
        expect(find.text('Karma Kaynak'), findsOneWidget);
        expect(find.textContaining('Maç öncesi donduruldu'), findsWidgets);
        expect(find.text('MS 1'), findsWidgets);
        expect(find.text('Oran: 1.85'), findsOneWidget);
        expect(find.text('Saf Model: %58.2'), findsOneWidget);
        expect(find.text('EV: +%7.7'), findsOneWidget);
        expect(find.text('EV: -%3.1'), findsOneWidget);
        expect(find.text('MBS 1 (Tek Maç)'), findsWidgets);
        expect(find.text('5.42'), findsWidgets);
        expect(find.text('100 Puan'), findsWidgets);
        expect(find.text('542 Puan'), findsWidgets);

        // Aşağı kaydırarak geçmiş sonuçlanmış kuponları (KAZANDI / KAYBETTİ) sıfır taşmayla doğrula
        final couponsScroll = find.byKey(const ValueKey('coupons_scroll'));
        await tester.drag(couponsScroll, const Offset(0, -750));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('KAZANDI'), findsOneWidget);
        expect(find.text('+442 Puan'), findsOneWidget);
        expect(find.text('KAYBETTİ'), findsOneWidget);
        expect(find.text('-100 Puan'), findsOneWidget);
        expect(find.text('Kazandı'), findsOneWidget);
        expect(find.text('Sonuç: 2-1'), findsOneWidget);
        expect(find.text('Kaybetti'), findsOneWidget);
        expect(find.text('Sonuç: 1-0'), findsOneWidget);

        // Yukarı kaydırıp Canlı Performans Karnesine geçişi ve Sanal Kasa kartını doğrula
        await tester.drag(couponsScroll, const Offset(0, 750));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.tap(
          find.byKey(const ValueKey('coupons_open_track_record_button')),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.byType(TrackRecordScreen), findsOneWidget);
        expect(
          find.byKey(const ValueKey('track_record_coupon_bankroll_card')),
          findsOneWidget,
        );
        expect(
          find.text('Sanal İddaa Kasası & Kupon Karnesi'),
          findsOneWidget,
        );
        expect(find.text('1.342 Puan'), findsOneWidget);
        expect(find.text('+%171.0'), findsOneWidget);
      },
    );

    testWidgets(
      'Test 26: GÖREV-18 360x800 ekranda boş kupon durumları ve Bekleniyor %ROI kartı sıfır taşmayla çizilir',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: const CouponsScreen(
              coupons: CouponsPayloadModel.empty(),
              isOfflineCache: true,
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('Çevrimdışı Önbellek'), findsOneWidget);
        expect(find.text('Bekleniyor'), findsOneWidget);
        expect(
          find.byKey(const ValueKey('active_coupons_empty_card')),
          findsOneWidget,
        );
        expect(
          find.text(
            'Bu hafta için henüz dondurulmuş aktif sanal kupon bulunmuyor.',
          ),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('settled_coupons_empty_card')),
          findsOneWidget,
        );
        expect(
          find.text(
            'Tüm bacakları tamamlanan kuponlar otomatik olarak burada sonuçlandırılır.',
          ),
          findsOneWidget,
        );
      },
    );
  });

  group('GÖREV-19 Terimler Sözlüğü & Bilgi İpuçları', () {
    test(
      'Test 27: GÖREV-19 Glossary verisi: 21 terim, dolu tanım/örnek, findTerm ve Türkçe arama',
      () {
        expect(kGlossaryTerms, hasLength(21));
        for (final term in kGlossaryTerms) {
          expect(term.code, isNotEmpty);
          expect(term.title, isNotEmpty);
          expect(term.definition, isNotEmpty);
          expect(term.example, isNotEmpty);
          expect(GlossaryCategory.values, contains(term.category));
        }

        final ev = findTerm('EV');
        expect(ev, isNotNull);
        expect(ev!.definition, isNotEmpty);
        expect(ev.example, isNotEmpty);
        expect(ev.title, 'EV (Beklenen Değer)');

        final mbsResults = searchGlossaryTerms('mbs');
        expect(mbsResults.map((t) => t.code), contains('MBS'));

        final kaleciResults = searchGlossaryTerms('KALECİ');
        expect(kaleciResults.map((t) => t.code), contains('GK'));

        // 'İY/MS' gösterim etiketiyle de terim bulunmalıdır (title eşleşmesi).
        expect(findTerm('İY/MS')?.code, 'IYMS');
      },
    );

    testWidgets(
      'Test 28: GÖREV-19 360x800\'de Home sözlük sheet\'i: arama (ROI filtresi), kategori chip filtresi ve MBS/EV/ROI/RPS/İY-MS tanım kartları',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final service = _createSuccessService(realBulletinBytes);
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.tap(
          find.byKey(const ValueKey('open_glossary_button')),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byKey(const ValueKey('glossary_sheet')), findsOneWidget);
        expect(
          find.byKey(const ValueKey('glossary_search_field')),
          findsOneWidget,
        );
        expect(find.byKey(const ValueKey('glossary_list')), findsOneWidget);

        // 1. Arama filtresi: 'ROI' yalnızca ROI terimini bırakır
        await tester.enterText(
          find.byKey(const ValueKey('glossary_search_field')),
          'ROI',
        );
        await tester.pump();
        expect(find.text('ROI (Sanal Kasa Getiri Yüzdesi)'), findsOneWidget);
        expect(find.text('MBS (Minimum Bahis Sayısı)'), findsNothing);
        expect(tester.takeException(), isNull);
        await tester.enterText(
          find.byKey(const ValueKey('glossary_search_field')),
          '',
        );
        await tester.pump();

        // 2. Kategori chip filtresi: 'Karne & Model' filtresi çalışır
        final karneChip = find.text('Karne & Model');
        await tester.ensureVisible(karneChip);
        await tester.pumpAndSettle();
        await tester.tap(karneChip);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        final glossaryScrollable = find
            .descendant(
              of: find.byKey(const ValueKey('glossary_list')),
              matching: find.byType(Scrollable),
            )
            .first;
        final rpsFinder = find.text('RPS (Sıralı Olasılık Hatası)');
        await tester.scrollUntilVisible(
          rpsFinder,
          100,
          scrollable: glossaryScrollable,
        );
        expect(rpsFinder, findsOneWidget);
        expect(find.text('MBS (Minimum Bahis Sayısı)'), findsNothing);
        await tester.pumpAndSettle();

        // Filtreyi sıfırla
        final tumuChip = find.text('Tümü');
        await tester.ensureVisible(tumuChip);
        await tester.pumpAndSettle();
        await tester.tap(tumuChip);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // 3. Tanım kartları: arama -> tile'a tap -> tanım metni + Örnek
        const termChecks = <(String, String, String)>[
          (
            'MBS',
            'MBS (Minimum Bahis Sayısı)',
            'en az maç sayısını belirleyen',
          ),
          ('EV', 'EV (Beklenen Değer)', 'uzun vadeli getiridir'),
          (
            'ROI',
            'ROI (Sanal Kasa Getiri Yüzdesi)',
            'yüzde kaç getiri sağladığını',
          ),
          ('RPS', 'RPS (Sıralı Olasılık Hatası)', 'kadar iyi öngörüyorsa'),
          ('IYMS', 'İY/MS (İlk Yarı / Maç Sonu)', '9 senaryolu pazar'),
        ];
        for (final (query, title, definitionSnippet) in termChecks) {
          await tester.enterText(
            find.byKey(const ValueKey('glossary_search_field')),
            query,
          );
          await tester.pump();
          expect(
            find.text(title),
            findsOneWidget,
            reason: 'Arama "$query" başlığı bulmalı: $title',
          );
          await tester.tap(find.text(title));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          expect(
            find.byKey(ValueKey('term_help_sheet_$query')),
            findsOneWidget,
            reason: 'Terim kartı açılmalı: $query',
          );
          expect(
            find.textContaining(definitionSnippet),
            findsOneWidget,
            reason: 'Tanım metni görünmeli: $query',
          );
          expect(find.textContaining('Örnek: '), findsWidgets);
          // Listeye geri dön
          await tester.tap(find.text('Listeye Dön'));
          await tester.pumpAndSettle();
        }
      },
    );

    testWidgets(
      'Test 29: GÖREV-19 360x800\'de CouponsScreen term_badge_EV ipucu sheet\'i ve açık sözlükle sıfır taşma',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final payload = jsonDecode(realBulletinRaw) as Map<String, dynamic>;
        const bankrollMap = <String, dynamic>{
          'initial_bankroll': 1000.0,
          'unit_stake': 100.0,
          'current_bankroll': 1100.0,
          'net_profit': 100.0,
          'total_staked': 100.0,
          'total_returned': 200.0,
          'roi_pct': 100.0,
          'won_coupons_count': 1,
          'lost_coupons_count': 0,
          'settled_coupons_count': 1,
          'pending_coupons_count': 1,
          'win_rate': 1.0,
        };
        payload['coupons'] = <String, dynamic>{
          'schema_version': 1,
          'generated_at': '2026-04-17T07:00:00+00:00',
          'model_version': 'dc-v4.1',
          'disclaimer': 'Sanal Simülasyon (Paper-Trading) — Gerçek para içermez.',
          'bankroll': bankrollMap,
          'active_coupons': <Map<String, dynamic>>[
            <String, dynamic>{
              'coupon_id': '2026-W16:model_single',
              'coupon_type': 'model_3fold',
              'title': 'Banko / Dengeli Model Kuponu',
              'round_key': '2026-W16',
              'model_version': 'dc-v4.1',
              'frozen_at': '2026-04-17T07:00:00+00:00',
              'status': 'PENDING',
              'mbs_required': 1,
              'legs_count': 1,
              'mbs_satisfied': true,
              'odds_source': 'Iddaa-TR',
              'stake': 100.0,
              'total_odds': 1.85,
              'combined_model_prob': 0.582,
              'combined_ev': 0.0767,
              'potential_return': 185.0,
              'selections': <Map<String, dynamic>>[
                <String, dynamic>{
                  'match_key': 'super-lig:2026-04-19:gs-vs-fb',
                  'league_id': 'super-lig',
                  'league_name': 'Süper Lig',
                  'home_team': 'Galatasaray',
                  'away_team': 'Fenerbahçe',
                  'kickoff_utc': '2026-04-19T16:00:00+00:00',
                  'market': '1X2',
                  'selection': 'MS 1',
                  'selection_code': '1',
                  'odds': 1.85,
                  'model_prob': 0.582,
                  'edge_ev': 0.0767,
                  'mbs': 1,
                  'odds_source': 'Iddaa-TR',
                  'leg_status': 'PENDING',
                  'actual_result': null,
                },
              ],
            },
          ],
          'settled_coupons': const <dynamic>[],
        };

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.tap(find.byKey(const ValueKey('open_coupons_button')));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(CouponsScreen), findsOneWidget);
        expect(find.text('EV: +%7.7'), findsWidgets);

        // term_badge_EV -> term_help_sheet_EV açılır ve tanım görünür
        final evBadge = find.byKey(const ValueKey('term_badge_EV')).first;
        await tester.ensureVisible(evBadge);
        await tester.pumpAndSettle();
        await tester.tap(evBadge);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('term_help_sheet_EV')),
          findsOneWidget,
        );
        expect(find.textContaining('uzun vadeli getiridir'), findsOneWidget);
        await tester.tap(find.byIcon(Icons.close_rounded));
        await tester.pumpAndSettle();
        expect(
          find.byKey(const ValueKey('term_help_sheet_EV')),
          findsNothing,
        );

        // 360x800'de sözlük sheet'i açıkken sıfır taşma
        await tester.tap(
          find.byKey(const ValueKey('open_glossary_button')),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byKey(const ValueKey('glossary_sheet')), findsOneWidget);
      },
    );

    testWidgets(
      'Test 30: GÖREV-19 MatchDetail InjuriesList pos_badge_FW -> term_help_sheet_FW ipucu 360x800\'de taşmasız',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final match = MatchModel.fromJson(const <String, dynamic>{
          'id': 501,
          'league_id': 'super_lig',
          'round': 14,
          'match_date': '2026-11-29T17:00:00Z',
          'status': 'SCHEDULED',
          'home_team': <String, dynamic>{
            'id': 1,
            'name': 'Galatasaray',
            'short_name': 'GS',
          },
          'away_team': <String, dynamic>{
            'id': 2,
            'name': 'Fenerbahçe',
            'short_name': 'FB',
          },
          'prediction': <String, dynamic>{
            'id': 501,
            'match_id': 501,
            'predicted_ht_home_score': 1,
            'predicted_ht_away_score': 0,
            'predicted_home_score': 2,
            'predicted_away_score': 1,
            'ht_ft_prediction': '1/1',
            'confidence_rate': 0.58,
            'top_scores_json': <Map<String, dynamic>>[
              <String, dynamic>{'score': '2-1', 'prob': 0.145},
              <String, dynamic>{'score': '1-0', 'prob': 0.118},
              <String, dynamic>{'score': '1-1', 'prob': 0.105},
            ],
          },
          'team_analysis': <String, dynamic>{
            'id': 501,
            'match_id': 501,
            'match_overview_text': 'Ev sahibi üstün.',
            'ht_ft_reasoning_text':
                'İlk yarı baskısı 1/1 senaryosunu destekliyor.',
            'home_analysis_text': 'Ev sahibi baskı yüksek.',
            'away_analysis_text': 'Deplasman geçiş arıyor.',
            'home_offense_rating': 74.0,
            'home_defense_rating': 69.0,
            'away_offense_rating': 68.0,
            'away_defense_rating': 65.0,
          },
          'home_injuries': <Map<String, dynamic>>[
            <String, dynamic>{
              'id': 10,
              'team_id': 1,
              'player_name': 'Mauro Icardi',
              'position': 'FW',
              'reason': 'Çapraz bağ yırtığı',
              'return_date': '2027-03-01',
              'impact_level': 'HIGH',
            },
          ],
          'away_injuries': <dynamic>[],
        });
        final league = LeagueModel.fromJson(const <String, dynamic>{
          'id': 'super_lig',
          'name': 'Süper Lig',
          'country': 'Turkey',
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: MatchDetailScreen(match: match, league: league),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final fwBadge = find.byKey(const ValueKey('pos_badge_FW'));
        await tester.ensureVisible(fwBadge);
        await tester.pumpAndSettle();
        await tester.tap(fwBadge);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('term_help_sheet_FW')),
          findsOneWidget,
        );
        expect(find.textContaining('golü atan oyuncu'), findsOneWidget);
      },
    );

    testWidgets(
      'Test 31: GÖREV-19 TrackRecord term_badge_RPS ipucu sheet\'i ve açık sözlükle 360x800 sıfır taşma',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final record = TrackRecordModel.fromJson(const <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'pending_count': 28,
          'settled_count': 8,
          'overall_metrics': <String, dynamic>{
            'matches_count': 8,
            'ht_matches_count': 7,
            'hit_1x2_count': 5,
            'hit_1x2_rate': 0.625,
            'rps_1x2': 0.1891,
            'brier_1x2': 0.5522,
            'log_loss_1x2': 0.9620,
            'hit_over25_count': 5,
            'hit_over25_rate': 0.6250,
          },
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: record),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('track_record_metrics_card')),
          findsOneWidget,
        );

        final rpsBadge = find.byKey(const ValueKey('term_badge_RPS'));
        await tester.ensureVisible(rpsBadge);
        await tester.pumpAndSettle();
        await tester.tap(rpsBadge);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('term_help_sheet_RPS')),
          findsOneWidget,
        );
        expect(
          find.textContaining('kadar iyi öngörüyorsa'),
          findsOneWidget,
        );
        await tester.tap(find.byIcon(Icons.close_rounded));
        await tester.pumpAndSettle();

        // Karne ekranının AppBar sözlük butonu ile açık sözlük: sıfır taşma
        await tester.tap(
          find.byKey(const ValueKey('open_glossary_button')),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byKey(const ValueKey('glossary_sheet')), findsOneWidget);
      },
    );

    test(
      'Test 32: GÖREV-19-REPAIR Sözlük TEMP matematiksel yönü (w_i = p_i^(1/T)) ve 9 Türkçe düzeltmesi regresyon testi',
      () {
        final temp = findTerm('TEMP')!;
        expect(temp.definition, contains('w_i = p_i^(1/T)'));
        expect(temp.definition, contains('T = 1.00 nötrdür'));
        expect(temp.definition, contains('T > 1.00 aşırı özgüveni yumuşatır'));
        expect(
          temp.definition,
          contains('T < 1.00 temkinliliği giderip olasılıkları keskinleştirir'),
        );
        expect(
          temp.example,
          contains('T = 1.10 iken %60 model olasılığı yumuşatılarak ~%57\'ye iner'),
        );
        expect(
          temp.example,
          contains('T = 0.90 iken keskinleşerek ~%63\'e çıkar'),
        );

        // Hatalı/uydurma ifadelerin hiçbir terimde kalmadığını doğrula
        const bannedSubstrings = <String>[
          'karo',
          'hucum',
          'baraj puanı',
          'baraj puanını',
          "30'dan biterse",
          'yatırdığın puanın verimlidir',
          'fiyatlı bir tahmindir',
          'büyük çarpıtma',
        ];
        for (final term in kGlossaryTerms) {
          final combined = trLowercase(
            '${term.title} ${term.definition} ${term.example} ${term.searchText}',
          );
          for (final banned in bannedSubstrings) {
            expect(
              combined.contains(trLowercase(banned)),
              isFalse,
              reason: '${term.code} içinde yasaklı ifade bulundu: "$banned"',
            );
          }
        }

        // Doğru Türkçe ifadeleri doğrula
        expect(
          findTerm('MBS')!.example,
          contains('en az 3 farklı maç içermesi gerekir'),
        );
        expect(
          findTerm('CLARITY')!.definition,
          contains('ortada / 3 ihtimalli / belirsiz'),
        );
        expect(findTerm('DEF')!.definition, contains('stoper'));
        expect(findTerm('DEF')!.example, contains('stoper'));
        expect(findTerm('MID')!.definition, contains('hücuma'));
        expect(findTerm('DCMLE')!.definition, contains('hücum'));
        expect(findTerm('ROLE')!.example, contains('büyük etki'));
        expect(findTerm('VALUE')!.example, contains('avantajlı (değerli)'));
        expect(
          findTerm('BRIER')!.example,
          contains("ama beklenen sonuç gelmezse ceza 0.49'a çıkar"),
        );
      },
    );

    testWidgets(
      'Test 33: GÖREV-19-REPAIR 360x800 TrackRecordScreen O25 rozeti, Tuttu/Yattı, Log-Loss, ΔRPS yorumu ve Ana Tahmin kartları sıfır taşmayla çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final record = TrackRecordModel.fromJson(const <String, dynamic>{
          'schema_version': 1,
          'model_version': 'dc_mle_v4_pure',
          'pending_count': 36,
          'settled_count': 7,
          'ht_settled_count': 7,
          'overall_metrics': <String, dynamic>{
            'matches_count': 7,
            'ht_matches_count': 7,
            'hit_1x2_count': 4,
            'hit_1x2_rate': 0.5714,
            'rps_1x2': 0.2140,
            'brier_1x2': 0.5810,
            'log_loss_1x2': 0.9920,
            'hit_over25_count': 5,
            'hit_over25_rate': 0.7143,
            'brier_over25': 0.2050,
            'hit_btts_count': 4,
            'hit_btts_rate': 0.5714,
            'hit_ht_ft_top1_count': 2,
            'hit_ht_ft_top1_rate': 0.2857,
            'hit_ht_ft_top3_count': 4,
            'hit_ht_ft_top3_rate': 0.5714,
            'log_loss_ht_ft': 2.0410,
            'exact_score_count': 1,
            'exact_score_rate': 0.1429,
          },
          'vs_market_metrics': <String, dynamic>{
            'matches_count': 3,
            'model_rps_1x2': 0.3120,
            'market_rps_1x2': 0.1758,
            'rps_delta': 0.1362,
            'model_log_loss_1x2': 1.0450,
            'market_log_loss_1x2': 0.8920,
            'model_hit_1x2_rate': 0.3333,
            'market_hit_1x2_rate': 0.6667,
          },
          'recent_settled': <Map<String, dynamic>>[
            <String, dynamic>{
              'match_key': 'ligue_1|2026-2027|angers|lens|2026-11-28',
              'league_id': 'ligue_1',
              'league_name': 'Ligue 1',
              'round': 14,
              'kickoff_utc': '2026-11-28T16:00:00+00:00',
              'home_team': 'Angers',
              'away_team': 'Lens',
              'predicted_score': '1-1',
              'actual_score': '2-5',
              'predicted_ht_ft': 'X/2',
              'actual_ht_ft': 'X/2',
              'predicted_1x2': '2',
              'actual_1x2': '2',
              'p_home': 0.28,
              'p_draw': 0.30,
              'p_away': 0.42,
              'p_over25': 0.61,
              'hit_1x2': true,
              'hit_over25': true,
              'hit_ht_ft_top1': true,
              'hit_ht_ft_top3': true,
              'rps_1x2': 0.1682,
            },
            <String, dynamic>{
              'match_key': 'premier_league|2026-2027|ipswich|villa|2026-11-28',
              'league_id': 'premier_league',
              'league_name': 'Premier League',
              'round': 14,
              'kickoff_utc': '2026-11-28T15:00:00+00:00',
              'home_team': 'Ipswich',
              'away_team': 'Aston Villa',
              'predicted_score': '1-1',
              'actual_score': '2-2',
              'predicted_ht_ft': 'X/1',
              'actual_ht_ft': '1/X',
              'predicted_1x2': '1',
              'actual_1x2': 'X',
              'p_home': 0.50,
              'p_draw': 0.27,
              'p_away': 0.23,
              'p_over25': 0.41,
              'hit_1x2': false,
              'hit_over25': false,
              'hit_ht_ft_top1': false,
              'hit_ht_ft_top3': false,
              'rps_1x2': 0.2764,
            },
          ],
        });

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: record),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // 1. Kupon Dağılımı: "0 Tuttu / 0 Yattı" görünür, "0K / 0Kyb" görünmez
        expect(find.text('0 Tuttu / 0 Yattı'), findsOneWidget);
        expect(find.textContaining('0Kyb'), findsNothing);

        // 2. Log-Loss açık yazılır ("LL " kısaltması görünmez) ve İY/MS Top-3 alt bilgisi net yazılır
        expect(find.textContaining('Log-Loss 0.99'), findsOneWidget);
        expect(find.text('4/7 ilk 3 aday içinde'), findsOneWidget);
        expect(find.textContaining('• LL '), findsNothing);

        // 3. "2.5 Üst/Alt İsabet" rozeti term_help_sheet_O25 açar (BRIER değil!)
        final o25Badge = find.byKey(const ValueKey('term_badge_O25'));
        await tester.ensureVisible(o25Badge);
        await tester.pumpAndSettle();
        await tester.tap(o25Badge);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.byKey(const ValueKey('term_help_sheet_O25')),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('term_help_sheet_BRIER')),
          findsNothing,
        );
        await tester.tap(find.byIcon(Icons.close_rounded));
        await tester.pumpAndSettle();

        // MS1X2, IYMS (Top-1 & Top-3) ve RPS (1X2 RPS & Saf Model RPS) rozetleri mevcut
        expect(
          find.byKey(const ValueKey('term_badge_MS1X2')),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('term_badge_IYMS')),
          findsNWidgets(2),
        );
        expect(
          find.byKey(const ValueKey('term_badge_RPS')),
          findsNWidgets(2),
        );

        // 4. Saf Model vs Piyasa: ΔRPS yorum satırı ("Düşük RPS daha iyidir — Piyasa önde")
        final scroll = find.byKey(const ValueKey('track_record_scroll'));
        await tester.drag(scroll, const Offset(0, -450));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(
          find.text('Düşük RPS daha iyidir — Piyasa önde'),
          findsOneWidget,
        );
        expect(find.textContaining('Log-Loss 1.045'), findsOneWidget);
        expect(find.textContaining('Log-Loss 0.892'), findsOneWidget);

        // 5. Sonuçlanan maç kartları: Ana Tahmin: MS + yüzdeler + açık 2.5 Üst / 2.5 Alt rozetleri
        await tester.drag(scroll, const Offset(0, -650));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Ana Tahmin: MS 2 (%42)'), findsOneWidget);
        expect(find.text('En Olası Skor: 1-1 • İY/MS: X/2'), findsOneWidget);
        expect(find.text('Gerçek: 2-5 (MS 2)'), findsOneWidget);
        expect(find.text('İY/MS: X/2'), findsOneWidget);
        expect(find.text('✓ 2.5 Üst'), findsOneWidget);

        expect(find.text('Ana Tahmin: MS 1 (%50)'), findsOneWidget);
        expect(find.text('En Olası Skor: 1-1 • İY/MS: X/1'), findsOneWidget);
        expect(find.text('Gerçek: 2-2 (MS X)'), findsOneWidget);
        expect(find.text('İY/MS: 1/X'), findsOneWidget);
        expect(find.text('✗ 2.5 Alt'), findsOneWidget);

        expect(find.text('✓ 2.5 Üst/Alt'), findsNothing);
        expect(find.text('✗ 2.5 Üst/Alt'), findsNothing);
      },
    );

    testWidgets(
      'Test 34: GÖREV-20 360x800 dürüst karne rozetleri (kaçan İY/MS asla yeşil ✓ almaz, İlk 3 adaydaydı nötr bilgi rozeti ve açık KG Var/Yok) sıfır taşmayla çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        // Model geri uyumluluk ve p_btts_yes / top_ht_ft_codes JSON sözleşmesi
        final parsedFromJson = SettledMatchItem.fromJson(const <String, dynamic>{
          'match_key': 'premier_league|2026-2027|manutd|brentford|2026-11-28',
          'league_id': 'premier_league',
          'league_name': 'Premier League',
          'season': '2026-2027',
          'round': 14,
          'kickoff_utc': '2026-11-28T15:00:00+00:00',
          'frozen_at': '2026-11-27T12:00:00+00:00',
          'settled_at': '2026-11-28T17:10:00+00:00',
          'home_team': 'Manchester United',
          'away_team': 'Brentford',
          'predicted_score': '2-1',
          'actual_score': '0-4',
          'predicted_ht_ft': '1/1',
          'actual_ht_ft': '2/2',
          'predicted_1x2': '1',
          'actual_1x2': '2',
          'p_home': 0.45,
          'p_draw': 0.25,
          'p_away': 0.30,
          'p_over25': 0.58,
          'p_btts_yes': 0.56,
          'top_ht_ft_codes': <dynamic>[' 1/1 ', '2/2', '', null, 'X/1'],
          'hit_1x2': false,
          'hit_over25': true,
          'hit_btts': false,
          'hit_ht_ft_top1': false,
          'hit_ht_ft_top3': true,
          'rps_1x2': 0.3125,
        });
        expect(parsedFromJson.pBttsYes, closeTo(0.56, 1e-9));
        expect(parsedFromJson.topHtFtCodes, const <String>['1/1', '2/2', 'X/1']);

        final legacyItem = SettledMatchItem.fromJson(const <String, dynamic>{
          'match_key': 'legacy',
          'league_id': 'super_lig',
          'league_name': 'Süper Lig',
          'season': '2026-2027',
          'round': 1,
          'top_ht_ft_codes': 'bozuk',
        });
        expect(legacyItem.pBttsYes, isNull);
        expect(legacyItem.topHtFtCodes, isEmpty);

        // Senaryo 1: Gerçek hata vakası (Manchester United vs Brentford: 1/1 tahmini yattı, gerçek 2/2, Top-3 içinde)
        const missedTop3Item = SettledMatchItem(
          matchKey: 'premier_league|2026-2027|manutd|brentford|2026-11-28',
          leagueId: 'premier_league',
          leagueName: 'Premier League',
          season: '2026-2027',
          round: 14,
          kickoffUtc: '2026-11-28T15:00:00+00:00',
          frozenAt: '2026-11-27T12:00:00+00:00',
          settledAt: '2026-11-28T17:10:00+00:00',
          homeTeam: 'Manchester United',
          awayTeam: 'Brentford',
          predictedScore: '2-1',
          actualScore: '0-4',
          predictedHtFt: '1/1',
          actualHtFt: '2/2',
          predicted1x2: '1',
          actual1x2: '2',
          pHome: 0.45,
          pDraw: 0.25,
          pAway: 0.30,
          pOver25: 0.58,
          pBttsYes: 0.56,
          hit1x2: false,
          hitOver25: true,
          hitBtts: false,
          hitHtFtTop1: false,
          hitHtFtTop3: true,
          topHtFtCodes: <String>['1/1', '2/2', 'X/1'],
          rps1x2: 0.3125,
        );

        final missedRecord = TrackRecordModel(
          settledCount: 1,
          htSettledCount: 1,
          overallMetrics: const TrackRecordMetrics(
            matchesCount: 1,
            htMatchesCount: 1,
            hitHtFtTop1Count: 0,
            hitHtFtTop1Rate: 0.0,
            hitHtFtTop3Count: 1,
            hitHtFtTop3Rate: 1.0,
          ),
          recentSettled: const <SettledMatchItem>[missedTop3Item],
        );

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: missedRecord),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('1/1 ilk 3 aday içinde'), findsOneWidget);

        await tester.ensureVisible(find.text('Manchester United vs Brentford'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Kaçan ana İY/MS tahmini KIRMIZI ✗ İY/MS olmalı, asla yeşil ✓ almamalı!
        final missedHtFtFinder = find.text('✗ İY/MS');
        expect(missedHtFtFinder, findsOneWidget);
        final missedHtFtText = tester.widget<Text>(missedHtFtFinder);
        expect(missedHtFtText.style?.color, AppColors.coralRed);
        expect(missedHtFtText.style?.color, isNot(AppColors.neonGreen));

        // Yanında ayrı nötr bilgi rozeti "İlk 3 adaydaydı" yer almalı (yeşil veya kırmızı değil!)
        final top3InfoFinder = find.text('İlk 3 adaydaydı');
        expect(top3InfoFinder, findsOneWidget);
        final top3InfoText = tester.widget<Text>(top3InfoFinder);
        expect(top3InfoText.style?.color, isNot(AppColors.neonGreen));
        expect(top3InfoText.style?.color, isNot(AppColors.coralRed));
        expect(top3InfoText.style?.color, AppColors.textSecondary);

        // Yanıltıcı yeşil Top-3 rozeti kesinlikle yok!
        expect(find.text('✓ İY/MS Top-3'), findsNothing);
        expect(find.textContaining('✓ İY/MS'), findsNothing);

        // Açık KG rozeti: pBttsYes=0.56 >= 0.5 ve hitBtts=false -> "✗ KG Var"
        final missedBttsFinder = find.text('✗ KG Var');
        expect(missedBttsFinder, findsOneWidget);
        expect(
          tester.widget<Text>(missedBttsFinder).style?.color,
          AppColors.coralRed,
        );

        // Senaryo 2: Top-1 tutan İY/MS (hitHtFtTop1: true) ve tutan KG Yok (pBttsYes: 0.42, hitBtts: true)
        const hitTop1Item = SettledMatchItem(
          matchKey: 'la_liga|2026-2027|madrid|getafe|2026-11-28',
          leagueId: 'la_liga',
          leagueName: 'La Liga',
          season: '2026-2027',
          round: 14,
          kickoffUtc: '2026-11-28T18:00:00+00:00',
          frozenAt: '2026-11-27T12:00:00+00:00',
          settledAt: '2026-11-28T20:10:00+00:00',
          homeTeam: 'Real Madrid',
          awayTeam: 'Getafe',
          predictedScore: '2-0',
          actualScore: '2-0',
          predictedHtFt: '1/1',
          actualHtFt: '1/1',
          predicted1x2: '1',
          actual1x2: '1',
          pHome: 0.68,
          pDraw: 0.20,
          pAway: 0.12,
          pOver25: 0.48,
          pBttsYes: 0.42,
          hit1x2: true,
          hitOver25: true,
          hitBtts: true,
          hitHtFtTop1: true,
          hitHtFtTop3: true,
          topHtFtCodes: <String>['1/1', 'X/1', 'X/X'],
          hitExactScore: true,
          rps1x2: 0.0584,
        );

        final hitRecord = TrackRecordModel(
          settledCount: 1,
          htSettledCount: 1,
          overallMetrics: const TrackRecordMetrics(
            matchesCount: 1,
            htMatchesCount: 1,
            hitHtFtTop1Count: 1,
            hitHtFtTop1Rate: 1.0,
            hitHtFtTop3Count: 1,
            hitHtFtTop3Rate: 1.0,
          ),
          recentSettled: const <SettledMatchItem>[hitTop1Item],
        );

        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: TrackRecordScreen(trackRecord: hitRecord),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await tester.ensureVisible(find.text('Real Madrid vs Getafe'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final hitHtFtFinder = find.text('✓ İY/MS');
        expect(hitHtFtFinder, findsOneWidget);
        expect(
          tester.widget<Text>(hitHtFtFinder).style?.color,
          AppColors.neonGreen,
        );
        expect(find.text('İlk 3 adaydaydı'), findsNothing);

        final hitBttsFinder = find.text('✓ KG Yok');
        expect(hitBttsFinder, findsOneWidget);
        expect(
          tester.widget<Text>(hitBttsFinder).style?.color,
          AppColors.neonGreen,
        );
      },
    );

    testWidgets(
      'Test 35: GÖREV-20-REPAIR 360x800 Celta Vigo vs Villarreal ayrışma senaryosunda MatchCard ve MatchDetailScreen sıfır İY/MS çelişkisi ve şeffaf matris notlarıyla çizilir',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final divergentMatch = MatchModel.fromJson(const <String, dynamic>{
          'id': 2035,
          'league_id': 'la_liga',
          'round': 14,
          'match_date': '2026-11-29T20:00:00Z',
          'status': 'SCHEDULED',
          'home_team': <String, dynamic>{
            'id': 351,
            'name': 'Celta Vigo',
            'short_name': 'CEL',
          },
          'away_team': <String, dynamic>{
            'id': 352,
            'name': 'Villarreal',
            'short_name': 'VIL',
          },
          'prediction': <String, dynamic>{
            'id': 2035,
            'match_id': 2035,
            'predicted_ht_home_score': 0,
            'predicted_ht_away_score': 1,
            'predicted_home_score': 0,
            'predicted_away_score': 1,
            'ht_ft_prediction': '2/2',
            'p_home': 0.329,
            'p_draw': 0.324,
            'p_away': 0.347,
            'p_over25': 0.44,
            'p_under25': 0.56,
            'p_btts_yes': 0.49,
            'p_btts_no': 0.51,
            'confidence_rate': 0.38,
            'top_scores_json': <Map<String, dynamic>>[
              <String, dynamic>{'score': '1-1', 'prob': 0.124},
              <String, dynamic>{'score': '0-1', 'prob': 0.108},
              <String, dynamic>{'score': '1-0', 'prob': 0.102},
            ],
            'top_ht_ft_json': <Map<String, dynamic>>[
              <String, dynamic>{
                'code': 'X/X',
                'label': 'Beraberlik / Beraberlik',
                'prob': 0.226,
              },
              <String, dynamic>{
                'code': '2/2',
                'label': 'Deplasman / Deplasman',
                'prob': 0.182,
              },
              <String, dynamic>{
                'code': '1/1',
                'label': 'Ev / Ev',
                'prob': 0.175,
              },
            ],
            'all_ht_ft_json': <Map<String, dynamic>>[
              <String, dynamic>{
                'code': 'X/X',
                'label': 'Beraberlik / Beraberlik',
                'prob': 0.226,
              },
              <String, dynamic>{
                'code': '2/2',
                'label': 'Deplasman / Deplasman',
                'prob': 0.182,
              },
              <String, dynamic>{
                'code': '1/1',
                'label': 'Ev / Ev',
                'prob': 0.175,
              },
              <String, dynamic>{
                'code': 'X/2',
                'label': 'Beraberlik / Deplasman',
                'prob': 0.125,
              },
              <String, dynamic>{
                'code': 'X/1',
                'label': 'Beraberlik / Ev',
                'prob': 0.118,
              },
              <String, dynamic>{
                'code': '1/X',
                'label': 'Ev / Beraberlik',
                'prob': 0.052,
              },
              <String, dynamic>{
                'code': '2/X',
                'label': 'Deplasman / Beraberlik',
                'prob': 0.046,
              },
              <String, dynamic>{
                'code': '1/2',
                'label': 'Ev / Deplasman',
                'prob': 0.040,
              },
              <String, dynamic>{
                'code': '2/1',
                'label': 'Deplasman / Ev',
                'prob': 0.036,
              },
            ],
          },
          'team_analysis': <String, dynamic>{
            'id': 2035,
            'match_id': 2035,
            'match_overview_text':
                'Deplasman ekibinin geçiş verimliliği MS 2 ve 0-1 yönünü öne çıkarıyor.',
            'ht_ft_reasoning_text':
                'İlk yarıdan itibaren kontrollü deplasman üstünlüğü 2/2 senaryosunu destekliyor.',
            'home_analysis_text': 'Celta Vigo set hücumunda zorlanıyor.',
            'away_analysis_text': 'Villarreal savunma arkası koşularla etkili.',
            'home_offense_rating': 64.0,
            'home_defense_rating': 63.0,
            'away_offense_rating': 69.0,
            'away_defense_rating': 67.0,
          },
          'home_injuries': <dynamic>[],
          'away_injuries': <dynamic>[],
        });
        final league = LeagueModel.fromJson(const <String, dynamic>{
          'id': 'la_liga',
          'name': 'La Liga',
          'country': 'Spain',
        });

        // Ham bestHtFt sözleşmesi korunurken seçili İY/MS rozeti tutarlı olmalı
        expect(divergentMatch.prediction.bestHtFt.code, 'X/X');
        expect(divergentMatch.prediction.selectedHtFt.code, '2/2');
        expect(divergentMatch.prediction.bestHtFtBadge, 'İY/MS 2/2 %18');
        expect(
          divergentMatch.prediction.compactProbSummary,
          'İY/MS 2/2 %18 • 1:%33 X:%32 2:%35',
        );

        // 1. MatchCard: aynı satırda zıt X/X rozeti basılmaz, 2/2 tutarlılığı korunur
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: SingleChildScrollView(
                child: MatchCard(match: divergentMatch, onTap: () {}),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('İY 0-1 • İY/MS: 2/2'), findsOneWidget);
        expect(find.text('İY/MS 2/2 %18'), findsOneWidget);
        expect(find.textContaining('İY/MS X/X'), findsNothing);

        // 2. MatchDetailScreen: AnalysisSection 2/2 (%18.2) gösterir, X/X (%22.6) içermez ve şeffaf notlar taşmasız görünür
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: MatchDetailScreen(match: divergentMatch, league: league),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.text('Ham 2B matris sırası • Ana skor (0-1) 1X2 yönüyle uyumludur'),
          findsOneWidget,
        );
        expect(
          find.text('Ham olasılık sırası • Ana İY/MS (2/2) 1X2 yönüyle uyumludur'),
          findsOneWidget,
        );

        final detailScroll = find.byKey(const ValueKey('match_detail_scroll'));
        await tester.drag(detailScroll, const Offset(0, -700));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(
          find.descendant(
            of: find.byType(AnalysisSection),
            matching: find.text('2/2 (%18.2)'),
          ),
          findsOneWidget,
        );
        expect(
          find.descendant(
            of: find.byType(AnalysisSection),
            matching: find.text('X/X (%22.6)'),
          ),
          findsNothing,
        );
      },
    );

    testWidgets(
      'Test 36: GÖREV-21 360x800 Resmi İddaa Oran Köprüsü, MBS/EV rozetleri ve HomeScreen Değerli (EV+) / Yüksek Netlik hızlı filtresi sıfır taşmayla çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        // 1. MarketComparisonModel tam İddaa JSON + eski (legacy) JSON geri uyumluluk sözleşmesi
        final iddaaComp = MarketComparisonModel.fromJson(const <String, dynamic>{
          'p_home': 0.48,
          'p_draw': 0.27,
          'p_away': 0.25,
          'p_over25': 0.53,
          'bookmaker_count': 6,
          'edge_home': 0.06,
          'edge_draw': -0.02,
          'edge_away': -0.04,
          'edge_over25': 0.05,
          'odds_source': 'TheOddsAPI+Iddaa-TR',
          'mbs': 1,
          'odds_home': 1.92,
          'odds_draw': 3.30,
          'odds_away': 3.65,
          'odds_over25': 1.78,
          'odds_under25': 1.96,
          'odds_btts_yes': 1.72,
          'odds_btts_no': 2.02,
          'ev_home': 0.124,
          'ev_draw': -0.052,
          'ev_away': -0.110,
          'ev_over25': 0.082,
          'ev_under25': -0.095,
          'ev_btts_yes': 0.064,
          'ev_btts_no': -0.088,
        });
        expect(iddaaComp.hasIddaaOdds, isTrue);
        expect(iddaaComp.oddsSource, 'TheOddsAPI+Iddaa-TR');
        expect(iddaaComp.mbs, 1);
        expect(iddaaComp.oddsHome, closeTo(1.92, 1e-9));
        expect(iddaaComp.oddsDraw, closeTo(3.30, 1e-9));
        expect(iddaaComp.oddsAway, closeTo(3.65, 1e-9));
        expect(iddaaComp.oddsOver25, closeTo(1.78, 1e-9));
        expect(iddaaComp.oddsUnder25, closeTo(1.96, 1e-9));
        expect(iddaaComp.oddsBttsYes, closeTo(1.72, 1e-9));
        expect(iddaaComp.oddsBttsNo, closeTo(2.02, 1e-9));
        expect(iddaaComp.bestPositiveEv, closeTo(0.124, 1e-9));
        expect(iddaaComp.bestValueSummary, 'MS 1 • %+12.4 EV');

        final legacyComp = MarketComparisonModel.fromJson(
          const <String, dynamic>{
            'p_home': 0.45,
            'p_draw': 0.28,
            'p_away': 0.27,
            'bookmaker_count': 4,
          },
        );
        expect(legacyComp.hasIddaaOdds, isFalse);
        expect(legacyComp.oddsSource, isNull);
        expect(legacyComp.mbs, isNull);
        expect(legacyComp.bestPositiveEv, isNull);
        expect(legacyComp.bestValueSummary, isNull);

        // 2. HomeScreen: Değer +%12 rozeti ve Tümü / Değerli (EV+) / Yüksek Netlik filtreleri
        final payload =
            jsonDecode(_buildCiFallbackBulletinJson()) as Map<String, dynamic>;
        final leagues = payload['leagues'] as List<dynamic>;
        final superLig = leagues.first as Map<String, dynamic>;
        superLig['matches_count'] = 2;
        superLig['matches'] = <Map<String, dynamic>>[
          <String, dynamic>{
            'id': 2101,
            'league_id': 'super_lig',
            'round': 14,
            'match_date': '2026-11-29T17:00:00Z',
            'status': 'SCHEDULED',
            'home_team': const <String, dynamic>{
              'id': 1,
              'name': 'Galatasaray',
              'short_name': 'GS',
            },
            'away_team': const <String, dynamic>{
              'id': 2,
              'name': 'Fenerbahçe',
              'short_name': 'FB',
            },
            'prediction': const <String, dynamic>{
              'id': 2101,
              'match_id': 2101,
              'predicted_ht_home_score': 1,
              'predicted_ht_away_score': 0,
              'predicted_home_score': 2,
              'predicted_away_score': 1,
              'ht_ft_prediction': '1/1',
              'p_home': 0.585,
              'p_draw': 0.240,
              'p_away': 0.175,
              'p_over25': 0.608,
              'p_under25': 0.392,
              'p_btts_yes': 0.619,
              'p_btts_no': 0.381,
              'confidence_rate': 0.54,
              'top_scores_json': <Map<String, dynamic>>[
                <String, dynamic>{'score': '2-1', 'prob': 0.148},
                <String, dynamic>{'score': '1-0', 'prob': 0.119},
                <String, dynamic>{'score': '2-0', 'prob': 0.104},
              ],
              'market_comparison': <String, dynamic>{
                'p_home': 0.48,
                'p_draw': 0.27,
                'p_away': 0.25,
                'p_over25': 0.53,
                'bookmaker_count': 6,
                'edge_home': 0.105,
                'edge_draw': -0.03,
                'edge_away': -0.075,
                'edge_over25': 0.078,
                'odds_source': 'TheOddsAPI+Iddaa-TR',
                'mbs': 1,
                'odds_home': 1.92,
                'odds_draw': 3.30,
                'odds_away': 3.65,
                'odds_over25': 1.78,
                'odds_under25': 1.96,
                'odds_btts_yes': 1.72,
                'odds_btts_no': 2.02,
                'ev_home': 0.124,
                'ev_draw': -0.208,
                'ev_away': -0.361,
                'ev_over25': 0.082,
                'ev_under25': -0.232,
                'ev_btts_yes': 0.064,
                'ev_btts_no': -0.230,
              },
            },
            'team_analysis': const <String, dynamic>{
              'id': 2101,
              'match_id': 2101,
              'match_overview_text': 'Ev sahibi hücum üstünlüğü.',
              'ht_ft_reasoning_text': 'İlk yarı baskısı 1/1 destekliyor.',
              'home_analysis_text': 'Set hücumu güçlü.',
              'away_analysis_text': 'Geçiş arıyor.',
              'home_offense_rating': 76.0,
              'home_defense_rating': 70.0,
              'away_offense_rating': 71.0,
              'away_defense_rating': 67.0,
            },
            'home_injuries': const <dynamic>[],
            'away_injuries': const <dynamic>[],
          },
          <String, dynamic>{
            'id': 2102,
            'league_id': 'super_lig',
            'round': 14,
            'match_date': '2026-11-29T20:00:00Z',
            'status': 'SCHEDULED',
            'home_team': const <String, dynamic>{
              'id': 3,
              'name': 'Beşiktaş',
              'short_name': 'BJK',
            },
            'away_team': const <String, dynamic>{
              'id': 4,
              'name': 'Trabzonspor',
              'short_name': 'TS',
            },
            'prediction': const <String, dynamic>{
              'id': 2102,
              'match_id': 2102,
              'predicted_ht_home_score': 0,
              'predicted_ht_away_score': 0,
              'predicted_home_score': 1,
              'predicted_away_score': 1,
              'ht_ft_prediction': 'X/X',
              'p_home': 0.36,
              'p_draw': 0.34,
              'p_away': 0.30,
              'confidence_rate': 0.48,
              'top_scores_json': <Map<String, dynamic>>[
                <String, dynamic>{'score': '1-1', 'prob': 0.132},
                <String, dynamic>{'score': '1-0', 'prob': 0.108},
                <String, dynamic>{'score': '0-0', 'prob': 0.095},
              ],
              'market_comparison': <String, dynamic>{
                'p_home': 0.37,
                'p_draw': 0.33,
                'p_away': 0.30,
                'bookmaker_count': 4,
              },
            },
            'team_analysis': const <String, dynamic>{
              'id': 2102,
              'match_id': 2102,
              'match_overview_text': 'Dengeli mücadele.',
              'ht_ft_reasoning_text': 'Kontrollü ilk yarı.',
              'home_analysis_text': 'Orta saha dengeli.',
              'away_analysis_text': 'Savunma kompakt.',
              'home_offense_rating': 68.0,
              'home_defense_rating': 66.0,
              'away_offense_rating': 67.0,
              'away_defense_rating': 66.0,
            },
            'home_injuries': const <dynamic>[],
            'away_injuries': const <dynamic>[],
          },
        ];

        final service = _createSuccessService(utf8.encode(jsonEncode(payload)));
        await tester.pumpWidget(FutbolBulteniApp(service: service));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('Galatasaray'), findsOneWidget);
        expect(find.text('Değer +%12'), findsOneWidget);

        // 'Değerli (EV+)' filtresi yalnızca pozitif EV >= %5 olan maçı bırakır
        await tester.tap(find.text('Değerli (EV+)'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Galatasaray'), findsOneWidget);
        expect(find.text('Beşiktaş'), findsNothing);

        // 'Tümü' filtresi tüm maçları geri getirir
        await tester.tap(find.text('Tümü'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Galatasaray'), findsOneWidget);
        await tester.drag(find.byType(ListView), const Offset(0, -260));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Beşiktaş'), findsOneWidget);

        // 'Yüksek Netlik' filtresinde eşleşen maç olmadığında boş durum + 'Tümünü Göster' sıfırlaması çalışır
        await tester.tap(find.text('Yüksek Netlik'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Galatasaray'), findsNothing);
        expect(find.text('Tümünü Göster'), findsOneWidget);

        await tester.tap(find.text('Tümünü Göster'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Galatasaray'), findsOneWidget);

        // 3. MatchDetailScreen: Resmi İddaa Oranları, MBS 1, 1X2 / 2.5 Üst / KG Var oranları ve +EV rozetleri 360x800'de taşmasız
        final card2101 = find.byKey(const ValueKey('match_card_2101'));
        await tester.ensureVisible(card2101);
        await tester.pumpAndSettle();
        await tester.tap(card2101);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.byType(MatchDetailScreen), findsOneWidget);

        final iddaaSection = find.byKey(const ValueKey('iddaa_odds_section'));
        await tester.ensureVisible(iddaaSection);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        expect(find.text('Resmi İddaa Oranları'), findsOneWidget);
        expect(find.text('TheOddsAPI+Iddaa-TR'), findsOneWidget);
        expect(find.text('MBS 1'), findsOneWidget);
        expect(find.text('1.92'), findsOneWidget);
        expect(find.text('3.30'), findsOneWidget);
        expect(find.text('3.65'), findsOneWidget);
        expect(
          find.descendant(of: iddaaSection, matching: find.text('2.5 Üst')),
          findsOneWidget,
        );
        expect(find.text('1.78'), findsOneWidget);
        expect(
          find.descendant(of: iddaaSection, matching: find.text('2.5 Alt')),
          findsOneWidget,
        );
        expect(find.text('1.96'), findsOneWidget);
        expect(
          find.descendant(of: iddaaSection, matching: find.text('KG Var')),
          findsOneWidget,
        );
        expect(find.text('1.72'), findsOneWidget);
        expect(
          find.descendant(of: iddaaSection, matching: find.text('KG Yok')),
          findsOneWidget,
        );
        expect(find.text('2.02'), findsOneWidget);
        expect(find.text('+%12.4 EV'), findsOneWidget);
        expect(find.text('+%8.2 EV'), findsOneWidget);
        expect(find.text('+%6.4 EV'), findsOneWidget);
        expect(find.byKey(const ValueKey('term_badge_MBS')), findsOneWidget);
        expect(find.byKey(const ValueKey('term_badge_EV')), findsOneWidget);
      },
    );

    testWidgets(
      'Test 37: GÖREV-22 1X2-only bestPositiveEv/Değer rozeti koruması ve 360x800 MarketComparisonCard Deneysel rozetleri sıfır taşmayla çalışır',
      (WidgetTester tester) async {
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        // 1. Yalnızca deneysel marketlerde (OU25, BTTS) pozitif EV varken 1X2 <= 0 veya null ise bestPositiveEv/bestValueSummary null olmalı
        final expOnlyComp = MarketComparisonModel.fromJson(
          const <String, dynamic>{
            'p_home': 0.46,
            'p_draw': 0.28,
            'p_away': 0.26,
            'p_over25': 0.52,
            'bookmaker_count': 6,
            'edge_home': -0.02,
            'edge_draw': -0.01,
            'edge_away': 0.03,
            'edge_over25': 0.06,
            'odds_source': 'TheOddsAPI+Iddaa-TR',
            'mbs': 1,
            'odds_home': 1.85,
            'odds_draw': 3.20,
            'odds_away': 3.40,
            'odds_over25': 1.88,
            'odds_under25': 1.86,
            'odds_btts_yes': 1.82,
            'odds_btts_no': 1.90,
            'ev_home': -0.04,
            'ev_draw': 0.0,
            'ev_away': -0.08,
            'ev_over25': 0.145,
            'ev_under25': -0.120,
            'ev_btts_yes': 0.118,
            'ev_btts_no': -0.140,
          },
        );
        expect(expOnlyComp.bestPositiveEv, isNull);
        expect(expOnlyComp.bestValueSummary, isNull);

        final null1x2EvComp = const MarketComparisonModel(
          pHome: 0.45,
          pDraw: 0.28,
          pAway: 0.27,
          bookmakerCount: 5,
          edgeHome: 0.0,
          edgeDraw: 0.0,
          edgeAway: 0.0,
          evHome: null,
          evDraw: null,
          evAway: null,
          evOver25: 0.16,
          evBttsYes: 0.12,
        );
        expect(null1x2EvComp.bestPositiveEv, isNull);
        expect(null1x2EvComp.bestValueSummary, isNull);

        // 1X2'de pozitif EV varken daha yüksek deneysel EV olsa bile yalnızca 1X2 seçilmeli
        final proven1x2Comp = MarketComparisonModel.fromJson(
          const <String, dynamic>{
            'p_home': 0.48,
            'p_draw': 0.27,
            'p_away': 0.25,
            'bookmaker_count': 6,
            'odds_home': 1.95,
            'odds_draw': 3.30,
            'odds_away': 3.60,
            'ev_home': 0.092,
            'ev_draw': -0.05,
            'ev_away': -0.10,
            'ev_over25': 0.210,
            'ev_btts_yes': 0.185,
          },
        );
        expect(proven1x2Comp.bestPositiveEv, closeTo(0.092, 1e-9));
        expect(proven1x2Comp.bestValueSummary, 'MS 1 • %+9.2 EV');

        Map<String, dynamic> buildMatchJson({
          required int id,
          required String homeName,
          required String awayName,
          required Map<String, dynamic> marketComp,
        }) {
          return <String, dynamic>{
            'id': id,
            'league_id': 'super_lig',
            'round': 15,
            'match_date': '2026-11-30T19:00:00Z',
            'status': 'SCHEDULED',
            'home_team': <String, dynamic>{
              'id': id * 10 + 1,
              'name': homeName,
              'short_name': 'EV',
            },
            'away_team': <String, dynamic>{
              'id': id * 10 + 2,
              'name': awayName,
              'short_name': 'DEP',
            },
            'prediction': <String, dynamic>{
              'id': id,
              'match_id': id,
              'predicted_ht_home_score': 1,
              'predicted_ht_away_score': 0,
              'predicted_home_score': 2,
              'predicted_away_score': 1,
              'ht_ft_prediction': '1/1',
              'p_home': 0.52,
              'p_draw': 0.26,
              'p_away': 0.22,
              'p_over25': 0.58,
              'p_under25': 0.42,
              'p_btts_yes': 0.61,
              'p_btts_no': 0.39,
              'confidence_rate': 0.55,
              'market_comparison': marketComp,
            },
            'team_analysis': <String, dynamic>{
              'id': id,
              'match_id': id,
              'match_overview_text': 'Analiz metni.',
              'ht_ft_reasoning_text': 'İY/MS metni.',
              'home_analysis_text': 'Ev analizi.',
              'away_analysis_text': 'Deplasman analizi.',
              'home_offense_rating': 72.0,
              'home_defense_rating': 68.0,
              'away_offense_rating': 69.0,
              'away_defense_rating': 66.0,
            },
            'home_injuries': const <dynamic>[],
            'away_injuries': const <dynamic>[],
          };
        }

        final expOnlyMatch = MatchModel.fromJson(
          buildMatchJson(
            id: 2201,
            homeName: 'Gaziantep Futbol Kulübü',
            awayName: 'Çaykur Rizespor A.Ş.',
            marketComp: const <String, dynamic>{
              'p_home': 0.46,
              'p_draw': 0.28,
              'p_away': 0.26,
              'p_over25': 0.52,
              'bookmaker_count': 6,
              'edge_home': 0.06,
              'edge_draw': -0.02,
              'edge_away': -0.04,
              'edge_over25': 0.06,
              'odds_source': 'TheOddsAPI+Iddaa-TR',
              'mbs': 1,
              'odds_home': 1.85,
              'odds_draw': 3.20,
              'odds_away': 3.40,
              'odds_over25': 1.88,
              'odds_under25': 1.86,
              'odds_btts_yes': 1.82,
              'odds_btts_no': 1.90,
              'ev_home': -0.038,
              'ev_draw': -0.168,
              'ev_away': -0.252,
              'ev_over25': 0.145,
              'ev_under25': -0.219,
              'ev_btts_yes': 0.110,
              'ev_btts_no': -0.259,
            },
          ),
        );

        final provenMatch = MatchModel.fromJson(
          buildMatchJson(
            id: 2202,
            homeName: 'Galatasaray',
            awayName: 'Fenerbahçe',
            marketComp: const <String, dynamic>{
              'p_home': 0.45,
              'p_draw': 0.28,
              'p_away': 0.27,
              'bookmaker_count': 6,
              'odds_home': 2.10,
              'odds_draw': 3.30,
              'odds_away': 3.50,
              'ev_home': 0.092,
              'ev_draw': -0.142,
              'ev_away': -0.230,
              'ev_over25': 0.180,
            },
          ),
        );

        // MatchCard: yalnızca deneysel EV > 0 iken 'Değer +' rozeti ASLA basılmaz
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: SingleChildScrollView(
                child: MatchCard(match: expOnlyMatch, onTap: () {}),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.textContaining('Değer +'), findsNothing);

        // MatchCard: 1X2 evHome > 0 (>= %5) iken 'Değer +%9' rozeti basılır (deneysel +%18 değil!)
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            home: Scaffold(
              body: SingleChildScrollView(
                child: MatchCard(match: provenMatch, onTap: () {}),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Değer +%9'), findsOneWidget);
        expect(find.text('Değer +%18'), findsNothing);

        // HomeScreen 'Değerli (EV+)' filtresi de yalnızca deneysel EV olan maçı dışarıda bırakır
        final filterPayload =
            jsonDecode(_buildCiFallbackBulletinJson()) as Map<String, dynamic>;
        final firstLeague =
            (filterPayload['leagues'] as List<dynamic>).first
                as Map<String, dynamic>;
        firstLeague['matches_count'] = 2;
        firstLeague['matches'] = <Map<String, dynamic>>[
          buildMatchJson(
            id: 2201,
            homeName: 'Gaziantep Futbol Kulübü',
            awayName: 'Çaykur Rizespor A.Ş.',
            marketComp: const <String, dynamic>{
              'p_home': 0.46,
              'p_draw': 0.28,
              'p_away': 0.26,
              'bookmaker_count': 6,
              'odds_home': 1.85,
              'odds_draw': 3.20,
              'odds_away': 3.40,
              'ev_home': -0.038,
              'ev_draw': -0.168,
              'ev_away': -0.252,
              'ev_over25': 0.145,
              'ev_btts_yes': 0.110,
            },
          ),
          buildMatchJson(
            id: 2202,
            homeName: 'Galatasaray',
            awayName: 'Fenerbahçe',
            marketComp: const <String, dynamic>{
              'p_home': 0.45,
              'p_draw': 0.28,
              'p_away': 0.27,
              'bookmaker_count': 6,
              'odds_home': 2.10,
              'odds_draw': 3.30,
              'odds_away': 3.50,
              'ev_home': 0.092,
              'ev_draw': -0.142,
              'ev_away': -0.230,
            },
          ),
        ];
        final filterService = _createSuccessService(
          utf8.encode(jsonEncode(filterPayload)),
        );
        await tester.pumpWidget(FutbolBulteniApp(service: filterService));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await tester.tap(find.text('Değerli (EV+)'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('Galatasaray'), findsOneWidget);
        expect(find.text('Gaziantep Futbol Kulübü'), findsNothing);

        // 2. 360x800 ekranda (1.3x metin ölçeği dahil) MarketComparisonCard hem 2.5 Üst / Alt hem KG Var / Yok bölümlerinde Deneysel rozetini ve simülasyon uyarısını sıfır taşmayla çizer
        await tester.pumpWidget(
          MaterialApp(
            theme: AppTheme.darkTheme,
            builder: (context, child) => MediaQuery(
              data: MediaQuery.of(
                context,
              ).copyWith(textScaler: const TextScaler.linear(1.3)),
              child: child!,
            ),
            home: Scaffold(
              body: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: MarketComparisonCard(
                  prediction: expOnlyMatch.prediction,
                  comparison: expOnlyMatch.prediction.marketComparison!,
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final ou25Section = find.byKey(
          const ValueKey('experimental_ou25_section'),
        );
        final bttsSection = find.byKey(
          const ValueKey('experimental_btts_section'),
        );
        expect(ou25Section, findsOneWidget);
        expect(bttsSection, findsOneWidget);
        expect(find.text('2.5 Üst / Alt'), findsOneWidget);
        expect(find.text('KG Var / Yok'), findsOneWidget);
        expect(
          find.descendant(of: ou25Section, matching: find.text('Deneysel')),
          findsOneWidget,
        );
        expect(
          find.descendant(of: bttsSection, matching: find.text('Deneysel')),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('market_simulation_disclaimer')),
          findsOneWidget,
        );
        expect(
          find.textContaining('yatırım veya bahis tavsiyesi değildir'),
          findsOneWidget,
        );
      },
    );
  });
}
