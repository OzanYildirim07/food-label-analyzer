"""OCR satır kutularından sütun ve tablo satırı farkındalıklı metin düzeni üretimi.

PaddleOCR iki sütunlu besin tablolarında etiketi ve değeri farklı sıralarda
döndürebilir ya da yan yana sütunların satırlarını birbirine karıştırabilir.
Bu modül, satırların konum kutularını (bounding box) kullanarak sayfayı dikey
boşluklara göre sütunlara ayırır; her sütunda aynı yükseklikteki hücreleri
soldan sağa birleştirir. Ayrı sütuna düşen sayısal tablo değerleri, solundaki
besin etiketi/başlığı satırıyla dikey hizada ise o satıra bağlanır. Böylece
"Enerji (kcal/kj)" ile "569/2384" gibi etiket-değer çiftleri ayrı satırlara
düşmeden tek tablo satırı olur.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.ocr.models import OcrLine
from app.parser.normalizer import fold_turkish

# Aynı satır sayılması için dikey kesişimin kısa kutunun yüksekliğine oranı
_ROW_OVERLAP_RATIO = 0.5

_NUMERIC_CELL_RE = re.compile(
    r"^(?:"
    # İki birimli enerji çifti: "481,1 (kcal) 2010,6 (kJ)", "25 kcal/100 kJ"
    r"[<>]?\s*\d+(?:[.,]\d+)?\s*\(?\s*(?:kcal|kj)\s*\)?\s*(?:/|\s)\s*"
    r"\d+(?:[.,]\d+)?\s*\(?\s*(?:kcal|kj|k)\s*\)?"
    r"|"
    # Oran / iki sütunlu değer: "569/2384"
    r"[<>]?\s*\d+(?:[.,]\d+)?\s*/\s*\d+(?:[.,]\d+)?\s*"
    r"(?:g|gr|mg|kg|ml|l|kcal|kj)?"
    r"|"
    # Tek değer: "39g", "0,25 g", "100g" (6+ haneli birimsiz sayılar telefon/barkod olduğu için hariç)
    r"[<>]?\s*(?:\d{1,4}(?:[.,]\d+)?\s*(?:g|gr|mg|kg|ml|l|kcal|kj)?|"
    r"\d+(?:[.,]\d+)?\s*(?:g|gr|mg|kg|ml|l|kcal|kj))"
    r"|"
    # OCR'ın ondalık kısmı okuyamadığı eksik kesir: "1/"
    r"[<>]?\s*\d+(?:[.,]\d+)?\s*/"
    r")$",
    re.IGNORECASE,
)
# Değerin bağlanabileceği sol hücreler: besin tablosu etiketleri ve başlıkları
_TABLE_LABEL_RE = re.compile(
    r"(?:enerji|energy|kalori|besin|nutrition|yag|fat|doymus|saturated|"
    r"karbonhidrat|carbohydrate|seker|sugar|lif\b|fiber|fibre|protein|"
    r"tuz|salt|sodyum|sodium|porsiyon|portion)",
    re.IGNORECASE,
)
# Tablo başlığı satırları ("Besin Değerleri", "ENERGY AND NUTRITIONAL FACTS")
# değer hedefi olmamalıdır; aksi halde eğik tabloda ilk değer başlığa bağlanır.
_TABLE_HEADER_RE = re.compile(
    r"(?:enerji\s*(?:ve\s*)?(?:besin|nutrition)|"
    r"energy\s*(?:and\s*)?(?:besin|nutrition)|"
    r"besin\s*(?:deger|oge|icer)|"
    r"nutrition(?:al)?\s*(?:fact|value|info)|"
    r"nutrition\s*(?:and\s*)?energy)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class _BoxedLine:
    line: OcrLine
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def height(self) -> int:
        return max(1, self.y2 - self.y1)

    @property
    def width(self) -> int:
        return max(1, self.x2 - self.x1)


@dataclass(slots=True)
class _VisualRow:
    """Aynı yükseklik bandındaki hücrelerin soldan sağa birleşimi."""

    lines: list[_BoxedLine] = field(default_factory=list)
    text: str = ""

    @property
    def y1(self) -> int:
        return min(entry.y1 for entry in self.lines)

    @property
    def y2(self) -> int:
        return max(entry.y2 for entry in self.lines)

    @property
    def height(self) -> int:
        return max(1, self.y2 - self.y1)

    def refresh_text(self) -> None:
        self.text = " ".join(
            entry.line.text.strip()
            for entry in sorted(self.lines, key=lambda e: e.x1)
            if entry.line.text.strip()
        )


def _to_boxed(line: OcrLine) -> _BoxedLine | None:
    if not line.box or len(line.box) < 4:
        return None
    x1, y1, x2, y2 = (int(v) for v in line.box[:4])
    if x2 <= x1 or y2 <= y1:
        return None
    return _BoxedLine(line=line, x1=x1, y1=y1, x2=x2, y2=y2)


def _detect_column_ranges(lines: list[_BoxedLine]) -> list[tuple[int, int]]:
    """Satırların sol kenar (x1) kümelerinden sütun aralıkları çıkarır.

    Tüm kutuların x kapsamına bakmak yerine sol kenarları kümelemek, iki sütun
    arasına taşan tek bir satırın (ör. sağ üstteki web adresi) sütunları
    birleştirmesini önler.
    """
    heights = sorted(entry.height for entry in lines)
    median_height = heights[len(heights) // 2] if heights else 20
    tolerance = max(12, int(round(median_height * 0.7)))

    starts = sorted(entry.x1 for entry in lines)
    clusters: list[list[int]] = [[starts[0], starts[0]]]
    for x1 in starts[1:]:
        if x1 - clusters[-1][1] > tolerance:
            clusters.append([x1, x1])
        else:
            clusters[-1][1] = x1
    return [(start, end) for start, end in clusters]


def _column_index(entry: _BoxedLine, columns: list[tuple[int, int]]) -> int:
    for idx, (start, end) in enumerate(columns):
        if start <= entry.x1 <= end:
            return idx
    return min(
        range(len(columns)),
        key=lambda idx: min(
            abs(entry.x1 - columns[idx][0]), abs(entry.x1 - columns[idx][1])
        ),
    )


def _vertical_overlap_ok(a_top: int, a_bottom: int, b_top: int, b_bottom: int) -> bool:
    overlap = min(a_bottom, b_bottom) - max(a_top, b_top)
    if overlap <= 0:
        return False
    min_height = min(max(1, a_bottom - a_top), max(1, b_bottom - b_top))
    return overlap >= _ROW_OVERLAP_RATIO * min_height


def _horizontally_separated(a: _BoxedLine, b: _BoxedLine) -> bool:
    """İki kutu yatayda büyük ölçüde üst üste binmiyorsa aynı satırın parçası olabilir.

    Eğik uzun satırların eksen hizalı kutuları dikeyde örtüşür; bu durumda
    kutular yatayda da örtüştüğü için ardışık satırlar birleştirilmemelidir.
    """
    overlap = min(a.x2, b.x2) - max(a.x1, b.x1)
    if overlap <= 0:
        return True
    return overlap < _ROW_OVERLAP_RATIO * min(a.width, b.width)


_NON_TABLE_SENTENCE_RE = re.compile(
    r"(?:domuz\s+yag|icermez|icerebilir|muhafaza|saklay|tuketim|ambalaj|uretici|alerjen|uyari|kodeks)",
    re.IGNORECASE,
)


def _is_table_label(row: _VisualRow) -> bool:
    text = row.text.strip()
    # Uzun, virgüllü veya düz cümle (beyan/uyarı) satırları besin tablosu satır etiketi değildir.
    if len(text) > 55 or text.count(",") >= 2 or text.endswith("."):
        return False
    folded = fold_turkish(text)
    if _NON_TABLE_SENTENCE_RE.search(folded):
        return False
    return bool(_TABLE_LABEL_RE.search(folded)) and not bool(
        _TABLE_HEADER_RE.search(folded)
    )


def _group_rows(entries: list[_BoxedLine]) -> list[_VisualRow]:
    """Bir sütundaki satırları dikey örtüşmeye göre görsel satırlara gruplar."""
    ordered = sorted(entries, key=lambda e: ((e.y1 + e.y2) / 2.0, e.x1))
    rows: list[_VisualRow] = []

    for entry in ordered:
        placed = False
        for row in rows:
            if _vertical_overlap_ok(
                row.y1, row.y2, entry.y1, entry.y2
            ) and all(
                _horizontally_separated(existing, entry)
                for existing in row.lines
            ):
                row.lines.append(entry)
                placed = True
                break
        if not placed:
            rows.append(_VisualRow(lines=[entry]))

    for row in rows:
        row.lines.sort(key=lambda e: e.x1)
        row.refresh_text()
    rows.sort(key=lambda row: (row.y1, row.lines[0].x1))
    return rows


def _attach_inline_continuations(
    columns_rows: list[list[_VisualRow]],
    median_height: int,
) -> None:
    """Aynı paragraf satırında hemen sağa düşen devam kelimelerini sol satıra bağlar.

    Sol kenar (x1) kümelemesi, tek bir paragraf satırının sağ yarısında ayrı
    kutu olarak algılanan kelimeleri (ör. satır sonundaki 'yoğurt') yanlışlıkla
    ayrı sütun sayabilir. Sol satırın sağ kenarıyla (x2) arasındaki yatay boşluk
    normal kelime aralığındaysa bu kutu yeni bir sütun değil satırın devamıdır.
    """
    max_gap = max(18, int(round(median_height * 1.1)))

    for col_idx in range(1, len(columns_rows)):
        # Besin tablosu etiketlerini taşıyan sütunları sol metin sütununa yapıştırma.
        if any(
            _is_table_label(r) or _TABLE_HEADER_RE.search(fold_turkish(r.text))
            for r in columns_rows[col_idx]
        ):
            continue

        remaining: list[_VisualRow] = []
        for row in columns_rows[col_idx]:
            if _NUMERIC_CELL_RE.match(row.text.strip()):
                remaining.append(row)
                continue

            row_x1 = min(entry.x1 for entry in row.lines)
            row_x2 = max(entry.x2 for entry in row.lines)
            best_target: tuple[int, _VisualRow] | None = None

            for left_idx in range(col_idx - 1, -1, -1):
                for left in columns_rows[left_idx]:
                    # Sayısal tablo değerleri paragraf başlangıcı değildir; sağ sütun
                    # metinleri bunlara yapışırsa _attach_numeric_cells değeri eşleyemez.
                    if _NUMERIC_CELL_RE.match(left.text.strip()):
                        continue
                    if not _vertical_overlap_ok(left.y1, left.y2, row.y1, row.y2):
                        continue
                    left_x2 = max(entry.x2 for entry in left.lines)
                    gap = row_x1 - left_x2
                    # Eğik uzun satırlarda eksen hizalı kutular yatayda hafifçe örtüşebilir;
                    # sağ kutu belirgin biçimde sağa devam ediyorsa aynı satırın devamıdır.
                    if (
                        -int(median_height * 0.75) <= gap <= max_gap
                        and row_x2 > left_x2 + max(12, int(median_height * 0.5))
                    ):
                        if best_target is None or abs(gap) < abs(best_target[0]):
                            best_target = (gap, left)

            if best_target is not None:
                target = best_target[1]
                target.lines.extend(row.lines)
                target.lines.sort(key=lambda e: e.x1)
                target.refresh_text()
            else:
                remaining.append(row)

        columns_rows[col_idx] = remaining


_ROW_HAS_VALUE_RE = re.compile(
    r"(?:\d+(?:[.,]\d+)?\s*(?:g|gr|mg|kg|ml|l|kcal|kj)\b|(?:^|\s)\d+(?:[.,]\d+)?\s*$)",
    re.IGNORECASE,
)


_COLUMN_HEADER_100_RE = re.compile(r"^100\s*(?:g|gr|ml)$", re.IGNORECASE)


def _row_has_numeric_value(row: _VisualRow) -> bool:
    return bool(_ROW_HAS_VALUE_RE.search(row.text.strip()))


def _attach_numeric_cells(columns_rows: list[list[_VisualRow]]) -> None:
    """Ayrı sütuna düşen sayısal tablo değerlerini solundaki etiket satırına bağlar."""
    consumed_labels: set[int] = set()
    merged_numeric_cols: set[int] = set()

    for col_idx in range(1, len(columns_rows)):
        if col_idx in merged_numeric_cols:
            continue
        current_rows = columns_rows[col_idx]
        numeric_rows = [
            row
            for row in current_rows
            if _NUMERIC_CELL_RE.match(row.text.strip())
        ]
        if not numeric_rows:
            continue

        # Değerin bağlanacağı etiket sütunu: solundaki en yakın tablo etiketli sütun.
        # Girintili alt satırlar (ör. "Doymuş Yağ", "Şekerler") ayrı bir x1 sütununa
        # düştüğünde, yatayda örtüşen hemen solundaki ana etiket sütununu da havuza kat.
        anchor_idx: int | None = None
        for left_idx in range(col_idx - 1, -1, -1):
            if any(_is_table_label(left) for left in columns_rows[left_idx]):
                anchor_idx = left_idx
                break
        if anchor_idx is None:
            continue

        label_rows: list[_VisualRow] = list(columns_rows[anchor_idx])
        group_min_x = min(
            entry.x1
            for r in columns_rows[anchor_idx]
            if _is_table_label(r)
            for entry in r.lines
        )
        for prev_idx in range(anchor_idx - 1, -1, -1):
            prev_table_labels = [
                r for r in columns_rows[prev_idx] if _is_table_label(r)
            ]
            if not prev_table_labels:
                break
            prev_max_x = max(
                entry.x2 for r in prev_table_labels for entry in r.lines
            )
            if prev_max_x > group_min_x:
                label_rows.extend(columns_rows[prev_idx])
                group_min_x = min(
                    group_min_x,
                    min(entry.x1 for r in prev_table_labels for entry in r.lines),
                )
            else:
                break

        attached_ids: set[int] = set()

        # Etiket sütununun dikey bandı dışındaki uzak sayıları (ör. ambalaj üstündeki
        # ürün kodu "4002", geri dönüşüm kodu "21" veya telefon numarası) besin tablosuna
        # bağlamamak ve komşu sayısal sütunları çalmamak için önce dikey banda göre filtrele.
        all_table_labels = [row for row in label_rows if _is_table_label(row)]
        if not all_table_labels:
            continue
        label_heights = sorted(row.height for row in all_table_labels)
        median_lh = label_heights[len(label_heights) // 2]
        band_pad = max(36, int(round(median_lh * 2.2)))
        labels_min_y = min(row.y1 for row in all_table_labels) - band_pad
        labels_max_y = max(row.y2 for row in all_table_labels) + band_pad

        first_label_y1 = min(row.y1 for row in all_table_labels)
        band_numeric_rows = [
            row
            for row in numeric_rows
            if labels_min_y <= (row.y1 + row.y2) / 2.0 <= labels_max_y
            and not (
                _COLUMN_HEADER_100_RE.match(row.text.strip())
                and (row.y1 + row.y2) / 2.0 < first_label_y1
            )
        ]
        if not band_numeric_rows:
            continue

        # Ortalanmış veya sağa hizalı sayısal sütunlarda ("2380/571", "35,9", "53")
        # x1 farkı yüzünden birden fazla sütuna bölünmüş ama aynı dikey bantta yatayda
        # örtüşen sayısal hücreleri aynı değer sütunu havuzunda birleştir.
        source_col_indices = [col_idx]
        num_min_x = min(entry.x1 for r in band_numeric_rows for entry in r.lines)
        num_max_x = max(entry.x2 for r in band_numeric_rows for entry in r.lines)
        for next_idx in range(col_idx + 1, len(columns_rows)):
            next_nums = [
                row
                for row in columns_rows[next_idx]
                if _NUMERIC_CELL_RE.match(row.text.strip())
                and labels_min_y <= (row.y1 + row.y2) / 2.0 <= labels_max_y
                and not (
                    _COLUMN_HEADER_100_RE.match(row.text.strip())
                    and (row.y1 + row.y2) / 2.0 < first_label_y1
                )
            ]
            if not next_nums:
                continue
            next_min_x = min(entry.x1 for r in next_nums for entry in r.lines)
            next_max_x = max(entry.x2 for r in next_nums for entry in r.lines)
            vertically_disjoint = not any(
                _vertical_overlap_ok(a.y1, a.y2, b.y1, b.y2)
                for a in band_numeric_rows
                for b in next_nums
            )
            if (
                vertically_disjoint
                and next_min_x < num_max_x
                and next_max_x > num_min_x
            ):
                band_numeric_rows.extend(next_nums)
                source_col_indices.append(next_idx)
                merged_numeric_cols.add(next_idx)
                num_min_x = min(num_min_x, next_min_x)
                num_max_x = max(num_max_x, next_max_x)
            else:
                break

        # Halihazırda kendi değerini taşıyan girintili alt satırları (ör. "Doymuş Yağ 16.4g")
        # 1'e 1 sıra eşlemesinde boş etiketlerle karıştırma.
        unfilled_labels = [
            row
            for row in all_table_labels
            if id(row) not in consumed_labels and not _row_has_numeric_value(row)
        ]

        # Eğik fotoğraflarda etiket ve değer kutuları aynı tablo satırında dikeyde
        # kayabilir; satır sayıları eşitse ve her çift dikeyde yakınsa sıra eşlemesi güvenilirdir.
        if len(band_numeric_rows) >= 2 and unfilled_labels:
            span_y1 = min(row.y1 for row in band_numeric_rows)
            span_y2 = max(row.y2 for row in band_numeric_rows)
            band_labels = [
                row
                for row in unfilled_labels
                if min(row.y2, span_y2) - max(row.y1, span_y1) > 0
            ]
            if len(band_labels) == len(band_numeric_rows):
                ordered_labels = sorted(
                    band_labels, key=lambda row: (row.y1 + row.y2) / 2.0
                )
                ordered_values = sorted(
                    band_numeric_rows, key=lambda row: (row.y1 + row.y2) / 2.0
                )
                max_row_delta = max(45.0, median_lh * 2.5)
                if all(
                    abs(((lbl.y1 + lbl.y2) / 2.0) - ((val.y1 + val.y2) / 2.0))
                    <= max_row_delta
                    for lbl, val in zip(ordered_labels, ordered_values, strict=True)
                ):
                    for label_row, value_row in zip(
                        ordered_labels, ordered_values, strict=True
                    ):
                        label_row.lines.extend(value_row.lines)
                        label_row.refresh_text()
                        attached_ids.add(id(value_row))
                        consumed_labels.add(id(label_row))

        # Kalan değerler için dikey örtüşmeye dayalı eşleme (önce henüz değeri olmayan satırlar).
        for row in band_numeric_rows:
            if id(row) in attached_ids:
                continue
            candidates: list[tuple[int, float, float, _VisualRow]] = []
            for left in all_table_labels:
                if not _vertical_overlap_ok(left.y1, left.y2, row.y1, row.y2):
                    continue
                overlap = min(left.y2, row.y2) - max(left.y1, row.y1)
                ratio = overlap / max(1, min(left.height, row.height))
                center_delta = abs(
                    (left.y1 + left.y2) / 2.0 - (row.y1 + row.y2) / 2.0
                )
                is_unfilled = 1 if not _row_has_numeric_value(left) else 0
                candidates.append((is_unfilled, ratio, -center_delta, left))
            if not candidates:
                continue
            target = max(candidates, key=lambda item: (item[0], item[1], item[2]))[3]
            target.lines.extend(row.lines)
            target.refresh_text()
            attached_ids.add(id(row))
            consumed_labels.add(id(target))

        for src_idx in source_col_indices:
            columns_rows[src_idx] = [
                row for row in columns_rows[src_idx] if id(row) not in attached_ids
            ]


def layout_lines_to_text(lines: list[OcrLine]) -> str:
    """Konum kutusu olan OCR satırlarını sütun ve satır düzenine göre metne çevirir.

    Kutuları olmayan satırlar (ör. test stub'ları) geldiği sırayla sona eklenir.
    Hiçbir satırda kutu yoksa davranış eski ``"\\n".join`` ile aynıdır.
    """
    boxed: list[_BoxedLine] = []
    unboxed: list[OcrLine] = []

    for line in lines:
        entry = _to_boxed(line)
        if entry is None:
            unboxed.append(line)
        else:
            boxed.append(entry)

    output_lines: list[str] = []
    if boxed:
        columns = _detect_column_ranges(boxed)
        column_buckets: list[list[_BoxedLine]] = [[] for _ in columns]
        for entry in boxed:
            column_buckets[_column_index(entry, columns)].append(entry)

        columns_rows = [_group_rows(bucket) for bucket in column_buckets]
        heights = sorted(entry.height for entry in boxed)
        median_height = heights[len(heights) // 2] if heights else 20
        _attach_inline_continuations(columns_rows, median_height)
        _attach_numeric_cells(columns_rows)

        for rows in columns_rows:
            for row in rows:
                if row.text.strip():
                    output_lines.append(row.text.strip())

    output_lines.extend(line.text for line in unboxed if line.text.strip())
    return "\n".join(output_lines)
