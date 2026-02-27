# -*- coding: utf-8 -*-
"""
===================================
Unified Realtime Quote Type Definitions & Circuit Breaker Mechanism
===================================

Design goals:
1. Unify realtime quote return structure across all data sources
2. Implement circuit breaker/cooldown mechanism to avoid repeated requests after consecutive failures
3. Support multi-source failover

Usage:
- All Fetcher's get_realtime_quote() uniformly return UnifiedRealtimeQuote
- CircuitBreaker manages circuit breaker state for each data source
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Union
from enum import Enum

logger = logging.getLogger(__name__)


# ============================================
# Common Type Conversion Utility Functions
# ============================================
# Design notes:
# Raw data types from different data sources are inconsistent (str/float/int/NaN).
# Use these functions for unified conversion to avoid duplicate definitions in each Fetcher.

def safe_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    """
    Safely convert to float

    Handling scenarios:
    - None / empty string -> default
    - pandas NaN / numpy NaN -> default
    - Numeric string -> float
    - Already numeric -> float

    Args:
        val: Value to convert
        default: Default value on conversion failure

    Returns:
        Converted float, or default value
    """
    try:
        if val is None:
            return default

        # Handle strings
        if isinstance(val, str):
            val = val.strip()
            if val == "" or val == "-" or val == "--":
                return default

        # Handle pandas/numpy NaN
        # Use math.isnan instead of pd.isna to avoid forcing pandas dependency
        import math
        try:
            if math.isnan(float(val)):
                return default
        except (ValueError, TypeError):
            pass

        return float(val)
    except (ValueError, TypeError):
        return default


def safe_int(val: Any, default: Optional[int] = None) -> Optional[int]:
    """
    Safely convert to integer

    First converts to float, then truncates to int, handling cases like "123.0"

    Args:
        val: Value to convert
        default: Default value on conversion failure

    Returns:
        Converted integer, or default value
    """
    f_val = safe_float(val, default=None)
    if f_val is not None:
        return int(f_val)
    return default


class RealtimeSource(Enum):
    """Realtime quote data source"""
    EFINANCE = "efinance"           # East Money (efinance library)
    AKSHARE_EM = "akshare_em"       # East Money (akshare library)
    AKSHARE_SINA = "akshare_sina"   # Sina Finance
    AKSHARE_QQ = "akshare_qq"       # Tencent Finance
    TUSHARE = "tushare"             # Tushare Pro
    TENCENT = "tencent"             # Tencent direct
    SINA = "sina"                   # Sina direct
    FALLBACK = "fallback"           # Degraded fallback


@dataclass
class UnifiedRealtimeQuote:
    """
    Unified realtime quote data structure

    Design principles:
    - Different data sources may return different fields; missing fields use None
    - Main flow uses getattr(quote, field, None) for access, ensuring compatibility
    - source field marks data origin for debugging
    """
    code: str
    name: str = ""
    source: RealtimeSource = RealtimeSource.FALLBACK

    # === Core Price Data (almost all sources have these) ===
    price: Optional[float] = None           # Latest price
    change_pct: Optional[float] = None      # Change percentage (%)
    change_amount: Optional[float] = None   # Change amount

    # === Volume/Price Indicators (some sources may lack these) ===
    volume: Optional[int] = None            # Volume (lots)
    amount: Optional[float] = None          # Amount (yuan)
    volume_ratio: Optional[float] = None    # Volume ratio
    turnover_rate: Optional[float] = None   # Turnover rate (%)
    amplitude: Optional[float] = None       # Amplitude (%)

    # === Price Range ===
    open_price: Optional[float] = None      # Opening price
    high: Optional[float] = None            # Highest price
    low: Optional[float] = None             # Lowest price
    pre_close: Optional[float] = None       # Previous close

    # === Valuation Indicators (only full-market interfaces like East Money have these) ===
    pe_ratio: Optional[float] = None        # P/E ratio (dynamic)
    pb_ratio: Optional[float] = None        # P/B ratio
    total_mv: Optional[float] = None        # Total market cap (yuan)
    circ_mv: Optional[float] = None         # Circulating market cap (yuan)

    # === Other Indicators ===
    change_60d: Optional[float] = None      # 60-day change (%)
    high_52w: Optional[float] = None        # 52-week high
    low_52w: Optional[float] = None         # 52-week low

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (filter out None values)"""
        result = {
            'code': self.code,
            'name': self.name,
            'source': self.source.value,
        }
        # Only add non-None fields
        optional_fields = [
            'price', 'change_pct', 'change_amount', 'volume', 'amount',
            'volume_ratio', 'turnover_rate', 'amplitude',
            'open_price', 'high', 'low', 'pre_close',
            'pe_ratio', 'pb_ratio', 'total_mv', 'circ_mv',
            'change_60d', 'high_52w', 'low_52w'
        ]
        for f in optional_fields:
            val = getattr(self, f, None)
            if val is not None:
                result[f] = val
        return result

    def has_basic_data(self) -> bool:
        """Check if basic price data is available"""
        return self.price is not None and self.price > 0

    def has_volume_data(self) -> bool:
        """Check if volume/price data is available"""
        return self.volume_ratio is not None or self.turnover_rate is not None


@dataclass
class ChipDistribution:
    """
    Chip distribution data

    Reflects holding cost distribution and profit status
    """
    code: str
    date: str = ""
    source: str = "akshare"

    # Profit status
    profit_ratio: float = 0.0     # Profit ratio (0-1)
    avg_cost: float = 0.0         # Average cost

    # Chip concentration
    cost_90_low: float = 0.0      # 90% chip cost lower bound
    cost_90_high: float = 0.0     # 90% chip cost upper bound
    concentration_90: float = 0.0  # 90% chip concentration (smaller = more concentrated)

    cost_70_low: float = 0.0      # 70% chip cost lower bound
    cost_70_high: float = 0.0     # 70% chip cost upper bound
    concentration_70: float = 0.0  # 70% chip concentration

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'code': self.code,
            'date': self.date,
            'source': self.source,
            'profit_ratio': self.profit_ratio,
            'avg_cost': self.avg_cost,
            'cost_90_low': self.cost_90_low,
            'cost_90_high': self.cost_90_high,
            'concentration_90': self.concentration_90,
            'concentration_70': self.concentration_70,
        }

    def get_chip_status(self, current_price: float) -> str:
        """
        Get chip status description

        Args:
            current_price: Current stock price

        Returns:
            Chip status description
        """
        status_parts = []

        # Profit ratio analysis
        if self.profit_ratio >= 0.9:
            status_parts.append("Extremely high profit positions (>90%)")
        elif self.profit_ratio >= 0.7:
            status_parts.append("High profit positions (70-90%)")
        elif self.profit_ratio >= 0.5:
            status_parts.append("Moderate profit positions (50-70%)")
        elif self.profit_ratio >= 0.3:
            status_parts.append("Significant trapped positions (>30%)")
        else:
            status_parts.append("Extremely heavy trapped positions (>70%)")

        # Chip concentration analysis (90% concentration < 10% means concentrated)
        if self.concentration_90 < 0.08:
            status_parts.append("Chips highly concentrated")
        elif self.concentration_90 < 0.15:
            status_parts.append("Chips relatively concentrated")
        elif self.concentration_90 < 0.25:
            status_parts.append("Moderate chip dispersion")
        else:
            status_parts.append("Chips relatively dispersed")

        # Cost vs current price relationship
        if current_price > 0 and self.avg_cost > 0:
            cost_diff = (current_price - self.avg_cost) / self.avg_cost * 100
            if cost_diff > 20:
                status_parts.append(f"Price {cost_diff:.1f}% above average cost")
            elif cost_diff > 5:
                status_parts.append(f"Price slightly above cost by {cost_diff:.1f}%")
            elif cost_diff > -5:
                status_parts.append("Price near average cost")
            else:
                status_parts.append(f"Price {abs(cost_diff):.1f}% below average cost")

        return ", ".join(status_parts)


class CircuitBreaker:
    """
    Circuit Breaker - Manages circuit breaker/cooldown state for data sources

    Strategy:
    - Enter circuit-broken state after N consecutive failures
    - Skip this data source during circuit-broken period
    - Automatically enter half-open state after cooldown period
    - In half-open state: single success fully recovers, failure continues circuit break

    State machine:
    CLOSED (normal) --N failures--> OPEN (circuit-broken) --cooldown elapsed--> HALF_OPEN (half-open)
    HALF_OPEN --success--> CLOSED
    HALF_OPEN --failure--> OPEN
    """

    # State constants
    CLOSED = "closed"      # Normal state
    OPEN = "open"          # Circuit-broken state (unavailable)
    HALF_OPEN = "half_open"  # Half-open state (exploratory request)

    def __init__(
        self,
        failure_threshold: int = 3,       # Consecutive failure count threshold
        cooldown_seconds: float = 300.0,  # Cooldown time (seconds), default 5 minutes
        half_open_max_calls: int = 1      # Max attempts in half-open state
    ):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.half_open_max_calls = half_open_max_calls

        # Per-source state {source_name: {state, failures, last_failure_time, half_open_calls}}
        self._states: Dict[str, Dict[str, Any]] = {}

    def _get_state(self, source: str) -> Dict[str, Any]:
        """Get or initialize data source state"""
        if source not in self._states:
            self._states[source] = {
                'state': self.CLOSED,
                'failures': 0,
                'last_failure_time': 0.0,
                'half_open_calls': 0
            }
        return self._states[source]

    def is_available(self, source: str) -> bool:
        """
        Check if data source is available

        Returns True if request can be attempted
        Returns False if this data source should be skipped
        """
        state = self._get_state(source)
        current_time = time.time()

        if state['state'] == self.CLOSED:
            return True

        if state['state'] == self.OPEN:
            # Check cooldown time
            time_since_failure = current_time - state['last_failure_time']
            if time_since_failure >= self.cooldown_seconds:
                # Cooldown complete, enter half-open state
                state['state'] = self.HALF_OPEN
                state['half_open_calls'] = 0
                logger.info(f"[Circuit Breaker] {source} cooldown complete, entering half-open state")
                return True
            else:
                remaining = self.cooldown_seconds - time_since_failure
                logger.debug(f"[Circuit Breaker] {source} in circuit-broken state, remaining cooldown: {remaining:.0f}s")
                return False

        if state['state'] == self.HALF_OPEN:
            # Limit request count in half-open state
            if state['half_open_calls'] < self.half_open_max_calls:
                return True
            return False

        return True

    def record_success(self, source: str) -> None:
        """Record successful request"""
        state = self._get_state(source)

        if state['state'] == self.HALF_OPEN:
            # Success in half-open state, fully recover
            logger.info(f"[Circuit Breaker] {source} half-open state request succeeded, recovering to normal")

        # Reset state
        state['state'] = self.CLOSED
        state['failures'] = 0
        state['half_open_calls'] = 0

    def record_failure(self, source: str, error: Optional[str] = None) -> None:
        """Record failed request"""
        state = self._get_state(source)
        current_time = time.time()

        state['failures'] += 1
        state['last_failure_time'] = current_time

        if state['state'] == self.HALF_OPEN:
            # Failure in half-open state, continue circuit break
            state['state'] = self.OPEN
            state['half_open_calls'] = 0
            logger.warning(f"[Circuit Breaker] {source} half-open state request failed, continuing circuit break {self.cooldown_seconds}s")
        elif state['failures'] >= self.failure_threshold:
            # Reached threshold, enter circuit-broken state
            state['state'] = self.OPEN
            logger.warning(f"[Circuit Breaker] {source} {state['failures']} consecutive failures, entering circuit-broken state "
                          f"(cooldown {self.cooldown_seconds}s)")
            if error:
                logger.warning(f"[Circuit Breaker] Last error: {error}")

    def get_status(self) -> Dict[str, str]:
        """Get all data source states"""
        return {source: info['state'] for source, info in self._states.items()}

    def reset(self, source: Optional[str] = None) -> None:
        """Reset circuit breaker state"""
        if source:
            if source in self._states:
                del self._states[source]
        else:
            self._states.clear()


# Global circuit breaker instance (realtime quote dedicated)
_realtime_circuit_breaker = CircuitBreaker(
    failure_threshold=3,      # Circuit break after 3 consecutive failures
    cooldown_seconds=300.0,   # 5-minute cooldown
    half_open_max_calls=1
)

# Chip interface circuit breaker (more conservative strategy since this interface is less stable)
_chip_circuit_breaker = CircuitBreaker(
    failure_threshold=2,      # Circuit break after 2 consecutive failures
    cooldown_seconds=600.0,   # 10-minute cooldown
    half_open_max_calls=1
)


def get_realtime_circuit_breaker() -> CircuitBreaker:
    """Get realtime quote circuit breaker"""
    return _realtime_circuit_breaker


def get_chip_circuit_breaker() -> CircuitBreaker:
    """Get chip interface circuit breaker"""
    return _chip_circuit_breaker
