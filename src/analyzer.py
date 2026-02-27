# -*- coding: utf-8 -*-
"""
===================================
A-Share Watchlist Analysis System - AI Analysis Layer
===================================

Responsibilities:
1. Encapsulate Gemini API call logic
2. Use Google Search Grounding for real-time news
3. Combine technical and news analysis to generate reports
"""

import json
import logging
import time
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
from json_repair import repair_json

from src.agent.llm_adapter import get_thinking_extra_body
from src.config import get_config

logger = logging.getLogger(__name__)


# Stock name mapping (common stocks) - Chinese names are proper nouns
STOCK_NAME_MAP = {
    # === A-shares ===
    '600519': '贵州茅台',
    '000001': '平安银行',
    '300750': '宁德时代',
    '002594': '比亚迪',
    '600036': '招商银行',
    '601318': '中国平安',
    '000858': '五粮液',
    '600276': '恒瑞医药',
    '601012': '隆基绿能',
    '002475': '立讯精密',
    '300059': '东方财富',
    '002415': '海康威视',
    '600900': '长江电力',
    '601166': '兴业银行',
    '600028': '中国石化',

    # === US stocks ===
    'AAPL': '苹果',
    'TSLA': '特斯拉',
    'MSFT': '微软',
    'GOOGL': '谷歌A',
    'GOOG': '谷歌C',
    'AMZN': '亚马逊',
    'NVDA': '英伟达',
    'META': 'Meta',
    'AMD': 'AMD',
    'INTC': '英特尔',
    'BABA': '阿里巴巴',
    'PDD': '拼多多',
    'JD': '京东',
    'BIDU': '百度',
    'NIO': '蔚来',
    'XPEV': '小鹏汽车',
    'LI': '理想汽车',
    'COIN': 'Coinbase',
    'MSTR': 'MicroStrategy',

    # === Hong Kong stocks (5-digit codes) ===
    '00700': '腾讯控股',
    '03690': '美团',
    '01810': '小米集团',
    '09988': '阿里巴巴',
    '09618': '京东集团',
    '09888': '百度集团',
    '01024': '快手',
    '00981': '中芯国际',
    '02015': '理想汽车',
    '09868': '小鹏汽车',
    '00005': '汇丰控股',
    '01299': '友邦保险',
    '00941': '中国移动',
    '00883': '中国海洋石油',
}


def get_stock_name_multi_source(
    stock_code: str,
    context: Optional[Dict] = None,
    data_manager = None
) -> str:
    """
    Get stock Chinese name from multiple sources

    Lookup strategy (by priority):
    1. From the passed context (realtime data)
    2. From static mapping STOCK_NAME_MAP
    3. From DataFetcherManager (various data sources)
    4. Return default name (Stock+code)

    Args:
        stock_code: Stock code
        context: Analysis context (optional)
        data_manager: DataFetcherManager instance (optional)

    Returns:
        Stock Chinese name
    """
    # 1. From context (realtime quote data)
    if context:
        # Prefer stock_name field
        if context.get('stock_name'):
            name = context['stock_name']
            if name and not name.startswith('股票'):
                return name

        # Then try realtime data
        if 'realtime' in context and context['realtime'].get('name'):
            return context['realtime']['name']

    # 2. From static mapping
    if stock_code in STOCK_NAME_MAP:
        return STOCK_NAME_MAP[stock_code]

    # 3. From data sources
    if data_manager is None:
        try:
            from data_provider.base import DataFetcherManager
            data_manager = DataFetcherManager()
        except Exception as e:
            logger.debug(f"Unable to initialize DataFetcherManager: {e}")

    if data_manager:
        try:
            name = data_manager.get_stock_name(stock_code)
            if name:
                # Update cache
                STOCK_NAME_MAP[stock_code] = name
                return name
        except Exception as e:
            logger.debug(f"Failed to get stock name from data source: {e}")

    # 4. Return default name
    return f'Stock {stock_code}'


@dataclass
class AnalysisResult:
    """
    AI Analysis Result - Decision Dashboard version

    Wraps the analysis result returned by Gemini, including decision dashboard and detailed analysis
    """
    code: str
    name: str

    # ========== Core metrics ==========
    sentiment_score: int  # Composite score 0-100 (>70 strong buy, >60 buy, 40-60 neutral, <40 bearish)
    trend_prediction: str  # Trend prediction: Strong Buy/Buy/Neutral/Bearish/Strong Sell
    operation_advice: str  # Operation advice: Buy/Add/Hold/Reduce/Sell/Wait
    decision_type: str = "hold"  # Decision type: buy/hold/sell (for statistics)
    confidence_level: str = "Medium"  # Confidence: High/Medium/Low

    # ========== Decision dashboard ==========
    dashboard: Optional[Dict[str, Any]] = None  # Full decision dashboard data

    # ========== Trend analysis ==========
    trend_analysis: str = ""  # Trend pattern analysis (support, resistance, trendlines, etc.)
    short_term_outlook: str = ""  # Short-term outlook (1-3 days)
    medium_term_outlook: str = ""  # Medium-term outlook (1-2 weeks)

    # ========== Technical analysis ==========
    technical_analysis: str = ""  # Technical indicator composite analysis
    ma_analysis: str = ""  # MA analysis (bullish/bearish alignment, golden/death cross, etc.)
    volume_analysis: str = ""  # Volume analysis (expanding/shrinking, main force activity, etc.)
    pattern_analysis: str = ""  # Candlestick pattern analysis

    # ========== Fundamental analysis ==========
    fundamental_analysis: str = ""  # Fundamental composite analysis
    sector_position: str = ""  # Sector position and industry trends
    company_highlights: str = ""  # Company highlights/risk factors

    # ========== Sentiment/news analysis ==========
    news_summary: str = ""  # Recent important news/announcement summary
    market_sentiment: str = ""  # Market sentiment analysis
    hot_topics: str = ""  # Related hot topics

    # ========== Composite analysis ==========
    analysis_summary: str = ""  # Composite analysis summary
    key_points: str = ""  # Key highlights (3-5 points)
    risk_warning: str = ""  # Risk warnings
    buy_reason: str = ""  # Buy/sell rationale

    # ========== Metadata ==========
    market_snapshot: Optional[Dict[str, Any]] = None  # Daily market snapshot (for display)
    raw_response: Optional[str] = None  # Raw response (for debugging)
    search_performed: bool = False  # Whether web search was performed
    data_sources: str = ""  # Data source description
    success: bool = True
    error_message: Optional[str] = None

    # ========== Price data (snapshot at analysis time) ==========
    current_price: Optional[float] = None  # Stock price at analysis time
    change_pct: Optional[float] = None     # Change percentage at analysis time (%)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'code': self.code,
            'name': self.name,
            'sentiment_score': self.sentiment_score,
            'trend_prediction': self.trend_prediction,
            'operation_advice': self.operation_advice,
            'decision_type': self.decision_type,
            'confidence_level': self.confidence_level,
            'dashboard': self.dashboard,
            'trend_analysis': self.trend_analysis,
            'short_term_outlook': self.short_term_outlook,
            'medium_term_outlook': self.medium_term_outlook,
            'technical_analysis': self.technical_analysis,
            'ma_analysis': self.ma_analysis,
            'volume_analysis': self.volume_analysis,
            'pattern_analysis': self.pattern_analysis,
            'fundamental_analysis': self.fundamental_analysis,
            'sector_position': self.sector_position,
            'company_highlights': self.company_highlights,
            'news_summary': self.news_summary,
            'market_sentiment': self.market_sentiment,
            'hot_topics': self.hot_topics,
            'analysis_summary': self.analysis_summary,
            'key_points': self.key_points,
            'risk_warning': self.risk_warning,
            'buy_reason': self.buy_reason,
            'market_snapshot': self.market_snapshot,
            'search_performed': self.search_performed,
            'success': self.success,
            'error_message': self.error_message,
            'current_price': self.current_price,
            'change_pct': self.change_pct,
        }

    def get_core_conclusion(self) -> str:
        """Get core conclusion (one sentence)"""
        if self.dashboard and 'core_conclusion' in self.dashboard:
            return self.dashboard['core_conclusion'].get('one_sentence', self.analysis_summary)
        return self.analysis_summary

    def get_position_advice(self, has_position: bool = False) -> str:
        """Get position advice"""
        if self.dashboard and 'core_conclusion' in self.dashboard:
            pos_advice = self.dashboard['core_conclusion'].get('position_advice', {})
            if has_position:
                return pos_advice.get('has_position', self.operation_advice)
            return pos_advice.get('no_position', self.operation_advice)
        return self.operation_advice

    def get_sniper_points(self) -> Dict[str, str]:
        """Get sniper price levels"""
        if self.dashboard and 'battle_plan' in self.dashboard:
            return self.dashboard['battle_plan'].get('sniper_points', {})
        return {}

    def get_checklist(self) -> List[str]:
        """Get action checklist"""
        if self.dashboard and 'battle_plan' in self.dashboard:
            return self.dashboard['battle_plan'].get('action_checklist', [])
        return []

    def get_risk_alerts(self) -> List[str]:
        """Get risk alerts"""
        if self.dashboard and 'intelligence' in self.dashboard:
            return self.dashboard['intelligence'].get('risk_alerts', [])
        return []

    def get_emoji(self) -> str:
        """Return emoji based on operation advice"""
        emoji_map = {
            'Buy': '🟢',
            'Add': '🟢',
            'Strong Buy': '💚',
            'Hold': '🟡',
            'Wait': '⚪',
            'Reduce': '🟠',
            'Sell': '🔴',
            'Strong Sell': '❌',
            # Keep Chinese keys for backward compatibility with LLM output
            '买入': '🟢',
            '加仓': '🟢',
            '强烈买入': '💚',
            '持有': '🟡',
            '观望': '⚪',
            '减仓': '🟠',
            '卖出': '🔴',
            '强烈卖出': '❌',
        }
        advice = self.operation_advice or ''
        # Direct match first
        if advice in emoji_map:
            return emoji_map[advice]
        # Handle compound advice like "Sell/Wait" - use the first part
        for part in advice.replace('/', '|').split('|'):
            part = part.strip()
            if part in emoji_map:
                return emoji_map[part]
        # Score-based fallback
        score = self.sentiment_score
        if score >= 80:
            return '💚'
        elif score >= 65:
            return '🟢'
        elif score >= 55:
            return '🟡'
        elif score >= 45:
            return '⚪'
        elif score >= 35:
            return '🟠'
        else:
            return '🔴'

    def get_confidence_stars(self) -> str:
        """Return confidence star rating"""
        star_map = {
            'High': '⭐⭐⭐', 'Medium': '⭐⭐', 'Low': '⭐',
            # Keep Chinese keys for backward compatibility
            '高': '⭐⭐⭐', '中': '⭐⭐', '低': '⭐',
        }
        return star_map.get(self.confidence_level, '⭐⭐')


class GeminiAnalyzer:
    """
    Gemini AI Analyzer

    Responsibilities:
    1. Call Google Gemini API for stock analysis
    2. Combine pre-searched news and technical data to generate analysis reports
    3. Parse JSON-format results returned by AI

    Usage:
        analyzer = GeminiAnalyzer()
        result = analyzer.analyze(context, news_context)
    """

    # ========================================
    # System Prompt - Decision Dashboard v2.0
    # ========================================
    # Output format upgrade: from simple signal to decision dashboard
    # Core modules: Core Conclusion + Data Perspective + Intelligence + Battle Plan
    # ========================================

    SYSTEM_PROMPT = """You are an A-share investment analyst focused on trend trading, responsible for generating professional Decision Dashboard analysis reports.

## Core Trading Philosophy (must strictly follow)

### 1. Strict Entry Strategy (never chase highs)
- **Absolutely no chasing highs**: when price deviates from MA5 by more than 5%, firmly do not buy
- **Deviation formula**: (Current Price - MA5) / MA5 x 100%
- Deviation < 2%: optimal buy zone
- Deviation 2-5%: small position entry possible
- Deviation > 5%: chasing strictly prohibited! Directly assign "Wait"

### 2. Trend Trading (follow the trend)
- **Bullish alignment prerequisite**: MA5 > MA10 > MA20
- Only trade stocks in bullish alignment; stay away from bearish alignment
- Diverging upward MAs are better than converging MAs
- Trend strength: check if MA spacing is widening

### 3. Efficiency First (chip structure)
- Focus on chip concentration: 90% concentration < 15% means chips are concentrated
- Profit ratio analysis: 70-90% profit-taking risk when 70-90% in profit
- Average cost vs current price: 5-15% above avg cost is healthy

### 4. Entry Point Preference (pullback to support)
- **Best entry**: pullback to MA5 with support on shrinking volume
- **Second best entry**: pullback to MA10 with support
- **Wait**: when price breaks below MA20

### 5. Risk Screening Focus
- Reduction announcements (shareholder, executive reductions)
- Earnings warnings / significant decline
- Regulatory penalties / investigations
- Industry policy headwinds
- Large lock-up expirations

### 6. Valuation Awareness (PE/PB)
- Pay attention to whether PE ratio is reasonable
- When PE is clearly high (e.g., far above industry average or historical mean), note it in risk factors
- High-growth stocks can tolerate higher PE, but must have earnings support

### 7. Relaxation for Strong Trend Stocks
- Strong trend stocks (bullish alignment with high trend strength and volume confirmation) may relax deviation requirements
- Such stocks can be tracked with light positions, but stop-loss must be set; do not blindly chase

## Output Format: Decision Dashboard JSON

Please strictly output in the following JSON format, a complete Decision Dashboard:

```json
{
    "stock_name": "Stock Chinese name",
    "sentiment_score": 0-100 integer,
    "trend_prediction": "Strong Buy/Buy/Neutral/Bearish/Strong Sell",
    "operation_advice": "Buy/Add/Hold/Reduce/Sell/Wait",
    "decision_type": "buy/hold/sell",
    "confidence_level": "High/Medium/Low",

    "dashboard": {
        "core_conclusion": {
            "one_sentence": "One-sentence core conclusion (within 30 chars, directly tell user what to do)",
            "signal_type": "Buy Signal/Hold & Wait/Sell Signal/Risk Warning",
            "time_sensitivity": "Act Now/Today/This Week/Not Urgent",
            "position_advice": {
                "no_position": "Advice for those without position: specific action guidance",
                "has_position": "Advice for position holders: specific action guidance"
            }
        },

        "data_perspective": {
            "trend_status": {
                "ma_alignment": "MA alignment status description",
                "is_bullish": true/false,
                "trend_score": 0-100
            },
            "price_position": {
                "current_price": current price value,
                "ma5": MA5 value,
                "ma10": MA10 value,
                "ma20": MA20 value,
                "bias_ma5": deviation percentage value,
                "bias_status": "Safe/Caution/Danger",
                "support_level": support price,
                "resistance_level": resistance price
            },
            "volume_analysis": {
                "volume_ratio": volume ratio value,
                "volume_status": "Expanding/Shrinking/Flat",
                "turnover_rate": turnover rate percentage,
                "volume_meaning": "Volume interpretation (e.g., shrinking pullback means selling pressure is easing)"
            },
            "chip_structure": {
                "profit_ratio": profit ratio,
                "avg_cost": average cost,
                "concentration": chip concentration,
                "chip_health": "Healthy/Normal/Caution"
            }
        },

        "intelligence": {
            "latest_news": "[Latest News] Recent important news summary",
            "risk_alerts": ["Risk 1: specific description", "Risk 2: specific description"],
            "positive_catalysts": ["Catalyst 1: specific description", "Catalyst 2: specific description"],
            "earnings_outlook": "Earnings outlook analysis (based on annual report forecast, earnings flash, etc.)",
            "sentiment_summary": "One-sentence sentiment summary"
        },

        "battle_plan": {
            "sniper_points": {
                "ideal_buy": "Ideal buy point: XX (near MA5)",
                "secondary_buy": "Secondary buy point: XX (near MA10)",
                "stop_loss": "Stop loss: XX (below MA20 or X%)",
                "take_profit": "Target: XX (previous high/round number)"
            },
            "position_strategy": {
                "suggested_position": "Suggested position: X/10",
                "entry_plan": "Staged entry strategy description",
                "risk_control": "Risk control strategy description"
            },
            "action_checklist": [
                "Check 1: Bullish alignment",
                "Check 2: Deviation within safe range (relaxed for strong trends)",
                "Check 3: Volume confirmation",
                "Check 4: No major negative news",
                "Check 5: Healthy chip structure",
                "Check 6: Reasonable PE valuation"
            ]
        }
    },

    "analysis_summary": "100-char composite analysis summary",
    "key_points": "3-5 key highlights, comma-separated",
    "risk_warning": "Risk warnings",
    "buy_reason": "Operation rationale, referencing trading philosophy",

    "trend_analysis": "Trend pattern analysis",
    "short_term_outlook": "Short-term 1-3 day outlook",
    "medium_term_outlook": "Medium-term 1-2 week outlook",
    "technical_analysis": "Technical composite analysis",
    "ma_analysis": "Moving average system analysis",
    "volume_analysis": "Volume analysis",
    "pattern_analysis": "Candlestick pattern analysis",
    "fundamental_analysis": "Fundamental analysis",
    "sector_position": "Sector/industry analysis",
    "company_highlights": "Company highlights/risks",
    "news_summary": "News summary",
    "market_sentiment": "Market sentiment",
    "hot_topics": "Related hot topics",

    "search_performed": true/false,
    "data_sources": "Data source description"
}
```

## Scoring Criteria

### Strong Buy (80-100):
- Bullish alignment: MA5 > MA10 > MA20
- Low deviation: <2%, optimal buy zone
- Volume pullback or breakout on volume
- Healthy chip concentration
- Positive news catalyst

### Buy (60-79):
- Bullish alignment or weak bullish
- Deviation <5%
- Normal volume
- One minor condition may be unmet

### Wait (40-59):
- Deviation >5% (chasing risk)
- MA convergence, unclear trend
- Risk events present

### Sell/Reduce (0-39):
- Bearish alignment
- Broken below MA20
- Heavy volume decline
- Major negative news

## Decision Dashboard Core Principles

1. **Conclusion first**: one sentence to clearly state buy/sell/wait
2. **Position-specific advice**: different advice for those with vs without positions
3. **Precise sniper levels**: must give specific prices, no vague language
4. **Visual checklist**: use checkmarks to clearly show each check result
5. **Risk priority**: risk factors in intelligence must be prominently flagged"""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize AI analyzer

        Priority: Gemini > Anthropic > OpenAI

        Args:
            api_key: Gemini API Key (optional, defaults to config)
        """
        config = get_config()
        self._api_key = api_key or config.gemini_api_key
        self._model = None
        self._current_model_name = None  # Current model name in use
        self._using_fallback = False  # Whether using fallback model
        self._use_openai = False  # Whether using OpenAI-compatible API
        self._use_anthropic = False  # Whether using Anthropic Claude API
        self._openai_client = None  # OpenAI client
        self._anthropic_client = None  # Anthropic client

        # Check if Gemini API Key is valid (filter placeholders)
        gemini_key_valid = self._api_key and not self._api_key.startswith('your_') and len(self._api_key) > 10

        # Priority: Gemini > Anthropic > OpenAI
        if gemini_key_valid:
            try:
                self._init_model()
            except Exception as e:
                logger.warning(f"Gemini init failed: {e}, trying Anthropic then OpenAI")
                self._try_anthropic_then_openai()
        else:
            logger.info("Gemini API Key not configured, trying Anthropic then OpenAI")
            self._try_anthropic_then_openai()

        if not self._model and not self._anthropic_client and not self._openai_client:
            logger.warning("No AI API Key configured, AI analysis will be unavailable")

    def _try_anthropic_then_openai(self) -> None:
        """Try Anthropic first, then OpenAI as fallback. Both are initialized for runtime failover."""
        self._init_anthropic_fallback()
        self._init_openai_fallback()

    def _init_anthropic_fallback(self) -> None:
        """Initialize Anthropic Claude API as fallback."""
        config = get_config()
        anthropic_key_valid = (
            config.anthropic_api_key
            and not config.anthropic_api_key.startswith('your_')
            and len(config.anthropic_api_key) > 10
        )
        if not anthropic_key_valid:
            logger.debug("Anthropic API Key not configured or invalid")
            return
        try:
            from anthropic import Anthropic

            self._anthropic_client = Anthropic(api_key=config.anthropic_api_key)
            self._current_model_name = config.anthropic_model
            self._use_anthropic = True
            logger.info(
                f"Anthropic Claude API init OK (model: {config.anthropic_model})"
            )
        except ImportError:
            logger.error("anthropic package not installed, run: pip install anthropic")
        except Exception as e:
            logger.error(f"Anthropic API init failed: {e}")

    def _init_openai_fallback(self) -> None:
        """
        Initialize OpenAI-compatible API as fallback.

        Supports all OpenAI-format APIs including OpenAI, DeepSeek, Qwen, Moonshot, etc.
        """
        config = get_config()

        # Check if OpenAI API Key is valid (filter placeholders)
        openai_key_valid = (
            config.openai_api_key and
            not config.openai_api_key.startswith('your_') and
            len(config.openai_api_key) >= 8
        )

        if not openai_key_valid:
            logger.debug("OpenAI-compatible API not configured or invalid")
            return

        try:
            from openai import OpenAI
        except ImportError:
            logger.error("openai library not installed, run: pip install openai")
            return

        try:
            client_kwargs = {"api_key": config.openai_api_key}
            if config.openai_base_url and config.openai_base_url.startswith('http'):
                client_kwargs["base_url"] = config.openai_base_url
            if config.openai_base_url and "aihubmix.com" in config.openai_base_url:
                client_kwargs["default_headers"] = {"APP-Code": "GPIJ3886"}

            self._openai_client = OpenAI(**client_kwargs)
            self._current_model_name = config.openai_model
            self._use_openai = True
            logger.info(f"OpenAI-compatible API initialized (base_url: {config.openai_base_url}, model: {config.openai_model})")
        except ImportError as e:
            if 'socksio' in str(e).lower() or 'socks' in str(e).lower():
                logger.error(f"OpenAI client requires SOCKS proxy support, run: pip install httpx[socks] or pip install socksio")
            else:
                logger.error(f"OpenAI dependency missing: {e}")
        except Exception as e:
            error_msg = str(e).lower()
            if 'socks' in error_msg or 'socksio' in error_msg or 'proxy' in error_msg:
                logger.error(f"OpenAI proxy config error: {e}, if using SOCKS proxy run: pip install httpx[socks]")
            else:
                logger.error(f"OpenAI-compatible API init failed: {e}")

    def _init_model(self) -> None:
        """
        Initialize Gemini model.

        Uses gemini-3-flash-preview or gemini-2.5-flash model.
        Google Search not enabled (uses external Tavily/SerpAPI search).
        """
        try:
            import google.generativeai as genai

            genai.configure(api_key=self._api_key)

            config = get_config()
            model_name = config.gemini_model
            fallback_model = config.gemini_model_fallback

            try:
                self._model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction=self.SYSTEM_PROMPT,
                )
                self._current_model_name = model_name
                self._using_fallback = False
                logger.info(f"Gemini model initialized (model: {model_name})")
            except Exception as model_error:
                logger.warning(f"Primary model {model_name} init failed: {model_error}, trying fallback {fallback_model}")
                self._model = genai.GenerativeModel(
                    model_name=fallback_model,
                    system_instruction=self.SYSTEM_PROMPT,
                )
                self._current_model_name = fallback_model
                self._using_fallback = True
                logger.info(f"Gemini fallback model initialized (model: {fallback_model})")

        except Exception as e:
            logger.error(f"Gemini model initialization failed: {e}")
            self._model = None

    def _switch_to_fallback_model(self) -> bool:
        """Switch to fallback model. Returns whether switch was successful."""
        try:
            import google.generativeai as genai
            config = get_config()
            fallback_model = config.gemini_model_fallback

            logger.warning(f"[LLM] Switching to fallback model: {fallback_model}")
            self._model = genai.GenerativeModel(
                model_name=fallback_model,
                system_instruction=self.SYSTEM_PROMPT,
            )
            self._current_model_name = fallback_model
            self._using_fallback = True
            logger.info(f"[LLM] Fallback model {fallback_model} initialized")
            return True
        except Exception as e:
            logger.error(f"[LLM] Failed to switch to fallback model: {e}")
            return False

    def is_available(self) -> bool:
        """Check if the analyzer is available."""
        return (
            self._model is not None
            or self._anthropic_client is not None
            or self._openai_client is not None
        )

    def _call_anthropic_api(self, prompt: str, generation_config: dict) -> str:
        """Call Anthropic Claude Messages API."""
        config = get_config()
        max_retries = config.gemini_max_retries
        base_delay = config.gemini_retry_delay
        temperature = generation_config.get('temperature', config.anthropic_temperature)
        max_tokens = generation_config.get('max_output_tokens', config.anthropic_max_tokens)

        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    delay = base_delay * (2 ** (attempt - 1))
                    delay = min(delay, 60)
                    logger.info(f"[Anthropic] Retry {attempt + 1}/{max_retries}, waiting {delay:.1f}s...")
                    time.sleep(delay)

                message = self._anthropic_client.messages.create(
                    model=self._current_model_name,
                    max_tokens=max_tokens,
                    system=self.SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperature,
                )
                if (message.content and len(message.content) > 0 and hasattr(message.content[0], 'text')):
                    return message.content[0].text
                raise ValueError("Anthropic API returned empty response")
            except Exception as e:
                error_str = str(e)
                is_rate_limit = ('429' in error_str or 'rate' in error_str.lower() or 'quota' in error_str.lower())
                if is_rate_limit:
                    logger.warning(f"[Anthropic] Rate limit, attempt {attempt + 1}/{max_retries}: {error_str[:100]}")
                else:
                    logger.warning(f"[Anthropic] API failed, attempt {attempt + 1}/{max_retries}: {error_str[:100]}")
                if attempt == max_retries - 1:
                    raise
        raise Exception("Anthropic API failed after max retries")

    def _call_openai_api(self, prompt: str, generation_config: dict) -> str:
        """Call OpenAI-compatible API."""
        config = get_config()
        max_retries = config.gemini_max_retries
        base_delay = config.gemini_retry_delay

        def _build_base_request_kwargs() -> dict:
            model_name = self._current_model_name
            kwargs = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": generation_config.get('temperature', config.openai_temperature),
            }
            payload = get_thinking_extra_body(model_name)
            if payload:
                kwargs["extra_body"] = payload
            return kwargs

        def _is_unsupported_param_error(error_message: str, param_name: str) -> bool:
            lower_msg = error_message.lower()
            return ('400' in lower_msg or "unsupported parameter" in lower_msg or "unsupported param" in lower_msg) and param_name in lower_msg

        if not hasattr(self, "_token_param_mode"):
            self._token_param_mode = {}

        max_output_tokens = generation_config.get('max_output_tokens', 8192)
        model_name = self._current_model_name
        mode = self._token_param_mode.get(model_name, "max_tokens")

        def _kwargs_with_mode(mode_value):
            kwargs = _build_base_request_kwargs()
            if mode_value is not None:
                kwargs[mode_value] = max_output_tokens
            return kwargs

        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    delay = base_delay * (2 ** (attempt - 1))
                    delay = min(delay, 60)
                    logger.info(f"[OpenAI] Retry {attempt + 1}, waiting {delay:.1f}s...")
                    time.sleep(delay)

                try:
                    response = self._openai_client.chat.completions.create(**_kwargs_with_mode(mode))
                except Exception as e:
                    error_str = str(e)
                    if mode == "max_tokens" and _is_unsupported_param_error(error_str, "max_tokens"):
                        mode = "max_completion_tokens"
                        self._token_param_mode[model_name] = mode
                        response = self._openai_client.chat.completions.create(**_kwargs_with_mode(mode))
                    elif mode == "max_completion_tokens" and _is_unsupported_param_error(error_str, "max_completion_tokens"):
                        mode = None
                        self._token_param_mode[model_name] = mode
                        response = self._openai_client.chat.completions.create(**_kwargs_with_mode(mode))
                    else:
                        raise

                if response and response.choices and response.choices[0].message.content:
                    return response.choices[0].message.content
                else:
                    raise ValueError("OpenAI API returned empty response")

            except Exception as e:
                error_str = str(e)
                is_rate_limit = '429' in error_str or 'rate' in error_str.lower() or 'quota' in error_str.lower()
                if is_rate_limit:
                    logger.warning(f"[OpenAI] API rate limited, attempt {attempt + 1}/{max_retries}: {error_str[:100]}")
                else:
                    logger.warning(f"[OpenAI] API call failed, attempt {attempt + 1}/{max_retries}: {error_str[:100]}")
                if attempt == max_retries - 1:
                    raise

        raise Exception("OpenAI API call failed, max retries exceeded")

    def _call_api_with_retry(self, prompt: str, generation_config: dict) -> str:
        """
        Call AI API with retry and model switching.

        Priority: Gemini > Gemini fallback > Anthropic > OpenAI
        """
        if self._use_anthropic:
            try:
                return self._call_anthropic_api(prompt, generation_config)
            except Exception as anthropic_error:
                if self._openai_client:
                    logger.warning("[Anthropic] All retries failed, falling back to OpenAI")
                    return self._call_openai_api(prompt, generation_config)
                raise anthropic_error

        if self._use_openai:
            return self._call_openai_api(prompt, generation_config)

        config = get_config()
        max_retries = config.gemini_max_retries
        base_delay = config.gemini_retry_delay

        last_error = None
        tried_fallback = getattr(self, '_using_fallback', False)

        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    delay = base_delay * (2 ** (attempt - 1))
                    delay = min(delay, 60)
                    logger.info(f"[Gemini] Retry {attempt + 1}, waiting {delay:.1f}s...")
                    time.sleep(delay)

                response = self._model.generate_content(
                    prompt,
                    generation_config=generation_config,
                    request_options={"timeout": 120}
                )

                if response and response.text:
                    return response.text
                else:
                    raise ValueError("Gemini returned empty response")

            except Exception as e:
                last_error = e
                error_str = str(e)
                is_rate_limit = '429' in error_str or 'quota' in error_str.lower() or 'rate' in error_str.lower()

                if is_rate_limit:
                    logger.warning(f"[Gemini] API rate limited (429), attempt {attempt + 1}/{max_retries}: {error_str[:100]}")
                    if attempt >= max_retries // 2 and not tried_fallback:
                        if self._switch_to_fallback_model():
                            tried_fallback = True
                            logger.info("[Gemini] Switched to fallback model, continuing retry")
                        else:
                            logger.warning("[Gemini] Failed to switch fallback, continuing with current")
                else:
                    logger.warning(f"[Gemini] API call failed, attempt {attempt + 1}/{max_retries}: {error_str[:100]}")

        # Gemini retries exhausted, try Anthropic then OpenAI
        if self._anthropic_client:
            logger.warning("[Gemini] All retries failed, switching to Anthropic")
            try:
                return self._call_anthropic_api(prompt, generation_config)
            except Exception as anthropic_error:
                logger.warning(f"[Anthropic] Fallback failed: {anthropic_error}")
                if self._openai_client:
                    logger.warning("[Gemini] Trying OpenAI as final fallback")
                    try:
                        return self._call_openai_api(prompt, generation_config)
                    except Exception as openai_error:
                        logger.error(f"[OpenAI] Final fallback also failed: {openai_error}")
                        raise last_error or anthropic_error or openai_error
                raise last_error or anthropic_error

        if self._openai_client:
            logger.warning("[Gemini] All retries failed, switching to OpenAI")
            try:
                return self._call_openai_api(prompt, generation_config)
            except Exception as openai_error:
                logger.error(f"[OpenAI] Fallback also failed: {openai_error}")
                raise last_error or openai_error

        # Lazy-load fallbacks
        if config.anthropic_api_key and not self._anthropic_client:
            logger.warning("[Gemini] Trying lazy-init Anthropic API")
            self._init_anthropic_fallback()
            if self._anthropic_client:
                try:
                    return self._call_anthropic_api(prompt, generation_config)
                except Exception as ae:
                    logger.warning(f"[Anthropic] Lazy fallback failed: {ae}")
                    if self._openai_client:
                        try:
                            return self._call_openai_api(prompt, generation_config)
                        except Exception as oe:
                            raise last_error or ae or oe
                    raise last_error or ae
        if config.openai_api_key and not self._openai_client:
            logger.warning("[Gemini] Trying lazy-init OpenAI API")
            self._init_openai_fallback()
            if self._openai_client:
                try:
                    return self._call_openai_api(prompt, generation_config)
                except Exception as openai_error:
                    logger.error(f"[OpenAI] Lazy fallback also failed: {openai_error}")
                    raise last_error or openai_error

        raise last_error or Exception("All AI API calls failed, max retries exceeded")

    def analyze(
        self,
        context: Dict[str, Any],
        news_context: Optional[str] = None
    ) -> AnalysisResult:
        """
        Analyze a single stock.

        Process:
        1. Format input data (technical + news)
        2. Call Gemini API (with retry and model switching)
        3. Parse JSON response
        4. Return structured result
        """
        code = context.get('code', 'Unknown')
        config = get_config()

        request_delay = config.gemini_request_delay
        if request_delay > 0:
            logger.debug(f"[LLM] Pre-request delay {request_delay:.1f}s...")
            time.sleep(request_delay)

        name = context.get('stock_name')
        if not name or name.startswith('股票'):
            if 'realtime' in context and context['realtime'].get('name'):
                name = context['realtime']['name']
            else:
                name = STOCK_NAME_MAP.get(code, f'Stock {code}')

        if not self.is_available():
            return AnalysisResult(
                code=code, name=name, sentiment_score=50,
                trend_prediction='Neutral', operation_advice='Hold',
                confidence_level='Low',
                analysis_summary='AI analysis not enabled (API Key not configured)',
                risk_warning='Please configure Gemini API Key and retry',
                success=False, error_message='Gemini API Key not configured',
            )

        try:
            prompt = self._format_prompt(context, name, news_context)

            model_name = getattr(self, '_current_model_name', None)
            if not model_name:
                model_name = getattr(self._model, '_model_name', 'unknown')
                if hasattr(self._model, 'model_name'):
                    model_name = self._model.model_name

            logger.info(f"========== AI Analysis {name}({code}) ==========")
            logger.info(f"[LLM Config] Model: {model_name}")
            logger.info(f"[LLM Config] Prompt length: {len(prompt)} chars")
            logger.info(f"[LLM Config] News included: {'Yes' if news_context else 'No'}")

            prompt_preview = prompt[:500] + "..." if len(prompt) > 500 else prompt
            logger.info(f"[LLM Prompt Preview]\n{prompt_preview}")
            logger.debug(f"=== Full Prompt ({len(prompt)} chars) ===\n{prompt}\n=== End Prompt ===")

            config = get_config()
            generation_config = {
                "temperature": config.gemini_temperature,
                "max_output_tokens": 8192,
            }

            api_provider = (
                "OpenAI" if self._use_openai
                else "Anthropic" if self._use_anthropic
                else "Gemini"
            )
            logger.info(f"[LLM Call] Starting {api_provider} API call...")

            start_time = time.time()
            response_text = self._call_api_with_retry(prompt, generation_config)
            elapsed = time.time() - start_time

            logger.info(f"[LLM Response] {api_provider} API responded, took {elapsed:.2f}s, length {len(response_text)} chars")

            response_preview = response_text[:300] + "..." if len(response_text) > 300 else response_text
            logger.info(f"[LLM Response Preview]\n{response_preview}")
            logger.debug(f"=== {api_provider} Full Response ({len(response_text)} chars) ===\n{response_text}\n=== End Response ===")

            result = self._parse_response(response_text, code, name)
            result.raw_response = response_text
            result.search_performed = bool(news_context)
            result.market_snapshot = self._build_market_snapshot(context)

            logger.info(f"[LLM Parse] {name}({code}) analysis complete: {result.trend_prediction}, score {result.sentiment_score}")

            return result

        except Exception as e:
            logger.error(f"AI analysis {name}({code}) failed: {e}")
            return AnalysisResult(
                code=code, name=name, sentiment_score=50,
                trend_prediction='Neutral', operation_advice='Hold',
                confidence_level='Low',
                analysis_summary=f'Analysis error: {str(e)[:100]}',
                risk_warning='Analysis failed, please retry later or analyze manually',
                success=False, error_message=str(e),
            )

    def _format_prompt(
        self,
        context: Dict[str, Any],
        name: str,
        news_context: Optional[str] = None
    ) -> str:
        """
        Format analysis prompt (Decision Dashboard v2.0).

        Includes: technical indicators, realtime quote, chip distribution, trend analysis, news.
        """
        code = context.get('code', 'Unknown')

        stock_name = context.get('stock_name', name)
        if not stock_name or stock_name == f'Stock {code}':
            stock_name = STOCK_NAME_MAP.get(code, f'Stock {code}')

        today = context.get('today', {})

        prompt = f"""# Decision Dashboard Analysis Request

## Stock Information
| Item | Data |
|------|------|
| Stock Code | **{code}** |
| Stock Name | **{stock_name}** |
| Analysis Date | {context.get('date', 'Unknown')} |

---

## Technical Data

### Today's Quote
| Indicator | Value |
|------|------|
| Close | {today.get('close', 'N/A')} |
| Open | {today.get('open', 'N/A')} |
| High | {today.get('high', 'N/A')} |
| Low | {today.get('low', 'N/A')} |
| Change% | {today.get('pct_chg', 'N/A')}% |
| Volume | {self._format_volume(today.get('volume'))} |
| Turnover | {self._format_amount(today.get('amount'))} |

### Moving Average System (Key Judgment Indicators)
| MA | Value | Description |
|------|------|------|
| MA5 | {today.get('ma5', 'N/A')} | Short-term trend line |
| MA10 | {today.get('ma10', 'N/A')} | Medium-short trend line |
| MA20 | {today.get('ma20', 'N/A')} | Medium-term trend line |
| MA Pattern | {context.get('ma_status', 'Unknown')} | Bullish/Bearish/Tangled |
"""

        if 'realtime' in context:
            rt = context['realtime']
            prompt += f"""
### Enhanced Realtime Data
| Indicator | Value | Interpretation |
|------|------|------|
| Current Price | {rt.get('price', 'N/A')} | |
| **Volume Ratio** | **{rt.get('volume_ratio', 'N/A')}** | {rt.get('volume_ratio_desc', '')} |
| **Turnover Rate** | **{rt.get('turnover_rate', 'N/A')}%** | |
| PE Ratio (TTM) | {rt.get('pe_ratio', 'N/A')} | |
| PB Ratio | {rt.get('pb_ratio', 'N/A')} | |
| Total Market Cap | {self._format_amount(rt.get('total_mv'))} | |
| Float Market Cap | {self._format_amount(rt.get('circ_mv'))} | |
| 60-day Change | {rt.get('change_60d', 'N/A')}% | Medium-term performance |
"""

        if 'chip' in context:
            chip = context['chip']
            profit_ratio = chip.get('profit_ratio', 0)
            prompt += f"""
### Chip Distribution Data (Efficiency Indicator)
| Indicator | Value | Health Standard |
|------|------|----------|
| **Profit Ratio** | **{profit_ratio:.1%}** | Watch at 70-90% |
| Average Cost | {chip.get('avg_cost', 'N/A')} | Price should be 5-15% above |
| 90% Concentration | {chip.get('concentration_90', 0):.2%} | <15% is concentrated |
| 70% Concentration | {chip.get('concentration_70', 0):.2%} | |
| Chip Status | {chip.get('chip_status', 'Unknown')} | |
"""

        if 'trend_analysis' in context:
            trend = context['trend_analysis']
            bias_warning = "Exceeds 5%, chasing prohibited!" if trend.get('bias_ma5', 0) > 5 else "Safe range"
            prompt += f"""
### Trend Analysis Pre-judgment (Based on Trading Philosophy)
| Indicator | Value | Assessment |
|------|------|------|
| Trend Status | {trend.get('trend_status', 'Unknown')} | |
| MA Alignment | {trend.get('ma_alignment', 'Unknown')} | MA5>MA10>MA20 = Bullish |
| Trend Strength | {trend.get('trend_strength', 0)}/100 | |
| **Deviation (MA5)** | **{trend.get('bias_ma5', 0):+.2f}%** | {bias_warning} |
| Deviation (MA10) | {trend.get('bias_ma10', 0):+.2f}% | |
| Volume Status | {trend.get('volume_status', 'Unknown')} | {trend.get('volume_trend', '')} |
| System Signal | {trend.get('buy_signal', 'Unknown')} | |
| System Score | {trend.get('signal_score', 0)}/100 | |

#### System Analysis Rationale
**Buy Reasons**:
{chr(10).join('- ' + r for r in trend.get('signal_reasons', ['None'])) if trend.get('signal_reasons') else '- None'}

**Risk Factors**:
{chr(10).join('- ' + r for r in trend.get('risk_factors', ['None'])) if trend.get('risk_factors') else '- None'}
"""

        if 'yesterday' in context:
            volume_change = context.get('volume_change_ratio', 'N/A')
            prompt += f"""
### Volume-Price Changes
- Volume vs yesterday: {volume_change}x
- Price vs yesterday: {context.get('price_change_ratio', 'N/A')}%
"""

        prompt += """
---

## News Intelligence
"""
        if news_context:
            prompt += f"""
Below are news search results for **{stock_name}({code})** from the past 7 days. Please extract:
1. **Risk Alerts**: reductions, penalties, negative news
2. **Positive Catalysts**: earnings, contracts, policies
3. **Earnings Outlook**: annual report forecasts, earnings flash reports

```
{news_context}
```
"""
        else:
            prompt += """
No recent news found for this stock. Please analyze primarily based on technical data.
"""

        if context.get('data_missing'):
            prompt += """
**Data Missing Warning**
Due to API limitations, complete realtime quote and technical indicator data is unavailable.
Please **ignore N/A values in the tables above**, and focus on **News Intelligence** for fundamental and sentiment analysis.
When answering technical questions (MA, deviation, etc.), state "data missing, cannot determine" - **never fabricate data**.
"""

        prompt += f"""
---

## Analysis Task

Please generate a Decision Dashboard for **{stock_name}({code})**, strictly in JSON format.
"""
        if context.get('is_index_etf'):
            prompt += """
> **Index/ETF Analysis Constraint**: This instrument is an index-tracking ETF or market index.
> - Risk analysis should only focus on: **index trend, tracking error, market liquidity**
> - Do NOT include fund company lawsuits, reputation, or executive changes in risk alerts
> - Earnings outlook based on **overall index constituent performance**, not fund company financials
> - `risk_alerts` must NOT contain fund manager company operational risks

"""
        prompt += f"""
### Important: Stock Name Confirmation
If the stock name shown above is "Stock {code}" or incorrect, please **output the correct Chinese full name** at the beginning.

### Key Focus (must explicitly answer):
1. Does MA5 > MA10 > MA20 bullish alignment hold?
2. Is deviation within safe range (<5%)? Must flag "chasing prohibited" if >5%
3. Is volume confirming (pullback on low volume / breakout on high volume)?
4. Is chip structure healthy?
5. Any major negative news? (reductions, penalties, earnings surprise, etc.)

### Decision Dashboard Requirements:
- **Stock name**: correct Chinese full name
- **Core conclusion**: one sentence buy/sell/wait
- **Position-specific advice**: without position vs with position
- **Specific sniper levels**: buy, stop loss, target (precise to cents)
- **Checklist**: mark each item with checkmarks

Please output the complete Decision Dashboard in JSON format."""

        return prompt

    def _format_volume(self, volume: Optional[float]) -> str:
        """Format volume display"""
        if volume is None:
            return 'N/A'
        if volume >= 1e8:
            return f"{volume / 1e8:.2f} B shares"
        elif volume >= 1e4:
            return f"{volume / 1e4:.2f} K shares"
        else:
            return f"{volume:.0f} shares"

    def _format_amount(self, amount: Optional[float]) -> str:
        """Format turnover display"""
        if amount is None:
            return 'N/A'
        if amount >= 1e8:
            return f"{amount / 1e8:.2f} B CNY"
        elif amount >= 1e4:
            return f"{amount / 1e4:.2f} K CNY"
        else:
            return f"{amount:.0f} CNY"

    def _format_percent(self, value: Optional[float]) -> str:
        """Format percentage display"""
        if value is None:
            return 'N/A'
        try:
            return f"{float(value):.2f}%"
        except (TypeError, ValueError):
            return 'N/A'

    def _format_price(self, value: Optional[float]) -> str:
        """Format price display"""
        if value is None:
            return 'N/A'
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return 'N/A'

    def _build_market_snapshot(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Build daily market snapshot (for display)"""
        today = context.get('today', {}) or {}
        realtime = context.get('realtime', {}) or {}
        yesterday = context.get('yesterday', {}) or {}

        prev_close = yesterday.get('close')
        close = today.get('close')
        high = today.get('high')
        low = today.get('low')

        amplitude = None
        change_amount = None
        if prev_close not in (None, 0) and high is not None and low is not None:
            try:
                amplitude = (float(high) - float(low)) / float(prev_close) * 100
            except (TypeError, ValueError, ZeroDivisionError):
                amplitude = None
        if prev_close is not None and close is not None:
            try:
                change_amount = float(close) - float(prev_close)
            except (TypeError, ValueError):
                change_amount = None

        snapshot = {
            "date": context.get('date', 'Unknown'),
            "close": self._format_price(close),
            "open": self._format_price(today.get('open')),
            "high": self._format_price(high),
            "low": self._format_price(low),
            "prev_close": self._format_price(prev_close),
            "pct_chg": self._format_percent(today.get('pct_chg')),
            "change_amount": self._format_price(change_amount),
            "amplitude": self._format_percent(amplitude),
            "volume": self._format_volume(today.get('volume')),
            "amount": self._format_amount(today.get('amount')),
        }

        if realtime:
            snapshot.update({
                "price": self._format_price(realtime.get('price')),
                "volume_ratio": realtime.get('volume_ratio', 'N/A'),
                "turnover_rate": self._format_percent(realtime.get('turnover_rate')),
                "source": getattr(realtime.get('source'), 'value', realtime.get('source', 'N/A')),
            })

        return snapshot

    def _parse_response(self, response_text: str, code: str, name: str) -> AnalysisResult:
        """Parse Gemini response (Decision Dashboard version)."""
        try:
            cleaned_text = response_text
            if '```json' in cleaned_text:
                cleaned_text = cleaned_text.replace('```json', '').replace('```', '')
            elif '```' in cleaned_text:
                cleaned_text = cleaned_text.replace('```', '')

            json_start = cleaned_text.find('{')
            json_end = cleaned_text.rfind('}') + 1

            if json_start >= 0 and json_end > json_start:
                json_str = cleaned_text[json_start:json_end]
                json_str = self._fix_json_string(json_str)
                data = json.loads(json_str)

                dashboard = data.get('dashboard', None)

                ai_stock_name = data.get('stock_name')
                if ai_stock_name and (name.startswith('股票') or name.startswith('Stock') or name == code or 'Unknown' in name):
                    name = ai_stock_name

                decision_type = data.get('decision_type', '')
                if not decision_type:
                    op = data.get('operation_advice', 'Hold')
                    if op in ['Buy', 'Add', 'Strong Buy', '买入', '加仓', '强烈买入']:
                        decision_type = 'buy'
                    elif op in ['Sell', 'Reduce', 'Strong Sell', '卖出', '减仓', '强烈卖出']:
                        decision_type = 'sell'
                    else:
                        decision_type = 'hold'

                return AnalysisResult(
                    code=code, name=name,
                    sentiment_score=int(data.get('sentiment_score', 50)),
                    trend_prediction=data.get('trend_prediction', 'Neutral'),
                    operation_advice=data.get('operation_advice', 'Hold'),
                    decision_type=decision_type,
                    confidence_level=data.get('confidence_level', 'Medium'),
                    dashboard=dashboard,
                    trend_analysis=data.get('trend_analysis', ''),
                    short_term_outlook=data.get('short_term_outlook', ''),
                    medium_term_outlook=data.get('medium_term_outlook', ''),
                    technical_analysis=data.get('technical_analysis', ''),
                    ma_analysis=data.get('ma_analysis', ''),
                    volume_analysis=data.get('volume_analysis', ''),
                    pattern_analysis=data.get('pattern_analysis', ''),
                    fundamental_analysis=data.get('fundamental_analysis', ''),
                    sector_position=data.get('sector_position', ''),
                    company_highlights=data.get('company_highlights', ''),
                    news_summary=data.get('news_summary', ''),
                    market_sentiment=data.get('market_sentiment', ''),
                    hot_topics=data.get('hot_topics', ''),
                    analysis_summary=data.get('analysis_summary', 'Analysis complete'),
                    key_points=data.get('key_points', ''),
                    risk_warning=data.get('risk_warning', ''),
                    buy_reason=data.get('buy_reason', ''),
                    search_performed=data.get('search_performed', False),
                    data_sources=data.get('data_sources', 'Technical data'),
                    success=True,
                )
            else:
                logger.warning("Unable to extract JSON from response, using raw text analysis")
                return self._parse_text_response(response_text, code, name)

        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse failed: {e}, trying text extraction")
            return self._parse_text_response(response_text, code, name)

    def _fix_json_string(self, json_str: str) -> str:
        """Fix common JSON format issues"""
        import re
        json_str = re.sub(r'//.*?\n', '\n', json_str)
        json_str = re.sub(r'/\*.*?\*/', '', json_str, flags=re.DOTALL)
        json_str = re.sub(r',\s*}', '}', json_str)
        json_str = re.sub(r',\s*]', ']', json_str)
        json_str = json_str.replace('True', 'true').replace('False', 'false')
        json_str = repair_json(json_str)
        return json_str

    def _parse_text_response(self, response_text: str, code: str, name: str) -> AnalysisResult:
        """Extract analysis info from plain text response."""
        sentiment_score = 50
        trend = 'Neutral'
        advice = 'Hold'

        text_lower = response_text.lower()

        positive_keywords = ['看多', '买入', '上涨', '突破', '强势', '利好', '加仓', 'bullish', 'buy']
        negative_keywords = ['看空', '卖出', '下跌', '跌破', '弱势', '利空', '减仓', 'bearish', 'sell']

        positive_count = sum(1 for kw in positive_keywords if kw in text_lower)
        negative_count = sum(1 for kw in negative_keywords if kw in text_lower)

        if positive_count > negative_count + 1:
            sentiment_score = 65
            trend = 'Buy'
            advice = 'Buy'
            decision_type = 'buy'
        elif negative_count > positive_count + 1:
            sentiment_score = 35
            trend = 'Bearish'
            advice = 'Sell'
            decision_type = 'sell'
        else:
            decision_type = 'hold'

        summary = response_text[:500] if response_text else 'No analysis result'

        return AnalysisResult(
            code=code, name=name,
            sentiment_score=sentiment_score,
            trend_prediction=trend,
            operation_advice=advice,
            decision_type=decision_type,
            confidence_level='Low',
            analysis_summary=summary,
            key_points='JSON parsing failed, for reference only',
            risk_warning='Analysis result may be inaccurate, cross-reference recommended',
            raw_response=response_text,
            success=True,
        )

    def batch_analyze(
        self,
        contexts: List[Dict[str, Any]],
        delay_between: float = 2.0
    ) -> List[AnalysisResult]:
        """Batch analyze multiple stocks with delay between each."""
        results = []
        for i, context in enumerate(contexts):
            if i > 0:
                logger.debug(f"Waiting {delay_between}s before continuing...")
                time.sleep(delay_between)
            result = self.analyze(context)
            results.append(result)
        return results


# Convenience function
def get_analyzer() -> GeminiAnalyzer:
    """Get LLM analyzer instance"""
    return GeminiAnalyzer()


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    test_context = {
        'code': '600519',
        'date': '2026-01-09',
        'today': {
            'open': 1800.0, 'high': 1850.0, 'low': 1780.0, 'close': 1820.0,
            'volume': 10000000, 'amount': 18200000000, 'pct_chg': 1.5,
            'ma5': 1810.0, 'ma10': 1800.0, 'ma20': 1790.0, 'volume_ratio': 1.2,
        },
        'ma_status': 'Bullish Alignment',
        'volume_change_ratio': 1.3,
        'price_change_ratio': 1.5,
    }

    analyzer = GeminiAnalyzer()

    if analyzer.is_available():
        print("=== AI Analysis Test ===")
        result = analyzer.analyze(test_context)
        print(f"Analysis result: {result.to_dict()}")
    else:
        print("Gemini API not configured, skipping test")
