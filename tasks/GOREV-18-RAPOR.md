# GÖREV-18 Kapanış ve Doğrulama Raporu: Türkiye Resmi İddaa Oranları, MBS Kurallı Sanal Kupon Motoru ve Canlı Sanal Kasa (%ROI) Karnesi

**Tarih (UTC):** `2026-11-28T19:52:00Z`  
**Ana Commit (`main`):** `01e03cf` (`feat(gorev-18): official Iddaa odds adapter, MBS virtual coupons & live ROI ledger`)  
**Canlı CI Koşusu (`ci.yml`):** `#46183299298` — **YEŞİL (`success`, 39s)**  
**Canlı Bülten & Kupon Yayını (`update_bulletin.yml`):** `#46183301934` — **YEŞİL (`success`, 1m3s)**  
**Canlı Uç Noktalar:**
- `https://naziffarm4.github.io/futbol-skor-analiz/coupons.json`
- `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json`
- `https://naziffarm4.github.io/futbol-skor-analiz/track_record.json`
- `https://naziffarm4.github.io/futbol-skor-analiz/ledger/coupons_ledger.jsonl`

---

## 1. Faz 0 Canlı Erişim Testi Sonuçları (`docs/veri-kaynaklari.md`)

Sıfır bot/WAF/Cloudflare bypass ilkesiyle, yalnızca standart `httpx` GET (`User-Agent: FutbolSkorAnaliz/1.0 (+https://github.com/naziffarm4/futbol-skor-analiz)`, `timeout=10s`) kullanılarak Türkiye yasal İddaa ve bayii JSON uç noktaları test edilmiştir:

| # | Uç Nokta | HTTP | Content-Type | CDN / WAF | Sonuç |
|---:|---|---:|---|---|---|
| 1 | `https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | **Birincil Resmi Kaynak** — 1.98 MB JSON, 4 hedef ligde (`ci=584, 43, 129, 381`) **24 canlı maç**, gerçek `mbc` (`MBS`), `1_1` (`MS 1/X/2`), `2_101` (`2.5 Alt/Üst`), `2_89` (`KG Var/Yok`) ve `2_90` (`9'lu İY/MS`) oranları. Hem yerel TR ortamından hem GitHub Actions `ubuntu-latest` (ABD) koşucusundan doğrudan erişilebilir olduğu canlı yayında kanıtlandı. |
| 2 | `https://sportsbookv2.iddaa.com/sportsbook/competitions` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | 400 turnuva tanımı (`584` Süper Lig, `43` Premier Lig, `129` La Liga, `381` Ligue 1). |
| 3 | `https://sportsbookv2.iddaa.com/sportsbook/get_market_config` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | Resmi pazar alt-tip kodları doğrulandı (`1_1`, `2_101`, `2_89`, `2_90`). |
| 4 | `https://bulten.nesine.com/api/bulten/getprebultenfull` | `200 OK` | `application/json; charset=utf-8` | Doğrudan (`cf=False`) | **İkincil Yasal Bayii Yedeği** — aynı `LC` ve `MT/MST` pazar kodlarıyla 4 ligde 24 maç. |
| 5 | `https://www.bilyoner.com/api/v3/mobile/aggregator/gamelist/all/v1?tab=1` | `400` | `application/json` | Cloudflare (`cf=True`) | Kimlik doğrulama hatası (`code: 40319`). |
| 6 | `https://www.tuttur.com/api/v2/bulletin/football` | `200` | `text/html` | Cloudflare (`cf=True`) | SPA HTML kabuğu. |
| 7 | `https://arsiv.mackolik.com/AjaxHandlers/IddaaHandler.aspx?command=morebets` | `406` | `text/html` | `nginx` | Dış istemci başlığı reddedildi. |

- **Önbellek & Yedekleme (`engine/scrapers/sources/iddaa_tr.py`):** 6 saatlik (`21600s`) atomik disk önbelleği (`engine/data/api_cache/iddaa_tr_cache.json`) kuruldu. Resmi İddaa kaynağında henüz açılmamış maçlar veya erişim kesintilerinde sahte oran uydurulmadan, yalnızca gerçek The Odds API piyasa verisi bulunan maçlar için `odds_source = "TheOddsAPI-Fallback"` etiketli yedek oran üretildi (veri yoksa `None`).

---

## 2. Canlı İlk Yarı (HT) Skor İyileştirmesi ve Karne Kanıtı

- **Tespit Edilen Kök Nedenler:**
  1. `engine/scrapers/fusion.py` (`cross_validate_match_scores`) fonksiyonu `espn_data.fixtures` üzerinden `finished_lookup` doldururken `ht_home_score` / `ht_away_score` alanlarını `ht_lookup` sözlüğüne aktarmıyordu.
  2. `engine/scrapers/sources/espn.py` içinde `0-0` biten maçların garantili `(0, 0)` İY skoru, `45'+X'` ilk yarı uzatma golü ayrımı, `linescores.displayValue` okuması ve eksik İY skorları için sınırlı `/summary?event={id}` tamamlayıcısı eksikti.
  3. `engine/evaluator.py` ve `engine/ledger.py` içinde, ilk sonuçlandırmada İY skoru henüz gelmemiş (`actual_ht_ft: null`) kayıtlara sonradan İY skoru ulaştığında dondurulmuş tahmin ve MS skoru sabit tutularak eksik İY alanlarını tamamlayan geri-doldurma (`ht_backfilled`) eklendi.
- **Canlı Karne Sonucu (`track_record.json`):**
  - GÖREV-17'de `0 / 5` olan `ht_settled_count`, canlı yayında **`7 / 7` (`settled_count: 7`, `ht_settled_count: 7`, `pending_count: 24`)** değerine ulaştı!
  - Canlı 9'lu İY/MS Top-1 isabeti: **`%42.86`** (`3/7`), Top-3 isabeti: **`%71.43`** (`5/7`).

---

## 3. Türkiye İddaa MBS Kurallı Sanal Kuponlar (`coupons.json` Canlı Örnekleri)

- **Doğrulayıcı (`validate_iddaa_coupon`):**
  - `len(selections) >= max(mbs)` zorunluluğu,
  - Aynı kuponda mükerrer maç (`match_key` / kanonik fikstür) yasağı,
  - `odds > 1.0` ve `0 < model_prob <= 1.0` doğrulaması,
  - `min(kickoff_utc) > now_utc` maç-öncesi değişmez dondurma kilidi (`coupons_ledger.jsonl`) ve tüm bacaklar tamamlandığında otomatik `WON` / `LOST` sonuçlandırma (`settled_coupons.jsonl`).
- **Canlı Yayında Dondurulan 3 Sanal İddaa Kuponu (`2026-11-28T19:51:53Z`):**
  1. **`2026-W48:value_ev` — Değer (Pozitif EV) Kuponu** (`MBS 1 ✓`, `legs=3`, `odds_source="Iddaa-TR"`):
     - `Crystal Palace vs Hull City` (Premier League) — `MS 2` @ **`3.46`** | Saf Model: `%48.5` | EV: `+%67.7` | `MBS 1`
     - `Everton vs Liverpool` (Premier League) — `MS 1` @ **`3.95`** | Saf Model: `%40.7` | EV: `+%60.7` | `MBS 1`
     - `Göztepe vs Trabzonspor` (Süper Lig) — `MS 1` @ **`3.00`** | Saf Model: `%50.2` | EV: `+%50.7` | `MBS 1`
     - **Toplam Oran:** `41.00` | **Sanal Birim:** `100 Puan` | **Potansiyel Sanal Kazanç:** `4.100,00 Puan`
  2. **`2026-W48:model_3fold` — Banko / Dengeli Model Kuponu** (`MBS 1 ✓`, `legs=3`, `odds_source="Iddaa-TR"`):
     - `Deportivo vs Barcelona` (La Liga) — `KG Var` @ **`1.46`** | Saf Model: `%68.1` | `MBS 1`
     - `Beşiktaş vs Galatasaray` (Süper Lig) — `2.5 Üst` @ **`1.37`** | Saf Model: `%67.0` | `MBS 1`
     - `AJ Auxerre vs Marseille` (Ligue 1) — `KG Var` @ **`1.44`** | Saf Model: `%67.0` | `MBS 1`
     - **Toplam Oran:** `2.88` | **Sanal Birim:** `100 Puan` | **Potansiyel Sanal Kazanç:** `288,00 Puan`
  3. **`2026-W48:ht_ft_surprise` — İY/MS Sürpriz Kuponu** (`MBS 1 ✓`, `legs=2`, `odds_source="Iddaa-TR"`):
     - `Deportivo vs Barcelona` (La Liga) — `İY/MS 1/1` @ **`16.70`** | Saf Model: `%17.3` | EV: `+%188.9` | `MBS 1`
     - `Crystal Palace vs Hull City` (Premier League) — `İY/MS 2/2` @ **`5.90`** | Saf Model: `%30.5` | EV: `+%79.8` | `MBS 1`
     - **Toplam Oran:** `98.53` | **Sanal Birim:** `100 Puan` | **Potansiyel Sanal Kazanç:** `9.853,00 Puan`
- **Sanal Kasa Özeti (`coupon_bankroll`):** Başlangıç `1.000 Puan`, Güncel Kasa `1.000 Puan`, Bekleyen `3` dondurulmuş kupon, Sonuçlanan `0` kupon (`%ROI: Bekleniyor`).

---

## 4. Mobil Kuponlar UI, Kalite Kapıları ve Fiziksel Telefon `arm64` APK Kanıtı

- **Mobil Ekranlar (`mobile/`):**
  - `HomeScreen` üst çubuğuna kompakt **"Kuponlar"** (`open_coupons_button`) düğmesi eklendi.
  - `CouponsScreen` üzerinde Paper-Trading sorumluluk reddi, Sanal Kasa `%ROI` özet kartı, aktif dondurulmuş kuponlar (`MBS ✓`, `"Resmi İddaa"` / `"Avrupa Yedeği"` rozetleri, bacak bazında Oran + Saf Model `%` + `EV` + `MBS`, toplam oran ve sanal kazanç) ve geçmiş sonuçlanmış kuponlar `360×800` dar ekranda **0 piksel taşmayla** doğrulandı.
  - `TrackRecordScreen` içine **"Sanal İddaa Kasası & Kupon Karnesi"** özet kartı eklendi.
- **Statik Analiz ve Birim/Widget Testleri:**
  - `python -m mypy engine app.py` (Python 3.12 & 3.11): **0 hata** (`60 source files`)
  - `python -m ruff check engine app.py`: **0 hata** (`All checks passed!`)
  - `python -m unittest discover -s engine/tests -v`: **128 test, 0 hata** (`OK (skipped=2)`)
  - `flutter analyze`: **0 sorun** (`No issues found!`)
  - `flutter test`: **26/26 test başarılı** (`All tests passed!`)
- **Fiziksel Cihaz Release APK Kurulumu & Canlılık Denetimi:**
  - Derleme komutu: `flutter build apk --release --target-platform android-arm64`
  - Üretilen APK boyutu: **`16.59 MB` (`17.395.656 bayt`)** (`< 22 MB` sınırı sağlandı)
  - Cihaz kurulumu: `VKVCX8EQBE9PAIXG` (`model:2602EPTC0G`) üzerine `adb reverse --remove-all` (0 USB tüneli) ile `adb install -r` → `Success`
  - Çalışma zamanı `logcat` denetimi: `Running PID: 10659`, aktif USB tüneli `0`, `FATAL EXCEPTION / FlutterError / RenderFlex overflowed`: **`0`**

---

## 5. Kapanış Bilgi Grafiği Güncellemesi (`/graphify --update`)

- **Güncel Grafik Özeti:** `2.783` düğüm · `6.087` kenar · `120` topluluk (`93% EXTRACTED`, `7% INFERRED`, `0% AMBIGUOUS`)
- **Artımlı Değişim (`graph_diff`):** `+458` yeni düğüm, `+1.088` yeni kenar (`iddaa_tr.py`, `coupons.py`, `coupon_model.dart`, `coupons_screen.dart`, `GOREV-18-RAPOR.md` dahil), `0` kopuk/eksik kenar (`missing_endpoint_edges: 0`, `dangling_endpoint_edges: 0`).

