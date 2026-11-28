# GÖREV-19 Kapanış Raporu: Terimler Sözlüğü, Dokunulabilir Kısaltma İpuçları ve Açık Etiketleme

Tarih: 2026-11-28 · Şartname: `tasks/GOREV-19-TERIMLER-SOZLUGU-VE-BILGI-IPUCLARI.md` · Commit: `89c1e25`

## 1. Uygulanan Değişiklikler

### Yeni dosyalar
| Dosya | İçerik |
|---|---|
| `mobile/lib/config/glossary.dart` | `GlossaryTerm` (code, category, title, definition, example, searchText), `GlossaryCategory` (iddaa / futbol / karne), **21 terim** (MBS, MS, İY/MS 9 senaryo, 2.5 Üst/Alt, KG, EV, ROI, VALUE, xG/xGA, GK, DEF, MID, FW, ROL, IMPACT, RPS, BRIER, LOGLOSS, DCMLE, TEMP, CLARITY), Türkçe-duyarlı `trLowercase`, `findTerm(code)`, `searchGlossaryTerms(query)` |
| `mobile/lib/widgets/glossary_sheet.dart` | `showGlossarySheet(context, {highlightCode})` (arama + kategori filtre, ~%92 koyu tema sheet), `showTermHelpSheet(context, code)` (tekil terim kartı: açıklama + Örnek kutusu), `InfoBadgeButton` (30px dokunma hedefli `(i)`), `TappableTermLabel` (Flexible + ellipsis, taşmasız) |

### Ekran entegrasyonları (mevcut stile uygun minimal diff)
- **Home / Coupons / TrackRecord / MatchDetail AppBar'ları**: `?` sözlük ikonu (`open_glossary_button`, shrinkWrap kompakt).
- **coupons_screen**: `MBS`, `EV`, `ROI` rozetleri; bacak etiketi `MBS 1 (Tek Maç)` + tap → sözlük.
- **track_record_screen**: `RPS`, `BRIER`, `KG`, `ROI`, `İY/MS`, `T (Kalibrasyon)`, `Doğrulama Log-Loss`, `Saf Model vs Piyasa (Value)` rozetleri.
- **match_detail_screen + score_probability_bar**: `İY/MS` pill'i ve `Piyasa Kıyas / Fark (Value)` başlığı dokunulabilir.
- **injuries_list**: GK/DEF/MID/FW pozisyon rozetleri tap → `showTermHelpSheet(pos.code)`; Etki (IMPACT) rozeti dokunulabilir.

## 2. Doğrulama Kanıtları

| Kapı | Sonuç |
|---|---|
| `flutter analyze` (PUB_CACHE=E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache) | **0 sorun** ("No issues found") |
| `flutter test` | **31/31 geçti** — "All tests passed!" (mevcut Test 1–26 aynen korundu) |
| `git push origin main` | `e4e936d..89c1e25` |
| CI run `46185700025` (GitHub Actions) | `lint-and-test` **success**, `flutter` **success** — her ikisi yeşil |
| Release APK (arm64) | `app-release.apk` **17.5 MB** (< 22 MB sınırı) |
| `adb install -r` (VKVCX8EQBE9PAIXG) | **Success** |
| Cihazda açılış (force-stop + monkey restart) | 0 FATAL / 0 flutter error / 0 exception (yalnızca zararsız vendor OS gürültüsü) |

### Yeni widget testleri (Test 27–31, `mobile/test/widget_test.dart`)
1. **Test 27** — Sözlük veri sözleşmesi: 21 terim, tüm terimlerde code/title/definition/example dolu; `findTerm('EV')`, `searchGlossaryTerms('mbs')`, `searchGlossaryTerms('KALECİ')` → GK (Türkçe büyük/küçük), `findTerm('İY/MS')` → IYMS.
2. **Test 28** — 360x800 Home → sözlük açılır (`glossary_sheet`/`glossary_list`/`glossary_search_field`); 'ROI' aramsı filtreleri (ROI görünür, MBS gizli), kategori chip filtresi; MBS/EV/ROI/RPS/İY-MS tile tap → `term_help_sheet_<CODE>` + tanım + `Örnek:` render (MockClient'lı, 0 gerçek HTTP).
3. **Test 29** — 360x800 CouponsScreen → `term_badge_EV` tap → `term_help_sheet_EV`; açık sözlükle `takeException()` null (0 taşma).
4. **Test 30** — 360x800 MatchDetail → InjuriesList `pos_badge_FW` tap → `term_help_sheet_FW`.
5. **Test 31** — 360x800 TrackRecordScreen → `term_badge_RPS` tap → `term_help_sheet_RPS`; açık sözlükte sıfır taşma.

## 3. Karşılaşılan Hata / Çözümler
1. `flutter analyze` 3 uygunsuzluk (testte const-interpolated ValueKey, gereksiz iç içe const, unused import) → düzeltildi → 0.
2. `flutter test` Test 25 (GÖREV-18 eski testi) `'MBS 1'` beklentisi → Alt Ajan 1 `MBS 1 (Tek Maç)` etiketi getirdiği için test tek satır güncellendi (şartname gereği). Çoğunlukla analiz/kod değil test beklentisi.
3. `track_record_screen.dart` `_MetricTile` dokunulabilir rozete `key: ValueKey('term_badge_$termCode')` eklendi (test erişimi için).
4. `/graphify --update` küçülme koruması: eski 4 semantik düğüm kimliği değişmiş (GÖREV-18-RAPOR yeniden çıkarımı, içerik +24 zengin düğümlerle kapsandı), `force=True` ile yazıldı (gerekçeli, +113 düğüm BÜYÜME).
5. `load_node_link_graph` import yolu değişmiş (graphify.paths) → diff adımında geçerli modülden import; `.graphify_old.json` önceki temizlikte silindi → fark manuel ölçüldü (189 yenilendi, +113 eklendi, 4 semantik kimlik mübadelesi).

## 4. Graphify Güncelleme Kanıtı
- `--update` korpus: 11 değişen dosya (9 kod, 2 doc ~205k kelime) → AST 377/540 + semantik 42/51 → **birleşik 2892 düğüm · 6209 kenar · 124 topluluk** (93% EXTRACTED, 7% INFERRED).
- Yeni hiperkenar: **"GÖREV-19 glossary UX sistemi"** (glossary_config + glossary_sheet + info_badge_button + screen_integration + qa_widget_tests) [EXTRACTED 1.00].
- Graf sağlık kontrolü: 4 self-loop kenarı dışında OK (0 dangling/missing/collapsed).
- Maliyet: bu koşu 46,440 input / 0 output token; toplam 15 koşuda 1,078,731 input / 63,097 output.
- Çıktılar: `graphify-out/graph.html` (geri okunabilir), `GRAPH_REPORT.md`, `graph.json`.

## 5. Görev Bitiş Özeti
- Sözlük (21 terim, 3 kategori, somut örnekli) + dokunulabilir (i) ipucu sistemi her ana ekranda, 0 bağımlılık, mevcut koyu temaya uygun.
- 360x800 dar ekran garantisi testlerle sabitlenmiştir (Test 28–31 `takeException()` null).
- Tüm kalite kapıları yeşil: analyze 0 · test 31/31 · CI 2/2 · APK 17.5 MB · cihaz 0 çökme.
