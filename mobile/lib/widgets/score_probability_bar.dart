import 'package:flutter/material.dart';

import 'glossary_sheet.dart';
import '../config/theme.dart';
import '../models/prediction_model.dart';

class ScoreProbabilityBar extends StatelessWidget {
  final List<ScoreOption> topScores;
  final String? selectedScore;

  const ScoreProbabilityBar({
    super.key,
    required this.topScores,
    this.selectedScore,
  });

  static String _normalizeScore(String raw) =>
      raw.replaceAll(RegExp(r'\s+'), '');

  Color _barColorForIndex(int index) {
    switch (index) {
      case 0:
        return AppColors.neonGreen;
      case 1:
        return AppColors.neonBlue;
      default:
        return AppColors.neutralBar;
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = topScores.take(3).toList();
    final maxPercent = items.isEmpty
        ? 25.0
        : items
            .map((e) => e.percentage)
            .reduce((a, b) => a > b ? a : b)
            .clamp(10.0, 100.0);

    final normalizedSelected =
        selectedScore != null ? _normalizeScore(selectedScore!) : '';
    final showDivergenceNote = topScores.isNotEmpty &&
        normalizedSelected.isNotEmpty &&
        _normalizeScore(topScores.first.score) != normalizedSelected;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Row(
              children: [
                Icon(
                  Icons.stacked_bar_chart_rounded,
                  color: AppColors.neonGreen,
                  size: 20,
                ),
                SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Skor Olasılık Dağılımı (Top 3)',
                    style: TextStyle(
                      color: AppColors.textPrimary,
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
            if (showDivergenceNote) ...[
              const SizedBox(height: 6),
              Text(
                'Ham 2B matris sırası • Ana skor ($normalizedSelected) 1X2 yönüyle uyumludur',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w500,
                  height: 1.3,
                ),
              ),
            ],
            const SizedBox(height: 14),
            for (var i = 0; i < items.length; i++) ...[
              if (i > 0) const SizedBox(height: 12),
              _ScoreRow(
                rank: i + 1,
                option: items[i],
                barColor: _barColorForIndex(i),
                fillFactor:
                    (items[i].percentage / (maxPercent * 1.15)).clamp(0.08, 1.0),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _ScoreRow extends StatelessWidget {
  final int rank;
  final ScoreOption option;
  final Color barColor;
  final double fillFactor;

  const _ScoreRow({
    required this.rank,
    required this.option,
    required this.barColor,
    required this.fillFactor,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              width: 24,
              height: 24,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: barColor.withValues(alpha: 0.16),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Text(
                '$rank.',
                style: TextStyle(
                  color: barColor,
                  fontSize: 12,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            const SizedBox(width: 10),
            Text(
              option.formattedScore,
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 15,
                fontWeight: FontWeight.w800,
              ),
            ),
            const Spacer(),
            Text(
              option.formattedPercentage,
              style: TextStyle(
                color: barColor,
                fontSize: 14,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: LinearProgressIndicator(
            value: fillFactor,
            minHeight: 8,
            backgroundColor: AppColors.cardElevated,
            valueColor: AlwaysStoppedAnimation<Color>(barColor),
          ),
        ),
      ],
    );
  }
}

class MatchOutcomeSummaryCard extends StatelessWidget {
  final PredictionModel prediction;

  const MatchOutcomeSummaryCard({
    super.key,
    required this.prediction,
  });

  @override
  Widget build(BuildContext context) {
    final flexHome = (prediction.pHome * 1000).round().clamp(1, 1000);
    final flexDraw = (prediction.pDraw * 1000).round().clamp(1, 1000);
    final flexAway = (prediction.pAway * 1000).round().clamp(1, 1000);

    return Card(
      key: const ValueKey('match_outcome_summary_card'),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.pie_chart_rounded,
                  color: AppColors.neonGreen,
                  size: 20,
                ),
                const SizedBox(width: 8),
                const Expanded(
                  child: Text(
                    'Olasılık Özeti (1X2 • 2.5 • KG)',
                    style: TextStyle(
                      color: AppColors.textPrimary,
                      fontSize: 15.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            if (prediction.marketBlended)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                decoration: BoxDecoration(
                  color: AppColors.neonBlue.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: AppColors.neonBlue.withValues(alpha: 0.45),
                  ),
                ),
                child: const Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.auto_graph_rounded,
                      size: 13,
                      color: AppColors.neonBlue,
                    ),
                    SizedBox(width: 5),
                    Flexible(
                      child: Text(
                        'Piyasa + Poisson Harmanı',
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: AppColors.neonBlue,
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ],
                ),
              )
            else
              Container(
                key: const ValueKey('pure_model_badge'),
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                decoration: BoxDecoration(
                  color: AppColors.neonGreen.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: AppColors.neonGreen.withValues(alpha: 0.42),
                  ),
                ),
                child: const Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.verified_outlined,
                      size: 13,
                      color: AppColors.neonGreen,
                    ),
                    SizedBox(width: 5),
                    Flexible(
                      child: Text(
                        'Saf Model • Dixon-Coles MLE',
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: AppColors.neonGreen,
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: _OutcomeSegmentLabel(
                    title: 'MS 1',
                    value: prediction.pHomeText,
                    color: AppColors.neonGreen,
                    align: CrossAxisAlignment.start,
                  ),
                ),
                Expanded(
                  child: _OutcomeSegmentLabel(
                    title: 'MS X',
                    value: prediction.pDrawText,
                    color: AppColors.neonBlue,
                    align: CrossAxisAlignment.center,
                  ),
                ),
                Expanded(
                  child: _OutcomeSegmentLabel(
                    title: 'MS 2',
                    value: prediction.pAwayText,
                    color: AppColors.neonOrange,
                    align: CrossAxisAlignment.end,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: SizedBox(
                height: 10,
                child: Row(
                  children: [
                    Expanded(
                      flex: flexHome,
                      child: Container(color: AppColors.neonGreen),
                    ),
                    const SizedBox(width: 2),
                    Expanded(
                      flex: flexDraw,
                      child: Container(color: AppColors.neonBlue),
                    ),
                    const SizedBox(width: 2),
                    Expanded(
                      flex: flexAway,
                      child: Container(color: AppColors.neonOrange),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: _BinaryMarketTile(
                    primaryLabel: '2.5 Üst',
                    primaryValue: prediction.pOver25Text,
                    secondaryLabel: '2.5 Alt',
                    secondaryValue: prediction.pUnder25Text,
                    primaryRatio: prediction.pOver25,
                    accentColor: AppColors.neonGreen,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _BinaryMarketTile(
                    primaryLabel: 'KG Var',
                    primaryValue: prediction.pBttsYesText,
                    secondaryLabel: 'KG Yok',
                    secondaryValue: prediction.pBttsNoText,
                    primaryRatio: prediction.pBttsYes,
                    accentColor: AppColors.neonBlue,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _OutcomeSegmentLabel extends StatelessWidget {
  final String title;
  final String value;
  final Color color;
  final CrossAxisAlignment align;

  const _OutcomeSegmentLabel({
    required this.title,
    required this.value,
    required this.color,
    required this.align,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: align,
      children: [
        FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            title,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
        const SizedBox(height: 2),
        FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            value,
            style: TextStyle(
              color: color,
              fontSize: 14,
              fontWeight: FontWeight.w900,
            ),
          ),
        ),
      ],
    );
  }
}

class _BinaryMarketTile extends StatelessWidget {
  final String primaryLabel;
  final String primaryValue;
  final String secondaryLabel;
  final String secondaryValue;
  final double primaryRatio;
  final Color accentColor;

  const _BinaryMarketTile({
    required this.primaryLabel,
    required this.primaryValue,
    required this.secondaryLabel,
    required this.secondaryValue,
    required this.primaryRatio,
    required this.accentColor,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AppColors.cardElevated.withValues(alpha: 0.65),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  primaryLabel,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              const SizedBox(width: 4),
              Text(
                primaryValue,
                style: TextStyle(
                  color: accentColor,
                  fontSize: 12.5,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(5),
            child: LinearProgressIndicator(
              value: primaryRatio.clamp(0.0, 1.0),
              minHeight: 6,
              backgroundColor: AppColors.surface,
              valueColor: AlwaysStoppedAnimation<Color>(accentColor),
            ),
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                child: Text(
                  secondaryLabel,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              const SizedBox(width: 4),
              Text(
                secondaryValue,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class MarketComparisonCard extends StatelessWidget {
  final PredictionModel prediction;
  final MarketComparisonModel comparison;

  const MarketComparisonCard({
    super.key,
    required this.prediction,
    required this.comparison,
  });

  @override
  Widget build(BuildContext context) {
    final over25MarketText = comparison.pOver25Text;
    final effectiveEdgeOver25 = comparison.pOver25 != null
        ? (comparison.edgeOver25 ?? (prediction.pOver25 - comparison.pOver25!))
        : null;

    return Card(
      key: const ValueKey('market_comparison_card'),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.compare_arrows_rounded,
                  color: AppColors.neonBlue,
                  size: 19,
                ),
                const SizedBox(width: 8),
                const Expanded(
                  child: Text(
                    'Piyasa Kıyas / Fark (Value)',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: AppColors.textPrimary,
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                InfoBadgeButton(code: 'VALUE', iconSize: 14),
                if (comparison.bookmakerCount > 0) ...[
                  const SizedBox(width: 6),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 7,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.neonBlue.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: AppColors.neonBlue.withValues(alpha: 0.42),
                      ),
                    ),
                    child: Text(
                      '${comparison.bookmakerCount} kaynak',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: AppColors.neonBlue,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 4),
            const Text(
              'Modele karıştırılmaz • Saf Model vs Piyasa konsensüsü',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: AppColors.textSecondary,
                fontSize: 11,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _MarketComparisonCell(
                    label: 'MS 1',
                    modelText: prediction.pHomeText,
                    marketText: comparison.pHomeText,
                    edge: comparison.edgeHome,
                    edgeText: comparison.edgeHomeText,
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _MarketComparisonCell(
                    label: 'MS X',
                    modelText: prediction.pDrawText,
                    marketText: comparison.pDrawText,
                    edge: comparison.edgeDraw,
                    edgeText: comparison.edgeDrawText,
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _MarketComparisonCell(
                    label: 'MS 2',
                    modelText: prediction.pAwayText,
                    marketText: comparison.pAwayText,
                    edge: comparison.edgeAway,
                    edgeText: comparison.edgeAwayText,
                  ),
                ),
              ],
            ),
            if (over25MarketText != null && effectiveEdgeOver25 != null) ...[
              const SizedBox(height: 8),
              Container(
                key: const ValueKey('consensus_ou25_row'),
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 8,
                ),
                decoration: BoxDecoration(
                  color: AppColors.cardElevated.withValues(alpha: 0.65),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          '2.5 Üst',
                          style: TextStyle(
                            color: AppColors.textPrimary,
                            fontSize: 11.5,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        _ExperimentalMarketBadge(
                          key: ValueKey('experimental_badge_consensus_ou25'),
                        ),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Row(
                      children: [
                        Expanded(
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            alignment: Alignment.centerLeft,
                            child: Text(
                              'Model: ${prediction.pOver25Text} • Piyasa: $over25MarketText',
                              style: const TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Flexible(
                          flex: 0,
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            child: _EdgeBadge(
                              edge: effectiveEdgeOver25,
                              text: MarketComparisonModel.formatEdgePoints(
                                effectiveEdgeOver25,
                              ),
                              isExperimental: true,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
            if (comparison.hasIddaaOdds) ...[
              const SizedBox(height: 12),
              const Divider(height: 1),
              const SizedBox(height: 10),
              _IddaaOfficialOddsSection(comparison: comparison),
            ],
            const SizedBox(height: 10),
            const Row(
              key: ValueKey('market_simulation_disclaimer'),
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: EdgeInsets.only(top: 1.5),
                  child: Icon(
                    Icons.info_outline_rounded,
                    size: 12.5,
                    color: AppColors.textMuted,
                  ),
                ),
                SizedBox(width: 5),
                Expanded(
                  child: Text(
                    'Sanal simülasyon ve istatistiksel kıyas amaçlıdır; yatırım veya bahis tavsiyesi değildir.',
                    softWrap: true,
                    style: TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w500,
                      height: 1.3,
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _IddaaOfficialOddsSection extends StatelessWidget {
  final MarketComparisonModel comparison;

  const _IddaaOfficialOddsSection({required this.comparison});

  static String _formatPositiveEv(double ev) =>
      '+%${(ev * 100).toStringAsFixed(1)} EV';

  @override
  Widget build(BuildContext context) {
    final ou25Markets = <(String, double, double?)>[
      if (comparison.oddsOver25 != null)
        ('2.5 Üst', comparison.oddsOver25!, comparison.evOver25),
      if (comparison.oddsUnder25 != null)
        ('2.5 Alt', comparison.oddsUnder25!, comparison.evUnder25),
    ];
    final bttsMarkets = <(String, double, double?)>[
      if (comparison.oddsBttsYes != null)
        ('KG Var', comparison.oddsBttsYes!, comparison.evBttsYes),
      if (comparison.oddsBttsNo != null)
        ('KG Yok', comparison.oddsBttsNo!, comparison.evBttsNo),
    ];

    return Column(
      key: const ValueKey('iddaa_odds_section'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 6,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            const Text(
              'Resmi İddaa Oranları',
              style: TextStyle(
                color: AppColors.textPrimary,
                fontSize: 13,
                fontWeight: FontWeight.w800,
              ),
            ),
            if (comparison.oddsSource != null &&
                comparison.oddsSource!.isNotEmpty)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: AppColors.neonBlue.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(
                    color: AppColors.neonBlue.withValues(alpha: 0.42),
                  ),
                ),
                child: Text(
                  comparison.oddsSource!,
                  style: const TextStyle(
                    color: AppColors.neonBlue,
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            if (comparison.mbs != null)
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 6,
                      vertical: 2,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.neonOrange.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(
                        color: AppColors.neonOrange.withValues(alpha: 0.45),
                      ),
                    ),
                    child: Text(
                      'MBS ${comparison.mbs}',
                      style: const TextStyle(
                        color: AppColors.neonOrange,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                  InfoBadgeButton(
                    key: const ValueKey('term_badge_MBS'),
                    code: 'MBS',
                    iconSize: 13,
                  ),
                ],
              ),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'EV',
                  style: TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                InfoBadgeButton(
                  key: const ValueKey('term_badge_EV'),
                  code: 'EV',
                  iconSize: 13,
                ),
              ],
            ),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: _Iddaa1X2OddCell(
                label: 'MS 1',
                odds: comparison.oddsHome!,
                ev: comparison.evHome,
              ),
            ),
            const SizedBox(width: 6),
            Expanded(
              child: _Iddaa1X2OddCell(
                label: 'MS X',
                odds: comparison.oddsDraw!,
                ev: comparison.evDraw,
              ),
            ),
            const SizedBox(width: 6),
            Expanded(
              child: _Iddaa1X2OddCell(
                label: 'MS 2',
                odds: comparison.oddsAway!,
                ev: comparison.evAway,
              ),
            ),
          ],
        ),
        if (ou25Markets.isNotEmpty) ...[
          const SizedBox(height: 8),
          _ExperimentalSecondaryMarketGroup(
            key: const ValueKey('experimental_ou25_section'),
            title: '2.5 Üst / Alt',
            badgeKey: const ValueKey('experimental_badge_ou25'),
            markets: ou25Markets,
          ),
        ],
        if (bttsMarkets.isNotEmpty) ...[
          const SizedBox(height: 8),
          _ExperimentalSecondaryMarketGroup(
            key: const ValueKey('experimental_btts_section'),
            title: 'KG Var / Yok',
            badgeKey: const ValueKey('experimental_badge_btts'),
            markets: bttsMarkets,
          ),
        ],
      ],
    );
  }
}

class _ExperimentalSecondaryMarketGroup extends StatelessWidget {
  final String title;
  final Key badgeKey;
  final List<(String, double, double?)> markets;

  const _ExperimentalSecondaryMarketGroup({
    super.key,
    required this.title,
    required this.badgeKey,
    required this.markets,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 6,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              title,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 11,
                fontWeight: FontWeight.w700,
              ),
            ),
            _ExperimentalMarketBadge(key: badgeKey),
          ],
        ),
        const SizedBox(height: 5),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            for (final (label, odds, ev) in markets)
              _IddaaSecondaryOddTile(
                label: label,
                odds: odds,
                ev: ev,
              ),
          ],
        ),
      ],
    );
  }
}

class _ExperimentalMarketBadge extends StatelessWidget {
  const _ExperimentalMarketBadge({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 5.5, vertical: 1.5),
      decoration: BoxDecoration(
        color: AppColors.neonOrange.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(5),
        border: Border.all(
          color: AppColors.neonOrange.withValues(alpha: 0.45),
        ),
      ),
      child: const Text(
        'Deneysel',
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(
          color: AppColors.neonOrange,
          fontSize: 9.5,
          fontWeight: FontWeight.w800,
          letterSpacing: 0.15,
        ),
      ),
    );
  }
}

class _Iddaa1X2OddCell extends StatelessWidget {
  final String label;
  final double odds;
  final double? ev;

  const _Iddaa1X2OddCell({
    required this.label,
    required this.odds,
    this.ev,
  });

  @override
  Widget build(BuildContext context) {
    final hasPosEv = ev != null && ev! > 0.0;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 7),
      decoration: BoxDecoration(
        color: hasPosEv
            ? AppColors.neonGreen.withValues(alpha: 0.08)
            : AppColors.cardElevated.withValues(alpha: 0.65),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: hasPosEv
              ? AppColors.neonGreen.withValues(alpha: 0.45)
              : AppColors.border,
        ),
      ),
      child: Column(
        children: [
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              label,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 11,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          const SizedBox(height: 3),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              odds.toStringAsFixed(2),
              style: TextStyle(
                color: hasPosEv ? AppColors.neonGreen : AppColors.textPrimary,
                fontSize: 14,
                fontWeight: FontWeight.w900,
              ),
            ),
          ),
          if (hasPosEv) ...[
            const SizedBox(height: 4),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: _PositiveEvPill(
                text: _IddaaOfficialOddsSection._formatPositiveEv(ev!),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _IddaaSecondaryOddTile extends StatelessWidget {
  final String label;
  final double odds;
  final double? ev;

  const _IddaaSecondaryOddTile({
    required this.label,
    required this.odds,
    this.ev,
  });

  @override
  Widget build(BuildContext context) {
    final hasPosEv = ev != null && ev! > 0.0;
    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 260),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
        decoration: BoxDecoration(
          color: AppColors.cardElevated.withValues(alpha: 0.65),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: hasPosEv
                ? AppColors.neonOrange.withValues(alpha: 0.42)
                : AppColors.border,
          ),
        ),
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                label,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(width: 5),
              Text(
                odds.toStringAsFixed(2),
                style: const TextStyle(
                  color: AppColors.textPrimary,
                  fontSize: 12,
                  fontWeight: FontWeight.w900,
                ),
              ),
              if (hasPosEv) ...[
                const SizedBox(width: 5),
                _PositiveEvPill(
                  text: _IddaaOfficialOddsSection._formatPositiveEv(ev!),
                  isExperimental: true,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _PositiveEvPill extends StatelessWidget {
  final String text;
  final bool isExperimental;

  const _PositiveEvPill({
    required this.text,
    this.isExperimental = false,
  });

  @override
  Widget build(BuildContext context) {
    final accent = isExperimental ? AppColors.neonOrange : AppColors.neonGreen;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1.5),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(5),
        border: Border.all(
          color: accent.withValues(alpha: 0.48),
        ),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: accent,
          fontSize: 10,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}

class _MarketComparisonCell extends StatelessWidget {
  final String label;
  final String modelText;
  final String marketText;
  final double edge;
  final String edgeText;

  const _MarketComparisonCell({
    required this.label,
    required this.modelText,
    required this.marketText,
    required this.edge,
    required this.edgeText,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.cardElevated.withValues(alpha: 0.65),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        children: [
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              label,
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 11.5,
                fontWeight: FontWeight.w800,
              ),
            ),
          ),
          const SizedBox(height: 4),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              'Model: $modelText',
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          const SizedBox(height: 2),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              'Piyasa: $marketText',
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 11,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          const SizedBox(height: 6),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: _EdgeBadge(edge: edge, text: edgeText),
          ),
        ],
      ),
    );
  }
}

class _EdgeBadge extends StatelessWidget {
  final double edge;
  final String text;
  final bool isExperimental;

  const _EdgeBadge({
    required this.edge,
    required this.text,
    this.isExperimental = false,
  });

  static (Color, Color, Color) _colorsForEdge(
    double edge, {
    required bool isExperimental,
  }) {
    if (edge >= 0.02) {
      if (isExperimental) {
        return (
          AppColors.neonBlue,
          AppColors.neonBlue.withValues(alpha: 0.14),
          AppColors.neonBlue.withValues(alpha: 0.42),
        );
      }
      return (
        AppColors.neonGreen,
        AppColors.neonGreen.withValues(alpha: 0.14),
        AppColors.neonGreen.withValues(alpha: 0.45),
      );
    }
    if (edge <= -0.02) {
      return (
        AppColors.neonOrange,
        AppColors.neonOrange.withValues(alpha: 0.14),
        AppColors.neonOrange.withValues(alpha: 0.42),
      );
    }
    if (edge < -0.0005) {
      return (
        AppColors.textSecondary,
        AppColors.surface.withValues(alpha: 0.75),
        AppColors.border,
      );
    }
    if (edge > 0.0005) {
      return (
        AppColors.neonBlue,
        AppColors.neonBlue.withValues(alpha: 0.12),
        AppColors.neonBlue.withValues(alpha: 0.35),
      );
    }
    return (
      AppColors.textMuted,
      AppColors.surface.withValues(alpha: 0.65),
      AppColors.border,
    );
  }

  @override
  Widget build(BuildContext context) {
    final (fg, bg, border) = _colorsForEdge(
      edge,
      isExperimental: isExperimental,
    );
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: border),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: fg,
          fontSize: 11,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}

class HtFtProbabilityBar extends StatelessWidget {
  final List<HtFtOption> topHtFt;
  final List<HtFtOption> allHtFt;
  final String highlightedCode;

  const HtFtProbabilityBar({
    super.key,
    required this.topHtFt,
    this.allHtFt = const <HtFtOption>[],
    this.highlightedCode = '',
  });

  Color _barColorForIndex(int index) {
    switch (index) {
      case 0:
        return AppColors.neonGreen;
      case 1:
        return AppColors.neonBlue;
      default:
        return AppColors.neonOrange;
    }
  }

  HtFtOption _cellFor(String code, Map<String, HtFtOption> byCode) {
    return byCode[code] ??
        HtFtOption(
          code: code,
          label: HtFtOption.defaultLabelForCode(code),
          prob: 0.0,
        );
  }

  @override
  Widget build(BuildContext context) {
    final items = topHtFt.take(3).toList();
    final maxPercent = items.isEmpty
        ? 25.0
        : items
            .map((e) => e.percentage)
            .reduce((a, b) => a > b ? a : b)
            .clamp(10.0, 100.0);

    final byCode = <String, HtFtOption>{
      for (final item in topHtFt) HtFtOption.normalizeCode(item.code): item,
      for (final item in allHtFt) HtFtOption.normalizeCode(item.code): item,
    };
    final effectiveHighlight = highlightedCode.trim().isNotEmpty
        ? HtFtOption.normalizeCode(highlightedCode)
        : (items.isNotEmpty ? HtFtOption.normalizeCode(items.first.code) : '');
    final showDivergenceNote = topHtFt.isNotEmpty &&
        effectiveHighlight.isNotEmpty &&
        HtFtOption.normalizeCode(topHtFt.first.code) != effectiveHighlight;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.timeline_rounded,
                  color: AppColors.neonBlue,
                  size: 20,
                ),
                const SizedBox(width: 8),
                const Expanded(
                  child: Text(
                    'En Olası 3 İY/MS Senaryosu',
                    style: TextStyle(
                      color: AppColors.textPrimary,
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                InfoBadgeButton(code: 'IYMS', iconSize: 14),
              ],
            ),
            if (showDivergenceNote) ...[
              const SizedBox(height: 6),
              Text(
                'Ham olasılık sırası • Ana İY/MS ($effectiveHighlight) 1X2 yönüyle uyumludur',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w500,
                  height: 1.3,
                ),
              ),
            ],
            const SizedBox(height: 14),
            for (var i = 0; i < items.length; i++) ...[
              if (i > 0) const SizedBox(height: 12),
              _HtFtRow(
                option: items[i],
                barColor: _barColorForIndex(i),
                fillFactor:
                    (items[i].percentage / (maxPercent * 1.15)).clamp(0.08, 1.0),
              ),
            ],
            if (allHtFt.isNotEmpty) ...[
              const SizedBox(height: 16),
              const Divider(height: 1),
              const SizedBox(height: 14),
              const Text(
                'İlk Yarı / Maç Sonucu Tam Yüzdelik Matrisi (3×3)',
                style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  const SizedBox(
                    width: 36,
                    child: Text(
                      'İY\\MS',
                      style: TextStyle(
                        color: AppColors.textMuted,
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                  for (final ft in const <String>['1', 'X', '2']) ...[
                    const SizedBox(width: 6),
                    Expanded(
                      child: Center(
                        child: Text(
                          'MS $ft',
                          style: const TextStyle(
                            color: AppColors.textSecondary,
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
              const SizedBox(height: 6),
              for (final ht in const <String>['1', 'X', '2']) ...[
                if (ht != '1') const SizedBox(height: 6),
                Row(
                  children: [
                    SizedBox(
                      width: 36,
                      child: Text(
                        'İY $ht',
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    for (final ft in const <String>['1', 'X', '2']) ...[
                      const SizedBox(width: 6),
                      Expanded(
                        child: _HtFtMatrixCell(
                          option: _cellFor('$ht/$ft', byCode),
                          isHighlighted: '$ht/$ft' == effectiveHighlight,
                        ),
                      ),
                    ],
                  ],
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }
}

class _HtFtMatrixCell extends StatelessWidget {
  final HtFtOption option;
  final bool isHighlighted;

  const _HtFtMatrixCell({
    required this.option,
    required this.isHighlighted,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      key: ValueKey('ht_ft_cell_${option.code}'),
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 7),
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: isHighlighted
            ? AppColors.neonGreen.withValues(alpha: 0.16)
            : AppColors.cardElevated.withValues(alpha: 0.72),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: isHighlighted ? AppColors.neonGreen : AppColors.border,
          width: isHighlighted ? 1.5 : 1.0,
        ),
        boxShadow: isHighlighted
            ? [
                BoxShadow(
                  color: AppColors.neonGreen.withValues(alpha: 0.22),
                  blurRadius: 8,
                ),
              ]
            : null,
      ),
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Text.rich(
          TextSpan(
            children: [
              TextSpan(
                text: '${option.code}\n',
                style: TextStyle(
                  color: isHighlighted
                      ? AppColors.neonGreen
                      : AppColors.textSecondary,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  height: 1.2,
                ),
              ),
              TextSpan(
                text: option.percentText,
                style: TextStyle(
                  color: isHighlighted
                      ? AppColors.neonGreen
                      : AppColors.textPrimary,
                  fontSize: 13,
                  fontWeight: FontWeight.w900,
                  height: 1.25,
                ),
              ),
            ],
          ),
          textAlign: TextAlign.center,
        ),
      ),
    );
  }
}

class _HtFtRow extends StatelessWidget {
  final HtFtOption option;
  final Color barColor;
  final double fillFactor;

  const _HtFtRow({
    required this.option,
    required this.barColor,
    required this.fillFactor,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3.5),
              decoration: BoxDecoration(
                color: barColor.withValues(alpha: 0.16),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: barColor.withValues(alpha: 0.45)),
              ),
              child: Text(
                option.code,
                style: TextStyle(
                  color: barColor,
                  fontSize: 12.5,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                option.label,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: AppColors.textPrimary,
                  fontSize: 13.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Text(
              option.percentText,
              style: TextStyle(
                color: barColor,
                fontSize: 13.5,
                fontWeight: FontWeight.w800,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: LinearProgressIndicator(
            value: fillFactor,
            minHeight: 8,
            backgroundColor: AppColors.cardElevated,
            valueColor: AlwaysStoppedAnimation<Color>(barColor),
          ),
        ),
      ],
    );
  }
}
