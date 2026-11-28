# GÖREV-19-REPAIR: Sözlükteki Ters Matematik/Türkçe Hataları + Karne Ekranındaki 5 Gerçek Hata ve Çelişkinin Düzeltilmesi

## 1. Bağımsız Denetim Bulguları (RED Sebepleri)

### A. `mobile/lib/config/glossary.dart` Hataları
1. **KRİTİK MATEMATİKSEL TERSLİK (`TEMP` — satır 238–242):**
   - `engine/calibration.py:89-90` formülü $w_i = p_i^{1/T}$ şeklindedir:
     - **`T > 1.0`** → olasılıkları **yumuşatır** (aşırı özgüveni azaltır; ör. `T = 1.10` iken `%60 → ~%57`'ye iner).
     - **`T < 1.0`** → olasılıkları **keskinleştirir** (temkinliliği giderir; ör. `T = 0.90` iken `%60 → ~%63`'e çıkar).
   - Mevcut `glossary.dart` bunu **tam 180 derece ters** yazmıştır — derhal düzeltilmelidir!
2. **9 Adet Bozuk Türkçe / Yanlış Terim (`mobile/lib/config/glossary.dart`):**
   - `MBS` (satır 44–48): *"baraj puanı"* yerine **"en az 3 farklı maç içermesi gerekir"**.
   - `CLARITY` (satır 250): Uydurma **`"karo"`** kelimesini kaldır → **"ortada / 3 ihtimalli / belirsiz"**.
   - `BRIER` (satır 209): **`"ama 30'dan biterse"`** → **"ama beklenen sonuç gelmezse ceza 0.49'a çıkar"**.
   - `ROI` (satır 109): **`"Kuponsuz kar/zarar değil, yatırdığın puanın verimlidir."`** → **"Sadece toplam kârı değil, yatırılan sanal puanın yüzde kaç getiri sağladığını gösterir."**
   - `VALUE` (satır 122): **`"fiyatlı bir tahmindir"`** → **"piyasaya göre avantajlı (değerli) bir tahmindir."**
   - `DEF` (satır 149–150): **`"stop"`** → **"stoper"**.
   - `MID` (satır 157) & `DCMLE` (satır 227): **`"hucume"` / `"hucum"`** → **"hücuma" / "hücum"**.
   - `ROLE` (satır 177): **`"büyük çarpıtma yaratır"`** → **"büyük etki yaratır"**.

### B. `mobile/lib/screens/track_record_screen.dart` (Karne Ekranı) — 5 Gerçek Hata / Çelişki
Canlı `track_record.json` (7 sonuçlanan maç) ile `TrackRecordScreen` birebir karşılaştırıldığında kullanıcının haklı olarak fark ettiği 5 gerçek sorun tespit edildi:

1. **ÇELİŞKİLİ KART BAŞLIĞI (`_SettledMatchTile:1282-1293`) — `Tahmin: 1-1` | `Gerçek: 2-2` → `✗ 1X2` Sorunu!**
   - `Ipswich vs Aston Villa` maçında modelin 1X2 ana tahmini `MS 1 (%50.0)`, ama tekil en olası skor modu `1-1` olduğu için ekranda büyük mavi başlıkla **`Tahmin: 1-1` | `Gerçek: 2-2` → Kırmızı `✗ 1X2`** görünüyor; `Angers vs Lens` ve `Málaga vs Athletic` maçlarında ise **`Tahmin: 1-1` | `Gerçek: 2-5 / 3-4` → Yeşil `✓ 1X2`** görünüyor!
   - **Düzeltme:** `_SettledMatchTile` tahmin kutusunun ana başlığını **`Ana Tahmin: MS ${item.predicted1x2}`** (varsa ilgili olasılık yüzdesiyle, örn. `Ana Tahmin: MS 2 (%42)`) yap; alt satırda açıkça **`En Olası Skor: ${item.predictedScore} • İY/MS: ${item.predictedHtFt}`** göster! Gerçek sonuç kutusunda da **`Gerçek: ${item.actualScore} (MS ${item.actual1x2})`** + alt satırda **`İY/MS: ${item.actualHtFt}`** net gösterilsin.
2. **BELİRSİZ `2.5 Üst/Alt` İSABET ROZETİ (`_SettledMatchTile:1357`):**
   - Rozette `✓ 2.5 Üst/Alt` veya `✗ 2.5 Üst/Alt` yazıyor; modelin **Üst mü Alt mı** dediği belli değil!
   - **Düzeltme:** `item.pOver25 != null` ise `item.pOver25! >= 0.5 ? '2.5 Üst' : '2.5 Alt'` kullanarak doğrudan **`✓ 2.5 Üst`** / **`✗ 2.5 Alt`** şeklinde modelin seçimini açıkça göster!
3. **YANLIŞ SÖZLÜK BAĞLANTISI (`track_record_screen.dart:705`):**
   - `2.5 Üst/Alt İsabet` kutusunda `termCode: 'BRIER'` verilmiş (dokununca 2.5 Üst/Alt yerine Brier açılıyor!).
   - **Düzeltme:** `termCode: 'O25'` yap; ayrıca `1X2 İsabet` kutusuna `termCode: 'MS1X2'`, `9'lu İY/MS Top-3` kutusuna `termCode: 'IYMS'`, `Saf Model RPS` kutusuna `termCode: 'RPS'` bağla.
4. **ANLAŞILMAZ KISALTMA (`track_record_screen.dart:449` & `LL`):**
   - `Kupon Dağılımı` kutusunda `0K / 0Kyb` yazıyor → net Türkçe **`0 Tuttu / 0 Yattı`** yap!
   - Alt satırlarda açıklamasız geçen `LL` kısaltmasını **`Log-Loss`** olarak açık yaz!
5. **`Saf Model vs Piyasa` ΔRPS Yorum Eksikliği (`track_record_screen.dart:815`):**
   - `3 ortak maç • ΔRPS +0.1362` ifadesinin yanına/altına kısa ve net tek satırlık Türkçe açıklama ekle: `modelBeatsOrTies ? 'Düşük RPS daha iyidir — Model önde' : 'Düşük RPS daha iyidir — Piyasa önde'`.

---

## 2. Doğrulama & Kapanış Kriterleri
1. `mobile/test/widget_test.dart` içine regresyon testleri ekle:
   - `TEMP` yönü (`T > 1` yumuşatır / `T < 1` keskinleştirir) ve hatalı kelimelerin (`"karo"`, `"hucum"`, `"baraj puanı"`, `"30'dan biterse"`) sözlükte bulunmadığı,
   - `TrackRecordScreen` üzerinde `2.5 Üst/Alt` bilgi rozetinin `term_help_sheet_O25` açtığı, `0 Tuttu / 0 Yattı` metninin göründüğü, settled maç kartında `Ana Tahmin: MS` başlığı ve `2.5 Üst` / `2.5 Alt` açık rozetinin yer aldığı,
   - 360×800 dar ekranda 0 `RenderFlex overflow`.
2. `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter pub get --offline`, `flutter analyze` (0 sorun) ve `flutter test` (tüm testler OK).
3. Düzeltmeleri + `tasks/GOREV-19-RAPOR.md` dosyasını commit & push et, `ci.yml` (`lint-and-test` + `flutter`) yeşil doğrula.
4. `flutter build apk --release --target-platform android-arm64` (`< 22 MB`) ile APK'yı yeniden derleyip bağlı telefona (`adb install -r`) yükle ve 0 logcat hatasıyla açıldığını doğrula.
5. `/graphify --update` çalıştır ve tüm kanıtları `tasks/GOREV-19-REPAIR-RAPOR.md` dosyasına kaydet.
