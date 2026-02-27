# -*- coding: utf-8 -*-
"""
===================================
A-Share Watchlist Intelligent Analysis System - Core Analysis Pipeline
===================================

Responsibilities:
1. Manage the entire analysis workflow
2. Coordinate data fetching, storage, search, analysis, and notification modules
3. Implement concurrency control and exception handling
4. Provide core stock analysis functionality
"""

import logging
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import List, Dict, Any, Optional, Tuple

import pandas as pd

from src.config import get_config, Config
from src.storage import get_db
from data_provider import DataFetcherManager
from data_provider.realtime_types import ChipDistribution
from src.analyzer import GeminiAnalyzer, AnalysisResult, STOCK_NAME_MAP
from src.notification import NotificationService, NotificationChannel
from src.search_service import SearchService
from src.enums import ReportType
from src.stock_analyzer import StockTrendAnalyzer, TrendAnalysisResult
from src.core.trading_calendar import get_market_for_stock, is_market_open
from bot.models import BotMessage


logger = logging.getLogger(__name__)


class StockAnalysisPipeline:
    """
    Stock analysis main pipeline scheduler

    Responsibilities:
    1. Manage the entire analysis workflow
    2. Coordinate data fetching, storage, search, analysis, and notification modules
    3. Implement concurrency control and exception handling
    """

    def __init__(
        self,
        config: Optional[Config] = None,
        max_workers: Optional[int] = None,
        source_message: Optional[BotMessage] = None,
        query_id: Optional[str] = None,
        query_source: Optional[str] = None,
        save_context_snapshot: Optional[bool] = None
    ):
        """
        Initialize the scheduler

        Args:
            config: Configuration object (optional, uses global config by default)
            max_workers: Maximum concurrent thread count (optional, reads from config by default)
        """
        self.config = config or get_config()
        self.max_workers = max_workers or self.config.max_workers
        self.source_message = source_message
        self.query_id = query_id
        self.query_source = self._resolve_query_source(query_source)
        self.save_context_snapshot = (
            self.config.save_context_snapshot if save_context_snapshot is None else save_context_snapshot
        )

        # Initialize modules
        self.db = get_db()
        self.fetcher_manager = DataFetcherManager()
        # No longer creating separate akshare_fetcher; using unified fetcher_manager for enhanced data
        self.trend_analyzer = StockTrendAnalyzer()  # Trend analyzer
        self.analyzer = GeminiAnalyzer()
        self.notifier = NotificationService(source_message=source_message)

        # Initialize search service
        self.search_service = SearchService(
            bocha_keys=self.config.bocha_api_keys,
            tavily_keys=self.config.tavily_api_keys,
            brave_keys=self.config.brave_api_keys,
            serpapi_keys=self.config.serpapi_keys,
            news_max_age_days=self.config.news_max_age_days,
        )

        logger.info(f"Scheduler initialization complete, max concurrency: {self.max_workers}")
        logger.info("Trend analyzer enabled (MA5>MA10>MA20 bullish alignment detection)")
        # Print realtime quote/chip config status
        if self.config.enable_realtime_quote:
            logger.info(f"Realtime quotes enabled (priority: {self.config.realtime_source_priority})")
        else:
            logger.info("Realtime quotes disabled, will use historical closing prices")
        if self.config.enable_chip_distribution:
            logger.info("Chip distribution analysis enabled")
        else:
            logger.info("Chip distribution analysis disabled")
        if self.search_service.is_available:
            logger.info("Search service enabled (Tavily/SerpAPI)")
        else:
            logger.warning("Search service not enabled (API Key not configured)")

    def fetch_and_save_stock_data(
        self,
        code: str,
        force_refresh: bool = False
    ) -> Tuple[bool, Optional[str]]:
        """
        Fetch and save data for a single stock

        Resume logic:
        1. Check if today's data already exists in database
        2. If yes and not force refresh, skip network request
        3. Otherwise fetch from data source and save

        Args:
            code: Stock code
            force_refresh: Whether to force refresh (ignore local cache)

        Returns:
            Tuple[success, error_message]
        """
        try:
            today = date.today()

            # Resume check: skip if today's data already exists
            if not force_refresh and self.db.has_today_data(code, today):
                logger.info(f"[{code}] Today's data already exists, skipping fetch (resume)")
                return True, None

            # Fetch data from data source
            logger.info(f"[{code}] Starting data fetch from data source...")
            df, source_name = self.fetcher_manager.get_daily_data(code, days=30)

            if df is None or df.empty:
                return False, "Fetched data is empty"

            # Save to database
            saved_count = self.db.save_daily_data(df, code, source_name)
            logger.info(f"[{code}] Data saved successfully (source: {source_name}, {saved_count} new records)")

            return True, None

        except Exception as e:
            error_msg = f"Failed to fetch/save data: {str(e)}"
            logger.error(f"[{code}] {error_msg}")
            return False, error_msg

    def analyze_stock(self, code: str, report_type: ReportType, query_id: str) -> Optional[AnalysisResult]:
        """
        Analyze a single stock (enhanced: includes volume ratio, turnover rate, chip analysis, multi-dimensional intelligence)

        Workflow:
        1. Get realtime quotes (volume ratio, turnover rate) - via DataFetcherManager with auto failover
        2. Get chip distribution - via DataFetcherManager with circuit breaker protection
        3. Perform trend analysis (based on trading philosophy)
        4. Multi-dimensional intelligence search (latest news + risk investigation + earnings expectations)
        5. Get analysis context from database
        6. Call AI for comprehensive analysis

        Args:
            query_id: Query chain correlation ID
            code: Stock code
            report_type: Report type

        Returns:
            AnalysisResult or None (if analysis fails)
        """
        try:
            # Get stock name (prefer real name from realtime quotes)
            stock_name = STOCK_NAME_MAP.get(code, '')

            # Step 1: Get realtime quotes (volume ratio, turnover rate, etc.) - unified entry, auto failover
            realtime_quote = None
            try:
                realtime_quote = self.fetcher_manager.get_realtime_quote(code)
                if realtime_quote:
                    # Use real stock name from realtime quotes
                    if realtime_quote.name:
                        stock_name = realtime_quote.name
                    # Compatible with field differences across data sources (some may not have volume_ratio)
                    volume_ratio = getattr(realtime_quote, 'volume_ratio', None)
                    turnover_rate = getattr(realtime_quote, 'turnover_rate', None)
                    logger.info(f"[{code}] {stock_name} realtime quote: price={realtime_quote.price}, "
                              f"volume_ratio={volume_ratio}, turnover_rate={turnover_rate}% "
                              f"(source: {realtime_quote.source.value if hasattr(realtime_quote, 'source') else 'unknown'})")
                else:
                    logger.info(f"[{code}] Realtime quote fetch failed or disabled, will use historical data for analysis")
            except Exception as e:
                logger.warning(f"[{code}] Failed to get realtime quote: {e}")

            # If still no name, use code as name
            if not stock_name:
                stock_name = f'Stock {code}'

            # Step 2: Get chip distribution - unified entry, with circuit breaker protection
            chip_data = None
            try:
                chip_data = self.fetcher_manager.get_chip_distribution(code)
                if chip_data:
                    logger.info(f"[{code}] Chip distribution: profit_ratio={chip_data.profit_ratio:.1%}, "
                              f"90% concentration={chip_data.concentration_90:.2%}")
                else:
                    logger.debug(f"[{code}] Chip distribution fetch failed or disabled")
            except Exception as e:
                logger.warning(f"[{code}] Failed to get chip distribution: {e}")

            # If agent mode is enabled, or specific agent skills are configured, use the Agent analysis pipeline
            use_agent = getattr(self.config, 'agent_mode', False)
            if not use_agent:
                # Auto-enable agent mode when specific skills are configured (e.g., scheduled task with strategy)
                configured_skills = getattr(self.config, 'agent_skills', [])
                if configured_skills and configured_skills != ['all']:
                    use_agent = True
                    logger.info(f"[{code}] Auto-enabled agent mode due to configured skills: {configured_skills}")

            if use_agent:
                logger.info(f"[{code}] Using Agent mode for analysis")
                return self._analyze_with_agent(code, report_type, query_id, stock_name, realtime_quote, chip_data)

            # Step 3: Trend analysis (based on trading philosophy)
            trend_result: Optional[TrendAnalysisResult] = None
            try:
                end_date = date.today()
                start_date = end_date - timedelta(days=89)  # ~60 trading days for MA60
                historical_bars = self.db.get_data_range(code, start_date, end_date)
                if historical_bars:
                    df = pd.DataFrame([bar.to_dict() for bar in historical_bars])
                    # Issue #234: Augment with realtime for intraday MA calculation
                    if self.config.enable_realtime_quote and realtime_quote:
                        df = self._augment_historical_with_realtime(df, realtime_quote, code)
                    trend_result = self.trend_analyzer.analyze(df, code)
                    logger.info(f"[{code}] Trend analysis: {trend_result.trend_status.value}, "
                              f"buy_signal={trend_result.buy_signal.value}, score={trend_result.signal_score}")
            except Exception as e:
                logger.warning(f"[{code}] Trend analysis failed: {e}", exc_info=True)

            # Step 4: Multi-dimensional intelligence search (latest news + risk investigation + earnings expectations)
            news_context = None
            if self.search_service.is_available:
                logger.info(f"[{code}] Starting multi-dimensional intelligence search...")

                # Use multi-dimensional search (up to 5 searches)
                intel_results = self.search_service.search_comprehensive_intel(
                    stock_code=code,
                    stock_name=stock_name,
                    max_searches=5
                )

                # Format intelligence report
                if intel_results:
                    news_context = self.search_service.format_intel_report(intel_results, stock_name)
                    total_results = sum(
                        len(r.results) for r in intel_results.values() if r.success
                    )
                    logger.info(f"[{code}] Intelligence search complete: {total_results} total results")
                    logger.debug(f"[{code}] Intelligence search results:\n{news_context}")

                    # Save news intelligence to database (for subsequent review and query)
                    try:
                        query_context = self._build_query_context(query_id=query_id)
                        for dim_name, response in intel_results.items():
                            if response and response.success and response.results:
                                self.db.save_news_intel(
                                    code=code,
                                    name=stock_name,
                                    dimension=dim_name,
                                    query=response.query,
                                    response=response,
                                    query_context=query_context
                                )
                    except Exception as e:
                        logger.warning(f"[{code}] Failed to save news intelligence: {e}")
            else:
                logger.info(f"[{code}] Search service unavailable, skipping intelligence search")

            # Step 5: Get analysis context (technical data)
            context = self.db.get_analysis_context(code)

            if context is None:
                logger.warning(f"[{code}] Unable to get historical quote data, will analyze based on news and realtime quotes only")
                context = {
                    'code': code,
                    'stock_name': stock_name,
                    'date': date.today().isoformat(),
                    'data_missing': True,
                    'today': {},
                    'yesterday': {}
                }

            # Step 6: Enhance context data (add realtime quotes, chips, trend analysis results, stock name)
            enhanced_context = self._enhance_context(
                context,
                realtime_quote,
                chip_data,
                trend_result,
                stock_name  # Pass stock name
            )

            # Step 7: Call AI analysis (pass enhanced context and news)
            result = self.analyzer.analyze(enhanced_context, news_context=news_context)

            # Step 7.5: Fill analysis-time price info into result
            if result:
                realtime_data = enhanced_context.get('realtime', {})
                result.current_price = realtime_data.get('price')
                result.change_pct = realtime_data.get('change_pct')

            # Step 8: Save analysis history record
            if result:
                try:
                    context_snapshot = self._build_context_snapshot(
                        enhanced_context=enhanced_context,
                        news_content=news_context,
                        realtime_quote=realtime_quote,
                        chip_data=chip_data
                    )
                    self.db.save_analysis_history(
                        result=result,
                        query_id=query_id,
                        report_type=report_type.value,
                        news_content=news_context,
                        context_snapshot=context_snapshot,
                        save_snapshot=self.save_context_snapshot
                    )
                except Exception as e:
                    logger.warning(f"[{code}] Failed to save analysis history: {e}")

            return result

        except Exception as e:
            logger.error(f"[{code}] Analysis failed: {e}")
            logger.exception(f"[{code}] Detailed error info:")
            return None

    def _enhance_context(
        self,
        context: Dict[str, Any],
        realtime_quote,
        chip_data: Optional[ChipDistribution],
        trend_result: Optional[TrendAnalysisResult],
        stock_name: str = ""
    ) -> Dict[str, Any]:
        """
        Enhance analysis context

        Add realtime quotes, chip distribution, trend analysis results, and stock name to context

        Args:
            context: Original context
            realtime_quote: Realtime quote data (UnifiedRealtimeQuote or None)
            chip_data: Chip distribution data
            trend_result: Trend analysis result
            stock_name: Stock name

        Returns:
            Enhanced context
        """
        enhanced = context.copy()

        # Add stock name
        if stock_name:
            enhanced['stock_name'] = stock_name
        elif realtime_quote and getattr(realtime_quote, 'name', None):
            enhanced['stock_name'] = realtime_quote.name

        # Add realtime quotes (compatible with field differences across data sources)
        if realtime_quote:
            # Use getattr for safe field access, missing fields return None or default
            volume_ratio = getattr(realtime_quote, 'volume_ratio', None)
            enhanced['realtime'] = {
                'name': getattr(realtime_quote, 'name', ''),
                'price': getattr(realtime_quote, 'price', None),
                'change_pct': getattr(realtime_quote, 'change_pct', None),
                'volume_ratio': volume_ratio,
                'volume_ratio_desc': self._describe_volume_ratio(volume_ratio) if volume_ratio else 'No data',
                'turnover_rate': getattr(realtime_quote, 'turnover_rate', None),
                'pe_ratio': getattr(realtime_quote, 'pe_ratio', None),
                'pb_ratio': getattr(realtime_quote, 'pb_ratio', None),
                'total_mv': getattr(realtime_quote, 'total_mv', None),
                'circ_mv': getattr(realtime_quote, 'circ_mv', None),
                'change_60d': getattr(realtime_quote, 'change_60d', None),
                'source': getattr(realtime_quote, 'source', None),
            }
            # Remove None values to reduce context size
            enhanced['realtime'] = {k: v for k, v in enhanced['realtime'].items() if v is not None}

        # Add chip distribution
        if chip_data:
            current_price = getattr(realtime_quote, 'price', 0) if realtime_quote else 0
            enhanced['chip'] = {
                'profit_ratio': chip_data.profit_ratio,
                'avg_cost': chip_data.avg_cost,
                'concentration_90': chip_data.concentration_90,
                'concentration_70': chip_data.concentration_70,
                'chip_status': chip_data.get_chip_status(current_price or 0),
            }

        # Add trend analysis results
        if trend_result:
            enhanced['trend_analysis'] = {
                'trend_status': trend_result.trend_status.value,
                'ma_alignment': trend_result.ma_alignment,
                'trend_strength': trend_result.trend_strength,
                'bias_ma5': trend_result.bias_ma5,
                'bias_ma10': trend_result.bias_ma10,
                'volume_status': trend_result.volume_status.value,
                'volume_trend': trend_result.volume_trend,
                'buy_signal': trend_result.buy_signal.value,
                'signal_score': trend_result.signal_score,
                'signal_reasons': trend_result.signal_reasons,
                'risk_factors': trend_result.risk_factors,
            }

        # Issue #234: Override today with realtime OHLC + trend MA for intraday analysis
        # Guard: trend_result.ma5 > 0 ensures MA calculation succeeded (data sufficient)
        if realtime_quote and trend_result and trend_result.ma5 > 0:
            price = getattr(realtime_quote, 'price', None)
            if price is not None and price > 0:
                yesterday_close = None
                if enhanced.get('yesterday') and isinstance(enhanced['yesterday'], dict):
                    yesterday_close = enhanced['yesterday'].get('close')
                orig_today = enhanced.get('today') or {}
                open_p = getattr(realtime_quote, 'open_price', None) or getattr(
                    realtime_quote, 'pre_close', None
                ) or yesterday_close or orig_today.get('open') or price
                high_p = getattr(realtime_quote, 'high', None) or price
                low_p = getattr(realtime_quote, 'low', None) or price
                vol = getattr(realtime_quote, 'volume', None)
                amt = getattr(realtime_quote, 'amount', None)
                pct = getattr(realtime_quote, 'change_pct', None)
                realtime_today = {
                    'close': price,
                    'open': open_p,
                    'high': high_p,
                    'low': low_p,
                    'ma5': trend_result.ma5,
                    'ma10': trend_result.ma10,
                    'ma20': trend_result.ma20,
                }
                if vol is not None:
                    realtime_today['volume'] = vol
                if amt is not None:
                    realtime_today['amount'] = amt
                if pct is not None:
                    realtime_today['pct_chg'] = pct
                for k, v in orig_today.items():
                    if k not in realtime_today and v is not None:
                        realtime_today[k] = v
                enhanced['today'] = realtime_today
                enhanced['ma_status'] = self._compute_ma_status(
                    price, trend_result.ma5, trend_result.ma10, trend_result.ma20
                )
                enhanced['date'] = date.today().isoformat()
                if yesterday_close is not None:
                    try:
                        yc = float(yesterday_close)
                        if yc > 0:
                            enhanced['price_change_ratio'] = round(
                                (price - yc) / yc * 100, 2
                            )
                    except (TypeError, ValueError):
                        pass
                if vol is not None and enhanced.get('yesterday'):
                    yest_vol = enhanced['yesterday'].get('volume') if isinstance(
                        enhanced['yesterday'], dict
                    ) else None
                    if yest_vol is not None:
                        try:
                            yv = float(yest_vol)
                            if yv > 0:
                                enhanced['volume_change_ratio'] = round(
                                    float(vol) / yv, 2
                                )
                        except (TypeError, ValueError):
                            pass

        # ETF/index flag for analyzer prompt (Fixes #274)
        enhanced['is_index_etf'] = SearchService.is_index_or_etf(
            context.get('code', ''), enhanced.get('stock_name', stock_name)
        )

        return enhanced

    def _analyze_with_agent(
        self,
        code: str,
        report_type: ReportType,
        query_id: str,
        stock_name: str,
        realtime_quote: Any,
        chip_data: Optional[ChipDistribution]
    ) -> Optional[AnalysisResult]:
        """
        Analyze a single stock using Agent mode.
        """
        try:
            from src.agent.factory import build_agent_executor

            # Build executor from shared factory (ToolRegistry and SkillManager prototype are cached)
            executor = build_agent_executor(self.config, getattr(self.config, 'agent_skills', None) or None)

            # Build initial context to avoid redundant tool calls
            initial_context = {
                "stock_code": code,
                "stock_name": stock_name,
                "report_type": report_type.value,
            }

            if realtime_quote:
                initial_context["realtime_quote"] = self._safe_to_dict(realtime_quote)
            if chip_data:
                initial_context["chip_distribution"] = self._safe_to_dict(chip_data)

            # Run Agent
            message = f"Please analyze stock {code} ({stock_name}) and generate a decision dashboard report."
            agent_result = executor.run(message, context=initial_context)

            # Convert to AnalysisResult
            result = self._agent_result_to_analysis_result(agent_result, code, stock_name, report_type, query_id)

            # Save news intelligence to database (Agent tool results are only for LLM context, not persisted, Fixes #396)
            # Use search_stock_news (consistent with Agent tool call logic), only 1 API call, no extra delay
            if self.search_service.is_available:
                try:
                    news_response = self.search_service.search_stock_news(
                        stock_code=code,
                        stock_name=stock_name,
                        max_results=5
                    )
                    if news_response.success and news_response.results:
                        query_context = self._build_query_context(query_id=query_id)
                        self.db.save_news_intel(
                            code=code,
                            name=stock_name,
                            dimension="latest_news",
                            query=news_response.query,
                            response=news_response,
                            query_context=query_context
                        )
                        logger.info(f"[{code}] Agent mode: news intelligence saved, {len(news_response.results)} items")
                except Exception as e:
                    logger.warning(f"[{code}] Agent mode failed to save news intelligence: {e}")

            # Save analysis history record
            if result:
                try:
                    self.db.save_analysis_history(
                        result=result,
                        query_id=query_id,
                        report_type=report_type.value,
                        news_content=None,
                        context_snapshot=initial_context,
                        save_snapshot=self.save_context_snapshot
                    )
                except Exception as e:
                    logger.warning(f"[{code}] Failed to save Agent analysis history: {e}")

            return result

        except Exception as e:
            logger.error(f"[{code}] Agent analysis failed: {e}")
            logger.exception(f"[{code}] Agent detailed error info:")
            return None

    def _agent_result_to_analysis_result(
        self, agent_result, code: str, stock_name: str, report_type: ReportType, query_id: str
    ) -> AnalysisResult:
        """
        Convert AgentResult to AnalysisResult.
        """
        result = AnalysisResult(
            code=code,
            name=stock_name,
            sentiment_score=50,
            trend_prediction="Unknown",
            operation_advice="Wait and see",
            success=agent_result.success,
            error_message=agent_result.error if not agent_result.success else None,
            data_sources=f"agent:{agent_result.provider}"
        )

        if agent_result.success and agent_result.dashboard:
            dash = agent_result.dashboard
            result.sentiment_score = self._safe_int(dash.get("sentiment_score"), 50)
            result.trend_prediction = dash.get("trend_prediction", "Unknown")
            result.operation_advice = dash.get("operation_advice", "Wait and see")
            result.decision_type = dash.get("decision_type", "hold")
            result.analysis_summary = dash.get("analysis_summary", "")
            # The AI returns a top-level dict that contains a nested 'dashboard' sub-key
            # with core_conclusion / battle_plan / intelligence.  AnalysisResult's helper
            # methods (get_sniper_points, get_core_conclusion, etc.) expect that inner
            # structure, so we unwrap it here.
            result.dashboard = dash.get("dashboard") or dash
        else:
            result.sentiment_score = 50
            result.operation_advice = "Wait and see"
            if not result.error_message:
                result.error_message = "Agent failed to generate a valid decision dashboard"

        return result

    @staticmethod
    def _safe_int(value: Any, default: int = 50) -> int:
        """Safely convert a value to integer."""
        if value is None:
            return default
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str):
            import re
            match = re.search(r'-?\d+', value)
            if match:
                return int(match.group())
        return default

    def _describe_volume_ratio(self, volume_ratio: float) -> str:
        """
        Volume ratio description

        Volume ratio = current volume / average volume of past 5 days
        """
        if volume_ratio < 0.5:
            return "Extremely shrunk"
        elif volume_ratio < 0.8:
            return "Notably shrunk"
        elif volume_ratio < 1.2:
            return "Normal"
        elif volume_ratio < 2.0:
            return "Moderate increase"
        elif volume_ratio < 3.0:
            return "Notable increase"
        else:
            return "Massive volume"

    @staticmethod
    def _compute_ma_status(close: float, ma5: float, ma10: float, ma20: float) -> str:
        """
        Compute MA alignment status from price and MA values.
        Logic mirrors storage._analyze_ma_status (Issue #234).
        """
        close = close or 0
        ma5 = ma5 or 0
        ma10 = ma10 or 0
        ma20 = ma20 or 0
        if close > ma5 > ma10 > ma20 > 0:
            return "Bullish alignment"
        elif close < ma5 < ma10 < ma20 and ma20 > 0:
            return "Bearish alignment"
        elif close > ma5 and ma5 > ma10:
            return "Short-term bullish"
        elif close < ma5 and ma5 < ma10:
            return "Short-term bearish"
        else:
            return "Consolidation"

    def _augment_historical_with_realtime(
        self, df: pd.DataFrame, realtime_quote: Any, code: str
    ) -> pd.DataFrame:
        """
        Augment historical OHLCV with today's realtime quote for intraday MA calculation.
        Issue #234: Use realtime price instead of yesterday's close for technical indicators.
        """
        if df is None or df.empty or 'close' not in df.columns:
            return df
        if realtime_quote is None:
            return df
        price = getattr(realtime_quote, 'price', None)
        if price is None or not (isinstance(price, (int, float)) and price > 0):
            return df

        # Optional: skip augmentation on non-trading days (fail-open)
        enable_realtime_tech = getattr(
            self.config, 'enable_realtime_technical_indicators', True
        )
        if not enable_realtime_tech:
            return df
        market = get_market_for_stock(code)
        if market and not is_market_open(market, date.today()):
            return df

        last_val = df['date'].max()
        last_date = (
            last_val.date() if hasattr(last_val, 'date') else
            (last_val if isinstance(last_val, date) else pd.Timestamp(last_val).date())
        )
        yesterday_close = float(df.iloc[-1]['close']) if len(df) > 0 else price
        open_p = getattr(realtime_quote, 'open_price', None) or getattr(
            realtime_quote, 'pre_close', None
        ) or yesterday_close
        high_p = getattr(realtime_quote, 'high', None) or price
        low_p = getattr(realtime_quote, 'low', None) or price
        vol = getattr(realtime_quote, 'volume', None) or 0
        amt = getattr(realtime_quote, 'amount', None)
        pct = getattr(realtime_quote, 'change_pct', None)

        if last_date >= date.today():
            # Update last row with realtime close (copy to avoid mutating caller's df)
            df = df.copy()
            idx = df.index[-1]
            df.loc[idx, 'close'] = price
            if open_p is not None:
                df.loc[idx, 'open'] = open_p
            if high_p is not None:
                df.loc[idx, 'high'] = high_p
            if low_p is not None:
                df.loc[idx, 'low'] = low_p
            if vol:
                df.loc[idx, 'volume'] = vol
            if amt is not None:
                df.loc[idx, 'amount'] = amt
            if pct is not None:
                df.loc[idx, 'pct_chg'] = pct
        else:
            # Append virtual today row
            new_row = {
                'code': code,
                'date': date.today(),
                'open': open_p,
                'high': high_p,
                'low': low_p,
                'close': price,
                'volume': vol,
                'amount': amt if amt is not None else 0,
                'pct_chg': pct if pct is not None else 0,
            }
            new_df = pd.DataFrame([new_row])
            df = pd.concat([df, new_df], ignore_index=True)
        return df

    def _build_context_snapshot(
        self,
        enhanced_context: Dict[str, Any],
        news_content: Optional[str],
        realtime_quote: Any,
        chip_data: Optional[ChipDistribution]
    ) -> Dict[str, Any]:
        """
        Build analysis context snapshot
        """
        return {
            "enhanced_context": enhanced_context,
            "news_content": news_content,
            "realtime_quote_raw": self._safe_to_dict(realtime_quote),
            "chip_distribution_raw": self._safe_to_dict(chip_data),
        }

    @staticmethod
    def _safe_to_dict(value: Any) -> Optional[Dict[str, Any]]:
        """
        Safely convert to dictionary
        """
        if value is None:
            return None
        if hasattr(value, "to_dict"):
            try:
                return value.to_dict()
            except Exception:
                return None
        if hasattr(value, "__dict__"):
            try:
                return dict(value.__dict__)
            except Exception:
                return None
        return None

    def _resolve_query_source(self, query_source: Optional[str]) -> str:
        """
        Resolve request source.

        Priority (high to low):
        1. Explicitly passed query_source: used when caller specifies explicitly, for overriding inference or future non-bot source_message scenarios
        2. source_message exists -> infer "bot": current convention is bot conversation context
        3. query_id exists -> infer "web": web-triggered requests carry query_id
        4. Default "system": scheduled tasks or CLI without the above context

        Args:
            query_source: Caller-specified source, e.g. "bot" / "web" / "cli" / "system"

        Returns:
            Normalized source identifier string, e.g. "bot" / "web" / "cli" / "system"
        """
        if query_source:
            return query_source
        if self.source_message:
            return "bot"
        if self.query_id:
            return "web"
        return "system"

    def _build_query_context(self, query_id: Optional[str] = None) -> Dict[str, str]:
        """
        Build user query correlation info
        """
        effective_query_id = query_id or self.query_id or ""

        context: Dict[str, str] = {
            "query_id": effective_query_id,
            "query_source": self.query_source or "",
        }

        if self.source_message:
            context.update({
                "requester_platform": self.source_message.platform or "",
                "requester_user_id": self.source_message.user_id or "",
                "requester_user_name": self.source_message.user_name or "",
                "requester_chat_id": self.source_message.chat_id or "",
                "requester_message_id": self.source_message.message_id or "",
                "requester_query": self.source_message.content or "",
            })

        return context

    def process_single_stock(
        self,
        code: str,
        skip_analysis: bool = False,
        single_stock_notify: bool = False,
        report_type: ReportType = ReportType.SIMPLE,
        analysis_query_id: Optional[str] = None,
    ) -> Optional[AnalysisResult]:
        """
        Process complete workflow for a single stock

        Includes:
        1. Fetch data
        2. Save data
        3. AI analysis
        4. Individual stock push (optional, #55)

        This method is called by thread pool, exceptions must be handled properly

        Args:
            analysis_query_id: Query chain correlation ID
            code: Stock code
            skip_analysis: Whether to skip AI analysis
            single_stock_notify: Whether to enable individual stock push mode (push immediately after each analysis)
            report_type: Report type enum (read from config, Issue #119)

        Returns:
            AnalysisResult or None
        """
        logger.info(f"========== Starting processing {code} ==========")

        try:
            # Step 1: Fetch and save data
            success, error = self.fetch_and_save_stock_data(code)

            if not success:
                logger.warning(f"[{code}] Data fetch failed: {error}")
                # Even if fetch fails, try to analyze with existing data

            # Step 2: AI analysis
            if skip_analysis:
                logger.info(f"[{code}] Skipping AI analysis (dry-run mode)")
                return None

            effective_query_id = analysis_query_id or self.query_id or uuid.uuid4().hex
            result = self.analyze_stock(code, report_type, query_id=effective_query_id)

            if result:
                logger.info(
                    f"[{code}] Analysis complete: {result.operation_advice}, "
                    f"score {result.sentiment_score}"
                )

                # Individual stock push mode (#55): push immediately after each stock analysis
                if single_stock_notify and self.notifier.is_available():
                    try:
                        # Choose generation method based on report type
                        if report_type == ReportType.FULL:
                            # Full report: use decision dashboard format
                            report_content = self.notifier.generate_dashboard_report([result])
                            logger.info(f"[{code}] Using full report format")
                        else:
                            # Simple report: use single stock report format (default)
                            report_content = self.notifier.generate_single_stock_report(result)
                            logger.info(f"[{code}] Using simple report format")

                        if self.notifier.send(report_content, email_stock_codes=[code]):
                            logger.info(f"[{code}] Individual stock push succeeded")
                        else:
                            logger.warning(f"[{code}] Individual stock push failed")
                    except Exception as e:
                        logger.error(f"[{code}] Individual stock push error: {e}")

            return result

        except Exception as e:
            # Catch all exceptions to ensure single stock failure doesn't affect overall process
            logger.exception(f"[{code}] Unknown exception during processing: {e}")
            return None

    def run(
        self,
        stock_codes: Optional[List[str]] = None,
        dry_run: bool = False,
        send_notification: bool = True,
        merge_notification: bool = False
    ) -> List[AnalysisResult]:
        """
        Run the complete analysis workflow

        Workflow:
        1. Get the list of stocks to analyze
        2. Use thread pool for concurrent processing
        3. Collect analysis results
        4. Send notifications

        Args:
            stock_codes: Stock code list (optional, uses watchlist from config by default)
            dry_run: Whether to only fetch data without analysis
            send_notification: Whether to send push notifications
            merge_notification: Whether to merge push (skip this push, main layer merges individual stocks + market review for unified send, Issue #190)

        Returns:
            List of analysis results
        """
        start_time = time.time()

        # Use stock list from config
        if stock_codes is None:
            self.config.refresh_stock_list()
            stock_codes = self.config.stock_list

        if not stock_codes:
            logger.error("Watchlist not configured, please set STOCK_LIST in .env file")
            return []

        logger.info(f"===== Starting analysis of {len(stock_codes)} stocks =====")
        logger.info(f"Stock list: {', '.join(stock_codes)}")
        logger.info(f"Concurrency: {self.max_workers}, Mode: {'data fetch only' if dry_run else 'full analysis'}")

        # === Batch prefetch realtime quotes (optimization: avoid each stock triggering full market pull) ===
        # Only prefetch when stock count >= 5; individual queries are more efficient for fewer stocks
        if len(stock_codes) >= 5:
            prefetch_count = self.fetcher_manager.prefetch_realtime_quotes(stock_codes)
            if prefetch_count > 0:
                logger.info(f"Batch prefetch architecture enabled: fetched full market data once, {len(stock_codes)} stocks sharing cache")

        # Individual stock push mode (#55): read from config
        single_stock_notify = getattr(self.config, 'single_stock_notify', False)
        # Issue #119: Read report type from config
        report_type_str = getattr(self.config, 'report_type', 'simple').lower()
        report_type = ReportType.FULL if report_type_str == 'full' else ReportType.SIMPLE
        # Issue #128: Read analysis delay from config
        analysis_delay = getattr(self.config, 'analysis_delay', 0)

        if single_stock_notify:
            logger.info(f"Individual stock push mode enabled: push immediately after each stock analysis (report type: {report_type_str})")

        results: List[AnalysisResult] = []

        # Use thread pool for concurrent processing
        # Note: max_workers is set low (default 3) to avoid triggering anti-scraping
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit tasks
            future_to_code = {
                executor.submit(
                    self.process_single_stock,
                    code,
                    skip_analysis=dry_run,
                    single_stock_notify=single_stock_notify and send_notification,
                    report_type=report_type,  # Issue #119: Pass report type
                    analysis_query_id=uuid.uuid4().hex,
                ): code
                for code in stock_codes
            }

            # Collect results
            for idx, future in enumerate(as_completed(future_to_code)):
                code = future_to_code[future]
                try:
                    result = future.result()
                    if result:
                        results.append(result)

                    # Issue #128: Analysis delay - add delay between individual stock and market analysis
                    if idx < len(stock_codes) - 1 and analysis_delay > 0:
                        logger.debug(f"Waiting {analysis_delay} seconds before next stock...")
                        time.sleep(analysis_delay)

                except Exception as e:
                    logger.error(f"[{code}] Task execution failed: {e}")

        # Statistics
        elapsed_time = time.time() - start_time

        # In dry-run mode, data fetch success counts as success
        if dry_run:
            # Check which stocks have today's data
            success_count = sum(1 for code in stock_codes if self.db.has_today_data(code))
            fail_count = len(stock_codes) - success_count
        else:
            success_count = len(results)
            fail_count = len(stock_codes) - success_count

        logger.info("===== Analysis complete =====")
        logger.info(f"Success: {success_count}, Failed: {fail_count}, Elapsed: {elapsed_time:.2f} seconds")

        # Send notifications (skip summary push in individual stock mode to avoid duplication)
        if results and send_notification and not dry_run:
            if single_stock_notify:
                # Individual stock push mode: only save summary report, skip duplicate push
                logger.info("Individual stock push mode: skipping summary push, saving report locally only")
                self._send_notifications(results, skip_push=True)
            elif merge_notification:
                # Merge mode (Issue #190): save only, no push, main layer merges individual stocks + market review for unified send
                logger.info("Merge push mode: skipping this push, will send unified after individual stocks + market review")
                self._send_notifications(results, skip_push=True)
            else:
                self._send_notifications(results)

        return results

    def _send_notifications(self, results: List[AnalysisResult], skip_push: bool = False) -> None:
        """
        Send analysis result notifications

        Generate decision dashboard format report

        Args:
            results: List of analysis results
            skip_push: Whether to skip push (save locally only, for individual stock push mode)
        """
        try:
            logger.info("Generating decision dashboard daily report...")

            # Generate decision dashboard format detailed daily report
            report = self.notifier.generate_dashboard_report(results)

            # Save locally
            filepath = self.notifier.save_report_to_file(report)
            logger.info(f"Decision dashboard daily report saved: {filepath}")

            # Skip push (individual stock push mode)
            if skip_push:
                return

            # Push notifications
            if self.notifier.is_available():
                channels = self.notifier.get_available_channels()
                context_success = self.notifier.send_to_context(report)

                # WeCom: send simplified version only (platform limitation)
                wechat_success = False
                if NotificationChannel.WECHAT in channels:
                    dashboard_content = self.notifier.generate_wechat_dashboard(results)
                    logger.info(f"WeCom dashboard length: {len(dashboard_content)} characters")
                    logger.debug(f"WeCom push content:\n{dashboard_content}")
                    wechat_success = self.notifier.send_to_wechat(dashboard_content)

                # Other channels: send full report (avoid custom Webhook being polluted by WeCom truncation logic)
                non_wechat_success = False
                stock_email_groups = getattr(self.config, 'stock_email_groups', []) or []
                for channel in channels:
                    if channel == NotificationChannel.WECHAT:
                        continue
                    if channel == NotificationChannel.FEISHU:
                        non_wechat_success = self.notifier.send_to_feishu(report) or non_wechat_success
                    elif channel == NotificationChannel.TELEGRAM:
                        non_wechat_success = self.notifier.send_to_telegram(report) or non_wechat_success
                    elif channel == NotificationChannel.EMAIL:
                        if stock_email_groups:
                            code_to_emails: Dict[str, Optional[List[str]]] = {}
                            for r in results:
                                if r.code not in code_to_emails:
                                    emails = []
                                    for stocks, emails_list in stock_email_groups:
                                        if r.code in stocks:
                                            emails.extend(emails_list)
                                    code_to_emails[r.code] = list(dict.fromkeys(emails)) if emails else None
                            emails_to_results: Dict[Optional[Tuple], List] = defaultdict(list)
                            for r in results:
                                recs = code_to_emails.get(r.code)
                                key = tuple(recs) if recs else None
                                emails_to_results[key].append(r)
                            for key, group_results in emails_to_results.items():
                                grp_report = self.notifier.generate_dashboard_report(group_results)
                                if key is None:
                                    non_wechat_success = self.notifier.send_to_email(grp_report) or non_wechat_success
                                else:
                                    non_wechat_success = (
                                        self.notifier.send_to_email(grp_report, receivers=list(key))
                                        or non_wechat_success
                                    )
                        else:
                            non_wechat_success = self.notifier.send_to_email(report) or non_wechat_success
                    elif channel == NotificationChannel.CUSTOM:
                        non_wechat_success = self.notifier.send_to_custom(report) or non_wechat_success
                    elif channel == NotificationChannel.PUSHPLUS:
                        non_wechat_success = self.notifier.send_to_pushplus(report) or non_wechat_success
                    elif channel == NotificationChannel.SERVERCHAN3:
                        non_wechat_success = self.notifier.send_to_serverchan3(report) or non_wechat_success
                    elif channel == NotificationChannel.DISCORD:
                        non_wechat_success = self.notifier.send_to_discord(report) or non_wechat_success
                    elif channel == NotificationChannel.PUSHOVER:
                        non_wechat_success = self.notifier.send_to_pushover(report) or non_wechat_success
                    elif channel == NotificationChannel.ASTRBOT:
                        non_wechat_success = self.notifier.send_to_astrbot(report) or non_wechat_success
                    else:
                        logger.warning(f"Unknown notification channel: {channel}")

                success = wechat_success or non_wechat_success or context_success
                if success:
                    logger.info("Decision dashboard push succeeded")
                else:
                    logger.warning("Decision dashboard push failed")
            else:
                logger.info("Notification channels not configured, skipping push")

        except Exception as e:
            logger.error(f"Failed to send notifications: {e}")
