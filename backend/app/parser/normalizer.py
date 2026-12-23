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
        # Azerice çok dilli etiketlerde geçen schwa harfi (ör. "Tərkibi")
        "ə": "e",
        "Ə": "e",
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
    "yaj": "yağ",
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
    "ekstrak": "ekstraktı",
    "sutozu": "süttozu",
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
    "urunu": "ürünü",
    "uretilmis": "üretilmiş",
    "pirasa": "pırasa",
    "bogurtlen": "böğürtlen",
    "sutlu": "sütlü",
    "dogal": "doğal",
    "citir": "çıtır",
    "kadayif": "kadayıf",
    "parcaciklari": "parçacıkları",
    "kabuklu": "kabuklu",
    "meyveler": "meyveler",
    "meyveleri": "meyveleri",
    "sogan": "soğan",
    "sarimsak": "sarımsak",
    "havuc": "havuç",
    "zerdecal": "zerdeçal",
    "asitligi": "asitliği",
    "aromasi": "aroması",
    "konsantresi": "konsantresi",
    "konsantreleri": "konsantreleri",
    "vericiler": "vericiler",
    "vericisi": "vericisi",
    "bitkisel": "bitkisel",
    "hidrojenize": "hidrojenize",
    "lesitin": "lesitin",
    "lesitini": "lesitini",
    "kitlesi": "kitlesi",
    "tatlandirilmis": "tatlandırılmış",
    "tatlandirici": "tatlandırıcı",
    "kavrulmus": "kavrulmuş",
    "disodyum": "disodyum",
    "monosodyum": "monosodyum",
    "amonyum": "amonyum",
    "potasyum": "potasyum",
    "kalsiyum": "kalsiyum",
    "difosfat": "difosfat",
    "pirofosfat": "pirofosfat",
    "karbonat": "karbonat",
    "glutamat": "glutamat",
    "guanilat": "guanilat",
    "inosinat": "inosinat",
    "maltodekstrin": "maltodekstrin",
    "spirulina": "spirulina",
    "mercimek": "mercimek",
    "nohut": "nohut",
    "yulaf": "yulaf",
    "ezmesi": "ezmesi",
    "gevregi": "gevreği",
    "koku": "kökü",
    "hindiba": "hindiba",
    "hurma": "hurma",
    "pekmezi": "pekmezi",
    "tohumu": "tohumu",
    "keten": "keten",
    "biber": "biber",
    "karabiber": "karabiber",
    "kimyon": "kimyon",
    "nane": "nane",
    "feslegen": "fesleğen",
    "salcasi": "salçası",
    "domates": "domates",
    "sirke": "sirke",
    "ozutu": "özütü",
    "iyotlu": "iyotlu",
    "sofra": "sofra",
    "laktoz": "laktoz",
    "yumurta": "yumurta",
    "soya": "soya",
    "susam": "susam",
    "kereviz": "kereviz",
    "hardal": "hardal",
    "kanola": "kanola",
    "palm": "palm",
    "shea": "shea",
    "modifiye": "modifiye",
    "homojenize": "homojenize",
    "bikarbonat": "bikarbonat",
    "pirofosfat": "pirofosfat",
    "krem": "krem",
    "krema": "krema",
    # Başka bir Türkçe kelimeyle çakışma ihtimali sıfır olan, gerçek etiketlerde
    # sık gözlemlenen belirgin OCR harf sapmaları:
    "yagl": "yağlı",
    "emulgz": "emülgatör",
    "kabartialar": "kabartıcılar",
    "arttrclar": "arttırıcılar",
    "paim": "palm",
    "sutzu": "süttozu",
    "suozu": "süttozu",
    "fistikh": "fıstıklı",
    "parcacikian": "parçacıkları",
    "koyulastinlmis": "koyulaştırılmış",
    "ekstrak": "ekstraktı",
    "eksrak": "ekstraktı",
}

# Bitişik okunan yaygın gıda bileşenlerini sözlük eşleştirmesinden önce güvenli biçimde ayırır.
_JOINED_FOOD_SPLITS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bBitkisel[Yy]a[gğ]\b"), "Bitkisel Yağ"),
    (re.compile(r"\bbitkiselya[gğ]\b"), "bitkisel yağ"),
    (re.compile(r"\bYulafEzmesi\b"), "Yulaf Ezmesi"),
    (re.compile(r"\byulafezmesi\b"), "yulaf ezmesi"),
    (re.compile(r"\bSütTozu\b"), "Süt Tozu"),
    (re.compile(r"\bTamBu[gğ]day\b"), "Tam Buğday"),
    (re.compile(r"\bBu[gğ]dayUnu\b"), "Buğday Unu"),
    (re.compile(r"\bAromaVericiler\b"), "Aroma Vericiler"),
    (re.compile(r"\bKakaoYa[gğ][ıi]\b"), "Kakao Yağı"),
    (re.compile(r"\bKakaoKitlesi\b"), "Kakao Kitlesi"),
    (re.compile(r"\bmodifiyeni[sş]?asta\b", re.IGNORECASE), "modifiye nişasta"),
    # OCR'da "ğ+ı" harfleri sıkça "j" olarak birleşir ("kakao yaj" -> "kakao yağı")
    (
        re.compile(
            r"\b(kakao|palm|ay[cç]i[cç]ek|zeytin|s[uü]t|f[ıi]nd[ıi]k|kanola|m[ıi]s[ıi]r|soya|susam|domuz)\s+yaj\b",
            re.IGNORECASE,
        ),
        r"\1 yağı",
    ),
    (
        re.compile(
            r"\b(bitkisel|sade|doymu[sş]|doymam[ıi][sş]|trans|s[ıi]v[ıi]|kat[ıi]|toplam)\s+yaj\b",
            re.IGNORECASE,
        ),
        r"\1 yağ",
    ),
)

# Kontrollü Levenshtein (fuzzy) düzeltmede hedef alınacak, başka kelimelerle
# çakışma riski çok düşük (>= 5 harfli) ayırt edici Türkçe gıda etiketi terimleri.
_FUZZY_TARGET_KEYS: tuple[str, ...] = (
    "zeytinyagi",
    "tereyagi",
    "aycicek",
    "cekirdegi",
    "ekstrakti",
    "kabarticilar",
    "arttiricilar",
    "emulgator",
    "stabilizator",
    "duzenleyici",
    "renklendirici",
    "koruyucu",
    "konsantresi",
    "konsantreleri",
    "suttozu",
    "peyniralti",
    "kulturu",
    "pastorize",
    "homojenize",
    "koyulastirilmis",
    "kurutulmus",
    "ogutulmus",
    "tatlandirilmis",
    "parcaciklari",
    "maltodekstrin",
    "hidrojenize",
    "disodyum",
    "monosodyum",
    "difosfat",
    "pirofosfat",
    "karbonat",
    "glutamat",
    "guanilat",
    "inosinat",
    "lesitini",
    "spirulina",
    "bitkisel",
    "vericiler",
    "kitlesi",
    "tarcin",
    "bogurtlen",
    "meyveler",
    "kabuklu",
    "kirmizi",
    "fistigi",
    "fistikli",
    "yerfistigi",
    "keciboynuzu",
    "sarimsak",
    "zerdecal",
    "mercimek",
    "bugday",
    "cikolata",
    "nisasta",
    "sekerler",
    "doymus",
    "karbonhidrat",
    "uretilmis",
    "urunleri",
    "icindekiler",
    "icerebilir",
    "miktarda",
    "alerjen",
)

# Zaten geçerli olan (Türkçe/İngilizce gıda veya ek almış) kelimeleri fuzzy
# düzeltmeden koru; böylece doğru bir kelime asla yanlışlıkla başka kelimeye dönmez.
_FUZZY_PROTECTED_WORDS: frozenset[str] = frozenset(
    {
        "su",
        "unu",
        "tuzu",
        "suyu",
        "tozu",
        "yagi",
        "sutu",
        "kuru",
        "taze",
        "sade",
        "yarim",
        "tam",
        "ici",
        "icin",
        "olarak",
        "kadar",
        "sonra",
        "once",
        "ancak",
        "fakat",
        "daha",
        "diger",
        "tum",
        "butun",
        "icin",
        "aroma",
        "verici",
        "minerali",
        "vitamin",
        "gluten",
        "vegan",
        "freeze",
        "wheat",
        "flour",
        "sugar",
        "water",
        "vegetable",
        "sunflower",
        "canola",
        "butter",
        "powder",
        "skimmed",
        "whole",
        "cream",
        "cocoa",
        "lactose",
        "lecithin",
        "flavouring",
        "flavourings",
        "emulsifier",
        "raising",
        "agents",
        "carbonate",
        "sodium",
        "ammonium",
        "disodium",
        "diphosphate",
        "extract",
        "starch",
        "modified",
        "seasoning",
        "citric",
        "acidity",
        "regulator",
        "silicon",
        "dioxide",
        "potato",
        "tapioca",
        "peanut",
        "sesame",
        "celery",
        "lentils",
        "carrot",
        "turmeric",
        "pistachio",
        "pastry",
        "chocolate",
        "caramel",
        "filling",
        "strawberry",
        "organic",
        "unrefined",
        "natural",
        "milk",
        "salt",
        "palm",
        "olein",
        "shea",
        "guar",
        "pectin",
        "protein",
        "fibre",
        "fiber",
        "energy",
        "saturated",
        "saturates",
        "carbohydrate",
        "sugars",
        "contains",
        "traces",
        "allergen",
        "warning",
        "sutas",
        "ulker",
        "knorr",
        "calve",
        "heinz",
        "yayla",
        "zuber",
        "cappy",
        "haribo",
        "harras",
        "yorukoglu",
    }
)


def _levenshtein_bounded(a: str, b: str, max_dist: int) -> int:
    """Üst sınırlı Levenshtein düzenleme mesafesi (eşik aşılırsa max_dist+1 döner)."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > max_dist:
        return max_dist + 1
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * lb
        row_min = i
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            val = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
            curr[j] = val
            if val < row_min:
                row_min = val
        if row_min > max_dist:
            return max_dist + 1
        prev = curr
    return prev[lb]


# Kökü zaten geçerli bir gıda kelimesi olup Türkçe çekim eki almış sözcükleri
# fuzzy düzeltmeyle köke geri kesmemek için korunan yaygın ekler.
_TR_INFLECTION_SUFFIXES: tuple[str, ...] = (
    "i",
    "u",
    "si",
    "su",
    "in",
    "un",
    "nin",
    "nun",
    "li",
    "lu",
    "ci",
    "cu",
    "da",
    "de",
    "ta",
    "te",
    "dan",
    "den",
    "tan",
    "ten",
    "lar",
    "ler",
    "lari",
    "leri",
    "dir",
    "dur",
    "tir",
    "tur",
    "ya",
    "ye",
    "na",
    "ne",
)


def _fuzzy_match_food_word(folded_token: str) -> str | None:
    """Sözlükte tam eşleşmeyen bozuk gıda kelimesini yüksek güvenle bulur.

    Yanlış pozitifleri önlemek için:
    - En az 5 harfli olmalı ve korumalı kelimeler arasında olmamalıdır.
    - Geçerli bir gıda kelimesi + Türkçe çekim eki (ör. "meyveler" + "i") bozulmaz.
    - 5-7 harfte yalnızca 1 düzenleme mesafesi ve benzersiz en iyi eşleşme gerekir.
    - 8+ harfte en fazla 2 mesafe, >= 0.78 benzerlik ve benzersiz en iyi eşleşme gerekir.
    """
    n = len(folded_token)
    if n < 5 or folded_token in _FUZZY_PROTECTED_WORDS:
        return None

    for key in _FUZZY_TARGET_KEYS:
        if folded_token.startswith(key) and folded_token[len(key) :] in _TR_INFLECTION_SUFFIXES:
            return None

    max_dist = 1 if n <= 7 else 2
    best_key: str | None = None
    best_dist = max_dist + 1
    second_best = max_dist + 1

    for key in _FUZZY_TARGET_KEYS:
        if abs(len(key) - n) > max_dist:
            continue
        dist = _levenshtein_bounded(folded_token, key, max_dist)
        if dist > max_dist:
            continue
        # Kısa (5-7 harf) kelimelerde ilk veya son harf tutmalıdır (rastgele çakışmayı önler)
        if n <= 7 and folded_token[0] != key[0] and folded_token[-1] != key[-1]:
            continue
        # 8+ harfte benzerlik oranı en az %78 olmalıdır
        max_len = max(n, len(key))
        if (1.0 - dist / max_len) < 0.78:
            continue
        if dist < best_dist:
            second_best = best_dist
            best_dist = dist
            best_key = key
        elif dist < second_best:
            second_best = dist

    # Yalnızca açıkça tekil (belirsiz olmayan) kazanan varsa düzelt
    if best_key is not None and best_dist < second_best:
        return _TR_WORD_FIXES.get(best_key)
    return None


def _split_joined_food_words(text: str) -> tuple[str, int]:
    """OCR'da boşluğu düşmüş belirgin gıda bileşenlerini güvenli biçimde ayırır."""
    changes = 0
    result = text
    for pattern, replacement in _JOINED_FOOD_SPLITS:
        updated, count = pattern.subn(replacement, result)
        if count:
            result = updated
            changes += count
    return result, changes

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
    """OCR'da düşen Türkçe diakritikleri ve belirgin gıda kelimesi sapmalarını düzeltir.

    Önce sözlükteki tam eşleşmeler, ardından yalnızca yüksek güvenli benzersiz
    gıda terimi yakın eşleşmeleri (fuzzy) uygulanır; sayılar, bilinmeyen kelimeler
    ve marka adları korunur. Dönen ikinci değer değiştirilen kelime sayısıdır.
    """
    if not text:
        return text, 0

    working, changes = _split_joined_food_words(text)

    def replace(match: re.Match[str]) -> str:
        nonlocal changes
        token = match.group(0)
        if len(token) < 3:
            return token
        folded = fold_turkish(token)
        fixed = _TR_WORD_FIXES.get(folded)
        if not fixed:
            fixed = _fuzzy_match_food_word(folded)
        if not fixed:
            return token
        matched = _match_case(token, fixed)
        if matched == token:
            return token
        changes += 1
        return matched

    return _TR_LETTER_RE.sub(replace, working), changes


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
