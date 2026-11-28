# GÖREV-17 Walk-Forward Backtest v5: Sıcaklık Ölçekleme (Temperature Scaling), Aşırı-Uyum Kalkanlı Karne Geri Beslemesi ve Oyuncu Katkı Payı Duyarlılık Raporu

## 1. Yönetici Özeti ve Dürüst Mühendislik Kararı

Bu çalışma, **GÖREV-15** kapsamında kilitlenen saf istatistiksel **Dixon-Coles Ortak Maksimum Olabilirlik (`dc_mle_v4_pure`: `reg_lambda = 18.0`, `carry_weight = 1.0`, `time_decay_xi = 0.0035`, `market_blend_alpha = 0.0`)** modeli üzerine iki tamamlayıcı katmanın etkisini 11 sezonluk (`1617..2627`, toplam **14.748 gerçek maç**, ısınma sonrası **14.627 değerlendirilen tahmin**) çok ligli veri kümesinde sızıntısız olarak sınamaktadır:

1. **Sıcaklık Ölçekleme (`Temperature Scaling`, `T ∈ [0.80, 1.35]`) ve Karne Geri Beslemesi (`engine/calibration.py`):**
   - **Seçim Kümesi (`1617..2425`, 9 Sezon, `12.818` maç)** üzerinde 1X2 çok sınıflı Log-Loss fonksiyonunu minimize eden küresel sıcaklık **`T_hist = 1.0146`** olarak bulunmuştur (`T = 1.0` ile fark yalnızca `+0.0146`). Seçim kümesinin kendi içindeki sıkı kronolojik `%60 Eğitim / %40 Doğrulama` bölünmesinde doğrulama Log-Loss farkı `0.0000` (`0.9806 -> 0.9806`) çıkmış ve aşırı-uyum kalkanı (`ΔLog-Loss >= 0.002`) devreye girmiştir.
   - **Hiç Görülmemiş Hold-Out Kümesi (`2526 + 2627`, 4 Lig Birleşik `1.809` maç, 3 Büyük Avrupa Ligi `1.395` maç, Türkiye Süper Lig `414` maç)** üzerinde `T = 1.0000` ile `T_hist = 1.0146` karşılaştırıldığında:
     * **4 Lig Birleşik (`1.809` maç):** `1X2 Log-Loss` `0.99935 -> 0.99917` (`ΔLog-Loss = -0.000176`, `%95 Bootstrap CI: [-0.000482, +0.000122]`, `p = 0.246` — **istatistiksel olarak anlamsız** ve `0.002` aktivasyon eşiğinin çok altında).
     * **3 Büyük Avrupa Ligi (`E0 + SP1 + F1`, `1.395` maç):** `1X2 Log-Loss` `1.00624 -> 1.00595` (`ΔLog-Loss = -0.000283`, `%95 Bootstrap CI: [-0.000614, +0.000064]`, `p = 0.116` — **istatistiksel olarak anlamsız**).
     * **Türkiye Süper Lig (`T1`, `414` maç):** Saf DC-MLE v4 halihazırda **`ECE = %0.50`** ile mükemmele yakın kalibredir; küresel `T_hist = 1.0146` uygulamak `T1` Hold-Out Log-Loss değerini `0.97614 -> 0.97633` (`ΔLog-Loss = +0.000185`, `p = 0.552`) ile hafifçe kötüleştirmektedir.
   - **Üretim Kararı (`HISTORICAL_PRIOR_TEMPERATURE = 1.0`):** Hold-Out verisine bakarak geriye dönük parametre uydurmak kesinlikle reddedilmiştir. DC-MLE v4 modelinin L2 düzenlileştirme (`reg_lambda = 18.0`) ve üstel zaman sönümü (`xi = 0.0035`) sayesinde tarihsel gol verisinde zaten `T ≈ 1.00` dengesinde olduğu kanıtlandığından **`HISTORICAL_PRIOR_TEMPERATURE = 1.0`** nötr olarak kilitlenmiştir. Canlı üretimde ise `settled_results.jsonl` defterinde **`>= 30` sonuçlanmış maç** biriktiğinde `resolve_calibration_state` her bülten üretiminde kronolojik doğrulama yaparak **yalnızca gerçek canlı veri kayması (`ΔLog-Loss >= 0.002`) kanıtlandığında** adaptif `T` katsayısını devreye alır.
2. **Yıldız vs Yedek Oyuncu Katkı Ağırlıklı Sakatlık Duyarlılığı:**
   - Sabit `ImpactLevel.HIGH` cezasının 3. yedek forvet sakatlığında bile dengeli bir maçta ev sahibi kazanma olasılığını **`-6.21 puan`** düşürüp İY/MS favorisini yapay olarak `1/1 -> 2/2` tersine çevirdiği; buna karşın oyuncu önem skoru (`importance_score ∈ [0.10, 1.00]`) ile 3. yedek forvet etkisinin **`-0.73 puan`** ile sınırlandığı (**8.5 kat gürültü bastırma**), yıldız forvet (`importance = 0.95`, **`-5.89 puan`**) ve as kaleci (`importance = 0.95`, **`-5.27 puan`**) eksikliklerinde ise gerçek taktiksel etkinin korunduğu sayısal olarak gösterilmiştir.

---

## 2. Matematiksel Çerçeve ve Aşırı-Uyum (Overfit) Kalkanı

### 2.1. Log-Olasılık Sıcaklık Ölçekleme ve 9'lu İY/MS Marjinal Tutarlılığı

Ham model olasılık üçlüsü $\mathbf{p} = (p_1, p_X, p_2)$ için sıcaklık parametresi $T \in [0.80, 1.35]$ altında ölçeklenmiş olasılıklar:

$$w_i(T) = \max(\varepsilon, p_i)^{1 / T} = \exp\left(\frac{\ln \max(\varepsilon, p_i)}{T}\right), \qquad \tilde{p}_i(T) = \frac{w_i(T)}{w_1(T) + w_X(T) + w_2(T)}, \quad i \in \{1, X, 2\}$$

Burada $\varepsilon = 10^{-12}$ sayısal kararlılık alt sınırıdır. Negatif log-olabilirlik (çok sınıflı Log-Loss), $\beta = 1/T$ ters sıcaklık parametresine göre kesin dışbükeydir (strictly convex); dolayısıyla $[0.80, 1.35]$ kapalı aralığında tekil bir küresel minimuma sahiptir:
- **$T > 1.0$:** Olasılık dağılımının Shannon entropisini artırır; aşırı özgüvenli favori tahminlerini $(1/3, 1/3, 1/3)$ merkezine doğru yumuşatır.
- **$T < 1.0$:** Entropiyi azaltır; aşırı temkinli dağılımları baskın sonuca doğru keskinleştirir.
- **$T = 1.0$:** Birim dönüşümdür ($\tilde{\mathbf{p}}(1.0) = \mathbf{p}$); mevcut DC-MLE çıktılarını virgülden sonraki son basamağa kadar değiştirmez.

**9 Yönlü İY/MS Marjinal Tutarlılık Garantisi (`rescale_ht_ft_marginals`):**
1X2 tam saha olasılıkları $10.000$ baz puana (`bp_1 + bp_X + bp_2 = 10000`) en büyük kalan yöntemiyle yuvarlandıktan sonra, her maç sonu grubu $g \in \{1, X, 2\}$ içindeki koşullu ilk yarı dağılımı $(P(\text{İY}=1 \mid \text{MS}=g), P(\text{İY}=X \mid \text{MS}=g), P(\text{İY}=2 \mid \text{MS}=g))$ korunarak grup toplamı tam $\text{bp}_g$ olacak biçimde yeniden ölçeklenir. Böylece her $T$ değerinde:

$$\sum_{h \in \{1,X,2\}} \tilde{P}(h/g) = \tilde{p}_g \quad (\forall g \in \{1, X, 2\}) \qquad \text{ve} \qquad \sum_{c \in \text{İY/MS}_9} \tilde{P}(c) = 1.0000$$

eşitlikleri sıfır yuvarlama kaymasıyla sağlanır.

### 2.2. Çift Katmanlı Aşırı-Uyum Kalkanı (`fit_temperature_from_records` & `resolve_calibration_state`)

1. **Minimum Örneklem Kalkanı (`n < 30`):** Canlı `settled_results.jsonl` içinde tekilleştirilmiş (`match_key` bazında) sonuçlanmış maç sayısı `30` altında kaldığında örneklem gürültüsüne uydurma yapılmaz (`temperature = 1.0`, `active = False`, `source = "neutral"`).
2. **Sıkı Kronolojik Doğrulama ve İyileşme Eşiği (`n >= 30` ve `ΔLog-Loss >= 0.002`):** Kayıtlar `kickoff_utc` zaman damgasına göre sıkı kronolojik sıralanır; ilk `%60` eğitim diliminde (`0.005` ızgara + `32` adım altın oran araması, tolerans `< 10^{-7}`) bulunan aday `best_t`, **hiç görülmemiş son `%40` zaman-dışı doğrulama diliminde** sınanır. Doğrulama diliminde `LogLoss(1.0) - LogLoss(best_t) >= 0.002` sağlanmadıkça model `temperature = 1.0, active = False, source = "live_ledger_neutral_locked"` durumunda kilitli kalır; doğrulama metrikleri (`log_loss_before`, `log_loss_after`, `log_loss_improvement`) şeffaflık için JSON şemasında yine de yayınlanır.

---

## 3. Seçim Kümesi (`1617..2425`, `12.818` Maç) Sıcaklık Analizi

### 3.1. Seçim Kümesi Sıcaklık Izgarası (`4 Lig Birleşik`, `12.818` Maç)

| Sıcaklık (`T`) | Maç | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 Log-Loss (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) |
|---:|---:|---:|---:|---:|---:|---:|
| `0.80` | 12818 | `0.20360` | `0.59319` | `0.99708` | %2.27 | %52.47 |
| `0.85` | 12818 | `0.20304` | `0.59175` | `0.99413` | %1.56 | %52.47 |
| `0.90` | 12818 | `0.20269` | `0.59086` | `0.99226` | %1.10 | %52.47 |
| `0.95` | 12818 | `0.20253` | `0.59041` | `0.99123` | %0.74 | %52.47 |
| `0.98` | 12818 | `0.20250` | `0.59032` | `0.99092` | %0.68 | %52.47 |
| **`1.00` (Baz DC-MLE v4)** | **12818** | **`0.20250`** | **`0.59031`** | **`0.99083`** | **%0.63** | **%52.47** |
| **`1.0146` (`T_hist` Optimum)** | **12818** | **`0.20252`** | **`0.59034`** | **`0.99081`** | **%0.66** | **%52.46** |
| `1.02` | 12818 | `0.20253` | `0.59035` | `0.99081` | %0.68 | %52.47 |
| `1.05` (`1.04..1.06` bandı) | 12818 | `0.20260` | `0.59050` | `0.99093` | %0.80 | %52.46 |
| `1.10` | 12818 | `0.20277` | `0.59089` | `0.99137` | %1.28 | %52.47 |
| `1.15` | 12818 | `0.20303` | `0.59145` | `0.99212` | %1.71 | %52.47 |
| `1.20` | 12818 | `0.20334` | `0.59216` | `0.99308` | %2.07 | %52.47 |
| `1.35` | 12818 | `0.20449` | `0.59481` | `0.99678` | %2.94 | %52.47 |

### 3.2. Lig Bazında Seçim Kümesi Optimumları ve Kronolojik Kalkan Testi

| Lig Kodu | Lig Adı | Seçim Maç (`1617..2425`) | Tüm Dilim `T_hist` | Kronolojik Doğrulama `LL(1.0)` | Kronolojik Doğrulama `LL(T_train)` | Doğrulama `ΔLL` | Kalkan Kararı (`source`) |
|---|---|---:|---:|---:|---:|---:|---|
| `T1` | Süper Lig | 3057 | `1.0062` | `0.9728` | `0.9751` | `-0.0024` | `live_ledger_neutral_locked` (`T=1.0`) |
| `E0` | Premier League | 3390 | `1.0071` | `0.9649` | `0.9652` | `-0.0003` | `live_ledger_neutral_locked` (`T=1.0`) |
| `SP1` | La Liga | 3230 | `0.9733` | `0.9853` | `0.9857` | `-0.0004` | `live_ledger_neutral_locked` (`T=1.0`) |
| `F1` | Ligue 1 | 3141 | `1.0769` | `1.0006` | `1.0003` | `+0.0002` | `live_ledger_neutral_locked` (`T=1.0`) |
| **TOPLAM** | **4 Lig Birleşik** | **12818** | **`1.0146`** | **`0.9806`** | **`0.9806`** | **`0.0000`** | **`live_ledger_neutral_locked` (`T=1.0`)** |

**Bulgular:**
- Seçim kümesindeki `12.818` maçın tamamında `T = 1.00`, hem `RPS` (`0.20250`), hem `Brier` (`0.59031`), hem de `ECE` (`%0.63`) açısından bizzat küresel minimumdadır.
- Kısıtsız Log-Loss minimumu olan `T_hist = 1.0146`, Log-Loss değerini yalnızca `0.00002` (`0.99083 -> 0.99081`, `%95 CI: [-0.000129, +0.000096]`, `p = 0.762`) oynatmaktadır.

---

## 4. Hiç Görülmemiş Hold-Out Kümesi (`2526 + 2627`) Değerlendirmesi ve Bootstrap Güven Aralıkları

### 4.1. Hold-Out Ana Karşılaştırma Tablosu (`T = 1.0000` vs `T_hist = 1.0146` vs Canlı Rolling Geri Besleme)

| Veri Dilimi | Yöntem / Kalibrasyon Modu | Maç | 1X2 Log-Loss (↓) | 1X2 RPS (↓) | 1X2 Brier (↓) | 1X2 ECE (↓) | Top-1 İsabet (↑) | 9'lu İY/MS Log-Loss (↓) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **4 Lig Birleşik (`2526+2627`)** | Baz (`T = 1.0000`) | 1809 | `0.99935` | `0.20391` | `0.59669` | %1.14 | %50.36 | `1.88452` |
| **4 Lig Birleşik (`2526+2627`)** | Statik Tarihsel (`T_hist = 1.0146`) | 1809 | `0.99917` | `0.20388` | `0.59659` | %0.96 | %50.36 | `1.88437` |
| **4 Lig Birleşik (`2526+2627`)** | Günlük Rolling Geri Besleme (`n>=30`, Kalkanlı) | 1809 | `0.99977` | `0.20406` | `0.59699` | %1.17 | %50.36 | `1.88494` |
| **3 Büyük Lig (`E0+SP1+F1`)** | Baz (`T = 1.0000`) | 1395 | `1.00624` | `0.20591` | `0.60125` | %1.50 | %50.82 | `1.89871` |
| **3 Büyük Lig (`E0+SP1+F1`)** | Statik Tarihsel (`T_hist = 1.0146`) | 1395 | `1.00595` | `0.20584` | `0.60107` | %1.13 | %50.82 | `1.89846` |
| **Süper Lig (`T1`)** | Baz (`T = 1.0000`) | 414 | **`0.97614`** | **`0.19719`** | **`0.58133`** | **%0.50** | %48.79 | **`1.83670`** |
| **Süper Lig (`T1`)** | Statik Tarihsel (`T_hist = 1.0146`) | 414 | `0.97633` | `0.19726` | `0.58150` | %0.60 | %48.79 | `1.83689` |
| Premier League (`E0`) | Baz (`T = 1.0000`) | 490 | `1.03996` | `0.21137` | `0.62512` | %2.41 | %46.94 | `1.92715` |
| Premier League (`E0`) | Statik Tarihsel (`T_hist = 1.0146`) | 490 | `1.03943` | `0.21125` | `0.62478` | %2.15 | %46.94 | `1.92665` |
| La Liga (`SP1`) | Baz (`T = 1.0000`) | 509 | `0.97357` | `0.19792` | `0.57755` | %0.66 | %53.24 | `1.89809` |
| La Liga (`SP1`) | Statik Tarihsel (`T_hist = 1.0146`) | 509 | `0.97375` | `0.19795` | `0.57767` | %0.86 | %53.24 | `1.89829` |
| Ligue 1 (`F1`) | Baz (`T = 1.0000`) | 396 | `1.00650` | `0.20940` | `0.60218` | %3.40 | %52.53 | `1.86432` |
| Ligue 1 (`F1`) | Statik Tarihsel (`T_hist = 1.0146`) | 396 | `1.00593` | `0.20929` | `0.60181` | %2.89 | %52.53 | `1.86380` |

### 4.2. %95 Eşleştirilmiş Bootstrap Güven Aralıkları (`1.000` Yeniden Örnekleme, `seed = 42`)

Not: Negatif `Δ` değerleri aday modelin (`T_hist = 1.0146` veya Rolling Geri Besleme) baz modele (`T = 1.0000`) göre hatayı düşürdüğünü gösterir.

| Hold-Out Dilimi | Eşleşen Maç | Ortalama `ΔLog-Loss` | `%95 CI` (`ΔLog-Loss`) | `p` (`ΔLL`) | Ortalama `ΔRPS` | `%95 CI` (`ΔRPS`) | `p` (`ΔRPS`) | `%95` Anlamlı? |
|---|---:|---:|---|---:|---:|---|---:|---|
| **4 Lig Birleşik (`T_hist` vs `1.0`)** | 1809 | `-0.000176` | `[-0.000482, +0.000122]` | `0.2460` | `-0.000034` | `[-0.000113, +0.000046]` | `0.4040` | Hayır |
| **3 Büyük Lig (`E0+SP1+F1`, `T_hist` vs `1.0`)** | 1395 | `-0.000283` | `[-0.000614, +0.000064]` | `0.1160` | `-0.000065` | `[-0.000152, +0.000024]` | `0.1760` | Hayır |
| **Süper Lig (`T1`, `T_hist` vs `1.0`)** | 414 | `+0.000185` | `[-0.000428, +0.000772]` | `0.5520` | `+0.000071` | `[-0.000091, +0.000222]` | `0.3520` | Hayır |
| Premier League (`E0`, `T_hist` vs `1.0`) | 490 | `-0.000527` | `[-0.001052, -0.000014]` | `0.0440` | `-0.000120` | `[-0.000260, +0.000021]` | `0.1060` | Yalnızca `E0` LL |
| La Liga (`SP1`, `T_hist` vs `1.0`) | 509 | `+0.000175` | `[-0.000340, +0.000650]` | `0.4420` | `+0.000028` | `[-0.000107, +0.000158]` | `0.6480` | Hayır |
| Ligue 1 (`F1`, `T_hist` vs `1.0`) | 396 | `-0.000568` | `[-0.001342, +0.000083]` | `0.0960` | `-0.000118` | `[-0.000313, +0.000055]` | `0.1900` | Hayır |
| **4 Lig Birleşik (Rolling Canlı Kalkan vs `1.0`)** | 1809 | `+0.000423` | `[-0.000572, +0.001466]` | `0.4420` | `+0.000150` | `[-0.000132, +0.000431]` | `0.3200` | Hayır |

### 4.3. Hold-Out 5 Dilimli Kalibrasyon Tablosu (`4 Lig Birleşik` ve `Süper Lig T1`, `T = 1.0000`)

| Olasılık Dilimi | 4 Lig Örneklem (`3×1809`) | 4 Lig Tahmin Ort. | 4 Lig Gerçekleşen | 4 Lig Mutlak Sapma | Süper Lig Örneklem (`3×414`) | Süper Lig Tahmin Ort. | Süper Lig Gerçekleşen | Süper Lig Mutlak Sapma |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `[0.0, 0.2)` | 1024 | %14.47 | %16.99 | %2.52 | 233 | %13.97 | %13.73 | **%0.23** |
| `[0.2, 0.4)` | 2923 | %28.96 | %28.67 | **%0.29** | 693 | %29.97 | %29.73 | **%0.24** |
| `[0.4, 0.6)` | 1030 | %48.51 | %48.45 | **%0.06** | 223 | %48.43 | %49.78 | %1.35 |
| `[0.6, 0.8)` | 393 | %67.87 | %62.34 | %5.53 | 86 | %69.63 | %68.60 | **%1.03** |
| `[0.8, 1.0]` | 57 | %84.20 | %92.98 | %8.79 | 7 | %84.19 | %85.71 | %1.52 |

### 4.4. Neden `HISTORICAL_PRIOR_TEMPERATURE = 1.0` Olarak Kilitlendi?

1. **DC-MLE v4 İçsel Düzenlileştirme Dengesi:** `fit_dixon_coles_mle` içindeki `reg_lambda = 18.0` cezası, takım hücum/savunma log-katsayılarını ($\alpha_i, \beta_i$) zaten sıfıra doğru büzerek (shrinkage) klasik düzenlileştirmesiz Poisson modellerindeki aşırı özgüveni kökünden engellemektedir. Bu nedenle 12.818 maçlık Seçim kümesinde `T_hist = 1.0146` çıkmış ve `T = 1.0` ile istatistiksel fark oluşmamıştır.
2. **Süper Lig ve La Liga Koruması:** Hold-Out döneminde `T1` (`ECE = %0.50`) ve `SP1` (`ECE = %0.66`) liglerinde sabit bir `T > 1.0` yumuşatması uygulamak kalibrasyonu iyileştirmek yerine hafifçe bozmaktadır; buna karşılık `E0` (`[0.6, 0.8)` diliminde `%66.68` tahmin vs `%55.91` gerçekleşme) ve `F1` sezon içi sürpriz dalgalarında `T > 1.0` fayda üretmektedir.
3. **Canlı Üretimde Neden Geri Besleme Modülü Kritik?** Tarihsel CSV backtest yalnızca gol verisini içerirken, canlı üretim hattı (`PredictionService`) bunun üzerine **canlı sakatlık/ceza çarpanlarını** ve **xG/SoT baskı metriklerini** eklemektedir. Canlı defterde (`settled_results.jsonl`) `>= 30` maç biriktiğinde `resolve_calibration_state` bu birleşik canlı hattın gerçek Log-Loss davranışını izler:
   - Gürültülü dönemlerde (Hold-Out simülasyonundaki `236` maç gününün `205` gününde, yani **`%86.9`** oranında) aşırı-uyum kalkanı `T = 1.0` (`live_ledger_neutral_locked`) kilidini korur.
   - Sistematik aşırı özgüven veya aşırı temkinlilik oluştuğunda (`ΔLog-Loss >= 0.002`) ise müdahale gerektirmeden `live_ledger_feedback` moduna geçerek tahminleri otomatik dengeler.

---

## 5. Yıldız vs Yedek Oyuncu Katkı Ağırlıklı Sakatlık Duyarlılık Analizi

Eski mimaride kadroda yer alan herhangi bir forvet veya kaleci `ImpactLevel.HIGH` olarak işaretlendiğinde, oyuncunun sezon boyu 2.400 dakika oynamış gol kralı mı yoksa 25 dakika süre almış 3. yedek mi olduğuna bakılmaksızın aynı sabit ceza (`FW HIGH: -%16.0 hücum`, `GK HIGH: +%22.0 savunma zaafiyeti`) uygulanmaktaydı. Yeni `importance_score ∈ [0.10, 1.00]` ağırlıklandırmasının üç farklı maç güç dengesindeki (`ρ = -0.10` Dixon-Coles matrisi altında) somut etkisi aşağıda belgelenmiştir:

### 5.1. Maç Güç Dengelerine Göre `λ / μ`, `1X2` ve `İY/MS` Sapma Tablosu

| Maç Senaryosu | Sakatlık Durumu / Oyuncu Rolü | Beklenen Gol (`λ - μ`) | `P(1)` | `P(X)` | `P(2)` | Favori `ΔP` | Top-1 İY/MS | 9'lu İY/MS Toplam |
|---|---|---|---:|---:|---:|---:|---:|---:|
| **1. Dengeli Maç (Ev Eksik)** | Tam Kadro (Referans) | `1.4500 - 1.2500` | %40.55 | %28.10 | %31.35 | `0.00 puan` | `1/1` | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | Sabit Eski Ceza (`FW HIGH`, Ayrımsız) | `1.2180 - 1.2500` | %34.34 | %29.79 | %35.87 | **`-6.21 puan`** | **`2/2` (Ters Döndü)** | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | Yıldız Forvet (`FW, importance=0.95`) | `1.2296 - 1.2500` | %34.66 | %29.71 | %35.63 | **`-5.89 puan`** | `2/2` | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | İlk 11 Orta Saha (`MID, importance=0.75`) | `1.3630 - 1.3156` | %36.90 | %28.39 | %34.71 | `-3.65 puan` | `1/1` | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | Rotasyon Forvet (`FW, importance=0.40`) | `1.3572 - 1.2500` | %38.10 | %28.81 | %33.09 | `-2.45 puan` | `1/1` | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | **3. Yedek Forvet (`FW, importance=0.12`)** | `1.4222 - 1.2500` | **%39.82** | %28.32 | %31.86 | **`-0.73 puan`** | **`1/1` (Korundu)** | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | As Kaleci (`GK, importance=0.95`) | `1.4500 - 1.5112` | %35.28 | %26.74 | %37.98 | **`-5.27 puan`** | `2/2` | `1.0000` |
| **1. Dengeli Maç (Ev Eksik)** | **3. Yedek Kaleci (`GK, importance=0.12`)** | `1.4500 - 1.2830` | **%39.85** | %27.95 | %32.20 | **`-0.70 puan`** | **`1/1` (Korundu)** | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | Tam Kadro (Referans) | `2.1500 - 0.8500` | %66.29 | %21.00 | %12.71 | `0.00 puan` | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | Sabit Eski Ceza (`FW HIGH`, Ayrımsız) | `1.8060 - 0.8500` | %58.92 | %24.88 | %16.20 | `-7.37 puan` | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | Yıldız Forvet (`FW, importance=0.95`) | `1.8232 - 0.8500` | %59.32 | %24.67 | %16.01 | **`-6.97 puan`** | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | İlk 11 Orta Saha (`MID, importance=0.75`) | `2.0210 - 0.8946` | %62.57 | %22.59 | %14.84 | `-3.72 puan` | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | Rotasyon Forvet (`FW, importance=0.40`) | `2.0124 - 0.8500` | %63.48 | %22.51 | %14.01 | `-2.81 puan` | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | **3. Yedek Forvet (`FW, importance=0.12`)** | `2.1087 - 0.8500` | **%65.46** | %21.45 | %13.09 | **`-0.83 puan`** | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | As Kaleci (`GK, importance=0.95`) | `2.1500 - 1.0276` | %62.08 | %21.74 | %16.18 | `-4.21 puan` | `1/1` | `1.0000` |
| **2. Ev Favori (Ev Eksik)** | **3. Yedek Kaleci (`GK, importance=0.12`)** | `2.1500 - 0.8724` | **%65.75** | %21.11 | %13.14 | **`-0.54 puan`** | `1/1` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | Tam Kadro (Referans) | `1.0000 - 1.8500` | %19.06 | %24.72 | %56.22 | `0.00 puan` | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | Sabit Eski Ceza (`FW HIGH`, Ayrımsız) | `1.0000 - 1.5540` | %23.16 | %27.87 | %48.97 | `-7.25 puan` | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | Yıldız Forvet (`FW, importance=0.95`) | `1.0000 - 1.5688` | %22.93 | %27.71 | %49.36 | **`-6.86 puan`** | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | İlk 11 Orta Saha (`MID, importance=0.75`) | `1.0525 - 1.7390` | %21.75 | %25.91 | %52.34 | `-3.88 puan` | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | Rotasyon Forvet (`FW, importance=0.40`) | `1.0000 - 1.7316` | %20.61 | %25.97 | %53.42 | `-2.80 puan` | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | **3. Yedek Forvet (`FW, importance=0.12`)** | `1.0000 - 1.8145` | %19.51 | %25.09 | **%55.40** | **`-0.82 puan`** | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | As Kaleci (`GK, importance=0.95`) | `1.2090 - 1.8500` | %23.82 | %24.84 | %51.34 | `-4.88 puan` | `2/2` | `1.0000` |
| **3. Dep. Favori (Dep. Eksik)** | **3. Yedek Kaleci (`GK, importance=0.12`)** | `1.0264 - 1.8500` | %19.66 | %24.76 | **%55.58** | **`-0.64 puan`** | `2/2` | `1.0000` |

### 5.2. Duyarlılık Analizi Çıkarımları

- **Sahte Favori Değişiminin Önlenmesi:** Dengeli maçta (`1.45 - 1.25`) 3. yedek forvetin sakatlığı eski sabit modelde ev sahibinin kazanma şansını `%40.55 -> %34.34` düzeyine indirip maçın hem 1X2 hem de İY/MS (`1/1 -> 2/2`) favorisini yanlış biçimde deplasmana devrederken; katkı ağırlıklı modelde (`importance = 0.12`) ev sahibi `%39.82` ve `1/1` favoriliğini korur.
- **Ayırt Edicilik Oranı (`> 8×`):** Üç senaryonun tamamında yıldız forvet (`importance = 0.95`) ile 3. yedek forvet (`importance = 0.12`) arasındaki olasılık etkisi oranı **`8.1× – 8.4×`** bandındadır (`-5.89 / -0.73 = 8.07×`, `-6.97 / -0.83 = 8.40×`, `-6.86 / -0.82 = 8.37×`). Birden fazla yedek oyuncunun kadro dışı kaldığı kupa sonrası veya geniş rotasyon haftalarında uç olasılık sapmaları bu sayede tamamen dengelenmiştir.

---

## 6. Üretim Veri Sözleşmesi (`calibration` Şeması)

Hem `track_record.json["calibration"]`, hem `CycleResult.calibration` (ve `bulletin.json["calibration"]`), hem de mobil `TrackRecordScreen` aşağıdaki deterministik sözleşmeyi paylaşmaktadır:

```json
{
  "temperature": 1.0,
  "active": false,
  "source": "neutral",
  "settled_matches_used": 0,
  "min_samples_required": 30,
  "improvement_threshold": 0.002,
  "log_loss_before": null,
  "log_loss_after": null,
  "log_loss_improvement": null
}
```

- `source = "neutral"`: `settled_matches_used < 30` ve `HISTORICAL_PRIOR_TEMPERATURE == 1.0` (`active = false`, `temperature = 1.0`).
- `source = "historical_prior"`: `settled_matches_used < 30` ve `historical_prior_temp != 1.0` (`active = true`).
- `source = "live_ledger_neutral_locked"`: `settled_matches_used >= 30`, ancak son `%40` kronolojik doğrulama diliminde `log_loss_improvement < 0.002` olduğu için aşırı-uyum kalkanı `temperature = 1.0` kilitledi (`log_loss_before` ve `log_loss_after` gerçek doğrulama değerlerini taşır).
- `source = "live_ledger_feedback"`: `settled_matches_used >= 30` ve kronolojik doğrulamada `log_loss_improvement >= 0.002` kanıtlandı (`active = true`, `temperature = fitted_T`).
