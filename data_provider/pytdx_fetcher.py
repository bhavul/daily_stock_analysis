# -*- coding: utf-8 -*-
"""
===================================
PytdxFetcher - Tongdaxin Data Source (Priority 2)
===================================

Data source: Tongdaxin quote server (pytdx library)
Features: Free, no Token required, direct connection to quote server
Advantages: Realtime data, stable, no quota limits

Key strategies:
1. Multi-server automatic failover
2. Connection timeout auto-reconnect
3. Exponential backoff retry on failure
"""

import logging
import re
from contextlib import contextmanager
from typing import Optional, Generator, List, Tuple

import pandas as pd
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

from .base import BaseFetcher, DataFetchError, STANDARD_COLUMNS
import os

logger = logging.getLogger(__name__)


def _parse_hosts_from_env() -> Optional[List[Tuple[str, int]]]:
    """
    Build Tongdaxin server list from environment variables.

    Priority:
    1. PYTDX_SERVERS: comma-separated "ip:port,ip:port" (e.g. "192.168.1.1:7709,10.0.0.1:7709")
    2. PYTDX_HOST + PYTDX_PORT: single server
    3. Returns None if none configured (caller uses DEFAULT_HOSTS)
    """
    servers = os.getenv("PYTDX_SERVERS", "").strip()
    if servers:
        result = []
        for part in servers.split(","):
            part = part.strip()
            if ":" in part:
                host, port_str = part.rsplit(":", 1)
                host, port_str = host.strip(), port_str.strip()
                if host and port_str:
                    try:
                        result.append((host, int(port_str)))
                    except ValueError:
                        logger.warning(f"Invalid PYTDX_SERVERS entry: {part}")
            else:
                logger.warning(f"Invalid PYTDX_SERVERS entry (missing port): {part}")
        if result:
            return result

    host = os.getenv("PYTDX_HOST", "").strip()
    port_str = os.getenv("PYTDX_PORT", "").strip()
    if host and port_str:
        try:
            return [(host, int(port_str))]
        except ValueError:
            logger.warning(f"Invalid PYTDX_HOST/PYTDX_PORT: {host}:{port_str}")

    return None


def _is_us_code(stock_code: str) -> bool:
    """
    Check if the code is a US stock

    US stock code rules:
    - 1-5 uppercase letters, e.g. 'AAPL', 'TSLA'
    - May contain '.', e.g. 'BRK.B'
    """
    code = stock_code.strip().upper()
    return bool(re.match(r'^[A-Z]{1,5}(\.[A-Z])?$', code))


class PytdxFetcher(BaseFetcher):
    """
    Tongdaxin data source implementation

    Priority: 2 (same level as Tushare)
    Data source: Tongdaxin quote server

    Key strategies:
    - Automatic optimal server selection
    - Auto-switch server on connection failure
    - Exponential backoff retry on failure

    Pytdx features:
    - Free, no registration required
    - Direct connection to quote server
    - Supports realtime quotes and historical data
    - Supports stock name lookup
    """

    name = "PytdxFetcher"
    priority = int(os.getenv("PYTDX_PRIORITY", "2"))

    # Default Tongdaxin quote server list
    DEFAULT_HOSTS = [
        ("119.147.212.81", 7709),  # Shenzhen
        ("112.74.214.43", 7727),   # Shenzhen
        ("221.231.141.60", 7709),  # Shanghai
        ("101.227.73.20", 7709),   # Shanghai
        ("101.227.77.254", 7709),  # Shanghai
        ("14.215.128.18", 7709),   # Guangzhou
        ("59.173.18.140", 7709),   # Wuhan
        ("180.153.39.51", 7709),   # Hangzhou
    ]

    def __init__(self, hosts: Optional[List[Tuple[str, int]]] = None):
        """
        Initialize PytdxFetcher

        Args:
            hosts: Server list [(host, port), ...]. If not provided, environment variables
                   PYTDX_SERVERS (ip:port,ip:port) or PYTDX_HOST+PYTDX_PORT are used first,
                   otherwise falls back to built-in DEFAULT_HOSTS.
        """
        if hosts is not None:
            self._hosts = hosts
        else:
            env_hosts = _parse_hosts_from_env()
            self._hosts = env_hosts if env_hosts else self.DEFAULT_HOSTS
        self._api = None
        self._connected = False
        self._current_host_idx = 0
        self._stock_list_cache = None  # Stock list cache
        self._stock_name_cache = {}    # Stock name cache {code: name}

    def _get_pytdx(self):
        """
        Lazy-load the pytdx module

        Only imported on first use to avoid errors if not installed
        """
        try:
            from pytdx.hq import TdxHq_API
            return TdxHq_API
        except ImportError:
            logger.warning("pytdx is not installed, please run: pip install pytdx")
            return None

    @contextmanager
    def _pytdx_session(self) -> Generator:
        """
        Pytdx connection context manager

        Ensures:
        1. Auto-connect when entering context
        2. Auto-disconnect when exiting context
        3. Proper disconnect even on exceptions

        Usage example:
            with self._pytdx_session() as api:
                # Execute data queries here
        """
        TdxHq_API = self._get_pytdx()
        if TdxHq_API is None:
            raise DataFetchError("pytdx library is not installed")

        api = TdxHq_API()
        connected = False

        try:
            # Try connecting to servers (auto-select optimal)
            for i in range(len(self._hosts)):
                host_idx = (self._current_host_idx + i) % len(self._hosts)
                host, port = self._hosts[host_idx]

                try:
                    if api.connect(host, port, time_out=5):
                        connected = True
                        self._current_host_idx = host_idx
                        logger.debug(f"Pytdx connected successfully: {host}:{port}")
                        break
                except Exception as e:
                    logger.debug(f"Pytdx connection to {host}:{port} failed: {e}")
                    continue

            if not connected:
                raise DataFetchError("Pytdx unable to connect to any server")

            yield api

        finally:
            # Ensure disconnection
            try:
                api.disconnect()
                logger.debug("Pytdx connection disconnected")
            except Exception as e:
                logger.warning(f"Error disconnecting Pytdx: {e}")

    def _get_market_code(self, stock_code: str) -> Tuple[int, str]:
        """
        Determine market based on stock code

        Pytdx market codes:
        - 0: Shenzhen
        - 1: Shanghai

        Args:
            stock_code: Stock code

        Returns:
            (market, code) tuple
        """
        code = stock_code.strip()

        # Remove possible prefix/suffix
        code = code.replace('.SH', '').replace('.SZ', '')
        code = code.replace('.sh', '').replace('.sz', '')
        code = code.replace('sh', '').replace('sz', '')

        # Determine market by code prefix
        # Shanghai: 60xxxx, 68xxxx (STAR Market)
        # Shenzhen: 00xxxx, 30xxxx (ChiNext), 002xxx (SME Board)
        if code.startswith(('60', '68')):
            return 1, code  # Shanghai
        else:
            return 0, code  # Shenzhen

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from Tongdaxin

        Uses get_security_bars() to get daily data

        Flow:
        1. Check if US stock (not supported)
        2. Use context manager to manage connection
        3. Determine market code
        4. Call API to get K-line data
        """
        # US stocks not supported, raise exception for DataFetcherManager to switch to another source
        if _is_us_code(stock_code):
            raise DataFetchError(f"PytdxFetcher does not support US stocks ({stock_code}), please use AkshareFetcher or YfinanceFetcher")

        market, code = self._get_market_code(stock_code)

        # Estimate the number of trading days needed
        from datetime import datetime as dt
        start_dt = dt.strptime(start_date, '%Y-%m-%d')
        end_dt = dt.strptime(end_date, '%Y-%m-%d')
        days = (end_dt - start_dt).days
        count = min(max(days * 5 // 7 + 10, 30), 800)  # Estimate trading days, max 800 records

        logger.debug(f"Calling Pytdx get_security_bars(market={market}, code={code}, count={count})")

        with self._pytdx_session() as api:
            try:
                # Get daily K-line data
                # category: 9=daily, 0=5min, 1=15min, 2=30min, 3=1hour
                data = api.get_security_bars(
                    category=9,  # Daily
                    market=market,
                    code=code,
                    start=0,  # Start from latest
                    count=count
                )

                if data is None or len(data) == 0:
                    raise DataFetchError(f"Pytdx found no data for {stock_code}")

                # Convert to DataFrame
                df = api.to_df(data)

                # Filter date range
                df['datetime'] = pd.to_datetime(df['datetime'])
                df = df[(df['datetime'] >= start_date) & (df['datetime'] <= end_date)]

                return df

            except Exception as e:
                if isinstance(e, DataFetchError):
                    raise
                raise DataFetchError(f"Pytdx failed to fetch data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize Pytdx data

        Pytdx returned column names:
        datetime, open, high, low, close, vol, amount

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Column name mapping
        column_mapping = {
            'datetime': 'date',
            'vol': 'volume',
        }

        df = df.rename(columns=column_mapping)

        # Calculate change percentage (pytdx does not return it, need to calculate manually)
        if 'pct_chg' not in df.columns and 'close' in df.columns:
            df['pct_chg'] = df['close'].pct_change() * 100
            df['pct_chg'] = df['pct_chg'].fillna(0).round(2)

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

        Args:
            stock_code: Stock code

        Returns:
            Stock name, returns None on failure
        """
        # Check cache first
        if stock_code in self._stock_name_cache:
            return self._stock_name_cache[stock_code]

        try:
            market, code = self._get_market_code(stock_code)

            with self._pytdx_session() as api:
                # Get stock list (cached)
                if self._stock_list_cache is None:
                    # Get Shenzhen and Shanghai stock lists
                    sz_stocks = api.get_security_list(0, 0)  # Shenzhen
                    sh_stocks = api.get_security_list(1, 0)  # Shanghai

                    self._stock_list_cache = {}
                    for stock in (sz_stocks or []) + (sh_stocks or []):
                        self._stock_list_cache[stock['code']] = stock['name']

                # Look up stock name
                name = self._stock_list_cache.get(code)
                if name:
                    self._stock_name_cache[stock_code] = name
                    return name

                # Try using get_finance_info
                finance_info = api.get_finance_info(market, code)
                if finance_info and 'name' in finance_info:
                    name = finance_info['name']
                    self._stock_name_cache[stock_code] = name
                    return name

        except Exception as e:
            logger.warning(f"Pytdx failed to get stock name for {stock_code}: {e}")

        return None

    def get_realtime_quote(self, stock_code: str) -> Optional[dict]:
        """
        Get realtime quote

        Args:
            stock_code: Stock code

        Returns:
            Realtime quote data dictionary, returns None on failure
        """
        try:
            market, code = self._get_market_code(stock_code)

            with self._pytdx_session() as api:
                data = api.get_security_quotes([(market, code)])

                if data and len(data) > 0:
                    quote = data[0]
                    return {
                        'code': stock_code,
                        'name': quote.get('name', ''),
                        'price': quote.get('price', 0),
                        'open': quote.get('open', 0),
                        'high': quote.get('high', 0),
                        'low': quote.get('low', 0),
                        'pre_close': quote.get('last_close', 0),
                        'volume': quote.get('vol', 0),
                        'amount': quote.get('amount', 0),
                        'bid_prices': [quote.get(f'bid{i}', 0) for i in range(1, 6)],
                        'ask_prices': [quote.get(f'ask{i}', 0) for i in range(1, 6)],
                    }
        except Exception as e:
            logger.warning(f"Pytdx failed to get realtime quote for {stock_code}: {e}")

        return None


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = PytdxFetcher()

    try:
        # Test historical data
        df = fetcher.get_daily_data('600519')  # Moutai
        print(f"Fetch successful, {len(df)} records total")
        print(df.tail())

        # Test stock name
        name = fetcher.get_stock_name('600519')
        print(f"Stock name: {name}")

        # Test realtime quote
        quote = fetcher.get_realtime_quote('600519')
        print(f"Realtime quote: {quote}")

    except Exception as e:
        print(f"Fetch failed: {e}")
