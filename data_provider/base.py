# -*- coding: utf-8 -*-
"""
===================================
Data Source Base Class & Manager
===================================

Design Pattern: Strategy Pattern
- BaseFetcher: Abstract base class, defines unified interface
- DataFetcherManager: Strategy manager, implements automatic switching

Anti-ban Strategies:
1. Each Fetcher has built-in flow control logic
2. Automatic failover to next data source on failure
3. Exponential backoff retry mechanism
"""

import logging
import random
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, List, Tuple, Dict, Any

import pandas as pd
import numpy as np
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# Configure logging
logger = logging.getLogger(__name__)


# === Standard Column Name Definitions ===
STANDARD_COLUMNS = ['date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'pct_chg']


def normalize_stock_code(stock_code: str) -> str:
    """
    Normalize stock code by stripping exchange prefixes/suffixes.

    Accepted formats and their normalized results:
    - '600519'      -> '600519'   (already clean)
    - 'SH600519'    -> '600519'   (strip SH prefix)
    - 'SZ000001'    -> '000001'   (strip SZ prefix)
    - 'sh600519'    -> '600519'   (case-insensitive)
    - '600519.SH'   -> '600519'   (strip .SH suffix)
    - '000001.SZ'   -> '000001'   (strip .SZ suffix)
    - 'HK00700'     -> 'HK00700'  (keep HK prefix for HK stocks)
    - 'AAPL'        -> 'AAPL'     (keep US stock ticker as-is)

    This function is applied at the DataProviderManager layer so that
    all individual fetchers receive a clean 6-digit code (for A-shares/ETFs).
    """
    code = stock_code.strip()
    upper = code.upper()

    # Strip SH/SZ prefix (e.g. SH600519 -> 600519)
    if upper.startswith(('SH', 'SZ')) and not upper.startswith('SH.') and not upper.startswith('SZ.'):
        candidate = code[2:]
        # Only strip if the remainder looks like a valid numeric code
        if candidate.isdigit() and len(candidate) in (5, 6):
            return candidate

    # Strip .SH/.SZ suffix (e.g. 600519.SH -> 600519)
    if '.' in code:
        base, suffix = code.rsplit('.', 1)
        if suffix.upper() in ('SH', 'SZ', 'SS') and base.isdigit():
            return base

    return code


def canonical_stock_code(code: str) -> str:
    """
    Return the canonical (uppercase) form of a stock code.

    This is a display/storage layer concern, distinct from normalize_stock_code
    which strips exchange prefixes. Apply at system input boundaries to ensure
    consistent case across BOT, WEB UI, API, and CLI paths (Issue #355).

    Examples:
        'aapl'    -> 'AAPL'
        'AAPL'    -> 'AAPL'
        '600519'  -> '600519'  (digits are unchanged)
        'hk00700' -> 'HK00700'
    """
    return (code or "").strip().upper()


class DataFetchError(Exception):
    """Base exception class for data fetch errors"""
    pass


class RateLimitError(DataFetchError):
    """API rate limit exception"""
    pass


class DataSourceUnavailableError(DataFetchError):
    """Data source unavailable exception"""
    pass


class BaseFetcher(ABC):
    """
    Data source abstract base class

    Responsibilities:
    1. Define unified data fetch interface
    2. Provide data normalization methods
    3. Implement common technical indicator calculations

    Subclass implementation:
    - _fetch_raw_data(): Fetch raw data from specific data source
    - _normalize_data(): Convert raw data to standard format
    """

    name: str = "BaseFetcher"
    priority: int = 99  # Lower number = higher priority

    @abstractmethod
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from data source (subclass must implement)

        Args:
            stock_code: Stock code, e.g. '600519', '000001'
            start_date: Start date, format 'YYYY-MM-DD'
            end_date: End date, format 'YYYY-MM-DD'

        Returns:
            Raw data DataFrame (column names vary by data source)
        """
        pass

    @abstractmethod
    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize data column names (subclass must implement)

        Unify different data source column names to:
        ['date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'pct_chg']
        """
        pass

    def get_main_indices(self, region: str = "cn") -> Optional[List[Dict[str, Any]]]:
        """
        Get major index realtime quotes

        Args:
            region: Market region, cn=A-shares us=US stocks

        Returns:
            List[Dict]: Index list, each element is a dict containing:
                - code: Index code
                - name: Index name
                - current: Current level
                - change: Change points
                - change_pct: Change percentage (%)
                - volume: Volume
                - amount: Amount
        """
        return None

    def get_market_stats(self) -> Optional[Dict[str, Any]]:
        """
        Get market rise/fall statistics

        Returns:
            Dict containing:
                - up_count: Number of rising stocks
                - down_count: Number of falling stocks
                - flat_count: Number of flat stocks
                - limit_up_count: Number of limit-up stocks
                - limit_down_count: Number of limit-down stocks
                - total_amount: Total market turnover
        """
        return None

    def get_sector_rankings(self, n: int = 5) -> Optional[Tuple[List[Dict], List[Dict]]]:
        """
        Get sector rise/fall rankings

        Args:
            n: Return top n

        Returns:
            Tuple: (leading sectors list, lagging sectors list)
        """
        return None

    def get_daily_data(
        self,
        stock_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        days: int = 30
    ) -> pd.DataFrame:
        """
        Get daily data (unified entry point)

        Flow:
        1. Calculate date range
        2. Call subclass to fetch raw data
        3. Normalize column names
        4. Calculate technical indicators

        Args:
            stock_code: Stock code
            start_date: Start date (optional)
            end_date: End date (optional, defaults to today)
            days: Number of days to fetch (used when start_date is not specified)

        Returns:
            Normalized DataFrame with technical indicators
        """
        # Calculate date range
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')

        if start_date is None:
            # Default to last 30 trading days (estimated by calendar days, fetch extra)
            from datetime import timedelta
            start_dt = datetime.strptime(end_date, '%Y-%m-%d') - timedelta(days=days * 2)
            start_date = start_dt.strftime('%Y-%m-%d')

        logger.info(f"[{self.name}] Fetching {stock_code} data: {start_date} ~ {end_date}")

        try:
            # Step 1: Fetch raw data
            raw_df = self._fetch_raw_data(stock_code, start_date, end_date)

            if raw_df is None or raw_df.empty:
                raise DataFetchError(f"[{self.name}] No data retrieved for {stock_code}")

            # Step 2: Normalize column names
            df = self._normalize_data(raw_df, stock_code)

            # Step 3: Data cleaning
            df = self._clean_data(df)

            # Step 4: Calculate technical indicators
            df = self._calculate_indicators(df)

            logger.info(f"[{self.name}] {stock_code} fetch successful, {len(df)} records total")
            return df

        except Exception as e:
            logger.error(f"[{self.name}] Failed to fetch {stock_code}: {str(e)}")
            raise DataFetchError(f"[{self.name}] {stock_code}: {str(e)}") from e

    def _clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Data cleaning

        Processing:
        1. Ensure date column format is correct
        2. Numeric type conversion
        3. Remove rows with null values
        4. Sort by date
        """
        df = df.copy()

        # Ensure date column is datetime type
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'])

        # Numeric column type conversion
        numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'pct_chg']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # Remove rows with null key columns
        df = df.dropna(subset=['close', 'volume'])

        # Sort by date ascending
        df = df.sort_values('date', ascending=True).reset_index(drop=True)

        return df

    def _calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate technical indicators

        Calculated indicators:
        - MA5, MA10, MA20: Moving averages
        - Volume_Ratio: Volume ratio (today's volume / 5-day average volume)
        """
        df = df.copy()

        # Moving averages
        df['ma5'] = df['close'].rolling(window=5, min_periods=1).mean()
        df['ma10'] = df['close'].rolling(window=10, min_periods=1).mean()
        df['ma20'] = df['close'].rolling(window=20, min_periods=1).mean()

        # Volume ratio: today's volume / 5-day average volume
        avg_volume_5 = df['volume'].rolling(window=5, min_periods=1).mean()
        df['volume_ratio'] = df['volume'] / avg_volume_5.shift(1)
        df['volume_ratio'] = df['volume_ratio'].fillna(1.0)

        # Round to 2 decimal places
        for col in ['ma5', 'ma10', 'ma20', 'volume_ratio']:
            if col in df.columns:
                df[col] = df[col].round(2)

        return df

    @staticmethod
    def random_sleep(min_seconds: float = 1.0, max_seconds: float = 3.0) -> None:
        """
        Smart random sleep (Jitter)

        Anti-ban strategy: simulate human-like random delays
        Add irregular wait times between requests
        """
        sleep_time = random.uniform(min_seconds, max_seconds)
        logger.debug(f"Random sleep {sleep_time:.2f} seconds...")
        time.sleep(sleep_time)


class DataFetcherManager:
    """
    Data source strategy manager

    Responsibilities:
    1. Manage multiple data sources (sorted by priority)
    2. Automatic failover
    3. Provide unified data fetch interface

    Switching strategy:
    - Prefer high-priority data sources
    - Automatically switch to next on failure
    - Raise exception when all data sources fail
    """

    def __init__(self, fetchers: Optional[List[BaseFetcher]] = None):
        """
        Initialize manager

        Args:
            fetchers: Data source list (optional, auto-created by priority if not provided)
        """
        self._fetchers: List[BaseFetcher] = []

        if fetchers:
            # Sort by priority
            self._fetchers = sorted(fetchers, key=lambda f: f.priority)
        else:
            # Default data sources will be lazy loaded on first use
            self._init_default_fetchers()

    def _init_default_fetchers(self) -> None:
        """
        Initialize default data source list

        Dynamic priority adjustment logic:
        - If TUSHARE_TOKEN is configured: Tushare priority promoted to 0 (highest)
        - Otherwise use default priority:
          0. EfinanceFetcher (Priority 0) - Highest priority
          1. AkshareFetcher (Priority 1)
          2. PytdxFetcher (Priority 2) - Tongdaxin
          2. TushareFetcher (Priority 2)
          3. BaostockFetcher (Priority 3)
          4. YfinanceFetcher (Priority 4)
        """
        from .efinance_fetcher import EfinanceFetcher
        from .akshare_fetcher import AkshareFetcher
        from .tushare_fetcher import TushareFetcher
        from .pytdx_fetcher import PytdxFetcher
        from .baostock_fetcher import BaostockFetcher
        from .yfinance_fetcher import YfinanceFetcher
        from src.config import get_config

        config = get_config()

        # Create all data source instances (priority determined in each Fetcher's __init__)
        efinance = EfinanceFetcher()
        akshare = AkshareFetcher()
        tushare = TushareFetcher()  # Auto-adjusts priority based on Token configuration
        pytdx = PytdxFetcher()      # Tongdaxin data source (configurable via PYTDX_HOST/PYTDX_PORT)
        baostock = BaostockFetcher()
        yfinance = YfinanceFetcher()

        # Initialize data source list
        self._fetchers = [
            efinance,
            akshare,
            tushare,
            pytdx,
            baostock,
            yfinance,
        ]

        # Sort by priority (Tushare gets priority 0 if Token configured and initialization successful)
        self._fetchers.sort(key=lambda f: f.priority)

        # Build priority info
        priority_info = ", ".join([f"{f.name}(P{f.priority})" for f in self._fetchers])
        logger.info(f"Initialized {len(self._fetchers)} data sources (by priority): {priority_info}")

    def add_fetcher(self, fetcher: BaseFetcher) -> None:
        """Add data source and re-sort"""
        self._fetchers.append(fetcher)
        self._fetchers.sort(key=lambda f: f.priority)

    def get_daily_data(
        self,
        stock_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        days: int = 30
    ) -> Tuple[pd.DataFrame, str]:
        """
        Get daily data (automatic data source switching)

        Failover strategy:
        1. US indices/US stocks route directly to YfinanceFetcher
        2. Other codes start from highest priority data source
        3. Catch exceptions and auto-switch to next
        4. Record failure reason for each data source
        5. Raise detailed exception when all data sources fail

        Args:
            stock_code: Stock code
            start_date: Start date
            end_date: End date
            days: Number of days to fetch

        Returns:
            Tuple[DataFrame, str]: (data, successful data source name)

        Raises:
            DataFetchError: Raised when all data sources fail
        """
        from .us_index_mapping import is_us_index_code, is_us_stock_code

        # Normalize code (strip SH/SZ prefix etc.)
        stock_code = normalize_stock_code(stock_code)

        errors = []

        # Fast path: US indices and US stocks route directly to YfinanceFetcher
        if is_us_index_code(stock_code) or is_us_stock_code(stock_code):
            for fetcher in self._fetchers:
                if fetcher.name == "YfinanceFetcher":
                    try:
                        logger.info(f"[{fetcher.name}] US stock/US index {stock_code} direct routing...")
                        df = fetcher.get_daily_data(
                            stock_code=stock_code,
                            start_date=start_date,
                            end_date=end_date,
                            days=days,
                        )
                        if df is not None and not df.empty:
                            logger.info(f"[{fetcher.name}] Successfully fetched {stock_code}")
                            return df, fetcher.name
                    except Exception as e:
                        error_msg = f"[{fetcher.name}] Failed: {str(e)}"
                        logger.warning(error_msg)
                        errors.append(error_msg)
                    break
            # YfinanceFetcher failed or not found
            error_summary = f"US stock/US index {stock_code} fetch failed:\n" + "\n".join(errors)
            logger.error(error_summary)
            raise DataFetchError(error_summary)

        for fetcher in self._fetchers:
            try:
                logger.info(f"Trying [{fetcher.name}] to fetch {stock_code}...")
                df = fetcher.get_daily_data(
                    stock_code=stock_code,
                    start_date=start_date,
                    end_date=end_date,
                    days=days
                )

                if df is not None and not df.empty:
                    logger.info(f"[{fetcher.name}] Successfully fetched {stock_code}")
                    return df, fetcher.name

            except Exception as e:
                error_msg = f"[{fetcher.name}] Failed: {str(e)}"
                logger.warning(error_msg)
                errors.append(error_msg)
                # Continue trying next data source
                continue

        # All data sources failed
        error_summary = f"All data sources failed to fetch {stock_code}:\n" + "\n".join(errors)
        logger.error(error_summary)
        raise DataFetchError(error_summary)

    @property
    def available_fetchers(self) -> List[str]:
        """Return list of available data source names"""
        return [f.name for f in self._fetchers]

    def prefetch_realtime_quotes(self, stock_codes: List[str]) -> int:
        """
        Batch prefetch realtime quote data (call before analysis starts)

        Strategy:
        1. Check if priority list includes bulk-fetch data sources (efinance/akshare_em)
        2. If not, skip prefetch (sina/tencent are single-stock queries, no need to prefetch)
        3. If stock count >= 5 and using bulk data source, prefetch to fill cache

        Benefits:
        - When using sina/tencent: each stock queried individually, no bulk fetch issue
        - When using efinance/East Money: prefetch once, subsequent cache hits

        Args:
            stock_codes: List of stock codes to analyze

        Returns:
            Number of stocks prefetched (0 means prefetch skipped)
        """
        # Normalize all codes
        stock_codes = [normalize_stock_code(c) for c in stock_codes]

        from src.config import get_config

        config = get_config()

        # If realtime quotes are disabled, skip prefetch
        if not config.enable_realtime_quote:
            logger.debug("[Prefetch] Realtime quote feature disabled, skipping prefetch")
            return 0

        # Check if priority list includes bulk-fetch data sources
        # Note: when adding new bulk interfaces (e.g. tushare_realtime), update this list
        # Bulk interface characteristic: one API call fetches 5000+ stocks market-wide
        priority = config.realtime_source_priority.lower()
        bulk_sources = ['efinance', 'akshare_em', 'tushare']  # Bulk interface list

        # If first two in priority are not bulk data sources, skip prefetch
        # Because sina/tencent are single-stock queries, no need to prefetch
        priority_list = [s.strip() for s in priority.split(',')]
        first_bulk_source_index = None
        for i, source in enumerate(priority_list):
            if source in bulk_sources:
                first_bulk_source_index = i
                break

        # If no bulk data source, or bulk source is ranked 3rd or later, skip prefetch
        if first_bulk_source_index is None or first_bulk_source_index >= 2:
            logger.info(f"[Prefetch] Current priority uses lightweight data sources (sina/tencent), no prefetch needed")
            return 0

        # If stock count < 5, skip batch prefetch (individual queries more efficient)
        if len(stock_codes) < 5:
            logger.info(f"[Prefetch] Stock count {len(stock_codes)} < 5, skipping batch prefetch")
            return 0

        logger.info(f"[Prefetch] Starting batch prefetch of realtime quotes, {len(stock_codes)} stocks total...")

        # Try prefetching via efinance or akshare
        # Only need to call get_realtime_quote once, cache mechanism auto-fetches market-wide data
        try:
            # Use first stock to trigger bulk fetch
            first_code = stock_codes[0]
            quote = self.get_realtime_quote(first_code)

            if quote:
                logger.info(f"[Prefetch] Batch prefetch complete, cache filled")
                return len(stock_codes)
            else:
                logger.warning(f"[Prefetch] Batch prefetch failed, will use individual query mode")
                return 0

        except Exception as e:
            logger.error(f"[Prefetch] Batch prefetch exception: {e}")
            return 0

    def get_realtime_quote(self, stock_code: str):
        """
        Get realtime quote data (automatic failover)

        Failover strategy (by configured priority):
        1. US stocks: Use YfinanceFetcher.get_realtime_quote()
        2. EfinanceFetcher.get_realtime_quote()
        3. AkshareFetcher.get_realtime_quote(source="em")  - East Money
        4. AkshareFetcher.get_realtime_quote(source="sina") - Sina
        5. AkshareFetcher.get_realtime_quote(source="tencent") - Tencent
        6. Return None (degraded fallback)

        Args:
            stock_code: Stock code

        Returns:
            UnifiedRealtimeQuote object, returns None if all data sources fail
        """
        # Normalize code (strip SH/SZ prefix etc.)
        stock_code = normalize_stock_code(stock_code)

        from .realtime_types import get_realtime_circuit_breaker
        from .akshare_fetcher import _is_us_code
        from .us_index_mapping import is_us_index_code
        from src.config import get_config

        config = get_config()

        # If realtime quote feature is disabled, return None directly
        if not config.enable_realtime_quote:
            logger.debug(f"[Realtime Quote] Feature disabled, skipping {stock_code}")
            return None

        # US indices handled by YfinanceFetcher (before US stock check)
        if is_us_index_code(stock_code):
            for fetcher in self._fetchers:
                if fetcher.name == "YfinanceFetcher":
                    if hasattr(fetcher, 'get_realtime_quote'):
                        try:
                            quote = fetcher.get_realtime_quote(stock_code)
                            if quote is not None:
                                logger.info(f"[Realtime Quote] US index {stock_code} fetched successfully (source: yfinance)")
                                return quote
                        except Exception as e:
                            logger.warning(f"[Realtime Quote] US index {stock_code} fetch failed: {e}")
                    break
            logger.warning(f"[Realtime Quote] US index {stock_code} no available data source")
            return None

        # US stocks handled separately, using YfinanceFetcher
        if _is_us_code(stock_code):
            for fetcher in self._fetchers:
                if fetcher.name == "YfinanceFetcher":
                    if hasattr(fetcher, 'get_realtime_quote'):
                        try:
                            quote = fetcher.get_realtime_quote(stock_code)
                            if quote is not None:
                                logger.info(f"[Realtime Quote] US stock {stock_code} fetched successfully (source: yfinance)")
                                return quote
                        except Exception as e:
                            logger.warning(f"[Realtime Quote] US stock {stock_code} fetch failed: {e}")
                    break
            logger.warning(f"[Realtime Quote] US stock {stock_code} no available data source")
            return None

        # Get configured data source priority
        source_priority = config.realtime_source_priority.split(',')

        errors = []
        # primary_quote holds the first successful result; we may supplement
        # missing fields (volume_ratio, turnover_rate, etc.) from later sources.
        primary_quote = None

        for source in source_priority:
            source = source.strip().lower()

            try:
                quote = None

                if source == "efinance":
                    # Try EfinanceFetcher
                    for fetcher in self._fetchers:
                        if fetcher.name == "EfinanceFetcher":
                            if hasattr(fetcher, 'get_realtime_quote'):
                                quote = fetcher.get_realtime_quote(stock_code)
                            break

                elif source == "akshare_em":
                    # Try AkshareFetcher East Money data source
                    for fetcher in self._fetchers:
                        if fetcher.name == "AkshareFetcher":
                            if hasattr(fetcher, 'get_realtime_quote'):
                                quote = fetcher.get_realtime_quote(stock_code, source="em")
                            break

                elif source == "akshare_sina":
                    # Try AkshareFetcher Sina data source
                    for fetcher in self._fetchers:
                        if fetcher.name == "AkshareFetcher":
                            if hasattr(fetcher, 'get_realtime_quote'):
                                quote = fetcher.get_realtime_quote(stock_code, source="sina")
                            break

                elif source in ("tencent", "akshare_qq"):
                    # Try AkshareFetcher Tencent data source
                    for fetcher in self._fetchers:
                        if fetcher.name == "AkshareFetcher":
                            if hasattr(fetcher, 'get_realtime_quote'):
                                quote = fetcher.get_realtime_quote(stock_code, source="tencent")
                            break

                elif source == "tushare":
                    # Try TushareFetcher (requires Tushare Pro credits)
                    for fetcher in self._fetchers:
                        if fetcher.name == "TushareFetcher":
                            if hasattr(fetcher, 'get_realtime_quote'):
                                quote = fetcher.get_realtime_quote(stock_code)
                            break

                if quote is not None and quote.has_basic_data():
                    if primary_quote is None:
                        # First successful source becomes primary
                        primary_quote = quote
                        logger.info(f"[Realtime Quote] {stock_code} fetched successfully (source: {source})")
                        # If all key supplementary fields are present, return early
                        if not self._quote_needs_supplement(primary_quote):
                            return primary_quote
                        # Otherwise, continue to try later sources for missing fields
                        logger.debug(f"[Realtime Quote] {stock_code} some fields missing, trying to supplement from later sources")
                        supplement_attempts = 0
                    else:
                        # Supplement missing fields from this source (limit attempts)
                        supplement_attempts += 1
                        if supplement_attempts > 1:
                            logger.debug(f"[Realtime Quote] {stock_code} supplement attempts limit reached, stopping")
                            break
                        merged = self._merge_quote_fields(primary_quote, quote)
                        if merged:
                            logger.info(f"[Realtime Quote] {stock_code} supplemented missing fields from {source}: {merged}")
                        # Stop supplementing once all key fields are filled
                        if not self._quote_needs_supplement(primary_quote):
                            break

            except Exception as e:
                error_msg = f"[{source}] Failed: {str(e)}"
                logger.warning(error_msg)
                errors.append(error_msg)
                continue

        # Return primary even if some fields are still missing
        if primary_quote is not None:
            return primary_quote

        # All data sources failed, return None (degraded fallback)
        if errors:
            logger.warning(f"[Realtime Quote] {stock_code} all data sources failed, degraded handling: {'; '.join(errors)}")
        else:
            logger.warning(f"[Realtime Quote] {stock_code} no available data source")

        return None

    # Fields worth supplementing from secondary sources when the primary
    # source returns None for them. Ordered by importance.
    _SUPPLEMENT_FIELDS = [
        'volume_ratio', 'turnover_rate',
        'pe_ratio', 'pb_ratio', 'total_mv', 'circ_mv',
        'amplitude',
    ]

    @classmethod
    def _quote_needs_supplement(cls, quote) -> bool:
        """Check if any key supplementary field is still None."""
        for f in cls._SUPPLEMENT_FIELDS:
            if getattr(quote, f, None) is None:
                return True
        return False

    @classmethod
    def _merge_quote_fields(cls, primary, secondary) -> list:
        """
        Copy non-None fields from *secondary* into *primary* where
        *primary* has None. Returns list of field names that were filled.
        """
        filled = []
        for f in cls._SUPPLEMENT_FIELDS:
            if getattr(primary, f, None) is None:
                val = getattr(secondary, f, None)
                if val is not None:
                    setattr(primary, f, val)
                    filled.append(f)
        return filled

    def get_chip_distribution(self, stock_code: str):
        """
        Get chip distribution data (with circuit breaker and multi-source fallback)

        Strategy:
        1. Check config switch
        2. Check circuit breaker status
        3. Try multiple data sources sequentially: AkshareFetcher -> TushareFetcher -> EfinanceFetcher
        4. Return None if all data sources fail (degraded fallback)

        Args:
            stock_code: Stock code

        Returns:
            ChipDistribution object, returns None on failure
        """
        # Normalize code (strip SH/SZ prefix etc.)
        stock_code = normalize_stock_code(stock_code)

        from .realtime_types import get_chip_circuit_breaker
        from src.config import get_config

        config = get_config()

        # If chip distribution feature is disabled, return None directly
        if not config.enable_chip_distribution:
            logger.debug(f"[Chip Distribution] Feature disabled, skipping {stock_code}")
            return None

        circuit_breaker = get_chip_circuit_breaker()

        # Define chip data source priority list
        chip_sources = [
            ("AkshareFetcher", "akshare_chip"),
            ("TushareFetcher", "tushare_chip"),
            ("EfinanceFetcher", "efinance_chip"),
        ]

        for fetcher_name, source_key in chip_sources:
            # Check circuit breaker status
            if not circuit_breaker.is_available(source_key):
                logger.debug(f"[Circuit Breaker] {fetcher_name} chip interface is in circuit-broken state, trying next")
                continue

            try:
                for fetcher in self._fetchers:
                    if fetcher.name == fetcher_name:
                        if hasattr(fetcher, 'get_chip_distribution'):
                            chip = fetcher.get_chip_distribution(stock_code)
                            if chip is not None:
                                circuit_breaker.record_success(source_key)
                                logger.info(f"[Chip Distribution] {stock_code} fetched successfully (source: {fetcher_name})")
                                return chip
                        break
            except Exception as e:
                logger.warning(f"[Chip Distribution] {fetcher_name} failed to fetch {stock_code}: {e}")
                circuit_breaker.record_failure(source_key, str(e))
                continue

        logger.warning(f"[Chip Distribution] {stock_code} all data sources failed")
        return None

    def get_stock_name(self, stock_code: str) -> Optional[str]:
        """
        Get stock name (automatic data source switching)

        Try to get stock name from multiple data sources:
        1. First try from realtime quote cache (if available)
        2. Sequentially try each data source's get_stock_name method
        3. Finally try to get via LLM search (requires external call)

        Args:
            stock_code: Stock code

        Returns:
            Stock name, returns None if all data sources fail
        """
        # Normalize code (strip SH/SZ prefix etc.)
        stock_code = normalize_stock_code(stock_code)

        # 1. Check cache first
        if hasattr(self, '_stock_name_cache') and stock_code in self._stock_name_cache:
            return self._stock_name_cache[stock_code]

        # Initialize cache
        if not hasattr(self, '_stock_name_cache'):
            self._stock_name_cache = {}

        # 2. Try from realtime quote (fastest)
        quote = self.get_realtime_quote(stock_code)
        if quote and hasattr(quote, 'name') and quote.name:
            name = quote.name
            self._stock_name_cache[stock_code] = name
            logger.info(f"[Stock Name] From realtime quote: {stock_code} -> {name}")
            return name

        # 3. Sequentially try each data source
        for fetcher in self._fetchers:
            if hasattr(fetcher, 'get_stock_name'):
                try:
                    name = fetcher.get_stock_name(stock_code)
                    if name:
                        self._stock_name_cache[stock_code] = name
                        logger.info(f"[Stock Name] From {fetcher.name}: {stock_code} -> {name}")
                        return name
                except Exception as e:
                    logger.debug(f"[Stock Name] {fetcher.name} fetch failed: {e}")
                    continue

        # 4. All data sources failed
        logger.warning(f"[Stock Name] All data sources unable to get name for {stock_code}")
        return None

    def batch_get_stock_names(self, stock_codes: List[str]) -> Dict[str, str]:
        """
        Batch get stock names

        First try from data sources supporting batch queries to get stock list,
        then individually query missing stock names.

        Args:
            stock_codes: List of stock codes

        Returns:
            {stock_code: stock_name} dictionary
        """
        result = {}
        missing_codes = set(stock_codes)

        # 1. Check cache first
        if not hasattr(self, '_stock_name_cache'):
            self._stock_name_cache = {}

        for code in stock_codes:
            if code in self._stock_name_cache:
                result[code] = self._stock_name_cache[code]
                missing_codes.discard(code)

        if not missing_codes:
            return result

        # 2. Try batch fetching stock list
        for fetcher in self._fetchers:
            if hasattr(fetcher, 'get_stock_list') and missing_codes:
                try:
                    stock_list = fetcher.get_stock_list()
                    if stock_list is not None and not stock_list.empty:
                        for _, row in stock_list.iterrows():
                            code = row.get('code')
                            name = row.get('name')
                            if code and name:
                                self._stock_name_cache[code] = name
                                if code in missing_codes:
                                    result[code] = name
                                    missing_codes.discard(code)

                        if not missing_codes:
                            break

                        logger.info(f"[Stock Name] Batch fetch from {fetcher.name} complete, {len(missing_codes)} remaining")
                except Exception as e:
                    logger.debug(f"[Stock Name] {fetcher.name} batch fetch failed: {e}")
                    continue

        # 3. Individually fetch remaining
        for code in list(missing_codes):
            name = self.get_stock_name(code)
            if name:
                result[code] = name
                missing_codes.discard(code)

        logger.info(f"[Stock Name] Batch fetch complete, {len(result)}/{len(stock_codes)} successful")
        return result

    def get_main_indices(self, region: str = "cn") -> List[Dict[str, Any]]:
        """Get major index realtime quotes (automatic data source switching)"""
        for fetcher in self._fetchers:
            try:
                data = fetcher.get_main_indices(region=region)
                if data:
                    logger.info(f"[{fetcher.name}] Index quotes fetch successful")
                    return data
            except Exception as e:
                logger.warning(f"[{fetcher.name}] Index quotes fetch failed: {e}")
                continue
        return []

    def get_market_stats(self) -> Dict[str, Any]:
        """Get market rise/fall statistics (automatic data source switching)"""
        for fetcher in self._fetchers:
            try:
                data = fetcher.get_market_stats()
                if data:
                    logger.info(f"[{fetcher.name}] Market statistics fetch successful")
                    return data
            except Exception as e:
                logger.warning(f"[{fetcher.name}] Market statistics fetch failed: {e}")
                continue
        return {}

    def get_sector_rankings(self, n: int = 5) -> Tuple[List[Dict], List[Dict]]:
        """Get sector rise/fall rankings (automatic data source switching)"""
        for fetcher in self._fetchers:
            try:
                data = fetcher.get_sector_rankings(n)
                if data:
                    logger.info(f"[{fetcher.name}] Sector rankings fetch successful")
                    return data
            except Exception as e:
                logger.warning(f"[{fetcher.name}] Sector rankings fetch failed: {e}")
                continue
        return [], []
