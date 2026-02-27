# Complete Configuration & Deployment Guide

This document contains the complete configuration instructions for the AI Stock Analysis System, suitable for users who need advanced features or special deployment methods.

> For quick start, see [README.md](../README.md). This document covers advanced configuration.

## Project Structure

```
daily_stock_analysis/
├── main.py              # Main program entry
├── src/                 # Core business logic
│   ├── analyzer.py      # AI analyzer
│   ├── config.py        # Configuration management
│   ├── notification.py  # Message push
│   └── ...
├── data_provider/       # Multi-source data adapters
├── bot/                 # Bot interaction module
├── api/                 # FastAPI backend service
├── apps/dsa-web/        # React frontend
├── docker/              # Docker configuration
├── docs/                # Project documentation
└── .github/workflows/   # GitHub Actions
```

## Table of Contents

- [Project Structure](#project-structure)
- [GitHub Actions Detailed Configuration](#github-actions-detailed-configuration)
- [Complete Environment Variables List](#complete-environment-variables-list)
- [Docker Deployment](#docker-deployment)
- [Local Run Detailed Configuration](#local-run-detailed-configuration)
- [Scheduled Task Configuration](#scheduled-task-configuration)
- [Notification Channel Detailed Configuration](#notification-channel-detailed-configuration)
- [Data Source Configuration](#data-source-configuration)
- [Advanced Features](#advanced-features)
- [Backtesting](#backtesting)
- [Local WebUI Management Interface](#fastapi-api-service)

---

## GitHub Actions Detailed Configuration

### 1. Fork This Repository

Click the `Fork` button in the upper right corner

### 2. Configure Secrets

Go to your forked repository -> `Settings` -> `Secrets and variables` -> `Actions` -> `New repository secret`

<div align="center">
  <img src="../sources/secret_config.png" alt="GitHub Secrets Configuration Diagram" width="600">
</div>

#### AI Model Configuration (choose one)

| Secret Name | Description | Required |
|------------|------|:----:|
| `GEMINI_API_KEY` | Get free Key from [Google AI Studio](https://aistudio.google.com/) | Yes* |
| `OPENAI_API_KEY` | OpenAI compatible API Key (supports DeepSeek, Qwen, etc.) | Optional |
| `OPENAI_BASE_URL` | OpenAI compatible API URL (e.g., `https://api.deepseek.com/v1`) | Optional |
| `OPENAI_MODEL` | Model name (e.g., `gemini-3.1-pro-preview`, `deepseek-chat`, `gpt-5.2`) | Optional |

> *Note: Configure at least one of `GEMINI_API_KEY` and `OPENAI_API_KEY`

#### Notification Channel Configuration (can configure multiple, all will push simultaneously)

| Secret Name | Description | Required |
|------------|------|:----:|
| `WECHAT_WEBHOOK_URL` | WeChat Work Webhook URL | Optional |
| `FEISHU_WEBHOOK_URL` | Feishu Webhook URL | Optional |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token (obtain from @BotFather) | Optional |
| `TELEGRAM_CHAT_ID` | Telegram Chat ID | Optional |
| `TELEGRAM_MESSAGE_THREAD_ID` | Telegram Topic ID (for sending to sub-topics) | Optional |
| `DISCORD_WEBHOOK_URL` | Discord Webhook URL ([how to create](https://support.discord.com/hc/en-us/articles/228383668)) | Optional |
| `DISCORD_BOT_TOKEN` | Discord Bot Token (choose either this or Webhook) | Optional |
| `DISCORD_CHANNEL_ID` | Discord Channel ID (required when using Bot) | Optional |
| `EMAIL_SENDER` | Sender email (e.g., `xxx@qq.com`) | Optional |
| `EMAIL_PASSWORD` | Email authorization code (not login password) | Optional |
| `EMAIL_RECEIVERS` | Recipient email (comma-separated for multiple, leave empty to send to self) | Optional |
| `EMAIL_SENDER_NAME` | Sender display name (default: daily_stock_analysis Stock Analysis Assistant) | Optional |
| `PUSHPLUS_TOKEN` | PushPlus Token ([Get here](https://www.pushplus.plus), Chinese push service) | Optional |
| `SERVERCHAN3_SENDKEY` | ServerChan v3 Sendkey ([Get here](https://sc3.ft07.com/), mobile app push service) | Optional |
| `CUSTOM_WEBHOOK_URLS` | Custom Webhook (supports DingTalk, etc., comma-separated for multiple) | Optional |
| `CUSTOM_WEBHOOK_BEARER_TOKEN` | Custom Webhook Bearer Token (for Webhooks requiring authentication) | Optional |
| `WEBHOOK_VERIFY_SSL` | Webhook HTTPS certificate verification (default true). Set to false to support self-signed certificates. Warning: disabling poses serious security risks (MITM), only for trusted internal networks | Optional |

> *Note: Configure at least one channel; multiple channels push simultaneously

#### Push Behavior Configuration

| Secret Name | Description | Required |
|------------|------|:----:|
| `SINGLE_STOCK_NOTIFY` | Single stock push mode: set to `true` to push immediately after each stock analysis | Optional |
| `REPORT_TYPE` | Report type: `simple` (brief) or `full` (complete), Docker environments recommended `full` | Optional |
| `REPORT_SUMMARY_ONLY` | Analysis result summary only: when set to `true`, only pushes summary without individual stock details; suitable for quick browsing with multiple stocks (default false, Issue #262) | Optional |
| `ANALYSIS_DELAY` | Delay between individual stock and market analysis (seconds), avoids API rate limiting, e.g., `10` | Optional |
| `MERGE_EMAIL_NOTIFICATION` | Merge individual stock and market review push (default false), reduces email count and spam risk; mutually exclusive with `SINGLE_STOCK_NOTIFY` (merge doesn't work in single stock mode) | Optional |
| `MARKDOWN_TO_IMAGE_CHANNELS` | Channels to convert Markdown to image for sending (comma-separated): telegram,wechat,custom,email, requires wkhtmltopdf installation | Optional |
| `MARKDOWN_TO_IMAGE_MAX_CHARS` | Don't convert to image above this length, avoids oversized images (default 15000) | Optional |

#### Other Configuration

| Secret Name | Description | Required |
|------------|------|:----:|
| `STOCK_LIST` | Watchlist stock codes, e.g., `600519,300750,002594` | Yes |
| `TAVILY_API_KEYS` | [Tavily](https://tavily.com/) Search API (news search) | Recommended |
| `BOCHA_API_KEYS` | [Bocha Search](https://open.bocha.cn/) Web Search API (Chinese search optimization, supports AI summaries, comma-separated for multiple keys) | Optional |
| `BRAVE_API_KEYS` | [Brave Search](https://brave.com/search/api/) API (privacy-first, US stock optimization, comma-separated for multiple keys) | Optional |
| `SERPAPI_API_KEYS` | [SerpAPI](https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis) backup search | Optional |
| `TUSHARE_TOKEN` | [Tushare Pro](https://tushare.pro/weborder/#/login?reg=834638) Token | Optional |

#### Minimum Configuration Example

To get started quickly, configure at minimum:

1. **AI Model**: `AIHUBMIX_KEY` ([AIHubmix](https://aihubmix.com/?aff=CfMq), one key for multiple models), `GEMINI_API_KEY`, or `OPENAI_API_KEY`
2. **Notification Channel**: Configure at least one, e.g., `WECHAT_WEBHOOK_URL` or `EMAIL_SENDER` + `EMAIL_PASSWORD`
3. **Stock List**: `STOCK_LIST` (required)
4. **Search API**: `TAVILY_API_KEYS` (strongly recommended for news search)

> After configuring the above 4 items, you're ready to go!

### 3. Enable Actions

1. Go to your forked repository
2. Click the `Actions` tab at the top
3. If prompted, click `I understand my workflows, go ahead and enable them`

### 4. Manual Test

1. Go to the `Actions` tab
2. Select `Daily Stock Analysis` workflow on the left
3. Click the `Run workflow` button on the right
4. Select run mode
5. Click the green `Run workflow` to confirm

### 5. Done!

By default, auto-executes every workday at **18:00 (Beijing Time)**.

---

## Complete Environment Variables List

### AI Model Configuration

| Variable | Description | Default | Required |
|--------|------|--------|:----:|
| `AIHUBMIX_KEY` | [AIHubmix](https://aihubmix.com/?aff=CfMq) API Key, one key to switch between all models, no additional Base URL configuration needed | - | Optional |
| `GEMINI_API_KEY` | Google Gemini API Key | - | Optional |
| `GEMINI_MODEL` | Primary model name | `gemini-3-flash-preview` | No |
| `GEMINI_MODEL_FALLBACK` | Fallback model | `gemini-2.5-flash` | No |
| `OPENAI_API_KEY` | OpenAI compatible API Key | - | Optional |
| `OPENAI_BASE_URL` | OpenAI compatible API URL | - | Optional |
| `OPENAI_MODEL` | OpenAI model name (AIHubmix users can use e.g., `gemini-3.1-pro-preview`, `gemini-3-flash-preview`, `gpt-5.2`) | `gpt-5.2` | Optional |
| `ANTHROPIC_API_KEY` | Anthropic Claude API Key | - | Optional |
| `ANTHROPIC_MODEL` | Claude model name | `claude-3-5-sonnet-20241022` | Optional |
| `ANTHROPIC_TEMPERATURE` | Claude temperature parameter (0.0-1.0) | `0.7` | Optional |
| `ANTHROPIC_MAX_TOKENS` | Claude maximum response tokens | `8192` | Optional |

> *Note: Configure at least one of `AIHUBMIX_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, and `OPENAI_API_KEY`. `AIHUBMIX_KEY` doesn't require `OPENAI_BASE_URL` configuration, the system auto-adapts.

### Notification Channel Configuration

| Variable | Description | Required |
|--------|------|:----:|
| `WECHAT_WEBHOOK_URL` | WeChat Work bot Webhook URL | Optional |
| `FEISHU_WEBHOOK_URL` | Feishu bot Webhook URL | Optional |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token | Optional |
| `TELEGRAM_CHAT_ID` | Telegram Chat ID | Optional |
| `TELEGRAM_MESSAGE_THREAD_ID` | Telegram Topic ID | Optional |
| `DISCORD_WEBHOOK_URL` | Discord Webhook URL | Optional |
| `DISCORD_BOT_TOKEN` | Discord Bot Token (choose either this or Webhook) | Optional |
| `DISCORD_CHANNEL_ID` | Discord Channel ID (required when using Bot) | Optional |
| `DISCORD_MAX_WORDS` | Discord max word limit (default: free server limit 2000) | Optional |
| `EMAIL_SENDER` | Sender email | Optional |
| `EMAIL_PASSWORD` | Email authorization code (not login password) | Optional |
| `EMAIL_RECEIVERS` | Recipient email (comma-separated, leave empty to send to self) | Optional |
| `EMAIL_SENDER_NAME` | Sender display name | Optional |
| `STOCK_GROUP_N` / `EMAIL_GROUP_N` | Send stock groups to different emails (Issue #268), e.g., `STOCK_GROUP_1=600519,300750` paired with `EMAIL_GROUP_1=user1@example.com` | Optional |
| `CUSTOM_WEBHOOK_URLS` | Custom Webhook (comma-separated) | Optional |
| `CUSTOM_WEBHOOK_BEARER_TOKEN` | Custom Webhook Bearer Token | Optional |
| `WEBHOOK_VERIFY_SSL` | Webhook HTTPS certificate verification (default true). Set to false to support self-signed. Warning: disabling poses serious security risks | Optional |
| `PUSHOVER_USER_KEY` | Pushover User Key | Optional |
| `PUSHOVER_API_TOKEN` | Pushover API Token | Optional |
| `PUSHPLUS_TOKEN` | PushPlus Token (Chinese push service) | Optional |
| `SERVERCHAN3_SENDKEY` | ServerChan v3 Sendkey | Optional |

#### Feishu Cloud Document Configuration (optional, solves message truncation)

| Variable | Description | Required |
|--------|------|:----:|
| `FEISHU_APP_ID` | Feishu Application ID | Optional |
| `FEISHU_APP_SECRET` | Feishu Application Secret | Optional |
| `FEISHU_FOLDER_TOKEN` | Feishu Cloud Drive Folder Token | Optional |

> Feishu Cloud Document configuration steps:
> 1. Create an application in the [Feishu Developer Console](https://open.feishu.cn/app)
> 2. Configure GitHub Secrets
> 3. Create a group and add the application bot
> 4. Add the group as a collaborator in the cloud drive folder (with management permissions)

### Search Service Configuration

| Variable | Description | Required |
|--------|------|:----:|
| `TAVILY_API_KEYS` | Tavily Search API Key (recommended) | Recommended |
| `BOCHA_API_KEYS` | Bocha Search API Key (Chinese optimization) | Optional |
| `BRAVE_API_KEYS` | Brave Search API Key (US stock optimization) | Optional |
| `SERPAPI_API_KEYS` | SerpAPI backup search | Optional |
| `NEWS_MAX_AGE_DAYS` | Maximum news age (days), limits search results to recent period | Default `3` |
| `BIAS_THRESHOLD` | Deviation rate threshold (%), warns against chasing highs above this; strong trend stocks auto-relax to 1.5x | Default `5.0` |

### Data Source Configuration

| Variable | Description | Default | Required |
|--------|------|--------|:----:|
| `TUSHARE_TOKEN` | Tushare Pro Token | - | Optional |
| `ENABLE_REALTIME_QUOTE` | Enable real-time quotes (uses historical close price when disabled) | `true` | Optional |
| `ENABLE_REALTIME_TECHNICAL_INDICATORS` | Intraday real-time technical analysis: when enabled, uses real-time price to calculate MA5/MA10/MA20 and bullish alignment (Issue #234); when disabled, uses previous close | `true` | Optional |
| `ENABLE_CHIP_DISTRIBUTION` | Enable chip distribution analysis (this API is unstable, recommended to disable for cloud deployments) | `true` | Optional |
| `REALTIME_SOURCE_PRIORITY` | Real-time quote data source priority (comma-separated), e.g., `tencent,akshare_sina,efinance,akshare_em` | See .env.example | Optional |

### Other Configuration

| Variable | Description | Default |
|--------|------|--------|
| `STOCK_LIST` | Watchlist stock codes (comma-separated) | - |
| `ADMIN_AUTH_ENABLED` | Web login: set to `true` to enable password protection; set initial password on web page on first visit, change in "System Settings > Change Password"; reset with `python -m src.auth reset_password` if forgotten | `false` |
| `TRUST_X_FORWARDED_FOR` | Set to `true` for reverse proxy deployment, gets real IP from `X-Forwarded-For` (rate limiting, etc.); keep `false` for direct public access to prevent forgery | `false` |
| `MAX_WORKERS` | Concurrent thread count | `3` |
| `MARKET_REVIEW_ENABLED` | Enable market review | `true` |
| `MARKET_REVIEW_REGION` | Market review region: cn (A-shares), us (US stocks), both, us suitable for users focusing only on US stocks | `cn` |
| `TRADING_DAY_CHECK_ENABLED` | Trading day check: default `true`, skips execution on non-trading days; set to `false` or use `--force-run` to force execution (Issue #373) | `true` |
| `SCHEDULE_ENABLED` | Enable scheduled tasks | `false` |
| `SCHEDULE_TIME` | Scheduled execution time | `18:00` |
| `LOG_DIR` | Log directory | `./logs` |

---

## Docker Deployment

The Dockerfile uses multi-stage builds; the frontend is automatically packaged and built into `static/` during image build.
To override static resources, mount local `static/` to `/app/static` in the container.

### Quick Start

```bash
# 1. Clone repository
git clone https://github.com/ZhuLinsen/daily_stock_analysis.git
cd daily_stock_analysis

# 2. Configure environment variables
cp .env.example .env
vim .env  # Fill in API Keys and configuration

# 3. Start containers
docker-compose -f ./docker/docker-compose.yml up -d server     # Web service mode (recommended, provides API and WebUI)
docker-compose -f ./docker/docker-compose.yml up -d analyzer   # Scheduled task mode
docker-compose -f ./docker/docker-compose.yml up -d            # Start both modes simultaneously

# 4. Access WebUI
# http://localhost:8000

# 5. View logs
docker-compose -f ./docker/docker-compose.yml logs -f server
```

### Run Mode Description

| Command | Description | Port |
|------|------|------|
| `docker-compose -f ./docker/docker-compose.yml up -d server` | Web service mode, provides API and WebUI | 8000 |
| `docker-compose -f ./docker/docker-compose.yml up -d analyzer` | Scheduled task mode, auto-executes daily | - |
| `docker-compose -f ./docker/docker-compose.yml up -d` | Start both modes simultaneously | 8000 |

### Docker Compose Configuration

`docker-compose.yml` uses YAML anchors for configuration reuse:

```yaml
version: '3.8'

x-common: &common
  build:
    context: ..
    dockerfile: docker/Dockerfile
  restart: unless-stopped
  env_file:
    - ../.env
  environment:
    - TZ=Asia/Shanghai
  volumes:
    - ../data:/app/data
    - ../logs:/app/logs
    - ../reports:/app/reports
    - ../.env:/app/.env

services:
  # Scheduled task mode
  analyzer:
    <<: *common
    container_name: stock-analyzer

  # FastAPI mode
  server:
    <<: *common
    container_name: stock-server
    command: ["python", "main.py", "--serve-only", "--host", "0.0.0.0", "--port", "8000"]
    ports:
      - "8000:8000"
```

### Common Commands

```bash
# View running status
docker-compose -f ./docker/docker-compose.yml ps

# View logs
docker-compose -f ./docker/docker-compose.yml logs -f server

# Stop services
docker-compose -f ./docker/docker-compose.yml down

# Rebuild image (after code update)
docker-compose -f ./docker/docker-compose.yml build --no-cache
docker-compose -f ./docker/docker-compose.yml up -d server
```

### Manual Image Build

```bash
docker build -f docker/Dockerfile -t stock-analysis .
docker run -d --env-file .env -p 8000:8000 -v ./data:/app/data stock-analysis python main.py --serve-only --host 0.0.0.0 --port 8000
```

---

## Local Run Detailed Configuration

### Install Dependencies

```bash
# Python 3.10+ recommended
pip install -r requirements.txt

# Or use conda
conda create -n stock python=3.10
conda activate stock
pip install -r requirements.txt
```

### Command Line Arguments

```bash
python main.py                        # Full analysis (individual stocks + market review)
python main.py --market-review        # Market review only
python main.py --no-market-review     # Individual stock analysis only
python main.py --stocks 600519,300750 # Specify stocks
python main.py --dry-run              # Fetch data only, no AI analysis
python main.py --no-notify            # Don't send push notifications
python main.py --schedule             # Scheduled task mode
python main.py --force-run            # Force execution even on non-trading days (Issue #373)
python main.py --debug                # Debug mode (verbose logging)
python main.py --workers 5            # Specify concurrent worker count
```

---

## Scheduled Task Configuration

### GitHub Actions Scheduling

Edit `.github/workflows/daily_analysis.yml`:

```yaml
schedule:
  # UTC time, Beijing time = UTC + 8
  - cron: '0 10 * * 1-5'   # Monday to Friday 18:00 (Beijing Time)
```

Common time reference:

| Beijing Time | UTC cron expression |
|---------|----------------|
| 09:30 | `'30 1 * * 1-5'` |
| 12:00 | `'0 4 * * 1-5'` |
| 15:00 | `'0 7 * * 1-5'` |
| 18:00 | `'0 10 * * 1-5'` |
| 21:00 | `'0 13 * * 1-5'` |

### Local Scheduled Tasks

The built-in scheduler supports running analysis daily at a specified time (default 18:00).

#### Command Line Method

```bash
# Start scheduled mode (executes immediately on start, then daily at 18:00)
python main.py --schedule

# Start scheduled mode (no immediate execution, waits for next scheduled trigger)
python main.py --schedule --no-run-immediately
```

#### Environment Variable Method

You can also configure scheduled behavior via environment variables (applicable to Docker or .env):

| Variable | Description | Default | Example |
|--------|------|:-------:|:-----:|
| `SCHEDULE_ENABLED` | Whether to enable scheduled tasks | `false` | `true` |
| `SCHEDULE_TIME` | Daily execution time (HH:MM) | `18:00` | `09:30` |
| `SCHEDULE_RUN_IMMEDIATELY` | Whether to run immediately when service starts | `true` | `false` |
| `TRADING_DAY_CHECK_ENABLED` | Trading day check: skips execution on non-trading days; set to `false` to force execution | `true` | `false` |

For example, in Docker:

```bash
# Set to not analyze immediately on startup
docker run -e SCHEDULE_ENABLED=true -e SCHEDULE_RUN_IMMEDIATELY=false ...
```

#### Trading Day Detection (Issue #373)

By default, determines if it's a trading day based on watchlist markets (A-shares / HK stocks / US stocks) and `MARKET_REVIEW_REGION`:
- Uses `exchange-calendars` to distinguish A-share / HK stock / US stock trading calendars (including holidays)
- With mixed holdings, each stock is only analyzed on its market's trading day; stocks on market holidays are skipped that day
- When all related markets are on non-trading days, the entire execution is skipped (no pipeline startup, no push notifications)
- Override: `TRADING_DAY_CHECK_ENABLED=false` or command line `--force-run`

#### Using Crontab

If you don't want to use a persistent process, you can also use the system's Cron:

```bash
crontab -e
# Add: 0 18 * * 1-5 cd /path/to/project && python main.py
```

---

## Notification Channel Detailed Configuration

### WeChat Work

1. Add a "Group Bot" in a WeChat Work group chat
2. Copy the Webhook URL
3. Set `WECHAT_WEBHOOK_URL`

### Feishu

1. Add a "Custom Bot" in a Feishu group chat
2. Copy the Webhook URL
3. Set `FEISHU_WEBHOOK_URL`

### Telegram

1. Chat with @BotFather to create a Bot
2. Get the Bot Token
3. Get the Chat ID (via @userinfobot)
4. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
5. (Optional) To send to a Topic, set `TELEGRAM_MESSAGE_THREAD_ID` (get from Topic link ending)

### Email

1. Enable SMTP service for your email
2. Get the authorization code (not login password)
3. Set `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECEIVERS`

Supported email providers:
- QQ Mail: smtp.qq.com:465
- 163 Mail: smtp.163.com:465
- Gmail: smtp.gmail.com:587

**Send stock groups to different emails** (Issue #268, optional):
Configure `STOCK_GROUP_N` and `EMAIL_GROUP_N` to send different stock group reports to different email addresses, e.g., for multiple people sharing analysis without interference. Market review is sent to all configured emails.

```bash
STOCK_GROUP_1=600519,300750
EMAIL_GROUP_1=user1@example.com
STOCK_GROUP_2=002594,AAPL
EMAIL_GROUP_2=user2@example.com
```

### Custom Webhook

Supports any POST JSON Webhook, including:
- DingTalk bot
- Discord Webhook
- Slack Webhook
- Bark (iOS push)
- Self-hosted services

Set `CUSTOM_WEBHOOK_URLS`, comma-separated for multiple.

### Discord

Discord supports two push methods:

**Method 1: Webhook (recommended, simple)**

1. Create a Webhook in Discord channel settings
2. Copy the Webhook URL
3. Configure environment variables:

```bash
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/xxx/yyy
```

**Method 2: Bot API (requires more permissions)**

1. Create an application at [Discord Developer Portal](https://discord.com/developers/applications)
2. Create a Bot and get the Token
3. Invite the Bot to your server
4. Get the channel ID (right-click channel in developer mode to copy)
5. Configure environment variables:

```bash
DISCORD_BOT_TOKEN=your_bot_token
DISCORD_CHANNEL_ID=your_channel_id
```

### Pushover (iOS/Android Push)

[Pushover](https://pushover.net/) is a cross-platform push service supporting iOS and Android.

1. Register a Pushover account and download the App
2. Get User Key from [Pushover Dashboard](https://pushover.net/)
3. Create an Application to get the API Token
4. Configure environment variables:

```bash
PUSHOVER_USER_KEY=your_user_key
PUSHOVER_API_TOKEN=your_api_token
```

Features:
- Supports iOS/Android dual platforms
- Supports notification priority and sound settings
- Free quota sufficient for personal use (10,000 per month)
- Messages retained for 7 days

### Markdown to Image (Optional)

Configure `MARKDOWN_TO_IMAGE_CHANNELS` to send reports as images to channels that don't support Markdown (telegram, wechat, custom, email).

**Dependency Installation**:

1. **imgkit**: Already included in `requirements.txt`, installed automatically with `pip install -r requirements.txt`
2. **wkhtmltopdf**: System-level dependency, manual installation required:
   - **macOS**: `brew install wkhtmltopdf`
   - **Debian/Ubuntu**: `apt install wkhtmltopdf`

If not installed or installation fails, automatically falls back to Markdown text sending.

---

## Data Source Configuration

The system uses AkShare (free) by default, and also supports other data sources:

### AkShare (Default)
- Free, no configuration needed
- Data source: Eastmoney scraper

### Tushare Pro
- Requires registration to get Token
- More stable, more complete data
- Set `TUSHARE_TOKEN`

### Baostock
- Free, no configuration needed
- Used as backup data source

### YFinance
- Free, no configuration needed
- Supports US stock/HK stock data
- US stock historical data and real-time quotes are unified to use YFinance, avoiding technical indicator errors caused by akshare US stock adjusted data anomalies

---

## Advanced Features

### HK Stock Support

Use `hk` prefix for HK stock codes:

```bash
STOCK_LIST=600519,hk00700,hk01810
```

### ETF & Index Analysis

For index-tracking ETFs and US stock indices (e.g., VOO, QQQ, SPY, 510050, SPX, DJI, IXIC), analysis focuses only on **index trends, tracking error, and market liquidity**, excluding fund manager/issuer company-level risks (lawsuits, reputation, executive changes, etc.). Risk alerts and performance expectations are based on overall index constituent performance, avoiding misidentifying fund company news as negative signals for the underlying asset. See Issue #274 for details.

### Multi-Model Switching

Configure multiple models, the system auto-switches:

```bash
# Gemini (primary)
GEMINI_API_KEY=xxx
GEMINI_MODEL=gemini-3-flash-preview

# OpenAI compatible (fallback)
OPENAI_API_KEY=xxx
OPENAI_BASE_URL=https://api.deepseek.com/v1
OPENAI_MODEL=deepseek-chat
# Thinking mode: deepseek-reasoner, deepseek-r1, qwq etc. auto-detected; deepseek-chat auto-enabled by model name
```

### LiteLLM Proxy (Unified Multi-Model Gateway)

Through LiteLLM Proxy, you can unify routing of Gemini, DeepSeek, Claude and other models behind a single OpenAI-compatible interface, with automatic handling of Reasoning model (Gemini 3, etc.) `thought_signature` passthrough, avoiding 400 errors in multi-turn tool calls.

See [LiteLLM Proxy Integration Guide](LITELLM_PROXY_SETUP.md) for details.

> Warning: When using LiteLLM Proxy, you must clear `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `AIHUBMIX_KEY`,
> and only keep `OPENAI_BASE_URL` + `OPENAI_API_KEY` + `OPENAI_MODEL`, otherwise the system will prioritize the native SDK and bypass the Proxy.

### Debug Mode

```bash
python main.py --debug
```

Log file locations:
- Regular logs: `logs/stock_analysis_YYYYMMDD.log`
- Debug logs: `logs/stock_analysis_debug_YYYYMMDD.log`

---

## Backtesting

The backtesting module automatically performs post-hoc verification of historical AI analysis records, evaluating the accuracy of analysis recommendations.

### How It Works

1. Select `AnalysisHistory` records that have passed the cooling period (default 14 days)
2. Fetch daily candlestick data after the analysis date (forward-looking candlesticks)
3. Infer expected direction from operation recommendations and compare with actual price movement
4. Evaluate take-profit/stop-loss hit scenarios, simulate execution returns
5. Aggregate into overall and per-stock performance metrics

### Operation Recommendation Mapping

| Recommendation | Position Inference | Expected Direction | Win Condition |
|---------|---------|---------|---------|
| Buy/Add Position/Strong Buy | long | up | Gain >= neutral band |
| Sell/Reduce Position/Strong Sell | cash | down | Loss >= neutral band |
| Hold | long | not_down | No significant decline |
| Wait/Observe | cash | flat | Price within neutral band |

### Configuration

Set the following variables in `.env` (all have defaults, optional):

| Variable | Default | Description |
|------|-------|------|
| `BACKTEST_ENABLED` | `true` | Whether to auto-run backtest after daily analysis |
| `BACKTEST_EVAL_WINDOW_DAYS` | `10` | Evaluation window (trading days) |
| `BACKTEST_MIN_AGE_DAYS` | `14` | Only backtest records older than N days, avoiding incomplete data |
| `BACKTEST_ENGINE_VERSION` | `v1` | Engine version number, used to distinguish results when upgrading logic |
| `BACKTEST_NEUTRAL_BAND_PCT` | `2.0` | Neutral band threshold (%), within +/-2% considered range-bound |

### Auto Execution

Backtesting is auto-triggered after the daily analysis pipeline completes (non-blocking, failure doesn't affect push notifications). Can also be triggered manually via API.

### Evaluation Metrics

| Metric | Description |
|------|------|
| `direction_accuracy_pct` | Direction prediction accuracy (expected direction matches actual) |
| `win_rate_pct` | Win rate (wins / (wins+losses), excluding neutral) |
| `avg_stock_return_pct` | Average stock return rate |
| `avg_simulated_return_pct` | Average simulated execution return rate (including take-profit/stop-loss exits) |
| `stop_loss_trigger_rate` | Stop-loss trigger rate (only counts records with configured stop-loss) |
| `take_profit_trigger_rate` | Take-profit trigger rate (only counts records with configured take-profit) |

---

## FastAPI API Service

FastAPI provides RESTful API service, supporting configuration management and triggering analysis.

### Startup Methods

| Command | Description |
|------|------|
| `python main.py --serve` | Start API service + execute one full analysis |
| `python main.py --serve-only` | Start API service only, trigger analysis manually |

### Features

- **Configuration Management** - View/modify watchlist
- **Quick Analysis** - Trigger analysis via API endpoint
- **Real-time Progress** - Analysis task status updates in real-time, supports multi-task parallelism
- **Backtest Verification** - Evaluate historical analysis accuracy, query direction win rate and simulated returns
- **API Documentation** - Visit `/docs` to view Swagger UI

### API Endpoints

| Endpoint | Method | Description |
|------|------|------|
| `/api/v1/analysis/analyze` | POST | Trigger stock analysis |
| `/api/v1/analysis/tasks` | GET | Query task list |
| `/api/v1/analysis/status/{task_id}` | GET | Query task status |
| `/api/v1/history` | GET | Query analysis history |
| `/api/v1/backtest/run` | POST | Trigger backtest |
| `/api/v1/backtest/results` | GET | Query backtest results (paginated) |
| `/api/v1/backtest/performance` | GET | Get overall backtest performance |
| `/api/v1/backtest/performance/{code}` | GET | Get individual stock backtest performance |
| `/api/v1/stocks/extract-from-image` | POST | Extract stock codes from image (multipart, timeout 60s) |
| `/api/health` | GET | Health check |
| `/docs` | GET | API Swagger documentation |

**Usage Examples**:
```bash
# Health check
curl http://127.0.0.1:8000/api/health

# Trigger analysis (A-share)
curl -X POST http://127.0.0.1:8000/api/v1/analysis/analyze \
  -H 'Content-Type: application/json' \
  -d '{"stock_code": "600519"}'

# Query task status
curl http://127.0.0.1:8000/api/v1/analysis/status/<task_id>

# Trigger backtest (all stocks)
curl -X POST http://127.0.0.1:8000/api/v1/backtest/run \
  -H 'Content-Type: application/json' \
  -d '{"force": false}'

# Trigger backtest (specific stock)
curl -X POST http://127.0.0.1:8000/api/v1/backtest/run \
  -H 'Content-Type: application/json' \
  -d '{"code": "600519", "force": false}'

# Query overall backtest performance
curl http://127.0.0.1:8000/api/v1/backtest/performance

# Query individual stock backtest performance
curl http://127.0.0.1:8000/api/v1/backtest/performance/600519

# Paginated query of backtest results
curl "http://127.0.0.1:8000/api/v1/backtest/results?page=1&limit=20"
```

### Custom Configuration

Modify default port or allow LAN access:

```bash
python main.py --serve-only --host 0.0.0.0 --port 8888
```

### Supported Stock Code Formats

| Type | Format | Examples |
|------|------|------|
| A-shares | 6 digits | `600519`, `000001`, `300750` |
| HK stocks | hk + 5 digits | `hk00700`, `hk09988` |
| US stocks | 1-5 letters (optional .X suffix) | `AAPL`, `TSLA`, `BRK.B` |
| US stock indices | SPX/DJI/IXIC etc. | `SPX`, `DJI`, `NASDAQ`, `VIX` |

### Notes

- Browser access: `http://127.0.0.1:8000` (or your configured port)
- Push notifications automatically sent to configured channels after analysis completion
- This feature is auto-disabled in GitHub Actions environment

---

## FAQ

### Q: Push messages being truncated?
A: WeChat Work/Feishu have message length limits. The system already auto-segments messages. For complete content, configure the Feishu Cloud Document feature.

### Q: Data fetch failed?
A: AkShare uses scraping mechanisms and may be temporarily rate-limited. The system has retry mechanisms configured; usually just wait a few minutes and retry.

### Q: How to add watchlist stocks?
A: Modify the `STOCK_LIST` environment variable, separate multiple codes with commas.

### Q: GitHub Actions not executing?
A: Check if Actions is enabled, and if the cron expression is correct (note: it's UTC time).

---

For more questions, please [submit an Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues)
