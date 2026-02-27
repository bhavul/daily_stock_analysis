# -*- coding: utf-8 -*-
"""
===================================
A-Share Watchlist Smart Analysis System - Analysis History Storage Unit Tests
===================================

Responsibilities:
1. Verify analysis history save logic
2. Verify context snapshot save toggle
"""

import os
import tempfile
import unittest

from src.config import Config
from src.storage import DatabaseManager, AnalysisHistory
from src.analyzer import AnalysisResult


class AnalysisHistoryTestCase(unittest.TestCase):
    """Analysis history storage tests"""

    def setUp(self) -> None:
        """Initialize an isolated database for each test case"""
        self._temp_dir = tempfile.TemporaryDirectory()
        self._db_path = os.path.join(self._temp_dir.name, "test_analysis_history.db")
        os.environ["DATABASE_PATH"] = self._db_path

        Config._instance = None
        DatabaseManager.reset_instance()
        self.db = DatabaseManager.get_instance()

    def tearDown(self) -> None:
        """Clean up resources"""
        DatabaseManager.reset_instance()
        self._temp_dir.cleanup()

    def _build_result(self) -> AnalysisResult:
        """Build an analysis result"""
        return AnalysisResult(
            code="600519",
            name="Kweichow Moutai",
            sentiment_score=78,
            trend_prediction="Bullish",
            operation_advice="Hold",
            analysis_summary="Solid fundamentals, short-term oscillation",
        )

    def test_save_analysis_history_with_snapshot(self) -> None:
        """Save history record and write context snapshot"""
        result = self._build_result()
        result.dashboard = {
            "battle_plan": {
                "sniper_points": {
                    "ideal_buy": "Ideal buy point: 125.5 yuan",
                    "secondary_buy": "120",
                    "stop_loss": "Stop loss: 110 yuan",
                    "take_profit": "Target price: 150.0 yuan",
                }
            }
        }
        context_snapshot = {"enhanced_context": {"code": "600519"}}

        saved = self.db.save_analysis_history(
            result=result,
            query_id="query_001",
            report_type="simple",
            news_content="News summary",
            context_snapshot=context_snapshot,
            save_snapshot=True
        )

        self.assertEqual(saved, 1)

        history = self.db.get_analysis_history(code="600519", days=7, limit=10)
        self.assertEqual(len(history), 1)

        with self.db.get_session() as session:
            row = session.query(AnalysisHistory).first()
            if row is None:
                self.fail("Saved history record not found")
            self.assertEqual(row.query_id, "query_001")
            self.assertIsNotNone(row.context_snapshot)
            self.assertEqual(row.ideal_buy, 125.5)
            self.assertEqual(row.secondary_buy, 120.0)
            self.assertEqual(row.stop_loss, 110.0)
            self.assertEqual(row.take_profit, 150.0)

    def test_save_analysis_history_without_snapshot(self) -> None:
        """context_snapshot should not be written when snapshot saving is disabled"""
        result = self._build_result()

        saved = self.db.save_analysis_history(
            result=result,
            query_id="query_002",
            report_type="simple",
            news_content="News summary",
            context_snapshot={"foo": "bar"},
            save_snapshot=False
        )

        self.assertEqual(saved, 1)

        with self.db.get_session() as session:
            row = session.query(AnalysisHistory).first()
            if row is None:
                self.fail("Saved history record not found")
            self.assertIsNone(row.context_snapshot)


if __name__ == "__main__":
    unittest.main()
