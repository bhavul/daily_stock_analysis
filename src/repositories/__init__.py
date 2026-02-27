# -*- coding: utf-8 -*-
"""
===================================
Data Access Layer Module Initialization
===================================

Responsibilities:
1. Export all Repository classes
"""

from src.repositories.analysis_repo import AnalysisRepository
from src.repositories.backtest_repo import BacktestRepository
from src.repositories.stock_repo import StockRepository

__all__ = [
    "AnalysisRepository",
    "BacktestRepository",
    "StockRepository",
]
