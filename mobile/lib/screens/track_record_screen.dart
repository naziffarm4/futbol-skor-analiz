import 'package:flutter/material.dart';

import '../config/constants.dart';
import '../config/theme.dart';
import '../models/coupon_model.dart';
import '../models/league_model.dart';
import '../models/track_record_model.dart';
import '../widgets/glossary_sheet.dart';
import 'coupons_screen.dart';

class TrackRecordScreen extends StatelessWidget {
  final TrackRecordModel trackRecord;
  final CouponsPayloadModel? coupons;
  final bool isOfflineCache;

  const TrackRecordScreen({
    super.key,
    required this.trackRecord,
    this.coupons,
    this.isOfflineCache = false,
  });

  static String _fmtPct(double? rate) {
    if (rate == null || !rate.isFinite) return '-';
    return '%${(rate * 100).toStringAsFixed(1)}';
  }

  static String _fmtDec(double? val, [int digits = 4]) {
    if (val == null || !val.isFinite) return '-';
    return val.toStringAsFixed(digits);
  }

  static String _fmtSignedDec(double? val, [int digits = 4]) {
    if (val == null || !val.isFinite) return '-';
    final prefix = val > 0 ? '+' : '';
    return '$prefix${val.toStringAsFixed(digits)}';
  }

  @override
  Widget build(BuildContext context) {
    final supported = AppConstants.supportedLeagues;
    final flagsById = <String, String>{
      for (final l in supported) l.id: l.flag,
    };

    return Scaffold(
      appBar: AppBar(
        titleSpacing: 12,
        title: const Text(
          'Canlı Performans Karnesi',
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
        key: const ValueKey('track_record_scroll'),
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildSummaryCard(),
            const SizedBox(height: 16),
            _buildCalibrationCard(),
            const SizedBox(height: 16),
            _buildCouponBankrollCard(context),
            const SizedBox(height: 16),
            if (trackRecord.settledCount == 0)
              _buildEmptyStateCard(supported)
            else ...[
              _buildMetricsCard(),
              if (trackRecord.vsMarketMetrics.matchesCount > 0) ...[
                const SizedBox(height: 16),
                _buildVsMarketCard(),
              ],
              const SizedBox(height: 16),
              _buildLeaguesCard(supported),
              if (trackRecord.recentSettled.isNotEmpty) ...[
                const SizedBox(height: 16),
                _buildRecentSettledCard(flagsById),
              ],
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

  Widget _buildSummaryCard() {
    final updatedText = AppConstants.formatShortTimestampTr(
      trackRecord.generatedAt,
    );

    return Container(
      key: const ValueKey('track_record_summary_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              _BadgePill(
                icon: Icons.auto_awesome_rounded,
                label: 'Saf Model • ${trackRecord.modelVersion}',
                color: AppColors.neonGreen,
              ),
              const _BadgePill(
                icon: Icons.verified_user_rounded,
                label: 'Maç Öncesi Dondurulmuş Defter',
                color: AppColors.neonBlue,
              ),
              if (isOfflineCache)
                const _BadgePill(
                  icon: Icons.offline_pin_rounded,
                  label: 'Çevrimdışı Önbellek',
                  color: AppColors.neonOrange,
                ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _SummaryStatBox(
                  title: 'Dondurulmuş Bekleyen',
                  value: '${trackRecord.pendingCount}',
                  unit: 'maç',
                  accentColor: AppColors.neonBlue,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _SummaryStatBox(
                  title: 'Sonuçlanan Canlı',
                  value: '${trackRecord.settledCount}',
                  unit: 'maç',
                  accentColor: AppColors.neonGreen,
                ),
              ),
            ],
          ),
          if (updatedText.isNotEmpty) ...[
            const SizedBox(height: 10),
            Text(
              'Son karne güncellemesi: $updatedText',
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11.5,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildCalibrationCard() {
    final cal = trackRecord.calibration;
    final statusColor = cal.active
        ? AppColors.neonGreen
        : (cal.source == 'live_ledger_neutral_locked'
            ? AppColors.neonOrange
            : AppColors.neonBlue);
    final statusLabel = cal.active ? 'Aktif' : 'Nötr Kilitli';
    final minReq = cal.minSamplesRequired > 0 ? cal.minSamplesRequired : 30;
    final needsMoreSamples = cal.settledMatchesUsed < minReq;
    final progress = (cal.settledMatchesUsed / minReq).clamp(0.0, 1.0);
    final hasLogLossPair = cal.logLossBefore != null && cal.logLossAfter != null;

    return Container(
      key: const ValueKey('track_record_calibration_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: statusColor.withValues(alpha: 0.38)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(
                Icons.tune_rounded,
                size: 18,
                color: statusColor,
              ),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Otomatik Kalibrasyon (Karneden Öğrenme)',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 14.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.cardElevated,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Text(
                      'T = ${cal.temperature.toStringAsFixed(2)}',
                      style: const TextStyle(
                        color: AppColors.textPrimary,
                        fontSize: 13,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                  InfoBadgeButton(code: 'TEMP', iconSize: 13),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 9,
                  vertical: 5,
                ),
                decoration: BoxDecoration(
                  color: statusColor.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: statusColor.withValues(alpha: 0.4),
                  ),
                ),
                child: Text(
                  statusLabel,
                  style: TextStyle(
                    color: statusColor,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            cal.sourceLabelTr,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12.5,
              fontWeight: FontWeight.w600,
            ),
          ),
          if (needsMoreSamples) ...[
            const SizedBox(height: 10),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: LinearProgressIndicator(
                value: progress,
                minHeight: 6,
                backgroundColor: AppColors.cardElevated,
                valueColor: AlwaysStoppedAnimation<Color>(statusColor),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Eşik İlerlemesi: ${cal.settledMatchesUsed}/$minReq sonuçlanan maç (Aşırı-uyum kalkanı aktif)',
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11.5,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
          if (hasLogLossPair) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: AppColors.cardElevated,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppColors.border),
              ),
              child: Wrap(
                spacing: 8,
                runSpacing: 4,
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: const [
                      Text(
                        'Doğrulama Log-Loss',
                        style: TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 11.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      InfoBadgeButton(code: 'LOGLOSS', iconSize: 13),
                    ],
                  ),
                  Text(
                    'Önce: ${_fmtDec(cal.logLossBefore)} -> Sonra: ${_fmtDec(cal.logLossAfter)}',
                    style: TextStyle(
                      color: statusColor,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildCouponBankrollCard(BuildContext context) {
    final b = trackRecord.couponBankroll;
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
      key: const ValueKey('track_record_coupon_bankroll_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Row(
            children: [
              Icon(
                Icons.receipt_long_rounded,
                size: 18,
                color: AppColors.neonGreen,
              ),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Sanal İddaa Kasası & Kupon Karnesi',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 14.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: 'Güncel Sanal Kasa',
                  value: b.formattedCurrentBankroll,
                  subtitle: 'Başlangıç: ${b.formattedInitialBankroll}',
                  valueColor: bankrollColor,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: 'Net Kâr / Zarar',
                  value: b.formattedNetProfit,
                  subtitle:
                      'Birim: ${CouponBankrollModel.formatPoints(b.unitStake)} Puan',
                  valueColor: profitColor,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: 'Sanal Kasa %ROI',
                  termCode: 'ROI',
                  value: b.formattedRoi,
                  subtitle: 'İsabet: ${b.formattedWinRate}',
                  valueColor: roiColor,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: 'Kupon Dağılımı',
                  value: '${b.wonCouponsCount} Tuttu / ${b.lostCouponsCount} Yattı',
                  subtitle: 'Bekleyen: ${b.pendingCouponsCount} kupon',
                  valueColor: AppColors.neonBlue,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            b.disclaimer,
            style: const TextStyle(
              color: AppColors.textMuted,
              fontSize: 11.5,
              height: 1.35,
            ),
          ),
          if (coupons != null) ...[
            const SizedBox(height: 12),
            Material(
              color: AppColors.neonGreen.withValues(alpha: 0.14),
              borderRadius: BorderRadius.circular(10),
              child: InkWell(
                key: const ValueKey('track_record_open_coupons_button'),
                borderRadius: BorderRadius.circular(10),
                onTap: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => CouponsScreen(
                        coupons: coupons!,
                        trackRecord: trackRecord,
                        isOfflineCache: isOfflineCache,
                      ),
                    ),
                  );
                },
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 9,
                  ),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                      color: AppColors.neonGreen.withValues(alpha: 0.4),
                    ),
                  ),
                  child: const Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(
                        Icons.receipt_long_rounded,
                        size: 15,
                        color: AppColors.neonGreen,
                      ),
                      SizedBox(width: 6),
                      Flexible(
                        child: Text(
                          'Sanal Kuponları Gör',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: AppColors.neonGreen,
                            fontSize: 12,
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
        ],
      ),
    );
  }

  Widget _buildEmptyStateCard(List<LeagueModel> supported) {
    final hasPending = trackRecord.pendingCount > 0;
    final message = hasPending
        ? '${trackRecord.pendingCount} maçın tahmini maç başlamadan önce değiştirilemez şekilde donduruldu; maçlar tamamlandıkça canlı isabet ve RPS karnesi burada otomatik oluşacak.'
        : 'Henüz dondurulmuş veya sonuçlanmış maç bulunmuyor; ilk bülten güncellendiğinde tahminler maç öncesi dondurulacak.';

    return Container(
      key: const ValueKey('track_record_empty_state_card'),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: AppColors.neonBlue.withValues(alpha: 0.35),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: AppColors.neonBlue.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: const Icon(
                  Icons.lock_clock_rounded,
                  size: 22,
                  color: AppColors.neonBlue,
                ),
              ),
              const SizedBox(width: 12),
              const Expanded(
                child: Text(
                  'Prospektif Kanıt Döngüsü Aktif',
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            message,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 13,
              height: 1.45,
            ),
          ),
          if (trackRecord.byLeague.isNotEmpty) ...[
            const SizedBox(height: 14),
            const Divider(height: 1, color: AppColors.border),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final league in supported)
                  if (trackRecord.byLeague.containsKey(league.id))
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 6,
                      ),
                      decoration: BoxDecoration(
                        color: AppColors.cardElevated,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.border),
                      ),
                      child: Text(
                        '${league.flag} ${league.name}: ${trackRecord.byLeague[league.id]!.pendingCount} bekleyen',
                        style: const TextStyle(
                          color: AppColors.textPrimary,
                          fontSize: 11.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildMetricsCard() {
    final m = trackRecord.overallMetrics;
    final hasHt = m.htMatchesCount > 0;
    final htTop1Val = hasHt && m.hitHtFtTop1Rate != null
        ? _fmtPct(m.hitHtFtTop1Rate)
        : 'İY Bekleniyor';
    final htTop1Sub = hasHt
        ? '${m.hitHtFtTop1Count}/${m.htMatchesCount} İY verili maç'
        : 'İlk yarı skoru bekleniyor';
    final htTop3Val = hasHt && m.hitHtFtTop3Rate != null
        ? _fmtPct(m.hitHtFtTop3Rate)
        : 'İY Bekleniyor';
    final htTop3Sub = hasHt
        ? '${m.hitHtFtTop3Count}/${m.htMatchesCount} ilk 3 aday içinde'
        : 'İlk yarı skoru bekleniyor';

    return Container(
      key: const ValueKey('track_record_metrics_card'),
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
                Icons.analytics_rounded,
                size: 18,
                color: AppColors.neonGreen,
              ),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Canlı İsabet ve Kalibrasyon',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              Text(
                '${m.matchesCount} maç',
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: '1X2 İsabet',
                  termCode: 'MS1X2',
                  value: _fmtPct(m.hit1x2Rate),
                  subtitle: '${m.hit1x2Count}/${m.matchesCount} maç',
                  valueColor: AppColors.neonGreen,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: '1X2 RPS',
                  termCode: 'RPS',
                  value: _fmtDec(m.rps1x2),
                  subtitle:
                      'Brier ${_fmtDec(m.brier1x2, 3)} • Log-Loss ${_fmtDec(m.logLoss1x2, 2)}',
                  valueColor: AppColors.neonBlue,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: '2.5 Üst/Alt İsabet',
                  termCode: 'O25',
                  value: _fmtPct(m.hitOver25Rate),
                  subtitle:
                      '${m.hitOver25Count}/${m.matchesCount} • Brier ${_fmtDec(m.brierOver25, 3)}',
                  valueColor: AppColors.textPrimary,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: 'KG Var/Yok',
                  termCode: 'KG',
                  value: _fmtPct(m.hitBttsRate),
                  subtitle: '${m.hitBttsCount}/${m.matchesCount} maç',
                  valueColor: AppColors.textPrimary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: "9'lu İY/MS Top-1",
                  termCode: 'IYMS',
                  value: htTop1Val,
                  subtitle: htTop1Sub,
                  valueColor:
                      hasHt ? AppColors.neonGreen : AppColors.textSecondary,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: "9'lu İY/MS Top-3",
                  termCode: 'IYMS',
                  value: htTop3Val,
                  subtitle: htTop3Sub,
                  valueColor:
                      hasHt ? AppColors.neonBlue : AppColors.textSecondary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          _MetricTile(
            label: 'Tam Skor İsabeti',
            value: _fmtPct(m.exactScoreRate),
            subtitle: '${m.exactScoreCount}/${m.matchesCount} tam skor',
            valueColor: AppColors.neonOrange,
          ),
        ],
      ),
    );
  }

  Widget _buildVsMarketCard() {
    final vm = trackRecord.vsMarketMetrics;
    final modelBeatsOrTies = vm.modelRps1x2 != null &&
        vm.marketRps1x2 != null &&
        vm.modelRps1x2! <= vm.marketRps1x2!;
    final highlightColor =
        modelBeatsOrTies ? AppColors.neonGreen : AppColors.neonOrange;
    final rpsVerdictText = modelBeatsOrTies
        ? 'Düşük RPS daha iyidir — Model önde'
        : 'Düşük RPS daha iyidir — Piyasa önde';

    return Container(
      key: const ValueKey('track_record_vs_market_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: highlightColor.withValues(alpha: 0.4),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(
                Icons.compare_arrows_rounded,
                size: 18,
                color: AppColors.neonBlue,
              ),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Saf Model vs Piyasa',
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
            ],
          ),
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: highlightColor.withValues(alpha: 0.14),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                '${vm.matchesCount} ortak maç • ΔRPS ${_fmtSignedDec(vm.rpsDelta)}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  color: highlightColor,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            rpsVerdictText,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: _MetricTile(
                  label: 'Saf Model RPS',
                  termCode: 'RPS',
                  value: _fmtDec(vm.modelRps1x2),
                  subtitle:
                      '1X2 ${_fmtPct(vm.modelHit1x2Rate)} • Log-Loss ${_fmtDec(vm.modelLogLoss1x2, 3)}',
                  valueColor: highlightColor,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _MetricTile(
                  label: 'Piyasa RPS',
                  value: _fmtDec(vm.marketRps1x2),
                  subtitle:
                      '1X2 ${_fmtPct(vm.marketHit1x2Rate)} • Log-Loss ${_fmtDec(vm.marketLogLoss1x2, 3)}',
                  valueColor: AppColors.textPrimary,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildLeaguesCard(List<LeagueModel> supported) {
    return Container(
      key: const ValueKey('track_record_leagues_card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Row(
            children: [
              Icon(
                Icons.emoji_events_rounded,
                size: 18,
                color: AppColors.neonOrange,
              ),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Lig Bazlı Performans Özeti',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (var i = 0; i < supported.length; i++) ...[
            if (i > 0)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 10),
                child: Divider(height: 1, color: AppColors.border),
              ),
            _buildLeagueRow(supported[i]),
          ],
        ],
      ),
    );
  }

  Widget _buildLeagueRow(LeagueModel league) {
    final lm =
        trackRecord.byLeague[league.id] ?? const TrackRecordMetrics.empty();
    final hasSettled = lm.matchesCount > 0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          '${league.flag} ${lm.leagueName.isNotEmpty ? lm.leagueName : league.name}',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            color: AppColors.textPrimary,
            fontSize: 13.5,
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 4),
        Wrap(
          spacing: 10,
          runSpacing: 4,
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              'Bekleyen: ${lm.pendingCount} • Sonuçlanan: ${lm.matchesCount}',
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 12,
              ),
            ),
            if (hasSettled)
              Text(
                '1X2 ${_fmtPct(lm.hit1x2Rate)} • RPS ${_fmtDec(lm.rps1x2)}',
                style: const TextStyle(
                  color: AppColors.neonGreen,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                ),
              )
            else
              const Text(
                'Beklemede',
                style: TextStyle(
                  color: AppColors.textMuted,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w600,
                ),
              ),
          ],
        ),
      ],
    );
  }

  Widget _buildRecentSettledCard(Map<String, String> flagsById) {
    return Container(
      key: const ValueKey('track_record_recent_list'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Row(
            children: [
              Icon(
                Icons.history_rounded,
                size: 18,
                color: AppColors.neonBlue,
              ),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Son Sonuçlanan Maçlar',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (var i = 0; i < trackRecord.recentSettled.length; i++) ...[
            if (i > 0) const SizedBox(height: 12),
            _SettledMatchTile(
              item: trackRecord.recentSettled[i],
              flag: flagsById[trackRecord.recentSettled[i].leagueId] ?? '',
            ),
          ],
        ],
      ),
    );
  }
}

class _BadgePill extends StatelessWidget {
  final IconData icon;
  final String label;
  final Color color;

  const _BadgePill({
    required this.icon,
    required this.label,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: color),
          const SizedBox(width: 5),
          Flexible(
            child: Text(
              label,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: color,
                fontSize: 11.5,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SummaryStatBox extends StatelessWidget {
  final String title;
  final String value;
  final String unit;
  final Color accentColor;

  const _SummaryStatBox({
    required this.title,
    required this.value,
    required this.unit,
    required this.accentColor,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 6),
          Row(
            crossAxisAlignment: CrossAxisAlignment.baseline,
            textBaseline: TextBaseline.alphabetic,
            children: [
              Flexible(
                child: Text(
                  value,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: accentColor,
                    fontSize: 22,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 4),
              Text(
                unit,
                style: const TextStyle(
                  color: AppColors.textMuted,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _MetricTile extends StatelessWidget {
  final String label;
  final String value;
  final String subtitle;
  final Color valueColor;
  final String? termCode;

  const _MetricTile({
    required this.label,
    required this.value,
    required this.subtitle,
    required this.valueColor,
    this.termCode,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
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
                    color: AppColors.textSecondary,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              if (termCode != null)
                InfoBadgeButton(
                  key: ValueKey('term_badge_$termCode'),
                  code: termCode!,
                  iconSize: 13,
                ),
            ],
          ),
          const SizedBox(height: 5),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              maxLines: 1,
              style: TextStyle(
                color: valueColor,
                fontSize: 18,
                fontWeight: FontWeight.w800,
              ),
            ),
          ),
          const SizedBox(height: 3),
          Text(
            subtitle,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textMuted,
              fontSize: 11,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }
}

class _SettledMatchTile extends StatelessWidget {
  final SettledMatchItem item;
  final String flag;

  const _SettledMatchTile({
    required this.item,
    required this.flag,
  });

  double? _predicted1x2Prob() {
    switch (item.predicted1x2.trim().toUpperCase()) {
      case '1':
        return item.pHome;
      case 'X':
        return item.pDraw;
      case '2':
        return item.pAway;
      default:
        return null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final kickoffText = AppConstants.formatShortTimestampTr(
      item.kickoffDateTime,
    );
    final leagueLabel = [
      if (flag.isNotEmpty) flag,
      if (item.leagueName.isNotEmpty) item.leagueName else item.leagueId,
    ].join(' ');
    final roundPart = item.round > 0 ? ' • ${item.round}. Hafta' : '';

    final predProb = _predicted1x2Prob();
    final predPctSuffix =
        (predProb != null && predProb.isFinite) ? ' (%${(predProb * 100).round()})' : '';
    final predictedTitle = 'Ana Tahmin: MS ${item.predicted1x2}$predPctSuffix';
    final predictedSub =
        'En Olası Skor: ${item.predictedScore} • İY/MS: ${item.predictedHtFt}';

    final actualTitle = 'Gerçek: ${item.actualScore} (MS ${item.actual1x2})';
    final actualHtFtText =
        (item.actualHtFt != null && item.actualHtFt!.isNotEmpty)
            ? item.actualHtFt!
            : '-';
    final actualSub = 'İY/MS: $actualHtFtText';

    final over25PickLabel = item.pOver25 != null
        ? (item.pOver25! >= 0.5 ? '2.5 Üst' : '2.5 Alt')
        : '2.5 Üst/Alt';
    final bttsPickLabel = item.pBttsYes != null
        ? (item.pBttsYes! >= 0.5 ? 'KG Var' : 'KG Yok')
        : 'KG';

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.cardElevated,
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
                  '$leagueLabel$roundPart',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              if (kickoffText.isNotEmpty) ...[
                const SizedBox(width: 8),
                Text(
                  kickoffText,
                  style: const TextStyle(
                    color: AppColors.textMuted,
                    fontSize: 11,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '${item.homeTeam} vs ${item.awayTeam}',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 14,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.symmetric(
              horizontal: 10,
              vertical: 8,
            ),
            decoration: BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(10),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  predictedTitle,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.neonBlue,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  predictedSub,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(
              horizontal: 10,
              vertical: 8,
            ),
            decoration: BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(10),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  actualTitle,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  actualSub,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              if (item.hit1x2 != null)
                _HitChip(
                  label: item.hit1x2! ? '✓ 1X2' : '✗ 1X2',
                  hit: item.hit1x2!,
                ),
              if (item.hitOver25 != null)
                _HitChip(
                  label: '${item.hitOver25! ? '✓' : '✗'} $over25PickLabel',
                  hit: item.hitOver25!,
                ),
              if (item.hitBtts != null)
                _HitChip(
                  label: '${item.hitBtts! ? '✓' : '✗'} $bttsPickLabel',
                  hit: item.hitBtts!,
                ),
              if (item.hitHtFtTop1 != null)
                _HitChip(
                  label: item.hitHtFtTop1! ? '✓ İY/MS' : '✗ İY/MS',
                  hit: item.hitHtFtTop1!,
                ),
              if (item.hitHtFtTop1 == false && item.hitHtFtTop3 == true)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 7,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.textSecondary.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(
                      color: AppColors.textSecondary.withValues(alpha: 0.35),
                    ),
                  ),
                  child: const Text(
                    'İlk 3 adaydaydı',
                    style: TextStyle(
                      color: AppColors.textSecondary,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              if (item.hitExactScore == true)
                const _HitChip(label: '✓ Tam Skor', hit: true),
              if (item.rps1x2 != null)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 7,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.neonBlue.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    'RPS ${item.rps1x2!.toStringAsFixed(4)}',
                    style: const TextStyle(
                      color: AppColors.neonBlue,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _HitChip extends StatelessWidget {
  final String label;
  final bool hit;

  const _HitChip({
    required this.label,
    required this.hit,
  });

  @override
  Widget build(BuildContext context) {
    final color = hit ? AppColors.neonGreen : AppColors.coralRed;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: 10.5,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
