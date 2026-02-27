# -*- coding: utf-8 -*-
"""
===================================
US Stock Index & Stock Code Tools
===================================

Provides:
1. US stock index code mapping (e.g. SPX -> ^GSPC)
2. US stock code identification (AAPL, TSLA, etc.)

US stock indices use ^ prefix in Yahoo Finance, different from stock codes.
"""

import re

# US stock code regex: 1-5 uppercase letters, optional .X suffix (e.g. BRK.B)
_US_STOCK_PATTERN = re.compile(r'^[A-Z]{1,5}(\.[A-Z])?$')


# User input -> (Yahoo Finance symbol, display name)
US_INDEX_MAPPING = {
    # S&P 500
    'SPX': ('^GSPC', 'S&P 500 Index'),
    '^GSPC': ('^GSPC', 'S&P 500 Index'),
    'GSPC': ('^GSPC', 'S&P 500 Index'),
    # Dow Jones Industrial Average
    'DJI': ('^DJI', 'Dow Jones Industrial Average'),
    '^DJI': ('^DJI', 'Dow Jones Industrial Average'),
    'DJIA': ('^DJI', 'Dow Jones Industrial Average'),
    # NASDAQ Composite
    'IXIC': ('^IXIC', 'NASDAQ Composite Index'),
    '^IXIC': ('^IXIC', 'NASDAQ Composite Index'),
    'NASDAQ': ('^IXIC', 'NASDAQ Composite Index'),
    # NASDAQ 100
    'NDX': ('^NDX', 'NASDAQ 100 Index'),
    '^NDX': ('^NDX', 'NASDAQ 100 Index'),
    # VIX Volatility Index
    'VIX': ('^VIX', 'VIX Volatility Index'),
    '^VIX': ('^VIX', 'VIX Volatility Index'),
    # Russell 2000
    'RUT': ('^RUT', 'Russell 2000 Index'),
    '^RUT': ('^RUT', 'Russell 2000 Index'),
}


def is_us_index_code(code: str) -> bool:
    """
    Determine if the code is a US stock index symbol.

    Args:
        code: Stock/index code, e.g. 'SPX', 'DJI'

    Returns:
        True if it's a known US stock index symbol, False otherwise

    Examples:
        >>> is_us_index_code('SPX')
        True
        >>> is_us_index_code('AAPL')
        False
    """
    return (code or '').strip().upper() in US_INDEX_MAPPING


def is_us_stock_code(code: str) -> bool:
    """
    Determine if the code is a US stock symbol (excluding US indices).

    US stock codes are 1-5 uppercase letters, with optional .X suffix like BRK.B.
    US indices (SPX, DJI, etc.) are explicitly excluded.

    Args:
        code: Stock code, e.g. 'AAPL', 'TSLA', 'BRK.B'

    Returns:
        True if it's a US stock symbol, False otherwise

    Examples:
        >>> is_us_stock_code('AAPL')
        True
        >>> is_us_stock_code('TSLA')
        True
        >>> is_us_stock_code('BRK.B')
        True
        >>> is_us_stock_code('SPX')
        False
        >>> is_us_stock_code('600519')
        False
    """
    normalized = (code or '').strip().upper()
    # US indices are not stocks
    if normalized in US_INDEX_MAPPING:
        return False
    return bool(_US_STOCK_PATTERN.match(normalized))


def get_us_index_yf_symbol(code: str) -> tuple:
    """
    Get the Yahoo Finance symbol and display name for a US stock index.

    Args:
        code: User input, e.g. 'SPX', '^GSPC', 'DJI'

    Returns:
        (yf_symbol, name) tuple, returns (None, None) if not found.

    Examples:
        >>> get_us_index_yf_symbol('SPX')
        ('^GSPC', 'S&P 500 Index')
        >>> get_us_index_yf_symbol('AAPL')
        (None, None)
    """
    normalized = (code or '').strip().upper()
    return US_INDEX_MAPPING.get(normalized, (None, None))
