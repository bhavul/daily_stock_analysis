# -*- coding: utf-8 -*-
"""
===================================
AkshareFetcher - Primary Data Source (Priority 1)
===================================

Data Sources:
1. East Money crawler (via akshare library) - Default data source
2. Sina Finance API - Alternative data source
3. Tencent Finance API - Alternative data source

Features: Free, no Token required, comprehensive data
Risks: Crawler mechanism susceptible to anti-scraping bans

Anti-ban Strategies:
1. Random sleep 2-5 seconds before each request
2. Random User-Agent rotation
3. Exponential backoff retry using tenacity
4. Circuit breaker mechanism: automatic cooldown after consecutive failures

Enhanced Data:
- Realtime quotes: volume ratio, turnover rate, P/E ratio, P/B ratio, total market cap, circulating market cap
- Chip distribution: profit ratio, average cost, chip concentration
"""

import logging
import os
import random
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple

import pandas as pd
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

from patch.eastmoney_patch import eastmoney_patch
from src.config import get_config
from .base import BaseFetcher, DataFetchError, RateLimitError, STANDARD_COLUMNS
from .realtime_types import (
    UnifiedRealtimeQuote, ChipDistribution, RealtimeSource,
    get_realtime_circuit_breaker, get_chip_circuit_breaker,
    safe_float, safe_int  # Use unified type conversion functions
)
from .us_index_mapping import is_us_index_code, is_us_stock_code


# Keep old RealtimeQuote alias for backward compatibility
RealtimeQuote = UnifiedRealtimeQuote


logger = logging.getLogger(__name__)


# User-Agent pool for random rotation
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
]


# Cache realtime quote data (avoid repeated requests)
# TTL set to 20 minutes (1200 seconds):
# - Batch analysis scenario: typically 30 stocks analyzed within 5 minutes, 20 minutes is sufficient
# - Realtime requirement: stock analysis doesn't need second-level realtime data, 20-minute delay is acceptable
# - Anti-ban: reduces API call frequency
_realtime_cache: Dict[str, Any] = {
    'data': None,
    'timestamp': 0,
    'ttl': 1200  # 20-minute cache validity period
}

# ETF realtime quote cache
_etf_realtime_cache: Dict[str, Any] = {
    'data': None,
    'timestamp': 0,
    'ttl': 1200  # 20-minute cache validity period
}


def _is_etf_code(stock_code: str) -> bool:
    """
    Determine if the code is an ETF fund.

    ETF code rules:
    - Shanghai ETF: 51xxxx, 52xxxx, 56xxxx, 58xxxx
    - Shenzhen ETF: 15xxxx, 16xxxx, 18xxxx

    Args:
        stock_code: Stock/fund code

    Returns:
        True if ETF code, False if regular stock code
    """
    etf_prefixes = ('51', '52', '56', '58', '15', '16', '18')
    code = stock_code.strip().split('.')[0]
    return code.startswith(etf_prefixes) and len(code) == 6


def _is_hk_code(stock_code: str) -> bool:
    """
    Determine if the code is a Hong Kong stock.

    HK stock code rules:
    - 5-digit numeric code, e.g. '00700' (Tencent Holdings)
    - Some HK stock codes may have a prefix, e.g. 'hk00700', 'hk1810'

    Args:
        stock_code: Stock code

    Returns:
        True if HK stock code, False otherwise
    """
    # Remove possible 'hk' prefix and check if it's purely numeric
    code = stock_code.lower()
    if code.startswith('hk'):
        # With hk prefix it's definitely HK stock, remainder should be pure digits (1-5 digits)
        numeric_part = code[2:]
        return numeric_part.isdigit() and 1 <= len(numeric_part) <= 5
    # Without prefix, only 5-digit pure numbers are considered HK stocks (avoid misidentifying A-share codes)
    return code.isdigit() and len(code) == 5


def is_hk_stock_code(stock_code: str) -> bool:
    """
    Public API: determine if a stock code is a Hong Kong stock.

    Delegates to _is_hk_code for internal compatibility.

    Args:
        stock_code: Stock code (e.g. '00700', 'hk00700')

    Returns:
        True if HK stock, False otherwise
    """
    return _is_hk_code(stock_code)


def _is_us_code(stock_code: str) -> bool:
    """
    Determine if the code is a US stock (excluding US indices).

    Delegates to us_index_mapping module's is_us_stock_code().

    Args:
        stock_code: Stock code

    Returns:
        True if US stock code, False otherwise

    Examples:
        >>> _is_us_code('AAPL')
        True
        >>> _is_us_code('TSLA')
        True
        >>> _is_us_code('SPX')
        False
        >>> _is_us_code('600519')
        False
    """
    return is_us_stock_code(stock_code)


class AkshareFetcher(BaseFetcher):
    """
    Akshare data source implementation

    Priority: 1 (highest)
    Data source: East Money web crawler

    Key strategies:
    - Random sleep 2.0-5.0 seconds before each request
    - Random User-Agent rotation
    - Exponential backoff retry on failure (max 3 attempts)
    """

    name = "AkshareFetcher"
    priority = int(os.getenv("AKSHARE_PRIORITY", "1"))

    def __init__(self, sleep_min: float = 2.0, sleep_max: float = 5.0):
        """
        Initialize AkshareFetcher

        Args:
            sleep_min: Minimum sleep time (seconds)
            sleep_max: Maximum sleep time (seconds)
        """
        self.sleep_min = sleep_min
        self.sleep_max = sleep_max
        self._last_request_time: Optional[float] = None
        # Only apply East Money patch when enabled in config
        if get_config().enable_eastmoney_patch:
            eastmoney_patch()

    def _set_random_user_agent(self) -> None:
        """
        Set random User-Agent

        Implemented by modifying requests Session headers.
        This is one of the key anti-scraping strategies.
        """
        try:
            import akshare as ak
            # akshare uses requests internally, we influence it through environment variables or direct setting
            # In practice akshare may not directly expose session, using fake_useragent as supplement
            random_ua = random.choice(USER_AGENTS)
            logger.debug(f"Set User-Agent: {random_ua[:50]}...")
        except Exception as e:
            logger.debug(f"Failed to set User-Agent: {e}")

    def _enforce_rate_limit(self) -> None:
        """
        Enforce rate limiting

        Strategy:
        1. Check time elapsed since last request
        2. If interval is insufficient, add supplementary sleep time
        3. Then execute random jitter sleep
        """
        if self._last_request_time is not None:
            elapsed = time.time() - self._last_request_time
            min_interval = self.sleep_min
            if elapsed < min_interval:
                additional_sleep = min_interval - elapsed
                logger.debug(f"Supplementary sleep {additional_sleep:.2f} seconds")
                time.sleep(additional_sleep)

        # Execute random jitter sleep
        self.random_sleep(self.sleep_min, self.sleep_max)
        self._last_request_time = time.time()

    @retry(
        stop=stop_after_attempt(3),  # Max 3 retries
        wait=wait_exponential(multiplier=1, min=2, max=30),  # Exponential backoff: 2, 4, 8... max 30 seconds
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from Akshare

        Automatically selects API based on code type:
        - US stocks: Not supported, raises exception for YfinanceFetcher to handle (Issue #311)
        - HK stocks: Uses ak.stock_hk_hist()
        - ETF funds: Uses ak.fund_etf_hist_em()
        - Regular A-shares: Uses ak.stock_zh_a_hist()

        Flow:
        1. Determine code type (US/HK/ETF/A-share)
        2. Set random User-Agent
        3. Execute rate limiting (random sleep)
        4. Call corresponding akshare API
        5. Process returned data
        """
        # Select different fetch method based on code type
        if _is_us_code(stock_code):
            # US stocks: akshare's stock_us_daily interface has known adjustment issues (see Issue #311)
            # Delegate to YfinanceFetcher to ensure consistent adjusted prices
            raise DataFetchError(
                f"AkshareFetcher does not support US stock {stock_code}, please use YfinanceFetcher for correct adjusted prices"
            )
        elif _is_hk_code(stock_code):
            return self._fetch_hk_data(stock_code, start_date, end_date)
        elif _is_etf_code(stock_code):
            return self._fetch_etf_data(stock_code, start_date, end_date)
        else:
            return self._fetch_stock_data(stock_code, start_date, end_date)

    def _fetch_stock_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch regular A-share historical data

        Strategy:
        1. First try East Money interface (ak.stock_zh_a_hist)
        2. On failure, try Sina Finance interface (ak.stock_zh_a_daily)
        3. Finally try Tencent Finance interface (ak.stock_zh_a_hist_tx)
        """
        # Try list
        methods = [
            (self._fetch_stock_data_em, "East Money"),
            (self._fetch_stock_data_sina, "Sina Finance"),
            (self._fetch_stock_data_tx, "Tencent Finance"),
        ]

        last_error = None

        for fetch_method, source_name in methods:
            try:
                logger.info(f"[Data Source] Trying {source_name} to fetch {stock_code}...")
                df = fetch_method(stock_code, start_date, end_date)

                if df is not None and not df.empty:
                    logger.info(f"[Data Source] {source_name} fetch successful")
                    return df
            except Exception as e:
                last_error = e
                logger.warning(f"[Data Source] {source_name} fetch failed: {e}")
                # Continue trying next source

        # All sources failed
        raise DataFetchError(f"Akshare all channels fetch failed: {last_error}")

    def _fetch_stock_data_em(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch regular A-share historical data (East Money)
        Data source: ak.stock_zh_a_hist()
        """
        import akshare as ak

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Forced sleep
        self._enforce_rate_limit()

        logger.info(f"[API Call] ak.stock_zh_a_hist(symbol={stock_code}, ...)")

        try:
            import time as _time
            api_start = _time.time()

            df = ak.stock_zh_a_hist(
                symbol=stock_code,
                period="daily",
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"
            )

            api_elapsed = _time.time() - api_start

            if df is not None and not df.empty:
                logger.info(f"[API Response] ak.stock_zh_a_hist success: {len(df)} rows, took {api_elapsed:.2f}s")
                return df
            else:
                logger.warning(f"[API Response] ak.stock_zh_a_hist returned empty data")
                return pd.DataFrame()

        except Exception as e:
            error_msg = str(e).lower()
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                raise RateLimitError(f"Akshare(EM) may be rate limited: {e}") from e
            raise e

    def _fetch_stock_data_sina(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch regular A-share historical data (Sina Finance)
        Data source: ak.stock_zh_a_daily()
        """
        import akshare as ak

        # Convert code format: sh600000, sz000001
        if stock_code.startswith(('6', '5', '9')):
            symbol = f"sh{stock_code}"
        else:
            symbol = f"sz{stock_code}"

        self._enforce_rate_limit()

        try:
            df = ak.stock_zh_a_daily(
                symbol=symbol,
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"
            )

            # Standardize Sina data column names
            # Sina returns: date, open, high, low, close, volume, amount, outstanding_share, turnover
            if df is not None and not df.empty:
                # Ensure date column exists
                if 'date' in df.columns:
                    df = df.rename(columns={'date': '日期'})

                # Map other columns to match _normalize_data expectations
                # _normalize_data expects: 日期, 开盘, 收盘, 最高, 最低, 成交量, 成交额
                rename_map = {
                    'open': '开盘', 'high': '最高', 'low': '最低',
                    'close': '收盘', 'volume': '成交量', 'amount': '成交额'
                }
                df = df.rename(columns=rename_map)

                # Calculate change percentage (Sina interface may not return it)
                if '收盘' in df.columns:
                    df['涨跌幅'] = df['收盘'].pct_change() * 100
                    df['涨跌幅'] = df['涨跌幅'].fillna(0)

                return df
            return pd.DataFrame()

        except Exception as e:
            raise e

    def _fetch_stock_data_tx(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch regular A-share historical data (Tencent Finance)
        Data source: ak.stock_zh_a_hist_tx()
        """
        import akshare as ak

        # Convert code format: sh600000, sz000001
        if stock_code.startswith(('6', '5', '9')):
            symbol = f"sh{stock_code}"
        else:
            symbol = f"sz{stock_code}"

        self._enforce_rate_limit()

        try:
            df = ak.stock_zh_a_hist_tx(
                symbol=symbol,
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"
            )

            # Standardize Tencent data column names
            # Tencent returns: date, open, close, high, low, volume, amount
            if df is not None and not df.empty:
                rename_map = {
                    'date': '日期', 'open': '开盘', 'high': '最高',
                    'low': '最低', 'close': '收盘', 'volume': '成交量',
                    'amount': '成交额'
                }
                df = df.rename(columns=rename_map)

                # Tencent data usually includes change percentage; calculate if absent
                if 'pct_chg' in df.columns:
                    df = df.rename(columns={'pct_chg': '涨跌幅'})
                elif '收盘' in df.columns:
                    df['涨跌幅'] = df['收盘'].pct_change() * 100
                    df['涨跌幅'] = df['涨跌幅'].fillna(0)

                return df
            return pd.DataFrame()

        except Exception as e:
            raise e

    def _fetch_etf_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch ETF fund historical data

        Data source: ak.fund_etf_hist_em()

        Args:
            stock_code: ETF code, e.g. '512400', '159883'
            start_date: Start date, format 'YYYY-MM-DD'
            end_date: End date, format 'YYYY-MM-DD'

        Returns:
            ETF historical data DataFrame
        """
        import akshare as ak

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Forced sleep
        self._enforce_rate_limit()

        logger.info(f"[API Call] ak.fund_etf_hist_em(symbol={stock_code}, period=daily, "
                   f"start_date={start_date.replace('-', '')}, end_date={end_date.replace('-', '')}, adjust=qfq)")

        try:
            import time as _time
            api_start = _time.time()

            # Call akshare to get ETF daily data
            df = ak.fund_etf_hist_em(
                symbol=stock_code,
                period="daily",
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"  # Forward adjustment
            )

            api_elapsed = _time.time() - api_start

            # Log returned data summary
            if df is not None and not df.empty:
                logger.info(f"[API Response] ak.fund_etf_hist_em success: returned {len(df)} rows, took {api_elapsed:.2f}s")
                logger.info(f"[API Response] Columns: {list(df.columns)}")
                logger.info(f"[API Response] Date range: {df['日期'].iloc[0]} ~ {df['日期'].iloc[-1]}")
                logger.debug(f"[API Response] Latest 3 records:\n{df.tail(3).to_string()}")
            else:
                logger.warning(f"[API Response] ak.fund_etf_hist_em returned empty data, took {api_elapsed:.2f}s")

            return df

        except Exception as e:
            error_msg = str(e).lower()

            # Detect anti-scraping ban
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                logger.warning(f"Possible ban detected: {e}")
                raise RateLimitError(f"Akshare may be rate limited: {e}") from e

            raise DataFetchError(f"Akshare failed to fetch ETF data: {e}") from e

    def _fetch_us_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch US stock historical data

        Data source: ak.stock_us_daily() (Sina Finance interface)

        Args:
            stock_code: US stock code, e.g. 'AMD', 'AAPL', 'TSLA'
            start_date: Start date, format 'YYYY-MM-DD'
            end_date: End date, format 'YYYY-MM-DD'

        Returns:
            US stock historical data DataFrame
        """
        import akshare as ak

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Forced sleep
        self._enforce_rate_limit()

        # US stock code uses uppercase directly
        symbol = stock_code.strip().upper()

        logger.info(f"[API Call] ak.stock_us_daily(symbol={symbol}, adjust=qfq)")

        try:
            import time as _time
            api_start = _time.time()

            # Call akshare to get US stock daily data
            # stock_us_daily returns all historical data, needs date filtering afterwards
            df = ak.stock_us_daily(
                symbol=symbol,
                adjust="qfq"  # Forward adjustment
            )

            api_elapsed = _time.time() - api_start

            # Log returned data summary
            if df is not None and not df.empty:
                logger.info(f"[API Response] ak.stock_us_daily success: returned {len(df)} rows, took {api_elapsed:.2f}s")
                logger.info(f"[API Response] Columns: {list(df.columns)}")

                # Filter by date
                df['date'] = pd.to_datetime(df['date'])
                start_dt = pd.to_datetime(start_date)
                end_dt = pd.to_datetime(end_date)
                df = df[(df['date'] >= start_dt) & (df['date'] <= end_dt)]

                if not df.empty:
                    logger.info(f"[API Response] Filtered date range: {df['date'].iloc[0].strftime('%Y-%m-%d')} ~ {df['date'].iloc[-1].strftime('%Y-%m-%d')}")
                    logger.debug(f"[API Response] Latest 3 records:\n{df.tail(3).to_string()}")
                else:
                    logger.warning(f"[API Response] Data empty after filtering, no data for date range {start_date} ~ {end_date}")

                # Convert column names to Chinese format to match _normalize_data
                # stock_us_daily returns: date, open, high, low, close, volume
                rename_map = {
                    'date': '日期',
                    'open': '开盘',
                    'high': '最高',
                    'low': '最低',
                    'close': '收盘',
                    'volume': '成交量',
                }
                df = df.rename(columns=rename_map)

                # Calculate change percentage (US stock interface doesn't return it directly)
                if '收盘' in df.columns:
                    df['涨跌幅'] = df['收盘'].pct_change() * 100
                    df['涨跌幅'] = df['涨跌幅'].fillna(0)

                # Estimate transaction amount (US stock interface doesn't return it)
                if '成交量' in df.columns and '收盘' in df.columns:
                    df['成交额'] = df['成交量'] * df['收盘']
                else:
                    df['成交额'] = 0

                return df
            else:
                logger.warning(f"[API Response] ak.stock_us_daily returned empty data, took {api_elapsed:.2f}s")
                return pd.DataFrame()

        except Exception as e:
            error_msg = str(e).lower()

            # Detect anti-scraping ban
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                logger.warning(f"Possible ban detected: {e}")
                raise RateLimitError(f"Akshare may be rate limited: {e}") from e

            raise DataFetchError(f"Akshare failed to fetch US stock data: {e}") from e

    def _fetch_hk_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch Hong Kong stock historical data

        Data source: ak.stock_hk_hist()

        Args:
            stock_code: HK stock code, e.g. '00700', '01810'
            start_date: Start date, format 'YYYY-MM-DD'
            end_date: End date, format 'YYYY-MM-DD'

        Returns:
            HK stock historical data DataFrame
        """
        import akshare as ak

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Forced sleep
        self._enforce_rate_limit()

        # Ensure code format is correct (5-digit number)
        code = stock_code.lower().replace('hk', '').zfill(5)

        logger.info(f"[API Call] ak.stock_hk_hist(symbol={code}, period=daily, "
                   f"start_date={start_date.replace('-', '')}, end_date={end_date.replace('-', '')}, adjust=qfq)")

        try:
            import time as _time
            api_start = _time.time()

            # Call akshare to get HK stock daily data
            df = ak.stock_hk_hist(
                symbol=code,
                period="daily",
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"  # Forward adjustment
            )

            api_elapsed = _time.time() - api_start

            # Log returned data summary
            if df is not None and not df.empty:
                logger.info(f"[API Response] ak.stock_hk_hist success: returned {len(df)} rows, took {api_elapsed:.2f}s")
                logger.info(f"[API Response] Columns: {list(df.columns)}")
                logger.info(f"[API Response] Date range: {df['日期'].iloc[0]} ~ {df['日期'].iloc[-1]}")
                logger.debug(f"[API Response] Latest 3 records:\n{df.tail(3).to_string()}")
            else:
                logger.warning(f"[API Response] ak.stock_hk_hist returned empty data, took {api_elapsed:.2f}s")

            return df

        except Exception as e:
            error_msg = str(e).lower()

            # Detect anti-scraping ban
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                logger.warning(f"Possible ban detected: {e}")
                raise RateLimitError(f"Akshare may be rate limited: {e}") from e

            raise DataFetchError(f"Akshare failed to fetch HK stock data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize Akshare data

        Akshare returned column names (Chinese):
        日期, 开盘, 收盘, 最高, 最低, 成交量, 成交额, 振幅, 涨跌幅, 涨跌额, 换手率

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Column mapping (Akshare Chinese column names -> standard English column names)
        column_mapping = {
            '日期': 'date',
            '开盘': 'open',
            '收盘': 'close',
            '最高': 'high',
            '最低': 'low',
            '成交量': 'volume',
            '成交额': 'amount',
            '涨跌幅': 'pct_chg',
        }

        # Rename columns
        df = df.rename(columns=column_mapping)

        # Add stock code column
        df['code'] = stock_code

        # Keep only required columns
        keep_cols = ['code'] + STANDARD_COLUMNS
        existing_cols = [col for col in keep_cols if col in df.columns]
        df = df[existing_cols]

        return df

    def get_realtime_quote(self, stock_code: str, source: str = "em") -> Optional[UnifiedRealtimeQuote]:
        """
        Get realtime quote data (supports multiple data sources)

        Data source priority (configurable):
        1. em: East Money (akshare ak.stock_zh_a_spot_em) - Most comprehensive, includes volume ratio/PE/PB/market cap etc.
        2. sina: Sina Finance (akshare ak.stock_zh_a_spot) - Lightweight, basic quotes
        3. tencent: Tencent direct interface - Single stock query, low load

        Args:
            stock_code: Stock/ETF code
            source: Data source type, options: "em", "sina", "tencent"

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        # Check circuit breaker status
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = f"akshare_{source}"

        if not circuit_breaker.is_available(source_key):
            logger.warning(f"[Circuit Breaker] Data source {source_key} is in circuit-broken state, skipping")
            return None

        # Select different fetch method based on code type
        if _is_us_code(stock_code):
            # US stocks don't use Akshare, handled by YfinanceFetcher
            logger.debug(f"[API Skip] {stock_code} is a US stock, Akshare does not support US stock realtime quotes")
            return None
        elif _is_hk_code(stock_code):
            return self._get_hk_realtime_quote(stock_code)
        elif _is_etf_code(stock_code):
            return self._get_etf_realtime_quote(stock_code)
        else:
            # Regular A-share: select data source based on source parameter
            if source == "sina":
                return self._get_stock_realtime_quote_sina(stock_code)
            elif source == "tencent":
                return self._get_stock_realtime_quote_tencent(stock_code)
            else:
                return self._get_stock_realtime_quote_em(stock_code)

    def _get_stock_realtime_quote_em(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get regular A-share realtime quote data (East Money data source)

        Data source: ak.stock_zh_a_spot_em()
        Pros: Most comprehensive data, includes volume ratio, turnover rate, P/E, P/B, total/circulating market cap
        Cons: Full market pull, large data volume, prone to timeout/rate limiting
        """
        import akshare as ak
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "akshare_em"

        try:
            # Check cache
            current_time = time.time()
            if (_realtime_cache['data'] is not None and
                current_time - _realtime_cache['timestamp'] < _realtime_cache['ttl']):
                df = _realtime_cache['data']
                cache_age = int(current_time - _realtime_cache['timestamp'])
                logger.debug(f"[Cache Hit] A-share realtime quotes (East Money) - cache age {cache_age}s/{_realtime_cache['ttl']}s")
            else:
                # Trigger full refresh
                logger.info(f"[Cache Miss] Triggering full refresh for A-share realtime quotes (East Money)")
                last_error: Optional[Exception] = None
                df = None
                for attempt in range(1, 3):
                    try:
                        # Anti-ban strategy
                        self._set_random_user_agent()
                        self._enforce_rate_limit()

                        logger.info(f"[API Call] ak.stock_zh_a_spot_em() fetching A-share realtime quotes... (attempt {attempt}/2)")
                        import time as _time
                        api_start = _time.time()

                        df = ak.stock_zh_a_spot_em()

                        api_elapsed = _time.time() - api_start
                        logger.info(f"[API Response] ak.stock_zh_a_spot_em success: returned {len(df)} stocks, took {api_elapsed:.2f}s")
                        circuit_breaker.record_success(source_key)
                        break
                    except Exception as e:
                        last_error = e
                        logger.warning(f"[API Error] ak.stock_zh_a_spot_em fetch failed (attempt {attempt}/2): {e}")
                        time.sleep(min(2 ** attempt, 5))

                # Update cache: cache data on success; also cache empty data on failure to avoid repeated requests in the same batch
                if df is None:
                    logger.error(f"[API Error] ak.stock_zh_a_spot_em final failure: {last_error}")
                    circuit_breaker.record_failure(source_key, str(last_error))
                    df = pd.DataFrame()
                _realtime_cache['data'] = df
                _realtime_cache['timestamp'] = current_time
                logger.info(f"[Cache Update] A-share realtime quotes (East Money) cache refreshed, TTL={_realtime_cache['ttl']}s")

            if df is None or df.empty:
                logger.warning(f"[Realtime Quote] A-share realtime quote data is empty, skipping {stock_code}")
                return None

            # Find specified stock
            row = df[df['代码'] == stock_code]
            if row.empty:
                logger.warning(f"[API Response] Realtime quote not found for stock {stock_code}")
                return None

            row = row.iloc[0]

            # Use unified conversion functions from realtime_types.py
            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=str(row.get('名称', '')),
                source=RealtimeSource.AKSHARE_EM,
                price=safe_float(row.get('最新价')),
                change_pct=safe_float(row.get('涨跌幅')),
                change_amount=safe_float(row.get('涨跌额')),
                volume=safe_int(row.get('成交量')),
                amount=safe_float(row.get('成交额')),
                volume_ratio=safe_float(row.get('量比')),
                turnover_rate=safe_float(row.get('换手率')),
                amplitude=safe_float(row.get('振幅')),
                open_price=safe_float(row.get('今开')),
                high=safe_float(row.get('最高')),
                low=safe_float(row.get('最低')),
                pe_ratio=safe_float(row.get('市盈率-动态')),
                pb_ratio=safe_float(row.get('市净率')),
                total_mv=safe_float(row.get('总市值')),
                circ_mv=safe_float(row.get('流通市值')),
                change_60d=safe_float(row.get('60日涨跌幅')),
                high_52w=safe_float(row.get('52周最高')),
                low_52w=safe_float(row.get('52周最低')),
            )

            logger.info(f"[Realtime Quote-East Money] {stock_code} {quote.name}: price={quote.price}, change={quote.change_pct}%, "
                       f"volume_ratio={quote.volume_ratio}, turnover_rate={quote.turnover_rate}%")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get {stock_code} realtime quote (East Money): {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def _get_stock_realtime_quote_sina(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get regular A-share realtime quote data (Sina Finance data source)

        Data source: Sina Finance interface (direct connection, single stock query)
        Pros: Single stock query, low load, fast
        Cons: Fewer data fields, no volume ratio/PE/PB etc.

        Interface format: http://hq.sinajs.cn/list=sh600519,sz000001
        """
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "akshare_sina"

        try:
            import requests

            # Determine market prefix
            if stock_code.startswith(('6', '5', '9')):
                symbol = f"sh{stock_code}"
            else:
                symbol = f"sz{stock_code}"

            url = f"http://hq.sinajs.cn/list={symbol}"
            headers = {
                'Referer': 'http://finance.sina.com.cn',
                'User-Agent': random.choice(USER_AGENTS)
            }

            logger.info(f"[API Call] Sina Finance interface fetching {stock_code} realtime quote...")

            self._enforce_rate_limit()
            response = requests.get(url, headers=headers, timeout=10)
            response.encoding = 'gbk'

            if response.status_code != 200:
                logger.warning(f"[API Error] Sina interface returned status code {response.status_code}")
                circuit_breaker.record_failure(source_key, f"HTTP {response.status_code}")
                return None

            # Parse data: var hq_str_sh600519="Kweichow Moutai,1866.000,1870.000,..."
            content = response.text.strip()
            if '=""' in content or not content:
                logger.warning(f"[API Response] Sina interface found no data for {stock_code}")
                return None

            # Extract data within quotes
            data_start = content.find('"')
            data_end = content.rfind('"')
            if data_start == -1 or data_end == -1:
                logger.warning(f"[API Response] Sina interface data format abnormal")
                circuit_breaker.record_failure(source_key, "Data format abnormal")
                return None

            data_str = content[data_start+1:data_end]
            fields = data_str.split(',')

            if len(fields) < 32:
                logger.warning(f"[API Response] Sina interface data fields insufficient: {len(fields)}")
                return None

            circuit_breaker.record_success(source_key)

            # Sina data field order:
            # 0:name 1:open 2:prev_close 3:price 4:high 5:low 6:bid1 7:ask1
            # 8:volume(shares) 9:amount(yuan) ... 30:date 31:time
            # Use unified conversion functions from realtime_types.py
            price = safe_float(fields[3])
            pre_close = safe_float(fields[2])
            change_pct = None
            change_amount = None
            if price and pre_close and pre_close > 0:
                change_amount = price - pre_close
                change_pct = (change_amount / pre_close) * 100

            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=fields[0],
                source=RealtimeSource.AKSHARE_SINA,
                price=price,
                change_pct=change_pct,
                change_amount=change_amount,
                volume=safe_int(fields[8]),  # Volume (shares)
                amount=safe_float(fields[9]),  # Amount (yuan)
                open_price=safe_float(fields[1]),
                high=safe_float(fields[4]),
                low=safe_float(fields[5]),
                pre_close=pre_close,
            )

            logger.info(f"[Realtime Quote-Sina] {stock_code} {quote.name}: price={quote.price}, "
                       f"change={quote.change_pct:.2f}%" if quote.change_pct else "")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get {stock_code} realtime quote (Sina): {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def _get_stock_realtime_quote_tencent(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get regular A-share realtime quote data (Tencent Finance data source)

        Data source: Tencent Finance interface (direct connection, single stock query)
        Pros: Single stock query, low load, includes turnover rate
        Cons: No volume ratio/PE/PB and other valuation data

        Interface format: http://qt.gtimg.cn/q=sh600519,sz000001
        """
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "tencent"

        try:
            import requests

            # Determine market prefix
            if stock_code.startswith(('6', '5', '9')):
                symbol = f"sh{stock_code}"
            else:
                symbol = f"sz{stock_code}"

            url = f"http://qt.gtimg.cn/q={symbol}"
            headers = {
                'Referer': 'http://finance.qq.com',
                'User-Agent': random.choice(USER_AGENTS)
            }

            logger.info(f"[API Call] Tencent Finance interface fetching {stock_code} realtime quote...")

            self._enforce_rate_limit()
            response = requests.get(url, headers=headers, timeout=10)
            response.encoding = 'gbk'

            if response.status_code != 200:
                logger.warning(f"[API Error] Tencent interface returned status code {response.status_code}")
                circuit_breaker.record_failure(source_key, f"HTTP {response.status_code}")
                return None

            content = response.text.strip()
            if '=""' in content or not content:
                logger.warning(f"[API Response] Tencent interface found no data for {stock_code}")
                return None

            # Extract data
            data_start = content.find('"')
            data_end = content.rfind('"')
            if data_start == -1 or data_end == -1:
                logger.warning(f"[API Response] Tencent interface data format abnormal")
                circuit_breaker.record_failure(source_key, "Data format abnormal")
                return None

            data_str = content[data_start+1:data_end]
            fields = data_str.split('~')

            if len(fields) < 45:
                logger.warning(f"[API Response] Tencent interface data fields insufficient: {len(fields)}")
                return None

            circuit_breaker.record_success(source_key)

            # Tencent data field order (complete):
            # 1:name 2:code 3:price 4:prev_close 5:open 6:volume(lots) 7:outer_vol 8:inner_vol
            # 9-28:bid/ask 5 levels 30:timestamp 31:change_amount 32:change_pct(%) 33:open 34:high 35:low/volume/amount
            # 36:volume(lots) 37:amount(10k yuan) 38:turnover_rate(%) 39:P/E ratio 43:amplitude(%)
            # 44:circulating_mv(100M) 45:total_mv(100M) 46:P/B ratio 47:limit_up_price 48:limit_down_price 49:volume_ratio
            # Use unified conversion functions from realtime_types.py
            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=fields[1] if len(fields) > 1 else "",
                source=RealtimeSource.TENCENT,
                price=safe_float(fields[3]),
                change_pct=safe_float(fields[32]),
                change_amount=safe_float(fields[31]) if len(fields) > 31 else None,
                volume=safe_int(fields[6]) * 100 if fields[6] else None,  # Tencent returns lots, convert to shares
                open_price=safe_float(fields[5]),
                high=safe_float(fields[34]) if len(fields) > 34 else None,
                low=safe_float(fields[35].split('/')[0]) if len(fields) > 35 and '/' in str(fields[35]) else safe_float(fields[35]) if len(fields) > 35 else None,
                pre_close=safe_float(fields[4]),
                turnover_rate=safe_float(fields[38]) if len(fields) > 38 else None,
                amplitude=safe_float(fields[43]) if len(fields) > 43 else None,
                volume_ratio=safe_float(fields[49]) if len(fields) > 49 else None,  # Volume ratio
                pe_ratio=safe_float(fields[39]) if len(fields) > 39 else None,  # P/E ratio
                pb_ratio=safe_float(fields[46]) if len(fields) > 46 else None,  # P/B ratio
                circ_mv=safe_float(fields[44]) * 100000000 if len(fields) > 44 and fields[44] else None,  # Circulating MV (100M->yuan)
                total_mv=safe_float(fields[45]) * 100000000 if len(fields) > 45 and fields[45] else None,  # Total MV (100M->yuan)
            )

            logger.info(f"[Realtime Quote-Tencent] {stock_code} {quote.name}: price={quote.price}, "
                       f"change={quote.change_pct}%, volume_ratio={quote.volume_ratio}, turnover_rate={quote.turnover_rate}%")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get {stock_code} realtime quote (Tencent): {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def _get_etf_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get ETF fund realtime quote data

        Data source: ak.fund_etf_spot_em()
        Includes: latest price, change percentage, volume, amount, turnover rate, etc.

        Args:
            stock_code: ETF code

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        import akshare as ak
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "akshare_etf"

        try:
            # Check cache
            current_time = time.time()
            if (_etf_realtime_cache['data'] is not None and
                current_time - _etf_realtime_cache['timestamp'] < _etf_realtime_cache['ttl']):
                df = _etf_realtime_cache['data']
                logger.debug(f"[Cache Hit] Using cached ETF realtime quote data")
            else:
                last_error: Optional[Exception] = None
                df = None
                for attempt in range(1, 3):
                    try:
                        # Anti-ban strategy
                        self._set_random_user_agent()
                        self._enforce_rate_limit()

                        logger.info(f"[API Call] ak.fund_etf_spot_em() fetching ETF realtime quotes... (attempt {attempt}/2)")
                        import time as _time
                        api_start = _time.time()

                        df = ak.fund_etf_spot_em()

                        api_elapsed = _time.time() - api_start
                        logger.info(f"[API Response] ak.fund_etf_spot_em success: returned {len(df)} ETFs, took {api_elapsed:.2f}s")
                        circuit_breaker.record_success(source_key)
                        break
                    except Exception as e:
                        last_error = e
                        logger.warning(f"[API Error] ak.fund_etf_spot_em fetch failed (attempt {attempt}/2): {e}")
                        time.sleep(min(2 ** attempt, 5))

                if df is None:
                    logger.error(f"[API Error] ak.fund_etf_spot_em final failure: {last_error}")
                    circuit_breaker.record_failure(source_key, str(last_error))
                    df = pd.DataFrame()
                _etf_realtime_cache['data'] = df
                _etf_realtime_cache['timestamp'] = current_time

            if df is None or df.empty:
                logger.warning(f"[Realtime Quote] ETF realtime quote data is empty, skipping {stock_code}")
                return None

            # Find specified ETF
            row = df[df['代码'] == stock_code]
            if row.empty:
                logger.warning(f"[API Response] Realtime quote not found for ETF {stock_code}")
                return None

            row = row.iloc[0]

            # Use unified conversion functions from realtime_types.py
            # ETF quote data construction
            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=str(row.get('名称', '')),
                source=RealtimeSource.AKSHARE_EM,
                price=safe_float(row.get('最新价')),
                change_pct=safe_float(row.get('涨跌幅')),
                change_amount=safe_float(row.get('涨跌额')),
                volume=safe_int(row.get('成交量')),
                amount=safe_float(row.get('成交额')),
                volume_ratio=safe_float(row.get('量比')),
                turnover_rate=safe_float(row.get('换手率')),
                amplitude=safe_float(row.get('振幅')),
                open_price=safe_float(row.get('今开')),
                high=safe_float(row.get('最高')),
                low=safe_float(row.get('最低')),
                total_mv=safe_float(row.get('总市值')),
                circ_mv=safe_float(row.get('流通市值')),
                high_52w=safe_float(row.get('52周最高')),
                low_52w=safe_float(row.get('52周最低')),
            )

            logger.info(f"[ETF Realtime Quote] {stock_code} {quote.name}: price={quote.price}, change={quote.change_pct}%, "
                       f"turnover_rate={quote.turnover_rate}%")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get ETF {stock_code} realtime quote: {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def _get_hk_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get Hong Kong stock realtime quote data

        Data source: ak.stock_hk_spot_em()
        Includes: latest price, change percentage, volume, amount, etc.

        Args:
            stock_code: HK stock code

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        import akshare as ak
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "akshare_hk"

        try:
            # Anti-ban strategy
            self._set_random_user_agent()
            self._enforce_rate_limit()

            # Ensure code format is correct (5-digit number)
            code = stock_code.lower().replace('hk', '').zfill(5)

            logger.info(f"[API Call] ak.stock_hk_spot_em() fetching HK stock realtime quotes...")
            import time as _time
            api_start = _time.time()

            df = ak.stock_hk_spot_em()

            api_elapsed = _time.time() - api_start
            logger.info(f"[API Response] ak.stock_hk_spot_em success: returned {len(df)} HK stocks, took {api_elapsed:.2f}s")
            circuit_breaker.record_success(source_key)

            # Find specified HK stock
            row = df[df['代码'] == code]
            if row.empty:
                logger.warning(f"[API Response] Realtime quote not found for HK stock {code}")
                return None

            row = row.iloc[0]

            # Use unified conversion functions from realtime_types.py
            # HK stock quote data construction
            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=str(row.get('名称', '')),
                source=RealtimeSource.AKSHARE_EM,
                price=safe_float(row.get('最新价')),
                change_pct=safe_float(row.get('涨跌幅')),
                change_amount=safe_float(row.get('涨跌额')),
                volume=safe_int(row.get('成交量')),
                amount=safe_float(row.get('成交额')),
                volume_ratio=safe_float(row.get('量比')),
                turnover_rate=safe_float(row.get('换手率')),
                amplitude=safe_float(row.get('振幅')),
                pe_ratio=safe_float(row.get('市盈率')),
                pb_ratio=safe_float(row.get('市净率')),
                total_mv=safe_float(row.get('总市值')),
                circ_mv=safe_float(row.get('流通市值')),
                high_52w=safe_float(row.get('52周最高')),
                low_52w=safe_float(row.get('52周最低')),
            )

            logger.info(f"[HK Stock Realtime Quote] {stock_code} {quote.name}: price={quote.price}, change={quote.change_pct}%, "
                       f"turnover_rate={quote.turnover_rate}%")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get HK stock {stock_code} realtime quote: {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def get_chip_distribution(self, stock_code: str) -> Optional[ChipDistribution]:
        """
        Get chip distribution data

        Data source: ak.stock_cyq_em()
        Includes: profit ratio, average cost, chip concentration

        Note: ETFs/indices don't have chip distribution data, returns None directly

        Args:
            stock_code: Stock code

        Returns:
            ChipDistribution object (latest day's data), returns None on failure
        """
        import akshare as ak

        # US stocks don't have chip distribution data (Akshare doesn't support it)
        if _is_us_code(stock_code):
            logger.debug(f"[API Skip] {stock_code} is a US stock, no chip distribution data")
            return None

        # ETFs/indices don't have chip distribution data
        if _is_etf_code(stock_code):
            logger.debug(f"[API Skip] {stock_code} is an ETF/index, no chip distribution data")
            return None

        try:
            # Anti-ban strategy
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info(f"[API Call] ak.stock_cyq_em(symbol={stock_code}) fetching chip distribution...")
            import time as _time
            api_start = _time.time()

            df = ak.stock_cyq_em(symbol=stock_code)

            api_elapsed = _time.time() - api_start

            if df.empty:
                logger.warning(f"[API Response] ak.stock_cyq_em returned empty data, took {api_elapsed:.2f}s")
                return None

            logger.info(f"[API Response] ak.stock_cyq_em success: returned {len(df)} days of data, took {api_elapsed:.2f}s")
            logger.debug(f"[API Response] Chip data columns: {list(df.columns)}")

            # Get latest day's data
            latest = df.iloc[-1]

            # Use unified conversion functions from realtime_types.py
            chip = ChipDistribution(
                code=stock_code,
                date=str(latest.get('日期', '')),
                profit_ratio=safe_float(latest.get('获利比例')),
                avg_cost=safe_float(latest.get('平均成本')),
                cost_90_low=safe_float(latest.get('90成本-低')),
                cost_90_high=safe_float(latest.get('90成本-高')),
                concentration_90=safe_float(latest.get('90集中度')),
                cost_70_low=safe_float(latest.get('70成本-低')),
                cost_70_high=safe_float(latest.get('70成本-高')),
                concentration_70=safe_float(latest.get('70集中度')),
            )

            logger.info(f"[Chip Distribution] {stock_code} date={chip.date}: profit_ratio={chip.profit_ratio:.1%}, "
                       f"avg_cost={chip.avg_cost}, 90%_concentration={chip.concentration_90:.2%}, "
                       f"70%_concentration={chip.concentration_70:.2%}")
            return chip

        except Exception as e:
            logger.error(f"[API Error] Failed to get {stock_code} chip distribution: {e}")
            return None

    def get_enhanced_data(self, stock_code: str, days: int = 60) -> Dict[str, Any]:
        """
        Get enhanced data (historical K-line + realtime quote + chip distribution)

        Args:
            stock_code: Stock code
            days: Number of historical data days

        Returns:
            Dictionary containing all data
        """
        result = {
            'code': stock_code,
            'daily_data': None,
            'realtime_quote': None,
            'chip_distribution': None,
        }

        # Get daily data
        try:
            df = self.get_daily_data(stock_code, days=days)
            result['daily_data'] = df
        except Exception as e:
            logger.error(f"Failed to get {stock_code} daily data: {e}")

        # Get realtime quote
        result['realtime_quote'] = self.get_realtime_quote(stock_code)

        # Get chip distribution
        result['chip_distribution'] = self.get_chip_distribution(stock_code)

        return result

    def get_main_indices(self, region: str = "cn") -> Optional[List[Dict[str, Any]]]:
        """
        Get major index realtime quotes (Sina interface), only supports A-shares
        """
        if region != "cn":
            return None
        import akshare as ak

        # Major index code mapping
        indices_map = {
            'sh000001': 'Shanghai Composite Index',
            'sz399001': 'Shenzhen Component Index',
            'sz399006': 'ChiNext Index',
            'sh000688': 'STAR 50',
            'sh000016': 'SSE 50',
            'sh000300': 'CSI 300',
        }

        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            # Use akshare to get index quotes (Sina Finance interface)
            df = ak.stock_zh_index_spot_sina()

            results = []
            if df is not None and not df.empty:
                for code, name in indices_map.items():
                    # Find corresponding index
                    row = df[df['代码'] == code]
                    if row.empty:
                        # Try finding with prefix
                        row = df[df['代码'].str.contains(code)]

                    if not row.empty:
                        row = row.iloc[0]
                        current = safe_float(row.get('最新价', 0))
                        prev_close = safe_float(row.get('昨收', 0))
                        high = safe_float(row.get('最高', 0))
                        low = safe_float(row.get('最低', 0))

                        # Calculate amplitude
                        amplitude = 0.0
                        if prev_close > 0:
                            amplitude = (high - low) / prev_close * 100

                        results.append({
                            'code': code,
                            'name': name,
                            'current': current,
                            'change': safe_float(row.get('涨跌额', 0)),
                            'change_pct': safe_float(row.get('涨跌幅', 0)),
                            'open': safe_float(row.get('今开', 0)),
                            'high': high,
                            'low': low,
                            'prev_close': prev_close,
                            'volume': safe_float(row.get('成交量', 0)),
                            'amount': safe_float(row.get('成交额', 0)),
                            'amplitude': amplitude,
                        })
            return results

        except Exception as e:
            logger.error(f"[Akshare] Failed to get index quotes: {e}")
            return None

    def get_market_stats(self) -> Optional[Dict[str, Any]]:
        """
        Get market rise/fall statistics

        Data source priority:
        1. East Money interface (ak.stock_zh_a_spot_em)
        2. Sina interface (ak.stock_zh_a_spot)
        """
        import akshare as ak

        # Prefer East Money interface
        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ak.stock_zh_a_spot_em() fetching market statistics...")
            df = ak.stock_zh_a_spot_em()
            if df is not None and not df.empty:
                return self._calc_market_stats(df, change_col='涨跌幅', amount_col='成交额')
        except Exception as e:
            logger.warning(f"[Akshare] East Money interface failed to get market statistics: {e}, trying Sina interface")

        # After East Money failure, try Sina interface
        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ak.stock_zh_a_spot() fetching market statistics (Sina)...")
            df = ak.stock_zh_a_spot()
            if df is not None and not df.empty:
                change_col = None
                for col in ['change_percent', 'changepercent', '涨跌幅', 'trade_ratio']:
                    if col in df.columns:
                        change_col = col
                        break

                amount_col = None
                for col in ['amount', '成交额', 'trade_amount']:
                    if col in df.columns:
                        amount_col = col
                        break

                if change_col:
                    return self._calc_market_stats(df, change_col=change_col, amount_col=amount_col)
        except Exception as e:
            logger.error(f"[Akshare] Sina interface also failed to get market statistics: {e}")

        return None

    def _calc_market_stats(
        self,
        df: pd.DataFrame,
        change_col: str,
        amount_col: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Calculate rise/fall statistics from quote DataFrame."""
        if change_col not in df.columns:
            return None

        df[change_col] = pd.to_numeric(df[change_col], errors='coerce')
        stats = {
            'up_count': len(df[df[change_col] > 0]),
            'down_count': len(df[df[change_col] < 0]),
            'flat_count': len(df[df[change_col] == 0]),
            'limit_up_count': len(df[df[change_col] >= 9.9]),
            'limit_down_count': len(df[df[change_col] <= -9.9]),
            'total_amount': 0.0,
        }
        if amount_col and amount_col in df.columns:
            df[amount_col] = pd.to_numeric(df[amount_col], errors='coerce')
            stats['total_amount'] = df[amount_col].sum() / 1e8
        return stats

    def get_sector_rankings(self, n: int = 5) -> Optional[Tuple[List[Dict], List[Dict]]]:
        """
        Get sector rise/fall rankings

        Data source priority:
        1. East Money interface (ak.stock_board_industry_name_em)
        2. Sina interface (ak.stock_sector_spot)
        """
        import akshare as ak

        # Prefer East Money interface
        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ak.stock_board_industry_name_em() fetching sector rankings...")
            df = ak.stock_board_industry_name_em()
            if df is not None and not df.empty:
                change_col = '涨跌幅'
                if change_col in df.columns:
                    df[change_col] = pd.to_numeric(df[change_col], errors='coerce')
                    df = df.dropna(subset=[change_col])

                    # Top n gainers
                    top = df.nlargest(n, change_col)
                    top_sectors = [
                        {'name': row['板块名称'], 'change_pct': row[change_col]}
                        for _, row in top.iterrows()
                    ]

                    bottom = df.nsmallest(n, change_col)
                    bottom_sectors = [
                        {'name': row['板块名称'], 'change_pct': row[change_col]}
                        for _, row in bottom.iterrows()
                    ]

                    return top_sectors, bottom_sectors
        except Exception as e:
            logger.warning(f"[Akshare] East Money interface failed to get sector rankings: {e}, trying Sina interface")

        # After East Money failure, try Sina interface
        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ak.stock_sector_spot() fetching sector rankings (Sina)...")
            df = ak.stock_sector_spot(indicator='新浪行业')
            if df is None or df.empty:
                return None

            change_col = None
            for col in ['涨跌幅', 'change_pct', '涨幅']:
                if col in df.columns:
                    change_col = col
                    break

            name_col = None
            for col in ['板块', '板块名称', 'label', 'name']:
                if col in df.columns:
                    name_col = col
                    break

            if not change_col or not name_col:
                return None

            df[change_col] = pd.to_numeric(df[change_col], errors='coerce')
            df = df.dropna(subset=[change_col])
            top = df.nlargest(n, change_col)
            bottom = df.nsmallest(n, change_col)
            top_sectors = [
                {'name': str(row[name_col]), 'change_pct': float(row[change_col])}
                for _, row in top.iterrows()
            ]
            bottom_sectors = [
                {'name': str(row[name_col]), 'change_pct': float(row[change_col])}
                for _, row in bottom.iterrows()
            ]
            return top_sectors, bottom_sectors
        except Exception as e:
            logger.error(f"[Akshare] Sina interface also failed to get sector rankings: {e}")
            return None


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = AkshareFetcher()

    # Test regular stock
    print("=" * 50)
    print("Test regular stock data fetch")
    print("=" * 50)
    try:
        df = fetcher.get_daily_data('600519')  # Moutai
        print(f"[Stock] Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"[Stock] Fetch failed: {e}")

    # Test ETF fund
    print("\n" + "=" * 50)
    print("Test ETF fund data fetch")
    print("=" * 50)
    try:
        df = fetcher.get_daily_data('512400')  # Non-ferrous Metals Leader ETF
        print(f"[ETF] Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"[ETF] Fetch failed: {e}")

    # Test ETF realtime quote
    print("\n" + "=" * 50)
    print("Test ETF realtime quote fetch")
    print("=" * 50)
    try:
        quote = fetcher.get_realtime_quote('512880')  # Securities ETF
        if quote:
            print(f"[ETF Realtime] {quote.name}: price={quote.price}, change_pct={quote.change_pct}%")
        else:
            print("[ETF Realtime] No data retrieved")
    except Exception as e:
        print(f"[ETF Realtime] Fetch failed: {e}")

    # Test HK stock historical data
    print("\n" + "=" * 50)
    print("Test HK stock historical data fetch")
    print("=" * 50)
    try:
        df = fetcher.get_daily_data('00700')  # Tencent Holdings
        print(f"[HK Stock] Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"[HK Stock] Fetch failed: {e}")

    # Test HK stock realtime quote
    print("\n" + "=" * 50)
    print("Test HK stock realtime quote fetch")
    print("=" * 50)
    try:
        quote = fetcher.get_realtime_quote('00700')  # Tencent Holdings
        if quote:
            print(f"[HK Stock Realtime] {quote.name}: price={quote.price}, change_pct={quote.change_pct}%")
        else:
            print("[HK Stock Realtime] No data retrieved")
    except Exception as e:
        print(f"[HK Stock Realtime] Fetch failed: {e}")
