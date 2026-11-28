# GÖREV-15-REPAIR: Backtest v4'te Kanıtlanan Optimal DC-MLE Hiperparametrelerinin Üretime Kilitlenmesi

## 1. Bağımsız Denetim Bulgusu (Kritik Üretim-Backtest Uyumsuzluğu)
GÖREV-15 bağımsız denetiminde şu kritik fark tespit edildi:
- `reports/backtest_v4_pure_model.md` (12.818 maçlık Seçim Kümesi) açıkça kanıtladı:
  - `reg_lambda = 1.50` → Seçim RPS **`0.209673`** (aşırı uyum / eski sezgisel kadar zayıf)
  - **`reg_lambda = 18.00`, `carry_weight = 1.00`, `time_decay_xi = 0.0035`** → Seçim RPS **`0.202502`** (en iyi; Hold-Out'ta 4 lig `0.20391`, Süper Lig `0.19719`)
- Ancak üretim kodunda (`engine/predictors/dc_fit.py:18-19` ve `engine/predictors/ratings.py`) hâlâ eski varsayılanlar kalmış:
  - `DEFAULT_DC_REG_LAMBDA = 1.5` (olması gereken: `18.0`)
  - `DEFAULT_DC_CARRY_WEIGHT = 0.65` (olması gereken: `1.0`)
  - `DEFAULT_TIME_DECAY_XI = 0.0015` (olması gereken: `0.0035`)
- `engine/predictors/service.py:357` `fit_dixon_coles_mle` çağrısını varsayılanlarla yaptığı için canlı `bulletin.json` şu an aşırı uyumlu `reg_lambda = 1.5` ile üretilmektedir.

---

## 2. Teknik Şartname
1. **Üretim Sabitlerini Backtest v4 Kilitli Değerleriyle Eşitle:**
   - `engine/predictors/dc_fit.py`:
     - `DEFAULT_DC_REG_LAMBDA = 18.0`
     - `DEFAULT_DC_CARRY_WEIGHT = 1.0`
   - `engine/predictors/ratings.py`:
     - `DEFAULT_TIME_DECAY_XI = 0.0035`
   - `engine/predictors/service.py`: `PredictionService.run()` çağrısının `DEFAULT_DC_REG_LAMBDA` (`18.0`) ve `DEFAULT_TIME_DECAY_XI` (`0.0035`) kullandığını garanti et (mevcut birim testler düşük `reg_lambda` bekliyorsa testlerde açık `reg_lambda=1.5` geçebilir, ancak üretim varsayılanı `18.0` olmalı).
2. **Kalıcı Uyum Testi (`engine/tests/test_dc_fit_and_elo.py`):**
   - `DEFAULT_DC_REG_LAMBDA == 18.0`, `DEFAULT_DC_CARRY_WEIGHT == 1.0`, `DEFAULT_TIME_DECAY_XI == 0.0035` ve `DEFAULT_MARKET_BLEND_ALPHA == 0.0` sabitlerinin kilitli olduğunu doğrulayan regresyon testi ekle.
3. **Doğrulama & Canlı Bülten Yenileme:**
   - `python -m mypy engine app.py` (0 hata), `python -m ruff check engine app.py` (0 hata), `python -m unittest discover -s engine/tests -v` (0 hata).
   - `main` dalına push et, `ci.yml` ve `update_bulletin.yml` çalıştırıp canlı `https://naziffarm4.github.io/futbol-skor-analiz/bulletin.json` dosyasını yeni düzenli (`reg_lambda=18.0`) saf model tahminleriyle güncelle.
   - `/graphify --update` ve `tasks/GOREV-15-REPAIR-RAPOR.md` kaydet.
