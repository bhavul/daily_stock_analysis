<div align="center">

# 📈 Intelligent Stock Analysis System

[![GitHub stars](https://img.shields.io/github/stars/ZhuLinsen/daily_stock_analysis?style=social)](https://github.com/ZhuLinsen/daily_stock_analysis/stargazers)
[![CI](https://github.com/ZhuLinsen/daily_stock_analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/ZhuLinsen/daily_stock_analysis/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-Ready-2088FF?logo=github-actions&logoColor=white)](https://github.com/features/actions)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/)

> 🤖 AI large-model-based intelligent analysis system for A-shares/HK stocks/US stocks watchlist, automatically analyzes daily and pushes a "Decision Dashboard" to WeChat Work/Feishu/Telegram/Email

[**Features**](#-features) · [**Quick Start**](#-quick-start) · [**Notification Preview**](#-notification-preview) · [**Full Guide**](docs/full-guide.md) · [**FAQ**](docs/FAQ.md) · [**Changelog**](docs/CHANGELOG.md)

Simplified Chinese | [English](docs/README_EN.md) | [Traditional Chinese](docs/README_CHT.md)

</div>

## 💖 Sponsors
<div align="center">
  <a href="https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis" target="_blank">
    <img src="./sources/serpapi_banner_zh.png" alt="Easily scrape real-time financial news data from search engines - SerpApi" height="160">
  </a>
</div>
<br>


## ✨ Features

| Module | Feature | Description |
|------|------|------|
| AI | Decision Dashboard | One-sentence core conclusion + precise buy/sell price levels + operation checklist |
| Analysis | Multi-dimensional Analysis | Technical analysis (intraday real-time MA/bullish alignment) + chip distribution + sentiment intelligence + real-time quotes |
| Market | Global Markets | Supports A-shares, HK stocks, US stocks and US stock indices (SPX, DJI, IXIC, etc.) |
| Review | Market Review | Daily market overview, sector gains/losses; supports cn(A-shares)/us(US stocks)/both switching |
| Image Recognition | Add from Image | Upload watchlist screenshots, Vision LLM automatically extracts stock codes, one-click add to monitoring |
| Backtesting | AI Backtest Verification | Automatically evaluates historical analysis accuracy, directional win rate, take-profit/stop-loss hit rate |
| **Agent Stock Q&A** | **Strategy Dialog** | **Multi-turn strategy Q&A, supports 11 built-in strategies including MA golden cross/Chan theory/Elliott wave, full chain across Web/Bot/API** |
| Notification | Multi-channel Notification | WeChat Work, Feishu, Telegram, DingTalk, Email, Pushover |
| Automation | Scheduled Execution | GitHub Actions scheduled execution, no server required |

### Tech Stack and Data Sources

| Type | Supported |
|------|------|
| AI Models | [AIHubMix](https://aihubmix.com/?aff=CfMq), Gemini (free), OpenAI compatible, DeepSeek, Tongyi Qianwen, Claude, Ollama, LiteLLM Proxy |
| Market Data | AkShare, Tushare, Pytdx, Baostock, YFinance |
| News Search | Tavily, SerpAPI, Bocha, Brave |

> Note: US stock historical data and real-time quotes use YFinance uniformly to ensure adjusted price consistency

### Built-in Trading Discipline

| Rule | Description |
|------|------|
| No Chasing Highs | Automatically warns of risk when deviation rate exceeds threshold (default 5%, configurable); automatically relaxes for strong trending stocks |
| Trend Trading | MA5 > MA10 > MA20 bullish alignment |
| Precise Price Levels | Buy price, stop-loss price, target price |
| Checklist | Each condition marked as "Met / Caution / Not Met" |
| News Timeliness | Configurable maximum news age (default 3 days) to avoid using outdated information |

## 🚀 Quick Start

### Method 1: GitHub Actions (Recommended)

> Deploy in 5 minutes, zero cost, no server required.


#### 1. Fork This Repository

Click the `Fork` button in the top right corner (and give it a Star while you're at it)

#### 2. Configure Secrets

`Settings` → `Secrets and variables` → `Actions` → `New repository secret`

**AI Model Configuration (configure at least one)**

> 💡 **Recommended: [AIHubMix](https://aihubmix.com/?aff=CfMq)**: One Key to access Gemini, GPT, Claude, DeepSeek and other mainstream global models, no VPN needed, includes free models (glm-5, gpt-4o-free, etc.), paid models with high stability and unlimited concurrency. This project enjoys a **10% top-up discount**.

| Secret Name | Description | Required |
|------------|------|:----:|
| `AIHUBMIX_KEY` | [AIHubMix](https://aihubmix.com/?aff=CfMq) API Key, one Key to switch between all models, free models available | Optional |
| `GEMINI_API_KEY` | Get free Key from [Google AI Studio](https://aistudio.google.com/) (VPN required) | Optional |
| `ANTHROPIC_API_KEY` | [Anthropic Claude](https://console.anthropic.com/) API Key | Optional |
| `ANTHROPIC_MODEL` | Claude model (e.g., `claude-3-5-sonnet-20241022`) | Optional |
| `OPENAI_API_KEY` | OpenAI compatible API Key (supports DeepSeek, Tongyi Qianwen, etc.) | Optional |
| `OPENAI_BASE_URL` | OpenAI compatible API URL (e.g., `https://api.deepseek.com/v1`) | Optional |
| `OPENAI_MODEL` | Model name (e.g., `gemini-3.1-pro-preview`, `gemini-3-flash-preview`, `gpt-5.2`) | Optional |
| `OPENAI_VISION_MODEL` | Dedicated model for image recognition (some third-party models don't support images; if not set, uses `OPENAI_MODEL`) | Optional |

> Note: AI priority is Gemini > Anthropic > OpenAI (including AIHubMix), configure at least one. `AIHUBMIX_KEY` does not require configuring `OPENAI_BASE_URL`, the system adapts automatically. Image recognition requires a Vision-capable model. DeepSeek thinking mode (deepseek-reasoner, deepseek-r1, qwq, deepseek-chat) is automatically detected by model name, no extra configuration needed.

<details>
<summary><b>Notification Channel Configuration</b> (click to expand, configure at least one)</summary>


| Secret Name | Description | Required |
|------------|------|:----:|
| `WECHAT_WEBHOOK_URL` | WeChat Work Webhook URL | Optional |
| `FEISHU_WEBHOOK_URL` | Feishu Webhook URL | Optional |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token (get from @BotFather) | Optional |
| `TELEGRAM_CHAT_ID` | Telegram Chat ID | Optional |
| `TELEGRAM_MESSAGE_THREAD_ID` | Telegram Topic ID (for sending to sub-topics) | Optional |
| `EMAIL_SENDER` | Sender email (e.g., `xxx@qq.com`) | Optional |
| `EMAIL_PASSWORD` | Email authorization code (not login password) | Optional |
| `EMAIL_RECEIVERS` | Recipient email(s) (multiple separated by commas, leave empty to send to self) | Optional |
| `EMAIL_SENDER_NAME` | Email sender display name (default: daily_stock_analysis Stock Analysis Assistant) | Optional |
| `STOCK_GROUP_N` / `EMAIL_GROUP_N` | Stock groups sent to different emails (e.g., `STOCK_GROUP_1=600519,300750` `EMAIL_GROUP_1=user1@example.com`) | Optional |
| `PUSHPLUS_TOKEN` | PushPlus Token ([get here](https://www.pushplus.plus), domestic push service) | Optional |
| `PUSHPLUS_TOPIC` | PushPlus group code (one-to-many push, messages pushed to all group subscribers when configured) | Optional |
| `SERVERCHAN3_SENDKEY` | ServerChan3 Sendkey ([get here](https://sc3.ft07.com/), mobile APP push service) | Optional |
| `CUSTOM_WEBHOOK_URLS` | Custom Webhook (supports DingTalk, etc., multiple separated by commas) | Optional |
| `CUSTOM_WEBHOOK_BEARER_TOKEN` | Custom Webhook Bearer Token (for Webhooks requiring authentication) | Optional |
| `WEBHOOK_VERIFY_SSL` | Webhook HTTPS certificate verification (default true). Set to false to support self-signed certificates. Warning: disabling this poses serious security risks, only for trusted intranets | Optional |
| `SINGLE_STOCK_NOTIFY` | Single stock push mode: set to `true` to push immediately after each stock analysis completes | Optional |
| `REPORT_TYPE` | Report type: `simple` (concise) or `full` (complete), `full` recommended for Docker environments | Optional |
| `REPORT_SUMMARY_ONLY` | Analysis summary only: set to `true` to push only the summary without individual stock details | Optional |
| `ANALYSIS_DELAY` | Delay (in seconds) between individual stock analysis and market analysis, to avoid API rate limiting, e.g., `10` | Optional |
| `MERGE_EMAIL_NOTIFICATION` | Merge individual stock and market review notifications (default false), reduces email count | Optional |

> Configure at least one channel; if multiple are configured, notifications are sent simultaneously. For more configuration options, see the [Full Guide](docs/full-guide.md)

</details>

**Other Configuration**

| Secret Name | Description | Required |
|------------|------|:----:|
| `STOCK_LIST` | Watchlist stock codes, e.g., `600519,hk00700,AAPL,TSLA` | ✅ |
| `TAVILY_API_KEYS` | [Tavily](https://tavily.com/) Search API (news search) | Recommended |
| `SERPAPI_API_KEYS` | [SerpAPI](https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis) full-channel search | Optional |
| `BOCHA_API_KEYS` | [Bocha Search](https://open.bocha.cn/) Web Search API (optimized for Chinese search, supports AI summaries, multiple keys separated by commas) | Optional |
| `BRAVE_API_KEYS` | [Brave Search](https://brave.com/search/api/) API (privacy-first, optimized for US stocks, multiple keys separated by commas) | Optional |
| `TUSHARE_TOKEN` | [Tushare Pro](https://tushare.pro/weborder/#/login?reg=834638 ) Token | Optional |
| `WECHAT_MSG_TYPE` | WeChat Work message type, default markdown, supports text type configuration for sending plain markdown text | Optional |
| `NEWS_MAX_AGE_DAYS` | Maximum news age (days), default 3, avoids using outdated information | Optional |
| `BIAS_THRESHOLD` | Deviation rate threshold (%), default 5.0, warns against chasing highs when exceeded; automatically relaxes for strong trending stocks | Optional |
| `AGENT_MODE` | Enable Agent strategy stock Q&A mode (`true`/`false`, default false) | Optional |
| `AGENT_SKILLS` | Activated strategies (comma-separated), `all` enables all 11; defaults to 4 when not configured, see `.env.example` for details | Optional |
| `AGENT_MAX_STEPS` | Agent maximum reasoning steps (default 10) | Optional |
| `AGENT_STRATEGY_DIR` | Custom strategy directory (default built-in `strategies/`) | Optional |
| `TRADING_DAY_CHECK_ENABLED` | Trading day check (default `true`): skips execution on non-trading days; set to `false` or use `--force-run` to force execution | Optional |

#### 3. Enable Actions

`Actions` tab → `I understand my workflows, go ahead and enable them`

#### 4. Manual Test

`Actions` → `Daily Stock Analysis` → `Run workflow` → `Run workflow`

#### Done

By default, it runs automatically every **weekday at 18:00 (Beijing time)**, and can also be triggered manually. By default, it does not run on non-trading days (including A/H/US holidays); use `TRADING_DAY_CHECK_ENABLED=false` or `--force-run` to force execution.

### Method 2: Local Run / Docker Deployment

```bash
# Clone the project
git clone https://github.com/ZhuLinsen/daily_stock_analysis.git && cd daily_stock_analysis

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env && vim .env

# Run analysis
python main.py
```

> For Docker deployment and scheduled task configuration, see the [Full Guide](docs/full-guide.md)
> For desktop client packaging, see the [Desktop Packaging Guide](docs/desktop-package.md)

## 📱 Notification Preview

### Decision Dashboard
```
🎯 2026-02-08 Decision Dashboard
Analyzed 3 stocks | 🟢Buy:0 🟡Watch:2 🔴Sell:1

📊 Analysis Summary
⚪ Zhongwu High-Tech(000657): Watch | Score 65 | Bullish
⚪ Yongding Co.(600105): Watch | Score 48 | Sideways
🟡 Xinlai Materials(300260): Sell | Score 35 | Bearish

⚪ Zhongwu High-Tech (000657)
📰 Key Information Highlights
💭 Sentiment: Market focuses on its AI attributes and high earnings growth, sentiment is positive, but short-term profit-taking and main fund outflow pressure need to be digested.
📊 Earnings Outlook: Based on sentiment data, the company's first three quarters of 2025 saw significant year-over-year earnings growth, strong fundamentals supporting the stock price.

🚨 Risk Alerts:

Risk 1: On Feb 5, main funds had a net sell-off of 363 million yuan, beware of short-term selling pressure.
Risk 2: Chip concentration is as high as 35.15%, indicating dispersed chips, which may create significant resistance to price rises.
Risk 3: Sentiment mentions the company's historical compliance violations and restructuring-related risk warnings, requiring continued attention.
✨ Positive Catalysts:

Catalyst 1: The company is positioned by the market as a core HDI supplier for AI servers, benefiting from AI industry development.
Catalyst 2: First three quarters of 2025 adjusted net profit surged 407.52% year-over-year, strong earnings performance.
📢 Latest Updates: [Latest News] Sentiment shows the company is a leader in AI PCB micro-drill field, deeply tied to top global PCB/substrate manufacturers. On Feb 5, main funds had a net sell-off of 363 million yuan, monitor subsequent fund flows.

---
Generated at: 18:00
```

### Market Review
```
🎯 2026-01-10 Market Review

📊 Major Indices
- Shanghai Composite: 3250.12 (🟢+0.85%)
- Shenzhen Component: 10521.36 (🟢+1.02%)
- ChiNext Index: 2156.78 (🟢+1.35%)

📈 Market Overview
Up: 3920 | Down: 1349 | Limit Up: 155 | Limit Down: 3

🔥 Sector Performance
Leading: Internet Services, Cultural Media, Minor Metals
Lagging: Insurance, Aviation & Airports, Photovoltaic Equipment
```
## ⚙️ Configuration

> 📖 For complete environment variables and scheduled task configuration, see the [Full Configuration Guide](docs/full-guide.md)


## 🖥️ Web Interface

![img.png](sources/fastapi_server.png)

Includes complete configuration management, task monitoring, and manual analysis features.

**Optional Password Protection**: Set `ADMIN_AUTH_ENABLED=true` in `.env` to enable Web login. Set the initial password on first visit via the web page to protect sensitive configurations such as API keys in Settings. See the [Full Guide](docs/full-guide.md) for details.

### Add Stocks from Image

In **Settings → Basic Settings**, find the "Add from Image" section, drag and drop or select watchlist screenshots (such as APP portfolio pages, market list screenshots), and the system will automatically recognize stock codes via Vision AI and merge them into the watchlist.

**Configuration and Limitations**:
- Requires at least one of `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY` configured (Vision-capable model)
- Supports JPG, PNG, WebP, GIF, max 5MB per image; request timeout 60 seconds

**API Call**: `POST /api/v1/stocks/extract-from-image`, form field `file`, returns `{ "codes": ["600519", "300750", ...] }`. See the [Full Guide](docs/full-guide.md) for details.

### 🤖 Agent Strategy Stock Q&A

Set `AGENT_MODE=true` in `.env` and start the service, then visit the `/chat` page to begin multi-turn strategy Q&A.

- **Select Strategy**: 11 built-in strategies including MA golden cross, Chan theory, Elliott wave theory, bullish trend, etc.
- **Natural Language Questions**: e.g., "Analyze 600519 using Chan theory", the Agent automatically calls real-time quotes, K-line, technical indicators, news, and other tools
- **Streaming Progress Feedback**: Real-time display of AI reasoning path (quote fetching → technical analysis → news search → conclusion generation)
- **Multi-turn Dialog**: Supports contextual follow-up questions, session history persisted
- **Bot Support**: `/ask <code> [strategy]` command triggers strategy analysis
- **Custom Strategies**: Add a new YAML file in the `strategies/` directory to add strategies, no coding required

> **Note**: Agent mode depends on external LLMs (Gemini/OpenAI, etc.), each conversation incurs API call costs. This does not affect normal operation in non-Agent mode (`AGENT_MODE=false` or not set).

### How to Start

1. **Build Frontend** (required for first run)
   ```bash
   cd ./apps/dsa-web
   npm install && npm run build
   cd ../..
   ```

2. **Start Service**
   ```bash
   python main.py --webui       # Start Web interface + execute scheduled analysis
   python main.py --webui-only  # Start Web interface only
   ```

Visit `http://127.0.0.1:8000` to use.

> You can also use `python main.py --serve` (equivalent command)

## 🗺️ Roadmap

View supported features and future plans: [Changelog](docs/CHANGELOG.md)

> Have suggestions? Feel free to [submit an Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues)


---

## ☕ Support the Project

If this project has been helpful to you, your support for ongoing maintenance and development is welcome. Thank you for your support!
Feel free to include your contact info with donations. Wishing you success in the stock market!

| Alipay | WeChat Pay | Ko-fi |
| :---: | :---: | :---: |
| <img src="./sources/alipay.jpg" width="200" alt="Alipay"> | <img src="./sources/wechatpay.jpg" width="200" alt="WeChat Pay"> | <a href="https://ko-fi.com/mumu157" target="_blank"><img src="./sources/ko-fi.png" width="200" alt="Ko-fi"></a> |

---

## 🤝 Contributing

Issues and Pull Requests are welcome!

See the [Contributing Guide](docs/CONTRIBUTING.md) for details

### Local CI Gate (recommended to run first)

```bash
pip install -r requirements.txt
pip install flake8 pytest
./scripts/ci_gate.sh
```

If modifying the frontend (`apps/dsa-web`):

```bash
cd apps/dsa-web
npm ci
npm run lint
npm run build
```

## 📄 License
[MIT License](LICENSE) © 2026 ZhuLinsen

If you use this project or develop derivative works based on it,
you are welcome to credit the source and include a link to this repository in your README or documentation.
This helps with ongoing maintenance and community growth.

## 📬 Contact and Collaboration
- GitHub Issues: [Submit an Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues)

## ⭐ Star History
**If you find this useful, please give it a Star!**

<a href="https://star-history.com/#ZhuLinsen/daily_stock_analysis&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date" />
 </picture>
</a>

## ⚠️ Disclaimer

This project is for learning and research purposes only and does not constitute any investment advice. The stock market involves risk; invest with caution. The author is not responsible for any losses arising from the use of this project.

---
