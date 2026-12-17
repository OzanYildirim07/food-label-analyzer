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
- **Düzen farkındalıklı OCR metni (`backend/app/ocr/layout.py`):** Konum kutularıyla sütunları ayırır, aynı tablo satırındaki etiket ve değeri birleştirir; ayrı sütuna düşen sayısal değerleri solundaki besin etiketiyle dikey hizaya göre eşler.
- **Ayrıştırıcı:** Birimi başlıkta taşıyan `Enerji (kcal/kj) 569/2384` biçimi, `Yağ (g) 23` gibi parantezli birimler, OCR varyantları (`Şekerter`) ve içindekilerde kaçmış virgül/cümle sınırları desteklenir. Temel bir alan eksikse `requires_user_review` işaretlenir; eksik değer üretilmez.
- **İlk gerçek etiket sonucu (yerel gerçek çikolata etiketi fotoğrafı, 680×454):** İçindekiler 5 madde olarak çıkarıldı; enerji (569 kcal / 2384 kJ), doymuş yağ (23 g), karbonhidrat (38 g), şeker (30 g), protein (9.5 g) ve tuz (0.26 g) ayrıştırıldı. OCR'ın `Yağ (g)` satırını `Y2910` olarak bozması ve `Lif (g)` satırını hiç okumaması nedeniyle toplam yağ ve lif değerleri boş bırakılıp kullanıcı kontrolüne sunuldu. Analiz, eksik alan uyarısıyla puan üretti.
- Hedeflenen en az 10 farklı gerçek ürün fotoğrafıyla test henüz tamamlanmadı; sonuçlar bu nedenle genelleştirilmiş bir doğruluk oranı olarak sunulmaz.

## Detaylı Mimari
Mimari kararlar, veri akışı ve planlanan API uç noktaları için [docs/architecture.md](docs/architecture.md) dosyasına bakın.
