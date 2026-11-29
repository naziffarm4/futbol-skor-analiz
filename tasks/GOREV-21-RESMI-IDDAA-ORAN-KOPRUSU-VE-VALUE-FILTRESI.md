# GÖREV-21: %100 Resmi İddaa Oran Köprüsü (`market_comparison` 9/19 → 19/19), Maç Bazlı İddaa/EV Kartı ve Hızlı Değer Filtresi

## 1. Canlı Üretim Tanısı (Gerçek Veri Boşlukları)
29 Kasım 2026 canlı `bulletin.json` (`19` aktif maç) ve `track_record.json` (`12` sonuçlanan maç) denetiminde 3 yüksek etkili iyileştirme noktası tespit edildi:

1. **`market_comparison` Yalnızca `9 / 19` (%47) Maçta Dolu — Oysa `Iddaa-TR` Zaten `19 / 19` Maç Çekiyor!**
   - Eksik 10 maç arasında **Arsenal vs Manchester City**, **Fenerbahçe vs Erzurum BB**, **Brighton vs Newcastle**, **Fulham vs Bournemouth**, **Sunderland vs Tottenham** ve **Ligue 1'in tamamı (`0/3`)** bulunuyor.
   - Sebep 1 (`engine/scrapers/pipeline.py:1362–1374`): `market_odds` yalnızca `TheOddsAPI` + geçmiş CSV verisinden üretiliyor; hemen 6 satır aşağıda toplanan ücretsiz resmi `iddaa_odds` (`Iddaa-TR`) ile eksik maçlar tamamlanmıyor!
   - Sebep 2 (`engine/runner.py:277–392`): `all_market_odds` toplanıyor ancak `all_iddaa_odds` `combined_ingestion` üzerine aktarılmıyor; `bulletin.py:751` bu yüzden önbelleksiz/ekstra eşleştirme yapmak zorunda kalıyor.
   - Yan Etki: Karne ekranındaki **`Saf Model vs Piyasa` (`vs_market_metrics`)** metriği yalnızca `6/12` maçla (%50 kör) ölçülüyor!
2. **Resmi Türkiye İddaa Oranları (`1 / X / 2`, `2.5 Üst/Alt`, `KG Var/Yok`, `MBS`) Tekil Maç Detayında Görünmüyor:**
   - Resmi İddaa ondalık oranları şu an sadece `Kuponlar` ekranındaki 3 kuponda görünüyor; kullanıcı tekil bir maçı (örn. `Arsenal vs Manchester City` veya `Beşiktaş vs Galatasaray`) açtığında resmi İddaa oranlarını, `MBS` bilgisini ve her seçenek için gerçek `+%EV` (Beklenen Değer) avantajını göremiyor.
3. **Operasyonel Temizlik:**
   - `API-Football` ücretsiz planı `season > 2024` isteklerini her gün reddettiği halde (`plan: Free plans do not have access to this season`) her bülten koşusunda gereksiz HTTP isteği atıp `source_diagnostics` içine kırmızı hata bırakıyor.
   - `engine/tests/test_dc_fit_and_elo.py:380` tek koşuluk `100ms` duvar saati hız testi, paralel CPU yükü altında `109–196ms` ile yalancı-negatif (flaky) üretebiliyor.

---

## 2. Temel İlkeler (Değişmez Kısıtlar)
- **%100 Saf Model Korunur:** `DEFAULT_MARKET_BLEND_ALPHA = 0.0` ve `market_blended = False` kuralı **KESİNLİKLE BOZULMAZ**. Resmi İddaa ve piyasa oranları hiçbir zaman model olasılıklarına karıştırılmaz; yalnızca şeffaf kıyas (`Model vs Piyasa`), `EV` hesabı ve prospektif Karne ölçümü için kullanılır.
- **GÖREV-20 Sıfır-Çelişki Garantisi Korunur:** Tüm aktif maçlarda `score_vs_1x2 == 0`, `htft_vs_1x2 == 0`, `ht_score_vs_htft == 0`, `htft_sum == 1.0000`.
- **Geriye Dönük Uyumluluk:** `MarketComparison` yeni alanlarının tamamı opsiyonel (`default=None`) olur; `Prediction._non_db_fields` içinde kaldığı için Supabase DB şemasını bozmaz.

---

## 3. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `build_market_odds_map`, `build_iddaa_odds_map`, `IngestionPipeline.run_league`, `run_full_cycle`, `PredictionService`, `MarketComparison`, `MarketComparisonCard` ve `HomeScreen` düğümlerini sorgula.

### 🤖 Alt Ajan 1: Resmi İddaa → `market_comparison` Köprüsü & Operasyonel Temizlik (Backend Subagent)
- **Hedef Dosyalar:** `engine/models/schemas.py`, `engine/scrapers/pipeline.py`, `engine/runner.py`, `engine/predictors/service.py`, `engine/scrapers/sources/api_football.py`, `engine/tests/test_iddaa_tr_and_ht.py`, `engine/tests/test_dc_fit_and_elo.py`, `engine/tests/test_official_apis_and_archive.py`
- **Yapılacaklar:**
  1. **`MarketComparison` Şeması (`engine/models/schemas.py`):**
     - Mevcut alanları (`p_home`, `p_draw`, `p_away`, `p_over25`, `bookmaker_count`, `edge_home`, `edge_draw`, `edge_away`, `edge_over25`) bozmadan şu opsiyonel alanları ekle (tümü `default=None`):
       - `odds_source: str | None = None` (`"TheOddsAPI+Iddaa-TR"`, `"Iddaa-TR"`, `"TheOddsAPI"` gibi açık kaynak etiketi)
       - `mbs: int | None = Field(default=None, ge=1, le=5)`
       - `odds_home: float | None = Field(default=None, gt=1.0)`
       - `odds_draw: float | None = Field(default=None, gt=1.0)`
       - `odds_away: float | None = Field(default=None, gt=1.0)`
       - `odds_over25: float | None = Field(default=None, gt=1.0)`
       - `odds_under25: float | None = Field(default=None, gt=1.0)`
       - `odds_btts_yes: float | None = Field(default=None, gt=1.0)`
       - `odds_btts_no: float | None = Field(default=None, gt=1.0)`
       - `ev_home: float | None = None` (`round(p_model_home * odds_home - 1.0, 4)`)
       - `ev_draw: float | None = None`
       - `ev_away: float | None = None`
       - `ev_over25: float | None = None`
       - `ev_under25: float | None = None`
       - `ev_btts_yes: float | None = None`
       - `ev_btts_no: float | None = None`
  2. **Resmi İddaa → `market_odds` Birleştirme (`engine/scrapers/pipeline.py` & `engine/predictors/service.py`):**
     - `pipeline.py:run_league` içinde `iddaa_odds` oluşturulduktan sonra:
       - `market_odds` içinde **mevcut** olan `(hid, aid)` kayıtlarına karşılık gelen resmi `Iddaa-TR` kaydı varsa (`odds_source == "Iddaa-TR"`): resmi İddaa ondalık oranlarını (`odds_home/draw/away/over25/under25/btts_yes/btts_no`, `mbs`) ve `odds_source = "TheOddsAPI+Iddaa-TR"` bilgisini ekle (mevcut çoklu büro Power de-vigged `p_home/p_draw/p_away` değerlerini koru).
       - `market_odds` içinde **eksik** olan `(hid, aid)` maçlarında resmi `Iddaa-TR` kaydında geçerli `1/X/2` oranları (`> 1.0`) varsa, mevcut `devig_power` (ve 2 yollu `devig_two_way` / `over25`) ile marjdan arındırılmış `p_home`, `p_draw`, `p_away` (ve varsa `p_over25`), `bookmaker_count = 1`, `odds_source = "Iddaa-TR"` ve tüm resmi ondalık oranlar + `mbs` ile `market_odds[(hid, aid)]` girdisini oluştur!
     - `engine/predictors/service.py`: `_coerce_market_probs_entry` ve `MarketComparison` inşasında yeni opsiyonel oran/MBS alanlarını aktar; mevcut `p_home/p_draw/p_away/p_over25/p_under25/p_btts_yes/p_btts_no` saf model olasılıklarıyla her bir oran için `ev = round(p_model * odds - 1.0, 4)` değerlerini hesapla.
  3. **`engine/runner.py` `all_iddaa_odds` Aktarımı:**
     - `all_iddaa_odds: dict[Any, Any] = {}` topla ve döngü sonunda `combined_ingestion` üzerine `iddaa_odds` olarak ata (böylece `bulletin.py` ikinci kez ağ çağrısı yapmadan doğrudan döngüdeki `Iddaa-TR` verisini kullanır).
  4. **`API-Football` Ücretsiz Plan Koruması (`engine/scrapers/sources/api_football.py` & `pipeline.py`):**
     - `API_FOOTBALL_PAID_PLAN` ortam değişkeni `"true"` değilse ve istenen sezon yılı `> 2024` ise, reddedileceği kesin olan HTTP çağrısını atma; `source_diagnostics` içine net ve dürüst bilgi notu düş (`"Ücretsiz plan 2022–2024 ile sınırlı; 2026 sezonu için atlandı"`). Mevcut `season <= 2024` ve birim test mock'ları eksiksiz çalışmaya devam etsin!
  5. **Deterministik DC-MLE Hız Testi (`engine/tests/test_dc_fit_and_elo.py`):**
     - `test_carry_over_promoted_prior_clamped_xg_counter_and_speed_benchmark` içinde tek ölçüm yerine 3 koşunun en hızlısını (`min` elapsed) ölç ve üst sınırı CPU yüküne dayanıklı makul `0.150` saniye yap (algoritma hızını korurken paralel test yükünde yalancı-negatif üretmeyi bitir).
  6. **Yeni Birim Testleri:**
     - `TheOddsAPI` eksik olduğunda `Iddaa-TR` oranlarının `devig_power` ile `market_comparison`'a aktarıldığını, `ev_home/draw/away/over25/btts` hesaplarının doğruluğunu, `DEFAULT_MARKET_BLEND_ALPHA == 0.0` (saf model kontaminasyonsuz) kaldığını ve `runner.py`'nin `combined_ingestion.iddaa_odds` aktardığını testle kilitle.

### 🤖 Alt Ajan 2: Maç Bazlı Resmi İddaa Oranları + EV Kartı ve Ana Ekran Hızlı Değer Filtresi (Mobile Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/score_probability_bar.dart`, `mobile/lib/widgets/match_card.dart`, `mobile/lib/screens/home_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. **`MarketComparisonModel` (`mobile/lib/models/prediction_model.dart`):**
     - Opsiyonel alanları geriye uyumlu ayrıştır: `oddsSource`, `mbs`, `oddsHome`, `oddsDraw`, `oddsAway`, `oddsOver25`, `oddsUnder25`, `oddsBttsYes`, `oddsBttsNo`, `evHome`, `evDraw`, `evAway`, `evOver25`, `evUnder25`, `evBttsYes`, `evBttsNo`.
     - Yardımcı getter'lar ekle:
       - `bool get hasIddaaOdds` (`oddsHome != null && oddsDraw != null && oddsAway != null`)
       - `double? get bestPositiveEv` (tüm mevcut `ev*` alanları arasındaki en yüksek pozitif değer, yoksa `null`)
       - `String? get bestValueSummary` (örn. `'MS 1 • %+12.4 EV'` — `bestPositiveEv >= 0.05` ise)
  2. **Detay Ekranı — `MarketComparisonCard` İçinde Resmi İddaa Oranları & EV Şeridi (`mobile/lib/widgets/score_probability_bar.dart`):**
     - `comparison.hasIddaaOdds` true ise mevcut `Model vs Piyasa` hücrelerinin hemen altında kompakt, dar `360x800` ekranda sıfır taşmalı **`Resmi İddaa Oranları`** bölümü göster:
       - Üst satır: kaynak etiketi (`Iddaa-TR` / `TheOddsAPI+Iddaa-TR`) + varsa **`MBS X`** rozeti (dokununca `MBS` sözlük kartını açan `InfoBadgeButton(code: 'MBS')`) + **`EV`** ipucu (`InfoBadgeButton(code: 'EV')`).
       - `MS 1 / MS X / MS 2` ondalık oranları (örn. `1.92`, `3.30`, `3.65`) ve pozitifse yeşil `+%EV` rozeti.
       - Varsa `2.5 Üst / Alt` ve `KG Var / Yok` ondalık oranları + `EV` göstergesi.
  3. **Ana Ekran — Maç Kartında Kompakt Value Rozeti & 1 Satırlık Hızlı Filtre (`match_card.dart` & `home_screen.dart`):**
     - `MatchCard`: `bestPositiveEv != null && bestPositiveEv >= 0.05` ise alt rozetler `Wrap` içine küçük yeşil **`Değer +%XX`** (`EV`) rozeti ekle (sıfır taşma).
     - `HomeScreen`: Lig sekmesinin hemen altında (maç listesinin tepesinde) kompakt, tek satır yatay kaydırılabilir 3 filtre çipi ekle:
       - **`Tümü`** (varsayılan — mevcut tüm testler ve ilk açılış deneyimi %100 korunur!)
       - **`Değerli (EV+)`** (`bestPositiveEv >= 0.05` olan maçları süzer)
       - **`Yüksek Netlik`** (`confidencePercentage >= 60` olan maçları süzer)
       - Filtre sonucu 0 maç dönerse temiz boş durum mesajı + `"Tümünü Göster"` butonu sun.
  4. **Regresyon Widget Testi (`mobile/test/widget_test.dart` — Test 36):**
     - `360x800` dar ekranda:
       - `MarketComparisonModel` yeni İddaa oranları / MBS / EV alanlarının ayrıştırıldığını ve eski JSON'da (`null`) geriye uyumlu kırılmadığını doğrula.
       - `HomeScreen` üzerinde `Değerli (EV+)` filtresine dokununca yalnızca pozitif EV'li maçın kaldığını, `Tümü`ne dönünce tüm maçların geri geldiğini ve `0` `RenderFlex` taşması olduğunu kilitle.
       - `MatchDetailScreen` içinde `Resmi İddaa Oranları`, `MBS 1`, ondalık oranlar ve pozitif `EV` rozetlerinin taşmasız çizildiğini doğrula.

### 🤖 Alt Ajan 3: Kalite Kapısı, Canlı Yayın (`19/19` Kanıtı) & Hafif `arm64` APK (QA/Release Subagent)
- **Yapılacaklar:**
  1. `python -m mypy engine app.py` (`0` hata), `python -m ruff check engine app.py` (`0` hata), `python -m unittest discover -s engine/tests -v` (`0` hata).
  2. `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (`0` sorun) ve `flutter test` (`36/36` yeşil).
  3. `main` dalına push et, `ci.yml` ve `update_bulletin.yml` koşularını yeşil doğrula.
  4. Canlı `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` üzerinde:
     - `market_comparison` kapsamının `9/19` seviyesinden **`>= 17/19` (hedef `19/19`)** seviyesine çıktığını,
     - Resmi `Iddaa-TR` ondalık oranları ve `MBS` bilgisinin canlı maçlarda dolu olduğunu,
     - `market_blended == 0` (%100 saf model), `score_vs_1x2 == 0`, `htft_vs_1x2 == 0`, `ht_score_vs_htft == 0`, `htft_sum_err == 0` kaldığını kanıtla.
  5. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı fiziksel telefona (`adb install -r`) yükle ve `0` logcat hatasıyla açıldığını doğrula.

### Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm teknik kanıtları `tasks/GOREV-21-RAPOR.md` dosyasına kaydet.
