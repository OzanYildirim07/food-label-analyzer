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
| Aşama 5 | FastAPI analiz endpoint'leri | Bekliyor |
| Aşama 4 | Kategori bazlı analiz motoru ve katkı maddeleri sistemi | Bekliyor |
| Aşama 5 | FastAPI analiz endpoint'leri | Bekliyor |
| Aşama 6 | Kotlin Android uygulaması (CameraX, Retrofit, Compose ekranları) | Bekliyor |
| Aşama 7 | Entegrasyon ve gerçek etiket fotoğraflarıyla test | Bekliyor |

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
│   │   └── analyzer/         # Kural tabanlı analiz motoru (Aşama 4)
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

### Tek Bir Etiket Fotoğrafı Üzerinde OCR Denemesi

`samples/` klasörüne koyduğunuz bir etiket fotoğrafını ön işleme + PaddleOCR ile test etmek için (`backend/` içinden):

```powershell
.\.venv\Scripts\python.exe scripts/run_ocr_sample.py ..\samples\ornek_etiket.jpg
```

> **Windows / Türkçe Klasör Yolu Notu:** PaddlePaddle'ın C++ çıkarım motoru, model yolunda ASCII dışı karakterler (ör. `Masaüstü`) bulunduğunda hata verebilir. Bu nedenle `app/ocr/engine.py`, `PADDLE_PDX_CACHE_HOME` ortam değişkenini otomatik olarak ASCII güvenli bir önbellek dizinine (`%LOCALAPPDATA%\FoodLabelAnalyzer\paddlex_cache`) yönlendirir ve CPU üzerinde kararlı çalışma için `enable_mkldnn=False` kullanır.

### 2. Android Uygulaması

1. `android/` klasörünü **Android Studio** ile açın.
2. İlk Gradle Sync sırasında Android Studio gerekli Gradle wrapper ve bağımlılıkları indirecektir.
3. Emülatör kullanırken backend adresi `BuildConfig.API_BASE_URL` üzerinden varsayılan olarak `http://10.0.2.2:8000/api/v1/` şeklinde ayarlanmıştır.

## Detaylı Mimari
Mimari kararlar, veri akışı ve planlanan API uç noktaları için [docs/architecture.md](docs/architecture.md) dosyasına bakın.
