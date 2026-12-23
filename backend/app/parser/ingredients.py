"""İçindekiler listesi, alerjen ve katkı maddesi (E-kodu) ayrıştırıcısı."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.parser.normalizer import clean_ocr_text, fold_turkish
from app.schemas.label import AdditiveMention

# Öncelikli Türkçe içindekiler başlıkları (OCR harf sapmaları dahil)
_TR_INGREDIENT_HEADER_RE = re.compile(
    r"(?:icindek(?:iler|iter|leri|lier|ller|iier|er)|"
    r"iindekiler|indekiler|lcindek(?:iler|iier|ier)|cindek(?:er|ler)|"
    r"bilesenler|bilesen)\b"
)

# Yalnızca metinde hiç Türkçe başlık/ipucu bulunamadığında yedek olarak kullanılır
_EN_INGREDIENT_HEADER_RE = re.compile(r"\bingredients?\b")

# Başlık okunamadığında içindekiler listesinin başladığını gösteren güçlü ifadeler.
# (fold_turkish uygulanmış küçük harfli biçimler)
_INGREDIENT_CUE_RE = re.compile(
    r"(?:homojenize|pastorize|icme suyu|sofra tuzu|kultur|kulturu|"
    r"bitkisel yag|bugday unu|nisasta|glikoz surubu|emulgator|"
    r"asitlik duzenleyici|renklendirici|topaklanmayi onleyici)"
)

_SECTION_STOP_MARKERS = (
    "besin degerleri",
    "besin ogeleri",
    "enerji ve besin",
    "enerjive besin",
    "nutrition",
    "nutritive value",
    # Yabancı dil içindekiler / ürün başlıkları (Türkçe blok sonrası sızıntıyı keser)
    "en ingredients",
    "ingredients:",
    "ingredients ",
    "terkibi",
    "zutaten",
    "ingredienti",
    "ingredientes",
    "sastojci",
    "slozeni",
    "состав",
    "allergen warning",
    "allergenxebardarligi",
    "quru meyveli",
    "yulafli baton",
    "puff pastry",
    "pistachio filled",
    "milk chocolate",
    "caramel filling",
    "caramel fing",
    # Türkçe alerjen, beyan ve saklama/üretici durdurucuları
    "kutu acilmadigi",
    "acildiktan sonra",
    "alerjen",
    "iz miktarda",
    "izmiktarda",
    "lz miktarda",
    "eser miktarda",
    "esermiktarda",
    "eser mktarda",
    "esermktarda",
    "eserkada",
    "esemktarda",
    "may contain",
    "contains trace",
    "kakao kuru madde",
    "sut kuru madde",
    "kuru maddesi",
    "kuru madde icermektedir",
    "urunlerimizin hicbir",
    "domuz yagi",
    "ve katkilari yoktur",
    "toplam urunde",
    "saklama kosul",
    "kokusuz yerde",
    "muhafaza",
    "ambalaj",
    "tuketim",
    "tuketici iletisim",
    "net miktar",
    "net agirlik",
    "mensei",
    "mense ulke",
    "ithalatci",
    "dis ticaret",
    "ticaret a.s",
    "mah.",
    "sokak no",
    "cadde no",
    "uretici",
    "uretic:",
    "uretic ",
    "isletme kayit",
    "uretim yeri",
    "uretim tarihi",
    "turk gida kodeksi",
    "gida isletmecisi",
    "tavsiye edilen",
    "tavsiye eden",
    "parti no",
    "bu urun",
    "urunun uretildigi",
)

# Çok dilli etiketlerde Türkçe bölüm bitip yabancı dil satırı başladığında tespit için
_FOREIGN_LANG_TAG_RE = re.compile(
    r"(?<!\w)(?:en|gb|uk|de|fr|az|ru|ar|nl|es|it)\s*[:\-]\s*(?:ingredients?|zutaten|terkibi|\w+)"
)
# İki noktasız büyük harfli ülke/dil rozeti (ör. ". GB Biscuit...", ". EN Hazelnut...", ". DE Haselnuss...")
# Türkçe küçük harfli "en az", "de", "az" kelimeleriyle çakışmaması için orijinal büyük harfte aranır.
_UPPER_LANG_BADGE_RE = re.compile(
    r"(?:^|(?<=[.!?;\n])\s*)(?:EN|GB|UK|DE|FR|NL|RU|AZ|AR|ARB|ES|IT|RO|BG)\s+(?=[A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,})"
)
_TURKISH_DIACRITIC_RE = re.compile(r"[çğıİöşüÇĞÖŞÜ]")
# TGK çikolata/süt kuru maddesi beyanı cümlesi (içindekiler bittikten sonra gelir)
_CODEX_DECLARATION_RE = re.compile(
    r"(?<!\w)(?:(?:sutlu|bitter|beyaz)\s+)?cikolata\s+(?:min\.?|en\s+az)\s*%"
)
_ENGLISH_ONLY_FOOD_WORDS: frozenset[str] = frozenset(
    {
        "wheat",
        "flour",
        "sugar",
        "vegetable",
        "fats",
        "fat",
        "oil",
        "oils",
        "sunflower",
        "powder",
        "butter",
        "skimmed",
        "whole",
        "milk",
        "salt",
        "salted",
        "flavourings",
        "flavouring",
        "flavorings",
        "flavoring",
        "emulsifier",
        "lecithin",
        "raising",
        "agents",
        "starch",
        "modified",
        "whey",
        "cream",
        "cocoa",
        "extract",
        "hydrogenated",
        "disodium",
        "ammonium",
        "sodium",
        "bicarbonate",
        "carbonate",
        "seasoning",
        "water",
        "lentils",
        "carrot",
        "turmeric",
        "biscuit",
        "biscuits",
        "sticks",
        "coated",
        "chocolate",
        "coconut",
        "wafer",
        "wafers",
        "filled",
        "hazelnut",
        "hazelnuts",
        "pistachio",
        "almond",
        "almonds",
        "peanut",
        "peanuts",
        "potato",
        "chips",
        "crackers",
        "cookie",
        "cookies",
        "cake",
        "syrup",
        "fruit",
        "juice",
        "honey",
        "oats",
        "rice",
        "corn",
        "vanilla",
        "with",
        "contains",
    }
)
_TURKISH_ONLY_FOOD_WORDS: frozenset[str] = frozenset(
    {
        "bugday",
        "unu",
        "seker",
        "bitkisel",
        "yag",
        "yaglar",
        "yagi",
        "sut",
        "sutu",
        "suttozu",
        "tuz",
        "aroma",
        "verici",
        "vericiler",
        "emulgator",
        "lesitini",
        "kabarticilar",
        "nisasta",
        "peyniralti",
        "ekstrakti",
        "yumurta",
        "fistik",
        "fistigi",
        "findik",
        "mercimek",
        "su",
        "ceviz",
        "cevizi",
        "cikolata",
        "biskuvi",
        "tozu",
        "surubu",
        "icerir",
        "icerebilir",
    }
)

_E_CODE_PATTERN = re.compile(
    r"\bE[\s\-]?([1-9]\d{2,3}[a-zA-Z]?)\b(?!\s*(?:g|gr|mg|ml|kcal|kj)\b)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class IngredientsParseResult:
    """İçindekiler ayrıştırma çıktısı."""

    ingredients_raw: str | None
    ingredients: list[str]
    allergens: list[str]
    additives: list[AdditiveMention]
    warnings: list[str]


def _first_stop_index(folded: str, *, allow_english_content: bool = False) -> int | None:
    """Metin içinde geçen ilk bölüm sonu/beyan/yabancı dil işaretçisinin konumunu döndürür."""
    earliest: int | None = None
    for stop in _SECTION_STOP_MARKERS:
        if allow_english_content and stop in (
            "en ingredients",
            "ingredients:",
            "ingredients ",
            "puff pastry",
            "pistachio filled",
            "milk chocolate",
            "caramel filling",
            "caramel fing",
        ):
            continue
        match = re.search(rf"(?<!\w){re.escape(stop)}", folded)
        if match is not None and (earliest is None or match.start() < earliest):
            earliest = match.start()

    if not allow_english_content:
        codex_match = _CODEX_DECLARATION_RE.search(folded)
        if codex_match is not None and (earliest is None or codex_match.start() < earliest):
            earliest = codex_match.start()
        lang_match = _FOREIGN_LANG_TAG_RE.search(folded)
        if lang_match is not None and (earliest is None or lang_match.start() < earliest):
            earliest = lang_match.start()
        # Tek bir satırda Türkçe gıda terimi olmadan >=3 güçlü İngilizce içerik kelimesi
        # geçiyorsa (ör. "Wheat Flour, Vegetable Fats, Sugar, Whole Milk Powder...")
        # Türkçe bölüm bitmiş, İngilizce bölüm başlamış demektir.
        words = re.findall(r"[a-z]+", folded)
        en_hits = sum(1 for w in words if w in _ENGLISH_ONLY_FOOD_WORDS)
        tr_hits = sum(1 for w in words if w in _TURKISH_ONLY_FOOD_WORDS)
        if en_hits >= 3 and tr_hits == 0:
            return 0
    else:
        # İngilizce yedek bölümde araya sonradan Türkçe ürün/içerik başlığı karışırsa dur
        tr_match = re.search(
            r"(?<!\w)(?:icindekiler|karameldolgulu|tam\s*yagli|enerji\s*ve\s*besin)",
            folded,
        )
        if tr_match is not None and (earliest is None or tr_match.start() < earliest):
            earliest = tr_match.start()

    return earliest


def _trim_foreign_trailing_sentences(raw_block: str) -> str:
    """Türkçe içindekiler bloğundan sonra nokta/rozet ile başlayan yabancı dil cümlelerini keser.

    Ürüne özel başlık ezberlemeden, Türkçe harf/kelime içermeyen ve >=2 İngilizce gıda
    kelimesi barındıran devam cümlelerini veya büyük harfli dil rozetlerini (GB/EN/DE/FR/AZ...)
    genel kural olarak sınırlar.
    """
    if not raw_block:
        return raw_block

    badge_match = _UPPER_LANG_BADGE_RE.search(raw_block)
    if badge_match is not None and badge_match.start() > 0:
        raw_block = raw_block[: badge_match.start()].strip()

    # Cümle sınırlarından (". " sonrası büyük harf) bölüp ilk yabancı dil cümlesinde kes
    split_positions = [0]
    for idx in range(len(raw_block)):
        if _is_sentence_break(raw_block, idx):
            split_positions.append(idx + 1)

    for pos in split_positions[1:]:
        segment = raw_block[pos:].strip()
        if not segment:
            continue
        if _TURKISH_DIACRITIC_RE.search(segment):
            continue
        words = re.findall(r"[a-z]+", fold_turkish(segment))
        if not words:
            continue
        en_hits = sum(1 for w in words if w in _ENGLISH_ONLY_FOOD_WORDS)
        tr_hits = sum(1 for w in words if w in _TURKISH_ONLY_FOOD_WORDS)
        if en_hits >= 2 and tr_hits == 0:
            return raw_block[: pos - 1].strip()

    return raw_block


def _extract_section_after_header(
    text: str,
    *,
    header_re: re.Pattern[str] = _TR_INGREDIENT_HEADER_RE,
    allow_english_content: bool = False,
) -> str | None:
    """İlgili başlık sonrasındaki bloğu sonraki bölüm/yabancı dil sınırına kadar alır."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return None

    lines = cleaned.splitlines()
    collected: list[str] = []
    started = False

    for line in lines:
        folded = fold_turkish(line)

        if not started:
            match = header_re.search(folded)
            if match is None:
                continue
            started = True
            # Aynı satırda başlıktan sonrasını al (":" veya boşluk temizle)
            after = line[match.end() :].lstrip(" :.-")
            if after:
                stop_idx = _first_stop_index(
                    fold_turkish(after), allow_english_content=allow_english_content
                )
                if stop_idx is not None:
                    after = after[:stop_idx].strip()
                    if after:
                        collected.append(after)
                    break
                collected.append(after)
            continue

        stop_idx = _first_stop_index(
            folded, allow_english_content=allow_english_content
        )
        if stop_idx is not None:
            prefix = line[:stop_idx].strip()
            if prefix:
                collected.append(prefix)
            break
        collected.append(line)

    if not started:
        return None

    raw_block = " ".join(collected).strip()
    if raw_block:
        # Satır sonuna denk gelip iki satıra bölünmüş durdurucu ifadeleri (ör. "kakao\nkuru maddesi",
        # "milk\nchocolate") birleşik metin üzerinde de kes.
        joined_stop = _first_stop_index(
            fold_turkish(raw_block), allow_english_content=allow_english_content
        )
        if joined_stop is not None and joined_stop > 0:
            raw_block = raw_block[:joined_stop].strip()
        if not allow_english_content:
            raw_block = _trim_foreign_trailing_sentences(raw_block)
    # Sondaki tek noktayı temizle
    return raw_block.rstrip(".") if raw_block else None


# Akıllı ":" kuralında içindekiler başlığı OLMAYAN meta veri/uyarı önekleri
_NON_INGREDIENT_COLON_PREFIX_RE = re.compile(
    r"(?:alerjen|allergen|muhafaza|saklama|uretici|uretic|gida\s+isletm|adres|"
    r"tel|telefon|faks|fax|e[\-\s]?posta|mail|merkez|tett|stt|parti|lot|net\b|"
    r"mense|origin|enerji|energy|yag\b|fat\b|doymus|karbonhidrat|seker|protein|"
    r"tuz\b|salt\b|lif\b|hazirla|prepare|ingredients?|terkibi|zutaten|kayit|"
    r"onay|urun|product|gosterge|parametre|baharat|corbanizi|tip\b|cesit|"
    r"emulgator|emulgz|kabartici|aroma|katki|ref\.?no|prod\.?code|no\b)",
    re.IGNORECASE,
)
_FOOD_SIGNAL_RE = re.compile(
    r"(?:%|\be[\s\-]?[1-9]\d{2,3}[a-z]?\b|\b(?:seker|unu|yag|yagi|yaglar|sut|sutu|suttozu|sutozu|"
    r"kakao|tuz|tuzu|hurma|huma|nisasta|nisastalar|aroma|emulgator|lesitin|lesitini|mercimek|"
    r"cikolata|findik|fistik|fistigi|badem|ceviz|susam|soya|yumurta|bugday|yulaf|cavdar|arpa|"
    r"misir|patates|pirinc|irmik|su|krema|peynir|peyniralti|yogurt|laktoz|tereyag|tereyagi|"
    r"sadeyag|palm|aycicek|zeytinyag|zeytinyagi|kanola|shea|glikoz|glukoz|fruktoz|"
    r"maltodekstrin|surup|surubu|pekmez|pekmezi|bal|toz|tozu|ekstrakt|ekstrakti|ozut|ozutu|"
    r"sirke|biber|sogan|sogani|sarimsak|kimyon|karabiber|nane|tarcin|zerdecal|hardal|kereviz|"
    r"kabartici|kabarticilar|asit|asitlik|koruyucu|renklendirici|kivam|antioksidan|glutamat|"
    r"karbonat|bikarbonat|fosfat|difosfat|pirofosfat|polifosfat|sitrik|laktik|benzoat|sorbat|"
    r"ksantan|guar|pektin|vitamin|vitamini|mineral|minerali|demir|kalsiyum|lif|lifi|pure|puresi|"
    r"konsantre|konsantresi|konsantreleri|cilek|muz|elma|portakal|hindistan|limon|havuc|"
    r"domates|salca|salcasi|maya|kultur|kulturu|probiyotik|kadayif|spirulina|vanilin|vanilya|"
    r"karamel|hindiba|hashas|keten|keciboynuzu|uzum|uzumu|chia|yabanmersini|feslegen|pirasa|"
    r"bogurtlen|ahududu|tavuk|balik|baharat|cesni|cesnisi|tapyoka|silikon|edta))",
    re.IGNORECASE,
)


def has_food_signal(item: str) -> bool:
    """Bir öğenin gerçek gıda bileşeni sinyali taşıyıp taşımadığını kontrol eder."""
    folded = fold_turkish(item)
    if not folded:
        return False
    return bool(_FOOD_SIGNAL_RE.search(folded))


def _extract_section_after_smart_colon(text: str) -> str | None:
    """'İçindekiler' kelimesi kırpılıp/bozulup sadece ':' kaldıysa (ör. 'er: Hurma, ... (%25)') bölümü kurtarır."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return None

    lines = cleaned.splitlines()
    for idx, line in enumerate(lines):
        colon_pos = line.find(":")
        if colon_pos < 0 or colon_pos > 42:
            continue
        prefix_raw = line[:colon_pos].strip()
        prefix_folded = fold_turkish(prefix_raw)
        if _NON_INGREDIENT_COLON_PREFIX_RE.search(prefix_folded):
            continue

        after = line[colon_pos + 1 :].strip()
        # ":" sonrası virgüllü gıda bileşeni veya % içermiyorsa içindekiler başlığı sayma
        preview = after
        if not preview and idx + 1 < len(lines):
            preview = lines[idx + 1].strip()
        preview_folded = fold_turkish(preview)
        if "," not in preview or not _FOOD_SIGNAL_RE.search(preview_folded):
            continue
        # İngilizce bloksa yedek İngilizce ayrıştırıcıya bırak
        en_words = re.findall(r"[a-z]+", preview_folded)
        if (
            sum(1 for w in en_words if w in _ENGLISH_ONLY_FOOD_WORDS) >= 3
            and sum(1 for w in en_words if w in _TURKISH_ONLY_FOOD_WORDS) == 0
        ):
            continue

        collected: list[str] = []
        if after:
            stop_idx = _first_stop_index(fold_turkish(after))
            if stop_idx is not None:
                after = after[:stop_idx].strip()
                if after:
                    collected.append(after)
                raw_block = " ".join(collected).strip()
                return _trim_foreign_trailing_sentences(raw_block).rstrip(".") if raw_block else None
            collected.append(after)

        for next_line in lines[idx + 1 :]:
            stop_idx = _first_stop_index(fold_turkish(next_line))
            if stop_idx is not None:
                part = next_line[:stop_idx].strip()
                if part:
                    collected.append(part)
                break
            collected.append(next_line)

        raw_block = " ".join(p for p in collected if p).strip()
        if raw_block:
            joined_stop = _first_stop_index(fold_turkish(raw_block))
            if joined_stop is not None and joined_stop > 0:
                raw_block = raw_block[:joined_stop].strip()
            raw_block = _trim_foreign_trailing_sentences(raw_block)
        if raw_block:
            return raw_block.rstrip(".")
    return None


def _extract_section_from_cues(text: str) -> str | None:
    """'İçindekiler' başlığı okunamadıysa belirgin içerik satırının başından itibaren bölümü çıkarır."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return None

    lines = cleaned.splitlines()
    for idx, line in enumerate(lines):
        folded = fold_turkish(line)
        match = _INGREDIENT_CUE_RE.search(folded)
        if match is None:
            continue

        # İpucu kelimesi satırın ortasındaysa ve öncesinde virgüllü gerçek gıda
        # bileşenleri varsa ("Beyaz çikolata (%28), şeker, emülgatör...") satır başından al;
        # öncesinde yalnızca bozuk başlık kırıntısı varsa ("dekile Homojenize...") ipucundan başla.
        start_pos = match.start()
        before_cue = line[: match.start()]
        before_folded = fold_turkish(before_cue)
        colon_before = before_cue.rfind(":")
        if colon_before >= 0:
            prefix_folded = fold_turkish(before_cue[:colon_before])
            if not _NON_INGREDIENT_COLON_PREFIX_RE.search(prefix_folded):
                start_pos = colon_before + 1
        elif (
            "," in before_cue
            and _FOOD_SIGNAL_RE.search(before_folded)
            and _first_stop_index(before_folded) is None
        ):
            start_pos = 0

        first_part = line[start_pos:].strip()
        collected: list[str] = []

        # Hemen üstteki 1-2 satır da virgüllü bileşen satırıysa (başlık kırpılmışsa) geri dönüp dahil et
        if start_pos == 0:
            back_lines: list[str] = []
            for prev_idx in range(idx - 1, max(-1, idx - 3), -1):
                prev = lines[prev_idx].strip()
                prev_f = fold_turkish(prev)
                if (
                    not prev
                    or _first_stop_index(prev_f) is not None
                    or "," not in prev
                    or not _FOOD_SIGNAL_RE.search(prev_f)
                ):
                    break
                back_lines.append(prev)
            collected.extend(reversed(back_lines))

        if first_part:
            stop_idx = _first_stop_index(fold_turkish(first_part))
            if stop_idx is not None:
                first_part = first_part[:stop_idx].strip()
                if first_part:
                    collected.append(first_part)
                raw_block = " ".join(p for p in collected if p).strip()
                return _trim_foreign_trailing_sentences(raw_block).rstrip(".") if raw_block else None
            collected.append(first_part)

        for next_line in lines[idx + 1 :]:
            stop_idx = _first_stop_index(fold_turkish(next_line))
            if stop_idx is not None:
                prefix = next_line[:stop_idx].strip()
                if prefix:
                    collected.append(prefix)
                break
            collected.append(next_line)

        raw_block = " ".join(part for part in collected if part).strip()
        if raw_block:
            joined_stop = _first_stop_index(fold_turkish(raw_block))
            if joined_stop is not None and joined_stop > 0:
                raw_block = raw_block[:joined_stop].strip()
            raw_block = _trim_foreign_trailing_sentences(raw_block)
        if raw_block:
            return raw_block.rstrip(".")
    return None


def _is_sentence_break(raw_block: str, idx: int) -> bool:
    """Nokta sonrası yeni cümle başlıyorsa (büyük harf, % veya rakam) sınır sayar."""
    if raw_block[idx] != ".":
        return False
    if idx > 0 and raw_block[idx - 1].isdigit():
        return False
    if idx + 1 >= len(raw_block) or not raw_block[idx + 1].isspace():
        return False
    next_idx = idx + 1
    while next_idx < len(raw_block) and raw_block[next_idx].isspace():
        next_idx += 1
    if next_idx >= len(raw_block):
        return False
    next_char = raw_block[next_idx]
    return next_char.isupper() or next_char == "%" or next_char.isdigit()


def _find_matched_paren_indices(raw_block: str, max_span: int = 180) -> tuple[set[int], set[int]]:
    """Yalnızca gerçekten kapanan ve makul uzunluktaki parantez çiftlerini bulur.

    OCR'da kapanışı kaybolmuş tekil bir '(' tüm kalan içindekiler listesini
    tek parçaya kilitlememelidir.
    """
    stack: list[tuple[int, str]] = []
    matched_open: set[int] = set()
    matched_close: set[int] = set()
    closing_for = {"(": ")", "[": "]"}

    for idx, char in enumerate(raw_block):
        if char in closing_for:
            stack.append((idx, closing_for[char]))
        elif char in (")", "]"):
            for s_idx in range(len(stack) - 1, -1, -1):
                open_idx, expected = stack[s_idx]
                if expected == char:
                    if idx - open_idx <= max_span:
                        matched_open.add(open_idx)
                        matched_close.add(idx)
                    del stack[s_idx:]
                    break
    return matched_open, matched_close


def split_ingredients_respecting_parens(raw_block: str) -> list[str]:
    """Parantez içindeki alt bileşenleri bölmeden virgül/noktalı virgüle göre ayırır.

    OCR bazı virgülleri kaçırdığında cümle sonu noktaları ("... çilek. %3 ...")
    veya ardışık "organik" niteleyicileri de yeni madde sınırı kabul edilir.
    Kapanışı OCR'da kaybolmuş yetim parantezler listeyi kilitlemez.
    """
    if not raw_block:
        return []

    matched_open, matched_close = _find_matched_paren_indices(raw_block)
    items: list[str] = []
    current: list[str] = []
    depth = 0

    for idx, char in enumerate(raw_block):
        if idx in matched_open:
            depth += 1
            current.append(char)
        elif idx in matched_close:
            depth = max(0, depth - 1)
            current.append(char)
        elif (
            depth == 0
            and char == ","
            and 0 < idx < len(raw_block) - 1
            and raw_block[idx - 1].isdigit()
            and raw_block[idx + 1].isdigit()
        ):
            # "%28,8" gibi ondalık virgülü madde ayırıcısı sayma
            current.append(char)
        elif depth == 0 and (
            char in (",", ";") or _is_sentence_break(raw_block, idx)
        ):
            candidate = "".join(current).strip(" .")
            if candidate:
                items.append(candidate)
            current = []
        else:
            current.append(char)

    tail = "".join(current).strip(" .")
    if tail:
        items.append(tail)

    expanded: list[str] = []
    for item in items:
        cleaned_item = re.sub(r"^\([^)]{1,40}\)\s*:\s*", "", item).strip()
        if cleaned_item:
            expanded.extend(_split_repeated_organic(cleaned_item))
    return expanded


def _split_repeated_organic(item: str) -> list[str]:
    """Virgülü kaçmış "organik X organik Y" ifadesini iki maddeye ayırır."""
    starts = [
        match.start()
        for match in re.finditer(r"(?i)(?<!\S)organik(?=\s)", item)
        if match.start() == 0 or item[match.start() - 1].isspace()
    ]
    if len(starts) < 2:
        return [item]

    pieces: list[str] = []
    prefix = item[: starts[0]].strip(" ,;.")
    if prefix:
        pieces.append(prefix)
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(item)
        piece = item[start:end].strip(" ,;.")
        if piece:
            pieces.append(piece)
    return pieces


def _is_non_ingredient_claim(item: str) -> bool:
    """İçindekiler listesine karışan "kakao kuru maddesi en az %50" gibi beyanları eler."""
    folded = fold_turkish(item)
    return "kuru maddesi" in folded or bool(re.search(r"en az\s*%", folded))


_ADDRESS_OR_METADATA_NOISE_RE = re.compile(
    r"(?:www\.|https?://|\S+@\S+|\.com(?:\.tr)?\b|"
    r"\bmah\.|\bmahallesi\b|\bcad\.|\bcaddesi\b|\bsok\.|\bsk\.|\bsokak\b|"
    r"\bbulvar[iı]?\b|\bblv\.|\bno\s*:\s*\d+|\bkat\s*:\s*\d+|\bdaire\s*:\s*\d+|"
    r"\borganize\s+sanayi\b|\bsanayi\s+bolge|\bosb\b|\bkume\s+evleri\b|"
    r"\bsan\.?\s*ve\s*tic\.?|\btic\.?\s*a\.?\s*s\.?\b|\bltd\.?\s*sti\.?\b|"
    r"(?:^|\s)a\.?\s*s\.?(?:$|\s)|"
    r"\bgida\s+san\b|\bgida\s+isletmecisi\b|\bisletme\s+kayit|\bmersis\b|"
    r"\btarim\s+urunleri\b|\bgida\s+urunleri\b|\bdis\s+ticaret\b|\bpazarlama\b|"
    r"\bticaret\b|\bsanayi\b|\banonim\s+sirket|\blimited\s+sirket|\bholding\b|"
    r"\bithalatci\b|\buretici\s*(?:firma|adi|adresi)?\s*:|\bmensei?\s*:|\bmense\s+ulke\b|"
    r"\bturkiye[' ]?de\s+uretil|\bturk\s+gida\s+kodeks|\btebligine\s+uygun|"
    r"\btuketici\s+iletisim|\bmusteri\s+hizmet|\bbilgi\s+hatti|\biletisim\s+merkezi|\b444\s*\d{2}\s*\d{2}|"
    r"\b0\s*800\b|\b0\s*21[26]\b|\b0\s*312\b|\b0\s*232\b|\btel\s*:|\bfaks\s*:|\bfax\s*:|"
    r"\btavsiye\s+edilen\s+tuketim|\bson\s+tuketim|\btett\b|\bparti\s*no\b|\blot\s*:|"
    r"\bserin\s+ve\s+(?:kuru|rutubetsiz)|\bmuhafaza\s+ediniz|\bbuzdolabinda\b|"
    r"\bsaklayiniz\b|\bmaruz\s+birakmayiniz|\bacildiktan\s+sonra|"
    r"\bnet\s+(?:agirlik|miktar)|\bambalaj\s+uzerinde|\bburadan\s+aciniz|\bopen\s+here|"
    r"\bgeri\s+donusum|\bplastik\b|\bafiyet\s+olsun|\bhazirlamak\s+icin|\bkaynayana\s+kadar|"
    r"\benerji\s+ve\s+besin|\bbesin\s+(?:ogeleri|degerleri)|\b100\s*g\s+icin|\b100\s*ml\s+icin|"
    r"\breferans\s+alim|\bbeslenme\s+referans|\bgunluk\s+karsilama|"
    r"\bdomuz\s*yag|\bkatkilari\s+yoktur|\btrans\s+yag\s+icermez|\bhelal\b|"
    r"\bsertifika\b|\biso\s*\d{4}|\bifs\s+|\bfsc\b|\bbelgelendirilmis|\bstandartlarina\s+gore|"
    r"\bref\.?\s*no\b|\bkod\s*no\b|\b(?:bis|ts)\s*\d{3,4}\b|"
    r"\b(?:may\s+contain|store\s+in|best\s+before|keep\s+away|produced\s+by|nutrition\s+facts)\b|"
    r"\b\d{5}\s+[a-z]+(?:/[a-z]+)?|"
    r"\b(?:istanbul|ankara|izmir|bursa|eskisehir|gaziantep|kocaeli|konya|antalya|mersin|"
    r"sakarya|balikesir|nevsehir|manisa|tekirdag|besiktas|umraniye|sancaktepe|beykoz|sehitkamil)\s*/\s*[a-z]+)",
    re.IGNORECASE,
)

_STANDALONE_NON_FOOD_TOKENS = frozenset(
    {
        "turkiye",
        "turkey",
        "polonya",
        "almanya",
        "italya",
        "belcika",
        "hollanda",
        "fransa",
        "istanbul",
        "ankara",
        "izmir",
        "bursa",
        "eskisehir",
        "gaziantep",
        "besiktas",
        "umraniye",
        "sancaktepe",
        "beykoz",
        "plastik",
        "kagit",
        "ambalaj",
        "barkod",
        "orijin",
        "mensei",
        "uretici",
        "ithalatci",
        "iletisim",
    }
)


def is_address_or_metadata_noise(item: str) -> bool:
    """Kapsüllere sızabilecek adres, firma, telefon, barkod, saklama ve yasal beyan satırlarını yakalar."""
    folded = fold_turkish(item)
    if not folded:
        return True
    # En az 2 harf içermeyen saf sayı/barkod/gramaj parçaları (ör. '8690526065533', '142g', '34349')
    if sum(1 for ch in folded if "a" <= ch <= "z") < 2:
        return True
    cleaned_single = re.sub(r"[^a-z\s]", "", folded).strip()
    if cleaned_single in _STANDALONE_NON_FOOD_TOKENS:
        return True
    return bool(_ADDRESS_OR_METADATA_NOISE_RE.search(folded))


def repair_ingredient_punctuation(item: str) -> str:
    """Bileşen metnindeki tek taraflı/kapanmamış veya yetim parantezleri dengeler.

    Ör: 'soya(lesitin' -> 'soya(lesitin)', 'krema tozu (süt' -> 'krema tozu (süt)',
        'modifiye nişasta (tapyoka))' -> 'modifiye nişasta (tapyoka)'.
    """
    text = re.sub(r"\s+", " ", item).strip(" ,;.-–—")
    if not text:
        return ""

    # Köşeli parantezleri normal paranteze normalize et
    text = text.replace("[", "(").replace("]", ")")

    # Eşleşmeyen kapanma parantezlerini temizle, açık kalanları sonda kapat
    chars: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            chars.append(ch)
        elif ch == ")":
            if depth > 0:
                depth -= 1
                chars.append(ch)
            # depth == 0 iken gelen yetim ')' atlanır
        else:
            chars.append(ch)

    repaired = "".join(chars).strip(" ,;.-–—")
    if depth > 0:
        repaired = repaired.rstrip(" ,;:") + (")" * depth)

    # Boş parantez '()' kalmışsa temizle
    repaired = re.sub(r"\(\s*\)", "", repaired)
    repaired = re.sub(r"\s+", " ", repaired).strip(" ,;.-–—")
    return repaired


def extract_e_codes(text: str) -> list[AdditiveMention]:
    """Metindeki E-kodlarını (ör. E322, E 330, E150d) normalize ederek çıkarır."""
    if not text:
        return []

    mentions: list[AdditiveMention] = []
    seen_codes: set[str] = set()

    for match in _E_CODE_PATTERN.finditer(text):
        code_suffix = match.group(1)
        # Rakam + varsa küçük harf alt tipi (ör. E150d)
        normalized = f"E{code_suffix[:-1]}{code_suffix[-1].lower()}" if code_suffix[-1].isalpha() else f"E{code_suffix}"
        if normalized in seen_codes:
            continue
        seen_codes.add(normalized)
        mentions.append(
            AdditiveMention(code=normalized, raw_text=match.group(0).strip())
        )

    return mentions


def _extract_allergens(text: str) -> list[str]:
    """Alerjen uyarısı ve 'iz/eser miktarda ... içerebilir' cümlelerini yakalar."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return []

    # Alerjen cümlesinden önce aynı satıra karışmış içindekiler parçası varsa
    # ("...Demir Minerali.Eser miktarda fındık") alerjen ifadesini tetikleyiciden başlat.
    start_markers = (
        "alerjen",
        "iz miktarda",
        "izmiktarda",
        "eser miktarda",
        "esermiktarda",
        "may contain",
        "contains trace",
    )
    detection_markers = start_markers + ("icerebilir",)

    allergens: list[str] = []
    for line in cleaned.splitlines():
        folded = fold_turkish(line)
        if any(marker in folded for marker in detection_markers):
            entry = line.strip()
            if not entry:
                continue
            start_match = next(
                (
                    match
                    for marker in start_markers
                    if (match := re.search(re.escape(marker), folded))
                    is not None
                ),
                None,
            )
            if start_match is not None and start_match.start() > 0:
                prefix = entry[: start_match.start()].rstrip()
                looks_like_ingredient_prefix = len(prefix) > 80 or any(
                    ch in prefix for ch in ",%"
                )
                if prefix.endswith((".", "!")) and (
                    looks_like_ingredient_prefix or start_match.group(0) == "alerjen"
                ):
                    entry = entry[start_match.start() :].lstrip(" .,;:-")
                elif start_match.group(0) == "alerjen":
                    entry = entry[start_match.start() :].lstrip(" .,;:-")
            if not entry:
                continue
            if folded.strip(" .") == "icerebilir" and allergens:
                if not allergens[-1].rstrip().endswith((".", "!")):
                    allergens[-1] = f"{allergens[-1]} {entry}"
                continue
            if entry not in allergens:
                allergens.append(entry)
    return allergens


def parse_ingredients_text(
    text: str,
    assume_direct_ingredients_list: bool = False,
) -> IngredientsParseResult:
    """Etiket metninden içindekiler listesini, alerjenleri ve E-kodlarını ayrıştırır."""
    cleaned = clean_ocr_text(text)
    warnings: list[str] = []

    if not cleaned:
        return IngredientsParseResult(
            ingredients_raw=None,
            ingredients=[],
            allergens=[],
            additives=[],
            warnings=["İçindekiler metni boş."],
        )

    section = _extract_section_after_header(
        cleaned, header_re=_TR_INGREDIENT_HEADER_RE, allow_english_content=False
    )
    if section is None:
        section = _extract_section_after_smart_colon(cleaned)
        if section is not None:
            warnings.append(
                "İçindekiler başlığı kısmen okunabildi; ':' işaretinden sonraki bileşen listesi ayrıştırıldı."
            )
    if section is None:
        section = _extract_section_from_cues(cleaned)
        if section is not None:
            warnings.append(
                "İçindekiler başlığı okunamadı; içindekiler listesi metindeki belirgin "
                "içerik ifadelerinden başlatılarak ayrıştırıldı."
            )
    if section is None:
        section = _extract_section_after_header(
            cleaned, header_re=_EN_INGREDIENT_HEADER_RE, allow_english_content=True
        )
        if section is not None:
            warnings.append(
                "Türkçe içindekiler başlığı tespit edilemedi; yabancı dildeki 'Ingredients' "
                "bölümü yedek olarak ayrıştırıldı."
            )
    used_direct_fallback = False
    if section is None and assume_direct_ingredients_list:
        # Kullanıcı ayrı içindekiler fotoğrafı çektiğinde başlık kesilmiş olabilir;
        # ancak yalnızca metin gerçekten gıda bileşeni sinyali taşıyorsa kabul et
        # (sadece adres/firma/barkod okunmuşsa içindekilere dökme).
        candidate_direct = " ".join(cleaned.splitlines()).strip().rstrip(".")
        direct_candidates = [
            repaired
            for raw_item in split_ingredients_respecting_parens(candidate_direct)
            if not _is_non_ingredient_claim(raw_item)
            and not is_address_or_metadata_noise(raw_item)
            and (repaired := repair_ingredient_punctuation(raw_item))
        ]
        if any(has_food_signal(item) for item in direct_candidates):
            section = candidate_direct
            used_direct_fallback = True
            warnings.append(
                "İçindekiler başlığı açıkça okunamadı; metnin tamamı içindekiler olarak ayrıştırıldı."
            )

    if section is None:
        return IngredientsParseResult(
            ingredients_raw=None,
            ingredients=[],
            allergens=_extract_allergens(cleaned),
            additives=extract_e_codes(cleaned),
            warnings=["Metin içinde 'İçindekiler' bölümü tespit edilemedi."],
        )

    ingredients = [
        repaired
        for raw_item in split_ingredients_respecting_parens(section)
        if not _is_non_ingredient_claim(raw_item)
        and not is_address_or_metadata_noise(raw_item)
        and (repaired := repair_ingredient_punctuation(raw_item))
        and (not used_direct_fallback or has_food_signal(repaired))
    ]
    additives = extract_e_codes(section)
    allergens = _extract_allergens(cleaned)

    return IngredientsParseResult(
        ingredients_raw=section,
        ingredients=ingredients,
        allergens=allergens,
        additives=additives,
        warnings=warnings,
    )
