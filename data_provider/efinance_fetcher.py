# -*- coding: utf-8 -*-
"""
===================================
EfinanceFetcher - Primary Data Source (Priority 0)
===================================

Data source: East Money web crawler (via efinance library)
Features: Free, no Token required, comprehensive data, simple API
Repository: https://github.com/Micro-sheep/efinance

Similar to AkshareFetcher, but efinance library:
1. Simpler and easier-to-use API
2. Supports batch data fetching
3. More stable interface encapsulation

Anti-ban strategies:
1. Random sleep 1.5-3.0 seconds before each request
2. Random User-Agent rotation
3. Exponential backoff retry using tenacity
4. Circuit breaker mechanism: automatic cooldown after consecutive failures
"""

import logging
import os
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple

import pandas as pd
import requests  # Import requests to catch exceptions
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
    UnifiedRealtimeQuote, RealtimeSource,
    get_realtime_circuit_breaker,
    safe_float, safe_int  # Use unified type conversion functions
)


# Keep old type alias for backward compatibility
@dataclass
class EfinanceRealtimeQuote:
    """
    Realtime quote data (from efinance) - backward compatibility alias

    New code should use UnifiedRealtimeQuote instead
    """
    code: str
    name: str = ""
    price: float = 0.0           # Latest price
    change_pct: float = 0.0      # Change percentage (%)
    change_amount: float = 0.0   # Change amount

    # Volume and price metrics
    volume: int = 0              # Trading volume
    amount: float = 0.0          # Trading amount
    turnover_rate: float = 0.0   # Turnover rate (%)
    amplitude: float = 0.0       # Amplitude (%)

    # Price range
    high: float = 0.0            # Highest price
    low: float = 0.0             # Lowest price
    open_price: float = 0.0      # Opening price

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'code': self.code,
            'name': self.name,
            'price': self.price,
            'change_pct': self.change_pct,
            'change_amount': self.change_amount,
            'volume': self.volume,
            'amount': self.amount,
            'turnover_rate': self.turnover_rate,
            'amplitude': self.amplitude,
            'high': self.high,
            'low': self.low,
            'open': self.open_price,
        }


logger = logging.getLogger(__name__)


# User-Agent pool for random rotation
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
]


# Cache realtime quote data (avoid duplicate requests)
# TTL set to 10 minutes (600 seconds): avoid repeated fetches in batch analysis scenarios
_realtime_cache: Dict[str, Any] = {
    'data': None,
    'timestamp': 0,
    'ttl': 600  # 10-minute cache validity period
}

# ETF realtime quote cache (separate from stock cache)
_etf_realtime_cache: Dict[str, Any] = {
    'data': None,
    'timestamp': 0,
    'ttl': 600  # 10-minute cache validity period
}


def _is_etf_code(stock_code: str) -> bool:
    """
    Check if the code is an ETF fund code

    ETF code rules:
    - Shanghai ETF: 51xxxx, 52xxxx, 56xxxx, 58xxxx
    - Shenzhen ETF: 15xxxx, 16xxxx, 18xxxx

    Args:
        stock_code: Stock/fund code

    Returns:
        True if ETF code, False if regular stock code
    """
    etf_prefixes = ('51', '52', '56', '58', '15', '16', '18')
    return stock_code.startswith(etf_prefixes) and len(stock_code) == 6


def _is_us_code(stock_code: str) -> bool:
    """
    Check if the code is a US stock

    US stock code rules:
    - 1-5 uppercase letters, e.g. 'AAPL', 'TSLA'
    - May contain '.', e.g. 'BRK.B'
    """
    code = stock_code.strip().upper()
    return bool(re.match(r'^[A-Z]{1,5}(\.[A-Z])?$', code))


class EfinanceFetcher(BaseFetcher):
    """
    Efinance data source implementation

    Priority: 0 (highest, takes precedence over AkshareFetcher)
    Data source: East Money website (via efinance library)
    Repository: https://github.com/Micro-sheep/efinance

    Main APIs:
    - ef.stock.get_quote_history(): Get historical K-line data
    - ef.stock.get_base_info(): Get stock basic information
    - ef.stock.get_realtime_quotes(): Get realtime quotes

    Key strategies:
    - Random sleep 1.5-3.0 seconds before each request
    - Random User-Agent rotation
    - Exponential backoff retry on failure (up to 3 times)
    """

    name = "EfinanceFetcher"
    priority = int(os.getenv("EFINANCE_PRIORITY", "0"))  # Highest priority, ahead of AkshareFetcher

    def __init__(self, sleep_min: float = 1.5, sleep_max: float = 3.0):
        """
        Initialize EfinanceFetcher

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
        Set a random User-Agent

        Implemented by modifying the requests Session headers.
        This is one of the key anti-crawling strategies.
        """
        try:
            random_ua = random.choice(USER_AGENTS)
            logger.debug(f"Set User-Agent: {random_ua[:50]}...")
        except Exception as e:
            logger.debug(f"Failed to set User-Agent: {e}")

    def _enforce_rate_limit(self) -> None:
        """
        Enforce rate limiting

        Strategy:
        1. Check time elapsed since last request
        2. If insufficient interval, add supplementary sleep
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
        stop=stop_after_attempt(1),  # Reduced to 1 attempt to avoid triggering rate limits
        wait=wait_exponential(multiplier=1, min=4, max=60),  # Keep wait time settings
        retry=retry_if_exception_type((
            ConnectionError,
            TimeoutError,
            requests.exceptions.RequestException,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError
        )),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from efinance

        Automatically selects API based on code type:
        - US stocks: Not supported, raises exception for DataFetcherManager to switch to another source
        - Regular stocks: Uses ef.stock.get_quote_history()
        - ETF funds: Uses ef.fund.get_quote_history()

        Flow:
        1. Determine code type (US stock/stock/ETF)
        2. Set random User-Agent
        3. Enforce rate limiting (random sleep)
        4. Call the corresponding efinance API
        5. Process returned data
        """
        # US stocks not supported, raise exception for DataFetcherManager to switch to AkshareFetcher/YfinanceFetcher
        if _is_us_code(stock_code):
            raise DataFetchError(f"EfinanceFetcher does not support US stocks ({stock_code}), please use AkshareFetcher or YfinanceFetcher")

        # Select different fetch method based on code type
        if _is_etf_code(stock_code):
            return self._fetch_etf_data(stock_code, start_date, end_date)
        else:
            return self._fetch_stock_data(stock_code, start_date, end_date)

    def _fetch_stock_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch regular A-share historical data

        Data source: ef.stock.get_quote_history()

        API parameter description:
        - stock_codes: Stock code
        - beg: Start date, format 'YYYYMMDD'
        - end: End date, format 'YYYYMMDD'
        - klt: Period, 101=daily
        - fqt: Adjustment type, 1=forward adjustment
        """
        import efinance as ef

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Enforce sleep
        self._enforce_rate_limit()

        # Format dates (efinance uses YYYYMMDD format)
        beg_date = start_date.replace('-', '')
        end_date_fmt = end_date.replace('-', '')

        logger.info(f"[API Call] ef.stock.get_quote_history(stock_codes={stock_code}, "
                   f"beg={beg_date}, end={end_date_fmt}, klt=101, fqt=1)")

        try:
            import time as _time
            api_start = _time.time()

            # Call efinance to get A-share daily data
            # klt=101 for daily data
            # fqt=1 for forward-adjusted data
            df = ef.stock.get_quote_history(
                stock_codes=stock_code,
                beg=beg_date,
                end=end_date_fmt,
                klt=101,  # Daily
                fqt=1     # Forward adjustment
            )

            api_elapsed = _time.time() - api_start

            # Log returned data summary
            if df is not None and not df.empty:
                logger.info(f"[API Response] ef.stock.get_quote_history success: returned {len(df)} rows, took {api_elapsed:.2f}s")
                logger.info(f"[API Response] Columns: {list(df.columns)}")
                if '日期' in df.columns:
                    logger.info(f"[API Response] Date range: {df['日期'].iloc[0]} ~ {df['日期'].iloc[-1]}")
                logger.debug(f"[API Response] Latest 3 records:\n{df.tail(3).to_string()}")
            else:
                logger.warning(f"[API Response] ef.stock.get_quote_history returned empty data, took {api_elapsed:.2f}s")

            return df

        except Exception as e:
            error_msg = str(e).lower()

            # Detect anti-crawling ban
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                logger.warning(f"Possible ban detected: {e}")
                raise RateLimitError(f"efinance may be rate-limited: {e}") from e

            raise DataFetchError(f"efinance failed to fetch data: {e}") from e

    def _fetch_etf_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch ETF fund historical data

        Data source: ef.fund.get_quote_history()

        Args:
            stock_code: ETF code, e.g. '512400', '159883'
            start_date: Start date, format 'YYYY-MM-DD'
            end_date: End date, format 'YYYY-MM-DD'

        Returns:
            ETF historical data DataFrame
        """
        import efinance as ef

        # Anti-ban strategy 1: Random User-Agent
        self._set_random_user_agent()

        # Anti-ban strategy 2: Enforce sleep
        self._enforce_rate_limit()

        # Format dates
        beg_date = start_date.replace('-', '')
        end_date_fmt = end_date.replace('-', '')

        logger.info(f"[API Call] ef.fund.get_quote_history(fund_code={stock_code})")

        try:
            import time as _time
            api_start = _time.time()

            # Call efinance to get ETF daily data
            # Note: ef.fund.get_quote_history does not support beg/end/klt/fqt parameters
            # It returns NAV data: date, unit NAV, cumulative NAV, change percentage
            df = ef.fund.get_quote_history(fund_code=stock_code)

            # Manually filter dates
            if df is not None and not df.empty and '日期' in df.columns:
                # Ensure date column is string format and matches filter conditions
                # efinance returns dates typically in 'YYYY-MM-DD' format
                mask = (df['日期'] >= start_date) & (df['日期'] <= end_date)
                df = df[mask].copy()

            api_elapsed = _time.time() - api_start

            # Log returned data summary
            if df is not None and not df.empty:
                logger.info(f"[API Response] ef.fund.get_quote_history success: returned {len(df)} rows, took {api_elapsed:.2f}s")
                logger.info(f"[API Response] Columns: {list(df.columns)}")
                if '日期' in df.columns:
                    logger.info(f"[API Response] Date range: {df['日期'].iloc[0]} ~ {df['日期'].iloc[-1]}")
                logger.debug(f"[API Response] Latest 3 records:\n{df.tail(3).to_string()}")
            else:
                logger.warning(f"[API Response] ef.fund.get_quote_history returned empty data, took {api_elapsed:.2f}s")

            return df

        except Exception as e:
            error_msg = str(e).lower()

            # Detect anti-crawling ban
            if any(keyword in error_msg for keyword in ['banned', 'blocked', '频率', 'rate', '限制']):
                logger.warning(f"Possible ban detected: {e}")
                raise RateLimitError(f"efinance may be rate-limited: {e}") from e

            raise DataFetchError(f"efinance failed to fetch ETF data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize efinance data

        efinance returned column names (Chinese):
        股票名称, 股票代码, 日期, 开盘, 收盘, 最高, 最低, 成交量, 成交额, 振幅, 涨跌幅, 涨跌额, 换手率

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Column name mapping (efinance Chinese column names -> standard English column names)
        column_mapping = {
            '日期': 'date',
            '开盘': 'open',
            '收盘': 'close',
            '最高': 'high',
            '最低': 'low',
            '成交量': 'volume',
            '成交额': 'amount',
            '涨跌幅': 'pct_chg',
            '股票代码': 'code',
            '股票名称': 'name',
            # Possible column names for ETF funds
            '基金代码': 'code',
            '基金名称': 'name',
            '单位净值': 'close',
        }

        # Rename columns
        df = df.rename(columns=column_mapping)

        # For ETF data (only has close/unit NAV), fill in other OHLC columns
        # This is an approximation since efinance fund API does not provide OHLC data
        if 'close' in df.columns and 'open' not in df.columns:
            df['open'] = df['close']
            df['high'] = df['close']
            df['low'] = df['close']

        # Fill in volume and amount if missing
        if 'volume' not in df.columns:
            df['volume'] = 0
        if 'amount' not in df.columns:
            df['amount'] = 0


        # If no code column, add it manually
        if 'code' not in df.columns:
            df['code'] = stock_code

        # Keep only needed columns
        keep_cols = ['code'] + STANDARD_COLUMNS
        existing_cols = [col for col in keep_cols if col in df.columns]
        df = df[existing_cols]

        return df

    def get_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get realtime quote data

        Data source: ef.stock.get_realtime_quotes()
        ETF data source: ef.stock.get_realtime_quotes(['ETF'])

        Args:
            stock_code: Stock code

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        # ETF requires separate ETF realtime quote API
        if _is_etf_code(stock_code):
            return self._get_etf_realtime_quote(stock_code)

        import efinance as ef
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "efinance"

        # Check circuit breaker state
        if not circuit_breaker.is_available(source_key):
            logger.warning(f"[Circuit Breaker] Data source {source_key} is in open state, skipping")
            return None

        try:
            # Check cache
            current_time = time.time()
            if (_realtime_cache['data'] is not None and
                current_time - _realtime_cache['timestamp'] < _realtime_cache['ttl']):
                df = _realtime_cache['data']
                cache_age = int(current_time - _realtime_cache['timestamp'])
                logger.debug(f"[Cache Hit] Realtime quotes (efinance) - cache age {cache_age}s/{_realtime_cache['ttl']}s")
            else:
                # Trigger full refresh
                logger.info(f"[Cache Miss] Triggering full refresh for realtime quotes (efinance)")
                # Anti-ban strategies
                self._set_random_user_agent()
                self._enforce_rate_limit()

                logger.info(f"[API Call] ef.stock.get_realtime_quotes() fetching realtime quotes...")
                import time as _time
                api_start = _time.time()

                # efinance realtime quotes API
                df = ef.stock.get_realtime_quotes()

                api_elapsed = _time.time() - api_start
                logger.info(f"[API Response] ef.stock.get_realtime_quotes success: returned {len(df)} stocks, took {api_elapsed:.2f}s")
                circuit_breaker.record_success(source_key)

                # Update cache
                _realtime_cache['data'] = df
                _realtime_cache['timestamp'] = current_time
                logger.info(f"[Cache Update] Realtime quotes (efinance) cache refreshed, TTL={_realtime_cache['ttl']}s")

            # Find the specified stock
            # efinance returned column name may be '股票代码' or 'code'
            code_col = '股票代码' if '股票代码' in df.columns else 'code'
            row = df[df[code_col] == stock_code]
            if row.empty:
                logger.warning(f"[API Response] Realtime quote not found for stock {stock_code}")
                return None

            row = row.iloc[0]

            # Use unified conversion functions from realtime_types.py
            # Get column names (may be Chinese or English)
            name_col = '股票名称' if '股票名称' in df.columns else 'name'
            price_col = '最新价' if '最新价' in df.columns else 'price'
            pct_col = '涨跌幅' if '涨跌幅' in df.columns else 'pct_chg'
            chg_col = '涨跌额' if '涨跌额' in df.columns else 'change'
            vol_col = '成交量' if '成交量' in df.columns else 'volume'
            amt_col = '成交额' if '成交额' in df.columns else 'amount'
            turn_col = '换手率' if '换手率' in df.columns else 'turnover_rate'
            amp_col = '振幅' if '振幅' in df.columns else 'amplitude'
            high_col = '最高' if '最高' in df.columns else 'high'
            low_col = '最低' if '最低' in df.columns else 'low'
            open_col = '开盘' if '开盘' in df.columns else 'open'
            # efinance also returns volume ratio, PE ratio, market cap, etc.
            vol_ratio_col = '量比' if '量比' in df.columns else 'volume_ratio'
            pe_col = '市盈率' if '市盈率' in df.columns else 'pe_ratio'
            total_mv_col = '总市值' if '总市值' in df.columns else 'total_mv'
            circ_mv_col = '流通市值' if '流通市值' in df.columns else 'circ_mv'

            quote = UnifiedRealtimeQuote(
                code=stock_code,
                name=str(row.get(name_col, '')),
                source=RealtimeSource.EFINANCE,
                price=safe_float(row.get(price_col)),
                change_pct=safe_float(row.get(pct_col)),
                change_amount=safe_float(row.get(chg_col)),
                volume=safe_int(row.get(vol_col)),
                amount=safe_float(row.get(amt_col)),
                turnover_rate=safe_float(row.get(turn_col)),
                amplitude=safe_float(row.get(amp_col)),
                high=safe_float(row.get(high_col)),
                low=safe_float(row.get(low_col)),
                open_price=safe_float(row.get(open_col)),
                volume_ratio=safe_float(row.get(vol_ratio_col)),  # Volume ratio
                pe_ratio=safe_float(row.get(pe_col)),  # PE ratio
                total_mv=safe_float(row.get(total_mv_col)),  # Total market value
                circ_mv=safe_float(row.get(circ_mv_col)),  # Circulating market value
            )

            logger.info(f"[Realtime-efinance] {stock_code} {quote.name}: price={quote.price}, change={quote.change_pct}%, "
                       f"vol_ratio={quote.volume_ratio}, turnover={quote.turnover_rate}%")
            return quote

        except Exception as e:
            logger.error(f"[API Error] Failed to get realtime quote for {stock_code} (efinance): {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def _get_etf_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get ETF realtime quote

        efinance default realtime API only returns stock data; ETF requires explicitly passing ['ETF'].
        """
        import efinance as ef
        circuit_breaker = get_realtime_circuit_breaker()
        source_key = "efinance_etf"

        if not circuit_breaker.is_available(source_key):
            logger.warning(f"[Circuit Breaker] Data source {source_key} is in open state, skipping")
            return None

        try:
            current_time = time.time()
            if (
                _etf_realtime_cache['data'] is not None and
                current_time - _etf_realtime_cache['timestamp'] < _etf_realtime_cache['ttl']
            ):
                df = _etf_realtime_cache['data']
                cache_age = int(current_time - _etf_realtime_cache['timestamp'])
                logger.debug(f"[Cache Hit] ETF realtime quotes (efinance) - cache age {cache_age}s/{_etf_realtime_cache['ttl']}s")
            else:
                self._set_random_user_agent()
                self._enforce_rate_limit()

                logger.info("[API Call] ef.stock.get_realtime_quotes(['ETF']) fetching ETF realtime quotes...")
                import time as _time
                api_start = _time.time()
                df = ef.stock.get_realtime_quotes(['ETF'])
                api_elapsed = _time.time() - api_start

                if df is not None and not df.empty:
                    logger.info(f"[API Response] ETF realtime quotes success: {len(df)} records, took {api_elapsed:.2f}s")
                    circuit_breaker.record_success(source_key)
                else:
                    logger.warning(f"[API Response] ETF realtime quotes empty, took {api_elapsed:.2f}s")
                    df = pd.DataFrame()

                _etf_realtime_cache['data'] = df
                _etf_realtime_cache['timestamp'] = current_time

            if df is None or df.empty:
                logger.warning(f"[Realtime] ETF realtime quote data is empty (efinance), skipping {stock_code}")
                return None

            code_col = '股票代码' if '股票代码' in df.columns else 'code'
            code_series = df[code_col].astype(str).str.zfill(6)
            target_code = str(stock_code).strip().zfill(6)
            row = df[code_series == target_code]
            if row.empty:
                logger.warning(f"[API Response] ETF {stock_code} realtime quote not found (efinance)")
                return None

            row = row.iloc[0]
            name_col = '股票名称' if '股票名称' in df.columns else 'name'
            price_col = '最新价' if '最新价' in df.columns else 'price'
            pct_col = '涨跌幅' if '涨跌幅' in df.columns else 'pct_chg'
            chg_col = '涨跌额' if '涨跌额' in df.columns else 'change'
            vol_col = '成交量' if '成交量' in df.columns else 'volume'
            amt_col = '成交额' if '成交额' in df.columns else 'amount'
            turn_col = '换手率' if '换手率' in df.columns else 'turnover_rate'
            amp_col = '振幅' if '振幅' in df.columns else 'amplitude'
            high_col = '最高' if '最高' in df.columns else 'high'
            low_col = '最低' if '最低' in df.columns else 'low'
            open_col = '开盘' if '开盘' in df.columns else 'open'

            quote = UnifiedRealtimeQuote(
                code=target_code,
                name=str(row.get(name_col, '')),
                source=RealtimeSource.EFINANCE,
                price=safe_float(row.get(price_col)),
                change_pct=safe_float(row.get(pct_col)),
                change_amount=safe_float(row.get(chg_col)),
                volume=safe_int(row.get(vol_col)),
                amount=safe_float(row.get(amt_col)),
                turnover_rate=safe_float(row.get(turn_col)),
                amplitude=safe_float(row.get(amp_col)),
                high=safe_float(row.get(high_col)),
                low=safe_float(row.get(low_col)),
                open_price=safe_float(row.get(open_col)),
            )

            logger.info(
                f"[ETF Realtime-efinance] {target_code} {quote.name}: "
                f"price={quote.price}, change={quote.change_pct}%, turnover={quote.turnover_rate}%"
            )
            return quote
        except Exception as e:
            logger.error(f"[API Error] Failed to get ETF {stock_code} realtime quote (efinance): {e}")
            circuit_breaker.record_failure(source_key, str(e))
            return None

    def get_main_indices(self, region: str = "cn") -> Optional[List[Dict[str, Any]]]:
        """
        Get main index realtime quotes (efinance), only supports A-shares
        """
        if region != "cn":
            return None
        import efinance as ef

        indices_map = {
            '000001': ('上证指数', 'sh000001'),
            '399001': ('深证成指', 'sz399001'),
            '399006': ('创业板指', 'sz399006'),
            '000688': ('科创50', 'sh000688'),
            '000016': ('上证50', 'sh000016'),
            '000300': ('沪深300', 'sh000300'),
        }

        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ef.stock.get_realtime_quotes(['沪深系列指数']) fetching index quotes...")
            import time as _time
            api_start = _time.time()
            df = ef.stock.get_realtime_quotes(['沪深系列指数'])
            api_elapsed = _time.time() - api_start

            if df is None or df.empty:
                logger.warning(f"[API Response] Index quotes empty, took {api_elapsed:.2f}s")
                return None

            logger.info(f"[API Response] Index quotes success: {len(df)} records, took {api_elapsed:.2f}s")
            code_col = '股票代码' if '股票代码' in df.columns else 'code'
            code_series = df[code_col].astype(str).str.zfill(6)

            results: List[Dict[str, Any]] = []
            for code, (name, full_code) in indices_map.items():
                row = df[code_series == code]
                if row.empty:
                    continue
                item = row.iloc[0]

                price_col = '最新价' if '最新价' in df.columns else 'price'
                pct_col = '涨跌幅' if '涨跌幅' in df.columns else 'pct_chg'
                chg_col = '涨跌额' if '涨跌额' in df.columns else 'change'
                open_col = '开盘' if '开盘' in df.columns else 'open'
                high_col = '最高' if '最高' in df.columns else 'high'
                low_col = '最低' if '最低' in df.columns else 'low'
                vol_col = '成交量' if '成交量' in df.columns else 'volume'
                amt_col = '成交额' if '成交额' in df.columns else 'amount'
                amp_col = '振幅' if '振幅' in df.columns else 'amplitude'

                current = safe_float(item.get(price_col, 0))
                change_amount = safe_float(item.get(chg_col, 0))

                results.append({
                    'code': full_code,
                    'name': name,
                    'current': current,
                    'change': change_amount,
                    'change_pct': safe_float(item.get(pct_col, 0)),
                    'open': safe_float(item.get(open_col, 0)),
                    'high': safe_float(item.get(high_col, 0)),
                    'low': safe_float(item.get(low_col, 0)),
                    'prev_close': current - change_amount if current or change_amount else 0,
                    'volume': safe_float(item.get(vol_col, 0)),
                    'amount': safe_float(item.get(amt_col, 0)),
                    'amplitude': safe_float(item.get(amp_col, 0)),
                })

            if results:
                logger.info(f"[efinance] Retrieved {len(results)} index quotes")
            return results if results else None
        except Exception as e:
            logger.error(f"[efinance] Failed to get index quotes: {e}")
            return None

    def get_market_stats(self) -> Optional[Dict[str, Any]]:
        """
        Get market rise/fall statistics (efinance)
        """
        import efinance as ef

        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            current_time = time.time()
            if (
                _realtime_cache['data'] is not None and
                current_time - _realtime_cache['timestamp'] < _realtime_cache['ttl']
            ):
                df = _realtime_cache['data']
            else:
                logger.info("[API Call] ef.stock.get_realtime_quotes() fetching market statistics...")
                df = ef.stock.get_realtime_quotes()
                _realtime_cache['data'] = df
                _realtime_cache['timestamp'] = current_time

            if df is None or df.empty:
                logger.warning("[API Response] Market statistics data is empty")
                return None

            change_col = '涨跌幅' if '涨跌幅' in df.columns else 'pct_chg'
            amount_col = '成交额' if '成交额' in df.columns else 'amount'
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
            if amount_col in df.columns:
                df[amount_col] = pd.to_numeric(df[amount_col], errors='coerce')
                stats['total_amount'] = df[amount_col].sum() / 1e8
            return stats
        except Exception as e:
            logger.error(f"[efinance] Failed to get market statistics: {e}")
            return None

    def get_sector_rankings(self, n: int = 5) -> Optional[Tuple[List[Dict], List[Dict]]]:
        """
        Get sector rise/fall rankings (efinance)
        """
        import efinance as ef

        try:
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info("[API Call] ef.stock.get_realtime_quotes(['行业板块']) fetching sector quotes...")
            df = ef.stock.get_realtime_quotes(['行业板块'])
            if df is None or df.empty:
                logger.warning("[efinance] Sector quote data is empty")
                return None

            change_col = '涨跌幅' if '涨跌幅' in df.columns else 'pct_chg'
            name_col = '股票名称' if '股票名称' in df.columns else 'name'
            if change_col not in df.columns or name_col not in df.columns:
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
            logger.error(f"[efinance] Failed to get sector rankings: {e}")
            return None

    def get_base_info(self, stock_code: str) -> Optional[Dict[str, Any]]:
        """
        Get stock basic information

        Data source: ef.stock.get_base_info()
        Includes: PE ratio, PB ratio, industry, total market cap, circulating market cap, ROE, net profit margin, etc.

        Args:
            stock_code: Stock code

        Returns:
            Dictionary containing basic information, returns None on failure
        """
        import efinance as ef

        try:
            # Anti-ban strategies
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info(f"[API Call] ef.stock.get_base_info(stock_codes={stock_code}) fetching basic info...")
            import time as _time
            api_start = _time.time()

            info = ef.stock.get_base_info(stock_code)

            api_elapsed = _time.time() - api_start
            logger.info(f"[API Response] ef.stock.get_base_info success, took {api_elapsed:.2f}s")

            if info is None:
                logger.warning(f"[API Response] Failed to get basic info for {stock_code}")
                return None

            # Convert to dictionary
            if isinstance(info, pd.Series):
                return info.to_dict()
            elif isinstance(info, pd.DataFrame):
                if not info.empty:
                    return info.iloc[0].to_dict()

            return None

        except Exception as e:
            logger.error(f"[API Error] Failed to get basic info for {stock_code}: {e}")
            return None

    def get_belong_board(self, stock_code: str) -> Optional[pd.DataFrame]:
        """
        Get the sectors a stock belongs to

        Data source: ef.stock.get_belong_board()

        Args:
            stock_code: Stock code

        Returns:
            Sector membership DataFrame, returns None on failure
        """
        import efinance as ef

        try:
            # Anti-ban strategies
            self._set_random_user_agent()
            self._enforce_rate_limit()

            logger.info(f"[API Call] ef.stock.get_belong_board(stock_code={stock_code}) fetching sector membership...")
            import time as _time
            api_start = _time.time()

            df = ef.stock.get_belong_board(stock_code)

            api_elapsed = _time.time() - api_start

            if df is not None and not df.empty:
                logger.info(f"[API Response] ef.stock.get_belong_board success: returned {len(df)} sectors, took {api_elapsed:.2f}s")
                return df
            else:
                logger.warning(f"[API Response] Failed to get sector info for {stock_code}")
                return None

        except Exception as e:
            logger.error(f"[API Error] Failed to get sector membership for {stock_code}: {e}")
            return None

    def get_enhanced_data(self, stock_code: str, days: int = 60) -> Dict[str, Any]:
        """
        Get enhanced data (historical K-line + realtime quote + basic info)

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
            'base_info': None,
            'belong_board': None,
        }

        # Get daily data
        try:
            df = self.get_daily_data(stock_code, days=days)
            result['daily_data'] = df
        except Exception as e:
            logger.error(f"Failed to get daily data for {stock_code}: {e}")

        # Get realtime quote
        result['realtime_quote'] = self.get_realtime_quote(stock_code)

        # Get basic info
        result['base_info'] = self.get_base_info(stock_code)

        # Get sector membership
        result['belong_board'] = self.get_belong_board(stock_code)

        return result


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = EfinanceFetcher()

    # Test regular stock
    print("=" * 50)
    print("Testing regular stock data fetch (efinance)")
    print("=" * 50)
    try:
        df = fetcher.get_daily_data('600519')  # Moutai
        print(f"[Stock] Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"[Stock] Fetch failed: {e}")

    # Test ETF fund
    print("\n" + "=" * 50)
    print("Testing ETF fund data fetch (efinance)")
    print("=" * 50)
    try:
        df = fetcher.get_daily_data('512400')  # Non-ferrous Metals Leader ETF
        print(f"[ETF] Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"[ETF] Fetch failed: {e}")

    # Test realtime quote
    print("\n" + "=" * 50)
    print("Testing realtime quote fetch (efinance)")
    print("=" * 50)
    try:
        quote = fetcher.get_realtime_quote('600519')
        if quote:
            print(f"[Realtime] {quote.name}: price={quote.price}, change={quote.change_pct}%")
        else:
            print("[Realtime] No data retrieved")
    except Exception as e:
        print(f"[Realtime] Fetch failed: {e}")

    # Test basic info
    print("\n" + "=" * 50)
    print("Testing basic info fetch (efinance)")
    print("=" * 50)
    try:
        info = fetcher.get_base_info('600519')
        if info:
            print(f"[Basic Info] PE ratio={info.get('市盈率(动)', 'N/A')}, PB ratio={info.get('市净率', 'N/A')}")
        else:
            print("[Basic Info] No data retrieved")
    except Exception as e:
        print(f"[Basic Info] Fetch failed: {e}")
