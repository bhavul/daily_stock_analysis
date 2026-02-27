# -*- coding: utf-8 -*-
"""
===================================
Analysis Related Models
===================================

Responsibilities:
1. Define analysis request and response models
2. Define task status models
3. Define async task queue related models
"""

from typing import Optional, List, Any
from enum import Enum

from pydantic import BaseModel, Field


class TaskStatusEnum(str, Enum):
    """Task status enumeration"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class AnalyzeRequest(BaseModel):
    """Analysis request model"""

    stock_code: Optional[str] = Field(
        None,
        description="Single stock code",
        example="600519"
    )
    stock_codes: Optional[List[str]] = Field(
        None,
        description="Multiple stock codes (use either this or stock_code)",
        example=["600519", "000858"]
    )
    report_type: str = Field(
        "detailed",
        description="Report type",
        pattern="^(simple|detailed)$"
    )
    force_refresh: bool = Field(
        True,
        description="Whether to force refresh (ignore cache)"
    )
    async_mode: bool = Field(
        False,
        description="Whether to use asynchronous mode"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "stock_code": "600519",
                "report_type": "detailed",
                "force_refresh": False,
                "async_mode": False
            }
        }


class AnalysisResultResponse(BaseModel):
    """Analysis result response model"""

    query_id: str = Field(..., description="Unique identifier for the analysis record")
    stock_code: str = Field(..., description="Stock code")
    stock_name: Optional[str] = Field(None, description="Stock name")
    report: Optional[Any] = Field(None, description="Analysis report")
    created_at: str = Field(..., description="Creation time")

    class Config:
        json_schema_extra = {
            "example": {
                "query_id": "abc123def456",
                "stock_code": "600519",
                "stock_name": "Kweichow Moutai",
                "report": {
                    "summary": {
                        "sentiment_score": 75,
                        "operation_advice": "Hold"
                    }
                },
                "created_at": "2024-01-01T12:00:00"
            }
        }


class TaskAccepted(BaseModel):
    """Async task accepted response"""

    task_id: str = Field(..., description="Task ID for status queries")
    status: str = Field(
        ...,
        description="Task status",
        pattern="^(pending|processing)$"
    )
    message: Optional[str] = Field(None, description="Informational message")

    class Config:
        json_schema_extra = {
            "example": {
                "task_id": "task_abc123",
                "status": "pending",
                "message": "Analysis task accepted"
            }
        }


class TaskStatus(BaseModel):
    """Task status model"""

    task_id: str = Field(..., description="Task ID")
    status: str = Field(
        ...,
        description="Task status",
        pattern="^(pending|processing|completed|failed)$"
    )
    progress: Optional[int] = Field(
        None,
        description="Progress percentage (0-100)",
        ge=0,
        le=100
    )
    result: Optional[AnalysisResultResponse] = Field(
        None,
        description="Analysis result (only present when completed)"
    )
    error: Optional[str] = Field(
        None,
        description="Error message (only present when failed)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "task_id": "task_abc123",
                "status": "completed",
                "progress": 100,
                "result": None,
                "error": None
            }
        }


class TaskInfo(BaseModel):
    """
    Task detail model

    Used for task lists and SSE event push
    """

    task_id: str = Field(..., description="Task ID")
    stock_code: str = Field(..., description="Stock code")
    stock_name: Optional[str] = Field(None, description="Stock name")
    status: TaskStatusEnum = Field(..., description="Task status")
    progress: int = Field(0, description="Progress percentage (0-100)", ge=0, le=100)
    message: Optional[str] = Field(None, description="Status message")
    report_type: str = Field("detailed", description="Report type")
    created_at: str = Field(..., description="Creation time")
    started_at: Optional[str] = Field(None, description="Execution start time")
    completed_at: Optional[str] = Field(None, description="Completion time")
    error: Optional[str] = Field(None, description="Error message (only present when failed)")

    class Config:
        json_schema_extra = {
            "example": {
                "task_id": "abc123def456",
                "stock_code": "600519",
                "stock_name": "Kweichow Moutai",
                "status": "processing",
                "progress": 50,
                "message": "Analyzing...",
                "report_type": "detailed",
                "created_at": "2026-02-05T10:30:00",
                "started_at": "2026-02-05T10:30:01",
                "completed_at": None,
                "error": None
            }
        }


class TaskListResponse(BaseModel):
    """Task list response model"""

    total: int = Field(..., description="Total number of tasks")
    pending: int = Field(..., description="Number of pending tasks")
    processing: int = Field(..., description="Number of tasks in progress")
    tasks: List[TaskInfo] = Field(..., description="Task list")

    class Config:
        json_schema_extra = {
            "example": {
                "total": 3,
                "pending": 1,
                "processing": 2,
                "tasks": []
            }
        }


class DuplicateTaskErrorResponse(BaseModel):
    """Duplicate task error response model"""

    error: str = Field("duplicate_task", description="Error type")
    message: str = Field(..., description="Error message")
    stock_code: str = Field(..., description="Stock code")
    existing_task_id: str = Field(..., description="Existing task ID")

    class Config:
        json_schema_extra = {
            "example": {
                "error": "duplicate_task",
                "message": "Stock 600519 is already being analyzed",
                "stock_code": "600519",
                "existing_task_id": "abc123def456"
            }
        }
