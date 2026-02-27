# -*- coding: utf-8 -*-
"""
===================================
TushareFetcher - Backup Data Source 1 (Priority 2)
===================================

Data source: Tushare Pro API
Features: Requires Token, has request quota limits
Advantages: High data quality, stable API

Rate limiting strategy:
1. Implement "per-minute call counter"
2. When free quota (80 calls/min) exceeded, force sleep until next minute
3. Exponential backoff retry using tenacity
"""

import json as _json
import logging
import re
import time
from datetime import datetime
from typing import Optional, Tuple, List, Dict, Any

import pandas as pd
import requests
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

from .base import BaseFetcher, DataFetchError, RateLimitError, STANDARD_COLUMNS
from .realtime_types import UnifiedRealtimeQuote
from src.config import get_config
import os

logger = logging.getLogger(__name__)


# ETF code prefixes by exchange
# Shanghai: 51xxxx, 52xxxx, 56xxxx, 58xxxx
# Shenzhen: 15xxxx, 16xxxx, 18xxxx
_ETF_SH_PREFIXES = ('51', '52', '56', '58')
_ETF_SZ_PREFIXES = ('15', '16', '18')
_ETF_ALL_PREFIXES = _ETF_SH_PREFIXES + _ETF_SZ_PREFIXES


def _is_etf_code(stock_code: str) -> bool:
    """
    Check if the code is an ETF fund code.

    ETF code ranges:
    - Shanghai ETF: 51xxxx, 52xxxx, 56xxxx, 58xxxx
    - Shenzhen ETF: 15xxxx, 16xxxx, 18xxxx
    """
    code = stock_code.strip().split('.')[0]
    return code.startswith(_ETF_ALL_PREFIXES) and len(code) == 6


def _is_us_code(stock_code: str) -> bool:
    """
    Check if the code is a US stock

    US stock code rules:
    - 1-5 uppercase letters, e.g. 'AAPL', 'TSLA'
    - May contain '.', e.g. 'BRK.B'
    """
    code = stock_code.strip().upper()
    return bool(re.match(r'^[A-Z]{1,5}(\.[A-Z])?$', code))


class TushareFetcher(BaseFetcher):
    """
    Tushare Pro data source implementation

    Priority: 2
    Data source: Tushare Pro API

    Key strategies:
    - Per-minute call counter to prevent quota exceeded
    - Force wait when exceeding 80 calls/minute
    - Exponential backoff retry on failure

    Quota info (Tushare free users):
    - Max 80 requests per minute
    - Max 500 requests per day
    """

    name = "TushareFetcher"
    priority = int(os.getenv("TUSHARE_PRIORITY", "2"))  # Default priority, dynamically adjusted in __init__ based on config

    def __init__(self, rate_limit_per_minute: int = 80):
        """
        Initialize TushareFetcher

        Args:
            rate_limit_per_minute: Max requests per minute (default 80, Tushare free quota)
        """
        self.rate_limit_per_minute = rate_limit_per_minute
        self._call_count = 0  # Call count within current minute
        self._minute_start: Optional[float] = None  # Current counting period start time
        self._api: Optional[object] = None  # Tushare API instance

        # Try to initialize API
        self._init_api()

        # Dynamically adjust priority based on API initialization result
        self.priority = self._determine_priority()

    def _init_api(self) -> None:
        """
        Initialize Tushare API

        If Token is not configured, this data source will be unavailable
        """
        config = get_config()

        if not config.tushare_token:
            logger.warning("Tushare Token not configured, this data source is unavailable")
            return

        try:
            import tushare as ts

            # Set Token
            ts.set_token(config.tushare_token)

            # Get API instance
            self._api = ts.pro_api()

            # Fix: tushare SDK 1.4.x hardcodes api.waditu.com/dataapi which may
            # be unavailable (503). Monkey-patch the query method to use the
            # official api.tushare.pro endpoint which posts to root URL.
            self._patch_api_endpoint(config.tushare_token)

            logger.info("Tushare API initialized successfully")

        except Exception as e:
            logger.error(f"Tushare API initialization failed: {e}")
            self._api = None

    def _patch_api_endpoint(self, token: str) -> None:
        """
        Patch tushare SDK to use the official api.tushare.pro endpoint.

        The SDK (v1.4.x) hardcodes http://api.waditu.com/dataapi and appends
        /{api_name} to the URL. That endpoint may return 503, causing silent
        empty-DataFrame failures. This method replaces the query method to
        POST directly to http://api.tushare.pro (root URL, no path suffix).
        """
        import types

        TUSHARE_API_URL = "http://api.tushare.pro"
        _token = token
        _timeout = getattr(self._api, '_DataApi__timeout', 30)

        def patched_query(self_api, api_name, fields='', **kwargs):
            req_params = {
                'api_name': api_name,
                'token': _token,
                'params': kwargs,
                'fields': fields,
            }
            res = requests.post(TUSHARE_API_URL, json=req_params, timeout=_timeout)
            if res.status_code != 200:
                raise Exception(f"Tushare API HTTP {res.status_code}")
            result = _json.loads(res.text)
            if result['code'] != 0:
                raise Exception(result['msg'])
            data = result['data']
            columns = data['fields']
            items = data['items']
            return pd.DataFrame(items, columns=columns)

        self._api.query = types.MethodType(patched_query, self._api)
        logger.debug(f"Tushare API endpoint patched to {TUSHARE_API_URL}")

    def _determine_priority(self) -> int:
        """
        Determine priority based on Token configuration and API initialization status

        Strategy:
        - Token configured and API initialized successfully: Priority -1 (absolute highest, above efinance)
        - Other cases: Priority 2 (default)

        Returns:
            Priority number (0=highest, larger number = lower priority)
        """
        config = get_config()

        if config.tushare_token and self._api is not None:
            # Token configured and API initialized successfully, promote to highest priority
            logger.info("Detected TUSHARE_TOKEN and API initialized successfully, Tushare data source priority promoted to highest (Priority -1)")
            return -1

        # Token not configured or API initialization failed, keep default priority
        return 2

    def is_available(self) -> bool:
        """
        Check if the data source is available

        Returns:
            True if available, False if unavailable
        """
        return self._api is not None

    def _check_rate_limit(self) -> None:
        """
        Check and enforce rate limiting

        Rate limiting strategy:
        1. Check if a new minute has started
        2. If so, reset the counter
        3. If current minute call count exceeds limit, force sleep
        """
        current_time = time.time()

        # Check if counter needs to be reset (new minute)
        if self._minute_start is None:
            self._minute_start = current_time
            self._call_count = 0
        elif current_time - self._minute_start >= 60:
            # A minute has passed, reset counter
            self._minute_start = current_time
            self._call_count = 0
            logger.debug("Rate limit counter reset")

        # Check if quota exceeded
        if self._call_count >= self.rate_limit_per_minute:
            # Calculate time to wait (until next minute)
            elapsed = current_time - self._minute_start
            sleep_time = max(0, 60 - elapsed) + 1  # +1 second buffer

            logger.warning(
                f"Tushare rate limit reached ({self._call_count}/{self.rate_limit_per_minute} calls/min), "
                f"waiting {sleep_time:.1f} seconds..."
            )

            time.sleep(sleep_time)

            # Reset counter
            self._minute_start = time.time()
            self._call_count = 0

        # Increment call count
        self._call_count += 1
        logger.debug(f"Tushare current minute call count: {self._call_count}/{self.rate_limit_per_minute}")

    def _convert_stock_code(self, stock_code: str) -> str:
        """
        Convert stock code to Tushare format

        Tushare required format:
        - Shanghai stocks: 600519.SH
        - Shenzhen stocks: 000001.SZ
        - Shanghai ETF: 510050.SH, 563230.SH
        - Shenzhen ETF: 159919.SZ

        Args:
            stock_code: Raw code, e.g. '600519', '000001', '563230'

        Returns:
            Tushare format code, e.g. '600519.SH', '000001.SZ', '563230.SH'
        """
        code = stock_code.strip()

        # Already has suffix
        if '.' in code:
            return code.upper()

        # ETF: determine exchange by prefix
        if code.startswith(_ETF_SH_PREFIXES) and len(code) == 6:
            return f"{code}.SH"
        if code.startswith(_ETF_SZ_PREFIXES) and len(code) == 6:
            return f"{code}.SZ"

        # Regular stocks
        # Shanghai: 600xxx, 601xxx, 603xxx, 688xxx (STAR Market)
        # Shenzhen: 000xxx, 002xxx, 300xxx (ChiNext)
        if code.startswith(('600', '601', '603', '688')):
            return f"{code}.SH"
        elif code.startswith(('000', '002', '300')):
            return f"{code}.SZ"
        else:
            logger.warning(f"Cannot determine market for stock {code}, defaulting to Shenzhen")
            return f"{code}.SZ"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from Tushare

        Selects different API based on code type:
        - Regular stocks: daily()
        - ETF funds: fund_daily()

        Flow:
        1. Check if API is available
        2. Check if US stock (not supported)
        3. Execute rate limit check
        4. Convert stock code format
        5. Select and call API based on code type
        """
        if self._api is None:
            raise DataFetchError("Tushare API not initialized, please check Token configuration")

        # US stocks not supported
        if _is_us_code(stock_code):
            raise DataFetchError(f"TushareFetcher does not support US stocks ({stock_code}), please use AkshareFetcher or YfinanceFetcher")

        # Rate-limit check
        self._check_rate_limit()

        # Convert code format
        ts_code = self._convert_stock_code(stock_code)

        # Convert date format (Tushare requires YYYYMMDD)
        ts_start = start_date.replace('-', '')
        ts_end = end_date.replace('-', '')

        is_etf = _is_etf_code(stock_code)
        api_name = "fund_daily" if is_etf else "daily"
        logger.debug(f"Calling Tushare {api_name}({ts_code}, {ts_start}, {ts_end})")

        try:
            if is_etf:
                # ETF uses fund_daily interface
                df = self._api.fund_daily(
                    ts_code=ts_code,
                    start_date=ts_start,
                    end_date=ts_end,
                )
            else:
                # Regular stocks use daily interface
                df = self._api.daily(
                    ts_code=ts_code,
                    start_date=ts_start,
                    end_date=ts_end,
                )

            return df

        except Exception as e:
            error_msg = str(e).lower()

            # Detect quota exceeded
            if any(keyword in error_msg for keyword in ['quota', '配额', 'limit', '权限']):
                logger.warning(f"Tushare quota may be exceeded: {e}")
                raise RateLimitError(f"Tushare quota exceeded: {e}") from e

            raise DataFetchError(f"Tushare failed to fetch data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize Tushare data

        Tushare daily returned column names:
        ts_code, trade_date, open, high, low, close, pre_close, change, pct_chg, vol, amount

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Column name mapping
        column_mapping = {
            'trade_date': 'date',
            'vol': 'volume',
            # open, high, low, close, amount, pct_chg column names are the same
        }

        df = df.rename(columns=column_mapping)

        # Convert date format (YYYYMMDD -> YYYY-MM-DD)
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'], format='%Y%m%d')

        # Volume unit conversion (Tushare vol unit is lots, need to convert to shares)
        if 'volume' in df.columns:
            df['volume'] = df['volume'] * 100

        # Amount unit conversion (Tushare amount unit is thousands of yuan, convert to yuan)
        if 'amount' in df.columns:
            df['amount'] = df['amount'] * 1000

        # Add stock code column
        df['code'] = stock_code

        # Keep only needed columns
        keep_cols = ['code'] + STANDARD_COLUMNS
        existing_cols = [col for col in keep_cols if col in df.columns]
        df = df[existing_cols]

        return df

    def get_stock_name(self, stock_code: str) -> Optional[str]:
        """
        Get stock name

        Uses Tushare's stock_basic API to get stock basic information

        Args:
            stock_code: Stock code

        Returns:
            Stock name, returns None on failure
        """
        if self._api is None:
            logger.warning("Tushare API not initialized, cannot get stock name")
            return None

        # Check cache
        if hasattr(self, '_stock_name_cache') and stock_code in self._stock_name_cache:
            return self._stock_name_cache[stock_code]

        # Initialize cache
        if not hasattr(self, '_stock_name_cache'):
            self._stock_name_cache = {}

        try:
            # Rate limit check
            self._check_rate_limit()

            # Convert code format
            ts_code = self._convert_stock_code(stock_code)

            # ETF uses fund_basic, regular stocks use stock_basic
            if _is_etf_code(stock_code):
                df = self._api.fund_basic(
                    ts_code=ts_code,
                    fields='ts_code,name'
                )
            else:
                df = self._api.stock_basic(
                    ts_code=ts_code,
                    fields='ts_code,name'
                )

            if df is not None and not df.empty:
                name = df.iloc[0]['name']
                self._stock_name_cache[stock_code] = name
                logger.debug(f"Tushare got stock name successfully: {stock_code} -> {name}")
                return name

        except Exception as e:
            logger.warning(f"Tushare failed to get stock name for {stock_code}: {e}")

        return None

    def get_stock_list(self) -> Optional[pd.DataFrame]:
        """
        Get stock list

        Uses Tushare's stock_basic API to get all stock listings

        Returns:
            DataFrame with code, name columns, returns None on failure
        """
        if self._api is None:
            logger.warning("Tushare API not initialized, cannot get stock list")
            return None

        try:
            # Rate limit check
            self._check_rate_limit()

            # Call stock_basic API to get all stocks
            df = self._api.stock_basic(
                exchange='',
                list_status='L',
                fields='ts_code,name,industry,area,market'
            )

            if df is not None and not df.empty:
                # Convert ts_code to standard code format
                df['code'] = df['ts_code'].apply(lambda x: x.split('.')[0])

                # Update cache
                if not hasattr(self, '_stock_name_cache'):
                    self._stock_name_cache = {}
                for _, row in df.iterrows():
                    self._stock_name_cache[row['code']] = row['name']

                logger.info(f"Tushare got stock list successfully: {len(df)} records")
                return df[['code', 'name', 'industry', 'area', 'market']]

        except Exception as e:
            logger.warning(f"Tushare failed to get stock list: {e}")

        return None

    def get_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get realtime quote

        Strategy:
        1. Try Pro API first (requires 2000 points): comprehensive data, high stability
        2. Fall back to legacy API on failure: lower threshold, less data

        Args:
            stock_code: Stock code

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        if self._api is None:
            return None

        from .realtime_types import (
            RealtimeSource,
            safe_float, safe_int
        )

        # Rate limit check
        self._check_rate_limit()

        # Try Pro API
        try:
            ts_code = self._convert_stock_code(stock_code)
            # Try calling Pro realtime API (requires points)
            df = self._api.quotation(ts_code=ts_code)

            if df is not None and not df.empty:
                row = df.iloc[0]
                logger.debug(f"Tushare Pro realtime quote fetch successful: {stock_code}")

                return UnifiedRealtimeQuote(
                    code=stock_code,
                    name=str(row.get('name', '')),
                    source=RealtimeSource.TUSHARE,
                    price=safe_float(row.get('price')),
                    change_pct=safe_float(row.get('pct_chg')),  # Pro API usually returns change percentage directly
                    change_amount=safe_float(row.get('change')),
                    volume=safe_int(row.get('vol')),
                    amount=safe_float(row.get('amount')),
                    high=safe_float(row.get('high')),
                    low=safe_float(row.get('low')),
                    open_price=safe_float(row.get('open')),
                    pre_close=safe_float(row.get('pre_close')),
                    turnover_rate=safe_float(row.get('turnover_ratio')), # Pro API may have turnover rate
                    pe_ratio=safe_float(row.get('pe')),
                    pb_ratio=safe_float(row.get('pb')),
                    total_mv=safe_float(row.get('total_mv')),
                )
        except Exception as e:
            # Only log debug, don't error out, continue with fallback
            logger.debug(f"Tushare Pro realtime quote unavailable (possibly insufficient points): {e}")

        # Fallback: try legacy API
        try:
            import tushare as ts

            # Tushare legacy API uses 6-digit code
            code_6 = stock_code.split('.')[0] if '.' in stock_code else stock_code

            # Special handling for index codes: legacy API needs prefix (sh000001, sz399001)
            # Simple index detection logic
            if code_6 == '000001':  # Shanghai Composite Index
                symbol = 'sh000001'
            elif code_6 == '399001': # Shenzhen Component Index
                symbol = 'sz399001'
            elif code_6 == '399006': # ChiNext Index
                symbol = 'sz399006'
            elif code_6 == '000300': # CSI 300
                symbol = 'sh000300'
            else:
                symbol = code_6

            # Call legacy realtime API (ts.get_realtime_quotes)
            df = ts.get_realtime_quotes(symbol)

            if df is None or df.empty:
                return None

            row = df.iloc[0]

            # Calculate change percentage
            price = safe_float(row['price'])
            pre_close = safe_float(row['pre_close'])
            change_pct = 0.0
            change_amount = 0.0

            if price and pre_close and pre_close > 0:
                change_amount = price - pre_close
                change_pct = (change_amount / pre_close) * 100

            # Build unified object
            return UnifiedRealtimeQuote(
                code=stock_code,
                name=str(row['name']),
                source=RealtimeSource.TUSHARE,
                price=price,
                change_pct=round(change_pct, 2),
                change_amount=round(change_amount, 2),
                volume=safe_int(row['volume']) // 100,  # Convert to lots
                amount=safe_float(row['amount']),
                high=safe_float(row['high']),
                low=safe_float(row['low']),
                open_price=safe_float(row['open']),
                pre_close=pre_close,
            )

        except Exception as e:
            logger.warning(f"Tushare (legacy) failed to get realtime quote for {stock_code}: {e}")
            return None

    def get_main_indices(self, region: str = "cn") -> Optional[List[dict]]:
        """
        Get main index realtime quotes (Tushare Pro), only supports A-shares
        """
        if region != "cn":
            return None
        if self._api is None:
            return None

        from .realtime_types import safe_float

        # Index mapping: Tushare code -> name
        indices_map = {
            '000001.SH': '上证指数',
            '399001.SZ': '深证成指',
            '399006.SZ': '创业板指',
            '000688.SH': '科创50',
            '000016.SH': '上证50',
            '000300.SH': '沪深300',
        }

        try:
            self._check_rate_limit()

            # Tushare index_daily gets historical data; realtime data needs other APIs or estimation
            # Since Tushare free users may not be able to get index realtime quotes, this serves as backup
            # Use index_daily to get recent trading day data

            end_date = datetime.now().strftime('%Y%m%d')
            start_date = (datetime.now() - pd.Timedelta(days=5)).strftime('%Y%m%d')

            results = []

            # Batch fetch all index data
            for ts_code, name in indices_map.items():
                try:
                    df = self._api.index_daily(ts_code=ts_code, start_date=start_date, end_date=end_date)
                    if df is not None and not df.empty:
                        row = df.iloc[0] # Latest day

                        current = safe_float(row['close'])
                        prev_close = safe_float(row['pre_close'])

                        results.append({
                            'code': ts_code.split('.')[0], # Keep pure numeric code for compatibility
                            'name': name,
                            'current': current,
                            'change': safe_float(row['change']),
                            'change_pct': safe_float(row['pct_chg']),
                            'open': safe_float(row['open']),
                            'high': safe_float(row['high']),
                            'low': safe_float(row['low']),
                            'prev_close': prev_close,
                            'volume': safe_float(row['vol']),
                            'amount': safe_float(row['amount']) * 1000, # Thousands of yuan to yuan
                            'amplitude': 0.0 # Tushare index_daily does not directly return amplitude
                        })
                except Exception as e:
                    logger.debug(f"Tushare failed to get index {name}: {e}")
                    continue

            if results:
                return results
            else:
                logger.warning("[Tushare] No index quote data retrieved")

        except Exception as e:
            logger.error(f"[Tushare] Failed to get index quotes: {e}")

        return None

    def get_market_stats(self) -> Optional[dict]:
        """
        Get market rise/fall statistics (Tushare Pro)
        """
        if self._api is None:
            return None

        try:
            self._check_rate_limit()

            # Get recent trading days (fetch past 20 days to ensure sufficient history)
            start_date = (datetime.now() - pd.Timedelta(days=20)).strftime('%Y%m%d')
            trade_cal = self._api.trade_cal(exchange='', start_date=start_date, end_date=datetime.now().strftime('%Y%m%d'), is_open='1')

            if trade_cal is None or trade_cal.empty:
                return None

            # Ensure ascending date order (Tushare sometimes returns descending)
            trade_cal = trade_cal.sort_values('cal_date')

            # Try to get the latest day's data
            last_date = trade_cal.iloc[-1]['cal_date']
            logger.info(f"[Tushare] Calendar suggests last trading date: {last_date}")

            # Note: daily API may return large data volume
            # If called during trading hours, today's data may not be ready yet, causing empty or minimal results
            df = self._api.daily(trade_date=last_date)

            current_len = len(df) if df is not None else 0
            logger.info(f"[Tushare] Initial fetch for {last_date} returned {current_len} records")

            # If too few records (<100), today's data is not ready, try previous trading day
            if df is None or len(df) < 100:
                if len(trade_cal) > 1:
                    prev_date = trade_cal.iloc[-2]['cal_date']
                    logger.warning(f"Data for {last_date} is incomplete (count={current_len}), falling back to {prev_date}")
                    last_date = prev_date
                    df = self._api.daily(trade_date=last_date)
                else:
                    logger.warning(f"[Tushare] Insufficient data for {last_date} and no available historical trading day")

            logger.info(f"Calculating stats using data from date: {last_date}")

            if df is not None and not df.empty:
                logger.info(f"[Tushare] Using trading day {last_date} for market statistics analysis")
                up_count = len(df[df['pct_chg'] > 0])
                down_count = len(df[df['pct_chg'] < 0])
                flat_count = len(df[df['pct_chg'] == 0])

                # Limit up/down estimation (9.9% threshold)
                limit_up = len(df[df['pct_chg'] >= 9.9])
                limit_down = len(df[df['pct_chg'] <= -9.9])

                total_amount = df['amount'].sum() * 1000 / 1e8 # Thousands of yuan -> yuan -> hundred millions of yuan

                return {
                    'up_count': up_count,
                    'down_count': down_count,
                    'flat_count': flat_count,
                    'limit_up_count': limit_up,
                    'limit_down_count': limit_down,
                    'total_amount': total_amount
                }
            else:
                logger.warning("[Tushare] Market statistics data is empty")

        except Exception as e:
            logger.error(f"[Tushare] Failed to get market statistics: {e}")

        return None

    def get_sector_rankings(self, n: int = 5) -> Optional[Tuple[list, list]]:
        """
        Get sector rise/fall rankings (Tushare Pro)
        """
        # Getting sector data from Tushare is complex, return None for now and let AkShare handle it
        return None


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = TushareFetcher()

    try:
        # Test historical data
        df = fetcher.get_daily_data('600519')  # Moutai
        print(f"Fetch successful, {len(df)} records total")
        print(df.tail())

        # Test stock name
        name = fetcher.get_stock_name('600519')
        print(f"Stock name: {name}")

    except Exception as e:
        print(f"Fetch failed: {e}")
