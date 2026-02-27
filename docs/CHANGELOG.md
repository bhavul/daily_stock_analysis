# Changelog

All notable changes will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added (#minor)
- **Desktop CI auto-publish to GitHub Releases**
  - Added `.github/workflows/desktop-release.yml`
  - Supports Windows installer (exe) + portable (zip) and macOS x64/arm64 DMG parallel builds
  - Supports tag-triggered auto-release and manual `release_tag` release
- **Intraday real-time technical indicators** (Issue #234)
  - Technical indicator data (MA5/MA10/MA20, bullish alignment) uses intraday real-time prices instead of yesterday's close
  - During intraday analysis, the real-time price is appended as a virtual candlestick to the historical series to recalculate moving averages and trend judgments
  - Report "Today's Market" and "Moving Average System" are consistent with the current price; bullish alignment judgment no longer lags
  - Config option: `ENABLE_REALTIME_TECHNICAL_INDICATORS` (default `true`); set to `false` to revert to yesterday's close logic
  - Non-trading days or when `enable_realtime_quote` is off, original behavior is preserved
- **PushPlus group push**: Added `PUSHPLUS_TOPIC` config option, supports one-to-many group push; after configuring the group code, messages are pushed to all group subscribers
- **Discord segmented sending**: Added `DISCORD_MAX_WORDS` config option, supports intelligently splitting long text by paragraphs or word count for segmented sending.
- **Trading day check** (Issue #373)
  - By default, analysis is not executed on non-trading days, differentiated by A-share / HK stock / US stock trading calendars
  - With mixed holdings, each stock is only analyzed on its market's trading day; stocks on market holidays are skipped that day
  - When all related markets are closed, the entire execution is skipped (no pipeline startup, no push notifications)
  - Depends on `exchange-calendars` (A-shares XSHG, HK stocks XHKG, US stocks XNYS)
  - Config option: `TRADING_DAY_CHECK_ENABLED` (default `true`)
  - Override: `--force-run` or `TRADING_DAY_CHECK_ENABLED=false`
- **Agent Strategy Chat** (Full pipeline, #367)
  - **API**: Added `/api/v1/agent/strategies` (get strategy list) and `/api/v1/agent/chat/stream` (SSE streaming conversation)
  - **Core**: `src/agent/` (AgentExecutor ReAct loop, LLMToolAdapter multi-vendor adaptation, ConversationManager session persistence, ToolRegistry tool registration)
  - **Built-in strategies**: 11 YAML strategies (bullish trend, MA golden cross, volume-price breakout, low-volume pullback, Chan Theory, Elliott Wave, sentiment cycle, range-bound box, leading stock strategy, one-yang-three-yin, bottom volume surge)
  - **Web**: `/chat` page supports strategy selection, streaming progress feedback, multi-turn follow-up, and jumping to follow-up from historical reports
  - **Bot**: `/ask <code> [strategy]` command triggers strategy analysis, `/chat` command enters multi-turn conversation
  - **Pipeline integration**: When `AGENT_MODE=true`, the pipeline auto-routes to the Agent analysis branch, backward compatible
  - **Config options**: `AGENT_MODE`, `AGENT_MAX_STEPS`, `AGENT_STRATEGY_DIR`
  - **Compatibility**: `AGENT_MODE` defaults to false, does not affect existing non-Agent mode; rollback only requires setting `AGENT_MODE` to false
- **Chat history persistence** (Issue #400)
  - `/chat` page supports conversation history; refreshing or re-entering the page can restore previous conversations
  - Sidebar displays historical conversation list, supports switching, creating new, and deleting conversations (with confirmation dialog)
  - Backend added 3 REST APIs: conversation list, conversation message query, conversation deletion
  - Based on existing `conversation_messages` table aggregation, no database migration needed
  - `session_id` persisted via localStorage, maintaining conversation continuity across page refreshes
- **Agent toolchain capability enhancement**
  - Extended `analysis_tools` and `data_tools`, optimized strategy chat tool call chains and analysis coverage
- **LiteLLM Proxy integration**
  - Supports unified routing of Gemini, DeepSeek, Claude and other models via LiteLLM Proxy, with automatic Reasoning model passthrough
  - Added `docs/LITELLM_PROXY_SETUP.md` integration guide and `litellm_config.yaml.example` sample configuration
  - `.env` Option 5: `OPENAI_BASE_URL` + `OPENAI_API_KEY` + `OPENAI_MODEL` pointing to Proxy
  - OpenAI-compatible API Key length validation relaxed to `>= 8`, supporting LiteLLM's common short Keys for local development

### Fixed (#patch)
- **Fixed desktop packaging missing FastAPI `python-multipart`**
  - Symptom: Desktop client throws `Form data requires "python-multipart" to be installed` on startup
  - Root cause: `python-multipart` is checked by FastAPI at runtime, and in Windows packaging scripts `pip` and `pyinstaller` may come from different Python environments, causing `multipart` to not be included
  - Fix: Added `multipart` / `multipart.multipart` implicit imports to the backend packaging process, and unified to use `python -m PyInstaller` (Windows / macOS packaging scripts)
  - Compatibility: No breaking changes, only affects desktop packaging artifacts
- **Agent strategy rendering missing framework category** (Issue #403)
  - Root cause: `get_skill_instructions()` only iterated `trend/pattern/reversal` three categories; 4 strategies with `category: framework` (range-bound box, Chan Theory, Elliott Wave, sentiment cycle) were silently dropped
  - Fix: Added `framework` category with dynamic fallback mechanism, ensuring future custom categories are not missed
  - Docs: `.env.example` added `AGENT_SKILLS=all` syntax, `README.md` config table added `AGENT_SKILLS`
  - Docker: Dockerfile added `COPY strategies/`, docker-compose.yml mounts `strategies/` directory (previously the strategy directory was missing inside the container, causing all strategies to fail to load)
- **Support for DeepSeek thinking mode** (Issue #379)
  - Root cause: In Agent mode (tool calls) with DeepSeek thinking mode, `reasoning_content` was not passed back in the assistant message, causing API to return 400
  - Fix: `llm_adapter._call_openai` parses and passes through `reasoning_content`; `executor` writes this field in assistant_msg
  - Auto-detection by model name: `deepseek-reasoner`, `deepseek-r1`, `qwq` etc. automatically return reasoning_content without sending extra_body; `deepseek-chat` requires explicit enablement, handled automatically by the system
  - Compatibility: Non-DeepSeek providers are not affected; no user configuration needed, no breaking changes
- **Agent Reasoning 400 fix** (Fixes #409)
  - Root cause: Reasoning models like Gemini 3 and DeepSeek return `thought_signature` in tool call responses; multi-turn conversations not passing this back caused agents to return 400
  - Fix: `llm_adapter._call_openai` parses and passes through `provider_specific_fields.thought_signature`; `executor` writes this field in assistant_msg's tool_calls
  - Compatibility: Non-Reasoning models are not affected; compatible with LiteLLM Proxy and other OpenAI-compatible proxies
- **Agent mode report page "Related News" empty** (Issue #396)
  - Root cause: Agent tool results were only used for LLM context, not written to `news_intel`; frontend `GET /api/v1/history/{query_id}/news` returned no data
  - Fix: After Agent run completes in `_analyze_with_agent`, calls `search_stock_news` and persists (only 1 API call, consistent with Agent tool logic, no additional delay)
  - Compatibility: No breaking changes, report page "Related News" now displays correctly in Agent mode
- **Fixed /chat page black screen under HTTP insecure context** (Issue #377)
  - `crypto.randomUUID()` is only available in HTTPS/localhost secure contexts; accessing via `http://IP:port` caused page crash with black screen
  - Added `apps/dsa-web/src/utils/uuid.ts`, providing `generateUUID()` utility function with fallback
  - Session ID generation in `ChatPage.tsx` changed to use `generateUUID()`, compatible with HTTP access scenarios
- **Docker network/DNS resolution failure** (Issue #372)
  - `docker-compose.yml` added comments explaining the relationship between host mode `--port` and port mapping
  - FAQ added Q14.1: Troubleshooting steps for DNS resolution failure in Docker (explicit DNS configuration, host network mode as fallback)
- **Agent conversation bug fixes** (#367 review follow-up)
  - Fixed `bot/commands/ask.py` where `list_strategies()` method didn't exist, causing strategy name echo failure; changed to `list_skills()` correct property access
  - Fixed `session_id` default value of `"default_session"` causing multi-user/multi-tab session mixing; now generates UUID each time
  - Fixed conversation messages not being persisted to database on LLM failure, causing context breakage in next round; now writes to history on both success and failure
  - `asyncio.get_event_loop()` changed to Python 3.10+ recommended `get_running_loop()`
  - `storage.py` changed `session.query()` to SQLAlchemy 2.x style `session.execute(select(...))`
  - `ChatPage.tsx` eliminated all `@typescript-eslint/no-explicit-any` errors, introduced `FollowUpContext`, `ChatStreamPayload` interfaces
  - Agent progress hints changed from "Step N: AI is thinking..." to specific action descriptions (e.g., "Market data fetch" completed, continuing deeper analysis...)
- **Agent conversation session storage and default strategy fix**
  - Fixed `DatabaseManager` missing `session_scope` causing `/api/v1/agent/chat` to return 500
  - Fixed conversation history reading data structure inconsistency, preventing multi-turn conversation interruption
  - Added built-in default bullish strategy `bull_trend`, and converged default strategies to a combination more suitable for regular stock analysis
  - Web-side chat page text adjusted to "Strategy Chat", defaulting to bullish-related strategies checked, lowering the usage barrier
- **Dashboard nested mapping and test hardcoding fix**
  - Fixed nested structure parsing issue in Dashboard-side strategy result mapping, preventing display anomalies
  - Fixed hardcoded data in tests, reducing regression false positives caused by fixed values
- **yfinance parallel download stock code issue fix**
  - Added code logic to filter and extract downloaded data based on the current stock code, resolving the issue of multiple stocks' data appearing in the dataframe, causing subsequent data processing errors.

### Tests (#patch)
- **Agent-related test updates**
  - Updated strategy count assertions (`6 -> 11`), and synced assertion logic for `test_agent_pipeline`, `test_agent_registry`

### Documentation (#skip)
- **Agent documentation supplement**
  - Updated `README.md`, `docs/README_EN.md`, `docs/README_CHT.md` and changelog, added strategy chat usage and testing instructions
- **LiteLLM Proxy documentation**
  - Updated `docs/full-guide.md`, `README.md`, `.env.example`, added LiteLLM Proxy configuration instructions and conflict warnings

## [3.2.11] - 2026-02-23

### Fixed (#patch)
- **StockTrendAnalyzer never executed** (Issue #357)
  - Root cause: `get_analysis_context` only returned 2 days of data with no `raw_data`; `raw_data in context` in pipeline was always False
  - Fix: Step 3 directly calls `get_data_range` to fetch 90 calendar days (~60 trading days) of historical data for trend analysis
  - Improvement: When trend analysis fails, logs full traceback with `logger.warning(..., exc_info=True)`

## [3.2.10] - 2026-02-22

### Added
- Support for `RUN_IMMEDIATELY` config option; when set to `true`, scheduled task triggers immediately upon startup without waiting for the first scheduled time

### Fixed
- Fixed Web UI page centering issue
- Fixed Settings returning 500 error

## [3.2.9] - 2026-02-22

### Fixed
- **ETF analysis should focus only on index trends** (Issue #274)
  - US/HK ETFs (e.g., VOO, QQQ) and A-share ETFs no longer factor in fund company-level risks (lawsuits, reputation, etc.)
  - Search dimensions: ETF/index-specific risk_check, earnings, industry queries, avoiding matching fund manager news
  - AI prompt: Index-type target analysis constraints; `risk_alerts` must not include fund management company operational risks

## [3.2.8] - 2026-02-21

### Fixed
- **BOT and WEB UI stock code case unification** (Issue #355)
  - BOT `/analyze` and WEB UI triggered analysis stock codes unified to uppercase (e.g., `aapl` -> `AAPL`)
  - Added `canonical_stock_code()`, normalizing at BOT, API, Config, CLI, task_queue entry points
  - History records and task deduplication logic can correctly identify the same stock (case no longer matters)

## [3.2.7] - 2026-02-20

### Added
- **Web page password authentication** (Issue #320, #349)
  - Supports `ADMIN_AUTH_ENABLED=true` to enable Web login protection
  - First visit sets initial password on the web page; supports "System Settings > Change Password" and CLI `python -m src.auth reset_password` for reset

## [3.2.6] - 2026-02-20
### Breaking Changes

- **History API changes (Issue #322)**
  - Route change: `GET /api/v1/history/{query_id}` -> `GET /api/v1/history/{record_id}`
  - Parameter change: `query_id` (string) -> `record_id` (integer)
  - News endpoint change: `GET /api/v1/history/{query_id}/news` -> `GET /api/v1/history/{record_id}/news`
  - Reason: `query_id` could be duplicated during batch analysis, unable to uniquely identify a single history record. Changed to database primary key `id` to ensure uniqueness
  - Impact scope: All clients using the old history detail API need to update accordingly

### Fixed
- Fixed US stock (e.g., ADBE) technical indicator contradictions: akshare US stock adjusted data anomalies; unified US stock historical data source to YFinance (Issue #311)
- **History record query and display issues (Issue #322)**
  - Fixed date inconsistency in history record list query: uses tomorrow as endDate to ensure today's full day of data is included
  - Fixed server UI report selection issue: caused by multiple records sharing the same `query_id`, always showing the first one. Now uses `analysis_history.id` as unique identifier
  - History detail, news endpoints and frontend components fully adapted to `record_id`
  - Added background polling (every 30s) and silent history list refresh on page visibility changes, ensuring frontend syncs in time after CLI-initiated analysis completes; uses `silent` mode to avoid triggering loading state
- **US stock index real-time quotes and daily data** (Issue #273)
  - Fixed inability to get real-time quotes for US stock indices like SPX, DJI, IXIC, NDX, VIX, RUT
  - Added `us_index_mapping` module, mapping user input (e.g., SPX) to Yahoo Finance symbols (e.g., ^GSPC)
  - US stock index and stock daily data routed directly to YfinanceFetcher, avoiding traversal of unsupported data sources
  - Eliminated duplicate US stock identification logic, unified to use `is_us_stock_code()` function

### Improvements
- **Homepage input bar and Market Sentiment layout alignment optimization**
  - Stock code input box left edge aligned with history record glass-card left edge
  - Analysis button right edge aligned with Market Sentiment outer frame right edge
  - Market Sentiment card stretched down to fill the grid, eliminating gap with STRATEGY POINTS
  - On narrow screens, input bar fills full width, responsive alignment maintained

## [3.2.5] - 2026-02-19

### Added
- **Market review with selectable region** (Issue #299)
  - Supports `MARKET_REVIEW_REGION` environment variable: `cn` (A-shares), `us` (US stocks), `both` (both)
  - US mode uses SPX/NASDAQ/Dow Jones/VIX indices; both mode can review A-shares and US stocks simultaneously
  - Default `cn`, maintains backward compatibility

## [3.2.4] - 2026-02-18

### Fixed
- **Unified US stock data source to YFinance** (Issue #311)
  - akshare US stock adjusted data anomalies; unified US stock historical data source to YFinance
  - Fixed ADBE and other US stock technical indicator contradiction issues

## [3.2.3] - 2026-02-18

### Fixed
- **S&P 500 real-time data missing** (Issue #273)
  - Fixed inability to get real-time quotes for US stock indices like SPX, DJI, IXIC, NDX, VIX, RUT
  - Added `us_index_mapping` module, mapping user input (e.g., SPX) to Yahoo Finance symbols (e.g., `^GSPC`)
  - US stock index and stock daily data routed directly to YfinanceFetcher, avoiding traversal of unsupported data sources

## [3.2.2] - 2026-02-16

### Added
- **PE indicator support** (Issue #296)
  - AI System Prompt added PE valuation focus
- **News timeliness filtering** (Issue #296)
  - `NEWS_MAX_AGE_DAYS`: Maximum news age (days), default 3, avoids using outdated information
- **Relaxed deviation rate for strong trend stocks** (Issue #296)
  - `BIAS_THRESHOLD`: Deviation rate threshold (%), default 5.0, configurable
  - Strong trend stocks (bullish alignment with trend strength >= 70) automatically relax deviation rate to 1.5x

## [3.2.1] - 2026-02-16

### Added
- **Eastmoney API patch configurable toggle**
  - Supports `EFINANCE_PATCH_ENABLED` environment variable to toggle Eastmoney API patch (default `true`)
  - When patch is unavailable, can be degraded off to avoid affecting the main flow

## [3.2.0] - 2026-02-15

### Added
- **CI gate unification (P0)**
  - Added `scripts/ci_gate.sh` as the single backend gate entry point
  - Main CI changed to three-stage: `backend-gate`, `docker-build`, `web-gate`
  - CI trigger changed to all PRs, avoiding Required Checks getting stuck due to path filter absence
  - `web-gate` supports on-demand triggering for frontend path changes
  - Added `network-smoke` workflow for non-blocking network scenario regression
- **Release pipeline consolidation (P0)**
  - `docker-publish` adjusted to tag-primary trigger with pre-release gate checks
  - Manual release added `release_tag` input with semver/changelog strong validation
  - Pre-release Docker smoke added (critical module imports)
- **PR template upgrade (P0)**
  - Added background, scope, verification commands and results, rollback plan, Issue linking as required fields
- **AI review coverage enhancement (P0)**
  - `pr-review` now includes `.github/workflows/**` scope
  - Added `AI_REVIEW_STRICT` toggle, optionally escalating AI review failure to blocking

## [3.1.13] - 2026-02-15

### Added
- **Analysis result summary only** (Issue #262)
  - Supports `REPORT_SUMMARY_ONLY` environment variable; when set to `true`, only pushes summary without individual stock details
  - Default `false`, suitable for quick browsing with multiple stocks

## [3.1.12] - 2026-02-15

### Added
- **Merged individual stock and market review push** (Issue #190)
  - Supports `MERGE_EMAIL_NOTIFICATION` environment variable; when set to `true`, merges individual stock analysis and market review into a single push
  - Default `false`, reduces email count and lowers the risk of being flagged as spam

## [3.1.11] - 2026-02-15

### Added
- **Anthropic Claude API support** (Issue #257)
  - Supports `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_TEMPERATURE`, `ANTHROPIC_MAX_TOKENS`
  - AI analysis priority: Gemini > Anthropic > OpenAI
- **Extract stock codes from images** (Issue #257)
  - Upload a watchlist screenshot, automatically extract stock codes via Vision LLM
  - API: `POST /api/v1/stocks/extract-from-image`; supports JPEG/PNG/WebP/GIF, max 5MB
  - Supports `OPENAI_VISION_MODEL` for separate image recognition model configuration
- **TDX data source manual configuration** (Issue #257)
  - Supports `PYTDX_HOST`, `PYTDX_PORT` or `PYTDX_SERVERS` to configure self-hosted TDX servers

## [3.1.10] - 2026-02-15

### Added
- **Run immediately configuration** (Issue #332)
  - Supports `RUN_IMMEDIATELY` environment variable; when `true`, executes once immediately after scheduled task starts
- Fixed Docker build issues

## [3.1.9] - 2026-02-14

### Added
- **Eastmoney API patch mechanism**
  - Added `patch/eastmoney_patch.py` to fix efinance upstream API changes
  - Does not affect normal operation of other data sources

## [3.1.8] - 2026-02-14

### Added
- **Webhook certificate verification toggle** (Issue #265)
  - Supports `WEBHOOK_VERIFY_SSL` environment variable; can disable HTTPS certificate verification to support self-signed certificates
  - Verification enabled by default; disabling poses MITM risk, recommended only for trusted internal networks

## [3.1.7] - 2026-02-14

### Fixed
- Fixed package import error

## [3.1.6] - 2026-02-13

### Fixed
- Fixed `query_id` inconsistency in `news_intel`

## [3.1.5] - 2026-02-13

### Added
- **Markdown to image notifications** (Issue #289)
  - Supports `MARKDOWN_TO_IMAGE_CHANNELS` config; sends image format reports for Telegram, WeChat Work, custom Webhook (Discord), and email
  - Email uses inline attachments, enhancing compatibility with clients that don't support HTML
  - Requires `wkhtmltopdf` and `imgkit` installation

## [3.1.4] - 2026-02-12

### Added
- **Stock groups sent to different emails** (Issue #268)
  - Supports `STOCK_GROUP_N` + `EMAIL_GROUP_N` config; different stock group reports sent to corresponding email addresses
  - Market review is sent to all configured emails

## [3.1.3] - 2026-02-12

### Fixed
- Fixed error `[Errno 16] Device or resource busy` when modifying configuration via page while running in Docker

## [3.1.2] - 2026-02-11

### Fixed
- Fixed Docker consistency issues, resolved critical batch processing and notification bugs

## [3.1.1] - 2026-02-11

### Changed
- `API_HOST` -> `WEBUI_HOST`: Docker Compose config item unification

## [3.1.0] - 2026-02-11

### Added
- **ETF support enhancement and code normalization**
  - Unified ETF code handling logic across data sources
  - Added `canonical_stock_code()` for unified code formatting, ensuring correct data source routing

## [3.0.5] - 2026-02-08

### Fixed
- Fixed signal emoji and recommendation inconsistency (compound recommendations like "Sell/Hold" not correctly mapped)
- Fixed `*ST` stock names markdown escaping issue in WeChat/Dashboard
- Fixed `idx.amount` being None causing market review TypeError
- Fixed analysis API returning `report=None` and ReportStrategy type inconsistency
- Fixed Tushare return type error (dict -> UnifiedRealtimeQuote) and API endpoint pointing

### Added
- Market review report injected with structured data (rise/fall statistics, index tables, sector rankings)
- Search result TTL cache (500 entry limit, FIFO eviction)
- When Tushare Token exists, automatically inject real-time quote priority
- News summary truncation length 50->200 characters

### Improvements
- Supplemented quote field request limit to max 1, reducing invalid requests

## [3.0.4] - 2026-02-07

### Added
- **Backtesting engine** (PR #269)
  - Added historical analysis record-based backtesting system, supporting return rate, win rate, max drawdown and other metric evaluation
  - WebUI integrated backtesting result display

## [3.0.3] - 2026-02-07

### Fixed
- Fixed sniper point data parsing error (PR #271)

## [3.0.2] - 2026-02-06

### Added
- Configurable email sender name (PR #272)
- Foreign stock support for English keyword search

## [3.0.1] - 2026-02-06

### Fixed
- Fixed ETF real-time quote retrieval, market data fallback, WeChat Work message chunking issues
- CI process simplification

## [3.0.0] - 2026-02-06

### Removed
- **Removed legacy WebUI**
  - Deleted legacy WebUI based on `http.server.ThreadingHTTPServer` (`web/` package)
  - Legacy WebUI functionality fully replaced by FastAPI (`api/`) + React frontend
  - `--webui` / `--webui-only` command line arguments marked as deprecated, auto-redirect to `--serve` / `--serve-only`
  - `WEBUI_ENABLED` / `WEBUI_HOST` / `WEBUI_PORT` environment variables maintained for compatibility, auto-forwarded to FastAPI service
  - `webui.py` retained as compatibility entry point, directly calls FastAPI backend on startup
  - Docker Compose removed `webui` service definition, unified to use `server` service

### Changed
- **Service layer refactoring**
  - Migrated async task service from `web/services.py` to `src/services/task_service.py`
  - Bot analysis command (`bot/commands/analyze.py`) changed to use `src.services.task_service`
  - Docker environment variables `WEBUI_HOST`/`WEBUI_PORT` renamed to `API_HOST`/`API_PORT` (old names still compatible)

## [2.3.0] - 2026-02-01

### Added
- **Enhanced US stock support** (Issue #153)
  - Implemented US stock historical data retrieval based on Akshare (`ak.stock_us_daily()`)
  - Implemented US stock real-time quotes based on Yfinance (priority strategy)
  - Added US stock code filtering and fast degradation for unsupported data sources (Tushare/Baostock/Pytdx/Efinance)

### Fixed
- Fixed AMD and other US stock codes being misidentified as A-shares (Issue #153)

## [2.2.5] - 2026-02-01

### Added
- **AstrBot message push** (PR #217)
  - Added AstrBot notification channel, supports pushing to QQ and WeChat
  - Supports HMAC SHA256 signature verification for secure communication
  - Configured via `ASTRBOT_URL` and `ASTRBOT_TOKEN`

## [2.2.4] - 2026-02-01

### Added
- **Configurable data source priority** (PR #215)
  - Supports dynamically adjusting data source priority via environment variables (e.g., `YFINANCE_PRIORITY=0`)
  - Can prioritize specific data sources (e.g., Yahoo Finance) without code changes

## [2.2.3] - 2026-01-31

### Fixed
- Updated requirements.txt, added `lxml_html_clean` dependency to resolve compatibility issues

## [2.2.2] - 2026-01-31

### Fixed
- Fixed proxy configuration case sensitivity issue (fixes #211)

## [2.2.1] - 2026-01-31

### Fixed
- **YFinance compatibility fix** (PR #210, fixes #209)
  - Fixed data parsing error caused by new yfinance version returning MultiIndex column names

## [2.2.0] - 2026-01-31

### Added
- **Multi-source fallback strategy enhancement**
  - Implemented more robust data fetching fallback mechanism (feat: multi-source fallback strategy)
  - Optimized auto-switching logic during data source failures

### Fixed
- Fixed inability to adjust tracked stocks by modifying .env file's stock_list after analyzer runs

## [2.1.14] - 2026-01-31

### Documentation
- Updated README and optimized auto-tag rules

## [2.1.13] - 2026-01-31

### Fixed
- **Tushare priority and real-time quotes** (Fixed #185)
  - Fixed Tushare data source priority setting issue
  - Fixed Tushare real-time quote retrieval functionality

## [2.1.12] - 2026-01-30

### Fixed
- Fixed proxy configuration case sensitivity issue in some scenarios
- Fixed logic for disabling proxy in local environments

## [2.1.11] - 2026-01-30

### Improvements
- **Feishu message flow optimization** (PR #192)
  - Optimized Feishu Stream mode message type handling
  - Changed Stream message mode default to off, preventing configuration error runtime crashes

## [2.1.10] - 2026-01-30

### Merged
- Merged PR #154 contribution

## [2.1.9] - 2026-01-30

### Added
- **WeChat text message support** (PR #137)
  - Added plain text message type support for WeChat push
  - Added `WECHAT_MSG_TYPE` config option

## [2.1.8] - 2026-01-30

### Fixed
- Fixed API provider display error in logs (PR #197)

## [2.1.7] - 2026-01-30

### Fixed
- Disabled proxy settings for local environments to avoid network connection issues

## [2.1.6] - 2026-01-29

### Added
- **Pytdx data source (Priority 2)**
  - Added TDX (Tongdaxin) data source, free without registration
  - Multi-server auto-switching
  - Supports real-time quotes and historical data
- **Multi-source stock name resolution**
  - DataFetcherManager added `get_stock_name()` method
  - Added `batch_get_stock_names()` for batch queries
  - Auto-fallback across multiple data sources
  - Tushare and Baostock added stock name/list methods
- **Enhanced search fallback**
  - Added `search_stock_price_fallback()` for when all data sources fail
  - Added search dimensions: market analysis, industry analysis
  - Maximum search count increased from 3 to 5
  - Improved search result format (4 results per dimension)

### Improvements
- Updated search query templates to improve relevance
- Enhanced `format_intel_report()` output structure

## [2.1.5] - 2026-01-29

### Added
- Added Pytdx data source and multi-source stock name resolution functionality

## [2.1.4] - 2026-01-29

### Documentation
- Updated sponsor information

## [2.1.3] - 2026-01-28

### Documentation
- Restructured README layout
- Added Traditional Chinese translation (README_CHT.md)

### Fixed
- Fixed WebUI unable to input US stock codes
  - Input box logic changed to convert all letters to uppercase
  - Added support for `.` input (e.g., `BRK.B`)

## [2.1.2] - 2026-01-27

### Fixed
- Fixed individual stock analysis push failure and report path issues (fixes #166)
- Fixed CR error, ensuring WeChat message maximum byte configuration takes effect

## [2.1.1] - 2026-01-26

### Added
- Added GitHub Actions auto-tag workflow
- Added yfinance fallback data source and data missing warnings

### Fixed
- Fixed docker-compose paths and documentation commands
- Dockerfile added copy src folder (fixes #145)

## [2.1.0] - 2026-01-25

### Added
- **US stock analysis support**
  - Supports direct US stock code input (e.g., `AAPL`, `TSLA`)
  - Uses YFinance as US stock data source
- **MACD and RSI technical indicators**
  - MACD: Trend confirmation, golden cross/death cross signals (golden cross above zero axis, golden cross, death cross)
  - RSI: Overbought/oversold judgment (oversold, strong, overbought)
  - Indicator signals incorporated into comprehensive scoring system
- **Discord push support** (PR #124, #125, #144)
  - Supports both Discord Webhook and Bot API methods
  - Configured via `DISCORD_WEBHOOK_URL` or `DISCORD_BOT_TOKEN` + `DISCORD_CHANNEL_ID`
- **Bot command interaction**
  - DingTalk bot supports `/analyze stock_code` command to trigger analysis
  - Supports Stream long-connection mode
- **AI temperature parameter configurable** (PR #142)
  - Supports custom AI model temperature parameter
- **Zeabur deployment support**
  - Added Zeabur image deployment workflow
  - Supports commit hash and latest dual tags

### Refactored
- **Project structure optimization**
  - Core code moved to `src/` directory, cleaner root directory
  - Documentation moved to `docs/` directory
  - Docker configuration moved to `docker/` directory
  - Fixed all import paths, maintained backward compatibility
- **Data source architecture upgrade**
  - Added data source circuit breaker mechanism, auto-switches on consecutive failures
  - Real-time quote cache optimization, batch pre-fetch reduces API calls
  - Network proxy intelligent routing, domestic interfaces auto-connect directly
- Discord bot refactored to platform adapter architecture

### Fixed
- **Network stability enhancement**
  - Auto-detect proxy configuration, force direct connection for domestic market interfaces
  - Fixed EfinanceFetcher intermittent `ProtocolError`
  - Added capture and retry mechanism for underlying network errors
- **Email rendering optimization**
  - Fixed email table not rendering issue (#134)
  - Optimized email layout, more compact and elegant
- **WeChat Work push fix**
  - Fixed incomplete market review push
  - Enhanced message splitting logic, supports more header formats
  - Added batch sending intervals to avoid rate limiting message loss
- **CI/CD fixes**
  - Fixed path reference errors in GitHub Actions

## [2.0.0] - 2026-01-24

### Added
- **US stock analysis support**
  - Supports direct US stock code input (e.g., `AAPL`, `TSLA`)
  - Uses YFinance as US stock data source
- **Bot command interaction** (PR #113)
  - DingTalk bot supports `/analyze stock_code` command to trigger analysis
  - Supports Stream long-connection mode
  - Supports choosing brief or full report
- **Discord push support** (PR #124)
  - Supports Discord Webhook push
  - Added Discord environment variables to workflow

### Fixed
- Fixed WebUI binding to 0.0.0.0 in Docker (fixed #118)
- Fixed Feishu long-connection notification issues
- Fixed `analysis_delay` undefined error
- Startup config.py detects notification channels, fixing false "not configured" prompts when custom channels are already configured

### Improvements
- Optimized Tushare priority judgment logic, improved encapsulation
- Fixed Tushare still ranked after Efinance despite priority boost
- Auto-boost Tushare data source priority when `TUSHARE_TOKEN` is configured
- Implemented 4 user feedback issues (#112, #128, #38, #119)

## [1.6.0] - 2026-01-19

### Added
- WebUI management interface and API support (PR #72)
  - New Web architecture: layered design (Server/Router/Handler/Service)
  - Core APIs: supports `/analysis` (trigger analysis), `/tasks` (query progress), `/health` (health check)
  - Interactive interface: supports entering stock codes and triggering analysis on the page, real-time progress display
  - Run mode: added `--webui-only` mode, starts Web service only
  - Resolved core requirement of [#70](https://github.com/ZhuLinsen/daily_stock_analysis/issues/70) (providing an interface to trigger analysis)
- GitHub Actions configuration flexibility enhancement ([#79](https://github.com/ZhuLinsen/daily_stock_analysis/issues/79))
  - Supports reading non-sensitive configuration from Repository Variables (e.g., STOCK_LIST, GEMINI_MODEL)
  - Maintains backward compatibility with Secrets

### Fixed
- Fixed WeChat Work/Feishu report truncation issue ([#73](https://github.com/ZhuLinsen/daily_stock_analysis/issues/73))
  - Removed unnecessary hard truncation logic in notification.py
  - Relies on underlying auto-chunking mechanism for long messages
- Fixed GitHub Workflow environment variable missing ([#80](https://github.com/ZhuLinsen/daily_stock_analysis/issues/80))
  - Fixed `CUSTOM_WEBHOOK_BEARER_TOKEN` not correctly passed to Runner

## [1.5.0] - 2026-01-17

### Added
- Single stock push mode ([#55](https://github.com/ZhuLinsen/daily_stock_analysis/issues/55))
  - Push immediately after each stock analysis, no need to wait for all to complete
  - Command line argument: `--single-notify`
  - Environment variable: `SINGLE_STOCK_NOTIFY=true`
- Custom Webhook Bearer Token authentication ([#51](https://github.com/ZhuLinsen/daily_stock_analysis/issues/51))
  - Supports Webhook endpoints requiring Token authentication
  - Environment variable: `CUSTOM_WEBHOOK_BEARER_TOKEN`

## [1.4.0] - 2026-01-17

### Added
- Pushover push support (PR #26)
  - Supports iOS/Android cross-platform push
  - Configured via `PUSHOVER_USER_KEY` and `PUSHOVER_API_TOKEN`
- Bocha Search API integration (PR #27)
  - Chinese search optimization, supports AI summaries
  - Configured via `BOCHA_API_KEYS`
- Efinance data source support (PR #59)
  - Added efinance as a data source option
- Hong Kong stock support (PR #17)
  - Supports 5-digit codes or HK prefix (e.g., `hk00700`, `hk1810`)

### Fixed
- Feishu Markdown rendering optimization (PR #34)
  - Used interactive cards and formatters to fix rendering issues
- Stock list hot reload (PR #42 fix)
  - Auto-reload `STOCK_LIST` configuration before analysis
- DingTalk Webhook 20KB limit handling
  - Long messages automatically chunked to avoid truncation
- AkShare API retry mechanism enhancement
  - Added failure cache to avoid repeated requests to failed APIs

### Improvements
- README simplification optimization
  - Advanced configuration moved to `docs/full-guide.md`


## [1.3.0] - 2026-01-12

### Added
- Custom Webhook support
  - Supports any POST JSON Webhook endpoint
  - Auto-identifies common service formats: DingTalk, Discord, Slack, Bark, etc.
  - Supports configuring multiple Webhooks (comma-separated)
  - Configured via `CUSTOM_WEBHOOK_URLS` environment variable

### Fixed
- WeChat Work long message batch sending
  - Resolved push failure when watchlist is too large, exceeding 4096 character limit
  - Smart splitting by stock analysis blocks, each batch with pagination markers (e.g., 1/3, 2/3)
  - 1-second interval between batches to avoid rate limiting

## [1.2.0] - 2026-01-11

### Added
- Multi-channel push support
  - WeChat Work Webhook
  - Feishu Webhook (new)
  - Email SMTP (new)
  - Auto-detects channel type, simpler configuration

### Improvements
- Unified to use `NOTIFICATION_URL` configuration, compatible with legacy `WECHAT_WEBHOOK_URL`
- Email supports Markdown to HTML rendering

## [1.1.0] - 2026-01-11

### Added
- OpenAI-compatible API support
  - Supports DeepSeek, Qwen (Tongyi Qianwen), Moonshot, GLM (Zhipu), etc.
  - Choose between Gemini and OpenAI format
  - Auto-degradation retry mechanism

## [1.0.0] - 2026-01-10

### Added
- AI decision dashboard analysis
  - One-sentence core conclusion
  - Precise buy/stop-loss/target levels
  - Checklist
  - Position-specific advice (no position vs. holding position)
- Market review functionality
  - Major index quotes
  - Rise/fall statistics
  - Sector rise/fall rankings
  - AI-generated review report
- Multi-data source support
  - AkShare (primary data source, free)
  - Tushare Pro
  - Baostock
  - YFinance
- News search service
  - Tavily API
  - SerpAPI
- WeChat Work bot push
- Scheduled task scheduling
- Docker deployment support
- GitHub Actions zero-cost deployment

### Technical Features
- Gemini AI model (gemini-3-flash-preview)
- 429 rate limit auto-retry + model switching
- Request delay to prevent banning
- Multi API Key load balancing
- SQLite local data storage

---

[Unreleased]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.3.0...HEAD
[2.3.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.5...v2.3.0
[2.2.5]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.4...v2.2.5
[2.2.4]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.3...v2.2.4
[2.2.3]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.2...v2.2.3
[2.2.2]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.1...v2.2.2
[2.2.1]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.14...v2.2.0
[2.1.14]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.13...v2.1.14
[2.1.13]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.12...v2.1.13
[2.1.12]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.11...v2.1.12
[2.1.11]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.10...v2.1.11
[2.1.10]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.9...v2.1.10
[2.1.9]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.8...v2.1.9
[2.1.8]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.7...v2.1.8
[2.1.7]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.6...v2.1.7
[2.1.6]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.5...v2.1.6
[2.1.5]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.4...v2.1.5
[2.1.4]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.3...v2.1.4
[2.1.3]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.2...v2.1.3
[2.1.2]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.6.0...v2.0.0
[1.6.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ZhuLinsen/daily_stock_analysis/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ZhuLinsen/daily_stock_analysis/releases/tag/v1.0.0
