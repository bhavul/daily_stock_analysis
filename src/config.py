# -*- coding: utf-8 -*-
"""
===================================
A-Share Watchlist Intelligent Analysis System - Configuration Management Module
===================================

Responsibilities:
1. Use singleton pattern to manage global configuration
2. Load sensitive configuration from .env file
3. Provide type-safe configuration access interface
"""

import os
import re
from pathlib import Path
from typing import List, Optional, Tuple
from dotenv import load_dotenv, dotenv_values
from dataclasses import dataclass, field


def setup_env(override: bool = False):
    """
    Initialize environment variables from .env file.

    Args:
        override: If True, overwrite existing environment variables with values
                  from .env file. Set to True when reloading config after updates.
                  Default is False to preserve behavior on initial load where
                  system environment variables take precedence.
    """
    # src/config.py -> src/ -> root
    env_file = os.getenv("ENV_FILE")
    if env_file:
        env_path = Path(env_file)
    else:
        env_path = Path(__file__).parent.parent / '.env'
    load_dotenv(dotenv_path=env_path, override=override)


@dataclass
class Config:
    """
    System configuration class - Singleton pattern

    Design notes:
    - Uses dataclass to simplify configuration property definitions
    - All configuration items are read from environment variables with default values
    - Class method get_instance() implements singleton access
    """

    # === Watchlist configuration ===
    stock_list: List[str] = field(default_factory=list)

    # === Feishu Cloud Document configuration ===
    feishu_app_id: Optional[str] = None
    feishu_app_secret: Optional[str] = None
    feishu_folder_token: Optional[str] = None  # Target folder Token

    # === Data source API Token ===
    tushare_token: Optional[str] = None

    # === AI Analysis configuration ===
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-3-flash-preview"  # Primary model
    gemini_model_fallback: str = "gemini-2.5-flash"  # Fallback model
    gemini_temperature: float = 0.7  # Temperature parameter (0.0-2.0, controls output randomness, default 0.7)

    # Gemini API request configuration (prevent 429 rate limiting)
    gemini_request_delay: float = 2.0  # Request interval (seconds)
    gemini_max_retries: int = 5  # Maximum retry count
    gemini_retry_delay: float = 5.0  # Retry base delay (seconds)

    # Anthropic Claude API (fallback, used when Gemini is unavailable)
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-3-5-sonnet-20241022"  # Claude model name
    anthropic_temperature: float = 0.7  # Anthropic temperature (0.0-1.0, default 0.7)
    anthropic_max_tokens: int = 8192  # Max tokens for Anthropic responses

    # OpenAI compatible API (fallback, used when Gemini/Anthropic are unavailable)
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None  # e.g.: https://api.openai.com/v1
    openai_model: str = "gpt-4o-mini"  # OpenAI compatible model name
    openai_vision_model: Optional[str] = None  # Vision-specific model (optional; if not configured, uses openai_model; some models like DeepSeek don't support images)
    openai_temperature: float = 0.7  # OpenAI temperature parameter (0.0-2.0, default 0.7)

    # === Search engine configuration (supports multi-key load balancing) ===
    bocha_api_keys: List[str] = field(default_factory=list)  # Bocha API Keys
    tavily_api_keys: List[str] = field(default_factory=list)  # Tavily API Keys
    brave_api_keys: List[str] = field(default_factory=list)  # Brave Search API Keys
    serpapi_keys: List[str] = field(default_factory=list)  # SerpAPI Keys

    # === News and analysis filtering configuration ===
    news_max_age_days: int = 3   # Maximum news age (days)
    bias_threshold: float = 5.0  # Deviation rate threshold (%), warns against chasing highs when exceeded

    # === Agent mode configuration ===
    agent_mode: bool = False
    agent_max_steps: int = 10
    agent_skills: List[str] = field(default_factory=list)
    agent_strategy_dir: Optional[str] = None

    # === Notification configuration (multiple channels can be configured simultaneously) ===

    # WeCom (Enterprise WeChat) Webhook
    wechat_webhook_url: Optional[str] = None

    # Feishu Webhook
    feishu_webhook_url: Optional[str] = None

    # Telegram configuration (both Bot Token and Chat ID are required)
    telegram_bot_token: Optional[str] = None  # Bot Token (obtained from @BotFather)
    telegram_chat_id: Optional[str] = None  # Chat ID
    telegram_message_thread_id: Optional[str] = None  # Topic ID (Message Thread ID) for groups

    # Email configuration (only email and auth code needed, SMTP auto-detected)
    email_sender: Optional[str] = None  # Sender email address
    email_sender_name: str = "daily_stock_analysis Stock Analysis Assistant"  # Sender display name
    email_password: Optional[str] = None  # Email password/auth code
    email_receivers: List[str] = field(default_factory=list)  # Recipient list (sends to self if empty)

    # Stock-to-email group routing (Issue #268): STOCK_GROUP_N + EMAIL_GROUP_N
    # When configured, each group's report is sent to that group's emails only.
    stock_email_groups: List[Tuple[List[str], List[str]]] = field(default_factory=list)

    # Pushover configuration (mobile/desktop push notifications)
    pushover_user_key: Optional[str] = None  # User Key (from https://pushover.net)
    pushover_api_token: Optional[str] = None  # Application API Token

    # Custom Webhook (supports multiple, comma-separated)
    # Applicable to: DingTalk, Discord, Slack, self-hosted services, or any webhook supporting POST JSON
    custom_webhook_urls: List[str] = field(default_factory=list)
    custom_webhook_bearer_token: Optional[str] = None  # Bearer Token (for webhooks requiring authentication)
    webhook_verify_ssl: bool = True  # Webhook HTTPS certificate verification; false supports self-signed (MITM risk)

    # Discord notification configuration
    discord_bot_token: Optional[str] = None  # Discord Bot Token
    discord_main_channel_id: Optional[str] = None  # Discord main channel ID
    discord_webhook_url: Optional[str] = None  # Discord Webhook URL

    # AstrBot notification configuration
    astrbot_token: Optional[str] = None
    astrbot_url: Optional[str] = None

    # Single stock push mode: push immediately after each stock analysis instead of batched
    single_stock_notify: bool = False

    # Report type: simple or full
    report_type: str = "simple"

    # Summary only mode: when true, only push summary without individual stock details (Issue #262)
    report_summary_only: bool = False

    # PushPlus notification configuration
    pushplus_token: Optional[str] = None  # PushPlus Token
    pushplus_topic: Optional[str] = None  # PushPlus group code (one-to-many push)

    # ServerChan3 notification configuration
    serverchan3_sendkey: Optional[str] = None  # ServerChan3 SendKey

    # Analysis interval (seconds) - used to avoid API rate limiting
    analysis_delay: float = 0.0  # Delay between individual stock and market analysis

    # Merge stock + market report into one notification (Issue #190)
    merge_email_notification: bool = False

    # Message length limits (bytes) - auto-splits when exceeded
    feishu_max_bytes: int = 20000  # Feishu limit ~20KB, default 20000 bytes
    wechat_max_bytes: int = 4000   # WeCom limit 4096 bytes, default 4000 bytes
    discord_max_words: int = 2000  # Discord limit 2000 chars, default 2000 chars
    wechat_msg_type: str = "markdown"  # WeCom message type, default markdown

    # Markdown to image (Issue #289): send as image for channels that don't support Markdown
    markdown_to_image_channels: List[str] = field(default_factory=list)  # Comma-separated: telegram,wechat,custom,email
    markdown_to_image_max_chars: int = 15000  # Don't convert above this length to avoid oversized images

    # === Database configuration ===
    database_path: str = "./data/stock_analysis.db"

    # Whether to save analysis context snapshots (for historical review)
    save_context_snapshot: bool = True

    # === Backtest configuration ===
    backtest_enabled: bool = True
    backtest_eval_window_days: int = 10
    backtest_min_age_days: int = 14
    backtest_engine_version: str = "v1"
    backtest_neutral_band_pct: float = 2.0

    # === Logging configuration ===
    log_dir: str = "./logs"  # Log file directory
    log_level: str = "INFO"  # Log level

    # === System configuration ===
    max_workers: int = 3  # Low concurrency to prevent bans
    debug: bool = False
    http_proxy: Optional[str] = None  # HTTP proxy (e.g.: http://127.0.0.1:10809)
    https_proxy: Optional[str] = None # HTTPS proxy

    # === Scheduled task configuration ===
    schedule_enabled: bool = False            # Whether to enable scheduled tasks
    schedule_time: str = "18:00"              # Daily push time (HH:MM format)
    schedule_run_immediately: bool = True     # Whether to run immediately on startup
    run_immediately: bool = True              # Whether to run immediately on startup (non-scheduled mode)
    market_review_enabled: bool = True        # Whether to enable market review
    # Market review region: cn (A-share), us (US stocks), both; us is suitable for users focusing only on US stocks
    market_review_region: str = "cn"
    # Trading day check: enabled by default, skips execution on non-trading days; set to false or --force-run to force execution (Issue #373)
    trading_day_check_enabled: bool = True

    # === Realtime quote enhanced data configuration ===
    # Realtime quote toggle (uses historical closing prices when disabled)
    enable_realtime_quote: bool = True
    # Intraday realtime technicals: calculates MA/bullish alignment with realtime price when enabled (Issue #234); uses previous close when disabled
    enable_realtime_technical_indicators: bool = True
    # Chip distribution toggle (unstable API, recommended to disable for cloud deployments)
    enable_chip_distribution: bool = True
    # Eastmoney API patch toggle
    enable_eastmoney_patch: bool = False
    # Realtime quote data source priority (comma-separated)
    # Recommended order: tencent > akshare_sina > efinance > akshare_em > tushare
    # - tencent: Tencent Finance, has volume ratio/turnover/P/E etc., stable for single stock queries (recommended)
    # - akshare_sina: Sina Finance, stable basic quotes but no volume ratio
    # - efinance/akshare_em: Eastmoney full API, most data but easily blocked
    # - tushare: Tushare Pro, requires 2000 points, full data (paid users can prioritize)
    realtime_source_priority: str = "tencent,akshare_sina,efinance,akshare_em"
    # Realtime quote cache TTL (seconds)
    realtime_cache_ttl: int = 600
    # Circuit breaker cooldown (seconds)
    circuit_breaker_cooldown: int = 300

    # Discord bot status
    discord_bot_status: str = "A-Share Smart Analysis | /help"

    # === Rate limiting configuration (key anti-ban parameters) ===
    # Akshare request interval range (seconds)
    akshare_sleep_min: float = 2.0
    akshare_sleep_max: float = 5.0

    # Tushare maximum requests per minute (free quota)
    tushare_rate_limit_per_minute: int = 80

    # Retry configuration
    max_retries: int = 3
    retry_base_delay: float = 1.0
    retry_max_delay: float = 30.0

    # === WebUI configuration ===
    webui_enabled: bool = False
    webui_host: str = "127.0.0.1"
    webui_port: int = 8000

    # === Bot configuration ===
    bot_enabled: bool = True              # Whether to enable bot functionality
    bot_command_prefix: str = "/"         # Command prefix
    bot_rate_limit_requests: int = 10     # Rate limit: max requests per window
    bot_rate_limit_window: int = 60       # Rate limit: window duration (seconds)
    bot_admin_users: List[str] = field(default_factory=list)  # Admin user ID list

    # Feishu bot (event subscription) - uses existing feishu_app_id, feishu_app_secret
    feishu_verification_token: Optional[str] = None  # Event subscription verification Token
    feishu_encrypt_key: Optional[str] = None         # Message encryption key (optional)
    feishu_stream_enabled: bool = False              # Whether to enable Stream long-connection mode (no public IP needed)

    # DingTalk bot
    dingtalk_app_key: Optional[str] = None      # Application AppKey
    dingtalk_app_secret: Optional[str] = None   # Application AppSecret
    dingtalk_stream_enabled: bool = False       # Whether to enable Stream mode (no public IP needed)

    # WeCom bot (callback mode)
    wecom_corpid: Optional[str] = None              # Enterprise ID
    wecom_token: Optional[str] = None               # Callback Token
    wecom_encoding_aes_key: Optional[str] = None    # Message encryption/decryption key
    wecom_agent_id: Optional[str] = None            # Application AgentId

    # Telegram bot - uses existing telegram_bot_token, telegram_chat_id
    telegram_webhook_secret: Optional[str] = None   # Webhook secret

    # Discord bot extended configuration
    discord_bot_status: str = "A-Share Smart Analysis | /help"  # Bot status message

    # Singleton instance storage
    _instance: Optional['Config'] = None

    @classmethod
    def get_instance(cls) -> 'Config':
        """
        Get singleton configuration instance

        Singleton pattern ensures:
        1. Only one configuration instance globally
        2. Configuration is loaded from environment variables only once
        3. All modules share the same configuration
        """
        if cls._instance is None:
            cls._instance = cls._load_from_env()
        return cls._instance

    @classmethod
    def _load_from_env(cls) -> 'Config':
        """
        Load configuration from .env file

        Loading priority:
        1. System environment variables
        2. .env file
        3. Default values in code
        """
        # Ensure environment variables are loaded
        setup_env()

        # === Smart proxy configuration (critical fix) ===
        # If proxy is configured, automatically set NO_PROXY to exclude domestic data sources,
        # preventing quote fetching failures
        http_proxy = os.getenv('HTTP_PROXY') or os.getenv('http_proxy')
        if http_proxy:
            # Domestic financial data source domain list
            domestic_domains = [
                'eastmoney.com',   # Eastmoney (Efinance/Akshare)
                'sina.com.cn',     # Sina Finance (Akshare)
                '163.com',         # NetEase Finance (Akshare)
                'tushare.pro',     # Tushare
                'baostock.com',    # Baostock
                'sse.com.cn',      # Shanghai Stock Exchange
                'szse.cn',         # Shenzhen Stock Exchange
                'csindex.com.cn',  # CSI Index
                'cninfo.com.cn',   # CNINFO
                'localhost',
                '127.0.0.1'
            ]

            # Get existing no_proxy
            current_no_proxy = os.getenv('NO_PROXY') or os.getenv('no_proxy') or ''
            existing_domains = current_no_proxy.split(',') if current_no_proxy else []

            # Merge and deduplicate
            final_domains = list(set(existing_domains + domestic_domains))
            final_no_proxy = ','.join(filter(None, final_domains))

            # Set environment variables (requests/urllib3/aiohttp all respect this setting)
            os.environ['NO_PROXY'] = final_no_proxy
            os.environ['no_proxy'] = final_no_proxy

            # Ensure HTTP_PROXY is also correctly set (in case only defined in .env but not exported)
            os.environ['HTTP_PROXY'] = http_proxy
            os.environ['http_proxy'] = http_proxy

            # Same for HTTPS_PROXY
            https_proxy = os.getenv('HTTPS_PROXY') or os.getenv('https_proxy')
            if https_proxy:
                os.environ['HTTPS_PROXY'] = https_proxy
                os.environ['https_proxy'] = https_proxy


        # Parse watchlist (comma-separated, normalized to uppercase Issue #355)
        stock_list_str = os.getenv('STOCK_LIST', '')
        stock_list = [
            (c or "").strip().upper()
            for c in stock_list_str.split(',')
            if (c or "").strip()
        ]

        # If not configured, use default example stocks
        if not stock_list:
            stock_list = ['600519', '000001', '300750']

        # Parse search engine API Keys (supports multiple keys, comma-separated)
        bocha_keys_str = os.getenv('BOCHA_API_KEYS', '')
        bocha_api_keys = [k.strip() for k in bocha_keys_str.split(',') if k.strip()]

        tavily_keys_str = os.getenv('TAVILY_API_KEYS', '')
        tavily_api_keys = [k.strip() for k in tavily_keys_str.split(',') if k.strip()]

        serpapi_keys_str = os.getenv('SERPAPI_API_KEYS', '')
        serpapi_keys = [k.strip() for k in serpapi_keys_str.split(',') if k.strip()]

        brave_keys_str = os.getenv('BRAVE_API_KEYS', '')
        brave_api_keys = [k.strip() for k in brave_keys_str.split(',') if k.strip()]

        # WeCom message type and max bytes logic
        wechat_msg_type = os.getenv('WECHAT_MSG_TYPE', 'markdown')
        wechat_msg_type_lower = wechat_msg_type.lower()
        wechat_max_bytes_env = os.getenv('WECHAT_MAX_BYTES')
        if wechat_max_bytes_env not in (None, ''):
            wechat_max_bytes = int(wechat_max_bytes_env)
        else:
            # When not explicitly configured, choose default bytes based on message type
            wechat_max_bytes = 2048 if wechat_msg_type_lower == 'text' else 4000

        return cls(
            stock_list=stock_list,
            feishu_app_id=os.getenv('FEISHU_APP_ID'),
            feishu_app_secret=os.getenv('FEISHU_APP_SECRET'),
            feishu_folder_token=os.getenv('FEISHU_FOLDER_TOKEN'),
            tushare_token=os.getenv('TUSHARE_TOKEN'),
            gemini_api_key=os.getenv('GEMINI_API_KEY'),
            gemini_model=os.getenv('GEMINI_MODEL', 'gemini-3-flash-preview'),
            gemini_model_fallback=os.getenv('GEMINI_MODEL_FALLBACK', 'gemini-2.5-flash'),
            gemini_temperature=float(os.getenv('GEMINI_TEMPERATURE', '0.7')),
            gemini_request_delay=float(os.getenv('GEMINI_REQUEST_DELAY', '2.0')),
            gemini_max_retries=int(os.getenv('GEMINI_MAX_RETRIES', '5')),
            gemini_retry_delay=float(os.getenv('GEMINI_RETRY_DELAY', '5.0')),
            anthropic_api_key=os.getenv('ANTHROPIC_API_KEY'),
            anthropic_model=os.getenv('ANTHROPIC_MODEL', 'claude-3-5-sonnet-20241022'),
            anthropic_temperature=float(os.getenv('ANTHROPIC_TEMPERATURE', '0.7')),
            anthropic_max_tokens=int(os.getenv('ANTHROPIC_MAX_TOKENS', '8192')),
            # AIHubmix is the preferred OpenAI-compatible provider (one key, all models, no VPN required).
            # Within the OpenAI-compatible layer: AIHUBMIX_KEY takes priority over OPENAI_API_KEY.
            # Overall provider fallback order: Gemini > Anthropic > OpenAI-compatible (incl. AIHubmix).
            # base_url is auto-set to aihubmix.com/v1 when AIHUBMIX_KEY is used and no explicit
            # OPENAI_BASE_URL override is provided.
            # Model names match upstream (e.g. gemini-3.1-pro-preview, gpt-4o, gpt-4o-free, deepseek-chat).
            openai_api_key=os.getenv('AIHUBMIX_KEY') or os.getenv('OPENAI_API_KEY') or None,
            openai_base_url=os.getenv('OPENAI_BASE_URL') or (
                'https://aihubmix.com/v1' if os.getenv('AIHUBMIX_KEY') else None
            ),  # noqa: E501
            openai_model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
            openai_vision_model=os.getenv('OPENAI_VISION_MODEL') or None,
            openai_temperature=float(os.getenv('OPENAI_TEMPERATURE', '0.7')),
            bocha_api_keys=bocha_api_keys,
            tavily_api_keys=tavily_api_keys,
            brave_api_keys=brave_api_keys,
            serpapi_keys=serpapi_keys,
            news_max_age_days=max(1, int(os.getenv('NEWS_MAX_AGE_DAYS', '3'))),
            bias_threshold=max(1.0, float(os.getenv('BIAS_THRESHOLD', '5.0'))),
            agent_mode=os.getenv('AGENT_MODE', 'false').lower() == 'true',
            agent_max_steps=int(os.getenv('AGENT_MAX_STEPS', '10')),
            agent_skills=[s.strip() for s in os.getenv('AGENT_SKILLS', '').split(',') if s.strip()],
            agent_strategy_dir=os.getenv('AGENT_STRATEGY_DIR'),
            wechat_webhook_url=os.getenv('WECHAT_WEBHOOK_URL'),
            feishu_webhook_url=os.getenv('FEISHU_WEBHOOK_URL'),
            telegram_bot_token=os.getenv('TELEGRAM_BOT_TOKEN'),
            telegram_chat_id=os.getenv('TELEGRAM_CHAT_ID'),
            telegram_message_thread_id=os.getenv('TELEGRAM_MESSAGE_THREAD_ID'),
            email_sender=os.getenv('EMAIL_SENDER'),
            email_sender_name=os.getenv('EMAIL_SENDER_NAME', 'daily_stock_analysis Stock Analysis Assistant'),
            email_password=os.getenv('EMAIL_PASSWORD'),
            email_receivers=[r.strip() for r in os.getenv('EMAIL_RECEIVERS', '').split(',') if r.strip()],
            stock_email_groups=cls._parse_stock_email_groups(),
            pushover_user_key=os.getenv('PUSHOVER_USER_KEY'),
            pushover_api_token=os.getenv('PUSHOVER_API_TOKEN'),
            pushplus_token=os.getenv('PUSHPLUS_TOKEN'),
            pushplus_topic=os.getenv('PUSHPLUS_TOPIC'),
            serverchan3_sendkey=os.getenv('SERVERCHAN3_SENDKEY'),
            custom_webhook_urls=[u.strip() for u in os.getenv('CUSTOM_WEBHOOK_URLS', '').split(',') if u.strip()],
            custom_webhook_bearer_token=os.getenv('CUSTOM_WEBHOOK_BEARER_TOKEN'),
            webhook_verify_ssl=os.getenv('WEBHOOK_VERIFY_SSL', 'true').lower() == 'true',
            discord_bot_token=os.getenv('DISCORD_BOT_TOKEN'),
            discord_main_channel_id=os.getenv('DISCORD_MAIN_CHANNEL_ID'),
            discord_webhook_url=os.getenv('DISCORD_WEBHOOK_URL'),
            astrbot_url=os.getenv('ASTRBOT_URL'),
            astrbot_token=os.getenv('ASTRBOT_TOKEN'),
            single_stock_notify=os.getenv('SINGLE_STOCK_NOTIFY', 'false').lower() == 'true',
            report_type=os.getenv('REPORT_TYPE', 'simple').lower(),
            report_summary_only=os.getenv('REPORT_SUMMARY_ONLY', 'false').lower() == 'true',
            analysis_delay=float(os.getenv('ANALYSIS_DELAY', '0')),
            merge_email_notification=os.getenv('MERGE_EMAIL_NOTIFICATION', 'false').lower() == 'true',
            feishu_max_bytes=int(os.getenv('FEISHU_MAX_BYTES', '20000')),
            wechat_max_bytes=wechat_max_bytes,
            wechat_msg_type=wechat_msg_type_lower,
            discord_max_words=int(os.getenv('DISCORD_MAX_WORDS', '2000')),
            markdown_to_image_channels=[
                c.strip().lower()
                for c in os.getenv('MARKDOWN_TO_IMAGE_CHANNELS', '').split(',')
                if c.strip()
            ],
            markdown_to_image_max_chars=int(os.getenv('MARKDOWN_TO_IMAGE_MAX_CHARS', '15000')),
            database_path=os.getenv('DATABASE_PATH', './data/stock_analysis.db'),
            save_context_snapshot=os.getenv('SAVE_CONTEXT_SNAPSHOT', 'true').lower() == 'true',
            backtest_enabled=os.getenv('BACKTEST_ENABLED', 'true').lower() == 'true',
            backtest_eval_window_days=int(os.getenv('BACKTEST_EVAL_WINDOW_DAYS', '10')),
            backtest_min_age_days=int(os.getenv('BACKTEST_MIN_AGE_DAYS', '14')),
            backtest_engine_version=os.getenv('BACKTEST_ENGINE_VERSION', 'v1'),
            backtest_neutral_band_pct=float(os.getenv('BACKTEST_NEUTRAL_BAND_PCT', '2.0')),
            log_dir=os.getenv('LOG_DIR', './logs'),
            log_level=os.getenv('LOG_LEVEL', 'INFO'),
            max_workers=int(os.getenv('MAX_WORKERS', '3')),
            debug=os.getenv('DEBUG', 'false').lower() == 'true',
            http_proxy=os.getenv('HTTP_PROXY'),
            https_proxy=os.getenv('HTTPS_PROXY'),
            schedule_enabled=os.getenv('SCHEDULE_ENABLED', 'false').lower() == 'true',
            schedule_time=os.getenv('SCHEDULE_TIME', '18:00'),
            schedule_run_immediately=os.getenv('SCHEDULE_RUN_IMMEDIATELY', 'true').lower() == 'true',
            run_immediately=os.getenv('RUN_IMMEDIATELY', 'true').lower() == 'true',
            market_review_enabled=os.getenv('MARKET_REVIEW_ENABLED', 'true').lower() == 'true',
            market_review_region=cls._parse_market_review_region(
                os.getenv('MARKET_REVIEW_REGION', 'cn')
            ),
            trading_day_check_enabled=os.getenv('TRADING_DAY_CHECK_ENABLED', 'true').lower() != 'false',
            webui_enabled=os.getenv('WEBUI_ENABLED', 'false').lower() == 'true',
            webui_host=os.getenv('WEBUI_HOST', '127.0.0.1'),
            webui_port=int(os.getenv('WEBUI_PORT', '8000')),
            # Bot configuration
            bot_enabled=os.getenv('BOT_ENABLED', 'true').lower() == 'true',
            bot_command_prefix=os.getenv('BOT_COMMAND_PREFIX', '/'),
            bot_rate_limit_requests=int(os.getenv('BOT_RATE_LIMIT_REQUESTS', '10')),
            bot_rate_limit_window=int(os.getenv('BOT_RATE_LIMIT_WINDOW', '60')),
            bot_admin_users=[u.strip() for u in os.getenv('BOT_ADMIN_USERS', '').split(',') if u.strip()],
            # Feishu bot
            feishu_verification_token=os.getenv('FEISHU_VERIFICATION_TOKEN'),
            feishu_encrypt_key=os.getenv('FEISHU_ENCRYPT_KEY'),
            feishu_stream_enabled=os.getenv('FEISHU_STREAM_ENABLED', 'false').lower() == 'true',
            # DingTalk bot
            dingtalk_app_key=os.getenv('DINGTALK_APP_KEY'),
            dingtalk_app_secret=os.getenv('DINGTALK_APP_SECRET'),
            dingtalk_stream_enabled=os.getenv('DINGTALK_STREAM_ENABLED', 'false').lower() == 'true',
            # WeCom bot
            wecom_corpid=os.getenv('WECOM_CORPID'),
            wecom_token=os.getenv('WECOM_TOKEN'),
            wecom_encoding_aes_key=os.getenv('WECOM_ENCODING_AES_KEY'),
            wecom_agent_id=os.getenv('WECOM_AGENT_ID'),
            # Telegram
            telegram_webhook_secret=os.getenv('TELEGRAM_WEBHOOK_SECRET'),
            # Discord bot extended configuration
            discord_bot_status=os.getenv('DISCORD_BOT_STATUS', 'A-Share Smart Analysis | /help'),
            # Realtime quote enhanced data configuration
            enable_realtime_quote=os.getenv('ENABLE_REALTIME_QUOTE', 'true').lower() == 'true',
            enable_realtime_technical_indicators=os.getenv(
                'ENABLE_REALTIME_TECHNICAL_INDICATORS', 'true'
            ).lower() == 'true',
            enable_chip_distribution=os.getenv('ENABLE_CHIP_DISTRIBUTION', 'true').lower() == 'true',
            # Eastmoney API patch toggle
            enable_eastmoney_patch=os.getenv('ENABLE_EASTMONEY_PATCH', 'false').lower() == 'true',
            # Realtime quote data source priority:
            # - tencent: Tencent Finance, has volume ratio/turnover/PE/PB etc., stable for single stock queries (recommended)
            # - akshare_sina: Sina Finance, stable basic quotes but no volume ratio
            # - efinance/akshare_em: Eastmoney full API, most data but easily blocked
            # - tushare: Tushare Pro, requires 2000 points, full data
            realtime_source_priority=cls._resolve_realtime_source_priority(),
            realtime_cache_ttl=int(os.getenv('REALTIME_CACHE_TTL', '600')),
            circuit_breaker_cooldown=int(os.getenv('CIRCUIT_BREAKER_COOLDOWN', '300'))
        )

    @classmethod
    def _parse_stock_email_groups(cls) -> List[Tuple[List[str], List[str]]]:
        """
        Parse STOCK_GROUP_N and EMAIL_GROUP_N from environment.
        Returns [(stocks, emails), ...] ordered by group index.
        """
        groups: dict = {}
        stock_re = re.compile(r'^STOCK_GROUP_(\d+)$', re.IGNORECASE)
        email_re = re.compile(r'^EMAIL_GROUP_(\d+)$', re.IGNORECASE)
        for key in os.environ:
            m = stock_re.match(key)
            if m:
                idx = int(m.group(1))
                val = os.environ[key].strip()
                groups.setdefault(idx, {})['stocks'] = [c.strip() for c in val.split(',') if c.strip()]
            m = email_re.match(key)
            if m:
                idx = int(m.group(1))
                val = os.environ[key].strip()
                groups.setdefault(idx, {})['emails'] = [e.strip() for e in val.split(',') if e.strip()]
        result = []
        for idx in sorted(groups.keys()):
            g = groups[idx]
            if 'stocks' in g and 'emails' in g and g['stocks'] and g['emails']:
                result.append((g['stocks'], g['emails']))
        return result

    @classmethod
    def _parse_market_review_region(cls, value: str) -> str:
        """Parse market review region; logs warning and falls back to cn for invalid values"""
        import logging
        v = (value or 'cn').strip().lower()
        if v in ('cn', 'us', 'both'):
            return v
        logging.getLogger(__name__).warning(
            f"MARKET_REVIEW_REGION config value '{value}' is invalid, falling back to default 'cn' (valid values: cn / us / both)"
        )
        return 'cn'

    @classmethod
    def _resolve_realtime_source_priority(cls) -> str:
        """
        Resolve realtime source priority with automatic tushare injection.

        When TUSHARE_TOKEN is configured but REALTIME_SOURCE_PRIORITY is not
        explicitly set, automatically prepend 'tushare' to the default priority
        so that the paid data source is utilized for realtime quotes as well.
        """
        explicit = os.getenv('REALTIME_SOURCE_PRIORITY')
        default_priority = 'tencent,akshare_sina,efinance,akshare_em'

        if explicit:
            # User explicitly set priority, respect it
            return explicit

        tushare_token = os.getenv('TUSHARE_TOKEN', '').strip()
        if tushare_token:
            # Token configured but no explicit priority override
            # Prepend tushare so the paid source is tried first
            import logging
            logger = logging.getLogger(__name__)
            resolved = f'tushare,{default_priority}'
            logger.info(
                f"TUSHARE_TOKEN detected, auto-injecting tushare into realtime priority: {resolved}"
            )
            return resolved

        return default_priority

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton (primarily used for testing)"""
        cls._instance = None

    def refresh_stock_list(self) -> None:
        """
        Hot-reload STOCK_LIST environment variable and update the watchlist in configuration

        Supports two configuration methods:
        1. .env file (local dev, scheduled task mode) - takes effect on next execution after modification
        2. System environment variables (GitHub Actions, Docker) - fixed at startup, unchanged during runtime
        """
        # Prefer reading latest config from .env file, so even in container environments
        # where .env file is modified, the latest stock list config can be obtained
        env_file = os.getenv("ENV_FILE")
        env_path = Path(env_file) if env_file else (Path(__file__).parent.parent / '.env')
        stock_list_str = ''
        if env_path.exists():
            # Read the latest config directly from .env file
            env_values = dotenv_values(env_path)
            stock_list_str = (env_values.get('STOCK_LIST') or '').strip()

        # Only try reading from system environment variables if .env file doesn't exist or isn't configured
        if not stock_list_str:
            stock_list_str = os.getenv('STOCK_LIST', '')

        stock_list = [
            (c or "").strip().upper()
            for c in stock_list_str.split(',')
            if (c or "").strip()
        ]

        if not stock_list:
            stock_list = ['000001']

        self.stock_list = stock_list

    def validate(self) -> List[str]:
        """
        Validate configuration completeness

        Returns:
            List of warnings for missing or invalid configuration items
        """
        warnings = []

        if not self.stock_list:
            warnings.append("Warning: Watchlist not configured (STOCK_LIST)")

        if not self.tushare_token:
            warnings.append("Note: Tushare Token not configured, will use other data sources")

        if not self.gemini_api_key and not self.anthropic_api_key and not self.openai_api_key:
            warnings.append("Warning: Gemini/Anthropic/OpenAI API Key not configured, AI analysis will be unavailable")
        elif not self.gemini_api_key and not self.anthropic_api_key:
            warnings.append("Note: Gemini/Anthropic API Key not configured, will use OpenAI compatible API")

        if not self.bocha_api_keys and not self.tavily_api_keys and not self.brave_api_keys and not self.serpapi_keys:
            warnings.append("Note: Search engine API Key not configured (Bocha/Tavily/Brave/SerpAPI), news search will be unavailable")

        # Check notification configuration
        has_notification = (
            self.wechat_webhook_url or
            self.feishu_webhook_url or
            (self.telegram_bot_token and self.telegram_chat_id) or
            (self.email_sender and self.email_password) or
            (self.pushover_user_key and self.pushover_api_token) or
            self.pushplus_token or
            self.serverchan3_sendkey or
            self.custom_webhook_urls or
            (self.discord_bot_token and self.discord_main_channel_id) or
            self.discord_webhook_url
        )
        if not has_notification:
            warnings.append("Note: No notification channel configured, push notifications will not be sent")

        return warnings

    def get_db_url(self) -> str:
        """
        Get SQLAlchemy database connection URL

        Automatically creates the database directory if it doesn't exist
        """
        db_path = Path(self.database_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.absolute()}"


# === Convenient configuration access function ===
def get_config() -> Config:
    """Shortcut to get the global configuration instance"""
    return Config.get_instance()


if __name__ == "__main__":
    # Test configuration loading
    config = get_config()
    print("=== Configuration Loading Test ===")
    print(f"Watchlist: {config.stock_list}")
    print(f"Database path: {config.database_path}")
    print(f"Max workers: {config.max_workers}")
    print(f"Debug mode: {config.debug}")

    # Validate configuration
    warnings = config.validate()
    if warnings:
        print("\nConfiguration validation results:")
        for w in warnings:
            print(f"  - {w}")
