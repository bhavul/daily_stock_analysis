# -*- coding: utf-8 -*-
"""
===================================
A-Share Watchlist Smart Analysis System - Main Scheduler
===================================

Responsibilities:
1. Coordinate modules to complete the stock analysis workflow
2. Implement low-concurrency thread pool scheduling
3. Global exception handling to ensure a single stock failure does not affect the overall process
4. Provide command-line entry point

Usage:
    python main.py              # Normal run
    python main.py --debug      # Debug mode
    python main.py --dry-run    # Fetch data only, no analysis

Trading Philosophy (integrated into analysis):
- Strict entry strategy: Do not chase highs, do not buy when bias ratio > 5%
- Trend trading: Only trade when MA5 > MA10 > MA20 bullish alignment
- Efficiency first: Focus on stocks with good chip concentration
- Buy point preference: Buy on pullback to MA5/MA10 support with decreasing volume
"""
import os
from src.config import setup_env
setup_env()

# Proxy configuration - controlled by USE_PROXY environment variable, disabled by default
# GitHub Actions environment automatically skips proxy configuration
if os.getenv("GITHUB_ACTIONS") != "true" and os.getenv("USE_PROXY", "false").lower() == "true":
    # Local development environment, enable proxy (configure PROXY_HOST and PROXY_PORT in .env)
    proxy_host = os.getenv("PROXY_HOST", "127.0.0.1")
    proxy_port = os.getenv("PROXY_PORT", "10809")
    proxy_url = f"http://{proxy_host}:{proxy_port}"
    os.environ["http_proxy"] = proxy_url
    os.environ["https_proxy"] = proxy_url

import argparse
import logging
import sys
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

from data_provider.base import canonical_stock_code
from src.core.pipeline import StockAnalysisPipeline
from src.core.market_review import run_market_review

from src.config import get_config, Config
from src.logging_config import setup_logging


logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(
        description='A-Share Watchlist Smart Analysis System',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  python main.py                    # Normal run
  python main.py --debug            # Debug mode
  python main.py --dry-run          # Fetch data only, no AI analysis
  python main.py --stocks 600519,000001  # Analyze specific stocks
  python main.py --no-notify        # Do not send push notifications
  python main.py --single-notify    # Enable single-stock push mode (push immediately after each stock is analyzed)
  python main.py --schedule         # Enable scheduled task mode
  python main.py --market-review    # Run market review only
        '''
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug mode with verbose logging'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Fetch data only, no AI analysis'
    )

    parser.add_argument(
        '--stocks',
        type=str,
        help='Specify stock codes to analyze, comma-separated (overrides config file)'
    )

    parser.add_argument(
        '--no-notify',
        action='store_true',
        help='Do not send push notifications'
    )

    parser.add_argument(
        '--single-notify',
        action='store_true',
        help='Enable single-stock push mode: push immediately after each stock is analyzed, instead of a summary push'
    )

    parser.add_argument(
        '--workers',
        type=int,
        default=None,
        help='Number of concurrent threads (defaults to config value)'
    )

    parser.add_argument(
        '--schedule',
        action='store_true',
        help='Enable scheduled task mode, execute daily at a set time'
    )

    parser.add_argument(
        '--no-run-immediately',
        action='store_true',
        help='Do not execute immediately when scheduled task starts'
    )

    parser.add_argument(
        '--market-review',
        action='store_true',
        help='Run market review analysis only'
    )

    parser.add_argument(
        '--no-market-review',
        action='store_true',
        help='Skip market review analysis'
    )

    parser.add_argument(
        '--force-run',
        action='store_true',
        help='Skip trading day check and force full analysis (Issue #373)'
    )

    parser.add_argument(
        '--webui',
        action='store_true',
        help='Start Web management interface'
    )

    parser.add_argument(
        '--webui-only',
        action='store_true',
        help='Start Web service only, do not execute automatic analysis'
    )

    parser.add_argument(
        '--serve',
        action='store_true',
        help='Start FastAPI backend service (also executes analysis tasks)'
    )

    parser.add_argument(
        '--serve-only',
        action='store_true',
        help='Start FastAPI backend service only, do not automatically execute analysis'
    )

    parser.add_argument(
        '--port',
        type=int,
        default=8000,
        help='FastAPI service port (default 8000)'
    )

    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='FastAPI service listen address (default 0.0.0.0)'
    )

    parser.add_argument(
        '--no-context-snapshot',
        action='store_true',
        help='Do not save analysis context snapshots'
    )

    # === Backtest ===
    parser.add_argument(
        '--backtest',
        action='store_true',
        help='Run backtest (evaluate historical analysis results)'
    )

    parser.add_argument(
        '--backtest-code',
        type=str,
        default=None,
        help='Backtest only the specified stock code'
    )

    parser.add_argument(
        '--backtest-days',
        type=int,
        default=None,
        help='Backtest evaluation window (trading days, defaults to config value)'
    )

    parser.add_argument(
        '--backtest-force',
        action='store_true',
        help='Force backtest (recalculate even if results already exist)'
    )

    return parser.parse_args()


def _compute_trading_day_filter(
    config: Config,
    args: argparse.Namespace,
    stock_codes: List[str],
) -> Tuple[List[str], Optional[str], bool]:
    """
    Compute filtered stock list and effective market review region (Issue #373).

    Returns:
        (filtered_codes, effective_region, should_skip_all)
        - effective_region None = use config default (check disabled)
        - effective_region '' = all relevant markets closed, skip market review
        - should_skip_all: skip entire run when no stocks and no market review to run
    """
    force_run = getattr(args, 'force_run', False)
    if force_run or not getattr(config, 'trading_day_check_enabled', True):
        return (stock_codes, None, False)

    from src.core.trading_calendar import (
        get_market_for_stock,
        get_open_markets_today,
        compute_effective_region,
    )

    open_markets = get_open_markets_today()
    filtered_codes = []
    for code in stock_codes:
        mkt = get_market_for_stock(code)
        if mkt in open_markets or mkt is None:
            filtered_codes.append(code)

    if config.market_review_enabled and not getattr(args, 'no_market_review', False):
        effective_region = compute_effective_region(
            getattr(config, 'market_review_region', 'cn') or 'cn', open_markets
        )
    else:
        effective_region = None

    should_skip_all = (not filtered_codes) and (effective_region or '') == ''
    return (filtered_codes, effective_region, should_skip_all)


def run_full_analysis(
    config: Config,
    args: argparse.Namespace,
    stock_codes: Optional[List[str]] = None
):
    """
    Execute the complete analysis workflow (individual stocks + market review)

    This is the main function called by scheduled tasks
    """
    try:
        # Issue #373: Trading day filter (per-stock, per-market)
        effective_codes = stock_codes if stock_codes is not None else config.stock_list
        filtered_codes, effective_region, should_skip = _compute_trading_day_filter(
            config, args, effective_codes
        )
        if should_skip:
            logger.info(
                "All relevant markets are closed today, skipping execution. Use --force-run to force execution."
            )
            return
        if set(filtered_codes) != set(effective_codes):
            skipped = set(effective_codes) - set(filtered_codes)
            logger.info("Stocks in closed markets skipped today: %s", skipped)
        stock_codes = filtered_codes

        # Command-line argument --single-notify overrides config (#55)
        if getattr(args, 'single_notify', False):
            config.single_stock_notify = True

        # Issue #190: Merge individual stock and market review notifications
        merge_notification = (
            getattr(config, 'merge_email_notification', False)
            and config.market_review_enabled
            and not getattr(args, 'no_market_review', False)
            and not config.single_stock_notify
        )

        # Create scheduler
        save_context_snapshot = None
        if getattr(args, 'no_context_snapshot', False):
            save_context_snapshot = False
        query_id = uuid.uuid4().hex
        pipeline = StockAnalysisPipeline(
            config=config,
            max_workers=args.workers,
            query_id=query_id,
            query_source="cli",
            save_context_snapshot=save_context_snapshot
        )

        # 1. Run individual stock analysis
        results = pipeline.run(
            stock_codes=stock_codes,
            dry_run=args.dry_run,
            send_notification=not args.no_notify,
            merge_notification=merge_notification
        )

        # Issue #128: Analysis delay - add delay between individual stock analysis and market analysis
        analysis_delay = getattr(config, 'analysis_delay', 0)
        if (
            analysis_delay > 0
            and config.market_review_enabled
            and not args.no_market_review
            and effective_region != ''
        ):
            logger.info(f"Waiting {analysis_delay} seconds before executing market review (to avoid API rate limiting)...")
            time.sleep(analysis_delay)

        # 2. Run market review (if enabled and not in individual stock only mode)
        market_report = ""
        if (
            config.market_review_enabled
            and not args.no_market_review
            and effective_region != ''
        ):
            review_result = run_market_review(
                notifier=pipeline.notifier,
                analyzer=pipeline.analyzer,
                search_service=pipeline.search_service,
                send_notification=not args.no_notify,
                merge_notification=merge_notification,
                override_region=effective_region,
            )
            # If there are results, assign to market_report for subsequent Feishu document generation
            if review_result:
                market_report = review_result

        # Issue #190: Merged notification (individual stocks + market review)
        if merge_notification and (results or market_report) and not args.no_notify:
            parts = []
            if market_report:
                parts.append(f"# 📈 Market Review\n\n{market_report}")
            if results:
                dashboard_content = pipeline.notifier.generate_dashboard_report(results)
                parts.append(f"# 🚀 Stock Decision Dashboard\n\n{dashboard_content}")
            if parts:
                combined_content = "\n\n---\n\n".join(parts)
                if pipeline.notifier.is_available():
                    if pipeline.notifier.send(combined_content, email_send_to_all=True):
                        logger.info("Merged notification sent (individual stocks + market review)")
                    else:
                        logger.warning("Merged notification failed to send")

        # Output summary
        if results:
            logger.info("\n===== Analysis Results Summary =====")
            for r in sorted(results, key=lambda x: x.sentiment_score, reverse=True):
                emoji = r.get_emoji()
                logger.info(
                    f"{emoji} {r.name}({r.code}): {r.operation_advice} | "
                    f"Score {r.sentiment_score} | {r.trend_prediction}"
                )

        logger.info("\nTask execution completed")

        # === Generate Feishu cloud document ===
        try:
            from src.feishu_doc import FeishuDocManager

            feishu_doc = FeishuDocManager()
            if feishu_doc.is_configured() and (results or market_report):
                logger.info("Creating Feishu cloud document...")

                # 1. Prepare title "01-01 13:01 Market Review"
                tz_cn = timezone(timedelta(hours=8))
                now = datetime.now(tz_cn)
                doc_title = f"{now.strftime('%Y-%m-%d %H:%M')} Market Review"

                # 2. Prepare content (combine individual stock analysis and market review)
                full_content = ""

                # Add market review content (if available)
                if market_report:
                    full_content += f"# 📈 Market Review\n\n{market_report}\n\n---\n\n"

                # Add stock decision dashboard (generated by NotificationService)
                if results:
                    dashboard_content = pipeline.notifier.generate_dashboard_report(results)
                    full_content += f"# 🚀 Stock Decision Dashboard\n\n{dashboard_content}"

                # 3. Create document
                doc_url = feishu_doc.create_daily_doc(doc_title, full_content)
                if doc_url:
                    logger.info(f"Feishu cloud document created successfully: {doc_url}")
                    # Optional: Also push the document link to the group chat
                    if not args.no_notify:
                        pipeline.notifier.send(f"[{now.strftime('%Y-%m-%d %H:%M')}] Review document created successfully: {doc_url}")

        except Exception as e:
            logger.error(f"Feishu document generation failed: {e}")

        # === Auto backtest ===
        try:
            if getattr(config, 'backtest_enabled', False):
                from src.services.backtest_service import BacktestService

                logger.info("Starting automatic backtest...")
                service = BacktestService()
                stats = service.run_backtest(
                    force=False,
                    eval_window_days=getattr(config, 'backtest_eval_window_days', 10),
                    min_age_days=getattr(config, 'backtest_min_age_days', 14),
                    limit=200,
                )
                logger.info(
                    f"Automatic backtest completed: processed={stats.get('processed')} saved={stats.get('saved')} "
                    f"completed={stats.get('completed')} insufficient={stats.get('insufficient')} errors={stats.get('errors')}"
                )
        except Exception as e:
            logger.warning(f"Automatic backtest failed (ignored): {e}")

    except Exception as e:
        logger.exception(f"Analysis workflow execution failed: {e}")


def start_api_server(host: str, port: int, config: Config) -> None:
    """
    Start FastAPI service in a background thread

    Args:
        host: Listen address
        port: Listen port
        config: Configuration object
    """
    import threading
    import uvicorn

    def run_server():
        level_name = (config.log_level or "INFO").lower()
        uvicorn.run(
            "api.app:app",
            host=host,
            port=port,
            log_level=level_name,
            log_config=None,
        )

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    logger.info(f"FastAPI service started: http://{host}:{port}")


def start_bot_stream_clients(config: Config) -> None:
    """Start bot stream clients when enabled in config."""
    # Start DingTalk Stream client
    if config.dingtalk_stream_enabled:
        try:
            from bot.platforms import start_dingtalk_stream_background, DINGTALK_STREAM_AVAILABLE
            if DINGTALK_STREAM_AVAILABLE:
                if start_dingtalk_stream_background():
                    logger.info("[Main] Dingtalk Stream client started in background.")
                else:
                    logger.warning("[Main] Dingtalk Stream client failed to start.")
            else:
                logger.warning("[Main] Dingtalk Stream enabled but SDK is missing.")
                logger.warning("[Main] Run: pip install dingtalk-stream")
        except Exception as exc:
            logger.error(f"[Main] Failed to start Dingtalk Stream client: {exc}")

    # Start Feishu Stream client
    if getattr(config, 'feishu_stream_enabled', False):
        try:
            from bot.platforms import start_feishu_stream_background, FEISHU_SDK_AVAILABLE
            if FEISHU_SDK_AVAILABLE:
                if start_feishu_stream_background():
                    logger.info("[Main] Feishu Stream client started in background.")
                else:
                    logger.warning("[Main] Feishu Stream client failed to start.")
            else:
                logger.warning("[Main] Feishu Stream enabled but SDK is missing.")
                logger.warning("[Main] Run: pip install lark-oapi")
        except Exception as exc:
            logger.error(f"[Main] Failed to start Feishu Stream client: {exc}")


def main() -> int:
    """
    Main entry function

    Returns:
        Exit code (0 means success)
    """
    # Parse command-line arguments
    args = parse_arguments()

    # Load config (load before setting up logging to get log directory)
    config = get_config()

    # Configure logging (output to console and file)
    setup_logging(log_prefix="stock_analysis", debug=args.debug, log_dir=config.log_dir)

    logger.info("=" * 60)
    logger.info("A-Share Watchlist Smart Analysis System Started")
    logger.info(f"Runtime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # Validate config
    warnings = config.validate()
    for warning in warnings:
        logger.warning(warning)

    # Parse stock list (unified to uppercase Issue #355)
    stock_codes = None
    if args.stocks:
        stock_codes = [canonical_stock_code(c) for c in args.stocks.split(',') if (c or "").strip()]
        logger.info(f"Using command-line specified stock list: {stock_codes}")

    # === Handle --webui / --webui-only arguments, map to --serve / --serve-only ===
    if args.webui:
        args.serve = True
    if args.webui_only:
        args.serve_only = True

    # Backward compatibility with legacy WEBUI_ENABLED environment variable
    if config.webui_enabled and not (args.serve or args.serve_only):
        args.serve = True

    # === Start Web service (if enabled) ===
    start_serve = (args.serve or args.serve_only) and os.getenv("GITHUB_ACTIONS") != "true"

    # Backward compatibility with legacy WEBUI_HOST/WEBUI_PORT: use legacy variables if user did not specify --host/--port
    if start_serve:
        if args.host == '0.0.0.0' and os.getenv('WEBUI_HOST'):
            args.host = os.getenv('WEBUI_HOST')
        if args.port == 8000 and os.getenv('WEBUI_PORT'):
            args.port = int(os.getenv('WEBUI_PORT'))

    bot_clients_started = False
    if start_serve:
        try:
            start_api_server(host=args.host, port=args.port, config=config)
            bot_clients_started = True
        except Exception as e:
            logger.error(f"Failed to start FastAPI service: {e}")

    if bot_clients_started:
        start_bot_stream_clients(config)

    # === Web service only mode: do not automatically execute analysis ===
    if args.serve_only:
        logger.info("Mode: Web service only")
        logger.info(f"Web service running at: http://{args.host}:{args.port}")
        logger.info("Trigger analysis via /api/v1/analysis/stock/{code} endpoint")
        logger.info(f"API docs: http://{args.host}:{args.port}/docs")
        logger.info("Press Ctrl+C to exit...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("\nUser interrupted, exiting program")
        return 0

    try:
        # Mode 0: Backtest
        if getattr(args, 'backtest', False):
            logger.info("Mode: Backtest")
            from src.services.backtest_service import BacktestService

            service = BacktestService()
            stats = service.run_backtest(
                code=getattr(args, 'backtest_code', None),
                force=getattr(args, 'backtest_force', False),
                eval_window_days=getattr(args, 'backtest_days', None),
            )
            logger.info(
                f"Backtest completed: processed={stats.get('processed')} saved={stats.get('saved')} "
                f"completed={stats.get('completed')} insufficient={stats.get('insufficient')} errors={stats.get('errors')}"
            )
            return 0

        # Mode 1: Market review only
        if args.market_review:
            from src.analyzer import GeminiAnalyzer
            from src.core.market_review import run_market_review
            from src.notification import NotificationService
            from src.search_service import SearchService

            # Issue #373: Trading day check for market-review-only mode.
            # Do NOT use _compute_trading_day_filter here: that helper checks
            # config.market_review_enabled, which would wrongly block an
            # explicit --market-review invocation when the flag is disabled.
            effective_region = None
            if not getattr(args, 'force_run', False) and getattr(config, 'trading_day_check_enabled', True):
                from src.core.trading_calendar import get_open_markets_today, compute_effective_region as _compute_region
                open_markets = get_open_markets_today()
                effective_region = _compute_region(
                    getattr(config, 'market_review_region', 'cn') or 'cn', open_markets
                )
                if effective_region == '':
                    logger.info("All relevant markets for market review are closed today, skipping execution. Use --force-run to force execution.")
                    return 0

            logger.info("Mode: Market review only")
            notifier = NotificationService()

            # Initialize search service and analyzer (if configured)
            search_service = None
            analyzer = None

            if config.bocha_api_keys or config.tavily_api_keys or config.brave_api_keys or config.serpapi_keys:
                search_service = SearchService(
                    bocha_keys=config.bocha_api_keys,
                    tavily_keys=config.tavily_api_keys,
                    brave_keys=config.brave_api_keys,
                    serpapi_keys=config.serpapi_keys,
                    news_max_age_days=config.news_max_age_days,
                )

            if config.gemini_api_key or config.openai_api_key:
                analyzer = GeminiAnalyzer(api_key=config.gemini_api_key)
                if not analyzer.is_available():
                    logger.warning("AI analyzer is unavailable after initialization, please check API Key configuration")
                    analyzer = None
            else:
                logger.warning("No API Key detected (Gemini/OpenAI), will only use templates to generate reports")

            run_market_review(
                notifier=notifier,
                analyzer=analyzer,
                search_service=search_service,
                send_notification=not args.no_notify,
                override_region=effective_region,
            )
            return 0

        # Mode 2: Scheduled task mode
        if args.schedule or config.schedule_enabled:
            logger.info("Mode: Scheduled task")
            logger.info(f"Daily execution time: {config.schedule_time}")

            # Determine whether to run immediately:
            # Command line arg --no-run-immediately overrides config if present.
            # Otherwise use config (defaults to True).
            should_run_immediately = config.schedule_run_immediately
            if getattr(args, 'no_run_immediately', False):
                should_run_immediately = False

            logger.info(f"Execute immediately on startup: {should_run_immediately}")

            from src.scheduler import run_with_schedule

            def scheduled_task():
                run_full_analysis(config, args, stock_codes)

            run_with_schedule(
                task=scheduled_task,
                schedule_time=config.schedule_time,
                run_immediately=should_run_immediately
            )
            return 0

        # Mode 3: Normal single run
        if config.run_immediately:
            run_full_analysis(config, args, stock_codes)
        else:
            logger.info("Configured to not run analysis immediately (RUN_IMMEDIATELY=false)")

        logger.info("\nProgram execution completed")

        # If service is enabled and not in scheduled task mode, keep program running
        keep_running = start_serve and not (args.schedule or config.schedule_enabled)
        if keep_running:
            logger.info("API service running (press Ctrl+C to exit)...")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass

        return 0

    except KeyboardInterrupt:
        logger.info("\nUser interrupted, exiting program")
        return 130

    except Exception as e:
        logger.exception(f"Program execution failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
