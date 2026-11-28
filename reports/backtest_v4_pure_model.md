# GÖREV-15 Walk-Forward Backtest v4: Gerçek Dixon-Coles Joint MLE, Elo Kıyas Çizgisi, Sezon Taşıma ve 10+ Sezon %100 Saf Model Hold-Out Raporu

## 1. Yönetici Özeti, Sızıntısız (Zero-Leakage) Protokol ve Dürüst Piyasa Konumlandırması

> **Dürüst Piyasa Kıyas İlkesi:** *Saf istatistiksel model kapanış piyasasını geçmemektedir; piyasa karşısında istatistiksel üstünlük/avantaj iddiası yoktur, piyasa oranları üretimde yalnızca ayrı kıyas referansı olarak sunulur.*

- **Mimari Dönüşüm (`DEFAULT_MARKET_BLEND_ALPHA = 0.0`):** Tahmin motoru piyasa oranıyla harmanlanan sezgisel oran yapısından çıkarılıp; **L2 düzenlileştirmeli Ortak Dixon-Coles Maksimum Olabilirlik (Joint MLE)**, **rakip-gücü düzeltmeli takım hücum/savunma parametreleri (`α_i, β_i, γ, ρ`)** ve **sezonlar arası sönümlü güç taşıma (`carry-over` + yeni terfi eden takımlar için alt %25 önselliği)** temelli **%100 Saf İstatistiksel Model** yapısına geçirilmiştir.
- **Sıkı Kronolojik Bölünme (Zero-Leakage Temporal Split):** Hiperparametre seçimi yalnızca **`1617, 1718, 1819, 1920, 2021, 2122, 2223, 2324, 2425` Seçim Kümesi (12939 maç)** üzerinde yapılmış ve kilitlenmiştir. Son 2 sezon olan **`2526, 2627` Hiç Görülmemiş Hold-Out Test Kümesi (1809 maç)** hiperparametre seçiminde kesinlikle görülmemiş, kilitli parametrelerle tek seferde ve her maç gününde (`kickoff_day < D`) nedensel yeniden uydurma (walk-forward refit) ile değerlendirilmiştir.
- **Sınır Kırpma (`MIN_EXPECTED_GOALS=0.15` / `MAX_EXPECTED_GOALS=4.75`) İzleme Sayacı:** Tüm çok sezonlu koşu boyunca (`14627` DC-MLE maç tahmini) beklenen gol sınırına çarpan maç sayısı toplam **`clamped_xg_count = 1`** olmuştur (Seçim: `1`, Hold-Out: `0`).

## 2. Çok Sezonlu Veri Envanteri (`Football-Data.co.uk` Gerçek Resmi Maç Kayıtları)

| Lig Kodu | Lig Adı | Sezon Kodları (`Adet`) | Toplam Maç | Seçim (`<=2425`) Maç | Seçim Değerlendirilen | Hold-Out (`2526+2627`) Maç | Hold-Out 1X2 Oranlı | Hold-Out Üst/Alt Oranlı | Hold-Out İY/MS Maç |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `T1` | Süper Lig | `1617..2627` (`11`) | **3502** | 3088 | 3057 | **414** | 414 | 414 | 414 |
| `E0` | Premier League | `1617..2627` (`11`) | **3910** | 3420 | 3390 | **490** | 490 | 490 | 490 |
| `SP1` | La Liga | `1617..2627` (`11`) | **3769** | 3260 | 3230 | **509** | 509 | 509 | 509 |
| `F1` | Ligue 1 | `1617..2627` (`11`) | **3567** | 3171 | 3141 | **396** | 396 | 396 | 396 |
| **TOPLAM** | **4 Ana Lig Birleşik** | `1617..2627` (`11`) | **14748** | **12939** | **12818** | **1809** | **1809** | **1809** | **1809** |

- **Not (Isınma ve Sezon Taşıma Sürekliliği):** Yalnızca zincirin en ilk başlangıç sezonunda (`1617`) önceki sezon verisi bulunmadığından lig başına ilk `30` maç ısınma penceresi olarak ayrılmış; takip eden tüm sezonlarda (Hold-Out `2526` ve `2627` sezonlarının **1. haftası dahil tamamı**) önceki tamamlanmış sezonun son parametreleri nedensel ön bilgi olarak taşındığı için **hiçbir hafta atlanmadan %100 kapsamla** değerlendirilmiştir.

## 3. Seçim Kümesi (`1617, 1718, 1819, 1920, 2021, 2122, 2223, 2324, 2425`) Üzerinde Sızıntısız Hiperparametre Seçimi

### 3.1. Kilitlenen Hiperparametreler (`Hold-Out` Kümesine Bakılmadan Seçildi)

- **Dixon-Coles Joint MLE & Basit Poisson-MLE:** `reg_lambda = 18.00`, `carry_weight = 1.00`, `time_decay_xi = 0.0035` (yarı ömür: `198 gün`), `market_blend_alpha = 0.00` (tamamen saf model).
- **Elo Derecelendirme Sistemi:** `k_factor = 16.0`, `home_advantage = 65.0 Elo`, `season_reversion = 0.28`.
- **Öğrenilen Lig İçi Korelasyon (`ρ`) ve İç Saha Avantajı (`γ`) Örnekleri (Son Sezon Sonu):** `T1`: `ρ=+0.1908`, `γ=+0.2103` | `E0`: `ρ=+0.0116`, `γ=+0.3042` | `SP1`: `ρ=-0.1643`, `γ=+0.2315` | `F1`: `ρ=-0.0206`, `γ=+0.2616`.

### 3.2. Dixon-Coles Joint MLE Seçim Kümesi Aşamalı Izgara Tablosu

| Arama Aşaması | `reg_lambda` | `carry_weight` | `time_decay_xi` | Seçim Maç | Seçim 1X2 RPS (↓) | Seçim 1X2 Log-Loss (↓) |
|---|---:|---:|---:|---:|---:|---:|
| Aşama 1 (reg_lambda) | `1.50` | `0.75` | `0.0015` | 12818 | `0.209673` | `1.019718` |
| Aşama 1 (reg_lambda) | `6.00` | `0.75` | `0.0015` | 12818 | `0.204964` | `0.999591` |
| Aşama 1 (reg_lambda) | `12.00` | `0.75` | `0.0015` | 12818 | `0.203429` | `0.993815` |
| Aşama 1 (reg_lambda) | `18.00` | `0.75` | `0.0015` | 12818 | `0.203118` | `0.992622` |
| Aşama 1 (reg_lambda) | `26.00` | `0.75` | `0.0015` | 12818 | `0.203317` | `0.993187` |
| Aşama 2 (carry_weight) | `18.00` | `0.00` | `0.0015` | 12818 | `0.209158` | `1.011135` |
| Aşama 2 (carry_weight) | `18.00` | `0.55` | `0.0015` | 12818 | `0.204203` | `0.996032` |
| Aşama 2 (carry_weight) | `18.00` | `0.75` | `0.0015` | 12818 | `0.203118` | `0.992622` |
| Aşama 2 (carry_weight) | `18.00` | `0.90` | `0.0015` | 12818 | `0.202656` | `0.991230` |
| Aşama 2 (carry_weight) | `18.00` | `1.00` | `0.0015` | 12818 | `0.202539` | `0.990997` |
| Aşama 3 (time_decay_xi) | `18.00` | `1.00` | `0.0000` | 12818 | `0.202682` | `0.991496` |
| Aşama 3 (time_decay_xi) | `18.00` | `1.00` | `0.0015` | 12818 | `0.202539` | `0.990997` |
| Aşama 3 (time_decay_xi) **(Kilitlenen)** | `18.00` | `1.00` | `0.0035` | 12818 | `0.202502` | `0.990829` |
| Aşama 3 (time_decay_xi) | `18.00` | `1.00` | `0.0060` | 12818 | `0.202676` | `0.991350` |

### 3.3. Elo Seçim Kümesi En İyi 6 Hiperparametre Adayı

| Sıra | `k_factor` | `home_advantage` | `season_reversion` | Seçim Maç | Seçim 1X2 RPS (↓) | Seçim 1X2 Log-Loss (↓) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 **(Kilitlenen)** | `16.0` | `65.0` | `0.28` | 12818 | `0.202662` | `0.990459` |
| 2 | `16.0` | `50.0` | `0.28` | 12818 | `0.202677` | `0.990467` |
| 3 | `16.0` | `65.0` | `0.18` | 12818 | `0.202843` | `0.991288` |
| 4 | `16.0` | `50.0` | `0.40` | 12818 | `0.202885` | `0.991092` |
| 5 | `16.0` | `50.0` | `0.18` | 12818 | `0.202907` | `0.991341` |
| 6 | `16.0` | `65.0` | `0.40` | 12818 | `0.202924` | `0.991153` |

## 4. Hiç Görülmemiş Hold-Out Test Kümesi (`2526, 2627`) Ana Karşılaştırma Tabloları (4 Lig Birleşik)

### 4.1. Pazar 1 — 1X2 Maç Sonucu (`RPS`, `Brier`, `Log-Loss`, `ECE`, `Top-1 İsabet`)

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 1809 | `0.22755` | `0.64510` | `1.06750` | %0.34 | %45.16 | 2.749 | 2.769 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 1809 | `0.21005` | `0.60866` | `1.01698` | %0.69 | %50.14 | 2.716 | 2.769 |
| 3. Elo Derecelendirme Sistemi | 1809 | `0.20417` | `0.59675` | `0.99908` | %1.54 | %51.52 | 2.749 | 2.769 |
| 4. Basit Poisson-MLE (ρ=0) | 1809 | `0.20382` | `0.59577` | `0.99720` | %1.31 | %51.13 | 2.741 | 2.769 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 1809 | `0.20391` | `0.59669` | `0.99935` | %1.14 | %50.36 | 2.742 | 2.769 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 1809 | `0.19628` | `0.57905` | `0.97182` | %0.71 | %53.23 | - | 2.769 |

### 4.2. Pazar 2 & Pazar 3 — Üst/Alt 2.5 Gol ve Karşılıklı Gol (`KG Var/Yok`)

| Yöntem / Kıyas Çizgisi | Üst 2.5 Maç | Üst 2.5 Brier (↓) | Üst 2.5 Log-Loss (↓) | Üst 2.5 İsabet (↑) | KG Var Maç | KG Var Brier (↓) | KG Var Log-Loss (↓) | KG Var İsabet (↑) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 1809 | `0.24928` | `0.69171` | %52.35 | 1809 | `0.24917` | `0.69151` | %54.06 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 1809 | `0.25319` | `0.70109` | %53.90 | 1809 | `0.25464` | `0.70320` | %51.35 |
| 3. Elo Derecelendirme Sistemi | 1809 | `0.24928` | `0.69171` | %52.35 | 1809 | `0.24979` | `0.69274` | %52.79 |
| 4. Basit Poisson-MLE (ρ=0) | 1809 | `0.24921` | `0.69205` | %54.56 | 1809 | `0.25258` | `0.69879` | %52.57 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 1809 | `0.24924` | `0.69219` | %54.78 | 1809 | `0.25155` | `0.69669` | %52.90 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 1809 | `0.23694` | `0.66639` | %59.15 | - | `-` | `-` | - |

### 4.3. Pazar 4 — 9 Yönlü İY/MS (`Lig Ortalaması Ampirik İY/MS Baz Çizgisine` Karşı)

| Yöntem / İY-MS Dağılım Kaynağı | İY/MS Maç | 9'lu İY/MS Brier (↓) | 9'lu İY/MS Log-Loss (↓) | İY/MS Top-1 İsabet (↑) | İY/MS Top-3 İsabet (↑) |
|---|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Ampirik İY/MS Baz Çizgisi (9-Sınıf Frekans) | 1809 | `0.83288` | `1.95024` | %28.30 | %59.09 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 1809 | `0.81751` | `1.91791` | %29.85 | %64.07 |
| 3. Elo Derecelendirme Sistemi | 1809 | `0.80685` | `1.88570` | %32.23 | %63.52 |
| 4. Basit Poisson-MLE (ρ=0) | 1809 | `0.80481` | `1.88156` | %31.40 | %64.34 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 1809 | `0.80556` | `1.88452` | %31.29 | %65.34 |

## 5. Türkiye Süper Lig (`T1`) 10+ Sezon (`3502` Gerçek Maç) Derinlemesine İnceleme

### 5.1. Süper Lig (`T1`) Hiç Görülmemiş Hold-Out Test Kümesi (`2526, 2627`) — 1X2 Tablosu

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 414 | `0.22961` | `0.64978` | `1.07386` | %1.08 | %43.72 | 2.819 | 2.746 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 414 | `0.20379` | `0.59692` | `0.99975` | %2.39 | %52.66 | 2.617 | 2.746 |
| 3. Elo Derecelendirme Sistemi | 414 | `0.20010` | `0.59125` | `0.98911` | %2.12 | %52.17 | 2.819 | 2.746 |
| 4. Basit Poisson-MLE (ρ=0) | 414 | `0.19780` | `0.58368` | `0.98177` | %0.76 | %51.45 | 2.629 | 2.746 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 414 | `0.19719` | `0.58133` | `0.97614` | %0.50 | %48.79 | 2.628 | 2.746 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 414 | `0.18760` | `0.56362` | `0.94791` | %0.79 | %55.80 | - | 2.746 |

### 5.2. Süper Lig (`T1`) Hold-Out (`2526, 2627`) — Üst/Alt 2.5 ve KG Var/Yok Tablosu

| Yöntem / Kıyas Çizgisi | Üst 2.5 Maç | Üst 2.5 Brier (↓) | Üst 2.5 Log-Loss (↓) | Üst 2.5 İsabet (↑) | KG Var Maç | KG Var Brier (↓) | KG Var Log-Loss (↓) | KG Var İsabet (↑) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 414 | `0.24813` | `0.68940` | %54.59 | 414 | `0.25100` | `0.69518` | %52.41 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 414 | `0.25086` | `0.69709` | %55.31 | 414 | `0.25694` | `0.70827` | %49.76 |
| 3. Elo Derecelendirme Sistemi | 414 | `0.24813` | `0.68941` | %54.59 | 414 | `0.25390` | `0.70102` | %49.76 |
| 4. Basit Poisson-MLE (ρ=0) | 414 | `0.24671` | `0.68710` | %55.31 | 414 | `0.25787` | `0.70930` | %49.52 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 414 | `0.24668` | `0.68706` | %56.04 | 414 | `0.25481` | `0.70301` | %50.24 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 414 | `0.23148` | `0.65543` | %61.11 | - | `-` | `-` | - |

### 5.3. Süper Lig (`T1`) Hold-Out (`2526, 2627`) — 9'lu İY/MS vs Ampirik Lig İY/MS Bazı

| Yöntem / İY-MS Dağılım Kaynağı | İY/MS Maç | 9'lu İY/MS Brier (↓) | 9'lu İY/MS Log-Loss (↓) | İY/MS Top-1 İsabet (↑) | İY/MS Top-3 İsabet (↑) |
|---|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Ampirik İY/MS Baz Çizgisi (9-Sınıf Frekans) | 414 | `0.82884` | `1.92905` | %28.50 | %59.90 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 414 | `0.80275` | `1.86700` | %31.64 | %64.01 |
| 3. Elo Derecelendirme Sistemi | 414 | `0.79687` | `1.84846` | %33.58 | %64.01 |
| 4. Basit Poisson-MLE (ρ=0) | 414 | `0.79167` | `1.83959` | %33.33 | %65.94 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 414 | `0.79163` | `1.83670` | %33.33 | %67.87 |

### 5.4. Süper Lig (`T1`) Seçim Kümesi (`1617, 1718, 1819, 1920, 2021, 2122, 2223, 2324, 2425`) ve Tüm 10+ Sezon Birleşik Özeti

**Süper Lig Seçim Kümesi (`1617, 1718, 1819, 1920, 2021, 2122, 2223, 2324, 2425`):**

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 3057 | `0.22847` | `0.64386` | `1.06556` | %0.09 | %45.53 | 2.771 | 2.833 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 3057 | `0.20983` | `0.60569` | `1.01403` | %0.64 | %50.93 | 2.724 | 2.833 |
| 3. Elo Derecelendirme Sistemi | 3057 | `0.20484` | `0.59446` | `0.99667` | %0.97 | %51.42 | 2.771 | 2.833 |
| 4. Basit Poisson-MLE (ρ=0) | 3057 | `0.20617` | `0.59723` | `1.00022` | %0.39 | %51.52 | 2.742 | 2.833 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 3057 | `0.20646` | `0.59876` | `1.00298` | %0.84 | %51.39 | 2.743 | 2.833 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 3027 | `0.19720` | `0.57828` | `0.97309` | %1.40 | %53.39 | - | 2.830 |

**Süper Lig Tüm Sezonlar Birleşik Walk-Forward (`1617, 1718, 1819, 1920, 2021, 2122, 2223, 2324, 2425, 2526, 2627`):**

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 3471 | `0.22861` | `0.64457` | `1.06655` | %0.21 | %45.32 | 2.776 | 2.823 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 3471 | `0.20911` | `0.60465` | `1.01232` | %0.85 | %51.14 | 2.711 | 2.823 |
| 3. Elo Derecelendirme Sistemi | 3471 | `0.20427` | `0.59408` | `0.99577` | %1.10 | %51.51 | 2.776 | 2.823 |
| 4. Basit Poisson-MLE (ρ=0) | 3471 | `0.20517` | `0.59562` | `0.99802` | %0.43 | %51.51 | 2.728 | 2.823 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 3471 | `0.20536` | `0.59668` | `0.99978` | %0.78 | %51.08 | 2.729 | 2.823 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 3441 | `0.19604` | `0.57651` | `0.97006` | %1.32 | %53.68 | - | 2.820 |

## 6. Lig Bazlı Hold-Out (`2526, 2627`) Kırılımı (`E0`, `SP1`, `F1`)

### Premier League (`E0`) — Hold-Out (`2526, 2627`)

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 490 | `0.22725` | `0.65382` | `1.08034` | %0.61 | %42.86 | 2.839 | 2.751 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 490 | `0.21502` | `0.62965` | `1.04513` | %1.16 | %47.75 | 2.740 | 2.751 |
| 3. Elo Derecelendirme Sistemi | 490 | `0.20980` | `0.61929` | `1.02936` | %3.14 | %48.57 | 2.839 | 2.751 |
| 4. Basit Poisson-MLE (ρ=0) | 490 | `0.21081` | `0.62194` | `1.03321` | %2.91 | %47.75 | 2.772 | 2.751 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 490 | `0.21137` | `0.62512` | `1.03996` | %2.41 | %46.94 | 2.775 | 2.751 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 490 | `0.20641` | `0.61197` | `1.01825` | %2.43 | %48.98 | - | 2.751 |

### La Liga (`SP1`) — Hold-Out (`2526, 2627`)

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 509 | `0.22490` | `0.63617` | `1.05499` | %1.66 | %47.74 | 2.624 | 2.741 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 509 | `0.20464` | `0.59052` | `0.99221` | %1.31 | %51.28 | 2.691 | 2.741 |
| 3. Elo Derecelendirme Sistemi | 509 | `0.20014` | `0.58096` | `0.98113` | %2.42 | %52.26 | 2.624 | 2.741 |
| 4. Basit Poisson-MLE (ρ=0) | 509 | `0.19765` | `0.57612` | `0.97061` | %1.59 | %53.24 | 2.715 | 2.741 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 509 | `0.19792` | `0.57755` | `0.97357` | %0.66 | %53.24 | 2.707 | 2.741 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 509 | `0.19126` | `0.56109` | `0.94845` | %1.36 | %54.62 | - | 2.741 |

### Ligue 1 (`F1`) — Hold-Out (`2526, 2627`)

| Yöntem / Kıyas Çizgisi | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | Ort. λ+μ | Gerçek Gol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Lig Ortalaması Sabit Baz | 396 | `0.22918` | `0.64088` | `1.06105` | %1.33 | %46.21 | 2.726 | 2.851 |
| 2. Eski Sezgisel Oran Modeli (Saf, α=0) | 396 | `0.21742` | `0.61830` | `1.03202` | %1.91 | %48.99 | 2.825 | 2.851 |
| 3. Elo Derecelendirme Sistemi | 396 | `0.20664` | `0.59490` | `0.99513` | %1.26 | %53.53 | 2.726 | 2.851 |
| 4. Basit Poisson-MLE (ρ=0) | 396 | `0.20939` | `0.60127` | `1.00296` | %1.29 | %52.27 | 2.852 | 2.851 |
| 5. Gerçek Dixon-Coles Joint MLE (Yeni Saf Model, α=0) | 396 | `0.20940` | `0.60218` | `1.00650` | %3.40 | %52.52 | 2.866 | 2.851 |
| 6. Saf Piyasa Kapanışı (Kıyas Referansı) | 396 | `0.19927` | `0.57753` | `0.96941` | %0.97 | %54.04 | - | 2.851 |

## 7. İlk 8 Hafta (`played < 8`) Sezonlar Arası Güç Taşıma (Carry-Over) Ablasyonu (`2526, 2627`)

| Kapsam | Seri / Sezon Başı Önsel Yapısı | İlk 8 Hafta Maç | 1X2 RPS (↓) | 1X2 Log-Loss (↓) | 1X2 Brier (↓) | Top-1 İsabet (↑) | Üst 2.5 Brier (↓) |
|---|---|---:|---:|---:|---:|---:|---:|
| 4 Lig Birleşik (T1+E0+SP1+F1) | DC-MLE Carry-Over Açık (w=1.00 + Terfi Alt %25) | 612 | `0.20260` | `1.00126` | `0.59745` | %49.02 | `0.24931` |
| 4 Lig Birleşik (T1+E0+SP1+F1) | DC-MLE Carry-Over Kapalı (prev_params=None) | 612 | `0.22282` | `1.06311` | `0.64118` | %45.91 | `0.25499` |
| 4 Lig Birleşik (T1+E0+SP1+F1) | Elo (Sezon Geri Çekmeli) | 612 | `0.20108` | `0.99179` | `0.59102` | %50.49 | `0.24966` |
| 4 Lig Birleşik (T1+E0+SP1+F1) | Eski Sezgisel Oran Modeli (Saf) | 612 | `0.21884` | `1.04650` | `0.62832` | %45.75 | `0.25747` |
| Süper Lig (T1) | DC-MLE Carry-Over Açık (w=1.00 + Terfi Alt %25) | 146 | `0.20604` | `0.99241` | `0.59504` | %45.89 | `0.25115` |
| Süper Lig (T1) | DC-MLE Carry-Over Kapalı (prev_params=None) | 146 | `0.22368` | `1.04741` | `0.63233` | %43.15 | `0.25225` |
| Süper Lig (T1) | Elo (Sezon Geri Çekmeli) | 146 | `0.21104` | `1.00926` | `0.60592` | %46.58 | `0.24896` |
| Süper Lig (T1) | Eski Sezgisel Oran Modeli (Saf) | 146 | `0.21222` | `1.01792` | `0.60917` | %50.00 | `0.25766` |

**İlk 8 Hafta (`played < 8`) Carry-Over Açık vs Kapalı Eşleştirilmiş %95 Bootstrap CI (`N=1000`):**

| Kapsam | Aday (`Yeni`) | Kıyas (`Baz`) | Maç | Ort. `ΔRPS` | `ΔRPS` %95 CI `[p2.5, p97.5]` | `p(RPS)` | Ort. `ΔLog-Loss` | `ΔLog-Loss` %95 CI `[p2.5, p97.5]` | `p(LL)` | %95 Anlamlı? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 4 Lig Birleşik (T1+E0+SP1+F1) | DC-MLE Carry-Over Açık (w=1.00 + Terfi Alt %25) | DC-MLE Carry-Over Kapalı (prev_params=None) | 612 | `-0.020224` | `[-0.028426, -0.012459]` | `< 0.001` | `-0.061848` | `[-0.087576, -0.038853]` | `< 0.001` | Evet (Aday Üstün) |
| Süper Lig (T1) | DC-MLE Carry-Over Açık (w=1.00 + Terfi Alt %25) | DC-MLE Carry-Over Kapalı (prev_params=None) | 146 | `-0.017640` | `[-0.034191, -0.000155]` | `0.044` | `-0.054998` | `[-0.105900, -0.001018]` | `0.042` | Evet (Aday Üstün) |

## 8. Eşleştirilmiş %95 Bootstrap Güven Aralıkları (`N=1000`, `seed=42`, Hold-Out `2526, 2627`)

### 8.1. 4 Ana Lig Birleşik Hold-Out (`T1 + E0 + SP1 + F1`)

| Kapsam | Aday (`Yeni`) | Kıyas (`Baz`) | Maç | Ort. `ΔRPS` | `ΔRPS` %95 CI `[p2.5, p97.5]` | `p(RPS)` | Ort. `ΔLog-Loss` | `ΔLog-Loss` %95 CI `[p2.5, p97.5]` | `p(LL)` | %95 Anlamlı? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 4 Lig Birleşik Hold-Out | Yeni DC-MLE (Saf, α=0) | Eski Sezgisel Oran Modeli (Saf) | 1809 | `-0.006143` | `[-0.009551, -0.002760]` | `< 0.001` | `-0.017634` | `[-0.028485, -0.006490]` | `0.002` | Evet (Aday Üstün) |
| 4 Lig Birleşik Hold-Out | Yeni DC-MLE (Saf, α=0) | Elo Derecelendirme Sistemi | 1809 | `-0.000258` | `[-0.002470, +0.002007]` | `0.832` | `+0.000266` | `[-0.008191, +0.008562]` | `0.936` | Hayır (`0` CI içinde) |
| 4 Lig Birleşik Hold-Out | Yeni DC-MLE (Saf, α=0) | Basit Poisson-MLE (ρ=0) | 1809 | `+0.000094` | `[-0.000317, +0.000522]` | `0.664` | `+0.002150` | `[-0.002021, +0.006595]` | `0.332` | Hayır (`0` CI içinde) |
| 4 Lig Birleşik Hold-Out | Yeni DC-MLE (Saf, α=0) | Lig Ortalaması Sabit Baz | 1809 | `-0.023637` | `[-0.029730, -0.017492]` | `< 0.001` | `-0.068152` | `[-0.086880, -0.049490]` | `< 0.001` | Evet (Aday Üstün) |
| 4 Lig Birleşik Hold-Out | Yeni DC-MLE (Saf, α=0) | Saf Piyasa Kapanışı (Referans) | 1809 | `+0.007629` | `[+0.004674, +0.010404]` | `< 0.001` | `+0.027529` | `[+0.017289, +0.037588]` | `< 0.001` | Evet (Baz/Piyasa Üstün) |

### 8.2. Türkiye Süper Lig (`T1`) Hold-Out

| Kapsam | Aday (`Yeni`) | Kıyas (`Baz`) | Maç | Ort. `ΔRPS` | `ΔRPS` %95 CI `[p2.5, p97.5]` | `p(RPS)` | Ort. `ΔLog-Loss` | `ΔLog-Loss` %95 CI `[p2.5, p97.5]` | `p(LL)` | %95 Anlamlı? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Süper Lig (T1) Hold-Out | Yeni DC-MLE (Saf, α=0) | Eski Sezgisel Oran Modeli (Saf) | 414 | `-0.006605` | `[-0.013576, +0.000488]` | `0.074` | `-0.023607` | `[-0.047245, +0.000562]` | `0.052` | Hayır (`0` CI içinde) |
| Süper Lig (T1) Hold-Out | Yeni DC-MLE (Saf, α=0) | Elo Derecelendirme Sistemi | 414 | `-0.002907` | `[-0.008722, +0.002922]` | `0.332` | `-0.012962` | `[-0.037843, +0.009543]` | `0.276` | Hayır (`0` CI içinde) |
| Süper Lig (T1) Hold-Out | Yeni DC-MLE (Saf, α=0) | Basit Poisson-MLE (ρ=0) | 414 | `-0.000610` | `[-0.001816, +0.000564]` | `0.332` | `-0.005623` | `[-0.017684, +0.005284]` | `0.354` | Hayır (`0` CI içinde) |
| Süper Lig (T1) Hold-Out | Yeni DC-MLE (Saf, α=0) | Lig Ortalaması Sabit Baz | 414 | `-0.032419` | `[-0.046427, -0.018469]` | `< 0.001` | `-0.097715` | `[-0.140676, -0.053862]` | `< 0.001` | Evet (Aday Üstün) |
| Süper Lig (T1) Hold-Out | Yeni DC-MLE (Saf, α=0) | Saf Piyasa Kapanışı (Referans) | 414 | `+0.009586` | `[+0.002650, +0.016241]` | `0.006` | `+0.028230` | `[+0.000438, +0.053334]` | `0.048` | Evet (Baz/Piyasa Üstün) |

## 9. Bilimsel Bulgular ve Dürüst Yorum

1. **Eski Sezgisel Oran Modeline Karşı Net İyileşme:** Gerçek Dixon-Coles Joint MLE + Sezon Taşıma (`α=0` saf model), hiç görülmemiş `2526, 2627` Hold-Out kümesinde (`n=1809` maç) eski rakip-düzeltmesiz sezgisel oran modeline kıyasla 1X2 RPS değerini `0.21005` -> **`0.20391`** (`-0.00614`), 1X2 Log-Loss değerini `1.01698` -> **`0.99935`** (`-0.01763`) ve 9'lu İY/MS Log-Loss değerini `1.91791` -> **`1.88452`** düzeyine iyileştirmiştir.
2. **Sabit Lig Bazı, Elo ve Basit Poisson-MLE (`ρ=0`) Karşılaştırması:** Hold-Out kümesinde sabit lig bazı RPS `0.22755`, Elo RPS `0.20417`, `ρ=0` Basit Poisson-MLE RPS `0.20382` ve tam Dixon-Coles Joint MLE RPS `0.20391` elde etmiştir. Tek parametreli Elo 1X2 sıralamasında çok güçlü bir sade kıyas çizgisi sunarken, ortak Dixon-Coles MLE doğrudan kalibre beklenen gol (`λ, μ`), düşük skor korelasyonu (`ρ`) ve marjinal tutarlı **9 yönlü İY/MS** olasılık matrisi üreterek ampirik lig İY/MS baz çizgisini (`1.95024` -> `1.88452` Log-Loss, Top-3 `%59.09` -> `%65.34`) açık farkla geride bırakmıştır.
3. **Sezon Başı İlk 8 Hafta (`played < 8`) Soğuk Başlangıç Sorununun Çözümü:** Yeni sezonun ilk 8 haftasında önceki sezonun takım güçlerini taşımayan (`prev_params=None`) model erken hafta gürültüsünden sert etkilenirken, sezonlar arası güç taşıma + terfi eden takımlar için alt %25 önselliği hem 4 lig genelinde hem de Süper Lig'de RPS ve Log-Loss metriklerini belirgin biçimde düşürmektedir (4 lig birleşik ilk 8 hafta `n=612`: Carry-Over Açık RPS `0.20260` vs Kapalı `0.22282`, `ΔRPS = -0.020224`, `%95 CI [-0.028426, -0.012459]`).
4. **Saf Piyasa Kapanışı Karşısında Tam Şeffaflık (`M_mkt` RPS `0.19628` vs Saf DC-MLE `0.20391`):** Yalnızca geçmiş maç skorlarıyla çalışan saf istatistiksel model; maç günü kadro, bahis hacmi, hava durumu, hakem ve anlık piyasa istihbaratını fiyatlayan keskin kapanış oranlarının gerisindedir (`ΔRPS = +0.00763`). **Saf istatistiksel model kapanış piyasasını geçmemektedir; piyasa karşısında istatistiksel üstünlük/avantaj iddiası yoktur, piyasa oranları üretimde yalnızca ayrı kıyas referansı olarak sunulur.**
