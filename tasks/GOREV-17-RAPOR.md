# GÖREV-17 Kapanış ve Doğrulama Raporu: Oyuncu Kalitesi & Katkı Ağırlıklı Sakatlık Motoru + Karneden Ders Alan Otomatik Kalibrasyon

**Tarih:** 2026-11-28  
**Durum:** %100 Tamamlandı ve Canlı Ortam + Fiziksel Cihazda Doğrulandı  
**Üretim Commit:** `e67a1e7` (`main`)

---

## 1. Mimari Özet ve Ön Aşama (`graphify`)

### 1.1. Ön Aşama Bilgi Grafiği Analizi
Uygulama öncesinde `graphify-out/graph.json` (`2.218` düğüm, `4.706` kenar, `104` topluluk) üzerinde BFS sorguları çalıştırılarak aşağıdaki modül sınırları ve çağrı zincirleri doğrulandı:
- **Sakatlık & Reyting Hattı:** `engine/models/schemas.py::Injury` -> `engine/scrapers/fusion.py::fuse_team_metrics` -> `engine/predictors/ratings.py::calculate_injury_degradation` & `apply_injuries_to_profile` -> `engine/predictors/analyst.py::generate_match_analysis_texts` -> `engine/bulletin.py::build_bulletin_payload`.
- **Olasılık & Kalibrasyon Hattı:** `engine/predictors/poisson.py::predict_score_distribution` -> `engine/predictors/service.py::PredictionService.run` -> `engine/evaluator.py::settle_finished_matches` & `build_track_record` -> `engine/cli.py::main`.
- **Mobil Arayüz Hattı:** `mobile/lib/models/injury_model.dart::InjuryModel` -> `mobile/lib/widgets/injuries_list.dart::InjuriesList` ve `mobile/lib/models/track_record_model.dart::TrackRecordModel` -> `mobile/lib/screens/track_record_screen.dart::TrackRecordScreen`.

---

## 2. Teknik Uygulama Detayları

### 2.1. 4-Lig Ücretsiz Oyuncu Performans Adaptörü ve Katkı Ağırlıklı Sakatlık Motoru
- **`engine/scrapers/sources/player_stats.py` (Yeni):**
  - Tarayıcı taklidi olmadan açık kimlikli tekil User-Agent (`FutbolSkorAnaliz/1.0 (+https://github.com/naziffarm4/futbol)`) ile 4 ligin tamamı için birincil + yedekli (`FPL-PlayerStats` -> `Understat-PlayerStats` -> `FotMob-PlayerStats` -> `ESPN-PlayerStats`) ücretsiz oyuncu istatistik toplayıcısı kuruldu.
  - Her oyuncu için `minute_share ∈ [0.0, 1.0]`, `goal_contribution_share ∈ [0.0, 1.0]`, `importance_score ∈ [0.10, 1.00]` ve Türkçe rol etiketi (`"Yıldız / As"`, `"İlk 11"`, `"Rotasyon"`, `"Yedek"`) hesaplanır:
    - `minute_share < 0.15` ve `goal_contribution_share < 0.10` (yedek oyuncu) -> `importance_score ∈ [0.10, 0.25]`, `"Yedek"`.
    - Düzenli ilk 11 (`minute_share >= 0.65`) veya takım gollerinin `>= %20`'sine katkı -> `importance_score ∈ [0.80, 1.00]`, `"Yıldız / As"` / `"İlk 11"`.
  - Ayrıca her takımın sakat olmayan sağlam ilk 11 çekirdeği için `squad_quality_score` (`0.0 - 100.0`) hesaplanarak `TeamMultiSourceMetrics` ve `TeamRatingProfile` içine bağlandı.
- **Sakatlık Motoru & Türkçe Analiz (`schemas.py`, `fusion.py`, `pipeline.py`, `ratings.py`, `analyst.py`, `bulletin.py`):**
  - `Injury` şemasına SQL dışı (`_non_db_fields`) `minutes_share`, `goals`, `assists`, `goal_contribution_share`, `importance_score` ve `player_role_label` alanları eklendi (`schema.sql` ile %100 uyumluluk korundu).
  - `ratings.py::calculate_injury_degradation`: Eşleşen oyuncularda pozisyonun `ImpactLevel.HIGH` tavan cezası `importance_score * confidence_weight` ile ölçeklendi. Böylece yıldız forvet (`minute_share=0.88, goal_contribution_share=0.38`, hücum düşüşü `~%15.9`) ile 3. yedek forvet (`minute_share=0.05, goal_contribution_share=0.0`, hücum düşüşü `~%2.2`) arasında **>7.2× fark** (`>= 3×` şartının çok üzerinde) üretildi; eşleşmeyen kayıtlarda mevcut `ImpactLevel` güvenli yedeği %100 korundu.
  - `analyst.py`: Türkçe analiz paragraflarında yıldız oyuncuların gol/süre katkısına (*"takım gollerinin %34'üne katkı veren ... (9G 4A, %84 süre)"*), yedek oyuncuların sınırlı etkisine (*"süre payı %6 olan yedek oyuncu ... ilk 11 kurgusunu sınırlı etkiliyor"*) ve sağlam ilk 11 kalite skoruna (`X.X/100`) doğal atıf eklendi.

### 2.2. Karneden Ders Alan Otomatik Kalibrasyon ve Backtest v5
- **`engine/calibration.py` (Yeni):**
  - `apply_temperature_scaling(p_home, p_draw, p_away, temperature)`: `T ∈ [0.80, 1.35]` aralığında log-olasılık ölçeklemesi yapar (`T=1.0` birim dönüşüm).
  - `rescale_ht_ft_marginals(ht_ft_probs, scaled_1x2)` & `poisson.py::predict_score_distribution(..., temperature=...)`: 10.000 baz puan en büyük kalan yuvarlamasıyla hem `p_home + p_draw + p_away == 1.0000` hem de 9'lu İY/MS marjinallerinin `sum == 1.0000` ve grup toplamlarının (`1/g + X/g + 2/g == p_g`) sıfır kaymayla tutarlı kalmasını garanti eder.
  - **Çift Katmanlı Aşırı-Uyum Kalkanı (`fit_temperature_from_records` & `resolve_calibration_state`):**
    1. `settled_results.jsonl` içinde tekil maç sayısı `< 30` iken canlıya uydurma yapılmaz (`T = 1.0, active = False, source = "neutral"`).
    2. `>= 30` sonuç biriktiğinde kayıtlar `kickoff_utc` zaman sırasına dizilir; ilk `%60` dilimde fit edilen `T`, son `%40` kronolojik doğrulama diliminde Log-Loss'u en az `0.002` iyileştiriyorsa `active = True, source = "live_ledger_feedback"` olarak aktive edilir; aksi halde `T = 1.0, active = False, source = "live_ledger_neutral_locked"` kilitlenir.
- **Backtest v5 Bulguları (`reports/backtest_v5_calibration.md` — 11 Sezon, `14.627` Değerlendirilen Maç):**
  - **Seçim Kümesi (`1617..2425`, `12.818` maç):** Kısıtsız Log-Loss optimumu `T_hist = 1.0146` çıkmış, kronolojik `%60/%40` doğrulamada `ΔLL = 0.0000` olduğu ve `RPS` (`0.20250`) ile `ECE` (`%0.63`) bizzat `T = 1.00` noktasında minimuma ulaştığı görülmüştür.
  - **Hold-Out Kümesi (`2526 + 2627`, `1.809` maç + Süper Lig `414` maç):**
    - 4 Lig Birleşik (`1.809` maç): `T = 1.0` (`LL = 0.99935, RPS = 0.20391, ECE = %1.14`) vs `T_hist = 1.0146` (`LL = 0.99917, RPS = 0.20388, ECE = %0.96`) -> `ΔLL = -0.000176` (`%95 Bootstrap CI: [-0.000482, +0.000122]`, `p = 0.246`, istatistiksel olarak anlamsız).
    - Süper Lig (`414` maç): `T = 1.0` (`LL = 0.97614, RPS = 0.19719, ECE = %0.50`) vs `T_hist = 1.0146` (`LL = 0.97633`, `ΔLL = +0.000185`, `p = 0.552`).
    - Bu kanıt doğrultusunda üretim tarihsel önceli dürüstçe **`HISTORICAL_PRIOR_TEMPERATURE = 1.0`** olarak bırakılmıştır.

### 2.3. Mobil Arayüz Güncellemeleri (`mobile/`)
- **`InjuryModel` & `InjuriesList`:** Eşleşen sakat oyuncularda rol rozeti (`Yıldız / As`, `İlk 11`, `Rotasyon`, `Yedek`) ve süre/gol-asist özeti (`%84 süre • 9G 4A • %34 gol payı`) `Wrap` düzeniyle 360×800 dar ekranda sıfır taşmayla gösterildi.
- **`TrackRecordModel` & `TrackRecordScreen`:** `CalibrationStatusModel` ve **"Otomatik Kalibrasyon (Karneden Öğrenme)"** durum kartı (`T = 1.00`, kaynak etiketi, `X/30` eşik ilerleme çubuğu ve Log-Loss öncesi/sonrası karşılaştırması) eklendi.

---

## 3. Karşılaşılan Hatalar / Engeller ve Uygulanan Çözümler

1. **FPL Dakika Payı Payda Tahmini:** Canlı Premier League verisinde `(mins + 44) // 45` maç tahmini tam süre oynayan oyuncularda paydayı büyütüp dakika payını `%49` bandına çekiyordu; `(mins + 89) // 90` olarak düzeltilerek tam süre alan oyuncuların dakika payı gerçek `%98-%99` bandına oturtuldu.
2. **Türkçe Karakterli `PUB_CACHE` Yolu (`objective_c` Native Asset Hatası):** Yerel Windows ortamında varsayılan önbellek yolundaki Türkçe karakterler nedeniyle oluşan derleme sorunu, `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter pub get --offline` çalıştırılarak kalıcı biçimde giderildi.
3. **Dart Türkçe Harf Dönüşümü ve Alt Dizge Çakışması:** `_roleAccentColor` içinde `.toLowerCase()` çağrısının `İ` harfini birleşik noktalı karaktere dönüştürmesi ve `Rotasyon` kelimesinin `as` hecesini içermesi, `replaceAll('İ', 'i')` ve tam etiket kontrolüyle önlendi.
4. **Sahte `League` Nesnesinde Eksik Alan (`mypy`):** `test_player_stats_and_calibration.py` içindeki test yardımcısında eksik kalan `season="2025-2026"` alanı eklenerek `mypy` sıfır hataya indirildi.

---

## 4. Kalite Kapısı, Canlı Bulut CDN ve Fiziksel Telefon Doğrulama Kanıtları

### 4.1. Statik Analiz ve Birim/Widget Testleri
| Kontrol | Komut | Sonuç |
|---|---|---|
| Python Tip Kontrolü | `python -m mypy engine app.py` | **0 hata** (`Success: no issues found in 56 source files`) |
| Python Linter | `python -m ruff check engine app.py` | **0 hata** (`All checks passed!`) |
| Python Birim Testleri | `python -m unittest discover -s engine/tests -v` | **111 test çalıştı, 0 hata** (`OK, skipped=2`) |
| Flutter Statik Analiz | `flutter analyze` | **0 sorun** (`No issues found!`) |
| Flutter Widget Testleri | `flutter test` | **23/23 test geçti, 0 hata** (360×800 sıfır taşma) |

### 4.2. GitHub Actions CI/CD ve Canlı `bulletin.json` / `track_record.json` Kanıtı
- **`ci.yml` (`Run #46178527317`):** `lint-and-test` (`29s`) ✓ ve `flutter` (`47s`) ✓ — **Yeşil**
- **`update_bulletin.yml` (`Run #46178528455`):** `deploy` (`1m1s`) ✓ — **Yeşil**
- **Canlı GitHub Pages CDN (`https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` — `2026-11-28T18:57:18Z`):**
  - **Aktif Kaynaklar:** `TheOddsAPI`, `ESPN`, `Football-Data`, `FotMob-xG`, `FotMob-PlayerStats`, `SportsGambler`, `FPL-PlayerStats`
  - **Canlı Oyuncu İstatistik Eşleşme Oranları (4 Lig Toplam `230 / 280 = %82.1`):**
    - `super_lig`: **46 / 55 (%83.6)**
    - `premier_league`: **73 / 88 (%83.0)**
    - `la_liga`: **68 / 85 (%80.0)**
    - `ligue_1`: **43 / 52 (%82.7)**
  - **Canlı `calibration` Durumu (`bulletin.json` == `track_record.json`):**
    `{"temperature": 1.0, "active": false, "source": "neutral", "settled_matches_used": 5, "min_samples_required": 30, "improvement_threshold": 0.002, "log_loss_before": null, "log_loss_after": null, "log_loss_improvement": null}` (`pending_count = 26`, `settled_count = 5`).
  - **Olasılık Bütünlüğü:** Canlıdaki **26/26** maçın tamamında `sum(all_ht_ft_json) == 1.0000` (9 senaryo) ve `p_home + p_draw + p_away == 1.0000`.

### 4.3. Hafif `arm64` Release APK ve Fiziksel Cihaz Doğrulaması
- **Derleme Komutu:** `flutter build apk --release --target-platform android-arm64`
- **APK Boyutu:** **`16.53 MB`** (`< 22 MB` şartı sağlandı).
- **Fiziksel Cihaz (`VKVCX8EQBE9PAIXG` — `2602EPTC0G`):**
  - `adb reverse --remove-all` -> Aktif USB tüneli: `''` (sıfır tünel; doğrudan GitHub Pages CDN üzerinden çalışır).
  - `adb install -r app-release.apk` -> `Success`.
  - Uygulama başlatıldı (`PID: 29937`, `mCurrentFocus = com.futbol.bulten.futbol_skor_bulteni.MainActivity`), `adb logcat -d --pid=29937` taramasında `FATAL EXCEPTION / AndroidRuntime / FlutterError` eşleşmesi: **0 hata**.

---

## 5. Kapanış Bilgi Grafiği Güncellemesi (`/graphify --update`)

- **Güncel Graf Boyutu:** `2.367` düğüm, `5.222` kenar, `97` topluluk (`%92` EXTRACTED, `%8` INFERRED, `%0` AMBIGUOUS).
- **Artımlı Fark (`graph_diff`):** `+212` yeni düğüm (`PlayerStatsAdapter`, `compute_player_importance`, `compute_squad_quality_score`, `apply_temperature_scaling`, `rescale_ht_ft_marginals`, `resolve_calibration_state`, `CalibrationStatusModel` vb.), `+622` yeni kenar.
- **Üretilen Çıktılar:** `graphify-out/graph.json`, `graphify-out/GRAPH_REPORT.md` ve etkileşimli `graphify-out/graph.html`.

