# -*- coding: utf-8 -*-
"""
===================================
Data Source Strategy Layer - Package Initialization
===================================

This package implements strategy pattern to manage multiple data sources:
1. Unified data fetch interface
2. Automatic failover
3. Anti-ban flow control strategies

Data source priority (dynamically adjusted):
[When TUSHARE_TOKEN is configured]
1. TushareFetcher (Priority 0) - Highest priority (dynamically promoted)
2. EfinanceFetcher (Priority 0) - Same priority level
3. AkshareFetcher (Priority 1) - via akshare library
4. PytdxFetcher (Priority 2) - via pytdx library (Tongdaxin)
5. BaostockFetcher (Priority 3) - via baostock library
6. YfinanceFetcher (Priority 4) - via yfinance library

[When TUSHARE_TOKEN is not configured]
1. EfinanceFetcher (Priority 0) - Highest priority, via efinance library
2. AkshareFetcher (Priority 1) - via akshare library
3. PytdxFetcher (Priority 2) - via pytdx library (Tongdaxin)
4. TushareFetcher (Priority 2) - via tushare library (unavailable)
5. BaostockFetcher (Priority 3) - via baostock library
6. YfinanceFetcher (Priority 4) - via yfinance library

Note: Lower priority number = higher priority; same priority sorted by initialization order
"""

from .base import BaseFetcher, DataFetcherManager
from .efinance_fetcher import EfinanceFetcher
from .akshare_fetcher import AkshareFetcher, is_hk_stock_code
from .tushare_fetcher import TushareFetcher
from .pytdx_fetcher import PytdxFetcher
from .baostock_fetcher import BaostockFetcher
from .yfinance_fetcher import YfinanceFetcher
from .us_index_mapping import is_us_index_code, is_us_stock_code, get_us_index_yf_symbol, US_INDEX_MAPPING

__all__ = [
    'BaseFetcher',
    'DataFetcherManager',
    'EfinanceFetcher',
    'AkshareFetcher',
    'TushareFetcher',
    'PytdxFetcher',
    'BaostockFetcher',
    'YfinanceFetcher',
    'is_us_index_code',
    'is_us_stock_code',
    'is_hk_stock_code',
    'get_us_index_yf_symbol',
    'US_INDEX_MAPPING',
]
