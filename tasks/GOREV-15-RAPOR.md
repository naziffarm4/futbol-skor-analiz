# GÖREV-15: Gerçek Dixon-Coles Joint MLE, Elo Kıyas Çizgisi, Sezon Taşıma, 10+ Sezon Süper Lig Backtesti ve %100 Saf Model + Ayrı Piyasa Kıyas — Teknik Doğrulama ve Kapanış Raporu

**Tarih:** 2026-11-28  
**Özellik Commit:** `e71409d` (`feat(gorev-15): pure Dixon-Coles joint MLE, Elo benchmark, 10-season holdout v4 & dual-view market UI`)  
**GitHub Actions CI (`ci.yml`):** Run **`46149371515`** — `success` (`lint-and-test`: 30 sn, `flutter`: 50 sn)  
**Canlı Bülten Yayını (`update_bulletin.yml`):** Run **`46149417990`** — `success` (43 sn)  
**Canlı Yayın URL:** `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` (`generated_at: 2026-11-28T13:24:27.871625+00:00`)  
**Hafif `arm64` Release APK:** `mobile/build/app/outputs/flutter-apk/app-release.apk` (**17.263.356 bayt / 16,46 MiB**, SHA-256: `42EE79F5D8AA541F3D4B8C000FF243F6565E1A04D4D3E96ADD99D95DB5DE5051`)  
**Fiziksel Cihaz Kurulum & Canlılık:** `VKVCX8EQBE9PAIXG` (`2602EPTC0G`, USB tünel `0`, `adb install -r -> Success`, `LIVE_PID=26715`, `ERROR_LINES=0`)

---

## 1. Mimari ve Stratejik Dönüşüm Özeti

1. **Üretimde %100 Saf İstatistiksel Model (`DEFAULT_MARKET_BLEND_ALPHA = 0.0`) + Sıfır Piyasa Kirlenmesi:**
   - `engine/predictors/poisson.py` içinde `DEFAULT_MARKET_BLEND_ALPHA = 0.0` yapıldı; `calculate_expected_goals` ve `predict_score_distribution` içindeki ölü `home_advantage` parametresi tamamen temizlendi.
   - Üretimdeki tüm **1X2**, **2.5 Üst/Alt**, **KG Var/Yok**, **en olası skorlar** ve **9 yönlü İY/MS** olasılıkları %100 saf istatistiksel modelden üretilir (`market_blended: false`, `market_blend_weight: 0.0`, piyasa oranından **0.0000** etkilenme birim testiyle kanıtlandı).
   - Canlı `TheOddsAPI` konsensüs oranları mevcut olduğunda tahmine karıştırılmadan `Prediction.market_comparison` (`MarketComparison`) bloğuna (`p_home`, `p_draw`, `p_away`, `p_over25`, `bookmaker_count`, `edge_home`, `edge_draw`, `edge_away`, `edge_over25`) ayrı şeffaf kıyas verisi olarak yazıldı.
2. **Saf Python L2-Düzenlileştirmeli Ortak Dixon-Coles MLE (`engine/predictors/dc_fit.py`):**
   - Hiçbir ek ağır bağımlılık (`scipy`/`numpy` yok) eklenmeden, her takımın rakip-gücü düzeltmeli hücum ($\alpha_i$) ve savunma ($\beta_i$) katsayılarını, lig tabanını ($\mu_0$), iç saha avantajını ($\gamma$) ve düşük skor korelasyonunu ($\rho \in [-0.35, 0.25]$) analitik gradyan + Barzilai-Borwein / Sherman-Morrison öniyileştirmeli **L-BFGS (`m=7`)** ile birlikte uyduran çözücü yazıldı (`20 takım / 380 maç` çözüm süresi: **50,68 ms**, `< 100 ms` hedefinin yarısı).
   - $\alpha_{N-1} = -\sum_{k=0}^{N-2} u_k$ parametrizasyonu ile $\sum_i \alpha_i = 0$ tanımlanabilirlik kısıtı özdeş olarak sağlandı; analitik gradyan ile merkezi sonlu farklar (`central finite-difference`) arasındaki sapmanın **`< 1e-7`** olduğu doğrulandı.
   - **Sezonlar Arası Carry-Over + Alt %25 Terfi Önselliği:** Önceki sezonun uydurulmuş takım güçleri sönümlü ön bilgi olarak taşındı; yeni terfi eden takımlara bir önceki sezonun en alt %25'lik diliminin ortalaması atandı; sınıra çarpan beklenen goller `clamped_xg_count` sayacıyla izlendi.
3. **Futbol Elo Kıyas Çizgisi (`engine/predictors/elo.py`):**
   - Ev avantajı ayrı (`home_advantage = 65.0`), gol farkına duyarlı $K \cdot (1 + \ln(|\Delta g| + 1))$ çarpanlı, Gauss beraberlik eğrili ve sezon başında ortalamaya geri çekilen (+ alt %25 terfi önselli) `EloRatingSystem` kuruldu.
4. **Saf Model Odaklı Analist Metinleri (`engine/predictors/analyst.py`) & Mobil Çift Görünüm UI:**
   - Piyasa harmanı / bahis önerisi ifadeleri tamamen kaldırıldı; analiz metinleri %100 saf Dixon-Coles MLE, xG/şut, sakatlık ve İY/MS dinamikleri üzerinden üretilirken piyasa verisi varsa yalnızca `match_overview_text` sonunda tek cümlelik tarafsız kıyas notu eklendi.
   - Mobil `MatchDetailScreen` birincil kartta **`Saf Model • Dixon-Coles MLE`** rozetini (`pure_model_badge`), hemen altında ayrı kompakt **`Piyasa Kıyas / Fark (Value)`** kartını (`market_comparison_card`) `360×800` dar ekranda **0 piksel taşma** ile gösterir.

---

## 2. Ön Aşama (`graphify`) Bulguları ve Değişen Dosyalar

- Ön aşamada `graphify-out/graph.json` (`1.850` düğüm, `3.748` kenar, `89` topluluk) üzerinde BFS sorguları çalıştırılarak `ratings.py`, `poisson.py`, `service.py`, `analyst.py`, `engine/backtest/` ve mobil `MatchOutcomeSummaryCard` (`mobile/lib/widgets/score_probability_bar.dart:151`) bağımlılıkları haritalandı.
- **Oluşturulan / Güncellenen Dosyalar:**
  - **Quant Core (Alt Ajan 1):** `engine/predictors/dc_fit.py` (yeni), `engine/predictors/elo.py` (yeni), `engine/predictors/poisson.py`, `engine/predictors/ratings.py`, `engine/predictors/service.py`, `engine/predictors/analyst.py`, `engine/predictors/__init__.py`, `engine/models/schemas.py`, `engine/models/__init__.py`, `engine/bulletin.py`, `.github/workflows/update_bulletin.yml`, `engine/tests/test_dc_fit_and_elo.py` (yeni), `engine/tests/test_predictors.py`, `engine/tests/test_ht_ft_and_xg.py`, `engine/tests/test_market_blend_and_decay.py`.
  - **Backtest v4 (Alt Ajan 2):** `engine/backtest/v4_holdout.py` (yeni), `engine/backtest/metrics.py`, `engine/backtest/runner.py`, `engine/backtest/cli.py`, `engine/backtest/__init__.py`, `reports/backtest_v4_pure_model.md` (yeni), `engine/tests/test_backtest.py`.
  - **Mobil Çift Görünüm UI (Alt Ajan 3):** `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/score_probability_bar.dart`, `mobile/lib/screens/match_detail_screen.dart`, `mobile/test/widget_test.dart`.

---

## 3. 11 Sezon (`1617..2627`, 14.748 Gerçek Maç) Sıkı Hold-Out Backtest v4 Sonuçları

Tam teknik rapor: `reports/backtest_v4_pure_model.md`

### 3.1. Çok Sezonlu Gerçek Veri Envanteri ve Sızıntısız Bölünme (`clamped_xg_count = 1 / 14.627`, Hold-Out: `0`)

- **Seçim Kümesi (`1617..2425` — 9 Tam Sezon):** `12.939` maç (`12.818` değerlendirilen). Kilitlenen hiperparametreler yalnızca bu kümede seçildi:
  - DC-MLE & Basit Poisson-MLE: `reg_lambda = 18.00`, `carry_weight = 1.00`, `time_decay_xi = 0.0035`, `market_blend_alpha = 0.00`.
  - Elo: `k_factor = 16.0`, `home_advantage = 65.0`, `season_reversion = 0.28`.
- **Hiç Görülmemiş Hold-Out Test Kümesi (`2526 + 2627` — Son 2 Sezon):** **`1.809` maç** (`Süper Lig T1`: **`414` maç**, `Premier League E0`: `490` maç, `La Liga SP1`: `509` maç, `Ligue 1 F1`: `396` maç; toplam Süper Lig verisi **`3.502` maç**).

### 3.2. Hold-Out (`2526 + 2627`) — 4 Lig Birleşik (`n = 1.809`) ve Süper Lig `T1` (`n = 414`) 6 Yöntem × 4 Pazar Özeti

| Kapsam | Yöntem | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Üst 2.5 Brier (↓) | KG Var Brier (↓) | 9'lu İY/MS LL (↓) | İY/MS Top-3 (↑) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **4 Lig Hold-Out** | 1. Lig Ortalaması Sabit Baz | 1809 | `0.22755` | `0.64510` | `1.06750` | %0.34 | `0.24928` | `0.24917` | `1.95024` | %59.09 |
| **4 Lig Hold-Out** | 2. Eski Sezgisel Oran Modeli (`α=0`) | 1809 | `0.21005` | `0.60866` | `1.01698` | %0.69 | `0.25319` | `0.25464` | `1.91791` | %64.07 |
| **4 Lig Hold-Out** | 3. Elo Derecelendirme Sistemi | 1809 | `0.20417` | `0.59675` | `0.99908` | %1.54 | `0.24928` | `0.24979` | `1.88570` | %63.52 |
| **4 Lig Hold-Out** | 4. Basit Poisson-MLE (`ρ=0`) | 1809 | `0.20382` | `0.59577` | `0.99720` | %1.31 | `0.24921` | `0.25258` | `1.88156` | %64.34 |
| **4 Lig Hold-Out** | **5. Gerçek Dixon-Coles Joint MLE (`α=0` Saf)** | **1809** | **`0.20391`** | **`0.59669`** | **`0.99935`** | **%1.14** | **`0.24924`** | **`0.25155`** | **`1.88452`** | **%65.34** |
| **4 Lig Hold-Out** | 6. Saf Piyasa Kapanışı *(Referans)* | 1809 | `0.19628` | `0.57905` | `0.97182` | %0.71 | `0.23694` | - | - | - |
| **Süper Lig (`T1`)** | 1. Lig Ortalaması Sabit Baz | 414 | `0.22961` | `0.64978` | `1.07386` | %1.08 | `0.24813` | `0.25100` | `1.92905` | %59.90 |
| **Süper Lig (`T1`)** | 2. Eski Sezgisel Oran Modeli (`α=0`) | 414 | `0.20379` | `0.59692` | `0.99975` | %2.39 | `0.25086` | `0.25694` | `1.86700` | %64.01 |
| **Süper Lig (`T1`)** | 3. Elo Derecelendirme Sistemi | 414 | `0.20010` | `0.59125` | `0.98911` | %2.12 | `0.24813` | `0.25390` | `1.84846` | %64.01 |
| **Süper Lig (`T1`)** | 4. Basit Poisson-MLE (`ρ=0`) | 414 | `0.19780` | `0.58368` | `0.98177` | %0.76 | `0.24671` | `0.25787` | `1.83959` | %65.94 |
| **Süper Lig (`T1`)** | **5. Gerçek Dixon-Coles Joint MLE (`α=0` Saf)** | **414** | **`0.19719`** | **`0.58133`** | **`0.97614`** | **%0.50** | **`0.24668`** | **`0.25481`** | **`1.83670`** | **%67.87** |
| **Süper Lig (`T1`)** | 6. Saf Piyasa Kapanışı *(Referans)* | 414 | `0.18760` | `0.56362` | `0.94791` | %0.79 | `0.23148` | - | - | - |

### 3.3. İlk 8 Hafta (`played < 8`) Carry-Over Ablasyonu ve Eşleştirilmiş %95 Bootstrap CI (`N=1000`, `seed=42`)

| Kapsam | Karşılaştırma (`Yeni - Baz`) | Maç | Ort. `ΔRPS` | `ΔRPS` %95 Bootstrap CI | `p(RPS)` | Ort. `ΔLog-Loss` | `ΔLL` %95 Bootstrap CI | Sonuç / Yorum |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **İlk 8 Hafta (4 Lig)** | **DC-MLE Carry-Over Açık vs Kapalı** | 612 | **`-0.020224`** | **`[-0.028426, -0.012459]`** | **`< 0.001`** | **`-0.061848`** | **`[-0.087576, -0.038853]`** | **%95 anlamlı iyileşme** |
| **İlk 8 Hafta (`T1`)** | **DC-MLE Carry-Over Açık vs Kapalı** | 146 | **`-0.017640`** | **`[-0.034191, -0.000155]`** | **`0.044`** | **`-0.054998`** | **`[-0.105900, -0.001018]`** | **%95 anlamlı iyileşme** |
| **Hold-Out (4 Lig)** | **Yeni DC-MLE vs Eski Sezgisel (`α=0`)** | 1809 | **`-0.006143`** | **`[-0.009551, -0.002760]`** | **`< 0.001`** | **`-0.017634`** | **`[-0.028485, -0.006490]`** | **%95 anlamlı üstün** |
| **Hold-Out (4 Lig)** | Yeni DC-MLE vs Elo | 1809 | `-0.000258` | `[-0.002470, +0.002007]` | `0.832` | `+0.000266` | `[-0.008191, +0.008562]` | 1X2 başa baş; İY/MS Top-3 DC üstün |
| **Hold-Out (4 Lig)** | Yeni DC-MLE vs Basit Poisson-MLE (`ρ=0`) | 1809 | `+0.000094` | `[-0.000317, +0.000522]` | `0.664` | `+0.002150` | `[-0.002021, +0.006595]` | 4 lig eşdeğer; `T1`'de DC `-0.00061` RPS / `-0.00562` LL önde |
| **Hold-Out (4 Lig)** | **Yeni DC-MLE vs Lig Ortalaması Sabit Baz** | 1809 | **`-0.023637`** | **`[-0.029730, -0.017492]`** | **`< 0.001`** | **`-0.068152`** | **`[-0.086880, -0.049490]`** | **%95 anlamlı üstün** |
| **Hold-Out (4 Lig)** | Yeni DC-MLE vs Saf Piyasa Kapanışı | 1809 | `+0.007629` | `[+0.004674, +0.010404]` | `< 0.001` | `+0.027529` | `[+0.017289, +0.037588]` | **Piyasa önde — avantaj iddiası yok** |

> **Dürüst Bilimsel Sonuç:** Saf istatistiksel model, eski rakip-güçsüz sezgisel oran modelini istatistiksel olarak anlamlı biçimde (`p < 0.001`) geçmekte ve sezon başı ilk 8 haftadaki soğuk başlangıç hatasını büyük ölçüde ortadan kaldırmaktadır (`p < 0.001`); ancak kapanış piyasası oranlarını geçmemektedir (`ΔRPS = +0.00763`). Bu nedenle piyasa karşısında istatistiksel üstünlük/avantaj iddiası yoktur ve piyasa konsensüsü üretimde modele karıştırılmadan yalnızca ayrı kıyas referansı olarak sunulur.

---

## 4. Karşılaşılan Hatalar / Engeller ve Uygulanan Çözümler

1. **L-BFGS Kuyruk Eğriliği Farkı (`dc_fit.py`):** Sıfır gol atan uç takım sentetik verisinde $\mu_0$ ile lojistik $\rho_z$ arasındaki eğrilik farkı ilk denemede 380 maçlık çözümü `119,69 ms` seviyesine çıkardı. `rho_z` üzerine hafif (`1e-3`) analitik kuyruk düzenlileştirmesi, sabit `lgamma` önbelleklemesi ve Barzilai-Borwein + Sherman-Morrison öniyileştirmesi eklenerek süre **`50,68 ms`** (`35` iterasyon) düzeyine indirildi.
2. **Wayback Machine TCP Hız Sınırı (`WinError 10061`):** 44 çok sezonlu CSV indirilirken anlık yeni bağlantılar hız sınırına takıldı; tek kalıcı (`keep-alive`) `httpx.Client` oturumu ve `2026id_ -> 2025id_ -> 2024id_ -> 2023id_` yansı zinciriyle 44 CSV eksiksiz çekildi.
3. **Önbellekten Korunan Liglerde Eski Harman Kalıntısı Koruması (`bulletin.py` & `update_bulletin.yml`):** GitHub Pages önceki bülteni tohumladığında olası bir yedekleme senaryosunda eski `market_blended: true` kaydının sızmaması için `_ensure_league_predictions_upgraded` fonksiyonuna otomatik saf model yükseltmesi ve `update_bulletin.yml` içine katı `market_blended is False` + `market_comparison` kapısı eklendi.
4. **Fiziksel Cihaz Bağlantısı:** İlk `adb devices` kontrolünde telefon yalnızca Bluetooth'ta göründüğü için kullanıcıdan USB bağlantısı istendi; USB bağlandıktan sonra `adb install -r` ve tünelsiz soğuk başlatma tek seferde geçti.

---

## 5. Tam Kalite Kapısı, Canlı Yayın (`bulletin.json`) ve Fiziksel Cihaz Kanıt Tablosu

| Kontrol Katmanı | Komut / Hedef | Sonuç | Kanıt |
|---|---|---|---|
| Python Linter | `python -m ruff check engine app.py` | **GEÇTİ (0 hata)** | `All checks passed!` |
| Python Statik Tip Analizi | `python -m mypy engine app.py` | **GEÇTİ (0 hata)** | `Success: no issues found in 49 source files` |
| Python Birim Testleri (Ağsız) | `python -m unittest discover -s engine/tests -v` | **GEÇTİ (0 hata)** | `Ran 88 tests in 21.883s — OK (skipped=2)` |
| Flutter Statik Analiz | `flutter analyze` | **GEÇTİ (0 sorun)** | `No issues found! (ran in 25.1s)` |
| Flutter Widget Testleri | `flutter test` | **GEÇTİ (17/17)** | `00:14 +17: All tests passed!` (`360×800` 0 taşma) |
| GitHub Actions CI (`ci.yml`) | Run ID **`46149371515`** (`main`) | **`success`** | `lint-and-test` (`140992394836`, 30s) + `flutter` (`140992395108`, 50s) yeşil |
| Canlı Bülten Yayını (`update_bulletin.yml`) | Run ID **`46149417990`** (`main`) | **`success`** | `deploy` (`140992570141`, 43s) yeşil |
| Canlı `bulletin.json` | `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` | **DOĞRULANDI** | `generated_at: 2026-11-28T13:24:27.871625+00:00`, 4 lig / 33 maç (`7+9+9+8`), tüm maçlarda `market_blended: false`, `max_w: 0.0`, 9'lu İY/MS toplam `1.0000`, 1X2 toplam `1.0000`, `17/33` yaklaşan maçta `market_comparison` (`bookmaker_count: 16..22`) |
| Hafif `arm64` Release APK | `flutter build apk --release --target-platform android-arm64` | **DOĞRULANDI** | **`17.263.356` B (`16,46 MiB` < `22 MB`)**, SHA-256: `42EE79F5D8AA541F3D4B8C000FF243F6565E1A04D4D3E96ADD99D95DB5DE5051` |
| Fiziksel Telefon (`adb`) | `VKVCX8EQBE9PAIXG` (`2602EPTC0G`, USB tünel `0`) | **DOĞRULANDI** | `adb install -r -> Success`, `LaunchState: COLD (207 ms)`, `LIVE_PID=26715`, `LOGCAT_TOTAL_LINES=52`, **`ERROR_LINES=0`** |
| Bilgi Grafiği (`/graphify --update`) | `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`, `graph.html`) | **GÜNCELLENDİ** | `1.850 -> 2.011` düğüm (`+230` yeni), `3.748 -> 4.264` kenar (`+646` yeni), `99` topluluk |
