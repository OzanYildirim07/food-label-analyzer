"""Aşama 5 FastAPI OCR, analiz, kategori ve hata yönetimi testleri."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.api.deps import get_ocr_backend
from app.core.config import Settings, get_settings
from app.main import app
from app.ocr import OcrEngineError, OcrLine
from app.parser import parse_label_texts


class _StubOcrBackend:
    """API uç noktalarını gerçek PaddleOCR yüklemeden test etmek için sahte motor."""

    def __init__(
        self,
        responses: list[list[OcrLine]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._responses = responses or [[]]
        self._error = error
        self.calls = 0

    def read_lines(
        self,
        image: np.ndarray,
        uncertain_threshold: float = 0.72,
    ) -> list[OcrLine]:
        if self._error is not None:
            raise self._error
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return [
            OcrLine(
                text=line.text,
                confidence=line.confidence,
                box=line.box,
                is_uncertain=line.confidence < uncertain_threshold,
            )
            for line in self._responses[idx]
        ]


@pytest.fixture(autouse=True)
def _clear_dependency_overrides():
    yield
    app.dependency_overrides.clear()


def _make_client(
    backend: _StubOcrBackend | None = None,
    settings: Settings | None = None,
) -> TestClient:
    if backend is not None:
        app.dependency_overrides[get_ocr_backend] = lambda: backend
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def _label_image_bytes() -> bytes:
    canvas = np.full((320, 640, 3), 240, dtype=np.uint8)
    cv2.putText(
        canvas,
        "TEST ETIKET",
        (40, 170),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (20, 20, 20),
        2,
        cv2.LINE_AA,
    )
    ok, encoded = cv2.imencode(".jpg", canvas)
    assert ok
    return encoded.tobytes()


def _sample_parsed_payload() -> dict:
    parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Şeker, kakao yağı, tam yağlı süt tozu, palm yağı, emülgatör (E322).\n"
            "Besin Değerleri (100 g için)\n"
            "Enerji: 540 kcal\nYağ: 32 g\nDoymuş yağ: 18 g\n"
            "Karbonhidrat: 55 g\nŞeker: 46 g\nLif: 2,5 g\nProtein: 6 g\nTuz: 0,2 g"
        )
    )
    return parsed.model_dump()


def _ingredients_ocr_lines() -> list[OcrLine]:
    return [
        OcrLine(
            text="İÇİNDEKİLER: Buğday unu, şeker, kakao, bitkisel yağ, emülgatör (E322).",
            confidence=0.96,
        ),
        OcrLine(text="Alerjen uyarısı: Gluten içerir.", confidence=0.93),
    ]


def _nutrition_ocr_lines() -> list[OcrLine]:
    return [
        OcrLine(text="BESİN DEĞERLERİ (100 g için)", confidence=0.95),
        OcrLine(text="Enerji: 450 kcal", confidence=0.96),
        OcrLine(text="Yağ: 18 g", confidence=0.96),
        OcrLine(text="Doymuş yağ: 6,5 g", confidence=0.95),
        OcrLine(text="Karbonhidrat: 62 g", confidence=0.96),
        OcrLine(text="Şeker: 24 g", confidence=0.96),
        OcrLine(text="Lif: 3,2 g", confidence=0.94),
        OcrLine(text="Protein: 7 g", confidence=0.95),
        OcrLine(text="Tuz: 0,9 g", confidence=0.95),
    ]


def test_categories_endpoint_lists_supported_categories() -> None:
    client = _make_client()

    response = client.get("/api/v1/categories")

    assert response.status_code == 200
    categories = response.json()["categories"]
    assert len(categories) == 7
    assert "chocolate_wafer" in {item["id"] for item in categories}


def test_unknown_route_returns_standard_error_body() -> None:
    client = _make_client()

    response = client.get("/api/v1/olmayan-uc-nokta")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error_code"] == "not_found"
    assert payload["message"]


def test_analyze_endpoint_returns_scored_explained_result() -> None:
    client = _make_client()

    response = client.post(
        "/api/v1/analyze",
        json={"parsed_label": _sample_parsed_payload(), "category_id": "chocolate_wafer"},
    )

    assert response.status_code == 200
    payload = response.json()
    analysis = payload["analysis"]
    assert payload["parsed"]["ingredients"]
    assert analysis["category_id"] == "chocolate_wafer"
    assert analysis["category_status"] == "selected"
    assert analysis["score_status"] == "scored"
    assert analysis["overall_score"] is not None
    assert len(analysis["score_breakdown"]) == 6
    assert analysis["sources_used"]


def test_analyze_endpoint_rejects_unknown_category_with_standard_error() -> None:
    client = _make_client()

    response = client.post(
        "/api/v1/analyze",
        json={"parsed_label": _sample_parsed_payload(), "category_id": "yok_boyle_kategori"},
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["error_code"] == "unknown_category"
    assert "yok_boyle_kategori" in payload["message"]


def test_analyze_endpoint_returns_standard_error_for_invalid_payload() -> None:
    client = _make_client()

    response = client.post(
        "/api/v1/analyze",
        json={
            "parsed_label": {
                "raw_text": "test",
                "nutrition": {
                    "sugar_g": {"value": -5},
                },
            }
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["error_code"] == "validation_error"
    assert payload["detail"]


def test_ocr_extract_endpoint_combines_ingredients_and_nutrition_images() -> None:
    backend = _StubOcrBackend([_ingredients_ocr_lines(), _nutrition_ocr_lines()])
    client = _make_client(backend)

    response = client.post(
        "/api/v1/ocr/extract",
        files=[
            ("ingredients_image", ("ingredients.jpg", _label_image_bytes(), "image/jpeg")),
            ("nutrition_image", ("nutrition.jpg", _label_image_bytes(), "image/jpeg")),
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    parsed = payload["parsed"]
    assert parsed["ingredients"] == [
        "Buğday unu",
        "şeker",
        "kakao",
        "bitkisel yağ",
        "emülgatör (E322)",
    ]
    assert [item["code"] for item in parsed["additives"]] == ["E322"]
    assert parsed["nutrition"]["reference_basis"] == "per_100g"
    assert parsed["nutrition"]["energy_kcal"]["value"] == 450.0
    assert parsed["nutrition"]["sugar_g"]["value"] == 24.0
    assert parsed["nutrition"]["salt_g"]["value"] == 0.9

    assert payload["ingredients_ocr"]["status"] == "ok"
    assert payload["nutrition_ocr"]["status"] == "ok"
    assert payload["combined_ocr"]["lines"] and len(payload["combined_ocr"]["lines"]) == 11
    assert 0.9 < payload["combined_ocr"]["mean_confidence"] <= 1.0
    assert payload["requires_retake"] is False
    assert payload["requires_user_review"] is False


def test_ocr_extract_unreadable_image_reports_retake_without_fabricating_data() -> None:
    backend = _StubOcrBackend([[]])
    client = _make_client(backend)

    response = client.post(
        "/api/v1/ocr/extract",
        files=[("ingredients_image", ("blank.jpg", _label_image_bytes(), "image/jpeg"))],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ingredients_ocr"]["status"] == "unreadable"
    assert payload["ingredients_ocr"]["raw_text"] == ""
    assert payload["parsed"]["ingredients"] == []
    assert payload["requires_retake"] is True
    assert payload["warnings"]


def test_ocr_extract_validation_errors_use_consistent_error_body() -> None:
    backend = _StubOcrBackend([_ingredients_ocr_lines()])
    client = _make_client(backend, Settings(max_upload_size_mb=1))

    missing_response = client.post("/api/v1/ocr/extract")
    assert missing_response.status_code == 422
    assert missing_response.json()["error_code"] == "missing_image"

    invalid_response = client.post(
        "/api/v1/ocr/extract",
        files=[("ingredients_image", ("broken.jpg", b"not-an-image", "image/jpeg"))],
    )
    assert invalid_response.status_code == 400
    assert invalid_response.json()["error_code"] == "invalid_image"

    empty_response = client.post(
        "/api/v1/ocr/extract",
        files=[("ingredients_image", ("empty.jpg", b"", "image/jpeg"))],
    )
    assert empty_response.status_code == 400
    assert empty_response.json()["error_code"] == "empty_file"

    media_type_response = client.post(
        "/api/v1/ocr/extract",
        files=[("ingredients_image", ("label.txt", b"hello", "text/plain"))],
    )
    assert media_type_response.status_code == 415
    assert media_type_response.json()["error_code"] == "unsupported_media_type"

    oversized_response = client.post(
        "/api/v1/ocr/extract",
        files=[
            (
                "ingredients_image",
                ("big.jpg", b"x" * (1024 * 1024 + 10), "image/jpeg"),
            )
        ],
    )
    assert oversized_response.status_code == 413
    assert oversized_response.json()["error_code"] == "file_too_large"
    assert backend.calls == 0


def test_ocr_engine_failure_returns_503_standard_error() -> None:
    backend = _StubOcrBackend(error=OcrEngineError("motor baslatilamadi"))
    client = _make_client(backend)

    response = client.post(
        "/api/v1/ocr/extract",
        files=[("ingredients_image", ("label.jpg", _label_image_bytes(), "image/jpeg"))],
    )

    assert response.status_code == 503
    payload = response.json()
    assert payload["error_code"] == "ocr_engine_error"
    assert "motor baslatilamadi" in payload["detail"]


def test_analyze_from_images_runs_full_pipeline() -> None:
    backend = _StubOcrBackend([_ingredients_ocr_lines(), _nutrition_ocr_lines()])
    client = _make_client(backend)

    response = client.post(
        "/api/v1/analyze/from-images",
        data={"category_id": "biscuit_cracker"},
        files=[
            ("ingredients_image", ("ingredients.jpg", _label_image_bytes(), "image/jpeg")),
            ("nutrition_image", ("nutrition.jpg", _label_image_bytes(), "image/jpeg")),
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ocr_summary"]["parsed"]["nutrition"]["energy_kcal"]["value"] == 450.0
    analysis = payload["analysis"]
    assert analysis is not None
    assert analysis["category_id"] == "biscuit_cracker"
    assert analysis["score_status"] == "scored"
    assert analysis["overall_score"] is not None


def test_analyze_from_images_returns_no_analysis_when_nothing_readable() -> None:
    backend = _StubOcrBackend([[]])
    client = _make_client(backend)

    response = client.post(
        "/api/v1/analyze/from-images",
        files=[("ingredients_image", ("blank.jpg", _label_image_bytes(), "image/jpeg"))],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["analysis"] is None
    assert payload["ocr_summary"]["requires_retake"] is True


def test_analyze_from_images_rejects_unknown_category_before_ocr() -> None:
    backend = _StubOcrBackend([_ingredients_ocr_lines()])
    client = _make_client(backend)

    response = client.post(
        "/api/v1/analyze/from-images",
        data={"category_id": "gecersiz_kategori"},
        files=[("ingredients_image", ("label.jpg", _label_image_bytes(), "image/jpeg"))],
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "unknown_category"
    assert backend.calls == 0


def _create_real_turkish_label_bytes() -> bytes:
    width, height = 1100, 720
    pil_img = Image.new("RGB", (width, height), color=(246, 245, 240))
    draw = ImageDraw.Draw(pil_img)

    font_candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ]
    font_path = next((p for p in font_candidates if p.exists()), None)
    font = (
        ImageFont.truetype(str(font_path), 30)
        if font_path
        else ImageFont.load_default()
    )

    lines = [
        "İÇİNDEKİLER: Buğday unu, şeker, bitkisel yağ, kakao, emülgatör (E322).",
        "BESİN DEĞERLERİ (100 g için)",
        "Enerji: 450 kcal",
        "Yağ: 18 g",
        "Doymuş yağ: 6,5 g",
        "Karbonhidrat: 62 g",
        "Şeker: 24 g",
        "Protein: 7 g",
        "Tuz: 0,9 g",
    ]
    y = 35
    for line in lines:
        draw.text((40, y), line, fill=(20, 20, 20), font=font)
        y += 72

    bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    ok, encoded = cv2.imencode(".jpg", bgr)
    assert ok
    return encoded.tobytes()


def test_real_paddleocr_and_analysis_through_api() -> None:
    """Gerçek PaddleOCR motoruyla görsel yükleme, ayrıştırma ve analiz akışı çalışmalıdır."""
    client = TestClient(app)

    response = client.post(
        "/api/v1/analyze/from-images",
        data={"category_id": "chocolate_wafer"},
        files=[
            (
                "ingredients_image",
                ("real_label.jpg", _create_real_turkish_label_bytes(), "image/jpeg"),
            )
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    ocr_stage = payload["ocr_summary"]["ingredients_ocr"]
    assert ocr_stage["status"] in ("ok", "needs_review")
    assert ocr_stage["mean_confidence"] >= 0.65
    assert "E322" in ocr_stage["raw_text"].upper()

    parsed = payload["ocr_summary"]["parsed"]
    assert parsed["ingredients"]
    assert parsed["nutrition"]["reference_basis"] == "per_100g"
    assert parsed["nutrition"]["energy_kcal"]["value"] == 450.0
    assert parsed["nutrition"]["sugar_g"]["value"] == 24.0

    analysis = payload["analysis"]
    assert analysis is not None
    assert analysis["category_id"] == "chocolate_wafer"
    assert analysis["category_status"] == "selected"
    assert analysis["score_status"] == "scored"
    assert analysis["overall_score"] is not None
