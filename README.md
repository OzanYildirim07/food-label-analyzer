# Food Label Analyzer (Geçici Ad: NeYiyorum)

Paketli gıda ürünlerinin **içindekiler listesi** ve **besin değerleri tablosu** fotoğraflarını görüntü işleme (OpenCV) ve OCR (PaddleOCR) ile okuyup, ayrıştıran ve bilimsel/mevzuat kaynaklarına dayalı açıklanabilir kurallarla değerlendiren mobil uygulama ve backend projesi.

> **Not:** Uygulamanın görünen adı (`NeYiyorum`) geçicidir ve hem backend (`backend/app/core/config.py`) hem Android (`android/app/src/main/java/com/foodlabelanalyzer/app/config/BrandConfig.kt` ve `strings.xml`) tarafında merkezi olarak tutulur.

## Proje Durumu

| Aşama | Başlık | Durum |
|---|---|---|
| Aşama 1 | Proje mimarisi ve başlangıç yapısı | Tamamlandı |
| Aşama 2 | Görüntü işleme (OpenCV) ve OCR (PaddleOCR) | Tamamlandı |
| Aşama 3 | Metin ayrıştırma ve birim normalizasyonu | Tamamlandı |
| Aşama 4 | Kategori bazlı analiz motoru ve katkı maddeleri sistemi | Tamamlandı |
| Aşama 5 | FastAPI OCR ve analiz endpoint'leri | Tamamlandı |
| Aşama 6 | Kotlin Android uygulaması (CameraX, Retrofit, Compose ekranları) | Tamamlandı |
| Aşama 7 | Entegrasyon ve gerçek etiket fotoğraflarıyla test | Devam ediyor |

## Klasör Yapısı

```text
FoodLabelAnalyzer/
├── android/                  # Kotlin + Jetpack Compose + CameraX + Retrofit Android projesi
├── backend/                  # Python + FastAPI + OpenCV + PaddleOCR + Analiz Motoru
│   ├── app/
│   │   ├── api/v1/           # API yönlendiricileri
│   │   ├── core/             # Merkezi yapılandırma (uygulama adı, ortam ayarları)
│   │   ├── schemas/          # Pydantic veri sözleşmeleri
│   │   ├── vision/           # OpenCV görüntü ön işleme (Aşama 2)
│   │   ├── ocr/              # PaddleOCR entegrasyonu (Aşama 2)
│   │   ├── parser/           # Metin ayrıştırma ve normalizasyon (Aşama 3)
│   │   ├── analyzer/         # Kural tabanlı analiz motoru (Aşama 4)
│   │   └── services/         # OCR + ayrıştırma + analiz iş akışı servisleri (Aşama 5)
│   ├── data/
│   │   ├── rules/            # Kategori kuralları ve kaynak referansları (JSON)
│   │   └── additives/        # Katkı maddeleri bilgi sistemi (JSON)
│   ├── tests/                # Birim ve entegrasyon testleri
│   ├── .env.example          # Örnek ortam değişkenleri
│   └── requirements.txt      # Python bağımlılıkları
├── docs/
│   └── architecture.md       # Mimari, veri akışı ve API sözleşme planı
└── samples/                  # Gerçek ürün etiketi test fotoğrafları (Aşama 2 ve 7)
```

## Kurulum ve Çalıştırma

### 1. Backend (Python / FastAPI)

`backend/` klasöründe sanal ortam oluşturup bağımlılıkları yükleyin:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Geliştirme sunucusunu başlatmak için:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Ardından sağlık kontrolü:
- Tarayıcı veya `curl`: `http://localhost:8000/api/v1/health`
- Swagger API dokümantasyonu: `http://localhost:8000/docs`

Testleri çalıştırmak için (`backend/` içinden):

```powershell
pytest
```

### API Uç Noktaları (v1)

| Yöntem | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/v1/health` | Servis sağlık kontrolü |
| `GET` | `/api/v1/info` | Uygulama meta verileri ve endpoint listesi |
| `GET` | `/api/v1/categories` | Desteklenen ürün kategorileri |
| `POST` | `/api/v1/ocr/extract` | Etiket görsel(ler)inden OCR + ayrıştırılmış taslak veri (`multipart/form-data`) |
| `POST` | `/api/v1/analyze` | Doğrulanmış/düzenlenmiş etiket verisiyle analiz (JSON) |
| `POST` | `/api/v1/analyze/from-images` | Tek istekte görselden OCR + ayrıştırma + analiz (`multipart/form-data`) |
| `POST` | `/api/v1/system/shutdown` | Yalnızca `development` ortamında yerel backend sürecini kapatır (diğer ortamlarda `403 shutdown_disabled`) |

Görsel yüklenen uç noktalarda alan adları:
- `ingredients_image`: İçindekiler listesi fotoğrafı (opsiyonel)
- `nutrition_image`: Besin değerleri tablosu fotoğrafı (opsiyonel)
- En az bir görsel gönderilmelidir. `analyze/from-images` ayrıca opsiyonel `category_id` form alanını kabul eder.
- İzin verilen boyut `MAX_UPLOAD_SIZE_MB` ayarıyla sınırlıdır (varsayılan 10 MB).

Hata yanıtları tüm uç noktalarda aynı gövdeyle döner:

```json
{
  "error_code": "invalid_image",
  "message": "İçindekiler fotoğrafı geçerli bir görsel olarak çözümlenemedi.",
  "detail": "Görsel çözümlenemedi; desteklenen bir fotoğraf formatı kullanın."
}
```

`/analyze` istek gövdesi örneği:

```json
{
  "parsed_label": {
    "raw_text": "İçindekiler: ...",
    "ingredients": ["Buğday unu", "şeker"],
    "nutrition": { "reference_basis": "per_100g" }
  },
  "category_id": "chocolate_wafer"
}
```

Ayrıntılı sözleşme ve hata kodları için [docs/architecture.md](docs/architecture.md) dosyasına bakın.

### Tek Bir Etiket Fotoğrafı Üzerinde OCR Denemesi

`samples/` klasörüne koyduğunuz bir etiket fotoğrafını ön işleme + PaddleOCR ile test etmek için (`backend/` içinden):

```powershell
.\.venv\Scripts\python.exe scripts/run_ocr_sample.py ..\samples\ornek_etiket.jpg
```

> **Windows / Türkçe Klasör Yolu Notu:** PaddlePaddle'ın C++ çıkarım motoru, model yolunda ASCII dışı karakterler (ör. `Masaüstü`) bulunduğunda hata verebilir. Bu nedenle `app/ocr/engine.py`, `PADDLE_PDX_CACHE_HOME` ortam değişkenini otomatik olarak ASCII güvenli bir önbellek dizinine (`%LOCALAPPDATA%\FoodLabelAnalyzer\paddlex_cache`) yönlendirir ve CPU üzerinde kararlı çalışma için `enable_mkldnn=False` kullanır.

### 2. Android Uygulaması

Ön koşullar: JDK 17, Android SDK (API 35) ve backend'in çalışıyor olması. `android/local.properties` dosyasında `sdk.dir` Android SDK yolunu göstermelidir (Android Studio bunu otomatik oluşturur).

1. `android/` klasörünü **Android Studio** ile açın ve Gradle Sync'in tamamlanmasını bekleyin.
2. Backend'i başlatın (`uvicorn app.main:app --host 0.0.0.0 --port 8000`).
3. Emülatörde uygulamayı çalıştırın. Emülatör backend'e varsayılan olarak `http://10.0.2.2:8000/api/v1/` adresinden erişir.

Komut satırından derleme (`android/` içinden):

```powershell
.\gradlew.bat :app:assembleDebug
```

Oluşan APK: `android/app/build/outputs/apk/debug/app-debug.apk`

API adresini değiştirmek için (`android/` içinden veya `gradle.properties` üzerinden) `API_BASE_URL` özelliğini kullanın. Fiziksel cihazda bilgisayarın yerel ağ IP'si yazılmalıdır:

```powershell
.\gradlew.bat :app:assembleDebug "-PAPI_BASE_URL=http://192.168.1.50:8000/api/v1/"
```

#### Uygulama Akışı ve Ekranlar
- **Ana Ekran:** Uygulama tanıtımı, kısa kullanım adımları ve "Etiket Tara" butonu.
- **Fotoğraf Seçme Ekranı:** İçindekiler listesi ve opsiyonel besin değerleri tablosu için iki ayrı alan; her alan için **CameraX** ile kamera çekimi veya galeriden seçim, önizleme ve kaldırma.
- **Yükleniyor Ekranı:** OCR (`POST /api/v1/ocr/extract`) veya analiz (`POST /api/v1/analyze`) isteği sürerken ilerleme durumu; hata halinde sunucunun standart hata mesajı ve "Tekrar Dene" seçeneği.
- **Etiketi Kontrol Et Ekranı:** OCR sonrası içindekiler, alerjenler, besin değerleri (100 g / 100 ml / porsiyon / belirtilmemiş baz seçimi), katkı maddeleri ve ürün kategorisi düzenlenebilir. Porsiyon bazlı değerler analiz öncesi 100 g/ml karşılığına dönüştürülür. OCR uyarıları ve ham metin görüntülenebilir.
- **Analiz Sonucu Ekranı:** Genel puan veya "yetersiz veri" durumu, özet yorum, olumlu yönler, dikkat edilmesi gerekenler, puan kırılımı, katkı maddeleri açıklamaları, içindekilerde öne çıkanlar, beslenme beyanları, bağlam notları, kaynaklar ve yasal uyarı. Renkler her zaman ikon ve metinle birlikte kullanılır.

> **Windows / Türkçe Klasör Yolu Notu:** Proje yolu `Masaüstü` gibi ASCII dışı karakterler içeriyorsa AGP'nin yol kontrolünü aşmak için `android/gradle.properties` içinde `android.overridePathCheck=true` ayarı bulunur.

#### Aşama 6 Doğrulama Durumu
- `:app:assembleDebug` derlemesi başarılıdır.
- Android 17 (API 37) Pixel 8 emülatöründe backend'e bağlanılarak şu akış uçtan uca doğrulanmıştır: ana ekran → galeriden sentetik etiket fotoğrafı seçme → gerçek PaddleOCR ile `POST /api/v1/ocr/extract` → alanların düzenleme ekranında doğru doldurulması → kategori seçmeden ve "Çikolata ve gofret" kategorisi seçilerek `POST /api/v1/analyze` → sonuç ekranında puan ve açıklamaların gösterilmesi. Ayrıca kamera izni, CameraX önizlemesi ve fotoğraf çekme akışı emülatörde çalışmıştır.
- Gerçek ürün fotoğraflarıyla kapsamlı test ve iyileştirmeler Aşama 7 kapsamındadır.

#### Aşama 7 – Gerçek Etiket İyileştirmeleri (Devam Ediyor)
- **Düzen farkındalıklı OCR metni (`backend/app/ocr/layout.py`):** Konum kutularıyla sütunları ayırır, aynı tablo satırındaki etiket ve değeri birleştirir; ayrı sütuna düşen sayısal değerleri solundaki besin etiketiyle eşler. Eğik fotoğraflarda eksen hizalı kutuları dikeyde örtüşen ardışık satırlar yatay örtüşme kontrolüyle ayrılır; tablo başlıkları ("Besin Değerleri", "Nutritional Facts") değer hedefi sayılmaz. Çok satırlı eğik tablolarda etiket ve değer satır sayıları eşitse üstten alta sıra eşlemesi kullanılır.
- **Ayrıştırıcı:** Birimi başlıkta taşıyan `Enerji (kcal/kj) 569/2384`, çift enerji biçimleri (`25 kcal/100 kJ`, `211 kJ/49,5 kcal`, `481,1 (kcal) 2010,6 (kJ)`), `gn` birimi, parantezli birimler (`Yağ (g) 23`, OCR'da bozulmuş `Tuz (0] 0.26`) ve OCR varyantları (`DoymuYag`, `[ekerler`, `Şekerter`) desteklenir. İçindekilerde OCR varyantlı başlıklar, ek bölüm durdurma işaretçileri (`İşletme Kayıt`, `Üretim Yeri`, `Türk Gıda Kodeksi` vb.), ondalık virgül koruması (`%45,5`) ve `(Toz Karışım):` ön eki ele alınır; alerjen satırına karışmış içindekiler ön eki kırpılır. OCR'ın `1/` gibi eksik okuduğu kesirler `1 g` olarak uydurulmaz.
- **Yetersiz metin eşiği (`backend/app/ocr/service.py`):** Okunan anlamlı karakter toplamı `min_meaningful_chars` (varsayılan 10) altındaysa sonuç `ok` değil `unreadable` döner, `requires_retake` ve kullanıcı uyarısı işaretlenir.
- **10 gerçek ürün fotoğrafıyla yerel inceleme:** Marka fotoğrafları repoya eklenmeden `samples/` içinde yerel tutuldu; toplu OCR + ayrıştırma + analiz her görsel için çalıştırıldı. Genelleştirilmiş bir doğruluk oranı verilmez; görsel bazlı bulgular:
  - `gercek_urun_1`: İçindekiler 5 madde; enerji 569 kcal / 2384 kJ, doymuş yağ 23 g, karbonhidrat 38 g, şeker 30 g, protein 9.5 g, tuz 0.26 g ayrıştı. OCR'ın `Yağ (g)` satırını `Y2910` yapması ve `Lif (g)` satırını okumaması nedeniyle toplam yağ ve lif boş bırakıldı, kullanıcı kontrolü istendi.
  - `gercek_urun_2`: 17 içindekiler maddesi; 100 ml sütunu seçildi (25 kcal / 100 kJ, yağ 0.2 g, doymuş 0.06 g, karbonhidrat 4.3 g, şeker 0.2 g, lif 0.5 g, protein 1.2 g, sodyum 0.25 g → tuz 0.625 g hesaplandı). Eksik alan yok; sodyumdan tuz türetimi uyarıda belirtildi.
  - `gercek_urun_3`: OCR yalnızca başlıksız/üst kenarı kesik satırları okudu; besin tablosu yok, ilk içindekiler satırı OCR'a girmedi. Hiçbir alan uydurulmadı; analiz `insufficient_data` döndü.
  - `gercek_urun_4`: Eğik paket fotoğrafındaki tablo satırları sıra eşlemesiyle düzeltildi: enerji 481.1 kcal / 2010.6 kJ, yağ 20.6 g, doymuş yağ 9.0 g, karbonhidrat 69.1 g, şeker 0.6 g, lif 3.9 g, protein 6.7 g. Tuz satırı OCR'da `1/` okunduğu için tuz boş bırakıldı (`1 g` üretilmedi). İçindekiler OCR'da parantez/virgül kaybı nedeniyle 2 büyük parça olarak çıktı; alerjen satırları ayrıldı.
  - `gercek_urun_5`: 4 içindekiler maddesi; 100 ml için enerji 211 kJ / 49.5 kcal, yağ 0 g, doymuş yağ 0 g, karbonhidrat 12 g, şeker 12 g, protein 0 g. Fotoğrafta tuz satırı yok; `salt_g` eksik uyarısıyla kullanıcı kontrolü istendi.
  - `gercek_urun_6`: 100 gn sayesinde `per_100g`; enerji 385 kcal / 1587 kJ, yağ 39 g, doymuş yağ 4.7 g, karbonhidrat 6.2 g, şeker 2 g, protein 0.5 g, tuz 1.5 g. İçindekiler OCR'da ciddi bozuk olduğu için içindekiler listesi boş bırakıldı.
  - `gercek_urun_7`: Düşük çözünürlüklü fotoğraftan yalnızca `Not:50` (6 karakter) okundu; yeni anlamlı metin eşiğiyle `unreadable` ve `requires_retake: true` döndü, analiz üretilmedi.
  - `gercek_urun_8`: 17 içindekiler maddesi (OCR kaynaklı `MUnu2`, `Vtamin B12` gibi bozukluklar olduğu gibi korundu); enerji 1878 kJ / 448 kcal, yağ 17 g, doymuş yağ 3.4 g, karbonhidrat 60 g, şeker 13 g, lif 7.7 g, protein 10 g, tuz 0.98 g. Eksik alan yok; alerjen çıkarımındaki kirli içindekiler ön eki kırpıldı.
  - `gercek_urun_9`: 9 içindekiler maddesi ayrıştı; OCR ilk Türkçe içindekiler satırını ve besin tablosunu okumadı. Besin alanları uydurulmadı; analiz `insufficient_data` döndü.
  - `gercek_urun_10`: Su şişesindeki "Gösterge Parametreleri" sayfası gıda etiketi değil; besin tablosu ve içindekiler yok. Hiçbir alan uydurulmadı; inceleme uyarısıyla `insufficient_data` döndü.
- **Bilinen OCR sınırlamaları:** Kesik/çok düşük çözünürlüklü görsellerde başlık ve ilk satır kaybı, eğik/kavisli yüzeylerde parantez ve virgül bozulmaları, eksik ondalık okumalar (`1/`), gıda dışı sayfalar ve marka logosu/logo benzeri bölgelerde yanlış metin üretimi devam edebilir. Bu durumlarda alanlar boş bırakılıp `requires_user_review` / `requires_retake` ile kullanıcıya bildirilir; ancak kullanıcı düzenlemesi olmadan otomatik analiz güvenilir kabul edilmemelidir.
- Backend test paketi bu değişikliklerle birlikte 60 test içerir (gerçek PaddleOCR motorunu kullanan testler dahil).

## Detaylı Mimari
Mimari kararlar, veri akışı ve planlanan API uç noktaları için [docs/architecture.md](docs/architecture.md) dosyasına bakın.

## Burada Kaldık — Yapılması Gerekenler

### Son Durum (bu commit ile)
- **Backend otomatik başlatma:** Windows Startup kısayolu kaldırıldı. Backend artık Android build sırasında otomatik başlıyor: `android/app/build.gradle.kts` içindeki `preBuild` → `startLocalBackend` görevi, 8000 portu dinlenmiyorsa `backend/scripts/start_local_backend.ps1` ile Uvicorn'u arka planda başlatıyor.
- **Uygulama kapanınca backend kapanır:** `POST /api/v1/system/shutdown` uç noktası eklendi (yalnızca `development` ortamında). Android `MainActivity`, uygulama arka plana geçtikten 60 sn sonra veya kapatılırken bu uç noktayı çağırıyor. Not: Galeri gibi dış ekranlarda 60 sn'den uzun kalınırsa backend erken kapanabilir; bu durumda tekrar build/run veya `backend/scripts/start_local_backend.ps1` gerekir.
- **OCR yavaşlığı / takılma:** Asıl darboğaz model değil, metin yönü sınıflandırıcısıydı (`use_textline_orientation=True`). Aynı gerçek fotoğrafta ölçümler:
  - `PP-OCRv6_medium` + yön sınıflandırıcı açık: **~338 sn**
  - `PP-OCRv5_mobile_det` + `latin_PP-OCRv5_mobile_rec`, yön kapalı: **~78 sn** (Türkçe karakterlerde daha kötü: "Içindekiler", "Çileküi")
  - `PP-OCRv6_medium` + yön sınıflandırıcı kapalı: **~54 sn** ve Türkçe çıktı daha doğru

  Bu nedenle kodda model adı pinlenmeden (`det_model_name=None`, `rec_model_name=None`) kurulu PaddleOCR varsayılanı (bu ortamda `PP-OCRv6_medium_det` / `PP-OCRv6_medium_rec`) kullanılmaya devam edilip metin yönü sınıflandırıcısı kapatıldı. Android istek zaman aşımı 180 sn'den 600 sn'ye çıkarıldı; yükleme ekranında geçen süre sayacı gösteriliyor. İkinci adaptif threshold OCR turu artık yalnızca neredeyse hiç metin okunamazsa (`secondary_try_min_chars`, varsayılan `< 15` karakter) çalışıyor. `enable_mkldnn=True` bu makinede `NotImplementedError` verdiği için kapalı.
- **Ayran fotoğrafı (`samples/test_ayran.jpg`, 480x640) incelemesi:** OCR görseli tamamen okuyamıyor değil; `enhanced_gray` varyantı ~35 sn'de 29 satır (ort. güven 0.89) çıkarıyor ancak "İçindekiler" başlığı (`ekile`, `kndekler` gibi) bozulduğu için ayrıştırıcı hiç içindekiler maddesi bulamıyordu. Düzeltme: `backend/app/parser/ingredients.py` başlık bulunamazsa belirgin içerik ifadelerinden (`homojenize`, `pastörize`, `içme suyu`, `sofra tuzu`, `kültür` vb.) bölümü başlatır; `ambalaj` gibi yeni bölüm işaretçileriyle saklama talimatına taşma engellenir. Sözlüğe `pastörie -> pastörize`, `lnek -> inek`, `kuturu -> kültürü` eklendi. Uçtan uca test: 200 OK, ~35 sn, 4 madde (Homojenize ve pastörize inek sütü, içme suyu, yoğurt kültürü, sofra tuzu); besin değerleri bu fotoğrafta yok, uygulama kullanıcı kontrolü ister. Not: başlık hâlâ OCR'da bozuk; görünen içerik düzeltildi, ham OCR metni korunur.

- **Türkçe karakter düzeltmesi (`backend/app/parser/normalizer.py`, `service.py`):** OCR'da düşen `ş, ğ, ö, İ, ç` harfleri, etiketlerde sık geçen ve başka kelimeyle karışmayan sözcüklerden oluşan güvenli bir sözlükle yalnızca görünen içindekiler/alerjen metninde geri yüklenir (ör. `seker -> şeker`, `yag -> yağ`, `Içindekiler -> İçindekiler`). Bilinmeyen/bozuk kelimeler ve marka adları değiştirilmez, `raw_text` ham OCR metni olarak korunur ve düzeltme sayısı uyarı olarak eklenir.

### Yapılması Gerekenler
1. **Sütaş yoğurt fotoğrafını `samples/` içine ekleyip aynı görselle test et.** Ayran fotoğrafı incelendi ve başlık okunamadığında içerik ifadelerinden ayrıştırma eklendi; Sütaş yoğurt fotoğrafı hâlâ repoda yok. Başlık OCR hatası için ön işleme (plain BGR varyantı) karşılaştırması da değerlendirilmeli.
2. **10 gerçek fotoğrafla sonuçları yeniden doğrula.** Yön sınıflandırıcısı kapatıldığı için döndürülmüş metin içeren görsellerde kayıp olabilir; içindekiler/besin değerleri ve puanlar gözden geçirilmeli, dokümanlardaki örnek değerler ancak doğrulamadan sonra güncellenmeli.
3. **İki fotoğraflı OCR süresi:** Tek fotoğraf ~55-70 sn, iki fotoğraf ~2 dk sürebiliyor. Hızlandırma (görüntü boyutu, önbellek/batch, GPU) veya sayfa bazlı ilerleme geri bildirimi değerlendirilmeli.
4. **Uygulama kapanınca backend durdurma davranışı** emülatör/gerçek cihazda test edilmeli; galeri seçimi sırasında 60 sn'lik pencere yetersiz kalırsa dış ekran tespitiyle iyileştirilmeli.
5. `samples/gercek_urun_*` ve yeni test fotoğrafları repoya eklenmemeli (untracked bırakılmalı).
