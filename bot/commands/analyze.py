# -*- coding: utf-8 -*-
"""
===================================
Stock Analysis Command
===================================

Analyze a specified stock and generate an AI analysis report.
"""

import re
import logging
from typing import List, Optional

from bot.commands.base import BotCommand
from bot.models import BotMessage, BotResponse
from data_provider.base import canonical_stock_code

logger = logging.getLogger(__name__)


class AnalyzeCommand(BotCommand):
    """
    Stock Analysis Command

    Analyze a specified stock code and generate an AI analysis report.

    Usage:
        /analyze 600519       - Analyze Kweichow Moutai (brief report)
        /analyze 600519 full  - Analyze and generate a full report
    """

    @property
    def name(self) -> str:
        return "analyze"

    @property
    def aliases(self) -> List[str]:
        return ["a", "分析", "查"]

    @property
    def description(self) -> str:
        return "Analyze a specific stock"

    @property
    def usage(self) -> str:
        return "/analyze <stock_code> [full]"

    def validate_args(self, args: List[str]) -> Optional[str]:
        """Validate arguments"""
        if not args:
            return "Please enter a stock code"

        code = args[0].upper()

        # Validate stock code format
        # A-shares: 6 digits
        # HK stocks: HK + 5 digits
        # US stocks: 1-5 uppercase letters + optional .XX suffix
        is_a_stock = re.match(r'^\d{6}$', code)
        is_hk_stock = re.match(r'^HK\d{5}$', code)
        is_us_stock = re.match(r'^[A-Z]{1,5}(\.[A-Z]{1,2})?$', code)

        if not (is_a_stock or is_hk_stock or is_us_stock):
            return f"Invalid stock code: {code} (A-shares: 6 digits / HK stocks: HK+5 digits / US stocks: 1-5 letters)"

        return None

    def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
        """Execute the analyze command"""
        code = canonical_stock_code(args[0])

        # Check if a full report is needed (default is brief; pass full/完整/详细 to switch)
        report_type = "simple"
        if len(args) > 1 and args[1].lower() in ["full", "完整", "详细"]:
            report_type = "full"
        logger.info(f"[AnalyzeCommand] Analyzing stock: {code}, report type: {report_type}")

        try:
            # Call the analysis service
            from src.services.task_service import get_task_service
            from src.enums import ReportType

            service = get_task_service()

            # Submit async analysis task
            result = service.submit_analysis(
                code=code,
                report_type=ReportType.from_str(report_type),
                source_message=message
            )

            if result.get("success"):
                task_id = result.get("task_id", "")
                return BotResponse.markdown_response(
                    f"✅ **Analysis task submitted**\n\n"
                    f"• Stock code: `{code}`\n"
                    f"• Report type: {ReportType.from_str(report_type).display_name}\n"
                    f"• Task ID: `{task_id[:20]}...`\n\n"
                    f"Results will be pushed automatically when analysis is complete."
                )
            else:
                error = result.get("error", "Unknown error")
                return BotResponse.error_response(f"Failed to submit analysis task: {error}")

        except Exception as e:
            logger.error(f"[AnalyzeCommand] Execution failed: {e}")
            return BotResponse.error_response(f"Analysis failed: {str(e)[:100]}")
