# -*- coding: utf-8 -*-
"""
===================================
Stock Data Endpoints
===================================

Responsibilities:
1. POST /api/v1/stocks/extract-from-image to extract stock codes from images
2. GET /api/v1/stocks/{code}/quote for realtime quote
3. GET /api/v1/stocks/{code}/history for historical market data
"""

import logging
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from api.v1.schemas.stocks import (
    ExtractFromImageResponse,
    KLineData,
    StockHistoryResponse,
    StockQuote,
)
from api.v1.schemas.common import ErrorResponse
from src.services.image_stock_extractor import (
    ALLOWED_MIME,
    MAX_SIZE_BYTES,
    extract_stock_codes_from_image,
)
from src.services.stock_service import StockService

logger = logging.getLogger(__name__)

router = APIRouter()

# Must be defined before /{stock_code} routes
ALLOWED_MIME_STR = ", ".join(ALLOWED_MIME)


@router.post(
    "/extract-from-image",
    response_model=ExtractFromImageResponse,
    responses={
        200: {"description": "Extracted stock codes"},
        400: {"description": "Invalid image", "model": ErrorResponse},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Extract stock codes from image",
    description="Upload a screenshot/image to extract stock codes via Vision LLM. Supports JPEG, PNG, WebP, GIF, max 5MB.",
)
def extract_from_image(
    file: Optional[UploadFile] = File(None, description="Image file (form field name: file)"),
    include_raw: bool = Query(False, description="Whether to include the raw LLM response in the result"),
) -> ExtractFromImageResponse:
    """
    Extract stock codes from an uploaded image (using Vision LLM).

    Upload the image using the form field 'file'. Priority: Gemini / Anthropic / OpenAI (first available).
    """
    if not file or not file.filename:
        raise HTTPException(
            status_code=400,
            detail={"error": "bad_request", "message": "No file provided. Please upload an image using the form field 'file'"},
        )

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_MIME:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "unsupported_type",
                "message": f"Unsupported type: {content_type}. Allowed: {ALLOWED_MIME_STR}",
            },
        )

    try:
        # Read up to the size limit first, then check if there's more (reject if exceeded)
        data = file.file.read(MAX_SIZE_BYTES)
        if file.file.read(1):
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "file_too_large",
                    "message": f"Image exceeds the {MAX_SIZE_BYTES // (1024 * 1024)}MB limit",
                },
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Failed to read uploaded file: {e}")
        raise HTTPException(
            status_code=400,
            detail={"error": "read_failed", "message": "Failed to read uploaded file"},
        )

    try:
        codes, raw_text = extract_stock_codes_from_image(data, content_type)
        return ExtractFromImageResponse(
            codes=codes,
            raw_text=raw_text if include_raw else None,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail={"error": "extract_failed", "message": str(e)})
    except Exception as e:
        logger.error(f"Image extraction failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={"error": "internal_error", "message": "Image extraction failed"},
        )


@router.get(
    "/{stock_code}/quote",
    response_model=StockQuote,
    responses={
        200: {"description": "Quote data"},
        404: {"description": "Stock not found", "model": ErrorResponse},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Get stock realtime quote",
    description="Get the latest quote data for the specified stock"
)
def get_stock_quote(stock_code: str) -> StockQuote:
    """
    Get stock realtime quote

    Get the latest quote data for the specified stock

    Args:
        stock_code: Stock code (e.g. 600519, 00700, AAPL)

    Returns:
        StockQuote: Realtime quote data

    Raises:
        HTTPException: 404 - Stock not found
    """
    try:
        service = StockService()

        # Using def instead of async def; FastAPI automatically runs it in a thread pool
        result = service.get_realtime_quote(stock_code)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "not_found",
                    "message": f"No quote data found for stock {stock_code}"
                }
            )

        return StockQuote(
            stock_code=result.get("stock_code", stock_code),
            stock_name=result.get("stock_name"),
            current_price=result.get("current_price", 0.0),
            change=result.get("change"),
            change_percent=result.get("change_percent"),
            open=result.get("open"),
            high=result.get("high"),
            low=result.get("low"),
            prev_close=result.get("prev_close"),
            volume=result.get("volume"),
            amount=result.get("amount"),
            update_time=result.get("update_time")
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get realtime quote: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to get realtime quote: {str(e)}"
            }
        )


@router.get(
    "/{stock_code}/history",
    response_model=StockHistoryResponse,
    responses={
        200: {"description": "Historical market data"},
        422: {"description": "Unsupported period parameter", "model": ErrorResponse},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Get stock historical data",
    description="Get historical K-line data for the specified stock"
)
def get_stock_history(
    stock_code: str,
    period: str = Query("daily", description="K-line period", pattern="^(daily|weekly|monthly)$"),
    days: int = Query(30, ge=1, le=365, description="Number of days to fetch")
) -> StockHistoryResponse:
    """
    Get stock historical data

    Get historical K-line data for the specified stock

    Args:
        stock_code: Stock code
        period: K-line period (daily/weekly/monthly)
        days: Number of days to fetch

    Returns:
        StockHistoryResponse: Historical market data
    """
    try:
        service = StockService()

        # Using def instead of async def; FastAPI automatically runs it in a thread pool
        result = service.get_history_data(
            stock_code=stock_code,
            period=period,
            days=days
        )

        # Convert to response model
        data = [
            KLineData(
                date=item.get("date"),
                open=item.get("open"),
                high=item.get("high"),
                low=item.get("low"),
                close=item.get("close"),
                volume=item.get("volume"),
                amount=item.get("amount"),
                change_percent=item.get("change_percent")
            )
            for item in result.get("data", [])
        ]

        return StockHistoryResponse(
            stock_code=stock_code,
            stock_name=result.get("stock_name"),
            period=period,
            data=data
        )

    except ValueError as e:
        # Unsupported period parameter error (e.g. weekly/monthly)
        raise HTTPException(
            status_code=422,
            detail={
                "error": "unsupported_period",
                "message": str(e)
            }
        )
    except Exception as e:
        logger.error(f"Failed to get historical data: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to get historical data: {str(e)}"
            }
        )
