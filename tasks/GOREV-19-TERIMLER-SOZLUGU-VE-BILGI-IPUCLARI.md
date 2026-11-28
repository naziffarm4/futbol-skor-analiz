# GÖREV-19: Kullanıcı Dostu Terimler Sözlüğü, Yerinde Kısaltma İpuçları ve Açık Etiketleme (Mobil UX)

## 1. Amaç ve Kapsam
Uygulamanın her ekranında geçen teknik, istatistiksel ve Türkiye İddaa kısaltmalarının (`MBS`, `EV`, `ROI`, `RPS`, `Brier`, `Log-Loss`, `xG`, `İY/MS`, `MS 1/X/2`, `KG`, `GK/DEF/MID/FW`, `T`, `Value`, `DC-MLE`) sıradan bir kullanıcı tarafından 1 saniyede anlaşılabilmesi için **arayüzü kalabalıklaştırmadan** eksiksiz bir Türkçe sözlük ve dokunulabilir yerinde ipucu sistemi kurmak.

---

## 2. Teknik Şartname ve Alt Ajan (Subagent) Görev Dağılımı

### A. Ön Aşama (`graphify`)
- `graphify-out/` üzerinden `home_screen.dart`, `match_detail_screen.dart`, `coupons_screen.dart`, `track_record_screen.dart` ve `injuries_list.dart` bileşenlerini incele.

### B. Alt Ajan Delegasyonu (Subagents)

#### 🤖 Alt Ajan 1: Terimler Sözlüğü & Dokunulabilir Bilgi İpucu Sistemi (Mobile UX Subagent)
- **Hedef Dosyalar:**
  - `mobile/lib/config/glossary.dart` (yeni): Kategorize edilmiş, sade Türkçe ve somut örnekli tam terimler sözlüğü:
    1. **İddaa & Kupon Terimleri:** `MBS` (Minimum Bahis Sayısı), `MS 1 / X / 2`, `İY/MS` (9 senaryonun açık anlamı: örn. `X/1` = İlk yarı beraberlik, maç sonu ev sahibi kazanır), `2.5 Üst / Alt`, `KG Var / Yok`, `EV` (Beklenen Değer — pozitifse oran modelin biçtiği değerin üzerinde), `ROI` (Sanal Kasa Getiri Yüzdesi), `Value / Fark` (Model vs Piyasa olasılık farkı).
    2. **Futbol & Kadro Terimleri:** `xG` / `xGA` (Beklenen Gol / Kalede Beklenen Gol), `GK`, `DEF`, `MID`, `FW` (Kaleci, Defans, Orta Saha, Forvet), `İlk 11 / Yıldız / Rotasyon / Yedek` rol etiketleri.
    3. **Karne & İstatistik Metrikleri:** `RPS` (Sıralı Olasılık Hatası — düşük daha iyi), `Brier`, `Log-Loss` (düşük daha iyi), `DC-MLE` (Rakip gücü düzeltmeli istatistiksel model), `T` (Otomatik Kalibrasyon Sıcaklığı — `1.00` nötr), `Model Netliği`.
  - `mobile/lib/widgets/glossary_sheet.dart` (yeni):
    - `showGlossarySheet(context, {String? highlightCode})`: Tüm terimleri arama/kategori sekmeleriyle gösteren koyu tema alt pencere (ModalBottomSheet). Belirli bir kısaltma (`highlightCode`) ile açıldığında doğrudan o terimi vurgular veya tekil hızlı kart (`showTermHelpDialog/Sheet`) olarak 1-2 cümlelik net açıklama + somut örnek gösterir.
    - `InfoBadgeButton` / `TappableTermLabel`: Kritik kısaltmaların (`MBS`, `EV`, `ROI`, `RPS`, `Log-Loss`, `T`, `İY/MS`, `xG`) yanında küçük, zarif dokunulabilir `(i)` rozeti; dokununca o terimin açıklamasını anında açar.
  - **Ekran Entegrasyonları:**
    - `home_screen.dart`, `match_detail_screen.dart`, `coupons_screen.dart`, `track_record_screen.dart`: Üst çubuğa (`AppBar`) temiz bir **`?` (Sözlük)** ikonu ekle (360×800 dar ekranda kesinlikle 0 taşma!).
    - `coupons_screen.dart`: `MBS 1 ✓`, `EV`, `ROI` kısaltmalarına dokunulabilir açıklama bağla; bacaklarda mümkün olan yerlerde anlaşılır etiket kullan (örn. `MBS 1 (Tek Maç)`).
    - `track_record_screen.dart`: `RPS`, `Log-Loss`, `Brier`, `ROI`, `T (Kalibrasyon)` metrik başlıklarına dokunulabilir `(i)` açıklaması ekle.
    - `match_detail_screen.dart` & `injuries_list.dart`: `İY/MS`, `KG`, `Piyasa Farkı (Value)` ve `GK/DEF/MID/FW` rozetleri için sözlük bağlantısı / ipucu ekle.

#### 🤖 Alt Ajan 2: QA, Widget Testleri, CI & Hafif `arm64` APK (QA/Release Subagent)
- **Yapılacaklar:**
  1. `mobile/test/widget_test.dart`:
     - Sözlük butonuna tıklandığında `GlossarySheet` açıldığını, arama/filtrelemenin çalıştığını ve `MBS`, `EV`, `ROI`, `RPS`, `İY/MS` açıklamalarının render edildiğini,
     - Tekil kısaltma ipucuna (`EV` veya `MBS` veya `RPS`) dokunulduğunda ilgili terim açıklamasının açıldığını,
     - 360×800 dar ekranda `HomeScreen`, `CouponsScreen`, `TrackRecordScreen` ve `GlossarySheet` üzerinde **0 `RenderFlex overflow`** olduğunu testlerle doğrula.
  2. Tam kalite kapısı:
     - `PUB_CACHE="E:\Users\nazif_acikgoz\AppData\Local\Pub\Cache"` ile `flutter analyze` (0 sorun) ve `flutter test` (0 hata).
     - Python tarafında değişiklik yoksa hızlı doğrulama (`ruff`, `mypy` temiz).
  3. `main` dalına push et, `ci.yml` (`lint-and-test` + `flutter`) yeşil doğrula.
  4. **`flutter build apk --release --target-platform android-arm64`** (`< 22 MB`) derle, bağlı telefona (`adb install -r`) yükle ve USB tüneli olmadan 0 logcat hatasıyla açıldığını doğrula.

### C. Kapanış (`graphify --update`)
- `/graphify --update` çalıştır ve tüm doğrulama kanıtlarını `tasks/GOREV-19-RAPOR.md` dosyasına kaydet.
