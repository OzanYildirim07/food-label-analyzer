"""API v1 yönlendiricisi: sistem, OCR, analiz ve kategori uç noktaları."""

from __future__ import annotations

import logging
import os
import time

import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile

from app.analyzer import analyze_label, get_knowledge_base, list_categories
from app.api.deps import get_ocr_backend
from app.api.errors import ApiException
from app.core.config import Settings, get_settings
from app.ocr import OcrBackendProtocol, OcrEngineError
from app.schemas.api import (
    AnalyzeFromImagesResponse,
    AnalyzeRequest,
    AnalyzeResponse,
    ApiErrorResponse,
    CategoryListResponse,
    OcrExtractResponse,
)
from app.schemas.common import ApiInfoResponse, HealthResponse
from app.services.label_pipeline import analyze_from_ocr, extract_label_from_images
from app.vision import decode_image_bytes

router = APIRouter()

_ERROR_RESPONSES = {
    400: {"model": ApiErrorResponse},
    413: {"model": ApiErrorResponse},
    415: {"model": ApiErrorResponse},
    422: {"model": ApiErrorResponse},
    503: {"model": ApiErrorResponse},
}

_UPLOAD_FIELD_LABELS = {
    "ingredients_image": "İçindekiler fotoğrafı",
    "nutrition_image": "Besin değerleri fotoğrafı",
}


def _ensure_known_category(category_id: str) -> None:
    if category_id not in get_knowledge_base().categories_by_id:
        raise ApiException(
            status_code=422,
            error_code="unknown_category",
            message=f"Bilinmeyen ürün kategorisi: {category_id}",
            detail="Desteklenen kategoriler için GET /api/v1/categories uç noktasını kullanın.",
        )


def _read_and_decode_upload(
    upload: UploadFile,
    field_name: str,
    settings: Settings,
) -> np.ndarray:
    """Yüklenen görseli boyut/içerik türü açısından doğrular ve OpenCV dizisine çözer."""
    label = _UPLOAD_FIELD_LABELS.get(field_name, field_name)
    content_type = (upload.content_type or "").lower()
    if (
        content_type
        and not content_type.startswith("image/")
        and content_type != "application/octet-stream"
    ):
        raise ApiException(
            status_code=415,
            error_code="unsupported_media_type",
            message=f"{label} için yalnızca görsel dosyaları desteklenir.",
            detail=f"Gelen içerik türü: {content_type}",
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    upload.file.seek(0)
    buffer = bytearray()
    while True:
        chunk = upload.file.read(1024 * 1024)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise ApiException(
                status_code=413,
                error_code="file_too_large",
                message=(
                    f"{label} boyutu en fazla {settings.max_upload_size_mb} MB olabilir."
                ),
            )

    if not buffer:
        raise ApiException(
            status_code=400,
            error_code="empty_file",
            message=f"{label} boş gönderildi.",
        )

    try:
        return decode_image_bytes(bytes(buffer))
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            error_code="invalid_image",
            message=f"{label} geçerli bir görsel olarak çözümlenemedi.",
            detail=str(exc),
        ) from exc


def _decode_optional_images(
    ingredients_image: UploadFile | None,
    nutrition_image: UploadFile | None,
    settings: Settings,
) -> tuple[np.ndarray | None, np.ndarray | None]:
    if ingredients_image is None and nutrition_image is None:
        raise ApiException(
            status_code=422,
            error_code="missing_image",
            message=(
                "En az bir etiket fotoğrafı gönderilmelidir "
                "(ingredients_image veya nutrition_image)."
            ),
        )

    decoded_ingredients = (
        _read_and_decode_upload(ingredients_image, "ingredients_image", settings)
        if ingredients_image is not None
        else None
    )
    decoded_nutrition = (
        _read_and_decode_upload(nutrition_image, "nutrition_image", settings)
        if nutrition_image is not None
        else None
    )
    return decoded_ingredients, decoded_nutrition


@router.get("/health", response_model=HealthResponse, tags=["Sistem"])
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Servisin ayakta olduğunu doğrular."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_environment,
    )


def _exit_process_after_delay() -> None:
    """Yanıt istemciye ulaştıktan kısa süre sonra sunucu sürecini sonlandırır."""
    time.sleep(0.5)
    os._exit(0)


@router.post(
    "/system/shutdown",
    tags=["Sistem"],
    summary="Yerel geliştirme backend sürecini kapat",
)
def shutdown_backend(
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Android uygulaması kapatıldığında backend'in durdurulmasını sağlar."""
    if settings.app_environment != "development":
        raise ApiException(
            status_code=403,
            error_code="shutdown_disabled",
            message="Uzak kapatma yalnızca geliştirme ortamında etkindir.",
        )
    background_tasks.add_task(_exit_process_after_delay)
    return {"status": "stopping"}


@router.get("/info", response_model=ApiInfoResponse, tags=["Sistem"])
def api_info(settings: Settings = Depends(get_settings)) -> ApiInfoResponse:
    """Servis meta bilgilerini ve kullanılabilir endpoint yollarını döndürür."""
    return ApiInfoResponse(
        app_name=settings.app_name,
        tagline=settings.app_tagline,
        version=settings.app_version,
        api_prefix=settings.api_v1_prefix,
        implemented_stage="Aşama 7 - Entegrasyon ve gerçek etiket iyileştirmeleri",
        planned_endpoints=[
            f"{settings.api_v1_prefix}/health",
            f"{settings.api_v1_prefix}/info",
            f"{settings.api_v1_prefix}/categories",
            f"{settings.api_v1_prefix}/ocr/extract",
            f"{settings.api_v1_prefix}/analyze",
            f"{settings.api_v1_prefix}/analyze/from-images",
            f"{settings.api_v1_prefix}/system/shutdown",
        ],
    )


@router.get(
    "/categories",
    response_model=CategoryListResponse,
    tags=["Analiz"],
    summary="Desteklenen ürün kategorilerini listele",
)
def get_categories() -> CategoryListResponse:
    """Kategori bazlı analizde kullanılabilecek ürün kategorilerini döndürür."""
    return CategoryListResponse(categories=list_categories())


@router.post(
    "/ocr/extract",
    response_model=OcrExtractResponse,
    tags=["OCR"],
    summary="Etiket fotoğrafından OCR ve ayrıştırılmış taslak veri çıkar",
    responses=_ERROR_RESPONSES,
)
def extract_ocr(
    ingredients_image: UploadFile | None = File(
        default=None,
        description="İçindekiler listesinin fotoğrafı",
    ),
    nutrition_image: UploadFile | None = File(
        default=None,
        description="Besin değerleri tablosunun fotoğrafı",
    ),
    settings: Settings = Depends(get_settings),
    ocr_backend: OcrBackendProtocol = Depends(get_ocr_backend),
) -> OcrExtractResponse:
    """Görselleri ön işler, OCR uygular ve doğrulanabilir ParsedLabelData taslağı döndürür."""
    decoded_ingredients, decoded_nutrition = _decode_optional_images(
        ingredients_image, nutrition_image, settings
    )
    started = time.perf_counter()
    try:
        response = extract_label_from_images(
            ingredients_image=decoded_ingredients,
            nutrition_image=decoded_nutrition,
            ocr_backend=ocr_backend,
        )
    except OcrEngineError as exc:
        raise ApiException(
            status_code=503,
            error_code="ocr_engine_error",
            message="OCR motoru şu anda kullanılamıyor; lütfen daha sonra tekrar deneyin.",
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            error_code="image_processing_error",
            message="Görsel işlenemedi.",
            detail=str(exc),
        ) from exc

    elapsed = time.perf_counter() - started
    logger = logging.getLogger("uvicorn.error")
    for stage_name, report in (
        ("ingredients", response.ingredients_ocr),
        ("nutrition", response.nutrition_ocr),
    ):
        if report is None:
            continue
        sample = " | ".join(report.raw_text.splitlines())[:400]
        logger.info(
            "ocr_debug stage=%s elapsed=%.1fs status=%s variant=%s lines=%d "
            "chars=%d parsed_items=%d raw=%s",
            stage_name,
            elapsed,
            report.status,
            report.selected_variant,
            len(report.lines),
            sum(len(line.text.strip()) for line in report.lines),
            len(response.parsed.ingredients),
            sample,
        )
    return response


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    tags=["Analiz"],
    summary="Doğrulanmış etiket verisi üzerinden analiz yap",
    responses=_ERROR_RESPONSES,
)
def analyze_parsed_label(payload: AnalyzeRequest) -> AnalyzeResponse:
    """Kullanıcının doğruladığı/düzenlediği etiket verisini kural tabanlı motordan geçirir."""
    category_id = (payload.category_id or "").strip() or None
    if category_id:
        _ensure_known_category(category_id)

    try:
        analysis = analyze_label(
            payload.parsed_label,
            category_id=category_id,
            user_profile=payload.user_profile,
        )
    except ValueError as exc:
        raise ApiException(
            status_code=422,
            error_code="unknown_category",
            message=str(exc),
        ) from exc

    return AnalyzeResponse(parsed=payload.parsed_label, analysis=analysis)


@router.post(
    "/analyze/from-images",
    response_model=AnalyzeFromImagesResponse,
    tags=["Analiz"],
    summary="Etiket fotoğraflarından tek adımda OCR, ayrıştırma ve analiz yap",
    responses=_ERROR_RESPONSES,
)
def analyze_from_images(
    ingredients_image: UploadFile | None = File(
        default=None,
        description="İçindekiler listesinin fotoğrafı",
    ),
    nutrition_image: UploadFile | None = File(
        default=None,
        description="Besin değerleri tablosunun fotoğrafı",
    ),
    category_id: str | None = Form(
        default=None,
        description="Opsiyonel ürün kategorisi kimliği (ör. chocolate_wafer, yogurt_ayran)",
    ),
    settings: Settings = Depends(get_settings),
    ocr_backend: OcrBackendProtocol = Depends(get_ocr_backend),
) -> AnalyzeFromImagesResponse:
    """Görsellerden OCR + ayrıştırma yapar ve okunabilir veri varsa analiz sonucu döndürür."""
    normalized_category = (category_id or "").strip() or None
    if normalized_category:
        _ensure_known_category(normalized_category)

    decoded_ingredients, decoded_nutrition = _decode_optional_images(
        ingredients_image, nutrition_image, settings
    )

    try:
        ocr_summary = extract_label_from_images(
            ingredients_image=decoded_ingredients,
            nutrition_image=decoded_nutrition,
            ocr_backend=ocr_backend,
        )
    except OcrEngineError as exc:
        raise ApiException(
            status_code=503,
            error_code="ocr_engine_error",
            message="OCR motoru şu anda kullanılamıyor; lütfen daha sonra tekrar deneyin.",
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            error_code="image_processing_error",
            message="Görsel işlenemedi.",
            detail=str(exc),
        ) from exc

    try:
        analysis = analyze_from_ocr(ocr_summary, category_id=normalized_category)
    except ValueError as exc:
        raise ApiException(
            status_code=422,
            error_code="unknown_category",
            message=str(exc),
        ) from exc

    return AnalyzeFromImagesResponse(ocr_summary=ocr_summary, analysis=analysis)
