# -*- coding: utf-8 -*-
"""
===================================
Stock Intelligent Analysis System - Market Review Module (A-Share / US Stocks)
===================================

Responsibilities:
1. Select market region based on MARKET_REVIEW_REGION config (cn / us / both)
2. Execute market review analysis and generate review report
3. Save and send review report
"""

import logging
from datetime import datetime
from typing import Optional

from src.config import get_config
from src.notification import NotificationService
from src.market_analyzer import MarketAnalyzer
from src.search_service import SearchService
from src.analyzer import GeminiAnalyzer


logger = logging.getLogger(__name__)


def run_market_review(
    notifier: NotificationService,
    analyzer: Optional[GeminiAnalyzer] = None,
    search_service: Optional[SearchService] = None,
    send_notification: bool = True,
    merge_notification: bool = False,
    override_region: Optional[str] = None,
) -> Optional[str]:
    """
    Execute market review analysis

    Args:
        notifier: Notification service
        analyzer: AI analyzer (optional)
        search_service: Search service (optional)
        send_notification: Whether to send notification
        merge_notification: Whether to merge push (skip this push, main layer merges individual stocks + market review for unified send, Issue #190)
        override_region: Override config's market_review_region (Issue #373 effective subset after trading day filtering)

    Returns:
        Market review report text
    """
    logger.info("Starting market review analysis...")
    config = get_config()
    region = (
        override_region
        if override_region is not None
        else (getattr(config, 'market_review_region', 'cn') or 'cn')
    )
    if region not in ('cn', 'us', 'both'):
        region = 'cn'

    try:
        if region == 'both':
            # Execute A-share + US stocks sequentially, merge reports
            cn_analyzer = MarketAnalyzer(
                search_service=search_service, analyzer=analyzer, region='cn'
            )
            us_analyzer = MarketAnalyzer(
                search_service=search_service, analyzer=analyzer, region='us'
            )
            logger.info("Generating A-share market review report...")
            cn_report = cn_analyzer.run_daily_review()
            logger.info("Generating US stock market review report...")
            us_report = us_analyzer.run_daily_review()
            review_report = ''
            if cn_report:
                review_report = f"# A-Share Market Review\n\n{cn_report}"
            if us_report:
                if review_report:
                    review_report += "\n\n---\n\n> The following is the US stock market review\n\n"
                review_report += f"# US Stock Market Review\n\n{us_report}"
            if not review_report:
                review_report = None
        else:
            market_analyzer = MarketAnalyzer(
                search_service=search_service,
                analyzer=analyzer,
                region=region,
            )
            review_report = market_analyzer.run_daily_review()

        if review_report:
            # Save report to file
            date_str = datetime.now().strftime('%Y%m%d')
            report_filename = f"market_review_{date_str}.md"
            filepath = notifier.save_report_to_file(
                f"# Market Review\n\n{review_report}",
                report_filename
            )
            logger.info(f"Market review report saved: {filepath}")

            # Push notification (skip in merge mode, main layer sends unified)
            if merge_notification and send_notification:
                logger.info("Merge push mode: skipping individual market review push, will send unified after individual stocks + market review")
            elif send_notification and notifier.is_available():
                # Add title
                report_content = f"Market Review\n\n{review_report}"

                success = notifier.send(report_content, email_send_to_all=True)
                if success:
                    logger.info("Market review push succeeded")
                else:
                    logger.warning("Market review push failed")
            elif not send_notification:
                logger.info("Skipped push notification (--no-notify)")

            return review_report

    except Exception as e:
        logger.error(f"Market review analysis failed: {e}")

    return None
