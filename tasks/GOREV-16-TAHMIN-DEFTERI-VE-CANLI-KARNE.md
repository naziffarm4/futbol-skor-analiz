# GÖREV-16: Değişmez Tahmin Defteri (Immutable Prediction Ledger), Otomatik Sonuç Değerlendirme ve Mobil Canlı Performans Karnesi

## 1. Amaç ve Kapsam
Gerçek prospektif (ileri-yönlü, sıfır geriye dönük oynama) kanıt döngüsünü kurmak:
1. **Değişmez Tahmin Defteri (`engine/ledger.py` + `engine/db/schema.sql`):**
   - Maç başlamadan önce üretilen her saf model tahminini `model_version`, `frozen_at`, `params_snapshot` (`reg_lambda`, `carry_weight`, `time_decay_xi`, `rho`), tüm olasılıklar (`1X2`, `Üst/Alt 2.5`, `KG`, `9'lu İY/MS`), en olası skor ve varsa `market_comparison` ile birlikte değişmez deftere kaydetmek (maç başladıktan sonra o tahmin ASLA değiştirilemez veya üzerine yazılamaz).
   - `engine/db/schema.sql` içine `predictions_history` (değişmez, `match_id UNIQUE` kısıtı olmadan, `model_version` + `frozen_at` + `ht_ft_prediction` + `all_ht_ft_json` + `p_home/draw/away` + `market_comparison` kolonlu + RLS salt-okunur politikali) tablosunu eklemek.
2. **Otomatik Prospektif Sonuç Değerlendirme (`engine/evaluator.py`):**
   - Günlük bülten üretiminde tamamlanan (`FINISHED`) maçları defterdeki maç-öncesi dondurulmuş kayıtlarla eşleştirip (`match_key`: lig + sezon + normalize ev/deplasman + maç günü) otomatik olarak sonuçlandırmak (`settled_results.jsonl`).
   - Gerçekleşen **1X2 RPS, Brier, Log-Loss, Top-1 İsabet**, **Üst/Alt 2.5 İsabet/Brier**, **KG Var/Yok**, **9'lu İY/MS Top-1 & Top-3 İsabet/Log-Loss** ve aynı maçlarda **Saf Model vs Piyasa Kıyasını** hem 4 lig toplamı hem lig bazlı (`super_lig` ayrı) hesaplayıp `track_record.json` ve `bulletin.json["track_record"]` içine yazmak.
3. **GitHub Pages + Actions Kalıcı Defter Akışı (`.github/workflows/update_bulletin.yml`):**
   - Önceki yayından `predictions_ledger.jsonl` ve `settled_results.jsonl` dosyalarını Pages'ten + `actions/cache@v4`'ten tohumlayıp, yeni dondurulmuş tahminleri ve yeni biten maç sonuçlarını birleştirerek `dist/ledger/` + `dist/track_record.json` + `dist/bulletin.json` olarak atomik yayınlamak.
4. **Mobil "Canlı Performans Karnesi" (`mobile/`):**
   - `HomeScreen` üst çubuğuna kompakt **"📊 Karne"** düğmesi ve yeni `TrackRecordScreen` eklemek:
     - Dondurulmuş bekleyen maç sayısı + sonuçlanan maç sayısı,
     - Canlı 1X2 / Üst 2.5 / 9'lu İY-MS Top-1 & Top-3 isabet ve RPS özeti + Saf Model vs Piyasa kıyası,
     - Lig bazlı kırılım + son sonuçlanan maçların **Tahmin vs Gerçek Skor** listesi,
     - İlk gün henüz sonuçlanan maç yoksa *"N maçın tahmini donduruldu; maçlar tamamlandıkça canlı karne otomatik güncellenecek"* şeffaf durum kartı.

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `engine/bulletin.py`, `engine/archive.py`, `engine/cli.py`, `engine/db/schema.sql`, `.github/workflows/update_bulletin.yml` ve `mobile/lib/screens/home_screen.dart` ilişkilerini sorgula.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Değişmez Defter, Prospektif Değerlendirici & DB Şeması (Backend Subagent)
- **Hedef Dosyalar:** `engine/ledger.py` (yeni), `engine/evaluator.py` (yeni), `engine/db/schema.sql`, `engine/bulletin.py`, `engine/cli.py`, `.github/workflows/update_bulletin.yml`, `engine/tests/test_ledger_and_evaluator.py` (yeni)
- **Yapılacaklar:**
  1. `engine/ledger.py`:
     - Deterministik `canonical_match_key(league_id, season, home_name, away_name, kickoff_date)`.
     - `freeze_bulletin_predictions(bulletin, ledger_path)`: Yalnızca henüz başlamamış (`kickoff > now`) veya defterde kaydı olmayan maçları `model_version="dc_mle_v4_pure"`, `frozen_at`, `params_snapshot` ile ekler. **Kritik değişmezlik kuralı:** Bir maçın `kickoff_time <= now` ise mevcut dondurulmuş kayıt ASLA güncellenmez; ayrıca eski sürümler silinmeden (append-only) korunur.
  2. `engine/evaluator.py`:
     - `settle_finished_matches(ledger_records, finished_matches, settled_path)`: Defterdeki bekleyen kayıtları biten maçların gerçek `FT` (ve varsa `HT`) skorlarıyla eşleştirip 1X2 RPS/Brier/Log-Loss, Üst 2.5, KG ve 9'lu İY/MS Top-1/Top-3 sonuçlarını hesaplar.
     - `build_track_record(ledger_records, settled_records)`: Kök özet (`pending_count`, `settled_count`, `overall_metrics`, `by_league`, `recent_settled` son 15 maç, `vs_market_metrics`) üretir.
  3. `engine/cli.py` & `.github/workflows/update_bulletin.yml`:
     - `--export-bulletin` akışına otomatik `freeze + settle + track_record.json` adımını bağla (opsiyonel `--ledger-dir`).
     - `update_bulletin.yml` içinde önceki `dist/ledger/predictions_ledger.jsonl` ve `dist/ledger/settled_results.jsonl` dosyalarını Pages'ten tohumla + `actions/cache@v4` ile yedekle, güncelle ve `dist/track_record.json` + `dist/ledger/` ile yayınla.
  4. `engine/db/schema.sql`: `predictions_history` tablosu + indeksler + RLS `public_read_predictions_history` politikası ekle.
  5. `engine/tests/test_ledger_and_evaluator.py`:
     - Maç başladıktan sonra dondurulmuş tahminin **değiştirilemediği** (immutability) testi,
     - Biten maçların (FT + HT) doğru eşleşip RPS/Brier/Log-Loss/İY-MS Top-1 & Top-3 hesapladığı testi,
     - Henüz 0 sonuçlanan maç varken `track_record` şemasının hatasız döndüğü testi.

#### 🤖 Alt Ajan 2: Mobil Canlı Performans Karnesi UI (Mobile Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/track_record_model.dart` (yeni), `mobile/lib/services/bulletin_api_service.dart`, `mobile/lib/screens/track_record_screen.dart` (yeni), `mobile/lib/screens/home_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. `TrackRecordModel`: `bulletin.json["track_record"]` (veya yoksa temiz boş durum) ayrıştırması.
  2. `HomeScreen` üst çubuğuna kompakt **"Karne"** ikonu/düğmesi ekle (tıklandığında `TrackRecordScreen` açılır).
  3. `TrackRecordScreen`:
     - Üst özet kartı: Dondurulmuş Bekleyen Maç / Değerlendirilen Canlı Maç sayısı, 1X2 İsabet & RPS, 2.5 Üst/Alt İsabet, 9'lu İY/MS Top-1 & Top-3.
     - Varsa Saf Model vs Piyasa Kıyas kartı ve lig bazlı kırılım.
     - Sonuçlanan son maçlar listesi (Tahmin vs Gerçek Skor, yeşil/kırmızı isabet rozeti).
     - `settledCount == 0` iken şık, bilgilendirici boş durum kartı (*"N maçın tahmini maç öncesi donduruldu; sonuçlar geldikçe canlı karne burada otomatik oluşacak"*).
     - 360×800 dar ekranda 0 taşma + `widget_test.dart` testleri (hem boş karne hem dolu karne).

#### 🤖 Alt Ajan 3: QA, Canlı Yayın & Hafif `arm64` Release APK (QA/Release Subagent)
- **Yapılacaklar:**
  1. Tam kalite kapısı: `python -m mypy engine app.py` (0 hata), `python -m ruff check engine app.py` (0 hata), `python -m unittest discover -s engine/tests -v` (0 hata), `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
  2. `main` dalına push et, `ci.yml` ve `update_bulletin.yml` koşumlarını yeşil doğrula.
  3. Canlı `https://naziffarm4.github.io/futbol-skor-analiz/track_record.json` ve `bulletin.json["track_record"]` çıktılarında ilk dondurulmuş maçların (`pending_count > 0`) yayında olduğunu kanıtla.
  4. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı telefona (`adb install -r`) yükle ve USB tüneli olmadan 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm kanıtları `tasks/GOREV-16-RAPOR.md` dosyasına kaydet.
