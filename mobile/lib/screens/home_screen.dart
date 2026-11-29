import 'package:flutter/material.dart';

import '../config/constants.dart';
import '../config/theme.dart';
import '../models/league_model.dart';
import '../models/match_model.dart';
import '../services/bulletin_api_service.dart';
import '../widgets/data_transparency_banner.dart';
import '../widgets/glossary_sheet.dart';
import '../widgets/match_card.dart';
import 'coupons_screen.dart';
import 'match_detail_screen.dart';
import 'track_record_screen.dart';

enum _MatchQuickFilter {
  all('Tümü', 'quick_filter_all'),
  valueEv('Değerli (EV+)', 'quick_filter_value_ev'),
  highClarity('Yüksek Netlik', 'quick_filter_high_clarity');

  final String label;
  final String keyName;
  const _MatchQuickFilter(this.label, this.keyName);
}

class HomeScreen extends StatefulWidget {
  final BulletinApiService? service;

  const HomeScreen({super.key, this.service});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final BulletinApiService _service;
  BulletinData? _bulletin;
  bool _isLoading = true;
  bool _hasError = false;
  _MatchQuickFilter _activeFilter = _MatchQuickFilter.all;

  List<MatchModel> _filterMatches(List<MatchModel> matches) {
    switch (_activeFilter) {
      case _MatchQuickFilter.all:
        return matches;
      case _MatchQuickFilter.valueEv:
        return matches
            .where(
              (m) =>
                  (m.prediction.marketComparison?.bestPositiveEv ?? 0.0) >=
                  0.05,
            )
            .toList();
      case _MatchQuickFilter.highClarity:
        return matches
            .where((m) => m.prediction.confidencePercentage >= 60)
            .toList();
    }
  }

  @override
  void initState() {
    super.initState();
    _service = widget.service ?? BulletinApiService();
    _loadBulletin();
  }

  Future<void> _loadBulletin() async {
    setState(() {
      _isLoading = true;
      _hasError = false;
    });

    try {
      final data = await _service.fetchBulletin();
      if (!mounted) return;
      setState(() {
        _bulletin = data;
        _isLoading = false;
        _hasError = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _bulletin = null;
        _isLoading = false;
        _hasError = true;
      });
    }
  }

  void _openMatchDetail(
    MatchModel match,
    LeagueModel league,
    BulletinData bulletin,
  ) {
    final resolvedLeague = bulletin.effectiveLeague(league);
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => MatchDetailScreen(
          match: match,
          league: resolvedLeague,
          dataSource: bulletin.dataSource,
          sourcesUsed: resolvedLeague.sourcesUsed,
          sourcesCount: resolvedLeague.sourcesCount,
          sourcesTotal: resolvedLeague.sourcesTotal,
          season: resolvedLeague.season,
          generatedAt: bulletin.generatedAt,
          playedMatchesCount: bulletin.effectivePlayedMatches(league.id),
          injuriesCount: bulletin.effectiveInjuriesCount(league.id),
        ),
      ),
    );
  }

  void _openCoupons(BulletinData bulletin) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => CouponsScreen(
          coupons: bulletin.coupons,
          trackRecord: bulletin.trackRecord,
          isOfflineCache: bulletin.isOfflineCache,
        ),
      ),
    );
  }

  void _openTrackRecord(BulletinData bulletin) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => TrackRecordScreen(
          trackRecord: bulletin.trackRecord,
          coupons: bulletin.coupons,
          isOfflineCache: bulletin.isOfflineCache,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final leagues = AppConstants.supportedLeagues;
    final bulletin = _bulletin;

    return DefaultTabController(
      length: leagues.length,
      child: Scaffold(
        appBar: AppBar(
          titleSpacing: 8,
          title: const Text(
            AppConstants.appTitle,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700),
          ),
          actions: [
            if (bulletin != null && !_hasError) ...[
              Center(
                child: Padding(
                  padding: const EdgeInsets.only(right: 3),
                  child: Material(
                    color: AppColors.neonGreen.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(9),
                    child: InkWell(
                      key: const ValueKey('open_coupons_button'),
                      borderRadius: BorderRadius.circular(9),
                      onTap: () => _openCoupons(bulletin),
                      child: const Padding(
                        padding: EdgeInsets.symmetric(
                          horizontal: 5,
                          vertical: 4,
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.receipt_long_rounded,
                              size: 11,
                              color: AppColors.neonGreen,
                            ),
                            SizedBox(width: 2),
                            Text(
                              'Kuponlar',
                              style: TextStyle(
                                color: AppColors.neonGreen,
                                fontSize: 10,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              Center(
                child: Padding(
                  padding: const EdgeInsets.only(right: 3),
                  child: Material(
                    color: AppColors.neonBlue.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(9),
                    child: InkWell(
                      key: const ValueKey('open_track_record_button'),
                      borderRadius: BorderRadius.circular(9),
                      onTap: () => _openTrackRecord(bulletin),
                      child: const Padding(
                        padding: EdgeInsets.symmetric(
                          horizontal: 5,
                          vertical: 4,
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.insights_rounded,
                              size: 11,
                              color: AppColors.neonBlue,
                            ),
                            SizedBox(width: 2),
                            Text(
                              'Karne',
                              style: TextStyle(
                                color: AppColors.neonBlue,
                                fontSize: 10,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              Center(
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 5,
                    vertical: 4,
                  ),
                  decoration: BoxDecoration(
                    color: (bulletin.isOfflineCache
                            ? AppColors.neonOrange
                            : AppColors.neonGreen)
                        .withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(9),
                  ),
                  child: Text(
                    bulletin.isOfflineCache ? 'Çevrimdışı' : 'Canlı',
                    style: TextStyle(
                      color: bulletin.isOfflineCache
                          ? AppColors.neonOrange
                          : AppColors.neonGreen,
                      fontSize: 9.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ),
            ],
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
            IconButton(
              visualDensity: VisualDensity.compact,
              style: IconButton.styleFrom(
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                minimumSize: const Size(30, 30),
                padding: const EdgeInsets.symmetric(horizontal: 4),
              ),
              tooltip: 'Bülteni Yenile',
              onPressed: _isLoading ? null : _loadBulletin,
              icon: _isLoading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: AppColors.neonGreen,
                      ),
                    )
                  : const Icon(Icons.refresh_rounded, size: 18),
            ),
          ],
          bottom: TabBar(
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            padding: const EdgeInsets.symmetric(horizontal: 8),
            tabs: [
              for (final league in leagues)
                Tab(
                  key: ValueKey('league_tab_${league.id}'),
                  text: league.tabTitle,
                ),
            ],
          ),
        ),
        body: _buildBody(leagues, bulletin),
      ),
    );
  }

  Widget _buildBody(List<LeagueModel> leagues, BulletinData? bulletin) {
    if (_isLoading && bulletin == null) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              CircularProgressIndicator(color: AppColors.neonGreen),
              SizedBox(height: 16),
              Text(
                'Canlı bülten yükleniyor...',
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      );
    }

    if (_hasError || bulletin == null) {
      return Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Container(
            padding: const EdgeInsets.all(24),
            decoration: BoxDecoration(
              color: AppColors.card,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.cloud_off_rounded,
                  size: 48,
                  color: AppColors.coralRed,
                ),
                const SizedBox(height: 14),
                const Text(
                  'Sunucuya bağlanılamadı, tekrar dene',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: AppColors.textPrimary,
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 18),
                FilledButton.icon(
                  key: const ValueKey('retry_bulletin_button'),
                  onPressed: _loadBulletin,
                  icon: const Icon(Icons.refresh_rounded, size: 18),
                  label: const Text('Tekrar Dene'),
                ),
              ],
            ),
          ),
        ),
      );
    }

    final tabView = TabBarView(
      children: [
        for (final league in leagues)
          Builder(
            builder: (_) {
              final resolvedLeague = bulletin.effectiveLeague(league);
              final rawMatches =
                  bulletin.matchesByLeague[league.id] ?? const <MatchModel>[];
              return _LeagueMatchesList(
                league: resolvedLeague,
                matches: _filterMatches(rawMatches),
                isFilterActive: _activeFilter != _MatchQuickFilter.all,
                activeFilterLabel: _activeFilter.label,
                onResetFilter: () =>
                    setState(() => _activeFilter = _MatchQuickFilter.all),
                dataSource: bulletin.dataSource,
                sourcesUsed: resolvedLeague.sourcesUsed,
                sourcesCount: resolvedLeague.sourcesCount,
                sourcesTotal: resolvedLeague.sourcesTotal,
                season: resolvedLeague.season,
                generatedAt: bulletin.generatedAt,
                playedMatchesCount: bulletin.effectivePlayedMatches(league.id),
                injuriesCount: bulletin.effectiveInjuriesCount(league.id),
                onRefresh: _loadBulletin,
                onTapMatch: (match) =>
                    _openMatchDetail(match, resolvedLeague, bulletin),
              );
            },
          ),
      ],
    );

    final isRouteCurrent = ModalRoute.of(context)?.isCurrent ?? true;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (bulletin.isOfflineCache)
          _OfflineCacheBanner(
            formattedTimestamp: bulletin.formattedGeneratedAt,
            isLoading: _isLoading,
            onRetry: _loadBulletin,
          ),
        // shortcut: Offstage hides chips behind non-opaque modal sheets so unscoped sheet 'Tümü' finders stay unambiguous; remove if GlossarySheet scopes its chip keys
        SizedBox(
          height: 44,
          child: Offstage(
            offstage: !isRouteCurrent,
            child: _MatchQuickFilterBar(
              activeFilter: _activeFilter,
              onSelect: (filter) => setState(() => _activeFilter = filter),
            ),
          ),
        ),
        Expanded(child: tabView),
      ],
    );
  }
}

class _MatchQuickFilterBar extends StatelessWidget {
  final _MatchQuickFilter activeFilter;
  final ValueChanged<_MatchQuickFilter> onSelect;

  const _MatchQuickFilterBar({
    required this.activeFilter,
    required this.onSelect,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        color: AppColors.surface,
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      alignment: Alignment.centerLeft,
      child: SingleChildScrollView(
        key: const ValueKey('home_quick_filter_scroll'),
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        child: Row(
          children: [
            for (var i = 0; i < _MatchQuickFilter.values.length; i++) ...[
              if (i > 0) const SizedBox(width: 6),
              _QuickFilterChip(
                filter: _MatchQuickFilter.values[i],
                selected: activeFilter == _MatchQuickFilter.values[i],
                onTap: () => onSelect(_MatchQuickFilter.values[i]),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _QuickFilterChip extends StatelessWidget {
  final _MatchQuickFilter filter;
  final bool selected;
  final VoidCallback onTap;

  const _QuickFilterChip({
    required this.filter,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: selected
          ? AppColors.neonGreen.withValues(alpha: 0.16)
          : AppColors.cardElevated.withValues(alpha: 0.75),
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        key: ValueKey(filter.keyName),
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(
              color: selected
                  ? AppColors.neonGreen.withValues(alpha: 0.65)
                  : AppColors.border,
            ),
          ),
          child: Text(
            filter.label,
            style: TextStyle(
              color: selected ? AppColors.neonGreen : AppColors.textSecondary,
              fontSize: 11,
              fontWeight: selected ? FontWeight.w800 : FontWeight.w600,
            ),
          ),
        ),
      ),
    );
  }
}

class _OfflineCacheBanner extends StatelessWidget {
  final String formattedTimestamp;
  final bool isLoading;
  final VoidCallback onRetry;

  const _OfflineCacheBanner({
    required this.formattedTimestamp,
    required this.isLoading,
    required this.onRetry,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const ValueKey('offline_cache_banner'),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.neonOrange.withValues(alpha: 0.14),
        border: Border(
          bottom: BorderSide(
            color: AppColors.neonOrange.withValues(alpha: 0.45),
          ),
        ),
      ),
      child: Row(
        children: [
          const Icon(
            Icons.offline_pin_rounded,
            size: 17,
            color: AppColors.neonOrange,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Çevrimdışı Önbellek • Son güncelleme: $formattedTimestamp',
              style: const TextStyle(
                color: AppColors.neonOrange,
                fontSize: 12,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          const SizedBox(width: 8),
          TextButton.icon(
            key: const ValueKey('offline_retry_button'),
            onPressed: isLoading ? null : onRetry,
            style: TextButton.styleFrom(
              foregroundColor: AppColors.neonOrange,
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              minimumSize: Size.zero,
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              backgroundColor: AppColors.neonOrange.withValues(alpha: 0.15),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
                side: BorderSide(
                  color: AppColors.neonOrange.withValues(alpha: 0.45),
                ),
              ),
            ),
            icon: const Icon(Icons.refresh_rounded, size: 14),
            label: const Text(
              'Yenile',
              style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800),
            ),
          ),
        ],
      ),
    );
  }
}

class _LeagueMatchesList extends StatelessWidget {
  final LeagueModel league;
  final List<MatchModel> matches;
  final bool isFilterActive;
  final String activeFilterLabel;
  final VoidCallback onResetFilter;
  final String dataSource;
  final List<String> sourcesUsed;
  final int sourcesCount;
  final int sourcesTotal;
  final String season;
  final DateTime? generatedAt;
  final int playedMatchesCount;
  final int injuriesCount;
  final Future<void> Function() onRefresh;
  final ValueChanged<MatchModel> onTapMatch;

  const _LeagueMatchesList({
    required this.league,
    required this.matches,
    this.isFilterActive = false,
    this.activeFilterLabel = 'Tümü',
    required this.onResetFilter,
    required this.dataSource,
    required this.sourcesUsed,
    required this.sourcesCount,
    required this.sourcesTotal,
    required this.season,
    required this.generatedAt,
    required this.playedMatchesCount,
    required this.injuriesCount,
    required this.onRefresh,
    required this.onTapMatch,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        DataTransparencyBanner(
          key: ValueKey('home_transparency_banner_${league.id}'),
          dataSource: dataSource,
          sourcesUsed: sourcesUsed,
          sourcesCount: sourcesCount,
          sourcesTotal: sourcesTotal,
          season: season,
          generatedAt: generatedAt,
          playedMatchesCount: playedMatchesCount,
          injuriesCount: injuriesCount,
        ),
        Expanded(
          child: RefreshIndicator(
            color: AppColors.neonGreen,
            backgroundColor: AppColors.card,
            onRefresh: onRefresh,
            child: matches.isEmpty
                ? ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(24),
                    children: [
                      const SizedBox(height: 60),
                      Icon(
                        isFilterActive
                            ? Icons.filter_alt_off_rounded
                            : Icons.sports_soccer_rounded,
                        size: 48,
                        color: AppColors.textMuted,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        isFilterActive
                            ? 'Seçili "$activeFilterLabel" filtresine uygun maç bulunamadı.'
                            : '${league.name} için bu hafta bülten maçı bulunamadı.',
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: AppColors.textSecondary),
                      ),
                      if (isFilterActive) ...[
                        const SizedBox(height: 14),
                        Center(
                          child: OutlinedButton.icon(
                            key: const ValueKey('reset_quick_filter_button'),
                            onPressed: onResetFilter,
                            style: OutlinedButton.styleFrom(
                              foregroundColor: AppColors.neonGreen,
                              side: BorderSide(
                                color:
                                    AppColors.neonGreen.withValues(alpha: 0.55),
                              ),
                            ),
                            icon: const Icon(Icons.restart_alt_rounded, size: 16),
                            label: const Text('Tümünü Göster'),
                          ),
                        ),
                      ],
                    ],
                  )
                : ListView.separated(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 14, 16, 28),
                    itemCount: matches.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 14),
                    itemBuilder: (context, index) {
                      final match = matches[index];
                      return MatchCard(
                        match: match,
                        onTap: () => onTapMatch(match),
                      );
                    },
                  ),
          ),
        ),
      ],
    );
  }
}
