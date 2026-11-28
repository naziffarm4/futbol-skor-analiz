import 'package:flutter/material.dart';

import '../config/constants.dart';
import '../config/theme.dart';
import '../models/coupon_model.dart';
import '../models/track_record_model.dart';
import '../widgets/glossary_sheet.dart';
import 'track_record_screen.dart';

class CouponsScreen extends StatelessWidget {
  final CouponsPayloadModel coupons;
  final TrackRecordModel trackRecord;
  final bool isOfflineCache;

  const CouponsScreen({
    super.key,
    required this.coupons,
    this.trackRecord = const TrackRecordModel.empty(),
    this.isOfflineCache = false,
  });

  void _openTrackRecord(BuildContext context) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => TrackRecordScreen(
          trackRecord: trackRecord,
          coupons: coupons,
          isOfflineCache: isOfflineCache,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final supported = AppConstants.supportedLeagues;
    final flagsById = <String, String>{
      for (final l in supported) l.id: l.flag,
    };
    final namesById = <String, String>{
      for (final l in supported) l.id: l.name,
    };

    return Scaffold(
      appBar: AppBar(
        titleSpacing: 12,
        title: const Text(
          'Sanal İddaa Kuponları',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        actions: [
          IconButton(
            key: const ValueKey('open_glossary_button'),
            visualDensity: VisualDensity.compact,
            style: IconButton.styleFrom(
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              minimumSize: const Size(30, 30),
              padding: const EdgeInsets.symmetric(horizontal: 4),
            ),
            tooltip: 'Terimler Sözlüğü',
            onPressed: () => showGlossarySheet(context),
            icon: const Icon(Icons.help_outline_rounded, size: 18),
          ),
        ],
      ),
      body: SingleChildScrollView(
        key: const ValueKey('coupons_scroll'),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildDisclaimerBanner(),
            const SizedBox(height: 16),
            _buildBankrollCard(context),
            const SizedBox(height: 20),
            _buildSectionHeader(
              icon: Icons.lock_clock_rounded,
              iconColor: AppColors.neonGreen,
              title: 'Aktif Dondurulmuş Kuponlar',
              count: coupons.activeCoupons.length,
            ),
            const SizedBox(height: 10),
            if (coupons.activeCoupons.isEmpty)
              _buildInfoCard(
                key: const ValueKey('active_coupons_empty_card'),
                icon: Icons.inbox_rounded,
                color: AppColors.neonBlue,
                message:
                    'Bu hafta için henüz dondurulmuş aktif sanal kupon bulunmuyor.',
              )
            else
              for (var i = 0; i < coupons.activeCoupons.length; i++) ...[
                if (i > 0) const SizedBox(height: 14),
                _CouponCard(
                  coupon: coupons.activeCoupons[i],
                  flagsById: flagsById,
                  namesById: namesById,
                  isSettledCard: false,
                ),
              ],
            const SizedBox(height: 22),
            _buildSectionHeader(
              icon: Icons.history_rounded,
              iconColor: AppColors.neonBlue,
              title: 'Sonuçlanmış Geçmiş Kuponlar',
              count: coupons.settledCoupons.length,
            ),
            const SizedBox(height: 10),
            if (coupons.settledCoupons.isEmpty)
              _buildInfoCard(
                key: const ValueKey('settled_coupons_empty_card'),
                icon: Icons.schedule_rounded,
                color: AppColors.textSecondary,
                message:
                    'Tüm bacakları tamamlanan kuponlar otomatik olarak burada sonuçlandırılır.',
              )
            else
              for (var i = 0; i < coupons.settledCoupons.length; i++) ...[
                if (i > 0) const SizedBox(height: 14),
                _CouponCard(
                  coupon: coupons.settledCoupons[i],
                  flagsById: flagsById,
                  namesById: namesById,
                  isSettledCard: true,
                ),
              ],
            const SizedBox(height: 20),
            const Text(
              AppConstants.statisticalDisclaimer,
              textAlign: TextAlign.center,
              style: TextStyle(
                color: AppColors.textMuted,
                fontSize: 11.5,
                height: 1.4,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildDisclaimerBanner() {
    final text = coupons.disclaimer.isNotEmpty
        ? coupons.disclaimer
        : CouponBankrollModel.defaultDisclaimer;

    return Container(
      key: const ValueKey('coupons_disclaimer_banner'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.neonOrange.withValues(alpha: 0.11),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: AppColors.neonOrange.withValues(alpha: 0.45),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              const Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.shield_outlined,
                    size: 16,
                    color: AppColors.neonOrange,
                  ),
                  SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      'Paper-Trading Deney Karnesi',
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        color: AppColors.neonOrange,
                        fontSize: 12.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ],
              ),
              if (isOfflineCache)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.neonOrange.withValues(alpha: 0.18),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: const Text(
                    'Çevrimdışı Önbellek',
                    style: TextStyle(
                      color: AppColors.neonOrange,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            text,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 12.5,
              height: 1.4,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildBankrollCard(BuildContext context) {
    final b = coupons.bankroll;
    final profitColor = b.netProfit > 0.005
        ? AppColors.neonGreen
        : (b.netProfit < -0.005 ? AppColors.coralRed : AppColors.textPrimary);
    final roiColor = b.roiPct == null
        ? AppColors.neonBlue
        : (b.roiPct! > 0.005
            ? AppColors.neonGreen
            : (b.roiPct! < -0.005 ? AppColors.coralRed : AppColors.textPrimary));
    final bankrollColor = b.currentBankroll >= b.initialBankroll - 0.005
        ? AppColors.neonGreen
        : AppColors.neonOrange;

    return Container(
      key: const ValueKey('coupons_bankroll_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(
                Icons.account_balance_wallet_rounded,
                size: 18,
                color: AppColors.neonGreen,
              ),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Sanal Kasa & %ROI Özeti',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              InfoBadgeButton(code: 'ROI', iconSize: 14),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _BankrollStatBox(
                  label: 'Başlangıç Kasası',
                  value: b.formattedInitialBankroll,
                  valueColor: AppColors.textPrimary,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _BankrollStatBox(
                  label: 'Güncel Sanal Kasa',
                  value: b.formattedCurrentBankroll,
                  valueColor: bankrollColor,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _BankrollStatBox(
                  label: 'Net Kâr / Zarar',
                  value: b.formattedNetProfit,
                  valueColor: profitColor,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _BankrollStatBox(
                  label: '%ROI',
                  value: b.formattedRoi,
                  valueColor: roiColor,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _CouponCountChip(
                  label: 'Kazanılan',
                  count: b.wonCouponsCount,
                  color: AppColors.neonGreen,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _CouponCountChip(
                  label: 'Kaybedilen',
                  count: b.lostCouponsCount,
                  color: AppColors.coralRed,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _CouponCountChip(
                  label: 'Bekleyen',
                  count: b.pendingCouponsCount,
                  color: AppColors.neonBlue,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Material(
            color: AppColors.neonBlue.withValues(alpha: 0.14),
            borderRadius: BorderRadius.circular(12),
            child: InkWell(
              key: const ValueKey('coupons_open_track_record_button'),
              borderRadius: BorderRadius.circular(12),
              onTap: () => _openTrackRecord(context),
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 10,
                ),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: AppColors.neonBlue.withValues(alpha: 0.4),
                  ),
                ),
                child: const Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      Icons.insights_rounded,
                      size: 16,
                      color: AppColors.neonBlue,
                    ),
                    SizedBox(width: 6),
                    Flexible(
                      child: Text(
                        'Canlı Performans Karnesini Aç',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: AppColors.neonBlue,
                          fontSize: 12.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSectionHeader({
    required IconData icon,
    required Color iconColor,
    required String title,
    required int count,
  }) {
    return Row(
      children: [
        Icon(icon, size: 18, color: iconColor),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 15,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
        const SizedBox(width: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
          decoration: BoxDecoration(
            color: AppColors.cardElevated,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppColors.border),
          ),
          child: Text(
            '$count',
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildInfoCard({
    required Key key,
    required IconData icon,
    required Color color,
    required String message,
  }) {
    return Container(
      key: key,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          Icon(icon, size: 22, color: color),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              message,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 12.5,
                height: 1.4,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _BankrollStatBox extends StatelessWidget {
  final String label;
  final String value;
  final Color valueColor;

  const _BankrollStatBox({
    required this.label,
    required this.value,
    required this.valueColor,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 5),
          Text(
            value,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              color: valueColor,
              fontSize: 16.5,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    );
  }
}

class _CouponCountChip extends StatelessWidget {
  final String label;
  final int count;
  final Color color;

  const _CouponCountChip({
    required this.label,
    required this.count,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Column(
        children: [
          Text(
            '$count',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              color: color,
              fontSize: 15,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }
}

class _CouponCard extends StatelessWidget {
  final CouponModel coupon;
  final Map<String, String> flagsById;
  final Map<String, String> namesById;
  final bool isSettledCard;

  const _CouponCard({
    required this.coupon,
    required this.flagsById,
    required this.namesById,
    required this.isSettledCard,
  });

  Color _sourceBadgeColor(String label) {
    switch (label) {
      case 'Resmi İddaa':
        return AppColors.neonGreen;
      case 'Avrupa Yedeği':
        return AppColors.neonOrange;
      default:
        return AppColors.neonBlue;
    }
  }

  @override
  Widget build(BuildContext context) {
    final sourceLabel = coupon.oddsSourceLabelTr;
    final sourceColor = _sourceBadgeColor(sourceLabel);
    final mbsColor =
        coupon.mbsSatisfied ? AppColors.neonGreen : AppColors.coralRed;

    final frozenText = AppConstants.formatShortTimestampTr(
      coupon.frozenAtDateTime,
    );
    final lockLine = frozenText.isNotEmpty
        ? 'Maç öncesi donduruldu • $frozenText'
        : 'Maç öncesi donduruldu';

    final isWon = coupon.isWon;
    final isLost = coupon.isLost;
    final settledAccent = isWon
        ? AppColors.neonGreen
        : (isLost ? AppColors.coralRed : AppColors.border);

    return Container(
      key: ValueKey('coupon_card_${coupon.couponId}'),
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: isSettledCard
              ? settledAccent.withValues(alpha: 0.5)
              : AppColors.border,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            coupon.title,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 14.5,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              _CouponPill(
                text: coupon.mbsBadgeLabel,
                color: mbsColor,
                termCode: 'MBS',
              ),
              _CouponPill(
                text: sourceLabel,
                color: sourceColor,
              ),
              if (coupon.roundKey.isNotEmpty)
                _CouponPill(
                  text: coupon.roundKey,
                  color: AppColors.textSecondary,
                ),
              if (isSettledCard && (isWon || isLost)) ...[
                _CouponPill(
                  text: isWon ? 'KAZANDI' : 'KAYBETTİ',
                  color: isWon ? AppColors.neonGreen : AppColors.coralRed,
                ),
                _CouponPill(
                  text:
                      '${CouponBankrollModel.formatSignedPoints(coupon.effectiveNetProfit)} Puan',
                  color: isWon ? AppColors.neonGreen : AppColors.coralRed,
                ),
              ],
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              const Icon(
                Icons.verified_user_rounded,
                size: 13,
                color: AppColors.neonBlue,
              ),
              const SizedBox(width: 5),
              Expanded(
                child: Text(
                  lockLine,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textMuted,
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (var i = 0; i < coupon.selections.length; i++) ...[
            if (i > 0) const SizedBox(height: 10),
            _CouponLegTile(
              leg: coupon.selections[i],
              flag: flagsById[coupon.selections[i].normalizedLeagueId] ?? '',
              fallbackLeagueName:
                  namesById[coupon.selections[i].normalizedLeagueId] ?? '',
            ),
          ],
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _FooterMetric(
                        label: 'Toplam Oran',
                        value: coupon.totalOdds.toStringAsFixed(2),
                        valueColor: AppColors.neonBlue,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _FooterMetric(
                        label: 'Sanal Birim',
                        value:
                            '${CouponBankrollModel.formatPoints(coupon.stake)} Puan',
                        valueColor: AppColors.textPrimary,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: _FooterMetric(
                        label: 'Birleşik Model & EV',
                        termCode: 'EV',
                        value:
                            '${coupon.formattedCombinedProb} • ${coupon.formattedCombinedEv}',
                        valueColor: coupon.combinedEv >= 0
                            ? AppColors.neonGreen
                            : AppColors.neonOrange,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _FooterMetric(
                        label: 'Potansiyel Kazanç',
                        value:
                            '${CouponBankrollModel.formatPoints(coupon.potentialReturn)} Puan',
                        valueColor: AppColors.neonGreen,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CouponLegTile extends StatelessWidget {
  final CouponLegModel leg;
  final String flag;
  final String fallbackLeagueName;

  const _CouponLegTile({
    required this.leg,
    required this.flag,
    required this.fallbackLeagueName,
  });

  Color _legStatusColor(String status) {
    switch (status.toUpperCase()) {
      case 'WON':
        return AppColors.neonGreen;
      case 'LOST':
        return AppColors.coralRed;
      case 'VOID':
      case 'CANCELLED':
        return AppColors.neonOrange;
      default:
        return AppColors.textSecondary;
    }
  }

  @override
  Widget build(BuildContext context) {
    final leagueText = leg.leagueName.isNotEmpty
        ? leg.leagueName
        : (fallbackLeagueName.isNotEmpty ? fallbackLeagueName : leg.leagueId);
    final kickoffText = AppConstants.formatShortTimestampTr(
      leg.kickoffDateTime,
    );
    final headerParts = <String>[
      if (flag.isNotEmpty) '$flag $leagueText' else leagueText,
      if (kickoffText.isNotEmpty) kickoffText,
    ];
    final evPositive = leg.edgeEv >= 0;
    final statusColor = _legStatusColor(leg.legStatus);

    return Container(
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            headerParts.join(' • '),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            '${leg.homeTeam} vs ${leg.awayTeam}',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 13.5,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              _CouponPill(
                text: leg.displaySelection,
                color: AppColors.neonGreen,
              ),
              _CouponPill(
                text: leg.formattedOdds,
                color: AppColors.neonBlue,
              ),
              _CouponPill(
                text: leg.formattedModelProb,
                color: AppColors.textPrimary,
              ),
              _CouponPill(
                text: leg.formattedEv,
                color: evPositive ? AppColors.neonGreen : AppColors.neonOrange,
                termCode: 'EV',
              ),
              _CouponPill(
                text: leg.mbs == 1 ? 'MBS 1 (Tek Maç)' : leg.mbsLabel,
                color: AppColors.textSecondary,
                termCode: 'MBS',
              ),
              _CouponPill(
                text: leg.statusLabelTr,
                color: statusColor,
              ),
              if (leg.actualResult != null && leg.actualResult!.isNotEmpty)
                _CouponPill(
                  text: 'Sonuç: ${leg.actualResult}',
                  color: statusColor,
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _CouponPill extends StatelessWidget {
  final String text;
  final Color color;
  final String? termCode;

  const _CouponPill({
    required this.text,
    required this.color,
    this.termCode,
  });

  @override
  Widget build(BuildContext context) {
    final pill = Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3.5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(7),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: color,
          fontSize: 11,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
    if (termCode == null) return pill;
    // (i) rozetli terim yardımı: tüm pill dokunulabilir.
    return Material(
      color: Colors.transparent,
      child: InkWell(
        key: ValueKey('term_badge_$termCode'),
        borderRadius: BorderRadius.circular(7),
        onTap: () => showTermHelpSheet(context, termCode!),
        child: pill,
      ),
    );
  }
}

class _FooterMetric extends StatelessWidget {
  final String label;
  final String value;
  final Color valueColor;
  final String? termCode;

  const _FooterMetric({
    required this.label,
    required this.value,
    required this.valueColor,
    this.termCode,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: AppColors.textMuted,
                  fontSize: 10.5,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            if (termCode != null)
              InfoBadgeButton(code: termCode!, iconSize: 13),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          value,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            color: valueColor,
            fontSize: 12.5,
            fontWeight: FontWeight.w800,
          ),
        ),
      ],
    );
  }
}
