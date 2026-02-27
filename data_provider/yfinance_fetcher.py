# -*- coding: utf-8 -*-
"""
===================================
YfinanceFetcher - Fallback Data Source (Priority 4)
===================================

Data source: Yahoo Finance (via yfinance library)
Features: International data source, may have delays or missing data
Purpose: Last resort when all domestic data sources fail

Key strategies:
1. Automatically convert A-share codes to yfinance format (.SS / .SZ)
2. Handle Yahoo Finance data format differences
3. Exponential backoff retry on failure
"""

import logging
import re
from datetime import datetime
from typing import Optional, List, Dict, Any

import pandas as pd
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

from .base import BaseFetcher, DataFetchError, STANDARD_COLUMNS
from .realtime_types import UnifiedRealtimeQuote, RealtimeSource
from .us_index_mapping import get_us_index_yf_symbol, is_us_index_code, is_us_stock_code
import os

logger = logging.getLogger(__name__)


class YfinanceFetcher(BaseFetcher):
    """
    Yahoo Finance data source implementation

    Priority: 4 (lowest, serves as fallback)
    Data source: Yahoo Finance

    Key strategies:
    - Automatic stock code format conversion
    - Handle timezone and data format differences
    - Exponential backoff retry on failure

    Notes:
    - A-share data may have delays
    - Some stocks may have no data
    - Data precision may slightly differ from domestic sources
    """

    name = "YfinanceFetcher"
    priority = int(os.getenv("YFINANCE_PRIORITY", "4"))

    def __init__(self):
        """Initialize YfinanceFetcher"""
        pass

    def _convert_stock_code(self, stock_code: str) -> str:
        """
        Convert stock code to Yahoo Finance format

        Yahoo Finance code format:
        - A-share Shanghai: 600519.SS (Shanghai Stock Exchange)
        - A-share Shenzhen: 000001.SZ (Shenzhen Stock Exchange)
        - HK stocks: 0700.HK (Hong Kong Stock Exchange)
        - US stocks: AAPL, TSLA, GOOGL (no suffix needed)

        Args:
            stock_code: Raw code, e.g. '600519', 'hk00700', 'AAPL'

        Returns:
            Yahoo Finance format code

        Examples:
            >>> fetcher._convert_stock_code('600519')
            '600519.SS'
            >>> fetcher._convert_stock_code('hk00700')
            '0700.HK'
            >>> fetcher._convert_stock_code('AAPL')
            'AAPL'
        """
        code = stock_code.strip().upper()

        # US index: map to Yahoo Finance symbol (e.g. SPX -> ^GSPC)
        yf_symbol, _ = get_us_index_yf_symbol(code)
        if yf_symbol:
            logger.debug(f"Identified as US index: {code} -> {yf_symbol}")
            return yf_symbol

        # US stock: 1-5 uppercase letters (optional .X suffix), return as-is
        if is_us_stock_code(code):
            logger.debug(f"Identified as US stock code: {code}")
            return code

        # HK stock: HK prefix -> .HK suffix
        if code.startswith('HK'):
            hk_code = code[2:].lstrip('0') or '0'  # Remove leading zeros but keep at least one
            hk_code = hk_code.zfill(4)  # Pad to 4 digits
            logger.debug(f"Converting HK stock code: {stock_code} -> {hk_code}.HK")
            return f"{hk_code}.HK"

        # Already has suffix
        if '.SS' in code or '.SZ' in code or '.HK' in code:
            return code

        # Remove possible .SH suffix
        code = code.replace('.SH', '')

        # ETF: Shanghai ETF (51xx, 52xx, 56xx, 58xx) -> .SS; Shenzhen ETF (15xx, 16xx, 18xx) -> .SZ
        if len(code) == 6:
            if code.startswith(('51', '52', '56', '58')):
                return f"{code}.SS"
            if code.startswith(('15', '16', '18')):
                return f"{code}.SZ"

        # A-share: determine market by code prefix
        if code.startswith(('600', '601', '603', '688')):
            return f"{code}.SS"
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
        Fetch raw data from Yahoo Finance

        Uses yfinance.download() to get historical data

        Flow:
        1. Convert stock code format
        2. Call yfinance API
        3. Process returned data
        """
        import yfinance as yf

        # Convert code format
        yf_code = self._convert_stock_code(stock_code)

        logger.debug(f"Calling yfinance.download({yf_code}, {start_date}, {end_date})")

        try:
            # Download data using yfinance
            df = yf.download(
                tickers=yf_code,
                start=start_date,
                end=end_date,
                progress=False,  # Disable progress bar
                auto_adjust=True,  # Auto-adjust prices (adjusted for splits/dividends)
                multi_level_index=True
            )

            # Filter columns for yf_code to avoid multi-ticker data confusion
            if isinstance(df.columns, pd.MultiIndex) and len(df.columns) > 1:
                ticker_level = df.columns.get_level_values(1)
                mask = ticker_level == yf_code
                if mask.any():
                    df = df.loc[:, mask].copy()

            if df.empty:
                raise DataFetchError(f"Yahoo Finance found no data for {stock_code}")

            return df

        except Exception as e:
            if isinstance(e, DataFetchError):
                raise
            raise DataFetchError(f"Yahoo Finance failed to fetch data: {e}") from e

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        """
        Normalize Yahoo Finance data

        yfinance returned column names:
        Open, High, Low, Close, Volume (index is date)

        Note: New yfinance versions return MultiIndex column names, e.g. ('Close', 'AMD')
        Need to flatten column names first before processing

        Need to map to standard column names:
        date, open, high, low, close, volume, amount, pct_chg
        """
        df = df.copy()

        # Handle MultiIndex column names (new yfinance return format)
        # e.g.: ('Close', 'AMD') -> 'Close'
        if isinstance(df.columns, pd.MultiIndex):
            logger.debug(f"Detected MultiIndex column names, flattening")
            # Take first level column names (Price level: Close, High, Low, etc.)
            df.columns = df.columns.get_level_values(0)

        # Reset index, convert date from index to column
        df = df.reset_index()

        # Column name mapping (yfinance uses capitalized names)
        column_mapping = {
            'Date': 'date',
            'Open': 'open',
            'High': 'high',
            'Low': 'low',
            'Close': 'close',
            'Volume': 'volume',
        }

        df = df.rename(columns=column_mapping)

        # Calculate change percentage (yfinance does not provide it directly)
        if 'close' in df.columns:
            df['pct_chg'] = df['close'].pct_change() * 100
            df['pct_chg'] = df['pct_chg'].fillna(0).round(2)

        # Calculate trading amount (yfinance does not provide it, use estimated value)
        # Amount = Volume * Average price
        if 'volume' in df.columns and 'close' in df.columns:
            df['amount'] = df['volume'] * df['close']
        else:
            df['amount'] = 0

        # Add stock code column
        df['code'] = stock_code

        # Keep only needed columns
        keep_cols = ['code'] + STANDARD_COLUMNS
        existing_cols = [col for col in keep_cols if col in df.columns]
        df = df[existing_cols]

        return df

    def _fetch_yf_ticker_data(self, yf, yf_code: str, name: str, return_code: str) -> Optional[Dict[str, Any]]:
        """
        Fetch quote data for a single index/stock via yfinance.

        Args:
            yf: yfinance module reference
            yf_code: yfinance code (e.g. '000001.SS', '^GSPC')
            name: Index display name
            return_code: Code field written to result dict (e.g. 'sh000001', 'SPX')

        Returns:
            Quote dictionary, returns None on failure
        """
        ticker = yf.Ticker(yf_code)
        # Get recent two days of data to calculate change percentage
        hist = ticker.history(period='2d')
        if hist.empty:
            return None
        today_row = hist.iloc[-1]
        prev_row = hist.iloc[-2] if len(hist) > 1 else today_row
        price = float(today_row['Close'])
        prev_close = float(prev_row['Close'])
        change = price - prev_close
        change_pct = (change / prev_close) * 100 if prev_close else 0
        high = float(today_row['High'])
        low = float(today_row['Low'])
        # Amplitude = (High - Low) / Previous Close * 100
        amplitude = ((high - low) / prev_close * 100) if prev_close else 0
        return {
            'code': return_code,
            'name': name,
            'current': price,
            'change': change,
            'change_pct': change_pct,
            'open': float(today_row['Open']),
            'high': high,
            'low': low,
            'prev_close': prev_close,
            'volume': float(today_row['Volume']),
            'amount': 0.0,  # Yahoo Finance does not provide accurate trading amount
            'amplitude': amplitude,
        }

    def get_main_indices(self, region: str = "cn") -> Optional[List[Dict[str, Any]]]:
        """
        Get main index quotes (Yahoo Finance), supports A-shares and US stocks.
        region=us delegates to _get_us_main_indices.
        """
        import yfinance as yf

        if region == "us":
            return self._get_us_main_indices(yf)

        # A-share indices: akshare code -> (yfinance code, display name)
        yf_mapping = {
            'sh000001': ('000001.SS', '上证指数'),
            'sz399001': ('399001.SZ', '深证成指'),
            'sz399006': ('399006.SZ', '创业板指'),
            'sh000688': ('000688.SS', '科创50'),
            'sh000016': ('000016.SS', '上证50'),
            'sh000300': ('000300.SS', '沪深300'),
        }

        results = []
        try:
            for ak_code, (yf_code, name) in yf_mapping.items():
                try:
                    item = self._fetch_yf_ticker_data(yf, yf_code, name, ak_code)
                    if item:
                        results.append(item)
                        logger.debug(f"[Yfinance] Got index {name} successfully")
                except Exception as e:
                    logger.warning(f"[Yfinance] Failed to get index {name}: {e}")

            if results:
                logger.info(f"[Yfinance] Successfully got {len(results)} A-share index quotes")
                return results

        except Exception as e:
            logger.error(f"[Yfinance] Failed to get A-share index quotes: {e}")

        return None

    def _get_us_main_indices(self, yf) -> Optional[List[Dict[str, Any]]]:
        """Get US main index quotes (SPX, IXIC, DJI, VIX), reuses _fetch_yf_ticker_data"""
        # Core US indices needed for market review
        us_indices = ['SPX', 'IXIC', 'DJI', 'VIX']
        results = []
        try:
            for code in us_indices:
                yf_symbol, name = get_us_index_yf_symbol(code)
                if not yf_symbol:
                    continue
                try:
                    item = self._fetch_yf_ticker_data(yf, yf_symbol, name, code)
                    if item:
                        results.append(item)
                        logger.debug(f"[Yfinance] Got US index {name} successfully")
                except Exception as e:
                    logger.warning(f"[Yfinance] Failed to get US index {name}: {e}")

            if results:
                logger.info(f"[Yfinance] Successfully got {len(results)} US index quotes")
                return results

        except Exception as e:
            logger.error(f"[Yfinance] Failed to get US index quotes: {e}")

        return None

    def _is_us_stock(self, stock_code: str) -> bool:
        """
        Check if the code is a US stock (excluding US indices).

        Delegates to us_index_mapping module's is_us_stock_code().
        """
        return is_us_stock_code(stock_code)

    def _get_us_index_realtime_quote(
        self,
        user_code: str,
        yf_symbol: str,
        index_name: str,
    ) -> Optional[UnifiedRealtimeQuote]:
        """
        Get realtime quote for US index (e.g. SPX -> ^GSPC).

        Args:
            user_code: User input code (e.g. SPX)
            yf_symbol: Yahoo Finance symbol (e.g. ^GSPC)
            index_name: Display name for the index

        Returns:
            UnifiedRealtimeQuote or None
        """
        import yfinance as yf

        try:
            logger.debug(f"[Yfinance] Getting US index {user_code} ({yf_symbol}) realtime quote")
            ticker = yf.Ticker(yf_symbol)

            try:
                info = ticker.fast_info
                if info is None:
                    raise ValueError("fast_info is None")
                price = getattr(info, 'lastPrice', None) or getattr(info, 'last_price', None)
                prev_close = getattr(info, 'previousClose', None) or getattr(info, 'previous_close', None)
                open_price = getattr(info, 'open', None)
                high = getattr(info, 'dayHigh', None) or getattr(info, 'day_high', None)
                low = getattr(info, 'dayLow', None) or getattr(info, 'day_low', None)
                volume = getattr(info, 'lastVolume', None) or getattr(info, 'last_volume', None)
            except Exception:
                logger.debug(f"[Yfinance] fast_info failed, trying history method")
                hist = ticker.history(period='2d')
                if hist.empty:
                    logger.warning(f"[Yfinance] Unable to get data for {yf_symbol}")
                    return None
                today = hist.iloc[-1]
                prev = hist.iloc[-2] if len(hist) > 1 else today
                price = float(today['Close'])
                prev_close = float(prev['Close'])
                open_price = float(today['Open'])
                high = float(today['High'])
                low = float(today['Low'])
                volume = int(today['Volume'])

            change_amount = None
            change_pct = None
            if price is not None and prev_close is not None and prev_close > 0:
                change_amount = price - prev_close
                change_pct = (change_amount / prev_close) * 100

            amplitude = None
            if high is not None and low is not None and prev_close is not None and prev_close > 0:
                amplitude = ((high - low) / prev_close) * 100

            quote = UnifiedRealtimeQuote(
                code=user_code,
                name=index_name or user_code,
                source=RealtimeSource.FALLBACK,
                price=price,
                change_pct=round(change_pct, 2) if change_pct is not None else None,
                change_amount=round(change_amount, 4) if change_amount is not None else None,
                volume=volume,
                amount=None,
                volume_ratio=None,
                turnover_rate=None,
                amplitude=round(amplitude, 2) if amplitude is not None else None,
                open_price=open_price,
                high=high,
                low=low,
                pre_close=prev_close,
                pe_ratio=None,
                pb_ratio=None,
                total_mv=None,
                circ_mv=None,
            )
            logger.info(f"[Yfinance] Got US index {user_code} realtime quote successfully: price={price}")
            return quote
        except Exception as e:
            logger.warning(f"[Yfinance] Failed to get US index {user_code} realtime quote: {e}")
            return None

    def get_realtime_quote(self, stock_code: str) -> Optional[UnifiedRealtimeQuote]:
        """
        Get US stock/US index realtime quote data

        Supports US stocks (AAPL, TSLA) and US indices (SPX, DJI, etc.).
        Data source: yfinance Ticker.info

        Args:
            stock_code: US stock code or index code, e.g. 'AMD', 'AAPL', 'SPX', 'DJI'

        Returns:
            UnifiedRealtimeQuote object, returns None on failure
        """
        import yfinance as yf

        # US index: use mapping (SPX -> ^GSPC)
        yf_symbol, index_name = get_us_index_yf_symbol(stock_code)
        if yf_symbol:
            return self._get_us_index_realtime_quote(
                user_code=stock_code.strip().upper(),
                yf_symbol=yf_symbol,
                index_name=index_name,
            )

        # Only handle US stocks
        if not self._is_us_stock(stock_code):
            logger.debug(f"[Yfinance] {stock_code} is not a US stock, skipping")
            return None

        try:
            symbol = stock_code.strip().upper()
            logger.debug(f"[Yfinance] Getting US stock {symbol} realtime quote")

            ticker = yf.Ticker(symbol)

            # Try fast_info first (faster but fewer fields)
            try:
                info = ticker.fast_info
                if info is None:
                    raise ValueError("fast_info is None")

                price = getattr(info, 'lastPrice', None) or getattr(info, 'last_price', None)
                prev_close = getattr(info, 'previousClose', None) or getattr(info, 'previous_close', None)
                open_price = getattr(info, 'open', None)
                high = getattr(info, 'dayHigh', None) or getattr(info, 'day_high', None)
                low = getattr(info, 'dayLow', None) or getattr(info, 'day_low', None)
                volume = getattr(info, 'lastVolume', None) or getattr(info, 'last_volume', None)
                market_cap = getattr(info, 'marketCap', None) or getattr(info, 'market_cap', None)

            except Exception:
                # Fall back to history method for latest data
                logger.debug(f"[Yfinance] fast_info failed, trying history method")
                hist = ticker.history(period='2d')
                if hist.empty:
                    logger.warning(f"[Yfinance] Unable to get data for {symbol}")
                    return None

                today = hist.iloc[-1]
                prev = hist.iloc[-2] if len(hist) > 1 else today

                price = float(today['Close'])
                prev_close = float(prev['Close'])
                open_price = float(today['Open'])
                high = float(today['High'])
                low = float(today['Low'])
                volume = int(today['Volume'])
                market_cap = None

            # Calculate change percentage
            change_amount = None
            change_pct = None
            if price is not None and prev_close is not None and prev_close > 0:
                change_amount = price - prev_close
                change_pct = (change_amount / prev_close) * 100

            # Calculate amplitude
            amplitude = None
            if high is not None and low is not None and prev_close is not None and prev_close > 0:
                amplitude = ((high - low) / prev_close) * 100

            # Get stock name
            try:
                name = ticker.info.get('shortName', '') or ticker.info.get('longName', '') or symbol
            except Exception:
                name = symbol

            quote = UnifiedRealtimeQuote(
                code=symbol,
                name=name,
                source=RealtimeSource.FALLBACK,
                price=price,
                change_pct=round(change_pct, 2) if change_pct is not None else None,
                change_amount=round(change_amount, 4) if change_amount is not None else None,
                volume=volume,
                amount=None,  # yfinance does not directly provide trading amount
                volume_ratio=None,
                turnover_rate=None,
                amplitude=round(amplitude, 2) if amplitude is not None else None,
                open_price=open_price,
                high=high,
                low=low,
                pre_close=prev_close,
                pe_ratio=None,
                pb_ratio=None,
                total_mv=market_cap,
                circ_mv=None,
            )

            logger.info(f"[Yfinance] Got US stock {symbol} realtime quote successfully: price={price}")
            return quote

        except Exception as e:
            logger.warning(f"[Yfinance] Failed to get US stock {stock_code} realtime quote: {e}")
            return None


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    fetcher = YfinanceFetcher()

    try:
        df = fetcher.get_daily_data('600519')  # Moutai
        print(f"Fetch successful, {len(df)} records total")
        print(df.tail())
    except Exception as e:
        print(f"Fetch failed: {e}")
