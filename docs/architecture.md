# Sistem Mimarisi ve Veri Akışı

## 1. Genel Yaklaşım
Sistem, **Android istemcisi** (Kotlin + Jetpack Compose) ile **Python analiz servisi** (FastAPI + OpenCV + PaddleOCR + kural tabanlı analiz motoru) arasında ayrık (decoupled) bir istemci-sunucu mimarisi üzerine kuruludur.

- Ürün adı veya barkod üzerinden hazır veri tabanı sorgusu yapılmaz.
- Analizin temel kaynağı, kullanıcının kamera ile çektiği **içindekiler listesi** ve **besin değerleri tablosu** fotoğraflarıdır.
- Uygulama adı ve marka metinleri hem backend (`app/core/config.py`) hem Android (`BrandConfig.kt` ve `strings.xml`) tarafında tek merkezden yönetilir.

## 2. Veri Akışı

1. **Görsel Yakalama (Android - CameraX):** Kullanıcı içindekiler ve/veya besin değerleri tablosu fotoğraflarını çeker veya galeriden seçer.
2. **İstek Gönderimi (Android -> FastAPI):** Görseller `multipart/form-data` olarak backend API'ye gönderilir.
3. **Görüntü Ön İşleme (OpenCV - Aşama 2):** Gri tonlama, gürültü azaltma, kontrast artırma (CLAHE vb.), eğiklik/perspektif düzeltme ve metin bölgesi kırpma adımları uygulanır.
4. **Metin Okuma (PaddleOCR - Aşama 2):** İyileştirilmiş görüntülerden satır, güven skoru ve konum kutusuyla ham metin çıkarılır. Okunamayan alanlar tahmin edilmez; düşük güvenli alanlar işaretlenir.
5. **Düzen ve Ayrıştırma (Aşama 3 + Aşama 7):** Konum kutularıyla sütunlar ve tablo satırları yeniden kurulur (`app/ocr/layout.py`), ardından metin yapılandırılmış alanlara (enerji, yağ, doymuş yağ, karbonhidrat, şeker, protein, tuz, lif, içindekiler, E-kodları) dönüştürülür. Referans birimi (`100g`, `100ml`, `porsiyon`) korunur.
6. **Doğrulama Adımı (Opsiyonel Kullanıcı Düzenlemesi):** Düşük güvenli veya eksik alanlar kullanıcıya gösterilip düzeltilebilir.
7. **Kural Tabanlı Analiz (Analyzer - Aşama 4):** Kategori bazlı kurallar ve bilimsel kaynak referanslarıyla (TGK, WHO, EFSA vb.) açıklanabilir değerlendirme ve katkı maddesi açıklamaları üretilir.
8. **Yanıt Sunumu (FastAPI -> Android):** Sonuç JSON olarak döner ve arayüzde metin, ikon ve renk kontrastı gözetilerek sunulur.

## 3. API Uç Noktaları (v1)

| Yöntem | Yol | Durum | Açıklama |
|---|---|---|---|
| `GET` | `/api/v1/health` | Aktif | Servis sağlık kontrolü |
| `GET` | `/api/v1/info` | Aktif | Uygulama meta verisi ve endpoint listesi |
| `GET` | `/api/v1/categories` | Aktif | Desteklenen ürün kategorileri ve meta verileri |
| `POST` | `/api/v1/ocr/extract` | Aktif | Etiket fotoğraflarından ön işleme + OCR + ayrıştırılmış taslak veri |
| `POST` | `/api/v1/analyze` | Aktif | Doğrulanmış etiket verisi üzerinden kategori bazlı analiz |
| `POST` | `/api/v1/analyze/from-images` | Aktif | Tek istekte görüntüden doğrudan OCR + ayrıştırma + analiz |
| `POST` | `/api/v1/system/shutdown` | Yalnızca `development` | Yerel geliştirme backend sürecini gecikmeli kapatır (diğer ortamlarda `403 shutdown_disabled`) |

## 4. API Sözleşmesi (Android İstemcisi İçin)

### Görsel Yüklenen Uç Noktalar (`multipart/form-data`)
- `ingredients_image`: İçindekiler listesi fotoğrafı (`image/*`)
- `nutrition_image`: Besin değerleri tablosu fotoğrafı (`image/*`)
- En az bir görsel zorunludur. Tek fotoğrafta hem içindekiler hem besin tablosu varsa ilgili alanlardan birine gönderilebilir.
- `/api/v1/analyze/from-images` ek olarak opsiyonel `category_id` form alanını kabul eder.
- Yükleme boyutu `max_upload_size_mb` (varsayılan 10 MB) ile sınırlıdır.

### Yanıt Özetleri
- `/ocr/extract`: `parsed` (doğrulanabilir `ParsedLabelData`), `ingredients_ocr`, `nutrition_ocr`, `combined_ocr` aşama raporları; `requires_retake`, `requires_user_review` ve `warnings` alanları.
  - OCR okunamazsa hata yerine `status: "unreadable"` ve `requires_retake: true` döner; sahte metin üretilmez.
- `/analyze`: Girdi `AnalyzeRequest` (`parsed_label`, opsiyonel `category_id`), çıktı `AnalyzeResponse` (`parsed`, `analysis`).
  - Veri yetersizse `analysis.score_status: "insufficient_data"` ve `overall_score: null` döner.
  - Kategori belirlenemezse `category_status: "needs_selection"` döner.
- `/analyze/from-images`: `ocr_summary` ve `analysis`. Hiç okunabilir metin yoksa `analysis: null` döner.

### Standart Hata Gövdesi
Tüm hatalar `ApiErrorResponse` modeliyle döner: `error_code`, `message`, `detail`.

| HTTP | `error_code` | Açıklama |
|---|---|---|
| 400 | `invalid_image`, `empty_file`, `image_processing_error` | Görsel çözümlenemedi veya boş/geçersiz |
| 403 | `shutdown_disabled` | `/api/v1/system/shutdown` geliştirme dışı ortamda çağrıldı |
| 413 | `file_too_large` | Yükleme boyut sınırı aşıldı |
| 415 | `unsupported_media_type` | Görsel olmayan içerik türü |
| 422 | `validation_error` | İstek modeli/alan doğrulaması başarısız |
| 422 | `missing_image` | Görsel yüklenen uç noktaya hiç fotoğraf gönderilmedi |
| 422 | `unknown_category` | Bilinmeyen `category_id` |
| 503 | `ocr_engine_error` | OCR motoru başlatılamadı veya çıkarım hatası |
| 500 | `internal_error` | Beklenmeyen sunucu hatası |

## 5. Android İstemci Mimarisi (Aşama 6)

### Katmanlar
- **Ekranlar (`ui/screens/`)**
  - `HomeScreen`: ana ekran ve tarama başlatma.
  - `ScanScreen`: içindekiler ve (opsiyonel) besin değerleri için iki fotoğraf alanı; kamera veya galeriden seçim, önizleme, kaldırma ve `POST /ocr/extract` başlatma.
  - `CameraScreen`: CameraX `PreviewView` + `ImageCapture` ile fotoğraf çekimi; izin yönetimi, rehber metni ve hata gösterimi. Çekilen fotoğraf uygulama önbelleğine kaydedilir.
  - `LoadingScreen`: OCR veya analiz isteği sürerken ilerleme; hata halinde `ApiErrorResponse` mesajı ve tekrar deneme. İşlem navigasyondan önce başlatılır, istek iptal edilebilir.
  - `ReviewScreen`: OCR taslağını düzenleme ekranı. İçindekiler/alerjen metni, besin değerleri, referans bazı (100 g / 100 ml / porsiyon / belirtilmemiş), porsiyon miktarı/birimi, kategori seçimi, OCR uyarıları ve ham metin. `E` kodları ve porsiyondan 100 g/ml dönüşümü backend ile aynı mantıkla istemcide hesaplanır; orijinal değerler korunur.
  - `ResultScreen`: puan veya `insufficient_data` durumu, özet yorum, olumlu/dikkat noktaları, puan kırılımı, katkı maddesi kartları, içindekilerde öne çıkanlar, beslenme beyanları, bağlam notları, kaynaklar ve yasal uyarı. Bilgiler renk yanında ikon ve metinle desteklenir.
- **Durum Yönetimi (`ui/AppViewModel.kt`)**: `AppUiState` içinde seçilen görseller, kategoriler, yükleniyor/hata durumu, OCR taslağı ve analiz yanıtı tutulur. Aynı anda tek istek çalışır; yeni istek öncekini iptal eder. Hata sonrası son işlem (OCR veya analiz) parametreleriyle tekrar denenebilir.
- **Ağ Katmanı (`data/remote/`)**: Retrofit + OkHttp + Kotlinx Serialization. `API_BASE_URL` derleme zamanında `BuildConfig` üzerinden gelir (varsayılan `http://10.0.2.2:8000/api/v1/`). Okuma zaman aşımı OCR gecikmeleri için 600 saniyedir. Sunucu hatalarında `ApiErrorResponse` gövdesi çözümlenip kullanıcıya Türkçe mesaj gösterilir; ağ/timeout hataları ayrıca ele alınır.
- **Veri Modelleri (`data/model/ApiModels.kt`)**: Backend Pydantic şemalarının (`ParsedLabelData`, `AnalyzeRequest`, `OcrExtractResponse`, `AnalyzeResponse`, `ProductAnalysisResult` vb.) Kotlin karşılıkları. Bilinmeyen alanlar yok sayılır (`ignoreUnknownKeys`), böylece backend'e geriye dönük uyumlu alan eklenmesi istemciyi bozmaz.
- **Navigasyon (`MainActivity.kt`)**: Navigation Compose rotaları: `home`, `scan`, `camera/{slot}`, `loading/{mode}`, `review`, `result`. Yükleme rotası tamamlanınca geri yığından çıkarılır; sonuç ekranından düzenleme ekranına dönülebilir, "Yeni Tarama" durumu sıfırlar.

### Tasarım Dili
- Renk paleti `ui/theme/Color.kt` içinde tanımlıdır: orman yeşili `#244C3B`, adaçayı yeşili `#A8C3A0`, kırık beyaz `#F5F2E9`, yumuşak turuncu `#E99A52`. Uyarı metinlerinde kontrast için koyu turuncu (`OrangeInk`) kullanılır.
- Yalnızca renkle hüküm verilmez; her durum ikon ve açıklayıcı metinle birlikte sunulur.

### Aşama 6 Doğrulaması
- Debug APK derlemesi başarılıdır (`:app:assembleDebug`).
- Pixel 8 (Android 17 / API 37) emülatöründe galeriden sentetik etiket fotoğrafı seçilip gerçek backend ile OCR → düzenleme → analiz akışı; ayrıca kamera izni, CameraX önizlemesi ve fotoğraf çekimi doğrulanmıştır.

## 6. Aşama 7 - Entegrasyon ve Gerçek Etiket İyileştirmeleri (Devam Ediyor)

### Düzen Farkındalıklı OCR Metni (`app/ocr/layout.py`)
Gerçek paketli gıda fotoğraflarında etiketler sıklıkla çok sütunludur (sol: içindekiler/beyanlar, orta: besin tablosu, sağ: sertifika/parti bilgileri). PaddleOCR satırları konum kutularıyla (`box`) döndürür; ancak düz satır birleştirmede sütunlar birbirine karışır ve iki sütunlu tabloda etiket ile değer ayrı satırlara düşer. `layout_lines_to_text` şu adımları uygular:

1. Satırlar sol kenar (`x1`) değerlerine göre, medyan satır yüksekliğine bağlı toleransla sütunlara ayrılır. Sol kenar kümelemesi, iki sütun arasına taşan tek bir satırın (ör. web adresi) sütunları birleştirmesini önler.
2. Her sütunda dikey kesişimi yeterli olan hücreler görsel satırlara gruplanır ve soldan sağa birleştirilir (`"Enerji (kcal/kj) 569/2384"`). Yatayda büyük ölçüde örtüşen kutular (eğik uzun satırların eksen hizalı kutuları gibi) ardışık satırlar olarak ayrı tutulur.
3. Ayrı bir sütuna düşen salt sayısal hücreler (`569/2384`, `23`, `0.26`, `481,1 (kcal) 2010,6 (kJ)`, OCR'ın eksik okuduğu `1/`) solundaki besin etiketi satırıyla eşlenir. Tablo başlıkları ("Besin Değerleri", "ENERGY AND NUTRITIONAL FACTS") değer hedefi sayılmaz. Eğik tablolarda etiket ve değer satır sayıları eşitse üstten alta sıra eşlemesi kullanılır; aksi halde dikey örtüşme oranına göre en iyi eşleşme seçilir. Değer, solunda tanınabilir bir tablo etiketi yoksa uydurulmaz; ayrı satır olarak kalır.
4. Kutuları olmayan (ör. test stub'ları) satırlarda eski düz `"\n".join` davranışı korunur.

### Ayrıştırıcı Toleransları (`app/parser/`)
- **Besin tablosu:** Birim başlıkta olabilir (`Enerji (kcal/kj)` + `569/2384` → 569 kcal / 2384 kJ); çift enerji biçimleri (`25 kcal/100 kJ`, `211 kJ/49,5 kcal`, `481,1 (kcal) 2010,6 (kJ)`) desteklenir; `100 gn` gibi OCR birimleri `per_100g` sayılır; etiketten sonra birim parantezi gelebilir (`Yağ (g) 23`, OCR'da bozulmuş `Tuz (0] 0.26`); `-` ile başlayan alt satırlar; OCR varyantları `DoymuYag`, `[ekerler`, `Şekerter` eşleşir. `Tuz/Salt 1/` gibi eksik kesirler `1 g` olarak ayrıştırılmaz.
- **İçindekiler:** Parantez dışındaki cümle sonu noktaları yeni madde sınırı sayılır; ondalık virgüller (`%45,5`) madde ayırıcısı sayılmaz; virgülü kaçmış tekrarlı "organik" niteleyicileri ayrılır; "Kakao kuru maddesi en az %50" gibi ürün beyanları madde listesine eklenmez. OCR varyantlı başlıklar, ek bölüm durdurma işaretçileri (`Eser miktarda`, `İşletme Kayıt`, `Üretim Yeri`, `Türk Gıda Kodeksi` vb.) ve `(Toz Karışım):` gibi ön ekler ele alınır. Alerjen satırına karışan içindekiler ön eki kırpılır, ancak gerçek önceki alerjen cümleleri korunur.
- **Eksik alanlar:** Temel alanlardan biri bile eksikse `requires_user_review` işaretlenir; eksik değer üretilmez, uyarıya eklenir.
- **Anahtar kelime eşleştirmesi:** OCR'da oluşan Latin aksanlı harfler (`á`, `é`, `í` vb.) katlama tablosunda Türkçe/ASCII karşılıklarına indirgenir.
- **Yetersiz metin:** Toplam anlamlı karakter `OcrEvaluationThresholds.min_meaningful_chars` (varsayılan 10) altındaysa OCR sonucu `unreadable` döner; `requires_retake` ve kullanıcı uyarısı eklenir.

### Gerçek Etiket Testi (10 yerel fotoğraf)
Marka fotoğrafları repoya eklenmedi; `samples/` altında yerel tutularak ham OCR satır/kutu çıktıları üzerinden ayrıştırma ve analiz doğrulandı. Görsel bazında öne çıkan sonuçlar:

- `gercek_urun_1`: 5 içindekiler maddesi; enerji 569 kcal / 2384 kJ, doymuş yağ 23 g, karbonhidrat 38 g, şeker 30 g, protein 9.5 g, tuz 0.26 g. OCR'ın `Yağ (g)` satırını `Y2910` bozması ve `Lif (g)` satırını okumaması nedeniyle toplam yağ ve lif eksik bırakıldı; eksik alan uyarısı ile analiz üretildi.
- `gercek_urun_2`: 17 içindekiler maddesi; iki sütunlu tabloda ilk 100 ml sütunu seçildi (25 kcal / 100 kJ, yağ 0.2 g, doymuş yağ 0.06 g, karbonhidrat 4.3 g, şeker 0.2 g, lif 0.5 g, protein 1.2 g, sodyum 0.25 g → tuz 0.625 g kontrollü türetim). Eksik alan yok.
- `gercek_urun_3`: Başlık/ilk satır ve besin tablosu OCR'a girmedi; hiçbir alan uydurulmadı, analiz `insufficient_data` döndü.
- `gercek_urun_4`: Kavisli/eğik fotoğrafta tablo satırları sıra eşlemesiyle düzeltildi: 481.1 kcal / 2010.6 kJ, yağ 20.6 g, doymuş yağ 9.0 g, karbonhidrat 69.1 g, şeker 0.6 g, lif 3.9 g, protein 6.7 g. Tuz OCR'da `1/` okunduğu için boş bırakıldı. İçindekiler parantez kaybı nedeniyle 2 parça çıktı; alerjenler ayrıldı.
- `gercek_urun_5`: 4 içindekiler maddesi; 100 ml için 211 kJ / 49.5 kcal, yağ 0 g, doymuş yağ 0 g, karbonhidrat 12 g, şeker 12 g, protein 0 g. Fotoğrafta tuz satırı yok; `salt_g` eksik uyarısı verildi.
- `gercek_urun_6`: `100 gn` → `per_100g`; 385 kcal / 1587 kJ, yağ 39 g, doymuş yağ 4.7 g, karbonhidrat 6.2 g, şeker 2 g, protein 0.5 g, tuz 1.5 g. İçindekiler OCR'da bozuk olduğu için liste boş bırakıldı.
- `gercek_urun_7`: Düşük çözünürlükte yalnızca `Not:50` (6 karakter) okundu; anlamlı metin eşiğiyle `unreadable` + `requires_retake: true` döndü, analiz üretilmedi.
- `gercek_urun_8`: 17 içindekiler maddesi (OCR bozuklukları korunarak); 1878 kJ / 448 kcal, yağ 17 g, doymuş yağ 3.4 g, karbonhidrat 60 g, şeker 13 g, lif 7.7 g, protein 10 g, tuz 0.98 g. Kirli alerjen ön eki kırpıldı.
- `gercek_urun_9`: 9 içindekiler maddesi; ilk Türkçe satır ve besin tablosu OCR'da yok. Besin alanları uydurulmadı; analiz `insufficient_data` döndü.
- `gercek_urun_10`: Gıda etiketi olmayan su şişesi parametre sayfası; alanlar boş, analiz `insufficient_data` döndü.

Bu sonuçlar genelleştirilmiş bir doğruluk oranı değildir. Kesik/çok düşük çözünürlüklü görsellerde başlık kaybı, eğik yüzeylerde parantez/virgül bozulmaları, eksik ondalık okumalar ve gıda dışı sayfalarda yanlış metin üretimi bilinen OCR sınırlamaları olarak kalmaya devam eder; bu durumlarda alanlar boş bırakılıp `requires_user_review` / `requires_retake` ile kullanıcıya bildirilir.
