# -*- coding: utf-8 -*-
"""
===================================
History Record Related Models
===================================

Responsibilities:
1. Define history record list and detail models
2. Define complete analysis report models
"""

from typing import Optional, List, Any

from pydantic import BaseModel, Field


class HistoryItem(BaseModel):
    """History record summary (for list display)"""

    id: Optional[int] = Field(None, description="Analysis history record primary key ID")
    query_id: str = Field(..., description="Associated query_id for the analysis record (may be duplicated in batch analysis)")
    stock_code: str = Field(..., description="Stock code")
    stock_name: Optional[str] = Field(None, description="Stock name")
    report_type: Optional[str] = Field(None, description="Report type")
    sentiment_score: Optional[int] = Field(
        None,
        description="Sentiment score (0-100)",
        ge=0,
        le=100
    )
    operation_advice: Optional[str] = Field(None, description="Operation advice")
    created_at: Optional[str] = Field(None, description="Creation time")

    class Config:
        json_schema_extra = {
            "example": {
                "id": 1234,
                "query_id": "abc123",
                "stock_code": "600519",
                "stock_name": "Kweichow Moutai",
                "report_type": "detailed",
                "sentiment_score": 75,
                "operation_advice": "Hold",
                "created_at": "2024-01-01T12:00:00"
            }
        }


class HistoryListResponse(BaseModel):
    """History record list response"""

    total: int = Field(..., description="Total record count")
    page: int = Field(..., description="Current page number")
    limit: int = Field(..., description="Items per page")
    items: List[HistoryItem] = Field(default_factory=list, description="Record list")

    class Config:
        json_schema_extra = {
            "example": {
                "total": 100,
                "page": 1,
                "limit": 20,
                "items": []
            }
        }


class NewsIntelItem(BaseModel):
    """News intelligence entry"""

    title: str = Field(..., description="News title")
    snippet: str = Field("", description="News snippet (max 200 characters)")
    url: str = Field(..., description="News link")

    class Config:
        json_schema_extra = {
            "example": {
                "title": "Company releases earnings report, revenue up 20% YoY",
                "snippet": "Company announcement shows quarterly revenue increased 20% year-over-year...",
                "url": "https://example.com/news/123"
            }
        }


class NewsIntelResponse(BaseModel):
    """News intelligence response"""

    total: int = Field(..., description="Number of news items")
    items: List[NewsIntelItem] = Field(default_factory=list, description="News list")

    class Config:
        json_schema_extra = {
            "example": {
                "total": 2,
                "items": []
            }
        }


class ReportMeta(BaseModel):
    """Report metadata"""

    id: Optional[int] = Field(None, description="Analysis history record primary key ID (only present for historical reports)")
    query_id: str = Field(..., description="Associated query_id for the analysis record (may be duplicated in batch analysis)")
    stock_code: str = Field(..., description="Stock code")
    stock_name: Optional[str] = Field(None, description="Stock name")
    report_type: Optional[str] = Field(None, description="Report type")
    created_at: Optional[str] = Field(None, description="Creation time")
    current_price: Optional[float] = Field(None, description="Stock price at time of analysis")
    change_pct: Optional[float] = Field(None, description="Price change percentage at time of analysis (%)")


class ReportSummary(BaseModel):
    """Report summary section"""

    analysis_summary: Optional[str] = Field(None, description="Key conclusions")
    operation_advice: Optional[str] = Field(None, description="Operation advice")
    trend_prediction: Optional[str] = Field(None, description="Trend prediction")
    sentiment_score: Optional[int] = Field(
        None,
        description="Sentiment score (0-100)",
        ge=0,
        le=100
    )
    sentiment_label: Optional[str] = Field(None, description="Sentiment label")


class ReportStrategy(BaseModel):
    """Strategy price levels section"""

    ideal_buy: Optional[str] = Field(None, description="Ideal buy price")
    secondary_buy: Optional[str] = Field(None, description="Secondary buy price")
    stop_loss: Optional[str] = Field(None, description="Stop loss price")
    take_profit: Optional[str] = Field(None, description="Take profit price")


class ReportDetails(BaseModel):
    """Report details section"""

    news_content: Optional[str] = Field(None, description="News summary")
    raw_result: Optional[Any] = Field(None, description="Raw analysis result (JSON)")
    context_snapshot: Optional[Any] = Field(None, description="Context snapshot at time of analysis (JSON)")


class AnalysisReport(BaseModel):
    """Complete analysis report"""

    meta: ReportMeta = Field(..., description="Metadata")
    summary: ReportSummary = Field(..., description="Summary section")
    strategy: Optional[ReportStrategy] = Field(None, description="Strategy price levels section")
    details: Optional[ReportDetails] = Field(None, description="Details section")

    class Config:
        json_schema_extra = {
            "example": {
                "meta": {
                    "query_id": "abc123",
                    "stock_code": "600519",
                    "stock_name": "Kweichow Moutai",
                    "report_type": "detailed",
                    "created_at": "2024-01-01T12:00:00"
                },
                "summary": {
                    "analysis_summary": "Technicals are positive, recommend holding",
                    "operation_advice": "Hold",
                    "trend_prediction": "Bullish",
                    "sentiment_score": 75,
                    "sentiment_label": "Optimistic"
                },
                "strategy": {
                    "ideal_buy": "1800.00",
                    "secondary_buy": "1750.00",
                    "stop_loss": "1700.00",
                    "take_profit": "2000.00"
                },
                "details": None
            }
        }
