/// Terimler sözlüğü: uygulama genelinde kullanılan İddaa / futbol / model
/// kısaltmalarının sade Türkçe açıklamaları ve somut örnekleri.
library;

enum GlossaryCategory {
  iddaa('İddaa & Kupon'),
  futbol('Futbol & Kadro'),
  karne('Karne & Model');

  final String labelTr;
  const GlossaryCategory(this.labelTr);
}

class GlossaryTerm {
  final String code;
  final GlossaryCategory category;
  final String title;
  final String definition;
  final String example;
  final String searchText;

  const GlossaryTerm({
    required this.code,
    required this.category,
    required this.title,
    required this.definition,
    required this.example,
    this.searchText = '',
  });
}

/// Türkçe uyumlu küçük harf dönüşümü: dart `toLowerCase()` büyük harfli
/// 'İ' ve 'I' için yanlış sonuç üretir; injuries_list aynı deseni kullanır.
String trLowercase(String input) =>
    input.replaceAll('İ', 'i').replaceAll('I', 'ı').toLowerCase();

const List<GlossaryTerm> kGlossaryTerms = <GlossaryTerm>[
  // ---- İddaa & Kupon ----
  GlossaryTerm(
    code: 'MBS',
    category: GlossaryCategory.iddaa,
    title: 'MBS (Minimum Bahis Sayısı)',
    definition:
        'İddaa\'da bir maçın hangi kombinasyonlarda oynanabileceğini belirleyen barajdır. '
        'MBS 1 olan maç tek maç kuponuna yazılabilir; MBS\'i yüksek maçlar ancak daha fazla maç barajını geçen kuponlarda oynanabilir.',
    example:
        'MBS 3 seçilmiş bir maçı içeren kuponun toplam en az 3 baraj puanını geçmesi gerekir; '
        'MBS 1 ise "Tek Maç" yani tek başına kupon yazılabilir.',
    searchText: 'minimum bahis sayısı baraj tek maç mbs1 mbs',
  ),
  GlossaryTerm(
    code: 'MS1X2',
    category: GlossaryCategory.iddaa,
    title: 'MS 1 / X / 2 (Maç Sonucu)',
    definition:
        'Maç bitiminde 90 dakikanın sonucu: 1 = ev sahibi kazanır, X = beraberlik, 2 = deplasman kazanır. Bültenin en temel tahmin pazarıdır.',
    example:
        'MS 1 tahmini: Maç ev sahibinin galibiyetiyle biter (ör. 2-1, 3-0). MS X: 1-1, 0-0 gibi beraberlik.',
    searchText: 'mac sonucu 1x2 ms1 msx ms2 ev sahibi deplasman beraberlik',
  ),
  GlossaryTerm(
    code: 'IYMS',
    category: GlossaryCategory.iddaa,
    title: 'İY/MS (İlk Yarı / Maç Sonu)',
    definition:
        'İlk yarı sonucu ve maç sonucunun birlikte doğru tahmin edildiği 9 senaryolu pazar: 1/1, 1/X, 1/2, X/1, X/X, X/2, 2/1, 2/X, 2/2.',
    example:
        'X/1 = İlk yarı beraberlik, devre arası ev sahibi öne geçip maçı kazanır (ör. 0-0 -> 2-1). '
        '1/2 = İlk yarı ev sahibi önde, maçı deplasman kazanır (ör. 1-0 -> 1-2).',
    searchText: 'iy ms ilk yari mac sonu 9 senaryo htft iy/ms',
  ),
  GlossaryTerm(
    code: 'O25',
    category: GlossaryCategory.iddaa,
    title: '2.5 Üst / Alt (Toplam Gol)',
    definition:
        'Maçta atılan toplam gol sayısının 2.5\'ten fazla ya da az olduğu yönünde tahmindir. '
        'Üst "3 ve üzeri gol", Alt "en fazla 2 gol" anlamına gelir.',
    example:
        '2.5 Üst: Maç 3-1, 2-2, 4-0 gibi toplam 3+ golle biter. 2.5 Alt: 1-0, 1-1, 2-0 gibi toplam 0-2 gol.',
    searchText: '2.5 ust alt toplam gol over under gol 25',
  ),
  GlossaryTerm(
    code: 'KG',
    category: GlossaryCategory.iddaa,
    title: 'KG Var / Yok (Karşılıklı Gol)',
    definition:
        'Karşılıklı Gol: iki takımın da en az birer gol atıp atmadığı. KG Var = iki taraf da gol atar, KG Yok = taraflardan en az biri gol atamaz.',
    example:
        'KG Var: 1-1, 2-1, 2-2 gibi sonuçlar. KG Yok: 1-0, 0-0, 3-0 gibi taraflardan biri gol atamayan sonuçlar.',
    searchText: 'kg var yok karsilikli gol btts ikisi de gol',
  ),
  GlossaryTerm(
    code: 'EV',
    category: GlossaryCategory.iddaa,
    title: 'EV (Beklenen Değer)',
    definition:
        'Modelin olasılığı ile oranın birleşiminden çıkarılan uzun vadeli getiridir. '
        'Pozitif EV, oranın modelin biçtiği değerin üzerinde olduğunu gösterir.',
    example:
        'Model maça %50 olasılık biçiyor, oran 2.20 ise EV = 0.50 x 2.20 - 1 = +%10 → bu bacak pozitif değerlidir; EV -%5 ise değer yoktur.',
    searchText: 'ev expected value beklenen deger oran deger positive',
  ),
  GlossaryTerm(
    code: 'ROI',
    category: GlossaryCategory.iddaa,
    title: 'ROI (Sanal Kasa Getiri Yüzdesi)',
    definition:
        'Sanal kasada yatırılan puanlara göre kazanılan net yüzdeyi gösterir. Kuponsuz kar/zarar değil, yatırdığın puanın verimlidir.',
    example:
        '100 puan yatırıldı, kasa 108 puana çıktı. ROI = (108 - 100) / 100 = +%8.',
    searchText: 'roi return on investment sanal kasa getiri yuzde',
  ),
  GlossaryTerm(
    code: 'VALUE',
    category: GlossaryCategory.iddaa,
    title: 'Value / Fark (Model vs Piyasa)',
    definition:
        'Modelin biçtiği olasılıkla piyasa (bahis şirketi) olasılığı arasındaki yüzdesel farktır. '
        'Pozitif fark = model piyasaya göre daha umutlu; negatif fark = model piyasadan daha kötümser.',
    example:
        'Model MS 1\'e %45, piyasa %40 derse fark = +%5 → pozitif Value, fiyatlı bir tahmindir.',
    searchText: 'value fark piyasa model odds edge kıyas market',
  ),
  // ---- Futbol & Kadro ----
  GlossaryTerm(
    code: 'XG',
    category: GlossaryCategory.futbol,
    title: 'xG / xGA (Beklenen Gol)',
    definition:
        'xG (expected goals) bir takımın yarattığı şansların gol olasılığına dönüştürülmüş toplam değeridir. '
        'xGA ise takımın rakibe izin verdiği beklenen golüdür.',
    example:
        'Bir takımın 4 net şansla xG toplamı 2.4 ise 2.4 gol beklenir; xGA 0.8 ise maçta ~0.8 gol yemesi beklenir.',
    searchText: 'xg xga expected goals beklenen gol sans',
  ),
  GlossaryTerm(
    code: 'GK',
    category: GlossaryCategory.futbol,
    title: 'GK (Kaleci)',
    definition: 'Goalkeeper: kaleyi koruyan, gol yemeyi önlemekle sorumlu oyuncu pozisyonudur.',
    example: 'Kaleci sakat ise genellikle yedek kaleci ilk 11\'de başlar; bu etki genellikle yüksek sayılır.',
    searchText: 'kaleci gk goalkeeper goalkeeper',
  ),
  GlossaryTerm(
    code: 'DEF',
    category: GlossaryCategory.futbol,
    title: 'DEF (Defans)',
    definition: 'Defender: savunma hattındaki oyuncular (stop, kanat bek) bu etiketle listelenir.',
    example: 'Deneyimli 1 stop sakat ise savunma güvenilirliği düşer; xGA üzerinde baskı yaratır.',
    searchText: 'defans def defender stopper bek savunma',
  ),
  GlossaryTerm(
    code: 'MID',
    category: GlossaryCategory.futbol,
    title: 'MID (Orta Saha)',
    definition: 'Midfielder: oyunu kurup hem savunma hem hucume katkı veren orta saha oyuncuları.',
    example: 'Kilit orta saha cezalı ise takım oyun kurmayı zorlaştırır; genellikle orta etki sayılır.',
    searchText: 'orta saha mid midfielder volant oyun kurucu',
  ),
  GlossaryTerm(
    code: 'FW',
    category: GlossaryCategory.futbol,
    title: 'FW (Forvet)',
    definition: 'Forward: önde oynayan, golü atan oyuncu pozisyonudur.',
    example: 'Takımın en golcü forveti yoksa xG beklentisi düşer; etiket genellikle yüksek etki olarak gösterilir.',
    searchText: 'forvet fw forward striker golcu santrfor',
  ),
  GlossaryTerm(
    code: 'ROLE',
    category: GlossaryCategory.futbol,
    title: 'İlk 11 / Yıldız / Rotasyon / Yedek',
    definition:
        'Sakat/cezalı oyuncunun kadro içindeki öncelik seviyesini gösterir: Yıldız = kadronun omurgası, '
        'İlk 11 = normalde mutlaka sahada, Rotasyon = zaman zaman ilk 11, Yedek = genelde sonradan girer.',
    example:
        'Yıldız etiketli bir oyuncunun kaybı, ilk 11 etiketli oyuncunun kaybından daha büyük çarpıtma yaratır; yedek etkisi hemen hemen yoktur.',
    searchText: 'rol ilk 11 yildiz rotasyon yedek star first eleven bench',
  ),
  GlossaryTerm(
    code: 'IMPACT',
    category: GlossaryCategory.futbol,
    title: 'Etki (Yüksek / Orta / Düşük)',
    definition:
        'Sakat/cezalı oyuncunun takım performansına tahmin edilmiş etkisi: Yüksek = sonucu ciddi değiştirebilir, '
        'Orta = belirgin ama tek başına belirleyici değil, Düşük = ufak.',
    example:
        'Kaleci + yüksek etki = model o maçın gol yeme olasılığını yukarı çeker; düşük etkili yedek oyuncu skoru çok oynamaz.',
    searchText: 'etki impact yuksek orta dusuk etkisi high medium low',
  ),
  // ---- Karne & Model ----
  GlossaryTerm(
    code: 'RPS',
    category: GlossaryCategory.karne,
    title: 'RPS (Sıralı Olasılık Hatası)',
    definition:
        '1X2 tahminlerinin kalitesini ölçen puan; tahminler gerçek sonucu ne kadar iyi öngörüyorsa o kadar düşer. "Düşük = daha iyi".',
    example:
        'Piyasa %60 doğru derken model %55 derse modelin RPS\'i biraz daha yüksek çıkar; RPS 0.180, 0.220\'den iyidir.',
    searchText: 'rps ranked probability score sirali olasilik hatasi',
  ),
  GlossaryTerm(
    code: 'BRIER',
    category: GlossaryCategory.karne,
    title: 'Brier Skoru',
    definition:
        'Tahmin olasılığı ile gerçek sonuç arasındaki ortalama karesel hatadır. 0\'a yaklaştıkça tahminler daha isabetlidir.',
    example:
        'Model %70 derse ve maç gerçekten o taraftan biterse ceza 0.09; %70 derse ama 30\'dan biterse ceza 0.49 olur.',
    searchText: 'brier score karesel hata olasilik',
  ),
  GlossaryTerm(
    code: 'LOGLOSS',
    category: GlossaryCategory.karne,
    title: 'Log-Loss',
    definition:
        'Her maç için tahmin olasılığının logaritmik cezası; emin ama yanlış tahminler ağır ceza alır. "Düşük = daha iyi".',
    example:
        '%90 güvenle yanlış tahmin çok pahalıdır (≈2.3); %50 güvenli yanlış tahmin daha ucuzdur (≈0.7).',
    searchText: 'log loss logaritmik kayip kalibrasyon',
  ),
  GlossaryTerm(
    code: 'DCMLE',
    category: GlossaryCategory.karne,
    title: 'DC-MLE (Dixon-Coles Modeli)',
    definition:
        'Takımların hucum/savunma gücünü ve rakip gücünü birlikte düzelten istatistiksel maç skorlama modelidir. '
        'Uygulamada skor ve İY/MS olasılıklarının altındaki çekirdek modeldir.',
    example:
        'Büyük favori çok güçsüz rakibe karşı oynuyorsa DC-MLE bu güç farkını hesaba katıp beklenen gol sayısını yukarı çeker.',
    searchText: 'dc mle dixon coles model istatistik guc',
  ),
  GlossaryTerm(
    code: 'TEMP',
    category: GlossaryCategory.karne,
    title: 'T (Kalibrasyon Sıcaklığı)',
    definition:
        'Modelin kendine güvenini ölçekleyen otomatik ayar katsayısıdır. T = 1.00 nötrdür; '
        '1\'in altı "model biraz fazla emin, temkinli ol", üstü "model fazla temkinliydi, biraz daha net konuşabilir" demektir.',
    example:
        'T = 0.90 derse %60 model olasılığı kalibre edilince %57 civarına iner; 1.05 ise %62 civarına çıkar.',
    searchText: 't sicaklik temperature kalibrasyon guven',
  ),
  GlossaryTerm(
    code: 'CLARITY',
    category: GlossaryCategory.karne,
    title: 'Model Netliği',
    definition:
        'Modelin bir maçı ne kadar kesin ayırt ettiğini gösterir: netlik yüksekse bir sonuç açıkça öne çıkar; '
        'düşükse üç sonuç da birbirine yakındır ve maç "karo" sayılır.',
    example:
        'Model %55 / %25 / %20 dağılımı net bir favori gösterir; %38 / %34 / %28 dağılımı çok belirsizdir.',
    searchText: 'model netligi confidence guven kesinlik belirsizlik',
  ),
];

Map<GlossaryCategory, List<GlossaryTerm>> get termsByCategory {
  return <GlossaryCategory, List<GlossaryTerm>>{
    for (final category in GlossaryCategory.values)
      category: kGlossaryTerms
          .where((term) => term.category == category)
          .toList(growable: false),
  };
}

GlossaryTerm? findTerm(String code) {
  final normalized = trLowercase(code.trim());
  if (normalized.isEmpty) return null;
  for (final term in kGlossaryTerms) {
    if (trLowercase(term.code) == normalized) return term;
  }
  // 'İY/MS' gibi gösterim etiketleriyle de eşleşme dene.
  for (final term in kGlossaryTerms) {
    if (trLowercase(term.title).contains(normalized)) return term;
  }
  return null;
}

List<GlossaryTerm> searchGlossaryTerms(String query) {
  final normalized = trLowercase(query.trim());
  if (normalized.isEmpty) return kGlossaryTerms;
  return kGlossaryTerms
      .where((term) => trLowercase(
            '${term.code} ${term.title} ${term.searchText}',
          ).contains(normalized))
      .toList(growable: false);
}
