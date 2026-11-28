enum PlayerPosition {
  gk('GK', 'Kaleci'),
  def('DEF', 'Defans'),
  mid('MID', 'Orta Saha'),
  fw('FW', 'Forvet');

  final String code;
  final String labelTr;
  const PlayerPosition(this.code, this.labelTr);

  static PlayerPosition fromCode(String? raw) {
    final normalized = (raw ?? '').trim().toUpperCase();
    for (final item in PlayerPosition.values) {
      if (item.code == normalized) return item;
    }
    return PlayerPosition.mid;
  }
}

enum ImpactLevel {
  high('HIGH', 'Yüksek Etki'),
  medium('MEDIUM', 'Orta Etki'),
  low('LOW', 'Düşük Etki');

  final String code;
  final String labelTr;
  const ImpactLevel(this.code, this.labelTr);

  static ImpactLevel fromCode(String? raw) {
    final normalized = (raw ?? '').trim().toUpperCase();
    for (final item in ImpactLevel.values) {
      if (item.code == normalized) return item;
    }
    return ImpactLevel.medium;
  }
}

class InjuryModel {
  final int id;
  final int teamId;
  final String playerName;
  final PlayerPosition position;
  final String reason;
  final String? returnDate;
  final ImpactLevel impactLevel;
  final bool verifiedByMultipleSources;
  final List<String> sources;
  final double? minutesShare;
  final int? goals;
  final int? assists;
  final double? goalContributionShare;
  final double? importanceScore;
  final String? playerRoleLabel;

  const InjuryModel({
    required this.id,
    required this.teamId,
    required this.playerName,
    required this.position,
    required this.reason,
    this.returnDate,
    required this.impactLevel,
    this.verifiedByMultipleSources = false,
    this.sources = const <String>[],
    this.minutesShare,
    this.goals,
    this.assists,
    this.goalContributionShare,
    this.importanceScore,
    this.playerRoleLabel,
  });

  bool get hasPlayerStats =>
      minutesShare != null ||
      goals != null ||
      assists != null ||
      (playerRoleLabel != null && playerRoleLabel!.isNotEmpty);

  String? get formattedStatsSummary {
    final parts = <String>[];
    if (minutesShare != null && minutesShare!.isFinite) {
      parts.add('%${(minutesShare! * 100).round()} süre');
    }
    if (goals != null || assists != null) {
      final g = goals ?? 0;
      final a = assists ?? 0;
      if (g > 0 || a > 0 || parts.isEmpty) {
        parts.add('${g}G ${a}A');
      }
    }
    if (goalContributionShare != null &&
        goalContributionShare!.isFinite &&
        goalContributionShare! >= 0.15) {
      parts.add('%${(goalContributionShare! * 100).round()} gol payı');
    }
    return parts.isEmpty ? null : parts.join(' • ');
  }

  String get formattedReturnDate {
    final value = returnDate?.trim();
    if (value == null || value.isEmpty) return 'Belirsiz';
    return value;
  }

  static List<String> _parseSources(dynamic raw) {
    if (raw is! List) return const <String>[];
    return raw
        .map((item) => item?.toString().trim() ?? '')
        .where((s) => s.isNotEmpty)
        .toList();
  }

  static double? _parseDoubleOrNull(dynamic raw) {
    if (raw is num) return raw.isFinite ? raw.toDouble() : null;
    if (raw is String) {
      final parsed = double.tryParse(raw.trim());
      return (parsed != null && parsed.isFinite) ? parsed : null;
    }
    return null;
  }

  static int? _parseIntOrNull(dynamic raw) {
    if (raw is num) return raw.isFinite ? raw.toInt() : null;
    if (raw is String) {
      final trimmed = raw.trim();
      return int.tryParse(trimmed) ?? double.tryParse(trimmed)?.toInt();
    }
    return null;
  }

  static String? _parseNullableString(dynamic raw) {
    if (raw == null) return null;
    final trimmed = raw.toString().trim();
    return trimmed.isEmpty ? null : trimmed;
  }

  factory InjuryModel.fromJson(Map<String, dynamic> json) {
    final parsedSources = _parseSources(json['sources']);
    final rawVerified = json['verified_by_multiple_sources'];
    final verified = rawVerified is bool
        ? rawVerified
        : parsedSources.length >= 2;

    return InjuryModel(
      id: (json['id'] as num?)?.toInt() ?? 0,
      teamId: (json['team_id'] as num?)?.toInt() ?? 0,
      playerName: (json['player_name'] ?? '').toString(),
      position: PlayerPosition.fromCode(json['position']?.toString()),
      reason: (json['reason'] ?? 'Sakatlık').toString(),
      returnDate: json['return_date']?.toString(),
      impactLevel: ImpactLevel.fromCode(json['impact_level']?.toString()),
      verifiedByMultipleSources: verified,
      sources: parsedSources,
      minutesShare: _parseDoubleOrNull(json['minutes_share']),
      goals: _parseIntOrNull(json['goals']),
      assists: _parseIntOrNull(json['assists']),
      goalContributionShare: _parseDoubleOrNull(
        json['goal_contribution_share'],
      ),
      importanceScore: _parseDoubleOrNull(json['importance_score']),
      playerRoleLabel: _parseNullableString(json['player_role_label']),
    );
  }
}
