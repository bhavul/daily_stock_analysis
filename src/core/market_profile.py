# -*- coding: utf-8 -*-
"""
Market Review Region Configuration

Defines metadata for each market region including indices, news search terms,
prompt hints, etc. Used by MarketAnalyzer to switch between A-share/US stock
market review behavior by region.
"""

from dataclasses import dataclass
from typing import List


@dataclass
class MarketProfile:
    """Market review region configuration"""

    region: str  # "cn" | "us"
    # Index code used to determine overall market trend; cn uses SSE 000001, us uses S&P SPX
    mood_index_code: str
    # News search keywords
    news_queries: List[str]
    # Index commentary prompt hint
    prompt_index_hint: str
    # Whether market overview includes advance/decline counts, limit up/down (A-share yes, US no)
    has_market_stats: bool
    # Whether market overview includes sector rankings (A-share yes, US not yet)
    has_sector_rankings: bool


CN_PROFILE = MarketProfile(
    region="cn",
    mood_index_code="000001",
    news_queries=[
        "A股 大盘 复盘",
        "股市 行情 分析",
        "A股 市场 热点 板块",
    ],
    prompt_index_hint="Analyze the trend characteristics of each index including SSE, SZSE, and ChiNext",
    has_market_stats=True,
    has_sector_rankings=True,
)

US_PROFILE = MarketProfile(
    region="us",
    mood_index_code="SPX",
    news_queries=[
        "美股 大盘",
        "US stock market",
        "S&P 500 NASDAQ",
    ],
    prompt_index_hint="Analyze the trend characteristics of each index including S&P 500, NASDAQ, and Dow Jones",
    has_market_stats=False,
    has_sector_rankings=False,
)


def get_profile(region: str) -> MarketProfile:
    """Return the MarketProfile for the given region"""
    if region == "us":
        return US_PROFILE
    return CN_PROFILE
