# GÖREV-17: Oyuncu Kalitesi & Dakika/Gol Payı Ağırlıklı Sakatlık Motoru + Karneden Ders Alan Otomatik Kalibrasyon (Feedback Loop)

## 1. Amaç ve Kapsam
Kullanıcının iki kritik sorusuna somut, ölçülebilir ve tamamen ücretsiz kaynaklara dayalı mühendislik çözümü getirmek:
1. **Oyuncu Performansı & Katkı Payı Ağırlıklı Sakatlık / Kadro Kalitesi (`engine/scrapers/sources/player_stats.py` + `ratings.py` + `analyst.py`):**
   - Yıldız golcü / as kaleci ile sezon boyu 20 dakika oynamış 3. yedek oyuncunun aynı sabit sakatlık cezasını alması kusurunu gidermek.
   - 4 ligin tamamı için ücretsiz oyuncu istatistiklerini (dakika payı `%`, gol, asist, maç sayısı, varsa reyting/xG) çekip her sakat/cezalı oyuncuya gerçek **`player_importance` ∈ [0.10, 1.00]** ağırlığı atamak.
   - Sağlam ilk 11 çekirdeğinin ortalama oyuncu kalite/form özetini Türkçe analiz metnine ve mobil arayüze yansıtmak.
2. **Karneden Ders Alan Otomatik Kalibrasyon Geri Beslemesi (`engine/calibration.py`):**
   - Canlı değişmez tahmin defteri (`settled_results.jsonl`) ve 11 sezonluk tarihsel Seçim Kümesi üzerinden **Sıcaklık Ölçekleme (Temperature Scaling, `T ∈ [0.80, 1.35]`)** ile modelin aşırı özgüven / aşırı temkinlilik sapmalarını otomatik düzeltmek.
   - **Aşırı-Uyum (Overfit) Kalkanı:** Canlı karnede `< 30` sonuç varken canlıya uydurma yapmaz (tarihsel öncel veya nötr `T=1.0` kullanır); `>= 30` sonuç biriktiğinde yalnızca rolling Log-Loss'u `Δ < -0.002` iyileştiren `T` değerini otomatik aktive eder ve her adımı `bulletin.json["calibration"]` + `track_record.json` içinde şeffaf raporlar.
3. **Mobil Arayüz & Hafif `arm64` APK (`mobile/`):**
   - `InjuriesList` üzerinde eşleşen oyuncuların gerçek süre/gol-asist katkı rozetlerini (örn. `%84 süre • 9G 4A` veya `Yedek (%6 süre)`) göster.
   - `TrackRecordScreen` içine **"Otomatik Kalibrasyon (Karneden Öğrenme)"** durum kartını ekle.

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `engine/predictors/ratings.py`, `engine/predictors/poisson.py`, `engine/predictors/analyst.py`, `engine/evaluator.py`, `mobile/lib/widgets/injuries_list.dart` ve `mobile/lib/screens/track_record_screen.dart` ilişkilerini sorgula.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Ücretsiz 4-Lig Oyuncu Performans Adaptörü & Katkı Ağırlıklı Sakatlık Motoru (Player Data Subagent)
- **Hedef Dosyalar:** `engine/scrapers/sources/player_stats.py` (yeni), `engine/models/schemas.py`, `engine/scrapers/fusion.py`, `engine/scrapers/pipeline.py`, `engine/predictors/ratings.py`, `engine/predictors/analyst.py`, `engine/bulletin.py`, `engine/tests/test_player_stats_and_calibration.py` (yeni)
- **Yapılacaklar:**
  1. **`engine/scrapers/sources/player_stats.py`:**
     - Tamamen ücretsiz, bot-atlatmasız (`FutbolSkorAnaliz/1.0` tekil UA) 4-lig oyuncu istatistik toplayıcısı:
       - **Premier League:** Resmi ücretsiz **FPL Bootstrap API** (`fantasy.premierleague.com/api/bootstrap-static/` — dakika, gol, asist, xG, xA).
       - **La Liga, Ligue 1, Süper Lig:** **Understat** (`getLeagueData` oyuncu listesi — La Liga / Ligue 1 / EPL) + **ESPN / FotMob** takım oyuncu liderleri & sezon istatistikleri (Süper Lig dahil tüm 4 lig için en az 1 canlı HTTP 200 kaynak).
     - Her oyuncu için `PlayerSeasonStats(player_name, team_name, minutes, appearances, goals, assists, xg, rating, minute_share, goal_contribution_share, importance_score)`.
     - **`compute_player_importance(stats)` formülü:**
       - `minute_share < 0.15` (yedek oyuncu) → `[0.10, 0.25]` (ceza %75–%90 azaltılır!).
       - Düzenli ilk 11 (`minute_share >= 0.65`) veya takım gollerinin `>= %20`'sine katkı → `[0.80, 1.00]` (yüksek etki).
       - Takım başına sağlam ilk 11 çekirdeği için `squad_quality_score` (0–100) özeti.
  2. **Sakatlık Modeli Entegrasyonu (`schemas.py`, `ratings.py`, `analyst.py`, `bulletin.py`):**
     - `Injury` modeline opsiyonel non-DB / bülten alanları ekle: `minutes_share: float | None`, `goals: int | None`, `assists: int | None`, `importance_score: float | None`, `player_role_label: str | None` (`"Yıldız / As"`, `"İlk 11"`, `"Rotasyon"`, `"Yedek"`).
     - `ratings.py::calculate_injury_degradation` içine oyuncu eşleşmişse `importance_score` çarpanını uygula (eşleşmemişse mevcut `ImpactLevel` güvenli yedeğini koru).
     - `analyst.py`: Sakatlık cümlesinde oyuncu istatistiği varsa somutlaştır (*"Takım gollerinin %34'üne katkı veren X'in yokluğu..."* vs *"Süre payı %8 olan yedek Y'nin eksikliği ilk 11'i sınırlı etkiliyor"*).
  3. **Birim Testleri:** Yıldız forvet (`minute_share=0.88, goal_share=0.38`) vs 3. yedek forvet (`minute_share=0.05, goal_share=0.0`) sakatlıklarının hücum katsayısında en az **3× farklı etki** ürettiğini kanıtla.

#### 🤖 Alt Ajan 2: Karneden Ders Alan Otomatik Kalibrasyon (Temperature Scaling) & Backtest v5 (Quant Subagent)
- **Hedef Dosyalar:** `engine/calibration.py` (yeni), `engine/predictors/poisson.py`, `engine/predictors/service.py`, `engine/evaluator.py`, `engine/cli.py`, `reports/backtest_v5_calibration.md` (yeni), `engine/tests/test_player_stats_and_calibration.py`
- **Yapılacaklar:**
  1. **`engine/calibration.py`:**
     - `apply_temperature_scaling(p_home, p_draw, p_away, temperature)` (log-olasılıkları `1/T` ile ölçekleyip toplamı `1.0000` normalize eder; ardından 9'lu İY/MS marjinalleri tutarlı biçimde yeniden ölçeklenir!).
     - `fit_temperature_from_records(records, min_samples=30, improvement_threshold=0.002)`:
       - Sıkı zaman-sıralı (kronolojik ilk %60 → son %40 veya rolling) doğrulamayla `T ∈ [0.80, 1.35]` arar.
       - Yalnızca doğrulama Log-Loss'unu `T = 1.0`'a göre en az `0.002` düşürüyorsa `active=True` döner; aksi halde güvenli olarak `T = 1.0, active=False` kilitler (sıfır aşırı-uyum garantisi!).
     - `resolve_calibration_state(settled_records, historical_prior_temp=1.0)`: Canlı karnede `>= 30` sonuç varsa canlı karneden öğrenir (`source="live_ledger_feedback"`), `< 30` ise tarihsel önceli veya nötr `1.0`'ı (`source="historical_prior"` / `"neutral"`) şeffafça döndürür.
  2. **Backtest v5 (`reports/backtest_v5_calibration.md`):**
     - Mevcut 11 sezonluk Seçim (`1617..2425`) ve Hold-Out (`2526+2627`, 1.809 maç + Süper Lig 414 maç) üzerinde `Temperature Scaling` (`T_hist`) etkisini (Log-Loss, RPS, ECE + %95 Bootstrap CI) ölç ve dürüstçe raporla (`T_hist` Hold-Out'ta iyileşme göstermezse üretim önceli `1.0` kalsın!).
     - Ayrıca sentetik/örneklem duyarlılık tablosuyla Yıldız vs Yedek oyuncu ağırlıklı sakatlık etkisinin uç tahminleri nasıl dengelediğini belgele.
  3. **`bulletin.json` & `track_record.json` Bağlantısı:**
     - `calibration` nesnesini (`temperature`, `active`, `source`, `settled_matches_used`, `min_samples_required`, `log_loss_before`, `log_loss_after`) hem `bulletin.json` hem `track_record.json` içine ekle.

#### 🤖 Alt Ajan 3: Mobil Oyuncu Katkı Rozetleri, Kalibrasyon Kartı, QA & Hafif `arm64` APK (Mobile/QA Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/injury_model.dart`, `mobile/lib/models/track_record_model.dart`, `mobile/lib/widgets/injuries_list.dart`, `mobile/lib/screens/track_record_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. `InjuryModel` & `InjuriesList`: Varsa oyuncu rol rozeti (`Yıldız / As`, `İlk 11`, `Yedek`) ve süre/gol-asist özeti (örn. `%84 süre • 9G 4A`) göster (360×800 sıfır taşma).
  2. `TrackRecordScreen`: **"🧠 Otomatik Kalibrasyon (Karneden Öğrenme)"** kartı — aktif sıcaklık `T`, kaynak (`Canlı Karne` / `Beklemede: X/30 maç`), Log-Loss etkisi.
  3. Tam kalite kapısı: `python -m mypy engine app.py` (0 hata), `python -m ruff check engine app.py` (0 hata), `python -m unittest discover -s engine/tests -v` (0 hata), `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
  4. `main` dalına push et, `ci.yml` ve `update_bulletin.yml` yeşil doğrula; canlı `bulletin.json` ve `track_record.json` üzerinde oyuncu istatistik eşleşmelerini + `calibration` alanını + 9'lu İY/MS toplam `1.0000` kontrolünü kanıtla.
  5. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı telefona (`adb install -r`) yükle ve USB tüneli olmadan 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm doğrulama kanıtlarını `tasks/GOREV-17-RAPOR.md` dosyasına kaydet.
