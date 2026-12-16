"""API hata sınıfı ve tüm hatalar için standart JSON yanıt işleyicileri."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ocr import OcrEngineError
from app.schemas.api import ApiErrorResponse

logger = logging.getLogger(__name__)

_HTTP_ERROR_CODE_BY_STATUS = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    413: "file_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
}


class ApiException(Exception):
    """Standart hata gövdesiyle döndürülecek kontrollü API hataları."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.detail = detail


def _error_response(
    status_code: int,
    error_code: str,
    message: str,
    detail: str | None = None,
) -> JSONResponse:
    payload = ApiErrorResponse(
        error_code=error_code,
        message=message,
        detail=detail,
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    """Tüm hata türlerini aynı ApiErrorResponse sözleşmesiyle yanıtlar."""

    @app.exception_handler(ApiException)
    async def handle_api_exception(
        request: Request, exc: ApiException
    ) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            error_code=exc.error_code,
            message=exc.message,
            detail=exc.detail,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: list[str] = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", ()))
            message = str(error.get("msg", ""))
            details.append(f"{location}: {message}" if location else message)
        return _error_response(
            status_code=422,
            error_code="validation_error",
            message="İstek verileri doğrulanamadı.",
            detail="; ".join(details) or None,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        error_code = _HTTP_ERROR_CODE_BY_STATUS.get(exc.status_code, "http_error")
        message = (
            exc.detail
            if isinstance(exc.detail, str)
            else "İstek işlenemedi."
        )
        return _error_response(
            status_code=exc.status_code,
            error_code=error_code,
            message=message,
        )

    @app.exception_handler(OcrEngineError)
    async def handle_ocr_engine_error(
        request: Request, exc: OcrEngineError
    ) -> JSONResponse:
        logger.error("OCR motoru hatası: %s", exc)
        return _error_response(
            status_code=503,
            error_code="ocr_engine_error",
            message="OCR motoru şu anda kullanılamıyor; lütfen daha sonra tekrar deneyin.",
            detail=str(exc),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Beklenmeyen API hatası")
        return _error_response(
            status_code=500,
            error_code="internal_error",
            message="Beklenmeyen bir sunucu hatası oluştu.",
        )
