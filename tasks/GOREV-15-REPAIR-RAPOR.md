# GÖREV-15-REPAIR: Teknik Doğrulama ve Kapanış Raporu

**Tarih:** 2026-11-28  
**Durum:** Tamamlandı (`main` dalında canlıya alındı ve doğrulandı)

---

## 1. Kök Neden ve Yapılan Üretim Değişiklikleri

GÖREV-15 bağımsız denetiminde; `reports/backtest_v4_pure_model.md` (12.818 maçlık Seçim Kümesi + 1.809 maçlık Sıkı Hold-Out Kümesi) üzerinde en iyi genellemeyi sağlayan hiperparametre üçlüsünün **`reg_lambda = 18.0`, `carry_weight = 1.0`, `time_decay_xi = 0.0035`** (Seçim RPS `0.202502`, Hold-Out 4 Lig RPS `0.20391`, Süper Lig RPS `0.19719`) olduğu kanıtlanmasına rağmen, üretim modüllerinde erken prototip varsayılanlarının (`1.5` / `0.65` / `0.0015`) kaldığı tespit edilmiştir. Düşük L2 düzenlileştirmesi (`reg_lambda = 1.5`, Seçim RPS `0.209673`) sezon içi küçük örneklemlerde aşırı uç olasılıklar üretmekteydi.

Uygulanan düzeltmeler:

| Dosya | Sabit | Eski Değer | Yeni Kilitli Değer |
| :--- | :--- | :---: | :---: |
| `engine/predictors/dc_fit.py:18` | `DEFAULT_DC_REG_LAMBDA` | `1.5` | **`18.0`** |
| `engine/predictors/dc_fit.py:19` | `DEFAULT_DC_CARRY_WEIGHT` | `0.65` | **`1.0`** |
| `engine/predictors/ratings.py:23` | `DEFAULT_TIME_DECAY_XI` | `0.0015` | **`0.0035`** |
| `engine/predictors/poisson.py:20` | `DEFAULT_MARKET_BLEND_ALPHA` | `0.0` | **`0.0`** *(korundu)* |

- `engine/predictors/service.py:355-360` içindeki `PredictionService.run()` akışı `DEFAULT_TIME_DECAY_XI` (`0.0035`) ve `fit_dixon_coles_mle` varsayılanları (`DEFAULT_DC_REG_LAMBDA = 18.0`, `DEFAULT_DC_CARRY_WEIGHT = 1.0`) üzerinden doğrudan kilitli değerleri kullanmaktadır.

---

## 2. Kalıcı Regresyon Testi (`engine/tests/test_dc_fit_and_elo.py`)

`DixonColesMleAndEloTests.test_locked_backtest_v4_production_hyperparameters` testi eklendi:
1. `DEFAULT_DC_REG_LAMBDA == 18.0`, `DEFAULT_DC_CARRY_WEIGHT == 1.0`, `DEFAULT_TIME_DECAY_XI == 0.0035` ve `DEFAULT_MARKET_BLEND_ALPHA == 0.0` sabitlerini doğrudan kilitler.
2. `PredictionService().run(...)` varsayılan çağrısının ürettiği beklenen gollerin (`expected_home_goals`, `expected_away_goals`) açıkça `time_decay_xi=0.0035`, `reg_lambda=18.0`, `carry_weight=1.0` ile hesaplanan DC-MLE çıktısıyla birebir aynı olduğunu, aşırı uyumlu `reg_lambda=1.5` çıktısından ayrıştığını ve `market_blended == False` (`market_blend_weight == 0.0`) kaldığını doğrular.

---

## 3. Statik Analiz, Lint ve Birim Test Doğrulaması

- **`python -m mypy engine app.py`** → `Success: no issues found in 49 source files` (**0 hata**)
- **`python -m ruff check engine app.py`** → `All checks passed!` (**0 hata**)
- **`python -m unittest discover -s engine/tests -v`** → `Ran 89 tests in 27.957s — OK (skipped=2)` (**0 hata**, mevcut küçük sentetik testlerin hiçbiri ek gevşetmeye ihtiyaç duymadan geçti)

---

## 4. GitHub Actions (`ci.yml` & `update_bulletin.yml`) ve Canlı `bulletin.json` Kanıtı

- **Kod Commit:** `4a9dc93` (`fix(gorev-15): lock backtest v4 optimal DC-MLE and time-decay hyperparameters`) `main` dalına push edildi.
- **`ci.yml` Çalıştırması:** Run ID `46152235588` → **`completed / success`**
- **`update_bulletin.yml` Çalıştırması:** Run ID `46152264439` (`workflow_dispatch`, `main`) → **`completed / success`** (57 sn)
- **Canlı Uç Nokta Doğrulaması (`https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json`):**
  - Önceki `generated_at`: `2026-11-28T13:24:27.871625+00:00`
  - Yeni `generated_at`: **`2026-11-28T13:59:26.573922+00:00`** (düz CDN URL'sinde de sorgu parametresiz teyit edildi)
  - Kapsam: **4 lig, 33 maç**
  - Saf Model Kilidi: `all(market_blended is False) == True`, `all(market_blend_weight == 0.0) == True`, `market_comparison` dolu maç sayısı: **33 / 33**

### Canlı Bültende `reg_lambda = 1.5` vs `reg_lambda = 18.0` Düzenlileştirme Etkisi (Örnek Maçlar)

| Lig | Karşılaşma | Eski 1X2 (`λ=1.5, ξ=0.0015`) | Yeni 1X2 (`λ=18.0, ξ=0.0035`) | Gözlem |
| :--- | :--- | :---: | :---: | :--- |
| `super_lig` | Gaziantep FK vs Amed SK | `0.1444 / 0.1355 / 0.7201` | **`0.2140 / 0.1953 / 0.5907`** | Küçük örneklem deplasman aşırı özgüveni (`%72.0 -> %59.1`) dengelendi |
| `premier_league` | Leeds United vs Coventry City | `0.7260 / 0.1726 / 0.1014` | **`0.5511 / 0.2374 / 0.2115`** | Erken hafta aşırı ev favoriliği (`%72.6 -> %55.1`) kalibre edildi |
| `la_liga` | Málaga CF vs Athletic Bilbao | `0.1543 / 0.3322 / 0.5135` | **`0.2652 / 0.3371 / 0.3977`** | Uç deplasman tahmini L2 önseliyle dengelendi |
| `ligue_1` | Angers SCO vs RC Lens | `0.2129 / 0.2246 / 0.5625` | **`0.4259 / 0.2444 / 0.3297`** | İç saha avantajı ve güncel zaman sönümü (`ξ=0.0035`) dengelendi |

---

## 5. `/graphify --update` Bilgi Grafiği Güncelleme Kanıtı

- **İşlenen Değişen/Yeni Dosyalar (5 dosya):** `engine/predictors/dc_fit.py`, `engine/predictors/ratings.py`, `engine/tests/test_dc_fit_and_elo.py`, `tasks/GOREV-15-RAPOR.md`, `tasks/GOREV-15-REPAIR.md` (`%100` satır okuma kapsamı).
- **Güncel Graf Özeti (`graphify-out/GRAPH_REPORT.md`):**
  - **2.022 düğüm · 4.236 kenar · 101 topluluk** (`%92 EXTRACTED`, `%8 INFERRED`, `%0 AMBIGUOUS`)
  - **Artımlı Fark (`graph_diff`):** `+23` yeni düğüm (`.test_locked_backtest_v4_production_hyperparameters()`, `GÖREV-15-REPAIR` kavram/gerekçe düğümleri dahil), `+42` yeni kenar
  - **Sağlık Kontrolü:** `0` kopuk uç (`dangling_endpoint_edges: 0`), `0` eksik uç (`missing_endpoint_edges: 0`), `4` öz-döngü (`self_loop_edges: 4`)
  - **Token Maliyeti:** `50.824` girdi tokenı · `0` çıktı tokenı (`graph.json`, `GRAPH_REPORT.md`, `graph.html` ve `cost.json` güncellendi)

---

## 6. Çalışma Sırasında Karşılaşılan Hatalar ve Çözümleri

1. **Canlı `bulletin.json` Önce-Anlık Görüntü Anahtar Farkı:** Tek satırlık doğrulama komutunda `lg['league']['id']` ve `m['prediction']['expected_home_goals']` anahtarları denendiğinde `KeyError` alındı; bülten şemasındaki gerçek alan adları (`lg['id']` ve `m['prediction']['p_home'] / p_draw / p_away / p_over25`) kullanılarak önce/sonra verileri eksiksiz alındı.
2. **`detect_incremental` Sözlük İçi Walrus (`:=`) Sözdizimi Hatası:** PowerShell üzerinden çağrılan Python bloğunda sözlük sabiti içinde parantezsiz `:=` kullanılması `SyntaxError` üretti; değişken sözlük dışında atanarak giderildi.
3. **`graphify.export.to_json` Yeniden Çıkarılan Doküman Semantik Kimlik Koruması:** `tasks/GOREV-15-RAPOR.md` yeniden çıkarıldığında yeni semantik düğüm kimlikleri üretildiği için `to_json(..., force=False)` içindeki `_lost_saved_semantic_nodes(..., set())` kontrolü uyarı verdi. Diğer tüm dosyalarda sıfır semantik düğüm kaybı olduğu (`other_missing == []`) ve toplam düğüm sayısının `2011 -> 2022` büyüdüğü doğrulanarak `force=True` ile atomik dışa aktarım tamamlandı.
