# GÖREV-20: Sıfır-Çelişki Tahmin Tutarlılığı (1X2 ↔ Skor ↔ İY/MS) ve %100 Dürüst Karne Rozetleri

## 1. Kullanıcı Geri Bildirimi & Canlı Denetim Bulguları (3 Kök Hata)
Canlı `bulletin.json` (24 aktif maç) ve `track_record.json` (7 sonuçlanan maç) üzerinde yapılan derinlemesine denetimde, kullanıcının ekran görüntüsüyle kanıtladığı **3 gerçek mantık/UX çelişkisi** tespit edildi:

1. **ÇELİŞKİ 1 — Aktif Maçların %58'inde (`14 / 24`) `1X2` ile `Skor` Çelişiyor:**
   - Örn. `Arsenal–Man City` (`1X2: MS 1 %44`, ama `Skor: 1-1`), `Nice–Troyes` (`MS 1 %48`, ama `Skor: 1-1`), `Deportivo–Barcelona` (`MS 2 %46`, ama `Skor: 1-1`).
   - Sebep: 2D Poisson matrisinde tekil `1-1` hücresi ~%12 ile tek başına en yüksek hücre olurken, toplam galibiyet olasılığı (`1-0 + 2-0 + 2-1 + ...`) %45–%50'ye ulaşıyor.
2. **ÇELİŞKİ 2 — `3 / 24` Maçta `1X2` ile `İY/MS` Doğrudan Çelişiyor:**
   - Örn. `Toulouse vs Stade Rennais`: **`Ana Tahmin: MS 1 (%43)`** ama **`İY/MS: 2/2`**! `Valencia vs Osasuna`: `MS 1 (%38)` ama `İY/MS: X/X`!
3. **ÇELİŞKİ 3 — Karne'de Tutmayan İY/MS Tahminine Parlak Yeşil `✓` Basılması (Ekran Görüntüsü Kanıtı):**
   - `Manchester United vs Brentford` maçında model **`İY/MS: 1/1`** demiş, gerçekte **`0-4 (İY/MS: 2/2)`** olmuş — ama ekranda **`✓ İY/MS Top-3` (PARLAK YEŞİL)** rozeti gösteriliyor!
   - Sebep: `2/2`, 9'lu olasılık listesinde 2. sırada olduğu için `hit_ht_ft_top3 == true` olmuş ve `track_record_screen.dart:1400` buna parlak yeşil `✓` basmış! Kullanıcı `1/1` deyip `2/2` gelen maça yeşil `✓` görünce haklı olarak uygulamanın hatalı/aldatıcı olduğunu görüyor.

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `engine/predictors/poisson.py`, `engine/predictors/analyst.py`, `engine/evaluator.py`, `mobile/lib/models/track_record_model.dart` ve `mobile/lib/screens/track_record_screen.dart` ilişkilerini incele.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Sıfır-Çelişki Tahmin Tutarlılığı & Evaluator Zenginleştirmesi (Backend Subagent)
- **Hedef Dosyalar:** `engine/predictors/poisson.py`, `engine/predictors/analyst.py`, `engine/evaluator.py`, `engine/tests/test_predictors.py`, `engine/tests/test_ledger_and_evaluator.py`
- **Yapılacaklar:**
  1. **1X2 ↔ Skor ↔ İY/MS Tutarlılığı (`engine/predictors/poisson.py`):**
     - `predicted_1x2 = argmax(p_home, p_draw, p_away)` (gerçek toplam 1X2 olasılığı — ham olasılık dağılımına DOKUNMA!).
     - **`predicted_home_score, predicted_away_score`:** `score_matrix` içinden **`_outcome_sign(x, y) == predicted_1x2` koşulunu sağlayan en yüksek olasılıklı skor** seçilsin! (Örn. `MS 1` ise `x > y` içinden en olası skor `1-0` / `2-1` / `2-0`; `MS 2` ise `y > x` içinden `0-1` / `1-2`; `MS X` ise `x == y` içinden `1-1` / `0-0`). Ham matrisin en olası ilk 3 skoru (`top_scores_json`) olasılık sırasıyla şeffafça korunur.
     - **`ht_ft_prediction`:** 9'lu `all_ht_ft_json` içinden **sonu `/${predicted_1x2}` ile biten 3 aday içindeki en yüksek olasılıklı İY/MS** seçilsin! (Böylece `MS 1` deyip `İY/MS 2/2` deme çelişkisi **%100 imkânsız** olur; 9'lu `all_ht_ft_json` olasılıkları ve toplamı `1.0000` kesinlikle bozulmaz!).
     - **`predicted_ht_home_score, predicted_ht_away_score`:** Seçilen `ht_ft_prediction`'ın ilk yarı yönü (`1`/`X`/`2`) ve `FT_home >= HT_home`, `FT_away >= HT_away` kurallarıyla %100 tutarlı en olası ilk yarı skoru seçilsin!
  2. **`engine/evaluator.py`:**
     - `recent_settled` kayıtlarına `p_btts_yes` (KG Var olasılığı) ve `top_ht_ft_codes` (Top-3 İY/MS kodları, örn. `["1/1", "2/2", "X/1"]`) alanlarını ekle.
  3. **Sıfır-Çelişki Birim Testleri (`engine/tests/test_predictors.py`):**
     - 100 farklı $(\lambda, \mu)$ kombinasyonunda (dengeli, favorili, gollü, kısır, farklı `first_half_share` ile):
       - `_outcome_sign(predicted_home_score, predicted_away_score) == predicted_1x2` (**%100!**)
       - `ht_ft_prediction.split("/")[1] == predicted_1x2` (**%100!**)
       - `predicted_home_score >= predicted_ht_home_score` ve `predicted_away_score >= predicted_ht_away_score` (**%100!**)
       - `_outcome_sign(predicted_ht_home_score, predicted_ht_away_score) == ht_ft_prediction.split("/")[0]` (**%100!**)

#### 🤖 Alt Ajan 2: %100 Dürüst Karne Rozetleri & Mobil UI (Mobile Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/track_record_model.dart`, `mobile/lib/screens/track_record_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. `SettledMatchItem`: `pBttsYes` (`double?`) ve `topHtFtCodes` (`List<String>`) alanlarını ayrıştır (geriye dönük uyumlu).
  2. **KESİN DÜRÜSTLÜK KURALI (`_SettledMatchTile`):**
     - **İY/MS Ana Rozeti:**
       - Yalnızca `item.hitHtFtTop1 == true` ise **YEŞİL `✓ İY/MS`**!
       - `item.hitHtFtTop1 == false` ise **HER ZAMAN KIRMIZI `✗ İY/MS`**! (Tutmayan 1. tahmine ASLA parlak yeşil `✓` basma!)
       - Eğer `item.hitHtFtTop1 == false && item.hitHtFtTop3 == true` ise kırmızı `✗ İY/MS` rozetinin yanına **ayrı, nötr mavi/gri** bir bilgi rozeti ekle: **`İlk 3 adaydaydı`** (asla yeşil `✓` değil!).
     - **KG Rozeti:** `item.hitBtts != null` ise açık tahminle göster: `pBttsYes != null` ise `✓/✗ KG Var` veya `✓/✗ KG Yok`, değilse `✓/✗ KG`.
     - **Üst Karne `9'lu İY/MS Top-3` Kartı:** Alt açıklamasını netleştir: `'${m.hitHtFtTop3Count}/${m.htMatchesCount} ilk 3 aday içinde'`.
  3. **Regresyon Widget Testi (`mobile/test/widget_test.dart`):**
     - `predictedHtFt='1/1'`, `actualHtFt='2/2'`, `hitHtFtTop1=false`, `hitHtFtTop3=true` durumunda ekranda **KIRMIZI `✗ İY/MS`** ve ayrı nötr **`İlk 3 adaydaydı`** rozetinin göründüğünü, **`✓ İY/MS Top-3` YEŞİL rozetinin OLMADIĞINI** kilitle!

#### 🤖 Alt Ajan 3: Kalite Kapısı, Canlı Yayın & Hafif `arm64` APK (QA/Release Subagent)
- **Yapılacaklar:**
  1. `python -m mypy engine app.py` (0 hata), `python -m ruff check engine app.py` (0 hata), `python -m unittest discover -s engine/tests -v` (0 hata).
  2. `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
  3. `main` dalına push et, `ci.yml` ve `update_bulletin.yml` çalıştırıp yeşil doğrula.
  4. Canlı `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` üzerinde **TÜM aktif maçlarda `score_vs_1x2 == 0` ve `htft_vs_1x2 == 0`** olduğunu (sıfır çelişki!) ve 9'lu İY/MS toplam `1.0000` kontrolünü kanıtla.
  5. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı telefona (`adb install -r`) yükle ve 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm kanıtları `tasks/GOREV-20-RAPOR.md` dosyasına kaydet.
