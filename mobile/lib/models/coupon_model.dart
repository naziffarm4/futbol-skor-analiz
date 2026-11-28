class CouponBankrollModel {
  static const String defaultDisclaimer =
      'Sanal Simülasyon (Paper-Trading) — Gerçek para içermez; modelin Türkiye İddaa kurallarıyla canlı sınama karnesidir.';

  final double initialBankroll;
  final double unitStake;
  final double currentBankroll;
  final double netProfit;
  final double totalStaked;
  final double totalReturned;
  final double? roiPct;
  final int wonCouponsCount;
  final int lostCouponsCount;
  final int settledCouponsCount;
  final int pendingCouponsCount;
  final double? winRate;
  final String disclaimer;

  const CouponBankrollModel({
    this.initialBankroll = 1000.0,
    this.unitStake = 100.0,
    this.currentBankroll = 1000.0,
    this.netProfit = 0.0,
    this.totalStaked = 0.0,
    this.totalReturned = 0.0,
    this.roiPct,
    this.wonCouponsCount = 0,
    this.lostCouponsCount = 0,
    this.settledCouponsCount = 0,
    this.pendingCouponsCount = 0,
    this.winRate,
    this.disclaimer = defaultDisclaimer,
  });

  const CouponBankrollModel.empty() : this();

  static String formatPoints(double value) {
    if (!value.isFinite) return '0';
    final abs = value.abs();
    if ((abs - abs.roundToDouble()).abs() < 0.005) {
      final rawInt = abs.round().toString();
      final buf = StringBuffer();
      for (var i = 0; i < rawInt.length; i++) {
        if (i > 0 && (rawInt.length - i) % 3 == 0) {
          buf.write('.');
        }
        buf.write(rawInt[i]);
      }
      return value < -0.005 ? '-$buf' : buf.toString();
    }
    final formatted = abs.toStringAsFixed(1);
    return value < -0.005 ? '-$formatted' : formatted;
  }

  static String formatSignedPoints(double value) {
    if (!value.isFinite || value.abs() < 0.005) return '0';
    final prefix = value > 0 ? '+' : '-';
    return '$prefix${formatPoints(value.abs())}';
  }

  String get formattedInitialBankroll => '${formatPoints(initialBankroll)} Puan';

  String get formattedCurrentBankroll => '${formatPoints(currentBankroll)} Puan';

  String get formattedNetProfit => '${formatSignedPoints(netProfit)} Puan';

  String get formattedRoi {
    final roi = roiPct;
    if (roi == null || !roi.isFinite) return 'Bekleniyor';
    if (roi.abs() < 0.005) return '%0.0';
    if (roi > 0) return '+%${roi.toStringAsFixed(1)}';
    return '-%${roi.abs().toStringAsFixed(1)}';
  }

  String get formattedWinRate {
    final wr = winRate;
    if (wr == null || !wr.isFinite) return 'Bekleniyor';
    final pct = wr <= 1.0 ? wr * 100.0 : wr;
    return '%${pct.toStringAsFixed(1)}';
  }

  factory CouponBankrollModel.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const CouponBankrollModel.empty();
    final initialBankroll =
        CouponsPayloadModel._parseDoubleOrNull(json['initial_bankroll']) ??
            1000.0;
    final unitStake =
        CouponsPayloadModel._parseDoubleOrNull(json['unit_stake']) ?? 100.0;
    final currentBankroll =
        CouponsPayloadModel._parseDoubleOrNull(json['current_bankroll']) ??
            initialBankroll;
    final netProfit =
        CouponsPayloadModel._parseDoubleOrNull(json['net_profit']) ??
            (currentBankroll - initialBankroll);
    final totalStaked =
        CouponsPayloadModel._parseDoubleOrNull(json['total_staked']) ?? 0.0;
    final totalReturned =
        CouponsPayloadModel._parseDoubleOrNull(json['total_returned']) ?? 0.0;
    var roiPct = CouponsPayloadModel._parseDoubleOrNull(json['roi_pct']);
    if (roiPct != null && totalStaked > 0) {
      final expectedRatio = netProfit / totalStaked;
      final expectedPct = expectedRatio * 100.0;
      if (expectedPct.abs() > 0.01 &&
          (roiPct - expectedRatio).abs() < 1e-3 &&
          (roiPct - expectedPct).abs() > 0.05) {
        roiPct = roiPct * 100.0;
      }
    }
    return CouponBankrollModel(
      initialBankroll: initialBankroll,
      unitStake: unitStake,
      currentBankroll: currentBankroll,
      netProfit: netProfit,
      totalStaked: totalStaked,
      totalReturned: totalReturned,
      roiPct: roiPct,
      wonCouponsCount: CouponsPayloadModel._parseNonNegativeInt(
        json['won_coupons_count'],
      ),
      lostCouponsCount: CouponsPayloadModel._parseNonNegativeInt(
        json['lost_coupons_count'],
      ),
      settledCouponsCount: CouponsPayloadModel._parseNonNegativeInt(
        json['settled_coupons_count'],
      ),
      pendingCouponsCount: CouponsPayloadModel._parseNonNegativeInt(
        json['pending_coupons_count'],
      ),
      winRate: CouponsPayloadModel._parseDoubleOrNull(json['win_rate']),
      disclaimer: CouponsPayloadModel._parseString(
        json['disclaimer'],
        defaultDisclaimer,
      ),
    );
  }
}

class CouponLegModel {
  final String matchKey;
  final String leagueId;
  final String leagueName;
  final String homeTeam;
  final String awayTeam;
  final String kickoffUtc;
  final String market;
  final String selection;
  final String selectionCode;
  final double odds;
  final double modelProb;
  final double edgeEv;
  final int mbs;
  final String oddsSource;
  final String legStatus;
  final String? actualResult;

  const CouponLegModel({
    required this.matchKey,
    required this.leagueId,
    required this.leagueName,
    required this.homeTeam,
    required this.awayTeam,
    required this.kickoffUtc,
    required this.market,
    required this.selection,
    required this.selectionCode,
    required this.odds,
    required this.modelProb,
    required this.edgeEv,
    this.mbs = 1,
    this.oddsSource = 'Iddaa-TR',
    this.legStatus = 'PENDING',
    this.actualResult,
  });

  String get normalizedLeagueId => leagueId.replaceAll('-', '_');

  DateTime? get kickoffDateTime =>
      kickoffUtc.isEmpty ? null : DateTime.tryParse(kickoffUtc)?.toUtc();

  String get displaySelection {
    if (selection.isNotEmpty) return selection;
    if (selectionCode.isNotEmpty) return selectionCode;
    return '-';
  }

  String get formattedOdds => 'Oran: ${odds.toStringAsFixed(2)}';

  String get formattedModelProb =>
      'Saf Model: %${(modelProb * 100).toStringAsFixed(1)}';

  String get formattedEv {
    final pct = edgeEv * 100.0;
    if (!pct.isFinite || pct.abs() < 0.05) return 'EV: %0.0';
    if (pct > 0) return 'EV: +%${pct.toStringAsFixed(1)}';
    return 'EV: -%${pct.abs().toStringAsFixed(1)}';
  }

  String get mbsLabel => 'MBS $mbs';

  String get statusLabelTr {
    switch (legStatus.toUpperCase()) {
      case 'WON':
        return 'Kazandı';
      case 'LOST':
        return 'Kaybetti';
      case 'VOID':
      case 'CANCELLED':
        return 'İade';
      default:
        return 'Bekliyor';
    }
  }

  String get oddsSourceLabelTr => CouponModel.resolveOddsSourceLabel(oddsSource);

  factory CouponLegModel.fromJson(Map<String, dynamic> json) {
    final mbsParsed = CouponsPayloadModel._parseNonNegativeInt(json['mbs'], 1);
    return CouponLegModel(
      matchKey: CouponsPayloadModel._parseString(json['match_key']),
      leagueId: CouponsPayloadModel._parseString(json['league_id']),
      leagueName: CouponsPayloadModel._parseString(json['league_name']),
      homeTeam: CouponsPayloadModel._parseString(json['home_team'], 'Ev Sahibi'),
      awayTeam: CouponsPayloadModel._parseString(json['away_team'], 'Deplasman'),
      kickoffUtc: CouponsPayloadModel._parseString(json['kickoff_utc']),
      market: CouponsPayloadModel._parseString(json['market'], '1X2'),
      selection: CouponsPayloadModel._parseString(
        json['selection'] ?? json['selection_label'],
      ),
      selectionCode: CouponsPayloadModel._parseString(json['selection_code']),
      odds: CouponsPayloadModel._parseDoubleOrNull(json['odds']) ?? 1.0,
      modelProb:
          CouponsPayloadModel._parseDoubleOrNull(json['model_prob']) ?? 0.0,
      edgeEv: CouponsPayloadModel._parseDoubleOrNull(
            json['edge_ev'] ?? json['ev'],
          ) ??
          0.0,
      mbs: mbsParsed > 0 ? mbsParsed : 1,
      oddsSource: CouponsPayloadModel._parseString(
        json['odds_source'],
        'Iddaa-TR',
      ),
      legStatus: CouponsPayloadModel._parseString(
        json['leg_status'] ?? json['status'],
        'PENDING',
      ),
      actualResult: CouponsPayloadModel._parseNullableString(
        json['actual_result'],
      ),
    );
  }
}

class CouponModel {
  final String couponId;
  final String couponType;
  final String title;
  final String roundKey;
  final String modelVersion;
  final String frozenAt;
  final String earliestKickoffUtc;
  final String status;
  final int mbsRequired;
  final int legsCount;
  final bool mbsSatisfied;
  final String oddsSource;
  final double stake;
  final double totalOdds;
  final double combinedModelProb;
  final double combinedEv;
  final double potentialReturn;
  final double netProfit;
  final String? settledAt;
  final List<CouponLegModel> selections;

  const CouponModel({
    required this.couponId,
    required this.couponType,
    required this.title,
    this.roundKey = '',
    this.modelVersion = 'dc_mle_v4_pure',
    this.frozenAt = '',
    this.earliestKickoffUtc = '',
    this.status = 'PENDING',
    this.mbsRequired = 1,
    this.legsCount = 0,
    this.mbsSatisfied = true,
    this.oddsSource = 'Iddaa-TR',
    this.stake = 100.0,
    this.totalOdds = 1.0,
    this.combinedModelProb = 0.0,
    this.combinedEv = 0.0,
    this.potentialReturn = 100.0,
    this.netProfit = 0.0,
    this.settledAt,
    this.selections = const <CouponLegModel>[],
  });

  DateTime? get frozenAtDateTime =>
      frozenAt.isEmpty ? null : DateTime.tryParse(frozenAt)?.toUtc();

  DateTime? get settledAtDateTime =>
      (settledAt == null || settledAt!.isEmpty)
          ? null
          : DateTime.tryParse(settledAt!)?.toUtc();

  bool get isWon => status.toUpperCase() == 'WON';

  bool get isLost => status.toUpperCase() == 'LOST';

  double get effectiveNetProfit {
    if (isWon) {
      if (netProfit > 0) return netProfit;
      return potentialReturn > stake ? potentialReturn - stake : 0.0;
    }
    if (isLost) {
      return netProfit < 0 ? netProfit : -stake;
    }
    return netProfit;
  }

  String get mbsBadgeLabel =>
      mbsSatisfied ? 'MBS $mbsRequired ✓' : 'MBS $mbsRequired';

  String get oddsSourceLabelTr =>
      resolveOddsSourceLabel(oddsSource, selections);

  String get formattedCombinedProb =>
      '%${(combinedModelProb * 100).toStringAsFixed(1)}';

  String get formattedCombinedEv {
    final pct = combinedEv * 100.0;
    if (!pct.isFinite || pct.abs() < 0.05) return 'EV %0.0';
    if (pct > 0) return 'EV +%${pct.toStringAsFixed(1)}';
    return 'EV -%${pct.abs().toStringAsFixed(1)}';
  }

  static String resolveOddsSourceLabel(
    String rawSource, [
    List<CouponLegModel> legs = const <CouponLegModel>[],
  ]) {
    final trimmed = rawSource.trim();
    final lower = trimmed.toLowerCase();
    if (lower.contains('mix') ||
        lower.contains('karma') ||
        trimmed.contains('+') ||
        trimmed.contains(',')) {
      return 'Karma Kaynak';
    }

    final distinctLegSources = legs
        .map((leg) => leg.oddsSource.trim())
        .where((s) => s.isNotEmpty)
        .toSet();
    if (distinctLegSources.length > 1) {
      return 'Karma Kaynak';
    }

    final effective =
        trimmed.isNotEmpty ? trimmed : (distinctLegSources.firstOrNull ?? '');
    final effectiveLower = effective.toLowerCase();
    if (effective == 'Iddaa-TR' || effectiveLower == 'iddaa_tr') {
      return 'Resmi İddaa';
    }
    if (effective == 'TheOddsAPI-Fallback' ||
        effectiveLower.contains('fallback') ||
        effectiveLower.contains('theoddsapi')) {
      return 'Avrupa Yedeği';
    }
    return 'Karma Kaynak';
  }

  factory CouponModel.fromJson(Map<String, dynamic> json) {
    final parsedSelections = <CouponLegModel>[];
    final rawSelections = json['selections'] ?? json['legs'];
    if (rawSelections is List) {
      for (final item in rawSelections) {
        if (item is Map) {
          parsedSelections.add(
            CouponLegModel.fromJson(Map<String, dynamic>.from(item)),
          );
        }
      }
    }

    var maxLegMbs = 1;
    for (final leg in parsedSelections) {
      if (leg.mbs > maxLegMbs) maxLegMbs = leg.mbs;
    }

    final rawMbsReq = CouponsPayloadModel._parseNonNegativeInt(
      json['mbs_required'],
    );
    final mbsRequired = rawMbsReq > 0 ? rawMbsReq : maxLegMbs;

    final rawLegsCount = CouponsPayloadModel._parseNonNegativeInt(
      json['legs_count'],
    );
    final legsCount =
        rawLegsCount > 0 ? rawLegsCount : parsedSelections.length;

    final mbsSatisfied =
        CouponsPayloadModel._parseBoolOrNull(json['mbs_satisfied']) ??
            (legsCount >= mbsRequired);

    final stake =
        CouponsPayloadModel._parseDoubleOrNull(json['stake']) ?? 100.0;
    final totalOdds =
        CouponsPayloadModel._parseDoubleOrNull(json['total_odds']) ?? 1.0;
    final potentialReturn =
        CouponsPayloadModel._parseDoubleOrNull(json['potential_return']) ??
            (stake * totalOdds);

    return CouponModel(
      couponId: CouponsPayloadModel._parseString(json['coupon_id']),
      couponType: CouponsPayloadModel._parseString(
        json['coupon_type'],
        'model_3fold',
      ),
      title: CouponsPayloadModel._parseString(
        json['title'],
        'Sanal Model Kuponu',
      ),
      roundKey: CouponsPayloadModel._parseString(json['round_key']),
      modelVersion: CouponsPayloadModel._parseString(
        json['model_version'],
        'dc_mle_v4_pure',
      ),
      frozenAt: CouponsPayloadModel._parseString(json['frozen_at']),
      earliestKickoffUtc: CouponsPayloadModel._parseString(
        json['earliest_kickoff_utc'],
      ),
      status: CouponsPayloadModel._parseString(json['status'], 'PENDING'),
      mbsRequired: mbsRequired,
      legsCount: legsCount,
      mbsSatisfied: mbsSatisfied,
      oddsSource: CouponsPayloadModel._parseString(json['odds_source']),
      stake: stake,
      totalOdds: totalOdds,
      combinedModelProb: CouponsPayloadModel._parseDoubleOrNull(
            json['combined_model_prob'],
          ) ??
          0.0,
      combinedEv:
          CouponsPayloadModel._parseDoubleOrNull(json['combined_ev']) ?? 0.0,
      potentialReturn: potentialReturn,
      netProfit:
          CouponsPayloadModel._parseDoubleOrNull(json['net_profit']) ?? 0.0,
      settledAt: CouponsPayloadModel._parseNullableString(json['settled_at']),
      selections: parsedSelections,
    );
  }
}

class CouponsPayloadModel {
  final int schemaVersion;
  final DateTime? generatedAt;
  final String modelVersion;
  final String disclaimer;
  final CouponBankrollModel bankroll;
  final List<CouponModel> activeCoupons;
  final List<CouponModel> settledCoupons;

  const CouponsPayloadModel({
    this.schemaVersion = 1,
    this.generatedAt,
    this.modelVersion = 'dc_mle_v4_pure',
    this.disclaimer = CouponBankrollModel.defaultDisclaimer,
    this.bankroll = const CouponBankrollModel.empty(),
    this.activeCoupons = const <CouponModel>[],
    this.settledCoupons = const <CouponModel>[],
  });

  const CouponsPayloadModel.empty({
    this.bankroll = const CouponBankrollModel.empty(),
  })  : schemaVersion = 1,
        generatedAt = null,
        modelVersion = 'dc_mle_v4_pure',
        disclaimer = CouponBankrollModel.defaultDisclaimer,
        activeCoupons = const <CouponModel>[],
        settledCoupons = const <CouponModel>[];

  factory CouponsPayloadModel.fromJson(
    Map<String, dynamic>? json, {
    CouponBankrollModel? fallbackBankroll,
  }) {
    if (json == null) {
      return CouponsPayloadModel.empty(
        bankroll: fallbackBankroll ?? const CouponBankrollModel.empty(),
      );
    }

    final rawBankroll = json['bankroll'];
    final bankroll = rawBankroll is Map
        ? CouponBankrollModel.fromJson(Map<String, dynamic>.from(rawBankroll))
        : (fallbackBankroll ?? const CouponBankrollModel.empty());

    final parsedActive = <CouponModel>[];
    final rawActive = json['active_coupons'];
    if (rawActive is List) {
      for (final item in rawActive) {
        if (item is Map) {
          parsedActive.add(
            CouponModel.fromJson(Map<String, dynamic>.from(item)),
          );
        }
      }
    }

    final parsedSettled = <CouponModel>[];
    final rawSettled = json['settled_coupons'];
    if (rawSettled is List) {
      for (final item in rawSettled) {
        if (item is Map) {
          parsedSettled.add(
            CouponModel.fromJson(Map<String, dynamic>.from(item)),
          );
        }
      }
    }

    final rawGenAt = _parseString(json['generated_at']);
    final parsedGenAt =
        rawGenAt.isEmpty ? null : DateTime.tryParse(rawGenAt)?.toUtc();

    return CouponsPayloadModel(
      schemaVersion: _parseNonNegativeInt(json['schema_version'], 1),
      generatedAt: parsedGenAt,
      modelVersion: _parseString(json['model_version'], 'dc_mle_v4_pure'),
      disclaimer: _parseString(json['disclaimer'], bankroll.disclaimer),
      bankroll: bankroll,
      activeCoupons: parsedActive,
      settledCoupons: parsedSettled,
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
