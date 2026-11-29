# GÖREV-20-REPAIR: Kalan 2 Canlı Mobil İY/MS Rozet Çelişkisinin ve `p_btts_yes` Null Güvenliğinin Onarımı

## 1. Bağımsız Denetim Bulguları (3 Gerçek Kusur)
GÖREV-20 bağımsız sıfır-güven denetiminde backend matematiği (`19/19` canlı maçta `0` çelişki), analiz metinleri ve `TrackRecordScreen` dürüst rozetleri doğrulandı; ancak canlı `bulletin.json` içindeki **`Celta Vigo vs Villarreal`** maçında (`MS 2`, skor `0-1`, `ht_ft_prediction: "2/2"` `%18.2`, ham `all_ht_ft_json[0]: "X/X"` `%22.6`) mobil arayüzde doğrudan görünen **2 gerçek UI çelişkisi** ve backend'de **1 savunmacı null açığı** yakalandı:

1. **BULGU 1 (KRİTİK CANLI UI ÇELİŞKİSİ) — `MatchCard` Aynı Satırda İki Zıt İY/MS Kodu Gösteriyor:**
   - Dosyalar: `mobile/lib/models/prediction_model.dart` (satır `609–661`) ve `mobile/lib/widgets/match_card.dart` (satır `242` ve `265`).
   - Mevcut davranış: Ana ekran maç kartında mavi rozet `compactHtFtBadge` (`İY 0-1 • İY/MS: 2/2`) basarken, hemen yanındaki turuncu rozet `bestHtFtBadge` -> `bestHtFt` (`allHtFt` ham maksimumu) okuduğu için **`İY/MS X/X %23`** basıyor! Kullanıcı aynı kartta aynı satırda hem `İY/MS: 2/2` hem de `İY/MS X/X %23` görüyor.
2. **BULGU 2 (KRİTİK CANLI UI ÇELİŞKİSİ) — `AnalysisSection` İY/MS Kartı Başlığında Zıt Kod Gösteriyor:**
   - Dosya: `mobile/lib/widgets/analysis_section.dart` (satır `94–156`).
   - Mevcut davranış: `"Kapsamlı Durum Değerlendirmesi & Neden Bu İY/MS?"` kartının üst rozetlerinde `subtitleBadge` **`İY/MS: 2/2`** ve yeşil rozet **`İY 0 - 1 • MS 0 - 1`** derken, hemen yanındaki mavi rozet `prediction!.topHtFt.first` okuduğu için **`X/X (%22.6)`** gösteriyor!
3. **BULGU 3 (SAVUNMACI NULL HATASI) — `engine/evaluator.py` Eksik `p_btts_yes` Değerini `0.0` Olarak Üretiyor:**
   - Dosya: `engine/evaluator.py` (satır `579–582`).
   - Mevcut davranış: Hem sonuçlanmış kayıtta hem defter kaydında `p_btts_yes` eksikse `0.0` atanıyor; bu da mobil `TrackRecordScreen` içindeki `item.pBttsYes != null` kontrolünü atlatıp eski kayıtlarda nötr `KG` yerine yanlışlıkla **`KG Yok`** yazdırır.

---

## 2. Minimal ve Kesin Onarım Kapsamı (Alt Ajan Delegasyonu)

### Ön Aşama (`graphify`)
- `graphify-out/` üzerinde `PredictionModel`, `MatchCard`, `AnalysisSection`, `ScoreProbabilityBar`, `HtFtProbabilityBar` ve `_format_recent_settled_item` düğümlerinin bağlantılarını kontrol et.

### 🤖 Alt Ajan 1: Backend Null-Güvenliği Onarımı (Backend Subagent)
- **Hedef Dosyalar:** `engine/evaluator.py`, `engine/tests/test_ledger_and_evaluator.py`
- **Yapılacaklar:**
  1. `engine/evaluator.py:_format_recent_settled_item` içinde `p_btts_yes: float | None = float(raw_btts) if raw_btts is not None else None` olarak düzelt (eksik veride `0.0` üretme).
  2. `engine/tests/test_ledger_and_evaluator.py` içine hem settled hem ledger kaydında `p_btts_yes` eksik olduğunda `recent_settled[0]["p_btts_yes"] is None` olduğunu doğrulayan kısa regresyon testi ekle.

### 🤖 Alt Ajan 2: Mobil İY/MS Rozet Tutarlılığı & Netlik Onarımı (Mobile Subagent)
- **Hedef Dosyalar:** `mobile/lib/models/prediction_model.dart`, `mobile/lib/widgets/match_card.dart`, `mobile/lib/widgets/analysis_section.dart`, `mobile/lib/widgets/score_probability_bar.dart`, `mobile/lib/screens/match_detail_screen.dart`, `mobile/test/widget_test.dart`
- **Yapılacaklar:**
  1. **`mobile/lib/models/prediction_model.dart`:**
     - `HtFtOption get selectedHtFt => htFtOptionFor(htFtPrediction);` getter'ını ekle.
     - `bestHtFt` (ham 9'lu maksimum) mevcut sözleşmesiyle korunurken; **`bestHtFtBadge` (ve `compactProbSummary`)** kullanıcıya gösterilen ana tercihle tutarlı olacak şekilde `selectedHtFt` üzerinden (`'İY/MS ${selectedHtFt.code} ${selectedHtFt.roundedPercentText}'`) üretilsin! (Böylece `htFtPrediction == bestHtFt.code` olan mevcut testlerin hiçbiri kırılmaz; ayrışan `Celta Vigo vs Villarreal` gibi maçlarda ise `MatchCard` turuncu rozeti **`İY/MS 2/2 %18`** gösterir, asla `İY/MS X/X %23` çelişkisi basmaz!)
  2. **`mobile/lib/widgets/analysis_section.dart`:**
     - Satır `100–105`'te `prediction!.topHtFt.first` yerine `final selected = prediction!.selectedHtFt;` kullan: rozet **`'${selected.code} (${selected.percentText})'`** (`2/2 (%18.2)`) göstersin!
  3. **`mobile/lib/widgets/score_probability_bar.dart` & `mobile/lib/screens/match_detail_screen.dart` (Minimal Netlik):**
     - `ScoreProbabilityBar`'a opsiyonel `String? selectedScore` parametresi ekle (`MatchDetailScreen` üzerinden `match.prediction.formattedScore` veya `'${predictedHomeScore}-${predictedAwayScore}'` geçir): eğer `topScores.first.score` ile `selectedScore` farklıysa başlık altına tek satır küçük gri not ekle: `'Ham 2B matris sırası • Ana skor ($selectedScore) 1X2 yönüyle uyumludur'`.
     - `HtFtProbabilityBar` içinde eğer `topHtFt.first.code` ile `effectiveHighlight` farklıysa başlık altına tek satır küçük gri not ekle: `'Ham olasılık sırası • Ana İY/MS ($effectiveHighlight) 1X2 yönüyle uyumludur'`.
  4. **Regresyon Widget Testi (`mobile/test/widget_test.dart` — Test 35):**
     - `Celta Vigo vs Villarreal` senaryosu (`pHome=0.329, pDraw=0.324, pAway=0.347`, `predicted_score=0-1`, `ht=0-1`, `ht_ft_prediction='2/2'`, `all_ht_ft[0]='X/X' (%22.6)`, `2/2 (%18.2)`, `top_scores[0]='1-1'`) için `360x800` dar ekranda:
       - `MatchCard` üzerinde **`İY 0-1 • İY/MS: 2/2`** ve **`İY/MS 2/2 %18`** göründüğünü, **`İY/MS X/X`** metninin **KESİNLİKLE OLMADIĞINI** doğrula.
       - `MatchDetailScreen` üzerinde `AnalysisSection` İY/MS kartında **`2/2 (%18.2)`** göründüğünü, başlık rozetlerinde **`X/X (%22.6)`** çelişkisinin **OLMADIĞINI** ve `0` `RenderFlex` taşmasıyla çizildiğini doğrula.

### 🤖 Alt Ajan 3: Kalite Kapısı, Push, CI & Hafif `arm64` APK Kurulumu (QA/Release Subagent)
- **Yapılacaklar:**
  1. `python -m mypy engine app.py` (`0` hata), `python -m ruff check engine app.py` (`0` hata), `python -m unittest discover -s engine/tests -v` (`0` hata).
  2. `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (`0` sorun) ve `flutter test` (`35/35` yeşil).
  3. Değişiklikleri `main` dalına push et, `ci.yml` koşusunu yeşil doğrula (canlı `bulletin.json` verisi zaten tutarlı, ancak `evaluator.py` değişikliği sonrası `ci.yml` tamamen yeşil olmalı).
  4. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) yeniden derle, bağlı fiziksel telefona (`adb install -r`) yükle ve `0` logcat hatasıyla açıldığını doğrula.

### Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm kanıtları `tasks/GOREV-20-REPAIR-RAPOR.md` dosyasına kaydet.
