# -*- coding: utf-8 -*-
"""
===================================
Stock Analysis Endpoints
===================================

Responsibilities:
1. Provide POST /api/v1/analysis/analyze to trigger analysis
2. Provide GET /api/v1/analysis/status/{task_id} to query task status
3. Provide GET /api/v1/analysis/tasks to get the task list
4. Provide GET /api/v1/analysis/tasks/stream for SSE real-time push

Features:
- Async task queue: analysis tasks run asynchronously without blocking requests
- Duplicate prevention: returns 409 when the same stock code is already being analyzed
- SSE real-time push: notifies the frontend in real time when task status changes
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Union, Dict, Any

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

from api.deps import get_config_dep
from api.v1.schemas.analysis import (
    AnalyzeRequest,
    AnalysisResultResponse,
    TaskAccepted,
    TaskStatus,
    TaskInfo,
    TaskListResponse,
    DuplicateTaskErrorResponse,
)
from api.v1.schemas.common import ErrorResponse
from api.v1.schemas.history import (
    AnalysisReport,
    ReportMeta,
    ReportSummary,
    ReportStrategy,
    ReportDetails,
)
from data_provider.base import canonical_stock_code
from src.config import Config
from src.services.task_queue import (
    get_task_queue,
    DuplicateTaskError,
    TaskStatus as TaskStatusEnum,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ============================================================
# POST /analyze - Trigger stock analysis
# ============================================================

@router.post(
    "/analyze",
    response_model=AnalysisResultResponse,
    responses={
        200: {"description": "Analysis completed (synchronous mode)", "model": AnalysisResultResponse},
        202: {"description": "Analysis task accepted (asynchronous mode)", "model": TaskAccepted},
        400: {"description": "Invalid request parameters", "model": ErrorResponse},
        409: {"description": "Stock is already being analyzed, duplicate submission rejected", "model": DuplicateTaskErrorResponse},
        500: {"description": "Analysis failed", "model": ErrorResponse},
    },
    summary="Trigger stock analysis",
    description="Start an AI-powered analysis task. Supports both synchronous and asynchronous modes. In async mode, duplicate submissions for the same stock code are not allowed."
)
def trigger_analysis(
        request: AnalyzeRequest,
        config: Config = Depends(get_config_dep)
) -> Union[AnalysisResultResponse, JSONResponse]:
    """
    Trigger stock analysis

    Start an AI-powered analysis task, supporting single or batch stock analysis

    Flow:
    1. Validate request parameters
    2. Async mode: check for duplicates -> submit to task queue -> return 202
    3. Sync mode: execute analysis directly -> return 200

    Args:
        request: Analysis request parameters
        config: Configuration dependency

    Returns:
        AnalysisResultResponse: Analysis result (synchronous mode)
        TaskAccepted: Task accepted (asynchronous mode, returns 202)

    Raises:
        HTTPException: 400 - Invalid request parameters
        HTTPException: 409 - Stock is already being analyzed
        HTTPException: 500 - Analysis failed
    """
    # Validate request parameters
    stock_codes = []
    if request.stock_code:
        stock_codes.append(request.stock_code)
    if request.stock_codes:
        stock_codes.extend(request.stock_codes)

    if not stock_codes:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "validation_error",
                "message": "Either stock_code or stock_codes must be provided"
            }
        )

    # Deduplicate after normalizing case to ensure ['aapl', 'AAPL'] are treated as the same stock (Issue #355)
    stock_codes = [canonical_stock_code(c) for c in stock_codes]
    stock_codes = list(dict.fromkeys(stock_codes))
    stock_code = stock_codes[0]  # Currently only processes the first one

    # Async mode: use task queue
    if request.async_mode:
        return _handle_async_analysis(stock_code, request)

    # Sync mode: execute analysis directly
    return _handle_sync_analysis(stock_code, request)


def _handle_async_analysis(
    stock_code: str,
    request: AnalyzeRequest
) -> JSONResponse:
    """
    Handle asynchronous analysis request

    Submit the task to the queue and return 202 immediately.
    If the stock is already being analyzed, return 409.
    """
    task_queue = get_task_queue()

    try:
        # Submit task (raises DuplicateTaskError if duplicate)
        task_info = task_queue.submit_task(
            stock_code=stock_code,
            stock_name=None,  # Name is obtained during the analysis process
            report_type=request.report_type,
            force_refresh=request.force_refresh,
        )

        # Return 202 Accepted
        task_accepted = TaskAccepted(
            task_id=task_info.task_id,
            status="pending",
            message=f"Analysis task queued: {stock_code}"
        )
        return JSONResponse(
            status_code=202,
            content=task_accepted.model_dump()
        )

    except DuplicateTaskError as e:
        # Stock is already being analyzed, return 409 Conflict
        error_response = DuplicateTaskErrorResponse(
            error="duplicate_task",
            message=str(e),
            stock_code=e.stock_code,
            existing_task_id=e.existing_task_id,
        )
        return JSONResponse(
            status_code=409,
            content=error_response.model_dump()
        )


def _handle_sync_analysis(
    stock_code: str,
    request: AnalyzeRequest
) -> AnalysisResultResponse:
    """
    Handle synchronous analysis request

    Execute the analysis directly and return results upon completion
    """
    import uuid
    from src.services.analysis_service import AnalysisService

    query_id = uuid.uuid4().hex

    try:
        service = AnalysisService()
        result = service.analyze_stock(
            stock_code=stock_code,
            report_type=request.report_type,
            force_refresh=request.force_refresh,
            query_id=query_id
        )

        if result is None:
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "analysis_failed",
                    "message": f"Failed to analyze stock {stock_code}"
                }
            )

        # Build report structure
        report_data = result.get("report", {})
        report = _build_analysis_report(
            report_data, query_id, stock_code, result.get("stock_name")
        )

        return AnalysisResultResponse(
            query_id=query_id,
            stock_code=result.get("stock_code", stock_code),
            stock_name=result.get("stock_name"),
            report=report.model_dump() if report else None,
            created_at=datetime.now().isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"An error occurred during analysis: {str(e)}"
            }
        )


# ============================================================
# GET /tasks - Get task list
# ============================================================

@router.get(
    "/tasks",
    response_model=TaskListResponse,
    responses={
        200: {"description": "Task list"},
    },
    summary="Get analysis task list",
    description="Get all current analysis tasks, with optional status filtering"
)
def get_task_list(
    status: Optional[str] = Query(
        None,
        description="Status filter: pending, processing, completed, failed (supports comma-separated multiple values)"
    ),
    limit: int = Query(20, description="Result count limit", ge=1, le=100),
) -> TaskListResponse:
    """
    Get analysis task list

    Args:
        status: Status filter (optional)
        limit: Result count limit

    Returns:
        TaskListResponse: Task list response
    """
    task_queue = get_task_queue()

    # Get all tasks
    all_tasks = task_queue.list_all_tasks(limit=limit)

    # Status filtering
    if status:
        status_list = [s.strip().lower() for s in status.split(",")]
        all_tasks = [t for t in all_tasks if t.status.value in status_list]

    # Statistics
    stats = task_queue.get_task_stats()

    # Convert to Schema
    task_infos = [
        TaskInfo(
            task_id=t.task_id,
            stock_code=t.stock_code,
            stock_name=t.stock_name,
            status=t.status.value,
            progress=t.progress,
            message=t.message,
            report_type=t.report_type,
            created_at=t.created_at.isoformat(),
            started_at=t.started_at.isoformat() if t.started_at else None,
            completed_at=t.completed_at.isoformat() if t.completed_at else None,
            error=t.error,
        )
        for t in all_tasks
    ]

    return TaskListResponse(
        total=stats["total"],
        pending=stats["pending"],
        processing=stats["processing"],
        tasks=task_infos,
    )


# ============================================================
# GET /tasks/stream - SSE Real-time Push
# ============================================================

@router.get(
    "/tasks/stream",
    responses={
        200: {"description": "SSE event stream", "content": {"text/event-stream": {}}},
    },
    summary="Task status SSE stream",
    description="Real-time push of task status changes via Server-Sent Events"
)
async def task_stream():
    """
    SSE task status stream

    Event types:
    - connected: Connection established
    - task_created: New task created
    - task_started: Task execution started
    - task_completed: Task completed
    - task_failed: Task failed
    - heartbeat: Heartbeat (every 30 seconds)

    Returns:
        StreamingResponse: SSE event stream
    """
    async def event_generator():
        task_queue = get_task_queue()
        event_queue: asyncio.Queue = asyncio.Queue()

        # Send connection success event
        yield _format_sse_event("connected", {"message": "Connected to task stream"})

        # Send currently in-progress tasks
        pending_tasks = task_queue.list_pending_tasks()
        for task in pending_tasks:
            yield _format_sse_event("task_created", task.to_dict())

        # Subscribe to task events
        task_queue.subscribe(event_queue)

        try:
            while True:
                try:
                    # Wait for event, send heartbeat on timeout
                    event = await asyncio.wait_for(event_queue.get(), timeout=30)
                    yield _format_sse_event(event["type"], event["data"])
                except asyncio.TimeoutError:
                    # Heartbeat
                    yield _format_sse_event("heartbeat", {
                        "timestamp": datetime.now().isoformat()
                    })
        except asyncio.CancelledError:
            # Client disconnected
            pass
        finally:
            task_queue.unsubscribe(event_queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable Nginx buffering
        }
    )


def _format_sse_event(event_type: str, data: Dict[str, Any]) -> str:
    """
    Format an SSE event

    Args:
        event_type: Event type
        data: Event data

    Returns:
        SSE formatted string
    """
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ============================================================
# GET /status/{task_id} - Query single task status
# ============================================================

@router.get(
    "/status/{task_id}",
    response_model=TaskStatus,
    responses={
        200: {"description": "Task status"},
        404: {"description": "Task not found", "model": ErrorResponse},
    },
    summary="Query analysis task status",
    description="Query the status of a single task by task_id"
)
def get_analysis_status(task_id: str) -> TaskStatus:
    """
    Query analysis task status

    Checks the task queue first; if not found, queries the database for historical records

    Args:
        task_id: Task ID

    Returns:
        TaskStatus: Task status information

    Raises:
        HTTPException: 404 - Task not found
    """
    # 1. Check the task queue first
    task_queue = get_task_queue()
    task = task_queue.get_task(task_id)

    if task:
        return TaskStatus(
            task_id=task.task_id,
            status=task.status.value,
            progress=task.progress,
            result=None,  # In-progress tasks have no result
            error=task.error,
        )

    # 2. Query completed records from the database
    try:
        from src.storage import DatabaseManager
        db = DatabaseManager.get_instance()
        records = db.get_analysis_history(query_id=task_id, limit=1)

        if records:
            record = records[0]
            # Build report from DB record so completed tasks return real data
            report_dict = AnalysisReport(
                meta=ReportMeta(
                    id=record.id,
                    query_id=task_id,
                    stock_code=record.code,
                    stock_name=record.name,
                    report_type=getattr(record, 'report_type', None),
                    created_at=record.created_at.isoformat() if record.created_at else None,
                ),
                summary=ReportSummary(
                    sentiment_score=record.sentiment_score,
                    operation_advice=record.operation_advice,
                    trend_prediction=record.trend_prediction,
                    analysis_summary=record.analysis_summary,
                ),
                strategy=ReportStrategy(
                    ideal_buy=str(getattr(record, 'ideal_buy', None)) if getattr(record, 'ideal_buy', None) is not None else None,
                    secondary_buy=str(getattr(record, 'secondary_buy', None)) if getattr(record, 'secondary_buy', None) is not None else None,
                    stop_loss=str(getattr(record, 'stop_loss', None)) if getattr(record, 'stop_loss', None) is not None else None,
                    take_profit=str(getattr(record, 'take_profit', None)) if getattr(record, 'take_profit', None) is not None else None,
                ),
            ).model_dump()
            return TaskStatus(
                task_id=task_id,
                status="completed",
                progress=100,
                result=AnalysisResultResponse(
                    query_id=task_id,
                    stock_code=record.code,
                    stock_name=record.name,
                    report=report_dict,
                    created_at=record.created_at.isoformat() if record.created_at else datetime.now().isoformat()
                ),
                error=None
            )

    except Exception as e:
        logger.error(f"Failed to query task status: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "internal_error",
                "message": f"Failed to query task status: {str(e)}"
            }
        )

    # 3. Task not found
    raise HTTPException(
        status_code=404,
        detail={
            "error": "not_found",
            "message": f"Task {task_id} does not exist or has expired"
        }
    )


# ============================================================
# Helper Functions
# ============================================================

def _build_analysis_report(
        report_data: Dict[str, Any],
        query_id: str,
        stock_code: str,
        stock_name: Optional[str] = None
) -> AnalysisReport:
    """
    Build an analysis report conforming to the API specification

    Args:
        report_data: Raw report data
        query_id: Query ID
        stock_code: Stock code
        stock_name: Stock name

    Returns:
        AnalysisReport: Structured analysis report
    """
    meta_data = report_data.get("meta", {})
    summary_data = report_data.get("summary", {})
    strategy_data = report_data.get("strategy", {})
    details_data = report_data.get("details", {})

    meta = ReportMeta(
        query_id=meta_data.get("query_id", query_id),
        stock_code=meta_data.get("stock_code", stock_code),
        stock_name=meta_data.get("stock_name", stock_name),
        report_type=meta_data.get("report_type", "detailed"),
        created_at=meta_data.get("created_at", datetime.now().isoformat()),
        current_price=meta_data.get("current_price"),
        change_pct=meta_data.get("change_pct"),
    )

    summary = ReportSummary(
        analysis_summary=summary_data.get("analysis_summary"),
        operation_advice=summary_data.get("operation_advice"),
        trend_prediction=summary_data.get("trend_prediction"),
        sentiment_score=summary_data.get("sentiment_score"),
        sentiment_label=summary_data.get("sentiment_label")
    )

    strategy = None
    if strategy_data:
        strategy = ReportStrategy(
            ideal_buy=strategy_data.get("ideal_buy"),
            secondary_buy=strategy_data.get("secondary_buy"),
            stop_loss=strategy_data.get("stop_loss"),
            take_profit=strategy_data.get("take_profit")
        )

    details = None
    if details_data:
        details = ReportDetails(
            news_content=details_data.get("news_summary") or details_data.get("news_content"),
            raw_result=details_data,
            context_snapshot=None
        )

    return AnalysisReport(
        meta=meta,
        summary=summary,
        strategy=strategy,
        details=details
    )
