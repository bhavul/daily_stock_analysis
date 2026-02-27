# -*- coding: utf-8 -*-
"""
===================================
History Endpoints
===================================

Responsibilities:
1. Provide GET /api/v1/history for querying the history list
2. Provide GET /api/v1/history/{query_id} for querying history details
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Depends

from api.deps import get_database_manager
from api.v1.schemas.history import (
    HistoryListResponse,
    HistoryItem,
    NewsIntelItem,
    NewsIntelResponse,
    AnalysisReport,
    ReportMeta,
    ReportSummary,
    ReportStrategy,
    ReportDetails,
)
from api.v1.schemas.common import ErrorResponse
from src.storage import DatabaseManager
from src.services.history_service import HistoryService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    response_model=HistoryListResponse,
    responses={
        200: {"description": "History record list"},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Get historical analysis list",
    description="Get paginated historical analysis record summaries with optional filtering by stock code and date range"
)
def get_history_list(
    stock_code: Optional[str] = Query(None, description="Stock code filter"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    page: int = Query(1, ge=1, description="Page number (starting from 1)"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    db_manager: DatabaseManager = Depends(get_database_manager)
) -> HistoryListResponse:
    """
    Get historical analysis list

    Get paginated historical analysis record summaries with optional filtering by stock code and date range

    Args:
        stock_code: Stock code filter
        start_date: Start date
        end_date: End date
        page: Page number
        limit: Items per page
        db_manager: Database manager dependency

    Returns:
        HistoryListResponse: History record list
    """
    try:
        service = HistoryService(db_manager)

        # Using def instead of async def; FastAPI automatically runs it in a thread pool
        result = service.get_history_list(
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date,
            page=page,
            limit=limit
        )

        # Convert to response model
        items = [
            HistoryItem(
                id=item.get("id"),
                query_id=item.get("query_id", ""),
                stock_code=item.get("stock_code", ""),
                stock_name=item.get("stock_name"),
                report_type=item.get("report_type"),
                sentiment_score=item.get("sentiment_score"),
                operation_advice=item.get("operation_advice"),
                created_at=item.get("created_at")
            )
            for item in result.get("items", [])
        ]

        return HistoryListResponse(
            total=result.get("total", 0),
            page=page,
            limit=limit,
            items=items
        )

    except Exception as e:
        logger.error(f"Failed to query history list: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to query history list: {str(e)}"
            }
        )


@router.get(
    "/{record_id}",
    response_model=AnalysisReport,
    responses={
        200: {"description": "Report details"},
        404: {"description": "Report not found", "model": ErrorResponse},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Get historical report details",
    description="Get the complete historical analysis report by analysis history record ID"
)
def get_history_detail(
    record_id: int,
    db_manager: DatabaseManager = Depends(get_database_manager)
) -> AnalysisReport:
    """
    Get historical report details

    Get the complete historical analysis report by the analysis history record primary key ID.
    Uses ID instead of query_id because query_id may be duplicated in batch analysis.

    Args:
        record_id: Analysis history record primary key ID
        db_manager: Database manager dependency

    Returns:
        AnalysisReport: Complete analysis report

    Raises:
        HTTPException: 404 - Report not found
    """
    try:
        service = HistoryService(db_manager)

        # Using def instead of async def; FastAPI automatically runs it in a thread pool
        result = service.get_history_detail_by_id(record_id)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "not_found",
                    "message": f"No analysis record found with id={record_id}"
                }
            )

        # Extract price info from context_snapshot
        current_price = None
        change_pct = None
        context_snapshot = result.get("context_snapshot")
        if context_snapshot and isinstance(context_snapshot, dict):
            # Try to get from enhanced_context.realtime
            enhanced_context = context_snapshot.get("enhanced_context") or {}
            realtime = enhanced_context.get("realtime") or {}
            current_price = realtime.get("price")
            change_pct = realtime.get("change_pct") or realtime.get("change_60d")

            # Also try to get from realtime_quote_raw
            if current_price is None:
                realtime_quote_raw = context_snapshot.get("realtime_quote_raw") or {}
                current_price = realtime_quote_raw.get("price")
                change_pct = change_pct or realtime_quote_raw.get("change_pct") or realtime_quote_raw.get("pct_chg")

        # Build response model
        meta = ReportMeta(
            id=result.get("id"),
            query_id=result.get("query_id", ""),
            stock_code=result.get("stock_code", ""),
            stock_name=result.get("stock_name"),
            report_type=result.get("report_type"),
            created_at=result.get("created_at"),
            current_price=current_price,
            change_pct=change_pct
        )

        summary = ReportSummary(
            analysis_summary=result.get("analysis_summary"),
            operation_advice=result.get("operation_advice"),
            trend_prediction=result.get("trend_prediction"),
            sentiment_score=result.get("sentiment_score"),
            sentiment_label=result.get("sentiment_label")
        )

        strategy = ReportStrategy(
            ideal_buy=result.get("ideal_buy"),
            secondary_buy=result.get("secondary_buy"),
            stop_loss=result.get("stop_loss"),
            take_profit=result.get("take_profit")
        )

        details = ReportDetails(
            news_content=result.get("news_content"),
            raw_result=result.get("raw_result"),
            context_snapshot=result.get("context_snapshot")
        )

        return AnalysisReport(
            meta=meta,
            summary=summary,
            strategy=strategy,
            details=details
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to query history details: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to query history details: {str(e)}"
            }
        )


@router.get(
    "/{record_id}/news",
    response_model=NewsIntelResponse,
    responses={
        200: {"description": "News intelligence list"},
        500: {"description": "Server error", "model": ErrorResponse},
    },
    summary="Get news associated with a historical report",
    description="Get the list of news intelligence associated with an analysis history record ID (returns 200 even if empty)"
)
def get_history_news(
    record_id: int,
    limit: int = Query(20, ge=1, le=100, description="Result count limit"),
    db_manager: DatabaseManager = Depends(get_database_manager)
) -> NewsIntelResponse:
    """
    Get news associated with a historical report

    Get the list of news intelligence associated with an analysis history record ID.
    Internally resolves record_id to query_id.

    Args:
        record_id: Analysis history record primary key ID
        limit: Result count limit
        db_manager: Database manager dependency

    Returns:
        NewsIntelResponse: News intelligence list
    """
    try:
        service = HistoryService(db_manager)
        items = service.get_news_intel_by_record_id(record_id=record_id, limit=limit)

        response_items = [
            NewsIntelItem(
                title=item.get("title", ""),
                snippet=item.get("snippet"),
                url=item.get("url", "")
            )
            for item in items
        ]

        return NewsIntelResponse(
            total=len(response_items),
            items=response_items
        )

    except Exception as e:
        logger.error(f"Failed to query news intelligence: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to query news intelligence: {str(e)}"
            }
        )
