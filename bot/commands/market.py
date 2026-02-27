# -*- coding: utf-8 -*-
"""
===================================
Market Review Command
===================================

Execute a market review analysis and generate a market overview report.
"""

import logging
import threading
from typing import List

from bot.commands.base import BotCommand
from bot.models import BotMessage, BotResponse

logger = logging.getLogger(__name__)


class MarketCommand(BotCommand):
    """
    Market Review Command

    Execute a market review analysis, including:
    - Major index performance
    - Sector hotspots
    - Market sentiment
    - Market outlook

    Usage:
        /market - Run market review
    """

    @property
    def name(self) -> str:
        return "market"

    @property
    def aliases(self) -> List[str]:
        return ["m", "大盘", "复盘", "行情"]

    @property
    def description(self) -> str:
        return "Market review analysis"

    @property
    def usage(self) -> str:
        return "/market"

    def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
        """Execute the market review command"""
        logger.info(f"[MarketCommand] Starting market review analysis")

        # Run review in a background thread (to avoid blocking)
        thread = threading.Thread(
            target=self._run_market_review,
            args=(message,),
            daemon=True
        )
        thread.start()

        return BotResponse.markdown_response(
            "✅ **Market review task started**\n\n"
            "Analyzing:\n"
            "• Major index performance\n"
            "• Sector hotspot analysis\n"
            "• Market sentiment assessment\n"
            "• Market outlook\n\n"
            "Results will be pushed automatically when analysis is complete."
        )

    def _run_market_review(self, message: BotMessage) -> None:
        """Run market review in the background"""
        try:
            from src.config import get_config
            from src.notification import NotificationService
            from src.market_analyzer import MarketAnalyzer
            from src.search_service import SearchService
            from src.analyzer import GeminiAnalyzer

            config = get_config()
            notifier = NotificationService(source_message=message)

            # Initialize search service
            search_service = None
            if config.bocha_api_keys or config.tavily_api_keys or config.brave_api_keys or config.serpapi_keys:
                search_service = SearchService(
                    bocha_keys=config.bocha_api_keys,
                    tavily_keys=config.tavily_api_keys,
                    brave_keys=config.brave_api_keys,
                    serpapi_keys=config.serpapi_keys,
                    news_max_age_days=config.news_max_age_days,
                )

            # Initialize AI analyzer
            analyzer = None
            if config.gemini_api_key or config.openai_api_key:
                analyzer = GeminiAnalyzer()

            # Read market region from config, consistent with scheduled tasks/CLI
            region = getattr(config, 'market_review_region', 'cn')

            # Execute review
            market_analyzer = MarketAnalyzer(
                search_service=search_service,
                analyzer=analyzer,
                region=region,
            )

            review_report = market_analyzer.run_daily_review()

            if review_report:
                # Push results
                report_content = f"🎯 **Market Review**\n\n{review_report}"
                notifier.send(report_content, email_send_to_all=True)
                logger.info("[MarketCommand] Market review complete and pushed")
            else:
                logger.warning("[MarketCommand] Market review returned empty results")

        except Exception as e:
            logger.error(f"[MarketCommand] Market review failed: {e}")
            logger.exception(e)
