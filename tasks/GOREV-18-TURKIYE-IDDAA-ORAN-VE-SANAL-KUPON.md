# GÖREV-18: Türkiye Resmi İddaa Oranları, İddaa MBS Kurallı Sanal Kupon Motoru ve Canlı Sanal Kasa (%ROI) Karnesi

## 1. Amaç ve Kapsam
Modelin saf istatistiksel olasılıklarını gerçek hayatta herkesin tek bakışta anlayabileceği bir **Sanal Kasa / Paper-Trading Kupon Karnesi** ile sınamak:
1. **Türkiye Resmi İddaa Oran & MBS Adaptörü (`engine/scrapers/sources/iddaa_tr.py`):**
   - Bot koruması aşmadan (sıfır WAF/Cloudflare bypass, standart `FutbolSkorAnaliz/1.0` `httpx` GET), Türkiye'deki kamuya açık yasal İddaa program JSON uç noktalarının (İddaa resmi program / Spor Toto / yasal bayii program API'leri) hem yerel hem GitHub Actions `ubuntu-latest` ortamından erişilebilirliğini Faz 0'da test edip `docs/veri-kaynaklari.md` dosyasına kaydetmek.
   - Erişilen maçlar için gerçek **MBS (Minimum Bahis Sayısı)**, **MS 1/X/2**, **2.5 Alt/Üst**, **KG Var/Yok** ve **9'lu İY/MS** oranlarını çekmek (`odds_source = "Iddaa-TR"`).
   - Coğrafi/IP kısıtı nedeniyle İddaa uç noktasına erişilemeyen maç/ortamlarda sahte oran uydurmadan dürüstçe mevcut The Odds API oranına (`odds_source = "TheOddsAPI-Fallback"`) düşüp kaynağı açıkça etiketlemek.
2. **Türkiye İddaa Kurallı Sanal Kupon Motoru (`engine/coupons.py`):**
   - **Kesin Kural Doğrulayıcısı (`validate_iddaa_coupon`):**
     - **MBS Kuralı:** `len(selections) >= max(s.mbs for s in selections)` zorunlu!
     - **Çakışma Yasağı:** Aynı maç (`match_key`) aynı standart kombine kuponda en fazla 1 kez yer alabilir!
     - **İddaa Oran & Kazanç Hesabı:** Toplam oran = $\prod \text{oran}_i$, Sanal Birim = `100.0` puan, Potansiyel Sanal Kazanç = `100.0 * toplam_oran`, `EV = (p_birleşik * toplam_oran) - 1`.
   - **3 Otomatik Sanal Kupon (Maçlar Başlamadan Değişmez Dondurulur!):**
     1. **Banko / Dengeli Model Kuponu** (MBS uyumlu 3'lü kombine: `1X2` / `2.5 Üst-Alt` / `KG`),
     2. **Değer (Value / Pozitif EV) Kuponu** (`EV > 0` veren seçimler; `MBS=1` ise tekli, `MBS >= 2` ise en az `max(MBS)` maçlık kombine),
     3. **İY/MS Sürpriz Kuponu** (9'lu İY/MS dağılımından MBS uyumlu 2'li/3'lü kupon).
3. **Değişmez Kupon Defteri, HT Skor İyileştirmesi & Sanal Kasa Karnesi (`engine/coupons.py`, `engine/evaluator.py`, `.github/workflows/update_bulletin.yml`):**
   - `coupons_ledger.jsonl` (değişmez maç-öncesi dondurma: `min(kickoff_utc) > now_utc`) + `settled_coupons.jsonl` (tüm bacaklar bittiğinde otomatik `WON` / `LOST` sonuçlandırma).
   - **Canlı HT (İlk Yarı) Skor Desteği:** GÖREV-17 canlı denetiminde biten 5 maçın `ht_matches_count == 0` olduğu görüldü; biten maçların ilk yarı (`HT`) skorlarının da ESPN maç özetinden / Football-Data CSV'den güvenilir çekilmesini iyileştirerek canlı İY/MS karnesi ve İY/MS kuponlarının otomatik sonuçlanmasını sağla!
   - Başlangıç Sanal Kasa: `1.000` puan → Güncel Kasa, Net Kâr/Zarar, **`%ROI`**, Kazanılan/Kaybedilen/Bekleyen Kupon sayıları (`bulletin.json["coupons"]`, `track_record.json["coupon_bankroll"]`).
4. **Mobil Kuponlar & Sanal Kasa UI + Hafif `arm64` APK (`mobile/`):**
   - `HomeScreen` üst çubuğuna kompakt **"Kuponlar"** düğmesi ve yeni `CouponsScreen` (aktif haftanın dondurulmuş İddaa kuponları, `MBS ✓` ve oran kaynağı rozeti, bacak bazında İddaa oranı + Saf Model `%` + `EV`, toplam oran, sanal kazanç, geçmiş kupon sonuçları ve Sanal Kasa `%ROI` özeti + `TrackRecordScreen` bağlantısı).
   - Açık sorumluluk reddi: *"Sanal Simülasyon (Paper-Trading) — Gerçek para içermez; modelin Türkiye İddaa kurallarıyla canlı sınama karnesidir."*

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `engine/scrapers/sources/the_odds_api.py`, `engine/ledger.py`, `engine/evaluator.py`, `engine/cli.py`, `.github/workflows/update_bulletin.yml` ve `mobile/lib/screens/track_record_screen.dart` ilişkilerini sorgula.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Türkiye İddaa Oran/MBS Adaptörü & HT Skor İyileştirmesi (Data Subagent)
- **Hedef Dosyalar:** `engine/scrapers/sources/iddaa_tr.py` (yeni), `engine/scrapers/sources/espn.py`, `engine/scrapers/fusion.py`, `engine/scrapers/pipeline.py`, `docs/veri-kaynaklari.md`
- **Yapılacaklar:**
  1. **Faz 0 Canlı Erişim Testi:** Bot-atlatmasız standart HTTP GET ile Türkiye kamuya açık resmi İddaa program JSON uç noktalarını (İddaa resmi program API / yasal bayii program uçları) test et; 4 lig için MBS + MS 1/X/2 + 2.5 Alt/Üst + KG + İY/MS oran yapısını ve HTTP durumunu `docs/veri-kaynaklari.md` dosyasına belgele.
  2. `engine/scrapers/sources/iddaa_tr.py`: Takım adı eşlemesi (`TeamAliasResolver`), MBS ayrıştırması, 1X2 / 2.5 Alt-Üst / KG / 9'lu İY-MS oranları + 6 saatlik disk önbelleği. Erişilemeyen maç/CI ortamında sessizce uydurma yapmadan `odds_source = "TheOddsAPI-Fallback"` yedeğine düşer.
  3. **Canlı HT Skor Zenginleştirmesi (`espn.py` / `pipeline.py`):** Biten (`FINISHED`) maçlarda ESPN maç verisi veya Football-Data CSV eşleşmesinden `ht_home_score` / `ht_away_score` bilgilerinin doldurulmasını iyileştir ki canlı İY/MS karnesi ve İY/MS kuponları otomatik sonuçlanabilsin.

#### 🤖 Alt Ajan 2: İddaa Kurallı Sanal Kupon Motoru, Değişmez Kupon Defteri & ROI Karnesi (Quant/Ledger Subagent)
- **Hedef Dosyalar:** `engine/coupons.py` (yeni), `engine/evaluator.py`, `engine/bulletin.py`, `engine/cli.py`, `.github/workflows/update_bulletin.yml`, `engine/tests/test_iddaa_and_coupons.py` (yeni)
- **Yapılacaklar:**
  1. `validate_iddaa_coupon(selections)`:
     - `MBS` ihlalini (`len(selections) < max(mbs)`),
     - Aynı maç çakışmasını (duplicate `match_key`),
     - Geçersiz oran (`<= 1.0`) durumlarını kesin reddeden doğrulayıcı.
  2. `build_weekly_iddaa_coupons(bulletin, iddaa_odds, now_utc)`: 3 kupon tipini (**Dengeli 3'lü**, **Değer / EV**, **İY/MS Sürpriz**) yalnızca `kickoff > now_utc` maçlarından ve tüm İddaa kurallarına uyarak üretir.
  3. `freeze_coupons(...)` & `settle_coupons(...)`: `coupons_ledger.jsonl` + `settled_coupons.jsonl` (değişmez maç-öncesi kilit; tüm bacaklar bitince `WON`/`LOST`, 1.000 sanal puan başlangıç kasası, güncel kasa, `%ROI`, kazanma oranı).
  4. `cli.py` & `update_bulletin.yml`: Önceki kupon defterini Pages + `actions/cache@v4`'ten tohumlayıp güncelleyerek `dist/ledger/coupons_ledger.jsonl`, `dist/ledger/settled_coupons.jsonl`, `dist/coupons.json`, `dist/bulletin.json` (`coupons` + `track_record.coupon_bankroll`) yayınla.
  5. `engine/tests/test_iddaa_and_coupons.py`: MBS=3 olan maçın 2'li kuponda reddi, aynı maç çakışma reddi, maç başladıktan sonra kupon dondurma kilidi (immutability), WON/LOST sanal kasa & `%ROI` hesabı ve HT skorlu İY/MS kupon sonuçlandırma testleri.

#### 🤖 Alt Ajan 3: Mobil Kuponlar UI, QA, Canlı Yayın & Hafif `arm64` APK (Mobile/QA Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/coupon_model.dart` (yeni), `mobile/lib/models/track_record_model.dart`, `mobile/lib/services/bulletin_api_service.dart`, `mobile/lib/screens/coupons_screen.dart` (yeni), `mobile/lib/screens/home_screen.dart`, `mobile/lib/screens/track_record_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. `CouponModel` & `CouponBankrollModel` (geriye dönük uyumlu JSON ayrıştırma).
  2. `HomeScreen` üst çubuğuna kompakt **"Kuponlar"** düğmesi + `CouponsScreen` (aktif dondurulmuş kupon kartları: `MBS ✓`, oran kaynağı rozeti, her bacakta Maç + Seçim + Oran + Saf Model `%` + `EV` + `MBS`, toplam oran, 100 sanal puan, potansiyel sanal kazanç, Sanal Kasa `%ROI` özeti ve geçmiş sonuçlanmış kuponlar, 360×800 sıfır taşma).
  3. `TrackRecordScreen` içine Sanal Kasa & Kupon Karnesi özet kartı + `widget_test.dart` testleri.
  4. Tam kalite kapısı: `python -m mypy engine app.py` (0 hata), `python -m ruff check engine app.py` (0 hata), `python -m unittest discover -s engine/tests -v` (0 hata), `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
  5. `main` dalına push et, `ci.yml` ve `update_bulletin.yml` yeşil doğrula; canlı `https://naziffarm4.github.io/futbol-skor-analiz/coupons.json`, `bulletin.json` ve `track_record.json` üzerinde dondurulmuş MBS-uyumlu kuponları kanıtla.
  6. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı telefona (`adb install -r`) yükle ve USB tüneli olmadan 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır; Faz 0 Türkiye İddaa erişim sonucu, canlı üretilen kupon örnekleri ve tüm doğrulama kanıtlarını `tasks/GOREV-18-RAPOR.md` dosyasına kaydet.
