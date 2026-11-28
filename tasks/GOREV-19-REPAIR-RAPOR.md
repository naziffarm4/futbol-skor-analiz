# GÖREV-19-REPAIR Kapanış Raporu: Sözlük Matematik/Türkçe Hataları ve Karne Ekranı 5 UX Çelişkisi Düzeltmesi

Tarih: 2026-11-29 · Şartname: `tasks/GOREV-19-REPAIR.md` · Kod Commit: `e92e49f` · CI Run: `46189563723`

---

## 1. Uygulanan Düzeltmeler

### A. `mobile/lib/config/glossary.dart` (1 Kritik Matematik Hatası + 9 Türkçe Düzeltmesi)
1. **`TEMP` (`T — Kalibrasyon Sıcaklığı`):**
   - `engine/calibration.py:89-96` içindeki $w_i = p_i^{1/T}$ formülüyle birebir uyumlu hale getirildi:
     - `T = 1.00` nötrdür;
     - `T > 1.00` aşırı özgüveni **yumuşatır** (`T = 1.10` iken `%60 → ~%57`'ye iner);
     - `T < 1.00` temkinliliği giderip olasılıkları **keskinleştirir** (`T = 0.90` iken `%60 → ~%63`'e çıkar).
2. **`MBS`:** Yanlış *"baraj puanı"* ifadesi kaldırıldı → Türkiye İddaa kuralına uygun şekilde **"en az 3 farklı maç içermesi gerekir"** ve kupondaki en az maç sayısı tanımı yazıldı.
3. **`CLARITY`:** Uydurma `"karo"` kelimesi kaldırıldı → **"ortada / 3 ihtimalli / belirsiz"** yazıldı.
4. **`BRIER`:** Bozuk `"ama 30'dan biterse"` ifadesi → **"ama beklenen sonuç gelmezse ceza 0.49'a çıkar"** olarak düzeltildi.
5. **`ROI`:** Bozuk `"Kuponsuz kar/zarar değil, yatırdığın puanın verimlidir."` cümlesi → **"Sadece toplam kârı değil, yatırılan sanal puanın yüzde kaç getiri sağladığını gösterir."** olarak düzeltildi.
6. **`VALUE`:** `"fiyatlı bir tahmindir"` → **"piyasaya göre avantajlı (değerli) bir tahmindir."** olarak düzeltildi.
7. **`DEF`:** `"stop"` → **"stoper"** olarak düzeltildi.
8. **`MID` & `DCMLE`:** `"hucume"` / `"hucum"` → **"hücuma"** / **"hücum"** olarak düzeltildi.
9. **`ROLE`:** `"büyük çarpıtma yaratır"` → **"büyük etki yaratır"** olarak düzeltildi.

### B. `mobile/lib/screens/track_record_screen.dart` (Karne Ekranındaki 5 Gerçek Hata)
1. **`_SettledMatchTile` Çelişkili Tahmin Başlığı Giderildi:**
   - Tahmin kutusu başlığı `Tahmin: 1-1` yerine **`Ana Tahmin: MS ${item.predicted1x2}`** + ilgili `pHome`/`pDraw`/`pAway` yüzdesiyle (örn. `Ana Tahmin: MS 2 (%42)`) güncellendi; alt satıra **`En Olası Skor: ${item.predictedScore} • İY/MS: ${item.predictedHtFt}`** eklendi.
   - Gerçek sonuç kutusu **`Gerçek: ${item.actualScore} (MS ${item.actual1x2})`** ve alt satır **`İY/MS: ${item.actualHtFt}`** olarak netleştirildi; dar ekranda kesilmemesi için kutular tam genişlikte alt alta hizalandı.
2. **Açık `2.5 Üst` / `2.5 Alt` İsabet Rozeti:**
   - Belirsiz `✓ 2.5 Üst/Alt` yerine `item.pOver25 != null` üzerinden `item.pOver25! >= 0.5 ? '2.5 Üst' : '2.5 Alt'` seçimi kullanılarak doğrudan **`✓ 2.5 Üst`**, **`✗ 2.5 Alt`** vb. gösterildi.
3. **Sözlük Bağlantıları (`termCode`) Düzeltildi:**
   - `2.5 Üst/Alt İsabet`: yanlış `'BRIER'` → **`'O25'`** yapıldı.
   - `1X2 İsabet`: **`'MS1X2'`**, `9'lu İY/MS Top-3`: **`'IYMS'`**, `Saf Model RPS`: **`'RPS'`** ipuçları bağlandı.
4. **Anlaşılmaz Kısaltmalar Açık Türkçeye Çevrildi:**
   - `Kupon Dağılımı` değerindeki `0K / 0Kyb` → **`0 Tuttu / 0 Yattı`** yapıldı (`FittedBox(fit: BoxFit.scaleDown)` ile dar ekranda taşmasız/kesilmesiz).
   - 4 metrik alt satırındaki açıklamasız `LL` ifadelerinin tamamı **`Log-Loss`** olarak açık yazıldı.
5. **`Saf Model vs Piyasa` ΔRPS Yorum Satırı Eklendi:**
   - ΔRPS rozetinin altına `modelBeatsOrTies ? 'Düşük RPS daha iyidir — Model önde' : 'Düşük RPS daha iyidir — Piyasa önde'` Türkçe açıklama satırı eklendi.

### C. `mobile/test/widget_test.dart` (Regresyon Testleri)
- **Test 32:** `TEMP` teriminde `w_i = p_i^(1/T)` yönü (`T > 1.00` yumuşatır `%60 -> ~%57`, `T < 1.00` keskinleştirir `%60 -> ~%63`), yasaklı ifadelerin (`"karo"`, `"hucum"`, `"baraj puanı"`, `"30'dan biterse"`, `"yatırdığın puanın verimlidir"`, `"fiyatlı bir tahmindir"`, `"büyük çarpıtma"`) tüm terim alanlarında bulunmadığı ve yeni doğru ifadelerin yer aldığı doğrulandı.
- **Test 33:** 360×800 dar ekranda `TrackRecordScreen` üzerinde `0 Tuttu / 0 Yattı`, `Log-Loss`, `term_badge_O25 -> term_help_sheet_O25` (`term_help_sheet_BRIER` açılmadığı), `MS1X2`/`IYMS`/`RPS` rozetleri, `Düşük RPS daha iyidir — Piyasa önde` yorumu, `Ana Tahmin: MS 2 (%42)` / `Ana Tahmin: MS 1 (%50)` kartları, açık `✓ 2.5 Üst` / `✗ 2.5 Alt` rozetleri ve 0 `RenderFlex overflow` (`tester.takeException() == null`) doğrulandı.
- **Test 20 & Test 28:** Yeni kart başlıkları (`Ana Tahmin: MS 1 (%52)`, `Gerçek: 2-0 (MS 1)`, `✗ 2.5 Üst`) ve düzeltilmiş MBS/ROI sözlük metinleriyle uyumlu hale getirildi.

---

## 2. Doğrulama Kanıtları

| Kapı | Komut / Hedef | Sonuç |
|---|---|---|
| Çevrimdışı Paket Çözümleme | `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache" flutter pub get --offline` | **Got dependencies!** |
| Statik Analiz | `flutter analyze` | **0 sorun** (`No issues found!`) |
| Widget & Birim Testleri | `flutter test` | **33/33 geçti** (`All tests passed!`) |
| Git Push & CI | `git push origin main` (`89c1e25..e92e49f`) · CI run `46189563723` | `lint-and-test`: **success (33s)**, `flutter`: **success (42s)** |
| Release APK (arm64) | `flutter build apk --release --target-platform android-arm64` | **17.47 MB** (`18,313,560 byte` — `< 22 MB` sınırının altında) |
| Fiziksel Cihaz Kurulumu | `adb -s VKVCX8EQBE9PAIXG install -r app-release.apk` (`2602EPTC0G`) | **Success** |
| Fiziksel Cihaz Canlı Açılış & Logcat | `am start -W com.futbol.bulten.futbol_skor_bulteni/.MainActivity` + `logcat -d -s flutter:E AndroidRuntime:E` | `Status: ok` (`COLD`, `249 ms`, `PID=17874`), **0 flutter/AndroidRuntime hatası, 0 FATAL EXCEPTION, 0 taşma** |

---

## 3. Karşılaşılan Hatalar ve Çözümleri

1. **`flutter test` sırasında `hooks_runner/objective_c/.../hook.dill` eksikliği (Exit code 64):**
   - **Sebep:** `mobile/.dart_tool/hooks_runner` altında önceki `PUB_CACHE` dizininden kalan bayat önbellek klasöründe `hook.dill` dosyasının bulunmaması.
   - **Çözüm:** Yalnızca bayat `mobile/.dart_tool/hooks_runner` klasörü temizlenip `flutter pub get --offline` tekrar çalıştırıldı; ardından 33/33 test geçti.
2. **PowerShell zincirinde `&& $appPid = ...` atama hatası ve Python sözlük içi `:=` hatası:**
   - **Sebep:** PowerShell 7'de `&&` sonrasında parantezsiz değişken ataması ve Python sözlük değerinde parantezsiz `:=` kullanımı.
   - **Çözüm:** Geçerli deyim ayrımları (`;`) ve doğrudan değişken referansıyla düzeltilerek ADB doğrulaması ve `detect_incremental` sorunsuz tamamlandı.

---

## 4. `/graphify --update` Kanıtı

- **Artımlı kapsam:** 5 değişen/yeni dosya (`3 code`: `glossary.dart`, `track_record_screen.dart`, `widget_test.dart`; `2 doc`: `GOREV-19-RAPOR.md`, `GOREV-19-REPAIR.md`; tam satır kapsaması `57/57` ve `50/50`).
- **Taze çıkarım:** `118 AST düğümü + 15 semantik düğüm = 133 düğüm, 168 kenar` (eski 63 düğüm güncellendi, net `+16 yeni düğüm, +25 yeni kenar`).
- **Birleşik graf:** **2908 düğüm · 6234 kenar · 127 topluluk · 29 hiperkenar** (`93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS`).
- **Yeni hiperkenar:** `GÖREV-19-REPAIR TrackRecordScreen 5 UX ve Veri Tutarlılığı Düzeltmesi` (`EXTRACTED 1.00`).
- **Sağlık kontrolü:** `0 missing_endpoint_edges`, `0 dangling_endpoint_edges`, `0 collapsed_edges` (yalnızca mevcut 4 AST `self_loop_edges` uyarısı).
- **Maliyet:** Bu koşu `50,168 input / 0 output token`; toplam 16 koşuda `1,128,899 input / 63,097 output token`.
- **Çıktılar:** `graphify-out/graph.html`, `graphify-out/GRAPH_REPORT.md`, `graphify-out/graph.json`.
