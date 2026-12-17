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
    r"^[<>]?\s*\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)*\s*"
    r"(?:g|gr|mg|kg|ml|kcal|kj)?$",
    re.IGNORECASE,
)
# Değerin bağlanabileceği sol hücreler: besin tablosu etiketleri ve başlıkları
_TABLE_LABEL_RE = re.compile(
    r"(?:enerji|energy|kalori|besin|nutrition|yag|fat|doymus|saturated|"
    r"karbonhidrat|carbohydrate|seker|sugar|lif\b|fiber|fibre|protein|"
    r"tuz|salt|sodyum|sodium|porsiyon|portion)",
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


def _group_rows(entries: list[_BoxedLine]) -> list[_VisualRow]:
    """Bir sütundaki satırları dikey örtüşmeye göre görsel satırlara gruplar."""
    ordered = sorted(entries, key=lambda e: ((e.y1 + e.y2) / 2.0, e.x1))
    rows: list[_VisualRow] = []

    for entry in ordered:
        placed = False
        for row in rows:
            if _vertical_overlap_ok(row.y1, row.y2, entry.y1, entry.y2):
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


def _attach_numeric_cells(columns_rows: list[list[_VisualRow]]) -> None:
    """Ayrı sütuna düşen sayısal tablo değerlerini solundaki etiket satırına bağlar."""
    for col_idx in range(1, len(columns_rows)):
        current_rows = columns_rows[col_idx]
        remaining: list[_VisualRow] = []
        for row in current_rows:
            text = row.text.strip()
            if not _NUMERIC_CELL_RE.match(text):
                remaining.append(row)
                continue

            target: _VisualRow | None = None
            # Sayısal değer sütununun solunda araya giren dar sütunlar (ör. logo)
            # olabilir; tablo etiketi içeren ilk sütuna kadar geriye bakılır.
            for left_idx in range(col_idx - 1, -1, -1):
                left_rows = columns_rows[left_idx]
                has_table_labels = any(
                    _TABLE_LABEL_RE.search(fold_turkish(left.text))
                    for left in left_rows
                )
                target = next(
                    (
                        left
                        for left in left_rows
                        if _TABLE_LABEL_RE.search(fold_turkish(left.text))
                        and _vertical_overlap_ok(
                            left.y1, left.y2, row.y1, row.y2
                        )
                    ),
                    None,
                )
                if target is not None or has_table_labels:
                    break
            if target is None:
                remaining.append(row)
                continue

            target.lines.extend(row.lines)
            target.refresh_text()
        columns_rows[col_idx] = remaining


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
        _attach_numeric_cells(columns_rows)

        for rows in columns_rows:
            for row in rows:
                if row.text.strip():
                    output_lines.append(row.text.strip())

    output_lines.extend(line.text for line in unboxed if line.text.strip())
    return "\n".join(output_lines)
