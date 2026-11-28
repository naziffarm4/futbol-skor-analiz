# GÖREV-15: Gerçek Dixon-Coles Joint MLE, Elo Kıyas Çizgisi, Sezon Taşıma, 10 Sezon Süper Lig Backtesti ve %100 Saf Model + Ayrı Piyasa Kıyas (Çift Görünüm)

## 1. Amaç ve Stratejik Dönüşüm
Projenin tahmin çekirdeğini **"piyasa oranıyla harmanlanmış sezgisel oran modeli"** konumundan çıkarıp **gerçek, rakip-gücü düzeltmeli, piyasa-bağımsız istatistiksel modele** taşımak:

1. **Üretimde %100 Saf Model (`α = 0`) + Ayrı Piyasa Kıyas / Fark (Çift Görünüm):**
   - `DEFAULT_MARKET_BLEND_ALPHA = 0.0` yapılır; üretimdeki tüm 1X2, 2.5 Üst/Alt, KG Var/Yok, skor ve 9'lu İY/MS olasılıkları **yalnızca saf istatistiksel modelden** üretilir (piyasa oranından sıfır kirlenme).
   - Canlı The Odds API konsensüsü mevcutsa tahmine karıştırılmadan ayrı bir **`market_comparison`** bloğunda (*Model vs Piyasa / Value farkı*) şeffaf kıyas olarak sunulur.
2. **Gerçek Dixon-Coles Joint MLE (`engine/predictors/dc_fit.py`):**
   - Mevcut rakip-güçsüz basit gol oranları yerine, her takımın hücum ($\alpha_i$) ve savunma ($\beta_j$) parametrelerini, lig iç saha avantajını ($\gamma$) ve düşük skor korelasyonunu ($\rho$) **L2 düzenlileştirmeli ortak olabilirlik (Joint MLE)** ile birlikte uyduran saf Python (ek ağır `scipy`/`numpy` bağımlılığı olmadan) çözücü kurmak.
   - **Sezonlar Arası Güç Taşıma (Carry-Over Prior):** Bir önceki sezonun uydurulmuş takım güçlerini yeni sezona sönümlü ön bilgi olarak taşımak; yeni terfi eden takımlara bir önceki sezonun alt-sıra ortalaması ön bilgisini atamak.
3. **Dürüst Kıyas Çizgileri & 10 Sezon Süper Lig Backtesti (`reports/backtest_v4_pure_model.md`):**
   - **Elo (`engine/predictors/elo.py`):** Ev avantajı ayrı, gol farkına duyarlı, sezon başı ortalamaya geri çekilen Elo modeli.
   - **10 Sezon Süper Lig (`T1`, `1617..2627`, ~3.000+ maç)** + 4 lig çoklu sezon verisi; son 2 sezon (`2526 + 2627`) sıkı **Hold-Out** test kümesi (Süper Lig'de `~400+` hold-out maçı — istatistiksel olarak anlamlı örneklem!).
   - Kıyaslanan 6 yöntem: (1) Lig Ortalaması Sabit Baz, (2) Eski Sezgisel Oran Modeli, (3) **Elo**, (4) **Basit Poisson-MLE (`ρ=0`)**, (5) **Gerçek Dixon-Coles Joint MLE + Sezon Taşıma (Yeni Saf Model)**, (6) Saf Piyasa Kapanışı (yalnızca kıyas referansı).
   - Tüm 4 pazar (1X2, Üst/Alt 2.5, KG Var/Yok, 9'lu İY/MS) için kıyas çizgileri, ilk 8 hafta sezon başı kırılımı ve **eşleştirilmiş %95 Bootstrap CI (N=1000)** raporlanır.
4. **Mobil Çift Görünüm & Hafif `arm64` Release APK:**
   - `MatchDetailScreen` birincil olasılıkları **`Saf Model (Dixon-Coles MLE)`** rozetiyle, piyasa konsensüsünü ayrı **"Piyasa Kıyas / Fark (Value)"** kompakt kartıyla gösterir.
   - APK bu kez `--target-platform android-arm64` ile hafif (~17 MB) derlenip telefona kurulur.

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `engine/predictors/ratings.py`, `engine/predictors/poisson.py`, `engine/predictors/service.py`, `engine/predictors/analyst.py`, `engine/backtest/` ve `mobile/lib/widgets/match_outcome_summary_card.dart` ilişkilerini sorgula.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Gerçek Dixon-Coles Joint MLE & Elo Motoru Uzmanı (Quant Core Subagent)
- **Hedef Dosyalar:** `engine/predictors/dc_fit.py` (yeni), `engine/predictors/elo.py` (yeni), `engine/predictors/poisson.py`, `engine/predictors/service.py`, `engine/predictors/analyst.py`, `engine/models/schemas.py`, `engine/bulletin.py`
- **Yapılacaklar:**
  1. **`engine/predictors/dc_fit.py` (Saf Python Regularized Joint Dixon-Coles MLE):**
     - Parametreler: lig tabanı $\mu_0$, takım hücum $\alpha_i$, takım savunma $\beta_i$, iç saha avantajı $\gamma$, düşük skor korelasyonu $\rho \in [-0.35, 0.25]$; tanımlanabilirlik $\sum \alpha_i = 0$ ve L2 düzenlileştirme $\lambda_{\text{reg}}$.
     - **Sezonlar Arası Carry-Over Prior:** `prev_params` verilmişse her takımın hedef ortalaması `carry_weight * prev_param` (terfi eden yeni takımlar için önceki sezonun alt %25'lik diliminin ortalaması) etrafında düzenlileştirilir.
     - Hızlı analitik gradyan + diyagonal Newton / L-BFGS çözücüsü (saf Python `math`, `scipy` yok; 20 takım / 380 maç `< 100 ms`).
     - `fitted_expected_goals(home_id, away_id)` doğrudan $\lambda = \exp(\mu_0 + \alpha_h - \beta_a + \gamma)$ ve $\mu = \exp(\mu_0 + \alpha_a - \beta_h)$ üretir; canlı sakatlık çarpanları yalnızca üretimde (backtest dışı varsayım etiketiyle) uygulanabilir.
     - Sınıra dayanan (`MIN_EXPECTED_GOALS` / `MAX_EXPECTED_GOALS`) maçları sayaç/log ile kaydet.
  2. **`engine/predictors/elo.py`:**
     - Ev avantajı ayrı (`elo_home_adv`), gol farkına duyarlı K çarpanlı (`ln(|gd|+1)`), sezon geçişinde ortalamaya geri çekilen Elo reytingi ve 1X2 olasılık dönüştürücüsü (beraberlik eğrisiyle).
  3. **Saf Model Varsayılanı & Ayrı `market_comparison` (`poisson.py`, `schemas.py`, `service.py`, `bulletin.py`):**
     - `DEFAULT_MARKET_BLEND_ALPHA = 0.0` yap; `calculate_expected_goals` içindeki ölü `_ = home_advantage` parametresini temizle.
     - Üretim `PredictionService` artık yeni **Dixon-Coles Joint MLE** ile `%100 Saf Model` (`market_blended=False`) üretir.
     - The Odds API konsensüsü varsa tahmini değiştirmeden ayrı `market_comparison` nesnesine yazar (`p_home`, `p_draw`, `p_away`, `p_over25`, `bookmaker_count`, `edge_home`, `edge_draw`, `edge_away`, `edge_over25`).
     - `analyst.py`: Piyasa harmanı/önerisi dilini kaldır; analiz %100 saf istatistiksel model (Dixon-Coles MLE rakip-düzeltmeli güç, xG/şut, sakatlık, İY/MS) üzerinden konuşsun; piyasa farkı varsa ayrı kısa bir kıyas notu olarak verilsin.
  4. **Matematiksel Birim Testleri (`engine/tests/test_dc_fit_and_elo.py`):**
     - Rakip gücü testi: Zayıf rakiplere 3-0 kazanan takım vs güçlü rakiplere 2-1 kazanan takım ayrımı.
     - Analitik gradyan ≈ sonlu fark (finite-difference) doğrulaması (`< 1e-4`).
     - `DEFAULT_MARKET_BLEND_ALPHA == 0.0` ve `market_comparison` varlığında bile saf model olasılıklarının piyasa oranından **0.0000 etkilenmediği** kanıtı.
     - Sezon carry-over + terfi takımı ön bilgi testi ve Elo birim testleri.

#### 🤖 Alt Ajan 2: 10 Sezon Süper Lig & 4 Lig Çoklu Kıyas Backtest Uzmanı (Backtest Subagent)
- **Hedef Dosyalar:** `engine/backtest/` (büyük `cli.py` dosyası temiz alt modüllere bölünebilir), `reports/backtest_v4_pure_model.md`, `engine/tests/test_backtest.py`
- **Yapılacaklar:**
  1. **Çoklu Sezon Veri Çekimi:** Football-Data.co.uk `T1` (Süper Lig) için **en az 8–10 sezon** (`1617..2627`, hedef ~3.000+ maç) + `E0`, `SP1`, `F1` çoklu sezon CSV'leri (yerel engel durumunda mevcut `web.archive.org` bayt-birebir yansı desteği korunur).
  2. **Sıkı Hold-Out Protokolü:**
     - Seçim kümesi: `2425` ve öncesi (L2 `reg`, `carry_weight`, `rho` / `xi` seçimi yalnızca burada!).
     - **Hiç Görülmemiş Hold-Out Test Kümesi:** Son 2 sezon (`2526 + 2627` — Süper Lig'de ~400+ maç, 4 lig toplam ~1.800+ maç!).
  3. **6 Yöntem + 4 Pazar Karşılaştırması:**
     - Lig Ortalaması Sabit Baz, Eski Sezgisel Oran Modeli, **Elo**, **Basit Poisson-MLE (`ρ=0`)**, **Gerçek Dixon-Coles Joint MLE + Sezon Taşıma (`α=0` Saf Model)**, Saf Piyasa Kapanışı (kıyas referansı).
     - Pazarlar: **1X2** (RPS, Brier, Log-Loss, ECE), **Üst/Alt 2.5** (Brier, Log-Loss), **KG Var/Yok** (Brier, Log-Loss), **9'lu İY/MS** (Lig ortalaması İY/MS baz çizgisine karşı Brier, Log-Loss, Top-1, Top-3!).
     - **İlk 8 Hafta Kırılımı:** Carry-over açık vs kapalı sezon başı RPS/Log-Loss kanıtı.
     - **Eşleştirilmiş %95 Bootstrap CI (N=1000):** Yeni DC-MLE'nin hem eski sezgisel modele hem de Elo'ya karşı RPS/Log-Loss farkının anlamlılığı; piyasa kapanışına karşı mesafe (geçmiyorsa açıkça *"avantaj iddiası yok"* notu).
  4. Çıktıyı `reports/backtest_v4_pure_model.md` dosyasına yaz ve deterministik ağsız birim testlerini ekle.

#### 🤖 Alt Ajan 3: Mobil Çift Görünüm, QA, Canlı Yayın & Hafif `arm64` APK Uzmanı (Mobile/QA Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/match_outcome_summary_card.dart`, `mobile/lib/screens/match_detail_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. `PredictionModel`: `marketComparison` (`pHome`, `pDraw`, `pAway`, `pOver25`, `bookmakerCount`, `edgeHome`, `edgeDraw`, `edgeAway`, `edgeOver25`) ayrıştırması (geriye dönük uyumlu).
  2. **Çift Görünüm UI:**
     - Birincil olasılık kartı rozeti: **`Saf Model • Dixon-Coles MLE`** (piyasa kirlenmesi yok).
     - `marketComparison` varsa hemen altında sade, ayrı **"Piyasa Kıyas / Fark (Value)"** kompakt kartı (`Model` vs `Piyasa` ve `+ / -` puan farkı; 360×800 dar ekranda 0 taşma!).
     - Widget testine saf model + ayrı piyasa kıyas kartı doğrulaması ekle.
  3. **Tam Kalite Kapısı:**
     - `python -m mypy engine app.py` (0 hata)
     - `python -m ruff check engine app.py` (0 hata)
     - `python -m unittest discover -s engine/tests -v` (ağsız 0 hata, canlı testler `RUN_LIVE_TESTS` ile temiz atlanır)
     - `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
  4. **Canlı Yayın & Hafif `arm64` Release APK:**
     - `main` dalına push et, `ci.yml` (Python + Flutter) ve `update_bulletin.yml` yeşil doğrula; canlı `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` üzerinde `market_blended: false`, `market_comparison` ve 4 lig tam hafta + 9'lu İY/MS toplam `1.0000` kontrolünü kanıtla.
     - **`flutter build apk --release --target-platform android-arm64`** ile hafif (~17 MB) Release APK derle, bağlı telefona (`adb install -r`) yükle ve USB tüneli olmadan 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır; 10 sezon Süper Lig + 4 lig Hold-Out & Bootstrap tablosu ve tüm doğrulama kanıtlarını `tasks/GOREV-15-RAPOR.md` dosyasına kaydet.

---

## 3. Kabul Kriterleri
1. `DEFAULT_MARKET_BLEND_ALPHA == 0.0` ve üretim `bulletin.json` içinde tüm maçlarda `market_blended == False` + ayrı `market_comparison` bloğu.
2. Gerçek Dixon-Coles Joint MLE rakip gücü birim testi + sonlu fark gradyan testi geçmeli.
3. `reports/backtest_v4_pure_model.md` içinde **Süper Lig 8–10 sezon** + 4 ligde son 2 sezon Hold-Out (`2526+2627`), Elo & eski sezgisel & basit Poisson-MLE & piyasa kıyasları, ilk 8 hafta carry-over kırılımı ve %95 Bootstrap CI yer almalı.
4. `mypy` (0), `ruff` (0), `unittest` (0), `flutter analyze` (0), `flutter test` (0), GitHub `ci.yml` + `update_bulletin.yml` yeşil.
5. `app-release.apk` (`android-arm64`, `< 22 MB`) telefonda tünelsiz 0 logcat hatasıyla açılmalı.
