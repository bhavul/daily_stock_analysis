# -*- coding: utf-8 -*-
"""
===================================
BaostockFetcher - Backup Data Source 2 (Priority 3)
===================================

Data source: Baostock
Features: Free, no Token required, requires login management
Pros: Stable, no quota limitations

Key strategies:
1. Manage bs.login() and bs.logout() lifecycle
2. Use context manager to prevent connection leaks
3. Exponential backoff retry on failure
"""

import logging
import re
from contextlib import contextmanager
from datetime import datetime
from typing import Optional, Generator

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


def _is_us_code(stock_code: str) -> bool:
    """
    Determine if the code is a US stock.

    US stock code rules:
    - 1-5 uppercase letters, e.g. 'AAPL', 'TSLA'
    - May contain '.', e.g. 'BRK.B'
    """
    code = stock_code.strip().upper()
    return bool(re.match(r'^[A-Z]{1,5}(\.[A-Z])?$', code))


class BaostockFetcher(BaseFetcher):
    """
    Baostock data source implementation

    Priority: 3
    Data source: Baostock API

    Key strategies:
    - Use context manager to manage connection lifecycle
    - Re-login/logout for each request to prevent connection leaks
    - Exponential backoff retry on failure

    Baostock features:
    - Free, no registration required
    - Requires explicit login/logout
    - Data updates with slight delay (T+1)
    """

    name = "BaostockFetcher"
    priority = int(os.getenv("BAOSTOCK_PRIORITY", "3"))

    def __init__(self):
        """Initialize BaostockFetcher"""
        self._bs_module = None

    def _get_baostock(self):
        """
        Lazy load baostock module

        Only imports on first use to avoid errors when not installed
        """
        if self._bs_module is None:
            import baostock as bs
            self._bs_module = bs
        return self._bs_module

    @contextmanager
    def _baostock_session(self) -> Generator:
        """
        Baostock connection context manager

        Ensures:
        1. Automatic login when entering context
        2. Automatic logout when exiting context
        3. Correct logout even on exceptions

        Usage example:
            with self._baostock_session():
                # Execute data queries here
        """
        bs = self._get_baostock()
        login_result = None

        try:
            # Login to Baostock
            login_result = bs.login()

            if login_result.error_code != '0':
                raise DataFetchError(f"Baostock login failed: {login_result.error_msg}")

            logger.debug("Baostock login successful")

            yield bs

        finally:
            # Ensure logout to prevent connection leaks
            try:
                logout_result = bs.logout()
                if logout_result.error_code == '0':
                    logger.debug("Baostock logout successful")
                else:
                    logger.warning(f"Baostock logout abnormal: {logout_result.error_msg}")
            except Exception as e:
                logger.warning(f"Baostock error during logout: {e}")

    def _convert_stock_code(self, stock_code: str) -> str:
        """
        Convert stock code to Baostock format

        Baostock required format:
        - Shanghai: sh.600519
        - Shenzhen: sz.000001

        Args:
            stock_code: Original code, e.g. '600519', '000001'

        Returns:
            Baostock format code, e.g. 'sh.600519', 'sz.000001'
        """
        code = stock_code.strip()

        # Already has prefix
        if code.startswith(('sh.', 'sz.')):
            return code.lower()

        # Remove possible suffixes
        code = code.replace('.SH', '').replace('.SZ', '').replace('.sh', '').replace('.sz', '')

        # ETF: Shanghai ETF (51xx, 52xx, 56xx, 58xx) -> sh; Shenzhen ETF (15xx, 16xx, 18xx) -> sz
        if len(code) == 6:
            if code.startswith(('51', '52', '56', '58')):
                return f"sh.{code}"
            if code.startswith(('15', '16', '18')):
                return f"sz.{code}"

        # Determine market based on code prefix
        if code.startswith(('600', '601', '603', '688')):
            return f"sh.{code}"
        elif code.startswith(('000', '002', '300')):
            return f"sz.{code}"
        else:
            logger.warning(f"Cannot determine market for stock {code}, defaulting to Shenzhen")
            return f"sz.{code}"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Fetch raw data from Baostock

        Uses query_history_k_data_plus() to get daily data

        Flow:
        1. Check if US stock (not supported)
        2. Use context manager to manage connection
        3. Convert stock code format
        4. Call API to query data
        5. Convert result to DataFrame
        """
        # US stocks not supported, raise exception for DataFetcherManager to switch to other data sources
        if _is_us_code(stock_code):
            raise DataFetchError(f"BaostockFetcher does not support US stock {stock_code}, please use AkshareFetcher or YfinanceFetcher")

        # Convert code format
        bs_code = self._convert_stock_code(stock_code)

        logger.debug(f"Calling Baostock query_history_k_data_plus({bs_code}, {start_date}, {end_date})")

        with self._baostock_session() as bs:
            try:
                # Query daily data
                # adjustflag: 1-backward adjustment, 2-forward adjustment, 3-no adjustment
                rs = bs.query_history_k_data_plus(
                    code=bs_code,
                    fields="date,open,high,low,close,volume,amount,pctChg",
                    start_date=start_date,
                    end_date=end_date,
                    frequency="d",  # Daily
                    adjustflag="2"  # Forward adjustment
                )

                if rs.error_code != '0':
                    raise DataFetchError(f"Baostock query failed: {rs.error_msg}")

                # Convert to DataFrame
                data_list = []
                while rs.next():
                    data_list.append(rs.get_row_data())

                if not data_list:
                    raise DataFetchError(f"Baostock found no data for {stock_code}")

                df = pd.DataFrame(data_list, columns=rs.fields)

                return df

            except Exception as e:
                if isinstance(e, DataFetchError):
                    raise
                raise DataFetchError(f"Baostock failed to fetch data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize Baostock data

        Baostock returned column names:
        date, open, high, low, close, volume, amount, pctChg

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Column mapping (only need to handle pctChg)
        column_mapping = {
            'pctChg': 'pct_chg',
        }

        df = df.rename(columns=column_mapping)

        # Numeric type conversion (Baostock returns all strings)
        numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'pct_chg']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # Add stock code column
        df['code'] = stock_code

        # Keep only required columns
        keep_cols = ['code'] + STANDARD_COLUMNS
        existing_cols = [col for col in keep_cols if col in df.columns]
        df = df[existing_cols]

        return df

    def get_stock_name(self, stock_code: str) -> Optional[str]:
        """
        Get stock name

        Uses Baostock's query_stock_basic interface to get stock basic info

        Args:
            stock_code: Stock code

        Returns:
            Stock name, returns None on failure
        """
        # Check cache
        if hasattr(self, '_stock_name_cache') and stock_code in self._stock_name_cache:
            return self._stock_name_cache[stock_code]

        # Initialize cache
        if not hasattr(self, '_stock_name_cache'):
            self._stock_name_cache = {}

        try:
            bs_code = self._convert_stock_code(stock_code)

            with self._baostock_session() as bs:
                # Query stock basic info
                rs = bs.query_stock_basic(code=bs_code)

                if rs.error_code == '0':
                    data_list = []
                    while rs.next():
                        data_list.append(rs.get_row_data())

                    if data_list:
                        # Baostock returned fields: code, code_name, ipoDate, outDate, type, status
                        fields = rs.fields
                        name_idx = fields.index('code_name') if 'code_name' in fields else None
                        if name_idx is not None and len(data_list[0]) > name_idx:
                            name = data_list[0][name_idx]
                            self._stock_name_cache[stock_code] = name
                            logger.debug(f"Baostock get stock name successful: {stock_code} -> {name}")
                            return name

        except Exception as e:
            logger.warning(f"Baostock failed to get stock name {stock_code}: {e}")

        return None

    def get_stock_list(self) -> Optional[pd.DataFrame]:
        """
        Get stock list

        Uses Baostock's query_stock_basic interface to get all stock list

        Returns:
            DataFrame with code, name columns, returns None on failure
        """
        try:
            with self._baostock_session() as bs:
                # Query all stock basic info
                rs = bs.query_stock_basic()

                if rs.error_code == '0':
                    data_list = []
                    while rs.next():
                        data_list.append(rs.get_row_data())

                    if data_list:
                        df = pd.DataFrame(data_list, columns=rs.fields)

                        # Convert code format (remove sh. or sz. prefix)
                        df['code'] = df['code'].apply(lambda x: x.split('.')[1] if '.' in x else x)
                        df = df.rename(columns={'code_name': 'name'})

                        # Update cache
                        if not hasattr(self, '_stock_name_cache'):
                            self._stock_name_cache = {}
                        for _, row in df.iterrows():
                            self._stock_name_cache[row['code']] = row['name']

                        logger.info(f"Baostock get stock list successful: {len(df)} records")
                        return df[['code', 'name']]

        except Exception as e:
            logger.warning(f"Baostock failed to get stock list: {e}")

        return None


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = BaostockFetcher()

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
