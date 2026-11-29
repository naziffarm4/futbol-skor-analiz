# GÖREV-22 — P0 Temel Sağlamlaştırma: Değişmez Git Defteri & Hash Zinciri, Gölge A/B Kaydı, Deneysel Pazar Koruması ve Güvenlik Sertleştirme

**Öncelik:** P0 (Acil — Model iyileştirmelerinden önce ölçülebilirlik, defter bütünlüğü ve dürüst değer/kupon sınırları)  
**Dayanak:** 29 Kasım 2026 tarihli bağımsız repo inceleme raporu (§3.1, §3.5, §3.6, §5.2, §6 P0.1–P0.5)  
**Kapsam:** Backend (`engine/`, `app.py`) · DevOps/CI (`.github/workflows/`, `Dockerfile`, `.env.example`, `README.md`) · Mobile (`mobile/lib/`)

---

## 0. Ön Aşama Zorunluluğu (`graphify`)
Göreve başlamadan önce `/graphify` ile mevcut bilgi grafiğini (`graphify-out/graph.json`) sorgula ve şu düğümlerin bağımlılık haritasını çıkar:
- `engine/ledger.py`, `engine/track_record.py`, `engine/coupons.py`, `engine/calibration.py`, `engine/cli.py`
- `engine/predictors/service.py`, `engine/models/schemas.py`, `app.py`
- `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/score_probability_bar.dart`, `mobile/lib/widgets/match_card.dart`

Görev tamamlandığında mutlaka `/graphify --update` çalıştır ve sağlık kapısını (`missing_endpoint_edges == 0`, `dangling_endpoint_edges == 0`) doğrula.

---

## 1. Uzman Alt Ajanlara (Subagents) İş Bölümü

İşi tek monolitik döngüde yürütme; 3 uzman alt ajana bölerek paralel koordine et:
1. **Alt Ajan 1 — Backend, Defter & Analitik Motoru:** P0.1 (hash zinciri), P0.2 (gölge A/B), P0.3 (backend kupon/pazar koruması + karne sabit-taban kıyası), P0.4 (`model_version` filtresi + `app.py` sertleştirme) ve tüm Python birim testleri.
2. **Alt Ajan 2 — DevOps, CI & Güvenlik Sertleştirme:** P0.1 (`update_bulletin.yml` git `ledger` dalı + fail-closed), P0.4 (`Dockerfile`, `.env.example`, `README.md`, `dependabot.yml`, Actions SHA pin), P0.5 (`ci.yml` içine `pip-audit` ve `bandit`).
3. **Alt Ajan 3 — Mobile UI & QA/Entegrasyon:** P0.3 (`Deneysel` rozeti + yalnızca 1X2 tabanlı `Değer` rozeti + widget testi), tüm kalite kapıları (`ruff`, `mypy`, `unittest`, `pip-audit`, `bandit`, `flutter analyze`, `flutter test`), `/graphify --update` ve `tasks/GOREV-22-RAPOR.md`.

---

## 2. Teknik Gereksinimler

### P0.1 — Değişmez Defter (Ledger) Kalıcılığı, SHA-256 Hash Zinciri ve Fail-Closed Koruma

1. **SHA-256 Hash Zinciri (`engine/ledger.py`):**
   - `predictions_ledger.jsonl`, `settled_results.jsonl`, `coupons_ledger.jsonl`, `settled_coupons.jsonl` dosyalarına yeni eklenen her kayda deterministik iki alan ekle:
     - `prev_hash`: Bir önceki kaydın `record_hash` değeri (ilk kayıt veya bir önceki eski kayıtta `record_hash` yoksa `"GENESIS"`).
     - `record_hash`: Kaydın `record_hash` hariç kanonik JSON (`json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False)`) SHA-256 hex özeti.
   - **Geriye dönük uyumluluk:** Önceden yazılmış ve `record_hash` alanı taşımayan eski kayıtları değiştirme/bozma; yalnızca yeni eklenen kayıtlar zincire eklensin.
   - `verify_ledger_hash_chain(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]` yardımcı fonksiyonunu ekle (`valid`, `checked_count`, `legacy_unhashed_count`, `broken_indices`).
2. **Git `ledger` Dalı & Fail-Closed İş Akışı (`.github/workflows/update_bulletin.yml`):**
   - İş akışına `permissions` altında `contents: write` ekle (yalnızca izole `ledger` dalına yazmak için; `main` dalına asla commit atma).
   - Mevcut `curl ... || rm -f` ile sessizce defter silme (fail-open) davranışını kaldır:
     - İlk olarak `git fetch origin ledger` ile mevcut `ledger` dalındaki `.jsonl` dosyalarını `dist/ledger/` altına geri yükle.
     - `ledger` dalı henüz yoksa (ilk bootstrap koşusu), Pages + Actions cache yedeklerinden birleştirerek `dist/ledger/` oluştur.
     - `ledger` dalı mevcutken geri yükleme başarısız olursa veya yeni üretilen defterdeki kayıt sayısı mevcut defterdeki kayıt sayısından azalırsa (veri kaybı / küçülme algılanırsa) işi **hata ile durdur (fail-closed)**.
   - Bülten ve defter doğrulaması geçtikten sonra `dist/ledger/*.jsonl` dosyalarını izole **`ledger`** dalına zaman damgalı otomatik commit ile push et (değişiklik yoksa boş commit atma).

### P0.2 — Gölge Model (Shadow A/B) Kaydı: Sakatlıksız vs. Sakatlıklı

1. **Şema & Tahmin Servisi (`engine/models/schemas.py`, `engine/predictors/service.py`):**
   - `Prediction` modeline geriye dönük uyumlu (`default=None`) `shadow_no_injury: dict[str, float] | None` alanı ekle (`_non_db_fields` içine dahil et).
   - `PredictionService.run()` içinde sakatlık cezaları uygulanmadan hemen önce, aynı temel Dixon-Coles beklentileriyle (`lambda_home`, `lambda_away`) sakatlıksız dağılımı hesapla ve şu anahtarları `shadow_no_injury` içine kaydet:
     - `lambda_home`, `lambda_away`, `prob_home_win`, `prob_draw`, `prob_away_win`, `prob_over_25`, `prob_btts_yes`.
   - `market_blended == False` ve sıfır-çelişki kuralları kesinlikle korunur.
2. **Defter & Karne A/B Özeti (`engine/ledger.py`, `engine/track_record.py`):**
   - `predictions_ledger.jsonl` kayıtlarına `shadow_no_injury` alanını dondurarak kaydet.
   - `settled_results.jsonl` sonuçlandırmasında `shadow_no_injury` mevcutsa sakatlıksız model için de `shadow_rps`, `shadow_log_loss`, `shadow_brier_1x2` hesapla.
   - `track_record.json` içine `shadow_ab_summary` bloğu ekle (`sample_count`, `production_rps`, `shadow_no_injury_rps`, `delta_rps`, `production_log_loss`, `shadow_no_injury_log_loss`, `delta_log_loss`, `note`). `sample_count < 30` iken `statistically_significant: false` işaretle.

### P0.3 — Üst/Alt 2.5 ve KG Pazarları için "Deneysel" Etiketi, Kupon/Değer Koruması ve Sabit-Taban Karne Kıyası

1. **Kupon & Değer Motoru (`engine/coupons.py`):**
   - Backtest ile üstünlüğü henüz kanıtlanmamış `OU25` (2.5 Üst/Alt) ve `BTTS` (KG Var/Yok) pazarlarını `EXPERIMENTAL_MARKETS: frozenset[str] = frozenset({"OU25", "BTTS"})` sabitiyle işaretle ve `_standard_market_options` / kupon üretiminden geçici olarak hariç tut (kupon ve pozitif EV seçimi yalnızca kanıtlanmış 1X2 pazarını kullansın; İY/MS sürpriz kuponu mevcut yapısında kalabilir).
   - Bülten (`bulletin.json`) üst düzeyine `experimental_markets: ["ou25", "btts"]` meta alanını ekle.
2. **Karne Sabit-Taban Kıyası (`engine/track_record.py`):**
   - `track_record.json` içinde `ou25` ve `btts` pazarları için de sabit lig ortalaması (veya 0.50 / tarihsel taban) Brier kıyası (`model_brier`, `baseline_brier`, `brier_diff`, `sample_count`, `experimental: true`, `statistically_significant: bool`) raporla.
3. **Mobil Arayüz (`mobile/lib/`):**
   - `prediction_model.dart`: `bestPositiveEv` ve `bestValueSummary` hesaplamasını yalnızca kanıtlanmış 1X2 (`evHome`, `evDraw`, `evAway`) üzerinden yap (deneysel OU25/BTTS oranları `MatchCard` üzerinde yeşil `Değer +%XX` rozeti üretmesin).
   - `score_probability_bar.dart`: `MarketComparisonCard` içindeki `2.5 Üst / Alt` ve `KG Var / Yok` satırlarına küçük, okunaklı, `360x800` dar ekranda taşma yapmayan **`Deneysel`** etiketi ekle.
   - `match_card.dart` / ilgili ekranlarda sanal simülasyon & "yatırım/bahis tavsiyesi değildir" bilgilendirmesinin görünür olduğunu doğrula.

### P0.4 — Kalibrasyon `model_version` Süzmesi, Güvenlik Sertleştirmesi ve README Düzeltmesi

1. **Kalibrasyon `model_version` Filtresi (`engine/calibration.py`, `engine/cli.py`):**
   - `resolve_calibration_state(settled_records, ..., model_version: str | None = CURRENT_MODEL_VERSION)` imzasını güncelle: `model_version` verildiğinde yalnızca `rec.get("model_version") == model_version` kayıtlarını kalibrasyon havuzuna al (geriye dönük test uyumluluğu için `model_version=None` tüm kayıtları kabul edebilir; üretim `cli.py` her zaman `CURRENT_MODEL_VERSION` geçirir).
2. **`app.py` Güvenlik Sertleştirmesi:**
   - `/` ve `/status` uç noktalarında ham `last_error` istisna veya kaynak URL metnini dışarı döndürme; genel, güvenli bir durum mesajı döndür (`"Son senkronizasyonda kaynak erişim hatası oluştu; ayrıntılar sunucu günlüğünde."`), gerçek hatayı yalnızca `logger` ile kaydet.
   - `require_sync_api_key` içine harici paket eklemeden standart kütüphaneyle hafif IP bazlı başarısız kimlik doğrulama hız sınırı ekle (örn. 900 saniyelik pencerede maks 10 hatalı deneme → `HTTP 429 Too Many Requests`, başarılı girişte sayaç temizlenir).
3. **`Dockerfile`, `.env.example`, `README.md`:**
   - `Dockerfile`: Kullanılmayan `curl` paketini kaldır (`ca-certificates` kalsın).
   - `.env.example`: `SUPABASE_KEY` satırını netleştir — servis rolü anahtarının (`service_role`) yalnızca sunucu/CLI ortamında tutulması, istemci/mobil uygulamaya asla gömülmemesi gerektiğini açıkça belirt.
   - `README.md`: Ölü `reports/backtest_v1.md` bağlantısını `reports/backtest_baseline.md` olarak düzelt.
4. **Actions SHA Pin & Dependabot:**
   - `.github/dependabot.yml` oluştur (`pip` için `engine/`, `github-actions` için `/`, haftalık).
   - `.github/workflows/ci.yml` ve `.github/workflows/update_bulletin.yml` içindeki tüm üçüncü parti `uses:` aksiyonlarını tam 40 karakterlik commit SHA'larıyla sabitle ve yanına sürüm yorumunu ekle (örn. `uses: actions/checkout@<sha> # v4`).

### P0.5 — CI Güvenlik Tarayıcıları (`.github/workflows/ci.yml`)
- `lint-and-test` işine (veya ayrı bir `security` işine) ücretsiz tarayıcıları ekle:
  - `pip-audit -r engine/requirements.txt`
  - `bandit -r engine app.py -ll` (yalnızca medium/high bulguları raporla/engelle; varsa meşru satır içi gerekçeli `# nosec` ekle).

---

## 3. Doğrulama ve Kabul Kriterleri (Tamamı Yeşil Olmalı)

1. `python -m ruff check engine app.py` → `0` hata
2. `python -m mypy engine app.py` → `0` hata
3. `python -m unittest discover -s engine/tests -v` → tüm mevcut + yeni testler (`hash_chain`, `shadow_no_injury`, `experimental_markets`, `model_version` filtresi, `app.py` rate-limit ve hata maskeleme) yeşil
4. `bandit -r engine app.py -ll` → `0` medium/high bulgu
5. `pip-audit -r engine/requirements.txt` → `0` bilinen açık
6. `flutter analyze` → `0` sorun
7. `flutter test` → tüm mevcut + yeni `Deneysel` rozeti & 1X2-only `Değer` testi yeşil
8. `/graphify --update` → temiz bilgi grafiği (`missing_endpoint_edges == 0`)
9. Tüm teknik bulgular, değişen dosyalar ve doğrulama çıktıları `tasks/GOREV-22-RAPOR.md` dosyasına kaydedilmiş olmalı.
