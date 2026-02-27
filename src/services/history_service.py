# -*- coding: utf-8 -*-
"""
===================================
History Query Service Layer
===================================

Responsibilities:
1. Encapsulate history record query logic
2. Provide pagination and filtering capabilities
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

from src.storage import DatabaseManager

logger = logging.getLogger(__name__)


class HistoryService:
    """
    History Query Service

    Encapsulates query logic for historical analysis records
    """

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        """
        Initialize the history query service

        Args:
            db_manager: Database manager (optional, defaults to singleton)
        """
        self.db = db_manager or DatabaseManager.get_instance()

    def get_history_list(
        self,
        stock_code: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        page: int = 1,
        limit: int = 20
    ) -> Dict[str, Any]:
        """
        Get historical analysis list

        Args:
            stock_code: Stock code filter
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            page: Page number
            limit: Number of items per page

        Returns:
            Dictionary containing total and items
        """
        try:
            # Parse date parameters
            start_dt = None
            end_dt = None

            if start_date:
                try:
                    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                except ValueError:
                    logger.warning(f"Invalid start_date format: {start_date}")

            if end_date:
                try:
                    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
                except ValueError:
                    logger.warning(f"Invalid end_date format: {end_date}")

            # Calculate offset
            offset = (page - 1) * limit

            # Use paginated query method
            records, total = self.db.get_analysis_history_paginated(
                code=stock_code,
                start_date=start_dt,
                end_date=end_dt,
                offset=offset,
                limit=limit
            )

            # Convert to response format
            items = []
            for record in records:
                items.append({
                    "id": record.id,
                    "query_id": record.query_id,
                    "stock_code": record.code,
                    "stock_name": record.name,
                    "report_type": record.report_type,
                    "sentiment_score": record.sentiment_score,
                    "operation_advice": record.operation_advice,
                    "created_at": record.created_at.isoformat() if record.created_at else None,
                })

            return {
                "total": total,
                "items": items,
            }

        except Exception as e:
            logger.error(f"Failed to query history list: {e}", exc_info=True)
            return {"total": 0, "items": []}

    def get_history_detail_by_id(self, record_id: int) -> Optional[Dict[str, Any]]:
        """
        Get historical report details

        Uses database primary key for precise lookup to avoid returning incorrect
        records when query_id is duplicated during batch analysis.

        Args:
            record_id: Analysis history record primary key ID

        Returns:
            Complete analysis report dictionary, or None if not found
        """
        try:
            record = self.db.get_analysis_history_by_id(record_id)
            if not record:
                return None

            raw_result = None
            if record.raw_result:
                try:
                    raw_result = json.loads(record.raw_result)
                except json.JSONDecodeError:
                    raw_result = record.raw_result

            context_snapshot = None
            if record.context_snapshot:
                try:
                    context_snapshot = json.loads(record.context_snapshot)
                except json.JSONDecodeError:
                    context_snapshot = record.context_snapshot

            return {
                "id": record.id,
                "query_id": record.query_id,
                "stock_code": record.code,
                "stock_name": record.name,
                "report_type": record.report_type,
                "created_at": record.created_at.isoformat() if record.created_at else None,
                "analysis_summary": record.analysis_summary,
                "operation_advice": record.operation_advice,
                "trend_prediction": record.trend_prediction,
                "sentiment_score": record.sentiment_score,
                "sentiment_label": self._get_sentiment_label(record.sentiment_score or 50),
                "ideal_buy": str(record.ideal_buy) if record.ideal_buy else None,
                "secondary_buy": str(record.secondary_buy) if record.secondary_buy else None,
                "stop_loss": str(record.stop_loss) if record.stop_loss else None,
                "take_profit": str(record.take_profit) if record.take_profit else None,
                "news_content": record.news_content,
                "raw_result": raw_result,
                "context_snapshot": context_snapshot,
            }
        except Exception as e:
            logger.error(f"Failed to query history detail by ID: {e}", exc_info=True)
            return None

    def get_news_intel(self, query_id: str, limit: int = 20) -> List[Dict[str, str]]:
        """
        Get news intelligence associated with a given query_id

        Args:
            query_id: Analysis record unique identifier
            limit: Maximum number of results to return

        Returns:
            List of news intelligence items (containing title, snippet, url)
        """
        try:
            records = self.db.get_news_intel_by_query_id(query_id=query_id, limit=limit)

            if not records:
                records = self._fallback_news_by_analysis_context(query_id=query_id, limit=limit)

            items: List[Dict[str, str]] = []
            for record in records:
                snippet = (record.snippet or "").strip()
                if len(snippet) > 200:
                    snippet = f"{snippet[:197]}..."
                items.append({
                    "title": record.title,
                    "snippet": snippet,
                    "url": record.url,
                })

            return items

        except Exception as e:
            logger.error(f"Failed to query news intelligence: {e}", exc_info=True)
            return []

    def get_news_intel_by_record_id(self, record_id: int, limit: int = 20) -> List[Dict[str, str]]:
        """
        Get news intelligence associated with an analysis history record ID

        Resolves record_id to query_id, then calls get_news_intel.

        Args:
            record_id: Analysis history record primary key ID
            limit: Maximum number of results to return

        Returns:
            List of news intelligence items (containing title, snippet, url)
        """
        try:
            # Look up the AnalysisHistory record by record_id
            record = self.db.get_analysis_history_by_id(record_id)
            if not record:
                logger.warning(f"No analysis record found for record_id={record_id}")
                return []

            # Get query_id from the record and call the original method
            return self.get_news_intel(query_id=record.query_id, limit=limit)

        except Exception as e:
            logger.error(f"Failed to query news intelligence by record_id: {e}", exc_info=True)
            return []

    def _fallback_news_by_analysis_context(self, query_id: str, limit: int) -> List[Any]:
        """
        Fallback by analysis context when direct query_id lookup returns no news.

        Typical scenarios:
        - URL-level dedup keeps one canonical news row across repeated analyses.
        - Legacy records may have different historical query_id strategies.
        """
        records = self.db.get_analysis_history(query_id=query_id, limit=1)
        if not records:
            return []

        analysis = records[0]
        if not analysis.code or not analysis.created_at:
            return []

        # Narrow down to same-stock recent news, then filter by analysis time window.
        days = max(1, (datetime.now() - analysis.created_at).days + 1)
        candidates = self.db.get_recent_news(code=analysis.code, days=days, limit=max(limit * 5, 50))

        start_time = analysis.created_at - timedelta(hours=6)
        end_time = analysis.created_at + timedelta(hours=6)
        matched = [
            item for item in candidates
            if item.fetched_at and start_time <= item.fetched_at <= end_time
        ]

        return matched[:limit]

    def _get_sentiment_label(self, score: int) -> str:
        """
        Get sentiment label based on score

        Args:
            score: Sentiment score (0-100)

        Returns:
            Sentiment label string
        """
        if score >= 80:
            return "Extremely Bullish"
        elif score >= 60:
            return "Bullish"
        elif score >= 40:
            return "Neutral"
        elif score >= 20:
            return "Bearish"
        else:
            return "Extremely Bearish"
