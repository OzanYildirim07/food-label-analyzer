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

## 3. Planlanan API Uç Noktaları (v1)

| Yöntem | Yol | Durum | Açıklama |
|---|---|---|---|
| `GET` | `/api/v1/health` | Aşama 1 (Aktif) | Servis sağlık kontrolü |
| `GET` | `/api/v1/info` | Aşama 1 (Aktif) | Uygulama meta verisi ve planlanan yollar |
| `POST` | `/api/v1/ocr/extract` | Aşama 5 (Planlı) | Etiket fotoğrafından ön işleme + OCR + ayrıştırılmış taslak veri |
| `POST` | `/api/v1/analyze` | Aşama 5 (Planlı) | Doğrulanmış etiket verisi üzerinden kategori bazlı analiz |
| `POST` | `/api/v1/analyze/from-images` | Aşama 5 (Planlı) | Tek istekte görüntüden doğrudan OCR + analiz |
| `GET` | `/api/v1/categories` | Aşama 5 (Planlı) | Desteklenen ürün kategorileri ve meta verileri |
