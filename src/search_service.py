# -*- coding: utf-8 -*-
"""
===================================
Stock Analysis System - Search Service Module
===================================

Responsibilities:
1. Provide a unified news search interface
2. Support multiple search engines (Tavily, SerpAPI, Bocha, Brave)
3. Multi-key load balancing and failover
4. Search result caching and formatting
"""

import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from itertools import cycle
import requests
from newspaper import Article, Config

from data_provider.us_index_mapping import is_us_index_code

logger = logging.getLogger(__name__)


def fetch_url_content(url: str, timeout: int = 5) -> str:
    """
    Fetch web page body content from a URL (using newspaper3k).
    """
    try:
        # Configure newspaper3k
        config = Config()
        config.browser_user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        config.request_timeout = timeout
        config.fetch_images = False  # Don't download images
        config.memoize_articles = False # Don't cache

        article = Article(url, config=config, language='zh') # Default Chinese, but supports others
        article.download()
        article.parse()

        # Get body text
        text = article.text.strip()

        # Simple post-processing: remove blank lines
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        text = '\n'.join(lines)

        return text[:1500]  # Limit return length (slightly more than bs4 since newspaper parses cleaner)
    except Exception as e:
        logger.debug(f"Fetch content failed for {url}: {e}")

    return ""


@dataclass
class SearchResult:
    """Search result data class"""
    title: str
    snippet: str  # Summary
    url: str
    source: str  # Source website
    published_date: Optional[str] = None

    def to_text(self) -> str:
        """Convert to text format"""
        date_str = f" ({self.published_date})" if self.published_date else ""
        return f"[{self.source}] {self.title}{date_str}\n{self.snippet}"


@dataclass
class SearchResponse:
    """Search response"""
    query: str
    results: List[SearchResult]
    provider: str  # Search engine used
    success: bool = True
    error_message: Optional[str] = None
    search_time: float = 0.0  # Search duration (seconds)

    def to_context(self, max_results: int = 5) -> str:
        """Convert search results to context for AI analysis"""
        if not self.success or not self.results:
            return f"Search for '{self.query}' found no relevant results."

        lines = [f"[Search Results for '{self.query}'] (Source: {self.provider})"]
        for i, result in enumerate(self.results[:max_results], 1):
            lines.append(f"\n{i}. {result.to_text()}")

        return "\n".join(lines)


class BaseSearchProvider(ABC):
    """Search engine base class"""

    def __init__(self, api_keys: List[str], name: str):
        """
        Initialize search engine.

        Args:
            api_keys: List of API keys (supports multiple keys for load balancing)
            name: Search engine name
        """
        self._api_keys = api_keys
        self._name = name
        self._key_cycle = cycle(api_keys) if api_keys else None
        self._key_usage: Dict[str, int] = {key: 0 for key in api_keys}
        self._key_errors: Dict[str, int] = {key: 0 for key in api_keys}

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_available(self) -> bool:
        """Check if any API key is available"""
        return bool(self._api_keys)

    def _get_next_key(self) -> Optional[str]:
        """
        Get next available API key (load balancing).

        Strategy: round-robin + skip keys with too many errors
        """
        if not self._key_cycle:
            return None

        # Try all keys at most
        for _ in range(len(self._api_keys)):
            key = next(self._key_cycle)
            # Skip keys with too many errors (more than 3)
            if self._key_errors.get(key, 0) < 3:
                return key

        # All keys have issues, reset error counts and return the first one
        logger.warning(f"[{self._name}] All API keys have error records, resetting error counts")
        self._key_errors = {key: 0 for key in self._api_keys}
        return self._api_keys[0] if self._api_keys else None

    def _record_success(self, key: str) -> None:
        """Record successful usage"""
        self._key_usage[key] = self._key_usage.get(key, 0) + 1
        # Reduce error count after success
        if key in self._key_errors and self._key_errors[key] > 0:
            self._key_errors[key] -= 1

    def _record_error(self, key: str) -> None:
        """Record error"""
        self._key_errors[key] = self._key_errors.get(key, 0) + 1
        logger.warning(f"[{self._name}] API Key {key[:8]}... error count: {self._key_errors[key]}")

    @abstractmethod
    def _do_search(self, query: str, api_key: str, max_results: int, days: int = 7) -> SearchResponse:
        """Execute search (implemented by subclasses)"""
        pass

    def search(self, query: str, max_results: int = 5, days: int = 7) -> SearchResponse:
        """
        Execute search.

        Args:
            query: Search keywords
            max_results: Maximum number of results to return
            days: Time range in days for recent search (default 7 days)

        Returns:
            SearchResponse object
        """
        api_key = self._get_next_key()
        if not api_key:
            return SearchResponse(
                query=query,
                results=[],
                provider=self._name,
                success=False,
                error_message=f"{self._name} API key not configured"
            )

        start_time = time.time()
        try:
            response = self._do_search(query, api_key, max_results, days=days)
            response.search_time = time.time() - start_time

            if response.success:
                self._record_success(api_key)
                logger.info(f"[{self._name}] Search '{query}' succeeded, returned {len(response.results)} results, took {response.search_time:.2f}s")
            else:
                self._record_error(api_key)

            return response

        except Exception as e:
            self._record_error(api_key)
            elapsed = time.time() - start_time
            logger.error(f"[{self._name}] Search '{query}' failed: {e}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self._name,
                success=False,
                error_message=str(e),
                search_time=elapsed
            )


class TavilySearchProvider(BaseSearchProvider):
    """
    Tavily Search Engine

    Features:
    - Search API optimized for AI/LLM
    - Free tier: 1000 requests per month
    - Returns structured search results

    Docs: https://docs.tavily.com/
    """

    def __init__(self, api_keys: List[str]):
        super().__init__(api_keys, "Tavily")

    def _do_search(self, query: str, api_key: str, max_results: int, days: int = 7) -> SearchResponse:
        """Execute Tavily search"""
        try:
            from tavily import TavilyClient
        except ImportError:
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message="tavily-python not installed, run: pip install tavily-python"
            )

        try:
            client = TavilyClient(api_key=api_key)

            # Execute search (optimized: use advanced depth, limit to recent days)
            response = client.search(
                query=query,
                search_depth="advanced",  # advanced for more results
                max_results=max_results,
                include_answer=False,
                include_raw_content=False,
                days=days,  # Search content from recent days
            )

            # Log raw response
            logger.info(f"[Tavily] Search complete, query='{query}', returned {len(response.get('results', []))} results")
            logger.debug(f"[Tavily] Raw response: {response}")

            # Parse results
            results = []
            for item in response.get('results', []):
                results.append(SearchResult(
                    title=item.get('title', ''),
                    snippet=item.get('content', '')[:500],  # Truncate to 500 chars
                    url=item.get('url', ''),
                    source=self._extract_domain(item.get('url', '')),
                    published_date=item.get('published_date'),
                ))

            return SearchResponse(
                query=query,
                results=results,
                provider=self.name,
                success=True,
            )

        except Exception as e:
            error_msg = str(e)
            # Check if it's a quota issue
            if 'rate limit' in error_msg.lower() or 'quota' in error_msg.lower():
                error_msg = f"API quota exhausted: {error_msg}"

            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL as source"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc.replace('www.', '')
            return domain or 'Unknown Source'
        except Exception:
            return 'Unknown Source'


class SerpAPISearchProvider(BaseSearchProvider):
    """
    SerpAPI Search Engine

    Features:
    - Supports Google, Bing, Baidu and other search engines
    - Free tier: 100 requests per month
    - Returns real search results

    Docs: https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis
    """

    def __init__(self, api_keys: List[str]):
        super().__init__(api_keys, "SerpAPI")

    def _do_search(self, query: str, api_key: str, max_results: int, days: int = 7) -> SearchResponse:
        """Execute SerpAPI search"""
        try:
            from serpapi import GoogleSearch
        except ImportError:
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message="google-search-results not installed, run: pip install google-search-results"
            )

        try:
            # Determine time range parameter tbs
            tbs = "qdr:w"  # Default: one week
            if days <= 1:
                tbs = "qdr:d"  # Past 24 hours
            elif days <= 7:
                tbs = "qdr:w"  # Past week
            elif days <= 30:
                tbs = "qdr:m"  # Past month
            else:
                tbs = "qdr:y"  # Past year

            # Use Google Search (get Knowledge Graph, Answer Box, etc.)
            params = {
                "engine": "google",
                "q": query,
                "api_key": api_key,
                "google_domain": "google.com.hk", # Use Hong Kong Google for better Chinese support
                "hl": "zh-cn",  # Chinese interface
                "gl": "cn",     # China region preference
                "tbs": tbs,     # Time range limit
                "num": max_results # Requested result count (note: Google API may not strictly follow this)
            }

            search = GoogleSearch(params)
            response = search.get_dict()

            # Log raw response
            logger.debug(f"[SerpAPI] Raw response keys: {response.keys()}")

            # Parse results
            results = []

            # 1. Parse Knowledge Graph
            kg = response.get('knowledge_graph', {})
            if kg:
                title = kg.get('title', 'Knowledge Graph')
                desc = kg.get('description', '')

                # Extract additional properties
                details = []
                for key in ['type', 'founded', 'headquarters', 'employees', 'ceo']:
                    val = kg.get(key)
                    if val:
                        details.append(f"{key}: {val}")

                snippet = f"{desc}\n" + " | ".join(details) if details else desc

                results.append(SearchResult(
                    title=f"[Knowledge Graph] {title}",
                    snippet=snippet,
                    url=kg.get('source', {}).get('link', ''),
                    source="Google Knowledge Graph"
                ))

            # 2. Parse Answer Box (Featured Answer / Quote Card)
            ab = response.get('answer_box', {})
            if ab:
                ab_title = ab.get('title', 'Featured Answer')
                ab_snippet = ""

                # Finance-type answer
                if ab.get('type') == 'finance_results':
                    stock = ab.get('stock', '')
                    price = ab.get('price', '')
                    currency = ab.get('currency', '')
                    movement = ab.get('price_movement', {})
                    mv_val = movement.get('percentage', 0)
                    mv_dir = movement.get('movement', '')

                    ab_title = f"[Quote Card] {stock}"
                    ab_snippet = f"Price: {price} {currency}\nChange: {mv_dir} {mv_val}%"

                    # Extract table data
                    if 'table' in ab:
                        table_data = []
                        for row in ab['table']:
                            if 'name' in row and 'value' in row:
                                table_data.append(f"{row['name']}: {row['value']}")
                        if table_data:
                            ab_snippet += "\n" + "; ".join(table_data)

                # Plain text answer
                elif 'snippet' in ab:
                    ab_snippet = ab.get('snippet', '')
                    list_items = ab.get('list', [])
                    if list_items:
                        ab_snippet += "\n" + "\n".join([f"- {item}" for item in list_items])

                elif 'answer' in ab:
                    ab_snippet = ab.get('answer', '')

                if ab_snippet:
                    results.append(SearchResult(
                        title=f"[Featured Answer] {ab_title}",
                        snippet=ab_snippet,
                        url=ab.get('link', '') or ab.get('displayed_link', ''),
                        source="Google Answer Box"
                    ))

            # 3. Parse Related Questions
            rqs = response.get('related_questions', [])
            for rq in rqs[:3]: # Take top 3
                question = rq.get('question', '')
                snippet = rq.get('snippet', '')
                link = rq.get('link', '')

                if question and snippet:
                     results.append(SearchResult(
                        title=f"[Related Question] {question}",
                        snippet=snippet,
                        url=link,
                        source="Google Related Questions"
                     ))

            # 4. Parse Organic Results
            organic_results = response.get('organic_results', [])

            for item in organic_results[:max_results]:
                link = item.get('link', '')
                snippet = item.get('snippet', '')

                # Enhancement: parse web page body if needed
                # Strategy: if snippet is too short, or to get more info, fetch the page
                # Here we try to fetch body for all results, but limit to first 1000 chars for performance
                content = ""
                if link:
                   try:
                       fetched_content = fetch_url_content(link, timeout=5)
                       if fetched_content:
                           # If body content was fetched, append to snippet or replace it
                           # Here we choose to append, preserving the original snippet
                           content = fetched_content
                           if len(content) > 500:
                               snippet = f"{snippet}\n\n[Page Details]\n{content[:500]}..."
                           else:
                               snippet = f"{snippet}\n\n[Page Details]\n{content}"
                   except Exception as e:
                       logger.debug(f"[SerpAPI] Fetch content failed: {e}")

                results.append(SearchResult(
                    title=item.get('title', ''),
                    snippet=snippet[:1000], # Limit total length
                    url=link,
                    source=item.get('source', self._extract_domain(link)),
                    published_date=item.get('date'),
                ))

            return SearchResponse(
                query=query,
                results=results,
                provider=self.name,
                success=True,
            )

        except Exception as e:
            error_msg = str(e)
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc.replace('www.', '') or 'Unknown Source'
        except Exception:
            return 'Unknown Source'


class BochaSearchProvider(BaseSearchProvider):
    """
    Bocha Search Engine

    Features:
    - AI-optimized Chinese search API
    - Accurate results with complete summaries
    - Supports time range filtering and AI summaries
    - Compatible with Bing Search API format

    Docs: https://bocha-ai.feishu.cn/wiki/RXEOw02rFiwzGSkd9mUcqoeAnNK
    """

    def __init__(self, api_keys: List[str]):
        super().__init__(api_keys, "Bocha")

    def _do_search(self, query: str, api_key: str, max_results: int, days: int = 7) -> SearchResponse:
        """Execute Bocha search"""
        try:
            import requests
        except ImportError:
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message="requests not installed, run: pip install requests"
            )

        try:
            # API endpoint
            url = "https://api.bocha.cn/v1/web-search"

            # Request headers
            headers = {
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            }

            # Determine time range
            freshness = "oneWeek"
            if days <= 1:
                freshness = "oneDay"
            elif days <= 7:
                freshness = "oneWeek"
            elif days <= 30:
                freshness = "oneMonth"
            else:
                freshness = "oneYear"

            # Request parameters (strictly following API docs)
            payload = {
                "query": query,
                "freshness": freshness,  # Dynamic time range
                "summary": True,  # Enable AI summary
                "count": min(max_results, 50)  # Maximum 50 results
            }

            # Execute search
            response = requests.post(url, headers=headers, json=payload, timeout=10)

            # Check HTTP status code
            if response.status_code != 200:
                # Try to parse error message
                try:
                    if response.headers.get('content-type', '').startswith('application/json'):
                        error_data = response.json()
                        error_message = error_data.get('message', response.text)
                    else:
                        error_message = response.text
                except Exception:
                    error_message = response.text

                # Handle by error code
                if response.status_code == 403:
                    error_msg = f"Insufficient balance: {error_message}"
                elif response.status_code == 401:
                    error_msg = f"Invalid API key: {error_message}"
                elif response.status_code == 400:
                    error_msg = f"Bad request parameters: {error_message}"
                elif response.status_code == 429:
                    error_msg = f"Rate limit reached: {error_message}"
                else:
                    error_msg = f"HTTP {response.status_code}: {error_message}"

                logger.warning(f"[Bocha] Search failed: {error_msg}")

                return SearchResponse(
                    query=query,
                    results=[],
                    provider=self.name,
                    success=False,
                    error_message=error_msg
                )

            # Parse response
            try:
                data = response.json()
            except ValueError as e:
                error_msg = f"Response JSON parse failed: {str(e)}"
                logger.error(f"[Bocha] {error_msg}")
                return SearchResponse(
                    query=query,
                    results=[],
                    provider=self.name,
                    success=False,
                    error_message=error_msg
                )

            # Check response code
            if data.get('code') != 200:
                error_msg = data.get('msg') or f"API returned error code: {data.get('code')}"
                return SearchResponse(
                    query=query,
                    results=[],
                    provider=self.name,
                    success=False,
                    error_message=error_msg
                )

            # Log raw response
            logger.info(f"[Bocha] Search complete, query='{query}'")
            logger.debug(f"[Bocha] Raw response: {data}")

            # Parse search results
            results = []
            web_pages = data.get('data', {}).get('webPages', {})
            value_list = web_pages.get('value', [])

            for item in value_list[:max_results]:
                # Prefer summary (AI summary), fallback to snippet
                snippet = item.get('summary') or item.get('snippet', '')

                # Truncate summary length
                if snippet:
                    snippet = snippet[:500]

                results.append(SearchResult(
                    title=item.get('name', ''),
                    snippet=snippet,
                    url=item.get('url', ''),
                    source=item.get('siteName') or self._extract_domain(item.get('url', '')),
                    published_date=item.get('datePublished'),  # UTC+8 format, no conversion needed
                ))

            logger.info(f"[Bocha] Successfully parsed {len(results)} results")

            return SearchResponse(
                query=query,
                results=results,
                provider=self.name,
                success=True,
            )

        except requests.exceptions.Timeout:
            error_msg = "Request timeout"
            logger.error(f"[Bocha] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )
        except requests.exceptions.RequestException as e:
            error_msg = f"Network request failed: {str(e)}"
            logger.error(f"[Bocha] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )
        except Exception as e:
            error_msg = f"Unknown error: {str(e)}"
            logger.error(f"[Bocha] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL as source"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc.replace('www.', '')
            return domain or 'Unknown Source'
        except Exception:
            return 'Unknown Source'


class BraveSearchProvider(BaseSearchProvider):
    """
    Brave Search Engine

    Features:
    - Privacy-first independent search engine
    - Index covers 30+ billion pages
    - Free tier available
    - Supports time range filtering

    Docs: https://brave.com/search/api/
    """

    API_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, api_keys: List[str]):
        super().__init__(api_keys, "Brave")

    def _do_search(self, query: str, api_key: str, max_results: int, days: int = 7) -> SearchResponse:
        """Execute Brave search"""
        try:
            # Request headers
            headers = {
                'X-Subscription-Token': api_key,
                'Accept': 'application/json'
            }

            # Determine time range (freshness parameter)
            if days <= 1:
                freshness = "pd"  # Past day (24 hours)
            elif days <= 7:
                freshness = "pw"  # Past week
            elif days <= 30:
                freshness = "pm"  # Past month
            else:
                freshness = "py"  # Past year

            # Request parameters
            params = {
                "q": query,
                "count": min(max_results, 20),  # Brave supports max 20 results
                "freshness": freshness,
                "search_lang": "en",  # English content (US stocks priority)
                "country": "US",  # US region preference
                "safesearch": "moderate"
            }

            # Execute search (GET request)
            response = requests.get(
                self.API_ENDPOINT,
                headers=headers,
                params=params,
                timeout=10
            )

            # Check HTTP status code
            if response.status_code != 200:
                error_msg = self._parse_error(response)
                logger.warning(f"[Brave] Search failed: {error_msg}")
                return SearchResponse(
                    query=query,
                    results=[],
                    provider=self.name,
                    success=False,
                    error_message=error_msg
                )

            # Parse response
            try:
                data = response.json()
            except ValueError as e:
                error_msg = f"Response JSON parse failed: {str(e)}"
                logger.error(f"[Brave] {error_msg}")
                return SearchResponse(
                    query=query,
                    results=[],
                    provider=self.name,
                    success=False,
                    error_message=error_msg
                )

            logger.info(f"[Brave] Search complete, query='{query}'")
            logger.debug(f"[Brave] Raw response: {data}")

            # Parse search results
            results = []
            web_data = data.get('web', {})
            web_results = web_data.get('results', [])

            for item in web_results[:max_results]:
                # Parse published date (ISO 8601 format)
                published_date = None
                age = item.get('age') or item.get('page_age')
                if age:
                    try:
                        # Convert ISO format to simple date string
                        dt = datetime.fromisoformat(age.replace('Z', '+00:00'))
                        published_date = dt.strftime('%Y-%m-%d')
                    except (ValueError, AttributeError):
                        published_date = age  # Use raw value if parse fails

                results.append(SearchResult(
                    title=item.get('title', ''),
                    snippet=item.get('description', '')[:500],  # Truncate to 500 chars
                    url=item.get('url', ''),
                    source=self._extract_domain(item.get('url', '')),
                    published_date=published_date
                ))

            logger.info(f"[Brave] Successfully parsed {len(results)} results")

            return SearchResponse(
                query=query,
                results=results,
                provider=self.name,
                success=True
            )

        except requests.exceptions.Timeout:
            error_msg = "Request timeout"
            logger.error(f"[Brave] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )
        except requests.exceptions.RequestException as e:
            error_msg = f"Network request failed: {str(e)}"
            logger.error(f"[Brave] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )
        except Exception as e:
            error_msg = f"Unknown error: {str(e)}"
            logger.error(f"[Brave] {error_msg}")
            return SearchResponse(
                query=query,
                results=[],
                provider=self.name,
                success=False,
                error_message=error_msg
            )

    def _parse_error(self, response) -> str:
        """Parse error response"""
        try:
            if response.headers.get('content-type', '').startswith('application/json'):
                error_data = response.json()
                # Brave API error format
                if 'message' in error_data:
                    return error_data['message']
                if 'error' in error_data:
                    return error_data['error']
                return str(error_data)
            return response.text[:200]
        except Exception:
            return f"HTTP {response.status_code}: {response.text[:200]}"

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL as source"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc.replace('www.', '')
            return domain or 'Unknown Source'
        except Exception:
            return 'Unknown Source'


class SearchService:
    """
    Search Service

    Features:
    1. Manage multiple search engines
    2. Automatic failover
    3. Result aggregation and formatting
    4. Enhanced search when data sources fail (price, trends, etc.)
    5. HK/US stocks automatically use English search keywords
    """

    # Enhanced search keyword templates (A-share, Chinese)
    ENHANCED_SEARCH_KEYWORDS = [
        "{name} 股票 今日 股价",
        "{name} {code} 最新 行情 走势",
        "{name} 股票 分析 走势图",
        "{name} K线 技术分析",
        "{name} {code} 涨跌 成交量",
    ]

    # Enhanced search keyword templates (HK/US stocks, English)
    ENHANCED_SEARCH_KEYWORDS_EN = [
        "{name} stock price today",
        "{name} {code} latest quote trend",
        "{name} stock analysis chart",
        "{name} technical analysis",
        "{name} {code} performance volume",
    ]

    def __init__(
        self,
        bocha_keys: Optional[List[str]] = None,
        tavily_keys: Optional[List[str]] = None,
        brave_keys: Optional[List[str]] = None,
        serpapi_keys: Optional[List[str]] = None,
        news_max_age_days: int = 3,
    ):
        """
        Initialize search service.

        Args:
            bocha_keys: Bocha Search API key list
            tavily_keys: Tavily API key list
            brave_keys: Brave Search API key list
            serpapi_keys: SerpAPI key list
            news_max_age_days: Maximum news age (days)
        """
        self._providers: List[BaseSearchProvider] = []
        self.news_max_age_days = max(1, news_max_age_days)

        # Initialize search engines (sorted by priority)
        # 1. Bocha first (Chinese search optimization, AI summaries)
        if bocha_keys:
            self._providers.append(BochaSearchProvider(bocha_keys))
            logger.info(f"Bocha search configured with {len(bocha_keys)} API key(s)")

        # 2. Tavily (more free quota, 1000/month)
        if tavily_keys:
            self._providers.append(TavilySearchProvider(tavily_keys))
            logger.info(f"Tavily search configured with {len(tavily_keys)} API key(s)")

        # 3. Brave Search (privacy-first, global coverage)
        if brave_keys:
            self._providers.append(BraveSearchProvider(brave_keys))
            logger.info(f"Brave search configured with {len(brave_keys)} API key(s)")

        # 4. SerpAPI as fallback (100/month)
        if serpapi_keys:
            self._providers.append(SerpAPISearchProvider(serpapi_keys))
            logger.info(f"SerpAPI search configured with {len(serpapi_keys)} API key(s)")

        if not self._providers:
            logger.warning("No search engine API keys configured, news search will be unavailable")

        # In-memory search result cache: {cache_key: (timestamp, SearchResponse)}
        self._cache: Dict[str, Tuple[float, 'SearchResponse']] = {}
        # Default cache TTL in seconds (10 minutes)
        self._cache_ttl: int = 600

    @staticmethod
    def _is_foreign_stock(stock_code: str) -> bool:
        """Check if the stock is HK or US stock"""
        import re
        code = stock_code.strip()
        # US stock: 1-5 uppercase letters, may contain dot (e.g. BRK.B)
        if re.match(r'^[A-Za-z]{1,5}(\.[A-Za-z])?$', code):
            return True
        # HK stock: with hk prefix or 5-digit number
        lower = code.lower()
        if lower.startswith('hk'):
            return True
        if code.isdigit() and len(code) == 5:
            return True
        return False

    # A-share ETF code prefixes (Shanghai 51/52/56/58, Shenzhen 15/16/18)
    _A_ETF_PREFIXES = ('51', '52', '56', '58', '15', '16', '18')
    _ETF_NAME_KEYWORDS = ('ETF', 'FUND', 'TRUST', 'INDEX', 'TRACKER', 'UNIT')  # US/HK ETF name hints

    @staticmethod
    def is_index_or_etf(stock_code: str, stock_name: str) -> bool:
        """
        Judge if symbol is index-tracking ETF or market index.
        For such symbols, analysis focuses on index movement only, not issuer company risks.
        """
        code = (stock_code or '').strip().split('.')[0]
        if not code:
            return False
        # A-share ETF
        if code.isdigit() and len(code) == 6 and code.startswith(SearchService._A_ETF_PREFIXES):
            return True
        # US index (SPX, DJI, IXIC etc.)
        if is_us_index_code(code):
            return True
        # US/HK ETF: foreign symbol + name contains fund-like keywords
        if SearchService._is_foreign_stock(code):
            name_upper = (stock_name or '').upper()
            return any(kw in name_upper for kw in SearchService._ETF_NAME_KEYWORDS)
        return False

    @property
    def is_available(self) -> bool:
        """Check if any search engine is available"""
        return any(p.is_available for p in self._providers)

    def _cache_key(self, query: str, max_results: int, days: int) -> str:
        """Build a cache key from query parameters."""
        return f"{query}|{max_results}|{days}"

    def _get_cached(self, key: str) -> Optional['SearchResponse']:
        """Return cached SearchResponse if still valid, else None."""
        entry = self._cache.get(key)
        if entry is None:
            return None
        ts, response = entry
        if time.time() - ts > self._cache_ttl:
            del self._cache[key]
            return None
        logger.debug(f"Search cache hit: {key[:60]}...")
        return response

    def _put_cache(self, key: str, response: 'SearchResponse') -> None:
        """Store a successful SearchResponse in cache."""
        # Hard cap: evict oldest entries when cache exceeds limit
        _MAX_CACHE_SIZE = 500
        if len(self._cache) >= _MAX_CACHE_SIZE:
            now = time.time()
            # First pass: remove expired entries
            expired = [k for k, (ts, _) in self._cache.items() if now - ts > self._cache_ttl]
            for k in expired:
                del self._cache[k]
            # Second pass: if still over limit, evict oldest entries (FIFO)
            if len(self._cache) >= _MAX_CACHE_SIZE:
                excess = len(self._cache) - _MAX_CACHE_SIZE + 1
                oldest = sorted(self._cache.keys(), key=lambda k: self._cache[k][0])[:excess]
                for k in oldest:
                    del self._cache[k]
        self._cache[key] = (time.time(), response)

    def search_stock_news(
        self,
        stock_code: str,
        stock_name: str,
        max_results: int = 5,
        focus_keywords: Optional[List[str]] = None
    ) -> SearchResponse:
        """
        Search stock-related news.

        Args:
            stock_code: Stock code
            stock_name: Stock name
            max_results: Maximum number of results to return
            focus_keywords: List of focus keywords

        Returns:
            SearchResponse object
        """
        # Smart time range determination
        # Strategy:
        # 1. Tue-Fri: search past 1 day (24 hours)
        # 2. Sat, Sun: search past 2-3 days (cover weekend)
        # 3. Monday: search past 3 days (cover weekend)
        # 4. Cap by NEWS_MAX_AGE_DAYS
        today_weekday = datetime.now().weekday()
        if today_weekday == 0:  # Monday
            weekday_days = 3
        elif today_weekday >= 5:  # Sat(5), Sun(6)
            weekday_days = 2
        else:  # Tue(1) - Fri(4)
            weekday_days = 1
        search_days = min(weekday_days, self.news_max_age_days)

        # Build search query (optimized for search effectiveness)
        is_foreign = self._is_foreign_stock(stock_code)
        if focus_keywords:
            # If keywords provided, use them directly as the query
            query = " ".join(focus_keywords)
        elif is_foreign:
            # HK/US stocks use English search keywords
            query = f"{stock_name} {stock_code} stock latest news"
        else:
            # Default main query: stock name + core keywords
            query = f"{stock_name} {stock_code} 股票 最新消息"

        logger.info(f"Searching stock news: {stock_name}({stock_code}), query='{query}', time range: past {search_days} day(s)")

        # Check cache first
        cache_key = self._cache_key(query, max_results, search_days)
        cached = self._get_cached(cache_key)
        if cached is not None:
            logger.info(f"Using cached search results: {stock_name}({stock_code})")
            return cached

        # Try each search engine in order
        for provider in self._providers:
            if not provider.is_available:
                continue

            response = provider.search(query, max_results, days=search_days)

            if response.success and response.results:
                logger.info(f"Search succeeded with {provider.name}")
                self._put_cache(cache_key, response)
                return response
            else:
                logger.warning(f"{provider.name} search failed: {response.error_message}, trying next engine")

        # All engines failed
        return SearchResponse(
            query=query,
            results=[],
            provider="None",
            success=False,
            error_message="All search engines are unavailable or search failed"
        )

    def search_stock_events(
        self,
        stock_code: str,
        stock_name: str,
        event_types: Optional[List[str]] = None
    ) -> SearchResponse:
        """
        Search for specific stock events (earnings previews, insider selling, etc.)

        Specifically searches for important events related to trading decisions.

        Args:
            stock_code: Stock code
            stock_name: Stock name
            event_types: List of event types

        Returns:
            SearchResponse object
        """
        if event_types is None:
            if self._is_foreign_stock(stock_code):
                event_types = ["earnings report", "insider selling", "quarterly results"]
            else:
                event_types = ["年报预告", "减持公告", "业绩快报"]

        # Build targeted query
        event_query = " OR ".join(event_types)
        query = f"{stock_name} ({event_query})"

        logger.info(f"Searching stock events: {stock_name}({stock_code}) - {event_types}")

        # Try each search engine in order
        for provider in self._providers:
            if not provider.is_available:
                continue

            response = provider.search(query, max_results=5)

            if response.success:
                return response

        return SearchResponse(
            query=query,
            results=[],
            provider="None",
            success=False,
            error_message="Event search failed"
        )

    def search_comprehensive_intel(
        self,
        stock_code: str,
        stock_name: str,
        max_searches: int = 3
    ) -> Dict[str, SearchResponse]:
        """
        Multi-dimensional intelligence search (multiple engines, multiple dimensions).

        Search dimensions:
        1. Latest news - Recent news developments
        2. Risk check - Insider selling, penalties, negative factors
        3. Earnings outlook - Earnings previews, financial reports

        Args:
            stock_code: Stock code
            stock_name: Stock name
            max_searches: Maximum number of searches

        Returns:
            {dimension_name: SearchResponse} dictionary
        """
        results = {}
        search_count = 0

        is_foreign = self._is_foreign_stock(stock_code)
        is_index_etf = self.is_index_or_etf(stock_code, stock_name)

        if is_foreign:
            search_dimensions = [
                {'name': 'latest_news', 'query': f"{stock_name} {stock_code} latest news events", 'desc': 'Latest News'},
                {'name': 'market_analysis', 'query': f"{stock_name} analyst rating target price report", 'desc': 'Analyst Reports'},
                {'name': 'risk_check', 'query': (
                    f"{stock_name} {stock_code} index performance outlook tracking error"
                    if is_index_etf else f"{stock_name} risk insider selling lawsuit litigation"
                ), 'desc': 'Risk Check'},
                {'name': 'earnings', 'query': (
                    f"{stock_name} {stock_code} index performance composition outlook"
                    if is_index_etf else f"{stock_name} earnings revenue profit growth forecast"
                ), 'desc': 'Earnings Outlook'},
                {'name': 'industry', 'query': (
                    f"{stock_name} {stock_code} index sector allocation holdings"
                    if is_index_etf else f"{stock_name} industry competitors market share outlook"
                ), 'desc': 'Industry Analysis'},
            ]
        else:
            search_dimensions = [
                {'name': 'latest_news', 'query': f"{stock_name} {stock_code} 最新 新闻 重大 事件", 'desc': 'Latest News'},
                {'name': 'market_analysis', 'query': f"{stock_name} 研报 目标价 评级 深度分析", 'desc': 'Analyst Reports'},
                {'name': 'risk_check', 'query': (
                    f"{stock_name} 指数走势 跟踪误差 净值 表现"
                    if is_index_etf else f"{stock_name} 减持 处罚 违规 诉讼 利空 风险"
                ), 'desc': 'Risk Check'},
                {'name': 'earnings', 'query': (
                    f"{stock_name} 指数成分 净值 跟踪表现"
                    if is_index_etf else f"{stock_name} 业绩预告 财报 营收 净利润 同比增长"
                ), 'desc': 'Earnings Outlook'},
                {'name': 'industry', 'query': (
                    f"{stock_name} 指数成分股 行业配置 权重"
                    if is_index_etf else f"{stock_name} 所在行业 竞争对手 市场份额 行业前景"
                ), 'desc': 'Industry Analysis'},
            ]

        logger.info(f"Starting multi-dimensional intel search: {stock_name}({stock_code})")

        # Rotate between different search engines
        provider_index = 0

        for dim in search_dimensions:
            if search_count >= max_searches:
                break

            # Select search engine (round-robin)
            available_providers = [p for p in self._providers if p.is_available]
            if not available_providers:
                break

            provider = available_providers[provider_index % len(available_providers)]
            provider_index += 1

            logger.info(f"[Intel Search] {dim['desc']}: using {provider.name}")

            response = provider.search(dim['query'], max_results=3, days=self.news_max_age_days)
            results[dim['name']] = response
            search_count += 1

            if response.success:
                logger.info(f"[Intel Search] {dim['desc']}: got {len(response.results)} results")
            else:
                logger.warning(f"[Intel Search] {dim['desc']}: search failed - {response.error_message}")

            # Brief delay to avoid rapid requests
            time.sleep(0.5)

        return results

    def format_intel_report(self, intel_results: Dict[str, SearchResponse], stock_name: str) -> str:
        """
        Format intelligence search results into a report.

        Args:
            intel_results: Multi-dimensional search results
            stock_name: Stock name

        Returns:
            Formatted intelligence report text
        """
        lines = [f"[{stock_name} Intelligence Search Results]"]

        # Dimension display order
        display_order = ['latest_news', 'market_analysis', 'risk_check', 'earnings', 'industry']

        for dim_name in display_order:
            if dim_name not in intel_results:
                continue

            resp = intel_results[dim_name]

            # Get dimension description
            dim_desc = dim_name
            if dim_name == 'latest_news': dim_desc = 'Latest News'
            elif dim_name == 'market_analysis': dim_desc = 'Analyst Reports'
            elif dim_name == 'risk_check': dim_desc = 'Risk Check'
            elif dim_name == 'earnings': dim_desc = 'Earnings Outlook'
            elif dim_name == 'industry': dim_desc = 'Industry Analysis'

            lines.append(f"\n{dim_desc} (Source: {resp.provider}):")
            if resp.success and resp.results:
                # Show more results
                for i, r in enumerate(resp.results[:4], 1):
                    date_str = f" [{r.published_date}]" if r.published_date else ""
                    lines.append(f"  {i}. {r.title}{date_str}")
                    # If snippet is too short, may lack information
                    snippet = r.snippet[:150] if len(r.snippet) > 20 else r.snippet
                    lines.append(f"     {snippet}...")
            else:
                lines.append("  No relevant information found")

        return "\n".join(lines)

    def batch_search(
        self,
        stocks: List[Dict[str, str]],
        max_results_per_stock: int = 3,
        delay_between: float = 1.0
    ) -> Dict[str, SearchResponse]:
        """
        Batch search news for multiple stocks.

        Args:
            stocks: List of stocks
            max_results_per_stock: Max results per stock
            delay_between: Delay between searches (seconds)

        Returns:
            Dict of results
        """
        results = {}

        for i, stock in enumerate(stocks):
            if i > 0:
                time.sleep(delay_between)

            code = stock.get('code', '')
            name = stock.get('name', '')

            response = self.search_stock_news(code, name, max_results_per_stock)
            results[code] = response

        return results

    def search_stock_price_fallback(
        self,
        stock_code: str,
        stock_name: str,
        max_attempts: int = 3,
        max_results: int = 5
    ) -> SearchResponse:
        """
        Enhance search when data sources fail.

        When all data sources (efinance, akshare, tushare, baostock, etc.) fail to get
        stock data, use search engines to find stock trends and price info as supplemental data for AI analysis.

        Strategy:
        1. Search using multiple keyword templates
        2. Try all available search engines for each keyword
        3. Aggregate and deduplicate results

        Args:
            stock_code: Stock Code
            stock_name: Stock Name
            max_attempts: Max search attempts (using different keywords)
            max_results: Max results to return

        Returns:
            SearchResponse object with aggregated results
        """

        if not self.is_available:
            return SearchResponse(
                query=f"{stock_name} stock price trend",
                results=[],
                provider="None",
                success=False,
                error_message="No search engine API keys configured"
            )

        logger.info(f"[Enhanced Search] Data source failed, starting enhanced search: {stock_name}({stock_code})")

        all_results = []
        seen_urls = set()
        successful_providers = []

        # Search using multiple keyword templates
        is_foreign = self._is_foreign_stock(stock_code)
        keywords = self.ENHANCED_SEARCH_KEYWORDS_EN if is_foreign else self.ENHANCED_SEARCH_KEYWORDS
        for i, keyword_template in enumerate(keywords[:max_attempts]):
            query = keyword_template.format(name=stock_name, code=stock_code)

            logger.info(f"[Enhanced Search] Attempt {i+1}/{max_attempts}: {query}")

            # Try each search engine in order
            for provider in self._providers:
                if not provider.is_available:
                    continue

                try:
                    response = provider.search(query, max_results=3)

                    if response.success and response.results:
                        # Deduplicate and add results
                        for result in response.results:
                            if result.url not in seen_urls:
                                seen_urls.add(result.url)
                                all_results.append(result)

                        if provider.name not in successful_providers:
                            successful_providers.append(provider.name)

                        logger.info(f"[Enhanced Search] {provider.name} returned {len(response.results)} results")
                        break  # Move to next keyword after success
                    else:
                        logger.debug(f"[Enhanced Search] {provider.name} no results or failed")

                except Exception as e:
                    logger.warning(f"[Enhanced Search] {provider.name} search error: {e}")
                    continue

            # Brief delay to avoid rapid requests
            if i < max_attempts - 1:
                time.sleep(0.5)

        # Aggregate results
        if all_results:
            # Take top max_results
            final_results = all_results[:max_results]
            provider_str = ", ".join(successful_providers) if successful_providers else "None"

            logger.info(f"[Enhanced Search] Complete, got {len(final_results)} results (sources: {provider_str})")

            return SearchResponse(
                query=f"{stock_name}({stock_code}) stock price trend",
                results=final_results,
                provider=provider_str,
                success=True,
            )
        else:
            logger.warning(f"[Enhanced Search] All searches returned no results")
            return SearchResponse(
                query=f"{stock_name}({stock_code}) stock price trend",
                results=[],
                provider="None",
                success=False,
                error_message="Enhanced search found no relevant information"
            )

    def search_stock_with_enhanced_fallback(
        self,
        stock_code: str,
        stock_name: str,
        include_news: bool = True,
        include_price: bool = False,
        max_results: int = 5
    ) -> Dict[str, SearchResponse]:
        """
        Comprehensive search interface (supports news and price info).

        When include_price=True, searches for both news and price info.
        Primarily used as a fallback when data sources completely fail.

        Args:
            stock_code: Stock code
            stock_name: Stock name
            include_news: Whether to search for news
            include_price: Whether to search for price/trend info
            max_results: Max results per search type

        Returns:
            {'news': SearchResponse, 'price': SearchResponse} dictionary
        """
        results = {}

        if include_news:
            results['news'] = self.search_stock_news(
                stock_code,
                stock_name,
                max_results=max_results
            )

        if include_price:
            results['price'] = self.search_stock_price_fallback(
                stock_code,
                stock_name,
                max_attempts=3,
                max_results=max_results
            )

        return results

    def format_price_search_context(self, response: SearchResponse) -> str:
        """
        Format price search results as AI analysis context.

        Args:
            response: Search response object

        Returns:
            Formatted text for direct use in AI analysis
        """
        if not response.success or not response.results:
            return "[Stock Price Trend Search] No relevant information found, please use other data channels."

        lines = [
            f"[Stock Price Trend Search Results] (Source: {response.provider})",
            "Warning: The following information is from web search, for reference only, may be delayed or inaccurate.",
            ""
        ]

        for i, result in enumerate(response.results, 1):
            date_str = f" [{result.published_date}]" if result.published_date else ""
            lines.append(f"{i}. [{result.source}] {result.title}{date_str}")
            lines.append(f"   {result.snippet[:200]}...")
            lines.append("")

        return "\n".join(lines)


# === Convenience functions ===
_search_service: Optional[SearchService] = None


def get_search_service() -> SearchService:
    """Get search service singleton"""
    global _search_service

    if _search_service is None:
        from src.config import get_config
        config = get_config()

        _search_service = SearchService(
            bocha_keys=config.bocha_api_keys,
            tavily_keys=config.tavily_api_keys,
            brave_keys=config.brave_api_keys,
            serpapi_keys=config.serpapi_keys,
            news_max_age_days=config.news_max_age_days,
        )

    return _search_service


def reset_search_service() -> None:
    """Reset search service (for testing)"""
    global _search_service
    _search_service = None


if __name__ == "__main__":
    # Test search service
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s'
    )

    # Manual test (requires API key configuration)
    service = get_search_service()

    if service.is_available:
        print("=== Test Stock News Search ===")
        response = service.search_stock_news("300389", "艾比森")
        print(f"Search status: {'Success' if response.success else 'Failed'}")
        print(f"Search engine: {response.provider}")
        print(f"Result count: {len(response.results)}")
        print(f"Duration: {response.search_time:.2f}s")
        print("\n" + response.to_context())
    else:
        print("No search engine API keys configured, skipping test")
