# Veri Kaynakları, Kota Yönetimi ve Uyumluluk Mimarisi

Bu belge, tahmin ve bülten motorunun kullandığı resmi API'leri, açık veri kaynaklarını, kota/önbellek koruma mekanizmasını (`QuotaBudgetTracker`) ve Faz 0 canlı doğrulama bulgularını açıklar. Gizli anahtarlar hiçbir zaman kod deposuna, loglara veya tanılama çıktılarına yazılmaz (`<API_FOOTBALL_KEY>`, `<THE_ODDS_API_KEY>`, `***REDACTED***`).

---

## 1. Aktif Veri Kaynakları ve Rolleri

| Kaynak | Tür | Ana Rolü | Kimlik Doğrulama | Kota / Sınır |
|---|---|---|---|---|
| **The Odds API v4** (`api.the-odds-api.com`) | Resmi REST API | 4 lig için Avrupa bahis büroları (`regions=eu`) 1X2 (`h2h`) ve 2.5 Alt/Üst (`totals`) konsensüs marjsız olasılıkları | `?apiKey=<THE_ODDS_API_KEY>` (URL tanılama çıktılarında `***REDACTED***` olarak maskelenir) | Aylık **500 kredi** (`h2h,totals` + `eu` = çağrı başına 2 kredi) |
| **API-Football v3** (`v3.football.api-sports.io`) | Resmi REST API | Fikstür, ilk yarı / maç sonu skorları (`score.halftime` / `score.fulltime`), hafta numarası ve sakatlık/eksik kadro kayıtları | `x-apisports-key: <API_FOOTBALL_KEY>` | Günlük **100 istek**, dakikada **10 istek** (Ücretsiz planda sezon kapsamı kısıtı kontrol edilir) |
| **ESPN Public Site API** (`site.api.espn.com`) | Açık JSON API | Canlı puan durumu, oynanmış maç skorları ve `leagues[0].calendar` tabanlı tekil `?dates=YYYYMMDD` takvim penceresi | Gerektirmez | Kibar HTTP istemcisi |
| **Football-Data.co.uk & OpenFootball** | Açık CSV / JSON | Maç başı İY/MS golleri (`HTHG`, `HTAG`, `FTHG`, `FTAG`), şut, isabetli şut, korner, kart ve geçmiş piyasa kapanış oranları | Gerektirmez | Statik CSV/JSON |
| **Understat / FotMob-xG / ShotProxy-xG** | Açık İstatistik & Vekil | Takım bazlı beklenen gol (`xG` / `xGA`) metrikleri; dürüst kaynak etiketlemesiyle gerçek Understat liglerinde `"Understat"`, Opta köprüsünde `"FotMob-xG"`, şut/isabetli şut kalibrasyonunda `"ShotProxy-xG"` olarak raporlanır | Gerektirmez | Kibar HTTP istemcisi |
| **SportsGambler / TheSportsDB** | İkincil Çapraz Kaynak | Sakat ve cezalı oyuncu çapraz doğrulaması ve yedek puan durumu | Gerektirmez | Kibar HTTP istemcisi |
| **Transfermarkt** (`transfermarkt.com.tr`) | Kibar HTTP İstemcisi | Yerel/erişilebilir ağlarda fikstür ve sakatlık verisi; veri merkezi IP'lerinde HTTP 202/403 döndüğünde tarayıcı taklidi yapılmaz, boru hattı kesintisiz olarak resmi API + ESPN + Football-Data yedeklerine geçer | Gerektirmez | `min_delay` / `max_delay` hız sınırlamalı `httpx` |

### Lig Eşleme Tablosu

| Lig (`LeagueId`) | API-Football `league` ID | The Odds API `sport_key` | ESPN `slug` | Football-Data Kodu |
|---|---|---|---|---|
| `super_lig` (Süper Lig) | `203` | `soccer_turkey_super_league` | `tur.1` | `T1` |
| `premier_league` (Premier League) | `39` | `soccer_epl` | `eng.1` | `E0` |
| `la_liga` (La Liga) | `140` | `soccer_spain_la_liga` | `esp.1` | `SP1` |
| `ligue_1` (Ligue 1) | `61` | `soccer_france_ligue_one` | `fra.1` | `F1` |

---

## 2. Kota Koruma ve Disk Önbellek Mimarisi (`QuotaBudgetTracker`)

Ücretsiz plan kotalarının (özellikle The Odds API aylık 500 kredi ve API-Football günlük 100 istek sınırının) tekrarlı yerel çalışmalarda veya GitHub Actions iş akışlarında tükenmemesi için `QuotaBudgetTracker` + `actions/cache@v4` kota kalkanı devreye alınmıştır (`.github/workflows/update_bulletin.yml` günde 1 kez `0 7 * * *` UTC zamanlamasıyla çalışır ve `engine/data/api_cache` ile `engine/data/quota_budget.json` dosyalarını `bulletin-api-quota-${{ github.run_id }}` / `restore-keys: bulletin-api-quota-` anahtarıyla çalışma öncesinde geri yükleyip iş sonunda günceller):

1. **6 Saatlik Disk Önbelleği (`engine/data/api_cache/`):**
   - Her GET isteği `sha256(provider + endpoint + sıralı_gizli_olmayan_parametreler)` anahtarıyla diske yazılır.
   - Önbellek dosyalarında **asla** `apiKey` veya `x-apisports-key` değeri tutulmaz.
   - Varsayılan TTL **6 saat** (`21600` saniye) olduğundan, aynı zaman penceresindeki tekrar çalışmalar **0 kredi** harcar.
2. **Kalan Kota Eşiği (`< 15` Koruma Kalkanı) ve `engine/data/quota_budget.json`:**
   - API-Football yanıtlarından `x-ratelimit-requests-remaining` ve `x-ratelimit-requests-limit` başlıkları (UTC gün bazında sıfırlanır) izlenir.
   - The Odds API yanıtlarından `x-requests-remaining`, `x-requests-used` ve `x-requests-last` başlıkları (UTC ay bazında sıfırlanır) izlenir.
   - Bilinen kalan kota **`15`'in altına düştüğünde** (`remaining < 15`), önbellekte taze kayıt yoksa yeni ağ çağrısı otomatik olarak durdurulur; varsa bayat (stale) önbellek verisi veya zarif tanılama (`diagnostic`) döndürülerek bülten üretiminin çökmesi önlenir.
3. **Sır Sızıntısı Koruması (`repr=False` ve `redact_secret`):**
   - `engine/config.py` içindeki `Settings` veri sınıfında `api_football_key` ve `the_odds_api_key` alanları `field(default="", repr=False)` ile tanımlanmıştır.
   - Tüm hata ve tanılama URL'leri `redact_secret()` süzgecinden geçirilerek `?apiKey=***REDACTED***` biçiminde maskelenir.

---

## 3. Kullanım Koşulları ve Sıfır Bot/WAF Atlatma İlkesi

`engine/scrapers/base.py` ve `engine/requirements.txt` içerisindeki tüm başsız tarayıcı (`playwright`) ve WAF/bot taklidi mekanizmaları kalıcı olarak kaldırılmıştır:
- `--disable-blink-features=AutomationControlled`, `HeadlessChrome/` veya sahte masaüstü Chrome/Firefox `User-Agent` rotasyonu ve `aws-waf-token` çerez yoklama döngüleri **kullanılmaz**.
- Tüm HTTP istekleri projeyi açıkça tanıtan tekil dürüst `User-Agent` başlığıyla (`FutbolSkorAnaliz/1.0 (+https://github.com/naziffarm4/futbol-skor-analiz)`) gönderilir; varsayılan olarak ilgisiz sitelere `Referer` veya sahte `Sec-Ch-Ua` başlıkları eklenmez.
- `BaseScraper` yalnızca hız sınırlamalı (`min_delay` / `max_delay`) ve geçici sunucu hatalarında (`429, 500, 502, 503, 504`) üstel geri çekilme (exponential backoff) uygulayan temiz bir `httpx.Client` sarmalayıcısıdır.
- Bir kaynak HTTP `202` (WAF doğrulaması) veya `>= 400` döndürdüğünde başsız tarayıcı başlatılmaz; doğrudan `ScraperHTTPError` üretilir ve `IngestionPipeline` çoklu kaynak yedekleme katmanına geçer.

---

## 4. Faz 0 Canlı Doğrulama Bulguları (Maskelenmiş Özet)

Faz 0 kapsamında yalnızca 4 canlı HTTP çağrısı harcanarak her iki resmi API anahtarı ve yanıt şemaları doğrulanmıştır:

### 4.1. HTTP Yanıt ve Kota Başlıkları Özeti

| Çağrı | Uç Nokta (Maskelenmiş) | HTTP Durumu | Yanıt Başlıkları | Sonuç / Not |
|---|---|---|---|---|
| **1** | `GET https://v3.football.api-sports.io/fixtures?league=203&season=2025` | `200 OK` | Kota düşmedi | `errors.plan`: *"Free plans do not have access to this season, try from 2022 to 2024."* (`ApiFootballAdapter` bu plan kısıtını HTTP 200 gövdesinden yakalayıp tanılama kaydına işler ve gereksiz `/injuries` çağrısını atlar) |
| **2** | `GET https://v3.football.api-sports.io/fixtures?league=203&season=2024` | `200 OK` | `x-ratelimit-requests-limit: 100`, `x-ratelimit-requests-remaining: 99`, `x-ratelimit-limit: 10`, `x-ratelimit-remaining: 9` | **342 fikstür** (`score.halftime` ve `score.fulltime` + `Regular Season - N` hafta bilgisi doğrulandı) |
| **3** | `GET https://v3.football.api-sports.io/injuries?league=203&season=2024` | `200 OK` | `x-ratelimit-requests-limit: 100`, `x-ratelimit-requests-remaining: 98` | **1750 sakatlık/eksik kaydı** (`player.name`, `player.type`, `player.reason`, `team.name` şeması doğrulandı) |
| **4** | `GET https://api.the-odds-api.com/v4/sports/soccer_turkey_super_league/odds?regions=eu&markets=h2h,totals&oddsFormat=decimal&apiKey=***REDACTED***` | `200 OK` | `x-requests-remaining: 498`, `x-requests-used: 2`, `x-requests-last: 2` | **8 canlı Süper Lig maçı**, maç başına **20–21 Avrupa bahis bürosu** oranı |

### 4.2. Canlı Süper Lig Marjdan Arındırılmış (De-Vigged) Konsensüs Olasılık Örnekleri

Her bahis bürosu için $q_i = 1 / \text{oran}_i$ ve toplam marj $S = \sum q_i$ hesaplanarak $p_i = q_i / S$ ile bahisçi marjı (overround) temizlenmiş, ardından tüm büroların ortalaması alınarak $\sum p = 1.0$ olacak biçimde normalize edilmiştir:

| Maç | Başlangıç (UTC) | Büro Sayısı | Ortalama 1X2 Overround | Marjsız MS1 / X / MS2 | Marjsız 2.5 Üst / 2.5 Alt |
|---|---|---:|---:|---|---|
| **Samsunspor vs Gençlerbirliği SK** | `2026-11-28T13:00:00Z` | 21 | `1.0837` | `%50.39` / `%26.13` / `%23.48` | `%51.61` / `%48.39` |
| **Gazişehir Gaziantep vs Amed SK** | `2026-11-28T16:00:00Z` | 21 | `1.0835` | `%28.10` / `%25.76` / `%46.14` | `%56.40` / `%43.60` |
| **Çorum FK vs Kocaelispor** | `2026-11-29T10:30:00Z` | 20 | `1.0853` | `%49.66` / `%26.70` / `%23.64` | `%49.74` / `%50.26` |
| **Eyüpspor vs Başakşehir** | `2026-11-29T13:00:00Z` | 20 | `1.0856` | `%14.08` / `%19.82` / `%66.10` | `%59.78` / `%40.22` |

---

## 5. Türkiye Yasal İddaa Program JSON Uç Noktaları ve Yedekleme Mimarisi (GÖREV-18 Faz 0)

Sanal kasa (paper-trading) ve MBS kurallı kupon motoru için yalnızca standart `httpx` GET ve dürüst `User-Agent: FutbolSkorAnaliz/1.0 (+https://github.com/naziffarm4/futbol-skor-analiz)` başlığıyla (sıfır bot/WAF/Cloudflare atlatma, başsız tarayıcı yok, `timeout=10s`, `follow_redirects=True`) Türkiye yasal İddaa ve bayii uç noktaları canlı ortamda sınanmıştır.

### 5.1. Faz 0 Canlı HTTP Erişim Test Tablosu

| # | Test Edilen Uç Nokta | HTTP Durumu | Content-Type | CDN / WAF | Yanıt Boyutu & Canlı Bulgu |
|---:|---|---:|---|---|---|
| **1** | `https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | **1.98 MB JSON** — 554 futbol etkinliği; 4 hedef ligde **24 canlı maç**, gerçek `mbc` (MBS), `1X2`, `2.5 Alt/Üst`, `KG Var/Yok` ve `9'lu İY/MS` oranları doğrulandı (**Birincil Resmi Kaynak**) |
| **2** | `https://sportsbookv2.iddaa.com/sportsbook/competitions` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | **58 KB JSON** — 400 turnuva tanımı (`ci=584` Türkiye Süper Lig, `ci=43` İngiltere Premier Lig, `ci=129` İspanya La Liga, `ci=381` Fransa Ligue 1) |
| **3** | `https://sportsbookv2.iddaa.com/sportsbook/get_market_config` | `200 OK` | `application/json; charset=utf-8` | `MerlinCDN` (`cf=False`) | Resmi pazar alt-tip sözlüğü doğrulandı (`1_1` Maç Sonucu, `2_101` Alt/Üst, `2_89` Karşılıklı Gol, `2_90` 1. Yarı / Maç Sonucu) |
| **4** | `https://bulten.nesine.com/api/bulten/getprebultenfull` | `200 OK` | `application/json; charset=utf-8` | Doğrudan (`cf=False`) | **7.86 MB JSON** — 1141 bülten etkinliği; İddaa merkezi sistemiyle birebir aynı lig kodlarını (`LC=584, 43, 129, 381`) ve pazar alt-tiplerini (`MT/MST`, `EMBS`) döndürür (**İkincil Yasal Bayii Yedeği**) |
| **5** | `https://sportsbook.iddaa.com/sportsbook/events?st=1&type=0&version=0` | `404 Not Found` | `text/html` | `MerlinCDN` | Eski `v1` alt alanı kullanımdan kalkmış (`sportsbookv2` aktif) |
| **6** | `https://api.iddaa.com/sportsbook/events?st=1&type=0&version=0` | `404 Not Found` | `text/html` | `nginx` | Kamuya açık bülten yolu bu alt alanda tanımlı değil |
| **7** | `https://cdnsb.nesine.com/api/bulten/getprebultenfull` | `200 OK` | `text/html; charset=utf-8` | Doğrudan | HTML ana sayfa kabuğu döndürüyor (JSON uç noktası `bulten.nesine.com` üzerindedir) |
| **8** | `https://www.bilyoner.com/api/v3/mobile/aggregator/gamelist/all/v1?tab=1` | `400 Bad Request` | `application/json` | `cloudflare` (`cf=True`) | Oturum/kimlik başlığı olmadan `{"code":40319}` döndürür; kullanılmaz |
| **9** | `https://www.misli.com/api/web/v1/sportsbook/event/0?sportType=SOCCER` | `200 OK` | `text/html` | Doğrudan | SPA HTML kabuğu döndürür; ham JSON değildir |
| **10** | `https://www.tuttur.com/api/v2/bulletin/football` | `200 OK` | `text/html; charset=utf-8` | `cloudflare` (`cf=True`) | Cloudflare arkasında SPA HTML kabuğu döndürür; kullanılmaz |
| **11** | `https://www.oley.com/api/v1/bulletin/pre` | `404 Not Found` | `text/html; charset=utf-8` | Doğrudan | Kamuya açık JSON uç noktası mevcut değil |
| **12** | `https://vd.mackolik.com/livedata?group=0` | `200 OK` | `text/plain; charset=utf-8` | `nginx` | Canlı skor dizisi döndürür; tam maç öncesi MBS ve 9'lu İY/MS oran bülteni içermez |
| **13** | `https://arsiv.mackolik.com/AjaxHandlers/IddaaHandler.aspx?command=morebets` | `406 Not Acceptable` | `text/html` | `nginx` | Standart dış istemci başlığı reddedildi |

### 5.2. Resmi İddaa / Nesine Lig ve Pazar Eşleme Şeması (`engine/scrapers/sources/iddaa_tr.py`)

- **Hedef 4 Lig Kimlikleri (Kupa, Kadın, U19/U21, Alt Lig ve Özel Bahis Ayrımı):**
  - `super_lig` -> `ci / LC = 584` (`Türkiye Süper Lig`; `80674..80677` kulüp özel ve `69905` haftalık özel bahis marketleri kesin olarak dışlanır)
  - `premier_league` -> `ci / LC = 43` (`İngiltere Premier Lig`; `33472` Premier Lig 2, `151` EFL Kupası ve `52` Championship dışlanır)
  - `la_liga` -> `ci / LC = 129` (`İspanya La Liga`; `1951` La Liga 2 ve RFEF/Juvenil grupları dışlanır)
  - `ligue_1` -> `ci / LC = 381` (`Fransa Ligue 1`; `614` Ligue 2, `343` Fransa Kupası ve U19 ligleri dışlanır)
- **MBS ve Pazar Kodları:**
  - **MBS (`mbs`):** İddaa `event.mbc` (veya MS 1X2 market `mbc`), Nesine `EMBS` / `MBS` (`>= 1` tamsayı).
  - **MS 1/X/2 (`t=1, st=1` / `MT=1, MST=1`):** İddaa gösterimindeki `"1"`, `"0"`, `"2"` çıktıları kanonik `"1"`, `"X"`, `"2"` anahtarlarına dönüştürülür.
  - **2.5 Alt/Üst (`t=2, st=101, sov="2.5"` / `MT=2, MST=101, SOV=2.5`):** `"Alt"` ve `"Üst"` anahtarları (`st=60` ilk yarı Alt/Üst pazarından kesin olarak ayrılır).
  - **Karşılıklı Gol (`t=2, st=89` / `MT=2, MST=89`):** `"Var"` -> `"KG Var"`, `"Yok"` -> `"KG Yok"` (`st=720` ilk yarı KG pazarından kesin olarak ayrılır).
  - **9'lu İY/MS (`t=2, st=90` / `MT=2, MST=90`):** İddaa'daki `"0"` beraberlik sembolü `"X"` ile normalize edilerek `"1/1"`, `"1/X"`, `"1/2"`, `"X/1"`, `"X/X"`, `"X/2"`, `"2/1"`, `"2/X"`, `"2/2"` olarak 9 tam kombinasyona eşlenir.

### 5.3. Coğrafi Erişim (TR vs ABD GitHub Actions), 6 Saatlik Önbellek ve Dürüst Yedekleme

1. **6 Saatlik Disk Önbelleği (`engine/data/api_cache/iddaa_tr_cache.json`):** `IddaaTrAdapter`, başarılı resmi bülten çekimlerini 6 saat (`21600` saniye) boyunca atomik JSON önbelleğinde saklar; aynı penceredeki lig ve kupon çözümlemeleri ek ağ çağrısı yapmaz.
2. **Yerel (Türkiye) vs GitHub Actions (`ubuntu-latest` ABD Veri Merkezi IP'si):** `MerlinCDN` (`sportsbookv2.iddaa.com`) ve `bulten.nesine.com` Türkiye IP'lerinden doğrudan HTTP `200 OK` döndürürken, yurt dışı veri merkezi IP'lerinde coğrafi kısıtlama (HTTP `403` / zaman aşımı) uygulayabilir. Kesinlikle proxy veya WAF atlatma kullanılmaz.
3. **Dürüst Yedekleme (`odds_source = "TheOddsAPI-Fallback"`):** Bir maça ait `Iddaa-TR` verisi bültende henüz açılmamışsa veya CI ortamında coğrafi kısıta takılmışsa, yalnızca maç için gerçek **The Odds API** verisi mevcut olduğunda konsensüs ondalık oranlar (`odds_home`, `odds_draw`, `odds_away`, `odds_over25`, `odds_under25`) ve piyasa olasılıklarından türetilen zımni Poisson `(lambda_home, lambda_away)` dağılımı üzerinden standart İddaa marjıyla (`KG` için `0.86 / p`, `İY/MS` için `0.84 / p`) yedek oran üretilir ve kaynak açıkça `"TheOddsAPI-Fallback"` olarak etiketlenir. Ne `Iddaa-TR` ne de `TheOddsAPI` verisi bulunan maçlar için **asla sahte oran uydurulmaz** (`None` döner).

