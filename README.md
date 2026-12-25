# Yenir mi? (Food Label Analyzer)

**Yenir mi?**, paketli gıda ürünlerinin **içindekiler listesi** ve **besin değerleri tablosu** fotoğraflarını **OpenCV** görüntü ön işleme ve **PaddleOCR** metin tanıma hattından geçirerek ayrıştıran, kullanıcıya kapsül tabanlı doğrulama ekranında kontrol ettiren ve kategori bazlı, bilimsel/mevzuat referanslarına dayalı açıklanabilir kurallarla değerlendiren **Android + FastAPI** projesidir.

---

## Öne Çıkan Özellikler

### 1. Görüntü İşleme (OpenCV — `backend/app/vision/`)
- **Görüntü Kalite Analizi (`quality.py`):**
  - `cv2.Laplacian(...).var()` ile bulanıklık tespiti
  - Ortalama parlaklık, standart sapma (kontrast) ve aşırı parlak piksel oranı ile düşük ışık / parlama (glare) analizi
  - Çözünürlük normalizasyonu (küçültmede `INTER_AREA`, büyütmede `INTER_CUBIC`)
- **Geometrik Düzeltmeler (`geometry.py`):**
  - **Perspektif Düzeltme:** `GaussianBlur` → `Canny` → `MORPH_CLOSE` → `findContours` → `approxPolyDP` (4 köşeli dışbükey dörtgen) → `getPerspectiveTransform` & `warpPerspective`
  - **Metin Bölgesi (ROI) Kırpma:** `MORPH_GRADIENT` + Otsu eşikleme + yatay `MORPH_CLOSE` ile metin bloklarını ayırıp kırpma
  - **Eğiklik Düzeltme (Deskew):** `bitwise_not` + Otsu + yatay `dilate` + `minAreaRect` ağırlıklı açı tahmini + `warpAffine`
- **Görüntü İyileştirme (`enhancement.py` & `pipeline.py`):**
  - Işık ve kontrast uygunsa PaddleOCR için renkli BGR görüntü korunur; düşük ışık/parlama veya yetersiz okumada lazy (ihtiyaca bağlı) iyileştirme hattı devreye girer:
  - Gri tonlama, arka plan bölme ile aydınlatma normalizasyonu, kenar koruyucu **Bilateral Filter**, yerel kontrast için **CLAHE (`8×8`)**, **Unsharp Masking** keskinleştirme ve **Adaptive Gaussian Threshold**.

### 2. Çok Aşamalı OCR ve Düzen Analizi (`backend/app/ocr/`)
- **Türkçe PaddleOCR (`engine.py`):** Metin, güven skoru, sınırlayıcı kutu (`box`) ve 4 köşeli poligon (`dt_polys`) çıkarımı.
- **Akıllı Geri Besleme ve Kurtarma (`service.py`):**
  - Düşük güven durumunda ikili (`adaptive_threshold`) ve gri varyant denemeleri
  - Yan çekilmiş metinlerin kutu en/boy oranından tespiti ve otomatik 90° döndürme
  - Metin poligon açılarından hassas eğiklik düzeltme (`poly_deskew`)
  - Orijinal yüksek çözünürlüklü görüntüden metin alanına zoom kırpma ve satır bazlı perspektif düzleştirme
  - Çok uzun satırları dikey mürekkep projeksiyon profili (`split_long_line_on_word_gaps`) ile kelime boşluklarından bölme
  - Güven yüzdeli kutu görselleştirmesi (`annotated_image_base64`)
- **Tablo ve Sütun Eşleştirme (`layout.py`):** Bounding-box koordinatlarına göre sütun kümeleme, satır gruplama ve besin değerleri tablosunda sol etiket–sağ sayı eşleştirme.

### 3. Ayrıştırma ve Opsiyonel Korumalı Post-OCR LLM Düzeltme (`backend/app/parser/`)
- **Kural Tabanlı Ayrıştırıcı (`ingredients.py`, `nutrition.py`, `normalizer.py`):** İçindekiler listesi, parantez korumalı virgül ayrımı, E-kodu çıkarımı, alerjen tespiti, besin değerleri ve birim/100 g normalizasyonu, adres/ambalaj gürültüsü filtreleme.
- **Opsiyonel Post-OCR Metin Temizleyici (`llm_cleaner.py`):**
  - LLM'ye **asla fotoğraf gönderilmez**; görüntü işleme, besin değerleri ayrıştırma ve puanlama LLM'ye bırakılmaz.
  - Yalnızca PaddleOCR'nin ürettiği ham metindeki bozuk karakterleri, eksik Türkçe harfleri (`ı/i`, `ğ`, `ş`, `ç`, `ö`, `ü`) ve gıda dışı adres/ambalaj metinlerini temizler.
  - **Python Doğrulama (Guardrail) Katmanı:** Ham OCR'da bulunmayan yeni içerik, yüzde değeri, E-kodu veya yanlış alerjen dönüşümü (`fındık → fıstık` gibi) engellenir; belirsiz düzeltmeler kullanıcı onayına işaretlenir.
  - **Yedekli Yapı (Fail-Open & Multi-Model Failover):** API kapalıysa, zaman aşımına uğrarsa veya geçici hata verirse uygulama çökmeden doğrudan kural tabanlı ayrıştırıcı sonucuna döner.

### 4. Kural Tabanlı Analiz Motoru ve Kişisel Profil (`backend/app/analyzer/`)
- **Açıklanabilir Puanlama (`scoring.py`):** Ürün kategorisine (`category_rules.json`) göre 0–100 arası şeffaf, matematiksel puanlama ve puan kırılımı.
- **Katkı Maddeleri Bilgi Sistemi (`additives.py`, `data/additives/additives.json`):** E-kodlarının işlevi, açıklaması ve dikkat düzeyi.
- **Kişisel Uygunluk Değerlendirmesi (`profile.py`):** Kullanıcının seçtiği alerjenlere, diyet tercihlerine ve beslenme hassasiyetlerine göre kişiselleştirilmiş uyarılar.

### 5. Android Mobil Uygulaması (`android/`)
- **Kotlin + Jetpack Compose + CameraX + Retrofit** ile modern Material 3 arayüz ve özel uygulama ikonu.
- **Kırpma ve Önizleme (`CameraScreen`, `CropScreen`, `ImageFileUtils`):** EXIF yön düzeltme, etkileşimli kırpma çerçevesi, kamera ve galeri desteği.
- **Kapsül (Chip) Doğrulama Ekranı (`ReviewScreen`):**
  - İçindekiler ve alerjenler ayrı düzenlenebilir kapsüller halinde gösterilir (tek dokunuşla silme/düzenleme, yeni madde ekleme).
  - Şüpheli okunan maddeler ve boş kalan besin değeri alanları turuncu renk ile vurgulanır.
  - İçerik okunamadıysa fotoğrafı tekrar çekme yönlendirmesi sunulur.
- **Analiz Sonucu ve Ürünlerim (`ResultScreen`, `HomeScreen`, `SavedProductStore`):**
  - Sadeleştirilmiş ve görsel odaklı sonuç ekranı: vektörel durum rozetli kişisel değerlendirme özeti, animasyonlu dairesel puan halkası (`Canvas`), *"Puan neye göre hesaplanıyor?"* bilgilendirme penceresi, *"Detaylar"* altında açılır-kapanır analiz bölümleri ve ham OCR / tespit kutusu görselleştirmesi.
  - Profile özel **Ürünlerim** kaydı ile analiz edilen ürünleri puanlarıyla birlikte çevrimdışı saklama ve tekrar açma.

---

## Sistem Mimarisi ve Veri Akışı

```text
[Android Kamera / Galeri + Kırpma]
               │
               ▼ (JPEG - multipart/form-data)
[FastAPI Backend - /api/v1/ocr/extract]
               │
               ▼
[OpenCV Ön İşleme (Kalite → Ölçekleme → Perspektif → ROI → Deskew → İyileştirme)]
               │
               ▼
[PaddleOCR (Çok Aşamalı Okuma + Satır Bölme + Tablo Düzeni)]
               │
               ▼
[Kural Tabanlı Python Ayrıştırıcı] ──► (Opsiyonel) [Korumalı Post-OCR LLM Düzeltme + Guardrails]
               │
               ▼
[Android Kapsül Doğrulama Ekranı (Kullanıcı Kontrolü & Düzenleme)]
               │
               ▼ (JSON - /api/v1/analyze)
[Kural Tabanlı Analiz Motoru (Kategori Puanlama + Katkı Maddeleri + Kişisel Profil)]
               │
               ▼
[Analiz Sonucu Ekranı & Profile Özel "Ürünlerim" Kaydı]
```

---

## Kullanılan Teknolojiler

| Katman | Teknolojiler |
|---|---|
| **Mobil Uygulama** | Kotlin, Jetpack Compose, Material 3, CameraX, Retrofit, OkHttp, Coroutines |
| **Backend & API** | Python 3.13, FastAPI, Uvicorn, Pydantic v2, httpx |
| **Görüntü İşleme & OCR** | OpenCV (`opencv-python-headless`), NumPy, PaddleOCR |
| **Opsiyonel Metin Düzeltme** | Google Gemini REST API (metin tabanlı, kural tabanlı doğrulama korumalı) |
| **Test & Kalite** | Pytest (91 birim/entegrasyon testi), Gradle (`assembleDebug`) |
| **Bulut & CI/CD** | Docker, GitHub Actions, GitHub Container Registry (GHCR), Azure Container Apps |

---

## Klasör Yapısı

```text
FoodLabelAnalyzer/
├── .github/workflows/          # Docker imaj derleme ve GHCR yayınlama (CI/CD)
├── android/                    # Kotlin + Jetpack Compose Android uygulaması
│   └── app/src/main/java/com/foodlabelanalyzer/app/
│       ├── config/             # Uygulama marka ayarları (Yenir mi?)
│       ├── data/               # Yerel profil/ürün kaydı ve Retrofit API istemcisi
│       ├── ui/                 # Ekranlar (Home, Scan, Camera, Crop, Review, Result, Profile)
│       └── util/               # EXIF yön düzeltme, kırpma ve kapsül düzenleme yardımcıları
├── backend/                    # Python + FastAPI + OpenCV + PaddleOCR sunucusu
│   ├── app/
│   │   ├── api/v1/             # REST API uç noktaları
│   │   ├── core/               # Ortam değişkenleri ve uygulama yapılandırması
│   │   ├── vision/             # OpenCV kalite, geometri, iyileştirme ve ön işleme hattı
│   │   ├── ocr/                # PaddleOCR motoru, çok aşamalı okuma ve tablo düzen analizi
│   │   ├── parser/             # Kural tabanlı ayrıştırıcılar ve korumalı Post-OCR LLM modülü
│   │   ├── analyzer/           # Puanlama, katkı maddeleri ve kişisel profil motoru
│   │   ├── schemas/            # Pydantic istek/yanıt veri modelleri
│   │   └── services/           # Uçtan uca OCR ve analiz orkestrasyonu
│   ├── data/                   # Kategori kuralları, katkı maddeleri ve kaynak JSON dosyaları
│   ├── scripts/                # Tek fotoğraf OCR test scripti (run_ocr_sample.py)
│   ├── tests/                  # 91 adet otomatik backend testi
│   ├── Dockerfile              # Üretim konteyner tanımı
│   └── requirements.txt        # Python bağımlılıkları
├── docs/                       # Mimari dokümantasyon
└── samples/                    # Örnek gıda etiketi görselleri
```

---

## API Uç Noktaları (v1)

| Yöntem | Uç Nokta | Açıklama |
|---|---|---|
| `GET` | `/api/v1/health` | Servis sağlık kontrolü |
| `GET` | `/api/v1/info` | Uygulama sürümü ve uç nokta bilgileri |
| `GET` | `/api/v1/categories` | Desteklenen ürün kategorileri listesi |
| `POST` | `/api/v1/ocr/extract` | Etiket fotoğraf(lar)ından OpenCV + OCR + ayrıştırılmış taslak veri üretimi |
| `POST` | `/api/v1/analyze` | Kullanıcı tarafından doğrulanmış etiket verisi ve profil ile analiz/puanlama |
| `POST` | `/api/v1/analyze/from-images` | Tek istekte görselden OCR + ayrıştırma + analiz |

İnteraktif API dokümantasyonuna backend çalışırken `/docs` (Swagger UI) üzerinden erişilebilir.

---

## Kurulum ve Çalıştırma

### 1. Backend (Python / FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Sunucuyu yerelde başlatmak için:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Sağlık kontrolü: `http://localhost:8000/api/v1/health`
- Swagger UI: `http://localhost:8000/docs`

### 2. Yalnızca Görüntü İşleme ve OCR Testi (Android Olmadan)

Tek bir etiket fotoğrafı üzerinde doğrudan OpenCV ön işleme + PaddleOCR çalıştırmak için (`backend/` veya proje kök dizininden):

```powershell
backend\.venv\Scripts\python.exe backend\scripts\run_ocr_sample.py <etiket_fotografi.jpg>
```

### 3. Otomatik Testler

Tüm backend testlerini (görüntü işleme, OCR, ayrıştırma, LLM güvenlik kilitleri, analiz, profil ve API — toplam **91 test**) çalıştırmak için:

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

Yalnızca görüntü işleme ve OCR testleri için:

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_vision_pipeline.py backend\tests\test_ocr_service.py -v
```

### 4. Android Uygulaması

Ön koşullar: JDK 17 ve Android SDK (API 35).

1. `android/` klasörünü **Android Studio** ile açın ve Gradle Sync işleminin tamamlanmasını bekleyin.
2. Debug APK derlemek için (`android/` içinden):

```powershell
.\gradlew.bat :app:assembleDebug
```

Farklı bir backend adresi (ör. yerel sunucu veya Azure Container Apps) ile derlemek için:

```powershell
.\gradlew.bat :app:assembleDebug "-PAPI_BASE_URL=https://<sunucu-adresi>/api/v1/"
```

---

## Bulut Dağıtımı (Docker & Azure Container Apps)

- `backend/Dockerfile` üzerinden kapsayıcı (container) imajı üretilir.
- `.github/workflows/` iş akışı, `main` dalına yapılan push işlemlerinde Docker imajını otomatik derleyip **GitHub Container Registry (GHCR)** üzerine yükler.
- Üretim ortamında backend, **Azure Container Apps** üzerinde çalışır; `LLM_API_KEY` gizli anahtarı Azure Secret olarak tanımlanır.

---

## Güvenlik ve Bilgilendirme

- API anahtarları ve `.env` dosyaları `.gitignore` kapsamındadır; kaynak koduna veya Android APK dosyasına gömülmez.
- **Yenir mi?** bilgilendirme amaçlıdır ve tıbbi tavsiye niteliği taşımaz. Alerji ve sağlık hassasiyetleri için ürün ambalajındaki orijinal bilginin kullanıcı tarafından kontrol edilmesi esastır.
