"""OCR etiket metni temizleme ve Türkçe eşleştirme yardımcıları."""

from __future__ import annotations

import re
import unicodedata

_FOLD_MAP = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "İ": "i",
        "I": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
        # PaddleOCR denemelerinde gözlemlenen olası diakritik sapmalar
        "č": "g",
        "Č": "g",
        "ć": "c",
        "Ć": "c",
        "ș": "s",
        "Ș": "s",
        "ț": "t",
        "Ț": "t",
    }
)


def fold_turkish(text: str) -> str:
    """Anahtar kelime eşleştirmesi için metni küçük harfli ASCII eşdeğerine indirger."""
    translated = text.translate(_FOLD_MAP)
    # Kalan Latin aksanlarını (ū, ā, á, é, Í vb.) NFKD ile taban harfe indirge
    decomposed = unicodedata.normalize("NFKD", translated)
    stripped = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return stripped.lower()


# Yalnızca etiketlerde sık geçen ve diakritiği düşmüş hali başka bir Türkçe
# kelimeyle karışmayan sözcükler. Anahtar: fold_turkish çıktısı, değer: doğru yazım.
_TR_WORD_FIXES: dict[str, str] = {
    "icindekiler": "içindekiler",
    "icerik": "içerik",
    "icerir": "içerir",
    "icerebilir": "içerebilir",
    "icecek": "içecek",
    "icme": "içme",
    "besin": "besin",
    "deger": "değer",
    "degerleri": "değerleri",
    "enerji": "enerji",
    "yag": "yağ",
    "yaglar": "yağlar",
    "yagli": "yağlı",
    "yaghi": "yağlı",
    "yaghii": "yağlı",
    "yagsiz": "yağsız",
    "doymus": "doymuş",
    "doymamis": "doymamış",
    "karbonhidrat": "karbonhidrat",
    "seker": "şeker",
    "sekeri": "şekeri",
    "sekerler": "şekerler",
    "sekerli": "şekerli",
    "sekersiz": "şekersiz",
    "yagi": "yağı",
    "fistigi": "fıstığı",
    "findigi": "fındığı",
    "sutu": "sütü",
    "degeri": "değeri",
    "miktari": "miktarı",
    "ureticisi": "üreticisi",
    "isletmesi": "işletmesi",
    "kayitli": "kayıtlı",
    "kakao": "kakao",
    "lif": "lif",
    "protein": "protein",
    "tuz": "tuz",
    "sodyum": "sodyum",
    "porsiyon": "porsiyon",
    "gunluk": "günlük",
    "alerjen": "alerjen",
    "alerjenler": "alerjenler",
    "uyari": "uyarı",
    "uyarisi": "uyarısı",
    "eser": "eser",
    "miktarda": "miktarda",
    "uretim": "üretim",
    "uretici": "üretici",
    "isletme": "işletme",
    "kayit": "kayıt",
    "mensei": "menşei",
    "muhafaza": "muhafaza",
    "kosul": "koşul",
    "kosullar": "koşullar",
    "kosullari": "koşulları",
    "buzdolabi": "buzdolabı",
    "buzdolabinda": "buzdolabında",
    "saklayiniz": "saklayınız",
    "saklayin": "saklayın",
    "tuketiniz": "tüketiniz",
    "tuketim": "tüketim",
    "urun": "ürün",
    "urunleri": "ürünleri",
    "gida": "gıda",
    "sut": "süt",
    "yogurt": "yoğurt",
    "tereyagi": "tereyağı",
    "peynir": "peynir",
    "bugday": "buğday",
    "misir": "mısır",
    "findik": "fındık",
    "fistik": "fıstık",
    "badem": "badem",
    "cilek": "çilek",
    "seftali": "şeftali",
    "kayisi": "kayısı",
    "uzum": "üzüm",
    "cikolata": "çikolata",
    "biskuvi": "bisküvi",
    "salca": "salça",
    "tursu": "turşu",
    "zeytinyagi": "zeytinyağı",
    "recel": "reçel",
    "cay": "çay",
    "kamis": "kamış",
    "kamisi": "kamışı",
    "organik": "organik",
    "rafine": "rafine",
    "edilmemis": "edilmemiş",
    "edilmis": "edilmiş",
    "katki": "katkı",
    "maddesi": "maddesi",
    "maddeleri": "maddeleri",
    "renklendirici": "renklendirici",
    "koruyucu": "koruyucu",
    "emulgator": "emülgatör",
    "stabilizator": "stabilizatör",
    "nisasta": "nişasta",
    "tahil": "tahıl",
    "cavdar": "çavdar",
    "pirinc": "pirinç",
    "sivi": "sıvı",
    "kati": "katı",
    "pastorize": "pastörize",
    "pastorie": "pastörize",
    "inek": "inek",
    "lnek": "inek",
    "kultur": "kültür",
    "kulturu": "kültürü",
    "kuturu": "kültürü",
    "gunes": "güneş",
    "gormeyen": "görmeyen",
    "dogrudan": "doğrudan",
    "isigina": "ışığına",
    "birakmayiniz": "bırakmayınız",
    "turk": "türk",
    "tebligine": "tebliğine",
    "cocuklar": "çocuklar",
    "yutmayiniz": "yutmayınız",
    "kucuk": "küçük",
    "parcalar": "parçalar",
    "bogulma": "boğulma",
    "aycicek": "ayçiçek",
    "cekirdegi": "çekirdeği",
    "suttozu": "süttozu",
    "kabartici": "kabartıcı",
    "kabarticilar": "kabartıcılar",
    "ekstrakti": "ekstraktı",
    "peyniralti": "peyniraltı",
    "tarcin": "tarçın",
    "kremali": "kremalı",
    "fistikli": "fıstıklı",
    "duzenleyici": "düzenleyici",
    "duzenleyiciler": "düzenleyiciler",
    "arttirici": "arttırıcı",
    "arttiricilar": "arttırıcılar",
    "kivam": "kıvam",
    "karisim": "karışım",
    "karisimi": "karışımı",
    "yarim": "yarım",
    "kirmizi": "kırmızı",
    "koyulastirilmis": "koyulaştırılmış",
    "ogutulmus": "öğütülmüş",
    "kurutulmus": "kurutulmuş",
    "sogani": "soğanı",
    "yerfistigi": "yerfıstığı",
    "keciboynuzu": "keçiboynuzu",
    "hashas": "haşhaş",
    "uzumu": "üzümü",
    "puresi": "püresi",
}

_TR_LETTER_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def _turkish_upper(text: str) -> str:
    """Türkçe kurallarıyla büyük harfe çevirir (i -> İ, ı -> I)."""
    return text.replace("i", "İ").replace("ı", "I").upper()


def _match_case(original: str, fixed: str) -> str:
    """Düzeltilmiş kelimeyi özgün kelimenin büyük/küçük harf düzenine uyarlar."""
    if original.isupper():
        return _turkish_upper(fixed)
    if original[:1].isupper():
        first = {"i": "İ", "ı": "I"}.get(fixed[0], fixed[0].upper())
        return first + fixed[1:]
    return fixed


def restore_turkish_diacritics(text: str) -> tuple[str, int]:
    """OCR'da düşen Türkçe diakritikleri sözlükten geri yükler.

    Yalnızca sözlükteki tam kelime eşleşmeleri değiştirilir; sayılar, bilinmeyen
    kelimeler ve marka adları korunur. Dönen ikinci değer değiştirilen kelime sayısıdır.
    """
    if not text:
        return text, 0

    changes = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal changes
        token = match.group(0)
        if len(token) < 3:
            return token
        fixed = _TR_WORD_FIXES.get(fold_turkish(token))
        if not fixed:
            return token
        matched = _match_case(token, fixed)
        if matched == token:
            return token
        changes += 1
        return matched

    return _TR_LETTER_RE.sub(replace, text), changes


def clean_ocr_text(text: str) -> str:
    """Satır sonu tirelemelerini ve fazla boşlukları temizler, satır yapısını korur."""
    if not text:
        return ""

    # Satır sonundaki kelime bölme tirelerini birleştir (ör. "buğ-\nday" -> "buğday")
    normalized = re.sub(r"([A-Za-zÇĞİÖŞÜçğıöşü])-\s*\n\s*([A-Za-zÇĞİÖŞÜçğıöşü])", r"\1\2", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.splitlines()]
    return "\n".join(line for line in lines if line)


def parse_number_token(token: str) -> float | None:
    """Türkçe virgüllü veya noktalı sayı metnini float değere çevirir."""
    cleaned = token.strip().replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None
