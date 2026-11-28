# GÖREV-16: Değişmez Tahmin Defteri (Immutable Prediction Ledger), Otomatik Sonuç Değerlendirme ve Mobil Canlı Performans Karnesi — Teknik Doğrulama ve Kapanış Raporu

**Tarih:** 2026-11-28  
**Özellik Commit:** `528d5bd` (`feat(gorev-16): immutable prediction ledger, prospective evaluator & live mobile track record`)  
**GitHub Actions CI (`ci.yml`):** Run **`46157103621`** — `success`  
**Canlı Bülten & Defter Yayını (`update_bulletin.yml`):** Run **`46157105312`** — `success`  
**Canlı Yayın Uç Noktaları:**
- `https://naziffarm4.github.io/futbol-skor-analiz/track_record.json` (`HTTP 200`, `pending_count: 31`, `settled_count: 0`, `model_version: "dc_mle_v4_pure"`)
- `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` (`HTTP 200`, `bulletin["track_record"] == track_record.json`)
- `https://naziffarm4.github.io/futbol-skor-analiz/ledger/predictions_ledger.jsonl` (`HTTP 200`, `31` dondurulmuş maç kaydı)

**Hafif `arm64` Release APK:** `mobile/build/app/outputs/flutter-apk/app-release.apk` (**17.264.104 bayt / 16,46 MiB**, SHA-256: `A37578874024BD070FFD14B68AA3478BF1148780BC5599E13B6FCB70019728F7`)  
**Fiziksel Cihaz Kurulum & Canlılık:** `VKVCX8EQBE9PAIXG` (`2602EPTC0G`, USB tünel `0`, `adb install -r -> Success`, `LIVE_PID=13128`, `ERROR_LINES=0`)

---

## 1. Mimari ve Prospektif Kanıt Döngüsü Özeti

1. **Maç Öncesi Değişmez Tahmin Defteri (`engine/ledger.py` + `engine/db/schema.sql`):**
   - `TeamAliasResolver` tabanlı deterministik `canonical_match_key(league_id, season, home_name, away_name, kickoff_date)` ile kulüp adı varyantları (`"Fenerbahçe"`, `"Fenerbahce SK"`) tek kanonik anahtarda birleştirildi.
   - `freeze_bulletin_predictions(bulletin, ledger_path)` her bülten üretiminde yalnızca henüz başlamamış (`kickoff_utc > now_utc`) maçların saf model tahminlerini `model_version="dc_mle_v4_pure"`, `frozen_at`, `params_snapshot` (`reg_lambda=18.0`, `carry_weight=1.0`, `time_decay_xi=0.0035`, `default_rho=-0.08`), tüm olasılıklar (`1X2`, `Üst/Alt 2.5`, `KG`, `9'lu İY/MS`, `top_scores_json`) ve varsa `market_comparison` ile birlikte `predictions_ledger.jsonl` dosyasına **yalnızca ekleme (append-only)** modunda yazar.
   - **Kritik Değişmezlik Kuralı:** `kickoff_utc <= now_utc` olan maçlar için yeni kayıt eklenmez ve mevcut dondurulmuş kayıtlar hiçbir koşulda güncellenemez veya üzerine yazılamaz. Canlı yayında bültendeki 32 maçtan başlama saati geçmiş olan 1 maç (`Real Betis - Rayo Vallecano`, `13:00 UTC <= 14:55 UTC`) otomatik dışlanarak yalnızca gelecekteki **31 maç** dondurulmuştur.
   - `engine/db/schema.sql` içine `UNIQUE(match_id)` kısıtı olmadan (`UNIQUE (match_key, model_version)` ile çoklu model sürümüne açık), `updated_at` tetikleyicisiz değişmez `predictions_history` tablosu, performans indeksleri ve salt-okunur `public_read_predictions_history` RLS politikası eklendi.

2. **Otomatik Prospektif Sonuç Değerlendirme (`engine/evaluator.py`):**
   - `engine/models/schemas.py` (`Match._non_db_fields = ("ht_home_score", "ht_away_score")`) ve `engine/scrapers/fusion.py` (`cross_validate_match_scores`) güncellenerek `Football-Data` ve `API-Football` kaynaklarından gelen tamamlanmış (`FINISHED`) maçların ilk yarı (HT) skorları Supabase şemasını bozmadan değerlendiriciye taşındı.
   - `settle_finished_matches` defterdeki bekleyen kayıtları tamamlanan maçlarla (`frozen_at < kickoff_utc` prospektif güvenlik kilidiyle) eşleştirip `settled_results.jsonl` dosyasına yazar; **1X2 RPS, Brier, Log-Loss, Top-1 İsabet**, **Üst 2.5 İsabet/Brier**, **KG Var/Yok**, **Tam Skor**, **9'lu İY/MS Top-1 & Top-3 İsabet / Log-Loss** ve aynı maçlarda **Saf Model vs Piyasa (`rps_delta`)** metriklerini hesaplar.
   - `build_track_record` hem 4 lig toplamı (`overall_metrics`, `vs_market_metrics`) hem lig bazlı (`by_league`: `super_lig`, `premier_league`, `la_liga`, `ligue_1`) hem de son 15 sonuçlanan maç (`recent_settled`) özetini `track_record.json` ve `bulletin.json["track_record"]` olarak üretir.

3. **Çift Katmanlı Kalıcı GitHub Pages + Actions Defter Akışı (`.github/workflows/update_bulletin.yml`):**
   - Her çalışmada önceki `predictions_ledger.jsonl` ve `settled_results.jsonl` dosyaları hem canlı GitHub Pages üzerinden tohumlanır hem `actions/cache@v4` altındaki `engine/data/ledger_backup` yedeğiyle `merge_jsonl_records` (en erken `frozen_at`/`settled_at` kaydını koruyan atomik birleştirici) üzerinden birleştirilir.
   - `python -m engine.cli --export-bulletin dist/bulletin.json --ledger-dir dist/ledger` adımı güncel defteri, `dist/track_record.json` ve `dist/bulletin.json` çıktısını üretip doğrulama kapısından geçirerek yayınlar.

4. **Mobil "Canlı Performans Karnesi" (`mobile/`):**
   - `TrackRecordModel` (`mobile/lib/models/track_record_model.dart`) ve `BulletinData.trackRecord` (`mobile/lib/services/bulletin_api_service.dart`) ile sıfır ek ağ isteğiyle karne ayrıştırması eklendi.
   - `HomeScreen` üst çubuğuna `360×800` dar ekranda taşmayan kompakt **`Karne`** düğmesi (`open_track_record_button`) ve yeni `TrackRecordScreen` (`mobile/lib/screens/track_record_screen.dart`) eklendi: dondurulmuş/sonuçlanan sayaçlar, `settledCount == 0` iken şeffaf bilgilendirme kartı ve lig bekleyen dağılımı, sonuçlar geldikçe 2 sütunlu 1X2/Üst 2.5/9'lu İY-MS Top-1 & Top-3 + RPS ızgarası, Saf Model vs Piyasa kıyas kartı, 4 lig kırılımı ve yeşil/kırmızı isabet rozetli son sonuçlanan maçlar listesi.

---

## 2. Ön Aşama (`graphify`) ve Alt Ajan Görev Dağılımı

- **Ön Aşama (`graphify`):** `graphify-out/graph.json` (`2.022` düğüm, `4.236` kenar, `101` topluluk) üzerinde BFS sorguları çalıştırılarak `engine/bulletin.py`, `engine/archive.py`, `engine/cli.py`, `engine/db/schema.sql`, `.github/workflows/update_bulletin.yml`, `engine/backtest/metrics.py`, `engine/scrapers/fusion.py` ve `mobile/lib/screens/home_screen.dart` ilişkileri haritalandı.
- **Alt Ajan 1 (Backend — Defter, Değerlendirici, SQL & İş Akışı):** `engine/ledger.py`, `engine/evaluator.py`, `engine/db/schema.sql`, `engine/models/schemas.py`, `engine/models/__init__.py`, `engine/scrapers/fusion.py`, `engine/scrapers/pipeline.py`, `engine/bulletin.py`, `engine/cli.py`, `.github/workflows/update_bulletin.yml`, `engine/tests/test_ledger_and_evaluator.py`, `engine/tests/test_foundation.py`, `engine/tests/test_runner.py`, `engine/tests/test_security_api.py`.
- **Alt Ajan 2 (Mobil — Canlı Performans Karnesi UI & Testler):** `mobile/lib/models/track_record_model.dart`, `mobile/lib/services/bulletin_api_service.dart`, `mobile/lib/screens/track_record_screen.dart`, `mobile/lib/screens/home_screen.dart`, `mobile/test/widget_test.dart`.
- **Alt Ajan 3 (QA, Canlı Yayın & Fiziksel Cihaz `arm64` APK):** Tam kalite kapısı, GitHub `main` yayını, canlı CDN doğrulaması ve `VKVCX8EQBE9PAIXG` fiziksel cihaz tünelsiz canlılık testi.

---

## 3. Karşılaşılan Hatalar / Engeller ve Uygulanan Çözümler

1. **`mypy` Union Tip Daraltması ve Mevcut Bülten Anahtar Testi (Alt Ajan 1):**
   - *Hata:* İlk `mypy` koşumunda `engine/cli.py` içinde `bulletin.get("track_record")` dönüşünün sözlük daraltması olmadan okunması tip uyarısı üretti; ayrıca `test_runner.py` içindeki sabit bülten kök anahtar kümesi yeni `"track_record"` alanını beklemiyordu.
   - *Çözüm:* `isinstance(tr, Mapping)` tip daraltması eklendi ve `test_runner.py` şema anahtar kümesi `"track_record"` alanını içerecek şekilde güncellendi (`mypy`: 0 hata, `unittest`: 98/98 başarılı).
2. **`360×800` Dar Ekranda Test Fontu (`Ahem`) Taşması (Alt Ajan 2):**
   - *Hata:* İlk `flutter test` koşumunda `Test 20` (`360×800` dar ekran, dolu karne) içinde `_buildVsMarketCard` başlık `Row` bileşeninde `RenderFlex overflowed by 20 pixels on the right` hatası oluştu.
   - *Çözüm:* Başlık metni `Expanded` (`TextOverflow.ellipsis`) içine alındı ve lig satırı metrik rozetleri `Wrap` bileşenine taşındı; `360×800` çözünürlükte hem boş hem dolu karnede **0 piksel taşma** sağlandı.

---

## 4. Canlı Defter Özeti (`2026-11-28T14:55:45Z` İlk Üretim Anlık Görüntüsü)

| Lig | Dondurulmuş Bekleyen Maç (`pending_count`) | Sonuçlanan Maç (`settled_count`) | Durum |
|---|---:|---:|---|
| **Süper Lig (`super_lig`)** | `6` | `0` | Maç öncesi donduruldu (`dc_mle_v4_pure`) |
| **Premier League (`premier_league`)** | `9` | `0` | Maç öncesi donduruldu (`dc_mle_v4_pure`) |
| **La Liga (`la_liga`)** | `8` | `0` | 1 başlamış maç dışlandı, 8 gelecek maç donduruldu |
| **Ligue 1 (`ligue_1`)** | `8` | `0` | Maç öncesi donduruldu (`dc_mle_v4_pure`) |
| **4 Lig Toplamı** | **`31`** | **`0`** | `predictions_ledger.jsonl` (`31` satır) yayında |

Örnek canlı dondurulmuş kayıtlar (`predictions_ledger.jsonl`):
- `super_lig|2026-2027|gaziantep|amedspor|2026-11-28` (`kickoff_utc: 2026-11-28T16:00:00+00:00`, `frozen_at: 2026-11-28T14:55:45.628004+00:00`, `predicted_score: "0-1"`, `p_home: 0.3042`, `p_draw: 0.1892`, `p_away: 0.5066`, `p_over25: 0.5806`)
- `super_lig|2026-2027|fenerbahce|erzurumspor|2026-11-29`
- `super_lig|2026-2027|goztepe|trabzonspor|2026-11-30`
- `super_lig|2026-2027|besiktas|galatasaray|2026-11-30`

---

## 5. Tam Kalite Kapısı, Canlı Yayın ve Fiziksel Cihaz Kanıt Tablosu

| Kontrol Katmanı | Komut / Hedef | Sonuç | Kanıt |
|---|---|---|---|
| Python Linter | `python -m ruff check engine app.py` | **GEÇTİ (0 hata)** | `All checks passed!` |
| Python Statik Tip Analizi | `python -m mypy engine app.py` | **GEÇTİ (0 hata)** | `Success: no issues found in 52 source files` |
| Python Birim Testleri | `python -m unittest discover -s engine/tests -v` | **GEÇTİ (0 hata)** | `Ran 98 tests in 18.079s — OK (skipped=2)` (Görev-16 8 yeni defter/değerlendirici testi dahil) |
| Flutter Statik Analiz | `flutter analyze` | **GEÇTİ (0 sorun)** | `No issues found! (ran in 11.4s)` |
| Flutter Widget Testleri | `flutter test` | **GEÇTİ (20/20)** | `00:12 +20: All tests passed!` (`360×800` boş + dolu karne 0 taşma) |
| GitHub Actions CI (`ci.yml`) | Run ID **`46157103621`** (`main`) | **`success`** | `https://github.com/naziffarm4/futbol-skor-analiz/actions/runs/46157103621` |
| Canlı Bülten & Defter (`update_bulletin.yml`) | Run ID **`46157105312`** (`main`) | **`success`** | `https://github.com/naziffarm4/futbol-skor-analiz/actions/runs/46157105312` |
| Canlı `track_record.json` & `bulletin.json` | `naziffarm4.github.io/futbol-skor-analiz/track_record.json` | **DOĞRULANDI** | `HTTP 200`, `model_version: "dc_mle_v4_pure"`, `pending_count: 31` (`6+9+8+8`), `bulletin["track_record"] == track_record.json`, `ledger/predictions_ledger.jsonl` `HTTP 200` (`31` satır) |
| Hafif `arm64` Release APK | `flutter build apk --release --target-platform android-arm64` | **DOĞRULANDI** | **`17.264.104` B (`16,46 MiB` < `22 MB`)**, SHA-256: `A37578874024BD070FFD14B68AA3478BF1148780BC5599E13B6FCB70019728F7` |
| Fiziksel Telefon (`adb`) | `VKVCX8EQBE9PAIXG` (`2602EPTC0G`, USB tünel `0`) | **DOĞRULANDI** | `adb install -r -> Success`, soğuk başlatma `PID=13128`, 4.5G CDN üzerinden `"Canlı Performans Karnesi"` (`31` bekleyen maç) 0 taşma ile açıldı, **`FATAL/ERROR = 0`** |
| Bilgi Grafiği (`/graphify --update`) | `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`, `graph.html`) | **GÜNCELLENDİ** | `2.022 -> 2.218` düğüm (`+214` yeni, `-18` yenilenen), `4.236 -> 4.706` kenar (`+536` yeni, `-66` yenilenen), `104` topluluk (`missing/dangling = 0`, `self_loop = 4`) |
