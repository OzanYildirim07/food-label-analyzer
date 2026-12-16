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
4. **Metin Okuma (PaddleOCR - Aşama 2):** İyileştirilmiş görüntülerden satır ve güven skorlarıyla ham metin çıkarılır. Okunamayan alanlar tahmin edilmez; düşük güvenli alanlar işaretlenir.
5. **Ayrıştırma ve Normalizasyon (Parser - Aşama 3):** Ham metin yapılandırılmış alanlara (enerji, yağ, doymuş yağ, karbonhidrat, şeker, protein, tuz, lif, içindekiler, E-kodları) dönüştürülür. Referans birimi (`100g`, `100ml`, `porsiyon`) korunur.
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
| 413 | `file_too_large` | Yükleme boyut sınırı aşıldı |
| 415 | `unsupported_media_type` | Görsel olmayan içerik türü |
| 422 | `validation_error` | İstek modeli/alan doğrulaması başarısız |
| 422 | `missing_image` | Görsel yüklenen uç noktaya hiç fotoğraf gönderilmedi |
| 422 | `unknown_category` | Bilinmeyen `category_id` |
| 503 | `ocr_engine_error` | OCR motoru başlatılamadı veya çıkarım hatası |
| 500 | `internal_error` | Beklenmeyen sunucu hatası |
