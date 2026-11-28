import 'package:flutter/material.dart';

import '../config/glossary.dart';
import '../config/theme.dart';

/// Terimler sözlüğünü tam yüksekliğe yakın koyu tema alt penceresi olarak açar.
/// [highlightCode] verilirse liste yerine doğrudan o terimin kartıyla açılır.
Future<void> showGlossarySheet(
  BuildContext context, {
  String? highlightCode,
}) {
  final initialTerm = highlightCode == null ? null : findTerm(highlightCode);
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    barrierColor: Colors.black.withValues(alpha: 0.6),
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (_) => _GlossarySheet(initialTerm: initialTerm),
  );
}

/// Tek bir terimin kompakt başlık + açıklama + örnek kartını gösterir.
Future<void> showTermHelpSheet(BuildContext context, String code) {
  final term = findTerm(code);
  if (term == null) return Future<void>.value();
  return showModalBottomSheet<void>(
    context: context,
    backgroundColor: AppColors.surface,
    barrierColor: Colors.black.withValues(alpha: 0.6),
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
    ),
    builder: (_) => _TermHelpSheet(term: term),
  );
}

/// Kısaltmaların yanına konan küçük dokunulabilir (i) rozeti.
class InfoBadgeButton extends StatelessWidget {
  final String code;
  final double iconSize;

  const InfoBadgeButton({super.key, required this.code, this.iconSize = 16});

  @override
  Widget build(BuildContext context) {
    return InkResponse(
      onTap: () => showTermHelpSheet(context, code),
      radius: 20,
      child: Padding(
        // 16 ikon + 2x7 padding = 30x30 dokunma hedefi.
        padding: const EdgeInsets.all(7),
        child: Icon(
          Icons.info_outline_rounded,
          size: iconSize,
          color: AppColors.neonBlue,
        ),
      ),
    );
  }
}

/// Metin + (i) rozeti kombinasyonu; dar ekranda Flexible ile taşmasız.
class TappableTermLabel extends StatelessWidget {
  final String code;
  final TextStyle? style;

  const TappableTermLabel({super.key, required this.code, this.style});

  @override
  Widget build(BuildContext context) {
    final term = findTerm(code);
    final label = term?.title ?? code;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Flexible(
          child: Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style:
                style ??
                const TextStyle(
                  color: AppColors.textPrimary,
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                ),
          ),
        ),
        InfoBadgeButton(code: code),
      ],
    );
  }
}

// InkResponse'un yalnızca dokunma davranışına ihtiyacımız var; InfoBadgeButton
// ve rozet sarma noktalarında aynı davranışı sağlar.

class _GlossarySheet extends StatefulWidget {
  final GlossaryTerm? initialTerm;

  const _GlossarySheet({this.initialTerm});

  @override
  State<_GlossarySheet> createState() => _GlossarySheetState();
}

class _GlossarySheetState extends State<_GlossarySheet> {
  GlossaryTerm? _selected;
  String _query = '';
  GlossaryCategory? _category;
  GlossaryTerm? _highlighted;

  @override
  void initState() {
    super.initState();
    _selected = widget.initialTerm;
    if (widget.initialTerm != null) _highlighted = widget.initialTerm;
  }

  @override
  Widget build(BuildContext context) {
    final height = MediaQuery.sizeOf(context).height * 0.92;
    return Container(
      key: const ValueKey('glossary_sheet'),
      height: height,
      decoration: const BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      child: Column(
        children: [
          _buildGrabHandle(),
          if (_selected != null)
            Expanded(
              child: ListView(
                key: const ValueKey('glossary_list'),
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
                children: [
                  _buildBackRow(),
                  _TermCard(
                    key: ValueKey(
                      'term_help_sheet_${_selected!.code}',
                    ),
                    term: _selected!,
                    isHighlighted: _highlighted?.code == _selected!.code,
                  ),
                ],
              ),
            )
          else
            _buildListBody(),
        ],
      ),
    );
  }

  Widget _buildGrabHandle() {
    return Center(
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 10),
        width: 44,
        height: 4,
        decoration: BoxDecoration(
          color: AppColors.border,
          borderRadius: BorderRadius.circular(4),
        ),
      ),
    );
  }

  Widget _buildBackRow() {
    return Row(
      children: [
        _SheetButton(
          icon: Icons.arrow_back_rounded,
          label: 'Listeye Dön',
          onTap: () => setState(() => _selected = null),
        ),
        const Spacer(),
        _SheetButton(
          icon: Icons.close_rounded,
          label: 'Kapat',
          onTap: () => Navigator.of(context).pop(),
        ),
      ],
    );
  }

  Widget _buildListBody() {
    var terms = searchGlossaryTerms(_query);
    if (_category != null) {
      terms = terms.where((t) => t.category == _category).toList(
            growable: false,
          );
    }
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 16),
            child: Text(
              'Terimler Sözlüğü',
              style: TextStyle(
                color: AppColors.textPrimary,
                fontSize: 17,
                fontWeight: FontWeight.w800,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 10, 16, 4),
            child: TextField(
              key: const ValueKey('glossary_search_field'),
              onChanged: (value) => setState(() => _query = value),
              style: const TextStyle(color: AppColors.textPrimary, fontSize: 13.5),
              cursorColor: AppColors.neonGreen,
              decoration: InputDecoration(
                isDense: true,
                hintText: 'Terim ara: MBS, ROI, xG...',
                hintStyle: const TextStyle(
                  color: AppColors.textMuted,
                  fontSize: 13,
                ),
                prefixIcon: const Icon(
                  Icons.search_rounded,
                  size: 18,
                  color: AppColors.textMuted,
                ),
                filled: true,
                fillColor: AppColors.card,
                contentPadding: const EdgeInsets.symmetric(vertical: 10),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: const BorderSide(color: AppColors.border),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: const BorderSide(color: AppColors.border),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: const BorderSide(color: AppColors.neonGreen),
                ),
              ),
            ),
          ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              children: [
                _CategoryChip(
                  label: 'Tümü',
                  selected: _category == null,
                  onTap: () => setState(() => _category = null),
                ),
                for (final category in GlossaryCategory.values)
                  _CategoryChip(
                    label: category.labelTr,
                    selected: _category == category,
                    onTap: () => setState(() => _category = category),
                  ),
              ],
            ),
          ),
          Expanded(
            child: terms.isEmpty
                ? const Center(
                    child: Text(
                      'Aramayla eşleşen terim bulunamadı.',
                      style: TextStyle(color: AppColors.textSecondary),
                    ),
                  )
                : ListView.separated(
                    key: const ValueKey('glossary_list'),
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                    itemCount: terms.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 8),
                    itemBuilder: (context, index) => _GlossaryTermTile(
                      term: terms[index],
                      onTap: () => setState(() => _selected = terms[index]),
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

class _SheetButton extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;

  const _SheetButton({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.cardElevated,
      borderRadius: BorderRadius.circular(10),
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 15, color: AppColors.textSecondary),
              const SizedBox(width: 5),
              Text(
                label,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CategoryChip extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;

  const _CategoryChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final color = selected ? AppColors.neonGreen : AppColors.textSecondary;
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Material(
        color: color.withValues(alpha: selected ? 0.16 : 0.08),
        borderRadius: BorderRadius.circular(20),
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Text(
              label,
              style: TextStyle(
                color: color,
                fontSize: 12,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _GlossaryTermTile extends StatelessWidget {
  final GlossaryTerm term;
  final VoidCallback onTap;

  const _GlossaryTermTile({required this.term, required this.onTap});

  Color _accent() {
    switch (term.category) {
      case GlossaryCategory.iddaa:
        return AppColors.neonGreen;
      case GlossaryCategory.futbol:
        return AppColors.neonBlue;
      case GlossaryCategory.karne:
        return AppColors.neonOrange;
    }
  }

  @override
  Widget build(BuildContext context) {
    final accent = _accent();
    return Material(
      color: AppColors.card,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: accent.withValues(alpha: 0.4)),
                ),
                child: Text(
                  term.code,
                  style: TextStyle(
                    color: accent,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      term.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: AppColors.textPrimary,
                        fontSize: 13.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      term.definition,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: AppColors.textSecondary,
                        fontSize: 11.5,
                        height: 1.3,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TermHelpSheet extends StatelessWidget {
  final GlossaryTerm term;

  const _TermHelpSheet({required this.term});

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: SingleChildScrollView(
        key: const ValueKey('glossary_list'),
        padding: const EdgeInsets.all(16),
        child: _TermCard(
          key: ValueKey('term_help_sheet_${term.code}'),
          term: term,
          showClose: true,
        ),
      ),
    );
  }
}

class _TermCard extends StatelessWidget {
  final GlossaryTerm term;
  final bool showClose;
  final bool isHighlighted;

  const _TermCard({
    super.key,
    required this.term,
    this.showClose = false,
    this.isHighlighted = false,
  });

  Color _accent() {
    switch (term.category) {
      case GlossaryCategory.iddaa:
        return AppColors.neonGreen;
      case GlossaryCategory.futbol:
        return AppColors.neonBlue;
      case GlossaryCategory.karne:
        return AppColors.neonOrange;
    }
  }

  @override
  Widget build(BuildContext context) {
    final accent = _accent();
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: isHighlighted ? accent.withValues(alpha: 0.55) : AppColors.border,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: accent.withValues(alpha: 0.4)),
                ),
                child: Text(
                  term.code,
                  style: TextStyle(
                    color: accent,
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              if (showClose) ...[
                const Spacer(),
                GestureDetector(
                  onTap: () => Navigator.of(context).pop(),
                  child: const Padding(
                    padding: EdgeInsets.all(4),
                    child: Icon(
                      Icons.close_rounded,
                      size: 18,
                      color: AppColors.textSecondary,
                    ),
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 8),
          Text(
            term.title,
            style: const TextStyle(
              color: AppColors.textPrimary,
              fontSize: 15.5,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            term.definition,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 13,
              height: 1.45,
            ),
          ),
          const SizedBox(height: 10),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: accent.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Text(
              'Örnek: ${term.example}',
              style: const TextStyle(
                color: AppColors.textPrimary,
                fontSize: 12.5,
                height: 1.4,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
