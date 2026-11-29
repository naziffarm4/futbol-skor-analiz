# GÖREV-20-REPAIR Kapanış ve Doğrulama Raporu: Canlı Mobil İY/MS Rozet Tutarlılığı ve `p_btts_yes` Null-Güvenliği Onarımı

**Tarih:** 29 Kasım 2026  
**Ana Onarım Commit:** `bca0fa9` (`bca0fa9088f99e438c6047662bf8a64c070ce4ce`)  
**Durum:** %100 Tamamlandı — GitHub Actions CI (`46223709059`) Yeşil ve Fiziksel `arm64` Cihazda Doğrulandı

---

## 1. Bağımsız Denetimde Tespit Edilen 3 Kusur ve Kesin Onarımlar

### Bulgu 1 — `MatchCard` Aynı Satırda İki Zıt İY/MS Kodu Gösteriyordu (`ÇÖZÜLDÜ`)
- **Kök Neden:** Canlı `Celta Vigo vs Villarreal` maçında (`MS 2`, skor `0-1`, `ht_ft_prediction: "2/2"` `%18.2`, ham `all_ht_ft_json[0]: "X/X"` `%22.6`) `MatchCard` mavi rozeti `compactHtFtBadge` üzerinden `İY 0-1 • İY/MS: 2/2` basarken, hemen yanındaki turuncu rozet `bestHtFtBadge` -> `bestHtFt` (ham 9'lu maksimum) üzerinden **`İY/MS X/X %23`** basıyordu.
- **Kesin Çözüm (`mobile/lib/models/prediction_model.dart:634,659–663`):**
  - `HtFtOption get selectedHtFt => htFtOptionFor(htFtPrediction);` getter'ı eklendi.
  - Ham 9'lu maksimumu döndüren `bestHtFt` sözleşmesi geriye dönük uyumluluk için korunurken, `bestHtFtBadge` (`'İY/MS ${selectedHtFt.code} ${selectedHtFt.roundedPercentText}'`) ve dolaylı olarak `compactProbSummary` çıktıları `selectedHtFt` üzerinden üretilecek şekilde kilitlendi.
  - Sonuç: `Celta Vigo vs Villarreal` kartında `İY 0-1 • İY/MS: 2/2` ve **`İY/MS 2/2 %18`** tam uyumlu gösterilir; `İY/MS X/X` çelişkisi sıfırlandı.

### Bulgu 2 — `AnalysisSection` İY/MS Kartı Başlığında Zıt Kod Gösteriyordu & Matris Sırası Açıklaması (`ÇÖZÜLDÜ`)
- **Kök Neden:** `"Kapsamlı Durum Değerlendirmesi & Neden Bu İY/MS?"` kartında alt başlık `İY/MS: 2/2` ve skor rozeti `İY 0 - 1 • MS 0 - 1` iken, mavi olasılık rozeti `prediction!.topHtFt.first` okuduğu için **`X/X (%22.6)`** gösteriyordu. Ayrıca detay ekranındaki ham Top-3 skor/İY-MS çubuklarında ham matris sırası ile 1X2-uyumlu ana seçim ayrıştığında kullanıcıya bağlam sunan bir açıklama yoktu.
- **Kesin Çözüm (`mobile/lib/widgets/analysis_section.dart:94–112`, `mobile/lib/widgets/score_probability_bar.dart:7–19,41–86,874–920`, `mobile/lib/screens/match_detail_screen.dart:87–91`):**
  - `AnalysisSection` İY/MS başlık rozeti `prediction!.selectedHtFt` okuyacak şekilde düzeltildi (`2/2 (%18.2)`).
  - `ScoreProbabilityBar` bileşenine opsiyonel `selectedScore` parametresi ve boşluk normalize edici `_normalizeScore` eklendi; ham Top-1 skor ile ana skor farklıysa başlık altında `'Ham 2B matris sırası • Ana skor ($normalizedSelected) 1X2 yönüyle uyumludur'` şeffaf notu gösterilir.
  - `HtFtProbabilityBar` bileşeninde ham Top-1 İY/MS ile `effectiveHighlight` farklıysa başlık altında `'Ham olasılık sırası • Ana İY/MS ($effectiveHighlight) 1X2 yönüyle uyumludur'` şeffaf notu gösterilir.
  - `mobile/test/widget_test.dart:3816–4018` içine `360x800` dar ekranda `Celta Vigo vs Villarreal` ayrışma senaryosunu (`MatchCard` + `MatchDetailScreen` + `0` `RenderFlex` taşması) kilitleyen **Test 35** eklendi.

### Bulgu 3 — `engine/evaluator.py` Eksik `p_btts_yes` İçin `0.0` Üretiyordu (`ÇÖZÜLDÜ`)
- **Kök Neden:** `_format_recent_settled_item` içinde hem `settled` hem `ledger` kaydında `p_btts_yes` alanı bulunmadığında `0.0` atanıyordu; bu durum mobil `TrackRecordScreen` içindeki `item.pBttsYes != null` kontrolünü atlatarak eski kayıtlarda nötr `KG` yerine yanıltıcı `KG Yok` yazılmasına yol açabiliyordu.
- **Kesin Çözüm (`engine/evaluator.py:582`, `engine/tests/test_ledger_and_evaluator.py:687–734`):**
  - `p_btts_yes: float | None = float(raw_btts) if raw_btts is not None else None` olarak güncellendi.
  - `test_recent_settled_missing_p_btts_yes_returns_none` birim testi ile her iki kayıtta da `p_btts_yes` eksik olduğunda `recent_settled[0]["p_btts_yes"] is None` döndüğü doğrulandı.

---

## 2. Ön Aşama (`graphify`) ve 3 Uzman Alt Ajan İş Akışı

1. **Ön Aşama (`graphify`):** `graphify-out/graph.json` üzerinde `get_neighbors` ve BFS `query_graph` çağrılarıyla `PredictionModel`, `MatchCard`, `AnalysisSection`, `ScoreProbabilityBar`, `HtFtProbabilityBar`, `MatchDetailScreen` ve `_format_recent_settled_item` bağımlılık zinciri doğrulandı.
2. **Alt Ajan 1 (Backend):** `engine/evaluator.py` null-güvenliği onarımı ve `test_ledger_and_evaluator.py` regresyon testi uygulandı (`11/11` yeşil).
3. **Alt Ajan 2 (Mobile UI):** `PredictionModel`, `AnalysisSection`, `ScoreProbabilityBar`, `HtFtProbabilityBar`, `MatchDetailScreen` güncellemeleri ve `widget_test.dart` **Test 35** eklendi (`35/35` yeşil).
4. **Alt Ajan 3 (QA/Release):** Tam Python ve Flutter kalite kapıları koşuldu, `bca0fa9` commit'i `main` dalına push edildi, `ci.yml` yeşil doğrulandı ve hafif `arm64` APK fiziksel cihaza yüklenerek `0` logcat hatasıyla doğrulandı.

---

## 3. Statik Analiz ve Otomatik Test Kanıtları

| Katman | Komut | Sonuç |
|---|---|---|
| Python Tip Denetimi | `python -m mypy engine app.py` | `Success: no issues found in 60 source files` (`0` hata) |
| Python Lint Denetimi | `python -m ruff check engine app.py` | `All checks passed!` (`0` hata) |
| Python Birim Testleri | `python -m unittest discover -s engine/tests -v` | `Ran 131 tests in 63.460s — OK (skipped=2)` (`0` hata) |
| Flutter Statik Analiz | `flutter analyze` (`PUB_CACHE` yerel) | `No issues found!` (`0` sorun) |
| Flutter Widget Testleri | `flutter test` (`PUB_CACHE` yerel) | `35/35 All tests passed!` (`0` hata) |

---

## 4. GitHub Actions (`ci.yml`) Doğrulama Kanıtı

- **Commit SHA (`main`):** `bca0fa9088f99e438c6047662bf8a64c070ce4ce`
- **CI Run ID:** `46223709059`
- **CI URL:** `https://github.com/naziffarm4/futbol-skor-analiz/actions/runs/46223709059`
- **İş Kolları:**
  - `lint-and-test` (`141223899380`): `completed` / **`success`**
  - `flutter` (`141223899662`): `completed` / **`success`**

---

## 5. Hafif `arm64` Release APK ve Fiziksel Telefon Canlılık Kanıtı

- **Derleme Komutu:** `flutter build apk --release --target-platform android-arm64`
- **Çıktı Dosyası:** `mobile/build/app/outputs/flutter-apk/app-release.apk`
- **Boyut:** `18.313.560` bayt (**`17,47 MB` < `22 MB`**)
- **Fiziksel Cihaz:** `VKVCX8EQBE9PAIXG` (`2602EPTC0G` / `warhol_global`)
- **Kurulum (`adb install -r`):** `Performing Streamed Install -> Success`
- **Soğuk Açılış (`am start -W`):** `Status: ok`, `LaunchState: COLD`, `TotalTime: 268 ms`, `WaitTime: 270 ms`
- **Aktif Süreç & Logcat:** **`PID 23720`** (Impeller Vulkan), `adb logcat -d --pid=23720 -s flutter:V AndroidRuntime:E` hata sayısı: **`0`**.

---

## 6. Kapanış (`graphify --update`) Bilgi Grafiği Özeti

- **Artımlı Yeniden Çıkarılan Dosyalar:** `10` (`7` kod dosyası + `3` görev/rapor belgesi)
- **Güncel Grafik Boyutu:** `2.940` düğüm (`+12` yeni düğüm), `6.143` kenar (`+34` yeni kenar), `134` topluluk, `34` hiper-kenar
- **Yeni Eklenen Başlıca Düğümler:** `selectedHtFt`, `selectedScore`, `_normalizeScore`, `.test_recent_settled_missing_p_btts_yes_returns_none()`, `GOREV-20-REPAIR Task Specification`, `GOREV-20-REPAIR Closing Verification Report`, `selectedHtFt Mobile Badge Consistency`, `Defensive Null-Safety for Missing p_btts_yes`, `Raw Matrix vs 1X2-Consistent Pick Divergence Note`, `Widget Test 35: Celta Vigo vs Villarreal HT/FT Divergence`
- **Eklenen Hiper-Kenarlar:**
  1. `gorev_20_repair_mobile_htft_consistency_flow` (`PredictionModel`, `MatchCard`, `AnalysisSection`, `HtFtProbabilityBar`, `selectedHtFt Mobile Badge Consistency`)
  2. `gorev_20_end_to_end_zero_contradiction_audit` (`GOREV-20-RAPOR.md`, `GOREV-20-REPAIR.md`, `GOREV-20-REPAIR-RAPOR.md`, `predict_score_distribution`, `_format_recent_settled_item`)
- **Sağlık Denetimi (`diagnose_extraction`):** `missing_endpoint_edges: 0`, `dangling_endpoint_edges: 0`, `collapsed_edges: 0` (`self_loop_edges: 4` — özyinelemeli yardımcılar)
- **Çıktılar:** `graphify-out/graph.json`, `graphify-out/GRAPH_REPORT.md`, `graphify-out/graph.html`
