import 'coupon_model.dart';

class TrackRecordMetrics {
  final String leagueId;
  final String leagueName;
  final int pendingCount;
  final int matchesCount;
  final int htMatchesCount;
  final int hit1x2Count;
  final double? hit1x2Rate;
  final double? rps1x2;
  final double? brier1x2;
  final double? logLoss1x2;
  final int hitOver25Count;
  final double? hitOver25Rate;
  final double? brierOver25;
  final int hitBttsCount;
  final double? hitBttsRate;
  final int hitHtFtTop1Count;
  final double? hitHtFtTop1Rate;
  final int hitHtFtTop3Count;
  final double? hitHtFtTop3Rate;
  final double? logLossHtFt;
  final int exactScoreCount;
  final double? exactScoreRate;

  const TrackRecordMetrics({
    this.leagueId = '',
    this.leagueName = '',
    this.pendingCount = 0,
    this.matchesCount = 0,
    this.htMatchesCount = 0,
    this.hit1x2Count = 0,
    this.hit1x2Rate,
    this.rps1x2,
    this.brier1x2,
    this.logLoss1x2,
    this.hitOver25Count = 0,
    this.hitOver25Rate,
    this.brierOver25,
    this.hitBttsCount = 0,
    this.hitBttsRate,
    this.hitHtFtTop1Count = 0,
    this.hitHtFtTop1Rate,
    this.hitHtFtTop3Count = 0,
    this.hitHtFtTop3Rate,
    this.logLossHtFt,
    this.exactScoreCount = 0,
    this.exactScoreRate,
  });

  const TrackRecordMetrics.empty() : this();

  factory TrackRecordMetrics.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const TrackRecordMetrics.empty();
    return TrackRecordMetrics(
      leagueId: TrackRecordModel._parseString(json['league_id']),
      leagueName: TrackRecordModel._parseString(json['league_name']),
      pendingCount: TrackRecordModel._parseNonNegativeInt(json['pending_count']),
      matchesCount: TrackRecordModel._parseNonNegativeInt(json['matches_count']),
      htMatchesCount: TrackRecordModel._parseNonNegativeInt(
        json['ht_matches_count'],
      ),
      hit1x2Count: TrackRecordModel._parseNonNegativeInt(json['hit_1x2_count']),
      hit1x2Rate: TrackRecordModel._parseDoubleOrNull(json['hit_1x2_rate']),
      rps1x2: TrackRecordModel._parseDoubleOrNull(json['rps_1x2']),
      brier1x2: TrackRecordModel._parseDoubleOrNull(json['brier_1x2']),
      logLoss1x2: TrackRecordModel._parseDoubleOrNull(json['log_loss_1x2']),
      hitOver25Count: TrackRecordModel._parseNonNegativeInt(
        json['hit_over25_count'],
      ),
      hitOver25Rate: TrackRecordModel._parseDoubleOrNull(
        json['hit_over25_rate'],
      ),
      brierOver25: TrackRecordModel._parseDoubleOrNull(json['brier_over25']),
      hitBttsCount: TrackRecordModel._parseNonNegativeInt(
        json['hit_btts_count'],
      ),
      hitBttsRate: TrackRecordModel._parseDoubleOrNull(json['hit_btts_rate']),
      hitHtFtTop1Count: TrackRecordModel._parseNonNegativeInt(
        json['hit_ht_ft_top1_count'],
      ),
      hitHtFtTop1Rate: TrackRecordModel._parseDoubleOrNull(
        json['hit_ht_ft_top1_rate'],
      ),
      hitHtFtTop3Count: TrackRecordModel._parseNonNegativeInt(
        json['hit_ht_ft_top3_count'],
      ),
      hitHtFtTop3Rate: TrackRecordModel._parseDoubleOrNull(
        json['hit_ht_ft_top3_rate'],
      ),
      logLossHtFt: TrackRecordModel._parseDoubleOrNull(json['log_loss_ht_ft']),
      exactScoreCount: TrackRecordModel._parseNonNegativeInt(
        json['exact_score_count'],
      ),
      exactScoreRate: TrackRecordModel._parseDoubleOrNull(
        json['exact_score_rate'],
      ),
    );
  }
}

class VsMarketMetrics {
  final int matchesCount;
  final double? modelRps1x2;
  final double? marketRps1x2;
  final double? rpsDelta;
  final double? modelBrier1x2;
  final double? marketBrier1x2;
  final double? modelLogLoss1x2;
  final double? marketLogLoss1x2;
  final double? modelHit1x2Rate;
  final double? marketHit1x2Rate;

  const VsMarketMetrics({
    this.matchesCount = 0,
    this.modelRps1x2,
    this.marketRps1x2,
    this.rpsDelta,
    this.modelBrier1x2,
    this.marketBrier1x2,
    this.modelLogLoss1x2,
    this.marketLogLoss1x2,
    this.modelHit1x2Rate,
    this.marketHit1x2Rate,
  });

  const VsMarketMetrics.empty() : this();

  factory VsMarketMetrics.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const VsMarketMetrics.empty();
    return VsMarketMetrics(
      matchesCount: TrackRecordModel._parseNonNegativeInt(json['matches_count']),
      modelRps1x2: TrackRecordModel._parseDoubleOrNull(json['model_rps_1x2']),
      marketRps1x2: TrackRecordModel._parseDoubleOrNull(json['market_rps_1x2']),
      rpsDelta: TrackRecordModel._parseDoubleOrNull(json['rps_delta']),
      modelBrier1x2: TrackRecordModel._parseDoubleOrNull(
        json['model_brier_1x2'],
      ),
      marketBrier1x2: TrackRecordModel._parseDoubleOrNull(
        json['market_brier_1x2'],
      ),
      modelLogLoss1x2: TrackRecordModel._parseDoubleOrNull(
        json['model_log_loss_1x2'],
      ),
      marketLogLoss1x2: TrackRecordModel._parseDoubleOrNull(
        json['market_log_loss_1x2'],
      ),
      modelHit1x2Rate: TrackRecordModel._parseDoubleOrNull(
        json['model_hit_1x2_rate'],
      ),
      marketHit1x2Rate: TrackRecordModel._parseDoubleOrNull(
        json['market_hit_1x2_rate'],
      ),
    );
  }
}

class SettledMatchItem {
  final String matchKey;
  final String leagueId;
  final String leagueName;
  final String season;
  final int round;
  final String kickoffUtc;
  final String frozenAt;
  final String settledAt;
  final String modelVersion;
  final String homeTeam;
  final String awayTeam;
  final String predictedScore;
  final String actualScore;
  final String predictedHtFt;
  final String? actualHtFt;
  final String predicted1x2;
  final String actual1x2;
  final double? pHome;
  final double? pDraw;
  final double? pAway;
  final double? pOver25;
  final double? pBttsYes;
  final List<String> topHtFtCodes;
  final bool? hit1x2;
  final bool? hitOver25;
  final bool? hitBtts;
  final bool? hitHtFtTop1;
  final bool? hitHtFtTop3;
  final bool? hitExactScore;
  final double? rps1x2;

  const SettledMatchItem({
    required this.matchKey,
    required this.leagueId,
    required this.leagueName,
    required this.season,
    required this.round,
    required this.kickoffUtc,
    required this.frozenAt,
    required this.settledAt,
    this.modelVersion = '',
    required this.homeTeam,
    required this.awayTeam,
    required this.predictedScore,
    required this.actualScore,
    required this.predictedHtFt,
    this.actualHtFt,
    required this.predicted1x2,
    required this.actual1x2,
    this.pHome,
    this.pDraw,
    this.pAway,
    this.pOver25,
    this.pBttsYes,
    this.topHtFtCodes = const [],
    this.hit1x2,
    this.hitOver25,
    this.hitBtts,
    this.hitHtFtTop1,
    this.hitHtFtTop3,
    this.hitExactScore,
    this.rps1x2,
  });

  DateTime? get kickoffDateTime =>
      kickoffUtc.isEmpty ? null : DateTime.tryParse(kickoffUtc)?.toUtc();

  factory SettledMatchItem.fromJson(Map<String, dynamic> json) {
    final rawTopHtFt = json['top_ht_ft_codes'];
    final parsedTopHtFt = rawTopHtFt is List
        ? rawTopHtFt
            .map((e) => e?.toString().trim() ?? '')
            .where((s) => s.isNotEmpty)
            .toList(growable: false)
        : const <String>[];

    return SettledMatchItem(
      matchKey: TrackRecordModel._parseString(json['match_key']),
      leagueId: TrackRecordModel._parseString(json['league_id']),
      leagueName: TrackRecordModel._parseString(json['league_name']),
      season: TrackRecordModel._parseString(json['season']),
      round: TrackRecordModel._parseNonNegativeInt(json['round']),
      kickoffUtc: TrackRecordModel._parseString(json['kickoff_utc']),
      frozenAt: TrackRecordModel._parseString(json['frozen_at']),
      settledAt: TrackRecordModel._parseString(json['settled_at']),
      modelVersion: TrackRecordModel._parseString(json['model_version']),
      homeTeam: TrackRecordModel._parseString(json['home_team'], 'Ev Sahibi'),
      awayTeam: TrackRecordModel._parseString(json['away_team'], 'Deplasman'),
      predictedScore: TrackRecordModel._parseString(
        json['predicted_score'],
        '-',
      ),
      actualScore: TrackRecordModel._parseString(json['actual_score'], '-'),
      predictedHtFt: TrackRecordModel._parseString(
        json['predicted_ht_ft'],
        '-',
      ),
      actualHtFt: TrackRecordModel._parseNullableString(json['actual_ht_ft']),
      predicted1x2: TrackRecordModel._parseString(json['predicted_1x2'], '-'),
      actual1x2: TrackRecordModel._parseString(json['actual_1x2'], '-'),
      pHome: TrackRecordModel._parseDoubleOrNull(json['p_home']),
      pDraw: TrackRecordModel._parseDoubleOrNull(json['p_draw']),
      pAway: TrackRecordModel._parseDoubleOrNull(json['p_away']),
      pOver25: TrackRecordModel._parseDoubleOrNull(json['p_over25']),
      pBttsYes: TrackRecordModel._parseDoubleOrNull(json['p_btts_yes']),
      topHtFtCodes: parsedTopHtFt,
      hit1x2: TrackRecordModel._parseBoolOrNull(json['hit_1x2']),
      hitOver25: TrackRecordModel._parseBoolOrNull(json['hit_over25']),
      hitBtts: TrackRecordModel._parseBoolOrNull(json['hit_btts']),
      hitHtFtTop1: TrackRecordModel._parseBoolOrNull(json['hit_ht_ft_top1']),
      hitHtFtTop3: TrackRecordModel._parseBoolOrNull(json['hit_ht_ft_top3']),
      hitExactScore: TrackRecordModel._parseBoolOrNull(json['hit_exact_score']),
      rps1x2: TrackRecordModel._parseDoubleOrNull(json['rps_1x2']),
    );
  }
}

class CalibrationStatusModel {
  final double temperature;
  final bool active;
  final String source;
  final int settledMatchesUsed;
  final int minSamplesRequired;
  final double improvementThreshold;
  final double? logLossBefore;
  final double? logLossAfter;
  final double? logLossImprovement;

  const CalibrationStatusModel({
    this.temperature = 1.0,
    this.active = false,
    this.source = 'neutral',
    this.settledMatchesUsed = 0,
    this.minSamplesRequired = 30,
    this.improvementThreshold = 0.002,
    this.logLossBefore,
    this.logLossAfter,
    this.logLossImprovement,
  });

  const CalibrationStatusModel.empty() : this();

  String get sourceLabelTr {
    switch (source) {
      case 'live_ledger_feedback':
        return 'Canlı Karne Geri Beslemesi (Aktif)';
      case 'live_ledger_neutral_locked':
        return 'Aşırı-Uyum Kalkanı (T=1.00 Kilitli)';
      case 'historical_prior':
        return 'Tarihsel Öncel Kalibrasyon';
      default:
        return 'Veri Biriktiriliyor (Nötr T=1.00)';
    }
  }

  factory CalibrationStatusModel.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const CalibrationStatusModel.empty();
    final rawTemp = TrackRecordModel._parseDoubleOrNull(json['temperature']);
    return CalibrationStatusModel(
      temperature: (rawTemp != null && rawTemp > 0) ? rawTemp : 1.0,
      active: TrackRecordModel._parseBoolOrNull(json['active']) ?? false,
      source: TrackRecordModel._parseString(json['source'], 'neutral'),
      settledMatchesUsed: TrackRecordModel._parseNonNegativeInt(
        json['settled_matches_used'],
      ),
      minSamplesRequired: TrackRecordModel._parseNonNegativeInt(
        json['min_samples_required'],
        30,
      ),
      improvementThreshold:
          TrackRecordModel._parseDoubleOrNull(json['improvement_threshold']) ??
          0.002,
      logLossBefore: TrackRecordModel._parseDoubleOrNull(
        json['log_loss_before'],
      ),
      logLossAfter: TrackRecordModel._parseDoubleOrNull(json['log_loss_after']),
      logLossImprovement: TrackRecordModel._parseDoubleOrNull(
        json['log_loss_improvement'],
      ),
    );
  }
}

class TrackRecordModel {
  final int schemaVersion;
  final String modelVersion;
  final DateTime? generatedAt;
  final int pendingCount;
  final int settledCount;
  final int htSettledCount;
  final Map<String, double> paramsSnapshot;
  final CalibrationStatusModel calibration;
  final TrackRecordMetrics overallMetrics;
  final VsMarketMetrics vsMarketMetrics;
  final Map<String, TrackRecordMetrics> byLeague;
  final List<SettledMatchItem> recentSettled;
  final CouponBankrollModel couponBankroll;

  const TrackRecordModel({
    this.schemaVersion = 1,
    this.modelVersion = 'dc_mle_v4_pure',
    this.generatedAt,
    this.pendingCount = 0,
    this.settledCount = 0,
    this.htSettledCount = 0,
    this.paramsSnapshot = const <String, double>{},
    this.calibration = const CalibrationStatusModel.empty(),
    this.overallMetrics = const TrackRecordMetrics.empty(),
    this.vsMarketMetrics = const VsMarketMetrics.empty(),
    this.byLeague = const <String, TrackRecordMetrics>{},
    this.recentSettled = const <SettledMatchItem>[],
    this.couponBankroll = const CouponBankrollModel.empty(),
  });

  const TrackRecordModel.empty() : this();

  factory TrackRecordModel.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const TrackRecordModel.empty();

    final parsedParams = <String, double>{};
    final rawParams = json['params_snapshot'];
    if (rawParams is Map) {
      rawParams.forEach((key, value) {
        final k = key?.toString().trim() ?? '';
        final v = _parseDoubleOrNull(value);
        if (k.isNotEmpty && v != null) {
          parsedParams[k] = v;
        }
      });
    }

    final rawCalibration = json['calibration'];
    final calibration = rawCalibration is Map
        ? CalibrationStatusModel.fromJson(
            Map<String, dynamic>.from(rawCalibration),
          )
        : const CalibrationStatusModel.empty();

    final rawOverall = json['overall_metrics'];
    final overallMetrics = rawOverall is Map
        ? TrackRecordMetrics.fromJson(Map<String, dynamic>.from(rawOverall))
        : const TrackRecordMetrics.empty();

    final rawVsMarket = json['vs_market_metrics'];
    final vsMarketMetrics = rawVsMarket is Map
        ? VsMarketMetrics.fromJson(Map<String, dynamic>.from(rawVsMarket))
        : const VsMarketMetrics.empty();

    final parsedByLeague = <String, TrackRecordMetrics>{};
    final rawByLeague = json['by_league'];
    if (rawByLeague is Map) {
      rawByLeague.forEach((key, value) {
        final leagueId = key?.toString().trim() ?? '';
        if (leagueId.isEmpty || value is! Map) return;
        final entryMap = Map<String, dynamic>.from(value);
        if (_parseString(entryMap['league_id']).isEmpty) {
          entryMap['league_id'] = leagueId;
        }
        parsedByLeague[leagueId] = TrackRecordMetrics.fromJson(entryMap);
      });
    }

    final parsedRecent = <SettledMatchItem>[];
    final rawRecent = json['recent_settled'];
    if (rawRecent is List) {
      for (final item in rawRecent) {
        if (item is Map) {
          parsedRecent.add(
            SettledMatchItem.fromJson(Map<String, dynamic>.from(item)),
          );
        }
      }
    }

    final rawGenAt = _parseString(json['generated_at']);
    final parsedGenAt =
        rawGenAt.isEmpty ? null : DateTime.tryParse(rawGenAt)?.toUtc();

    final rawCouponBankroll = json['coupon_bankroll'];
    final couponBankroll = rawCouponBankroll is Map
        ? CouponBankrollModel.fromJson(
            Map<String, dynamic>.from(rawCouponBankroll),
          )
        : const CouponBankrollModel.empty();

    return TrackRecordModel(
      schemaVersion: _parseNonNegativeInt(json['schema_version'], 1),
      modelVersion: _parseString(json['model_version'], 'dc_mle_v4_pure'),
      generatedAt: parsedGenAt,
      pendingCount: _parseNonNegativeInt(json['pending_count']),
      settledCount: _parseNonNegativeInt(json['settled_count']),
      htSettledCount: _parseNonNegativeInt(json['ht_settled_count']),
      paramsSnapshot: parsedParams,
      calibration: calibration,
      overallMetrics: overallMetrics,
      vsMarketMetrics: vsMarketMetrics,
      byLeague: parsedByLeague,
      recentSettled: parsedRecent,
      couponBankroll: couponBankroll,
    );
  }

  static int _parseNonNegativeInt(dynamic value, [int fallback = 0]) {
    if (value is num) {
      if (!value.isFinite) return fallback;
      final v = value.toInt();
      return v < 0 ? 0 : v;
    }
    if (value is String) {
      final trimmed = value.trim();
      final parsed = int.tryParse(trimmed) ?? double.tryParse(trimmed)?.toInt();
      if (parsed == null) return fallback;
      return parsed < 0 ? 0 : parsed;
    }
    return fallback;
  }

  static double? _parseDoubleOrNull(dynamic value) {
    if (value is num) {
      return value.isFinite ? value.toDouble() : null;
    }
    if (value is String) {
      final parsed = double.tryParse(value.trim());
      return (parsed != null && parsed.isFinite) ? parsed : null;
    }
    return null;
  }

  static String _parseString(dynamic value, [String fallback = '']) {
    final s = value?.toString().trim() ?? '';
    return s.isEmpty ? fallback : s;
  }

  static String? _parseNullableString(dynamic value) {
    if (value == null) return null;
    final s = value.toString().trim();
    return s.isEmpty ? null : s;
  }

  static bool? _parseBoolOrNull(dynamic value) {
    if (value is bool) return value;
    if (value is num) return value != 0;
    if (value is String) {
      final lower = value.trim().toLowerCase();
      if (lower == 'true' || lower == '1') return true;
      if (lower == 'false' || lower == '0') return false;
    }
    return null;
  }
}
