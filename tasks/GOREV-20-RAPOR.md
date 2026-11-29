# GÖREV-20 Kapanış ve Doğrulama Raporu: Sıfır-Çelişki Tahmin Tutarlılığı (1X2 ↔ Skor ↔ İY/MS) ve %100 Dürüst Karne Rozetleri

**Tarih:** 29 Kasım 2026  
**Ana Uygulama Commit:** `369568b` (`369568b192f7da87f56d825195028f9c2e65e21b`)  
**Durum:** %100 Tamamlandı — Canlı Üretim (`bulletin.json`, `track_record.json`) ve Fiziksel `arm64` Cihazda Doğrulandı

---

## 1. Tespit Edilen 3 Kök Çelişki ve Uygulanan Kesin Çözümler

### Çelişki 1 — `1X2` ile `Tahmini Skor` Çelişkisi (`14 / 24` Maç -> `0 / 19` Maç)
- **Kök Neden:** `engine/predictors/poisson.py:predict_score_distribution` fonksiyonunda `pred_home, pred_away = scored_cells[0]` doğrudan 2B Poisson-Dixon-Coles matrisinin en yüksek tekil hücresini (`1-1` ~%12) seçiyordu; oysa toplam sonuç olasılığı (`p_home` = %43–%48) açıkça `MS 1` veya `MS 2` yönündeydi.
- **Kesin Çözüm (`engine/predictors/poisson.py`):**
  - Ham skor matrisi (`matrix`), `top_scores` (ilk 3 ham skor), `p_home / p_draw / p_away` ve `confidence_rate` formülü **%100 korundu**.
  - `predicted_1x2 = argmax(p_home, p_draw, p_away)` (`1 > X > 2` deterministik eşitlik kırma) belirlendi.
  - `predicted_home_score, predicted_away_score`, `scored_cells` içinden `_outcome_sign(x, y) == predicted_1x2` ve seçilen İY yönüyle (`target_ht_sign == '1' => x >= 1`, `target_ht_sign == '2' => y >= 1`) matematiksel olarak uyumlu **en yüksek olasılıklı skor** olarak seçildi.

### Çelişki 2 — `1X2` ile `İY/MS` ve `İlk Yarı Skoru` Çelişkisi (`3 / 24` Maç -> `0 / 19` Maç)
- **Kök Neden:** `ht_ft_prediction = all_ht_ft[0].code` doğrudan 9'lu tablonun 1. sırasını aldığı için örn. `Toulouse vs Stade Rennais` maçında `MS 1 (%43)` iken `2/2` üretebiliyordu. Ayrıca `poisson.py` içindeki eski `item[0] >= 0.55 * max_split_p` eşiği bazı uç durumlarda İY skorunun İY/MS ilk yarı yönüyle çelişmesine yol açabiliyordu.
- **Kesin Çözüm (`engine/predictors/poisson.py` & `engine/predictors/analyst.py`):**
  - 9'lu `all_ht_ft` dağılımı ve `1.0000` toplamı **hiç değiştirilmeden**, `ht_ft_prediction` değeri `all_ht_ft` içinden sonu `/{predicted_1x2}` ile biten 3 aday arasındaki **en yüksek olasılıklı** kod olarak seçildi.
  - İlk yarı skoru (`predicted_ht_home_score, predicted_ht_away_score`), `0 <= HT <= FT` alt kümesinde `0.55` eşiği kaldırılarak `_outcome_sign(h1, a1) == target_ht_sign` şartını sağlayan en olası bölünme olarak kilitlendi.
  - `engine/predictors/analyst.py` içinde skor gerekçesi, senaryo ve İY/MS açıklama metinleri yeni nokta tahminleriyle %100 uyumlu hale getirildi.

### Çelişki 3 — Karne Ekranında Tutmayan İY/MS Tahminine Yeşil `✓` Basılması (`✗` Dürüstlüğü Sağlandı)
- **Kök Neden:** `Manchester United vs Brentford` maçında model `İY/MS: 1/1` tahmin etmiş, maç `0-4 (İY/MS: 2/2)` bitmiş; `2/2` değeri 9'lu listede 2. sırada (`hit_ht_ft_top3 == true`) olduğu için `track_record_screen.dart` buna parlak yeşil `✓ İY/MS Top-3` rozeti basıyordu. Ayrıca `evaluator.py:_compute_ht_ft_eval` içinde `top1_code` hesabı `ht_ft_prediction` yerine `sorted_ht_ft[0]` değerine öncelik veriyordu.
- **Kesin Çözüm (`engine/evaluator.py`, `track_record_model.dart`, `track_record_screen.dart`):**
  - `engine/evaluator.py`: `_compute_ht_ft_eval` içinde `hit_ht_ft_top1` doğrudan kullanıcıya gösterilen `ht_ft_prediction` ile karşılaştırılacak şekilde düzeltildi; `recent_settled` kayıtlarına (geçmiş kayıtlar için `ledger_by_key` geri doldurma dahil) `p_btts_yes` ve `top_ht_ft_codes` alanları eklendi.
  - `mobile/lib/models/track_record_model.dart`: `SettledMatchItem` içine geri uyumlu `pBttsYes` (`double?`) ve `topHtFtCodes` (`List<String>`) eklendi.
  - `mobile/lib/screens/track_record_screen.dart`:
    - Yalnızca `hitHtFtTop1 == true` ise **YEŞİL `✓ İY/MS`** gösterilir.
    - `hitHtFtTop1 == false` ise **HER ZAMAN KIRMIZI `✗ İY/MS`** (`AppColors.coralRed`) gösterilir; eğer `hitHtFtTop3 == true` ise yanına **ayrı, nötr gri/mavi (`AppColors.textSecondary`, `✓` işaretsiz) `İlk 3 adaydaydı`** bilgi rozeti eklenir.
    - Her sonuçlanan maç kartına açık KG rozeti (`✓/✗ KG Var` veya `✓/✗ KG Yok`) eklendi; üst karne kartındaki Top-3 alt metni `'X/Y ilk 3 aday içinde'` olarak netleştirildi.

---

## 2. Ön Aşama (`graphify`) ve Alt Ajan Uygulama Özeti

1. **Ön Aşama (`graphify`):** `graphify-out/graph.json` üzerinde BFS ve komşuluk (`get_neighbors`) sorgularıyla `poisson.py` -> `service.py` -> `analyst.py` -> `ledger.py` -> `evaluator.py` ve `track_record_model.dart` -> `track_record_screen.dart` -> `widget_test.dart` akışı çıkarıldı.
2. **Alt Ajan 1 (Backend):** `poisson.py`, `analyst.py`, `evaluator.py` güncellendi; `test_predictors.py` içine **216 senaryolu** (`lam`, `mu`, `first_half_share`, `market_probs`, `temperature` ve `2/1`, `1/X` geri dönüş uç durumları) sıfır-çelişki birim testi ve `test_ledger_and_evaluator.py` içine `p_btts_yes` + `top_ht_ft_codes` geri doldurma testi eklendi.
3. **Alt Ajan 2 (Mobil UI):** `SettledMatchItem` ve `_SettledMatchTile` güncellendi; `mobile/test/widget_test.dart` içine **360x800** dar ekranda `Manchester United vs Brentford` (`1/1` vs `2/2`) dürüst rozet regresyon testi (Test 34) eklendi (`0` `RenderFlex` taşması).
4. **Alt Ajan 3 (Kalite Kapısı, Canlı Yayın & Fiziksel Cihaz):** Tüm statik analiz/test kapıları, `main` push, GitHub Actions koşuları, canlı JSON denetimi ve `arm64` APK kurulumu tamamlandı.

---

## 3. Statik Analiz ve Otomatik Test Kanıtları

| Katman | Komut | Sonuç |
|---|---|---|
| Python Tip Denetimi | `python -m mypy engine app.py` | `Success: no issues found in 60 source files` (`0` hata) |
| Python Lint Denetimi | `python -m ruff check engine app.py` | `All checks passed!` (`0` hata) |
| Python Birim Testleri | `python -m unittest discover -s engine/tests -v` | `Ran 130 tests in 29.057s — OK (skipped=2)` (`0` hata) |
| Flutter Statik Analiz | `flutter analyze` (`PUB_CACHE` yerel) | `No issues found!` (`0` sorun) |
| Flutter Widget Testleri | `flutter test` (`PUB_CACHE` yerel) | `34/34 All tests passed!` (`0` hata) |

---

## 4. GitHub Actions ve Canlı Üretim (`bulletin.json` & `track_record.json`) Kanıtları

- **`CI` (`ci.yml`):** Run ID `46218345333` — `conclusion: success` (`52s`)  
  URL: `https://github.com/naziffarm4/futbol-skor-analiz/actions/runs/46218345333`
- **`Update Football Bulletin` (`update_bulletin.yml` + Pages Deploy):** Run ID `46218346519` — `conclusion: success` (`1m14s`)  
  URL: `https://github.com/naziffarm4/futbol-skor-analiz/actions/runs/46218346519`

### Canlı `bulletin.json` Sıfır-Çelişki Denetimi (`generated_at: 2026-11-29T03:01:15.670900+00:00`)
- **Toplam Aktif Maç:** `19`
- **`score_vs_1x2` (`_outcome_sign(score) != predicted_1x2`):** **`0`**
- **`htft_vs_1x2` (`ht_ft.split('/')[1] != predicted_1x2`):** **`0`**
- **`ht_score_vs_htft` (`_outcome_sign(ht_score) != ht_ft.split('/')[0]` veya `FT < HT`):** **`0`**
- **`htft_sum_errors` (9'lu İY/MS toplamı != `1.0000`):** **`0`** (`19 / 19` maçta `sum == 1.0000`)

| Örnek Canlı Maç | 1X2 Olasılıkları (`1 / X / 2`) | Ana Tahmin | Seçilen Tutarlı Skor | Ham `top_scores[0]` | Seçilen İY/MS | Seçilen İY Skoru | 9'lu İY/MS Toplam |
|---|---|---|---|---|---|---|---|
| Arsenal vs Manchester City | `%44.7 / %25.0 / %30.3` | `MS 1` | **`1-0`** | `1-1 (%11.86)` | **`1/1`** | **`1-0`** | `1.0000` |
| Toulouse vs Stade Rennais | `%43.0 / %23.3 / %33.7` | `MS 1` | **`2-1`** | `1-1 (%10.20)` | **`1/1`** | **`1-0`** | `1.0000` |
| Valencia vs Osasuna | `%46.6 / %29.4 / %24.0` | `MS 1` | **`1-0`** | `1-1 (%13.93)` | **`1/1`** | **`1-0`** | `1.0000` |
| Everton vs Liverpool | `%36.3 / %26.9 / %36.8` | `MS 2` | **`0-1`** | `1-1 (%12.66)` | **`2/2`** | **`0-1`** | `1.0000` |
| Fulham vs AFC Bournemouth | `%38.1 / %26.5 / %35.4` | `MS 1` | **`1-0`** | `1-1 (%12.51)` | **`1/1`** | **`1-0`** | `1.0000` |
| Celta Vigo vs Villarreal | `%32.9 / %32.4 / %34.7` | `MS 2` | **`0-1`** | `1-1 (%14.96)` | **`2/2`** | **`0-1`** | `1.0000` |

### Canlı `track_record.json` Denetimi (`generated_at: 2026-11-29T03:01:15.720289+00:00`)
- **`settled_count`:** `12`, **`pending_count`:** `19`
- **`p_btts_yes` Dolu Kayıt:** `12 / 12`
- **`top_ht_ft_codes` Dolu Kayıt:** `12 / 12`
- **Doğrulanan Örnek (`Manchester United vs Brentford`):**
  - `predicted_ht_ft: "1/1"`, `actual_ht_ft: "2/2"`, `top_ht_ft_codes: ["1/1", "2/2", "X/1"]`
  - `hit_ht_ft_top1: false`, `hit_ht_ft_top3: true`, `p_btts_yes: 0.5792`, `hit_btts: false`
  - Yeni mobil ekranda karşılığı: **Kırmızı `✗ İY/MS`** + ayrı nötr **`İlk 3 adaydaydı`** + **Kırmızı `✗ KG Var`** (`✓ İY/MS Top-3` yeşil rozeti tamamen kaldırıldı!).

---

## 5. Hafif `arm64` Release APK ve Fiziksel Telefon Canlılık Kanıtı

- **Derleme Komutu:** `flutter build apk --release --target-platform android-arm64`
- **Çıktı Dosyası:** `mobile/build/app/outputs/flutter-apk/app-release.apk`
- **Boyut:** `18.313.560` bayt (**`17,47 MB` < `22 MB`**)
- **Fiziksel Cihaz:** `VKVCX8EQBE9PAIXG` (`2602EPTC0G` / `warhol_global`)
- **Kurulum (`adb install -r`):** `Performing Streamed Install -> Success`
- **Soğuk Açılış & Canlılık:** `com.futbol.bulten.futbol_skor_bulteni/.MainActivity` başlatıldı -> aktif süreç **`PID 22279`**, `adb logcat -d` üzerinde `FATAL EXCEPTION` / `AndroidRuntime` / `FlutterError` / `RenderFlex overflowed` sayısı: **`0`**.

---

## 6. Kapanış (`graphify --update`) Bilgi Grafiği Özeti

- **Artımlı Yeniden Çıkarılan Dosyalar:** `13` (`10` kod dosyası + `3` görev/rapor belgesi)
- **Güncel Grafik Boyutu:** `2.932` düğüm (`+33` yeni düğüm), `6.114` kenar (`+75` yeni kenar), `142` topluluk
- **Sağlık Denetimi (`diagnose_extraction`):** `missing_endpoint_edges: 0`, `dangling_endpoint_edges: 0`, `collapsed_edges: 0` (`self_loop_edges: 4` — özyinelemeli yardımcılar)
- **Eklenen Hiper-Kenarlar:**
  1. `gorev_20_zero_contradiction_prediction_pipeline` (`predict_score_distribution`, `generate_match_analysis_texts`, `test_zero_contradiction_point_picks_across_100_plus_scenarios`)
  2. `gorev_20_honest_track_record_badges_flow` (`_compute_ht_ft_eval`, `SettledMatchItem`, `_SettledMatchTile`)
- **Çıktılar:** `graphify-out/graph.json`, `graphify-out/GRAPH_REPORT.md`, `graphify-out/graph.html`

