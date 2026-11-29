# GÖREV-22 Kapanış ve Doğrulama Raporu: P0 Temel Sağlamlaştırma (Değişmez Defter & SHA-256 Hash Zinciri, Gölge A/B Kaydı, Deneysel Pazar Koruması ve Güvenlik Sertleştirme)

**Tarih:** 29 Kasım 2026  
**Şartname:** `tasks/GOREV-22-P0-DEFTER-GOLGE-DENEYSEL-PAZAR-GUVENLIK.md`  
**Uygulama Commitleri:** `3249bc7` (`feat(gorev-22)` backend), `21e8442` (`ci(gorev-22)` devops/security), `3d0c99f` (`feat(gorev-22)` mobile UI)  
**Durum:** %100 Tamamlandı — Tüm 9 Kabul Kriteri (`ruff`, `mypy`, `unittest`, `bandit`, `pip-audit`, `flutter analyze`, `flutter test`, `/graphify --update`, teknik rapor) Yeşil Doğrulandı

---

## 1. Ön Aşama (`graphify`) ve Paralel Uzman Alt Ajan Orkestrasyonu

1. **Ön Aşama (`graphify` Bağımlılık Haritası):**
   - `graphify-out/graph.json` bilgi grafiği üzerinden `engine/ledger.py`, `engine/evaluator.py` (karne/sonuçlandırma motoru), `engine/coupons.py`, `engine/bulletin.py`, `engine/calibration.py`, `engine/cli.py`, `engine/predictors/service.py`, `engine/models/schemas.py`, `app.py` ve Flutter bileşenleri (`prediction_model.dart`, `score_probability_bar.dart`, `match_card.dart`, `home_screen.dart`) sorgulanarak tam çağrı ve veri akışı haritası çıkarıldı.
2. **3 Uzman Alt Ajan (Sıfır Dosya Çakışmalı Paralel Yürütme):**
   - **Alt Ajan 1 — Backend, Defter & Analitik Motoru:** `engine/*` ve `app.py` üzerinde P0.1 SHA-256 hash zinciri, P0.2 `shadow_no_injury` gölge A/B kaydı ve karne özeti, P0.3 `EXPERIMENTAL_MARKETS` kupon koruması ve sabit-taban Brier kıyası, P0.4 `resolve_calibration_state` `model_version` süzmesi, `app.py` hata maskeleme + IP kimlik doğrulama hız sınırı + Bandit `B104` uyumu ve yeni Python birim testleri.
   - **Alt Ajan 2 — DevOps, CI & Güvenlik Sertleştirme:** `.github/workflows/update_bulletin.yml` izole `ledger` git dalı kalıcılığı + fail-closed küçülme/zincir kapısı, `.github/workflows/ci.yml` içine `pip-audit` ve `bandit` eklenmesi, tüm üçüncü parti GitHub Actions aksiyonlarının doğrulanmış 40-hex commit SHA değerleriyle sabitlenmesi, `.github/dependabot.yml`, `Dockerfile`, `.env.example` ve `README.md` düzeltmeleri.
   - **Alt Ajan 3 — Mobile UI & QA:** `prediction_model.dart` içinde yalnızca kanıtlanmış 1X2 tabanlı `bestPositiveEv` / `bestValueSummary`, `score_probability_bar.dart` içinde `360x800` taşmasız `Deneysel` rozetleri + sanal simülasyon bilgilendirmesi ve `widget_test.dart` (Test 37) doğrulaması.

---

## 2. Uygulanan P0 Teknik Çözümleri

### P0.1 — Değişmez Defter Kalıcılığı, SHA-256 Hash Zinciri ve Fail-Closed Koruma
- **Kanonik SHA-256 Hash Zinciri (`engine/ledger.py`, `engine/__init__.py`):**
  - `predictions_ledger.jsonl`, `settled_results.jsonl`, `coupons_ledger.jsonl` ve `settled_coupons.jsonl` dosyalarına eklenen her yeni kayda deterministik iki alan eklendi:
    - `prev_hash`: Bir önceki kaydın `record_hash` değeri (ilk kayıt veya bir önceki eski kayıtta `record_hash` yoksa `"GENESIS"`).
    - `record_hash`: `record_hash` hariç kanonik JSON (`json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False)`) UTF-8 baytlarının SHA-256 hex özeti (`prev_hash` özete dahildir).
  - `compute_record_hash`, `seal_new_ledger_records`, `rechain_records_preserving_legacy` ve `verify_ledger_hash_chain(records)` fonksiyonları eklendi.
  - **Geriye Dönük Uyumluluk:** Önceden yazılmış ve `record_hash` taşımayan eski kayıtlar değiştirilmeden korundu (`legacy_unhashed_count` olarak sayılır ve zinciri kırmaz). Herhangi bir `record_hash` veya `prev_hash` tahrifatı `verify_ledger_hash_chain` tarafından `valid: False` ve `broken_indices` ile yakalanır.
- **İzole Git `ledger` Dalı ve Fail-Closed Akışı (`.github/workflows/update_bulletin.yml`):**
  - Eski fail-open `curl ... || rm -f dist/ledger/*.jsonl` davranışı kaldırıldı.
  - `permissions.contents: write` yalnızca izole `ledger` dalına yazmak amacıyla açıldı (`main` dalına asla commit atılmaz).
  - `git ls-remote --exit-code --heads origin refs/heads/ledger` ile uzak `ledger` dalı denetlenir:
    - Ağ/yetki hatasında (`rc != 0` ve `rc != 2`) iş derhal `exit 1` ile durur (fail-closed).
    - `origin/ledger` mevcutsa (`rc == 0`), `git fetch` ve `git archive` ile `main` çalışma ağacı kirletilmeden `dist/ledger/` altına geri yüklenir; hata halinde `exit 1` ile durur.
    - İlk bootstrap koşusunda (`rc == 2`), canlı GitHub Pages ve Actions önbelleğindeki mevcut `.jsonl` geçmişi birleştirilerek başlangıç durumu korunur.
  - İhracat öncesi 4 `.jsonl` dosyasının kayıt sayıları `/tmp/ledger_baseline.json` içine yazılır; ihracat sonrasında herhangi bir dosyada kayıt sayısı azalması (`new_count < prev_count`) veya `verify_ledger_hash_chain(records)["valid"] is not True` durumu tespit edilirse iş `SystemExit` ile durdurulur.
  - Doğrulama geçtikten sonra geçici `git worktree` (`/tmp/ledger-wt`) üzerinden yalnızca değişiklik varsa `chore(ledger): update immutable ledger <UTC_TS> [skip ci]` mesajıyla `origin HEAD:refs/heads/ledger` hedefine push edilir.

### P0.2 — Gölge Model (`shadow_no_injury`) A/B Kaydı ve Karne Özeti
- **Şema ve Tahmin Servisi (`engine/models/schemas.py`, `engine/predictors/service.py`):**
  - `Prediction` şemasına geriye dönük uyumlu `shadow_no_injury: dict[str, float] | None = None` eklendi ve `_non_db_fields` içine alındı.
  - `PredictionService.run()` içinde sakatlık cezaları uygulanmadan hemen önce aynı Dixon-Coles `rho`, ilk yarı payları ve `calibration_temperature` ile sakatlıksız dağılım hesaplanarak 7 anahtar (`lambda_home`, `lambda_away`, `prob_home_win`, `prob_draw`, `prob_away_win`, `prob_over_25`, `prob_btts_yes`) kaydedildi; `market_blended == False` ve sıfır-çelişki kuralları korundu.
- **Defter ve Karne A/B Özeti (`engine/ledger.py`, `engine/evaluator.py`):**
  - `freeze_bulletin_predictions()` içinde `shadow_no_injury` donduruldu.
  - `settle_finished_matches()` içinde `shadow_no_injury` mevcut olduğunda `shadow_rps`, `shadow_log_loss` ve `shadow_brier_1x2` hesaplanarak `settled_results.jsonl` içine yazıldı.
  - `build_track_record()` çıktısına `shadow_ab_summary` bloğu (`sample_count`, `production_rps`, `shadow_no_injury_rps`, `delta_rps`, `production_log_loss`, `shadow_no_injury_log_loss`, `delta_log_loss`, `statistically_significant`, `note`) eklendi (`sample_count < 30` iken `statistically_significant: false`).

### P0.3 — Deneysel Pazar Koruması (`OU25`, `BTTS`), Sabit-Taban Brier Kıyası ve Mobil Etiketleme
- **Kupon & Bülten Motoru (`engine/coupons.py`, `engine/bulletin.py`):**
  - `EXPERIMENTAL_MARKETS: frozenset[str] = frozenset({"OU25", "BTTS"})` tanımlanarak `_standard_market_options` / yeni kupon üretiminden çıkarıldı; standart ve pozitif EV kuponları yalnızca kanıtlanmış `1X2` pazarını seçer (İY/MS sürpriz kuponu ve geçmiş kuponların `settle_coupons` ile sonuçlandırılması korundu).
  - `bulletin.json` üst düzeyine `"experimental_markets": ["ou25", "btts"]` meta alanı eklendi.
- **Karne Sabit-Taban Kıyası (`engine/evaluator.py`):**
  - `track_record["experimental_market_comparison"]` altında `ou25` ve `btts` için sabit `0.50` taban olasılığına (`baseline_brier = 0.25`) karşı `model_brier`, `baseline_brier`, `brier_diff`, `sample_count`, `experimental: true` ve `statistically_significant` raporlandı.
- **Mobil Arayüz (`mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/score_probability_bar.dart`):**
  - `MarketComparisonModel._evCandidates` yalnızca kanıtlanmış 1X2 (`evHome`, `evDraw`, `evAway`) seçenekleriyle sınırlandırıldı; deneysel OU25/BTTS oranları artık `MatchCard` üzerinde yeşil `Değer +%XX` rozeti üretmez ve `Değerli (EV+)` hızlı filtresini tetiklemez.
  - `MarketComparisonCard` içindeki konsensüs `2.5 Üst` satırına ve resmi İddaa `2.5 Üst / Alt` ile `KG Var / Yok` bölümlerine `360x800` + `1.3x TextScaler` dar ekranda taşma yapmayan **`Deneysel`** rozetleri ve sanal simülasyon/yatırım tavsiyesi değildir bilgilendirme satırı eklendi.

### P0.4 & P0.5 — Kalibrasyon `model_version` Süzmesi, API Sertleştirme, SHA Pin ve CI Güvenlik Tarayıcıları
- **Kalibrasyon Süzgeci (`engine/config.py`, `engine/calibration.py`, `engine/cli.py`):**
  - `resolve_calibration_state(..., model_version: str | None = CURRENT_MODEL_VERSION)` varsayılan olarak yalnızca `rec.get("model_version") == model_version` kayıtlarını kalibrasyon havuzuna alır (`model_version=None` geriye dönük test uyumluluğu için tüm kayıtları kabul eder); `engine/cli.py` açıkça `CURRENT_MODEL_VERSION` geçirir.
- **`app.py` Güvenlik Sertleştirmesi:**
  - `/` (JSON ve HTML panosu) ile `/status` uç noktalarında ham `last_error` ve kaynak URL/istisna ayrıntıları dışarı sızdırılmaz; gerçek hata `logger.warning` ile sunucu günlüğüne yazılır ve istemciye `"Son senkronizasyonda kaynak erişim hatası oluştu; ayrıntılar sunucu günlüğünde."` döndürülür.
  - `require_sync_api_key` içine yalnızca standart kütüphane (`time.monotonic`, `collections.deque`, `threading.Lock`) kullanılarak `900` saniyelik pencerede IP başına `10` başarısız deneme sonrası `HTTP 429 Too Many Requests` döndüren ve başarılı girişte sıfırlanan hafif hız sınırı eklendi.
  - Konteyner giriş noktası `uvicorn.run("app:app", host="0.0.0.0", port=7860)` satırı meşru `# nosec B104` açıklamasıyla belgelendi.
- **DevOps, Konteyner ve Belgeler (`.github/workflows/ci.yml`, `.github/dependabot.yml`, `Dockerfile`, `.env.example`, `README.md`):**
  - `Dockerfile` içinden kullanılmayan `curl` paketi kaldırıldı (`ca-certificates` korundu).
  - `.env.example` içine `SUPABASE_KEY` / `service_role` anahtarının yalnızca arka uçta tutulması ve mobil/istemci paketlerine asla gömülmemesi uyarısı eklendi.
  - `README.md` içindeki ölü `reports/backtest_v1.md` bağlantısı `reports/backtest_baseline.md` olarak düzeltildi.
  - `.github/dependabot.yml` (`/engine` için `pip`, `/` için `github-actions`, haftalık) eklendi.
  - `.github/workflows/ci.yml` içine `pip-audit -r engine/requirements.txt` ve `bandit -r engine app.py -ll` adımları eklendi.
  - Tüm üçüncü parti GitHub Actions aksiyonları doğrulanmış 40 karakterlik commit SHA değerleriyle sabitlendi:
    - `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4`
    - `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5`
    - `actions/cache@0057852bfaa89a56745cba8c7296529d2fc39830 # v4`
    - `actions/configure-pages@983d7736d9b0ae728b81ab479565c72886d7745b # v5`
    - `actions/upload-pages-artifact@56afc609e74202658d3ffba0e8f6dda462b719fa # v3`
    - `actions/deploy-pages@d6db90164ac5ed86f2b6aed7e0febac5b3c0c03e # v4`
    - `subosito/flutter-action@1a449444c387b1966244ae4d4f8c696479add0b2 # v2`

---

## 3. Değiştirilen ve Oluşturulan Dosyalar

- **Backend & Analitik (`16` dosya):**
  - `engine/config.py`, `engine/__init__.py`, `engine/ledger.py`, `engine/models/schemas.py`, `engine/predictors/service.py`, `engine/coupons.py`, `engine/bulletin.py`, `engine/evaluator.py`, `engine/calibration.py`, `engine/cli.py`, `app.py`
  - `engine/tests/test_ledger_and_evaluator.py`, `engine/tests/test_iddaa_and_coupons.py`, `engine/tests/test_player_stats_and_calibration.py`, `engine/tests/test_runner.py`, `engine/tests/test_security_api.py`
- **DevOps, CI & Yapılandırma (`6` dosya):**
  - `.github/workflows/update_bulletin.yml`, `.github/workflows/ci.yml`, `.github/dependabot.yml` (yeni), `Dockerfile`, `.env.example`, `README.md`
- **Mobile UI & Test (`3` dosya):**
  - `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/score_probability_bar.dart`, `mobile/test/widget_test.dart`
- **Görev Belgeleri (`2` dosya):**
  - `tasks/GOREV-22-P0-DEFTER-GOLGE-DENEYSEL-PAZAR-GUVENLIK.md`, `tasks/GOREV-22-RAPOR.md`

---

## 4. Kalite, Güvenlik ve Bilgi Grafiği Doğrulama Kanıtları

| # | Doğrulama Kapısı | Komut | Sonuç |
|---|---|---|---|
| 1 | Python Lint | `python -m ruff check engine app.py` | `All checks passed!` (`0` hata) |
| 2 | Python Tip Kontrolü | `python -m mypy engine app.py` | `Success: no issues found in 60 source files` (`0` hata) |
| 3 | Python Birim Testleri | `python -m unittest discover -s engine/tests -v` | `Ran 141 tests in 34.55s — OK (skipped=2)` (`0` hata) |
| 4 | Statik Güvenlik Analizi | `python -m bandit -r engine app.py -ll` | `No issues identified` (`0` Medium, `0` High) |
| 5 | Bağımlılık Zafiyet Denetimi | `python -m pip_audit -r engine/requirements.txt` | `No known vulnerabilities found` (`0` açık) |
| 6 | Flutter Statik Analiz | `flutter analyze` | `No issues found!` (`0` sorun) |
| 7 | Flutter Widget Testleri | `flutter test` | `37/37` test geçti (`All tests passed!`) |
| 8 | Bilgi Grafiği Sağlık Kapısı | `/graphify --update` | Aşağıdaki §5'te ayrıntılı olarak doğrulanmıştır |

---

## 5. `/graphify --update` Bilgi Grafiği Güncellemesi ve Sağlık Kapısı

- **Korpus Özeti:** `210` dosya (~`228.633` kelime) — `26` değişen/yeni dosya (`22` kod AST + `4` doküman) artımlı olarak yeniden çıkarıldı.
- **Grafik Büyümesi:** `3.003` düğüm / `6.234` kenar → **`3.060` düğüm / `6.515` kenar / `134` topluluk** (`+102` yeni düğüm, `+384` yeni kenar).
- **Sağlık Kapısı (`diagnose_extraction`):**
  - `missing_endpoint_edges`: **`0`**
  - `dangling_endpoint_edges`: **`0`**
  - `directed_same_endpoint_collapsed_edges`: **`0`**
  - `undirected_same_endpoint_collapsed_edges`: **`0`**
  - `self_loop_edges`: `4` (özyinelemeli AST fonksiyon çağrıları; sarkan/kayıp kenar yok)
- **Maliyet İzleyici (`cost.json`):** Bu çalıştırma `65.000` girdi / `6.241` çıktı token.
- **Çıktılar:** `graphify-out/graph.json`, `graphify-out/graph.html`, `graphify-out/GRAPH_REPORT.md`.

---

## 6. Risk Notu ve Kapsam Dışı Bırakılanlar

- **Bellek İçi Hız Sınırı Notu:** `app.py` üzerindeki `require_sync_api_key` IP hız sınırı harici paket eklememe kuralı gereği süreç belleğinde tutulmaktadır; çoklu worker dağıtımında ters vekil (reverse-proxy) katmanında da hız sınırı uygulanması önerilir.
- **Kapsam Dışı / Dokunulmayanlar:** Oturum öncesinde yerel çalışma ağacında bulunan `mobile/.metadata`, `mobile/analysis_options.yaml` ve `mobile/windows/` dosyalarına dokunulmamıştır; uzak `origin/ledger` dalının ilk canlı oluşturma işlemi bir sonraki GitHub Actions `Update Football Bulletin` koşusunda otomatik gerçekleşecektir.
