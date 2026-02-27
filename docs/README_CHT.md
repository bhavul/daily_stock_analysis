<div align="center">

# AI Stock Analysis System

[![GitHub stars](https://img.shields.io/github/stars/ZhuLinsen/daily_stock_analysis?style=social)](https://github.com/ZhuLinsen/daily_stock_analysis/stargazers)
[![CI](https://github.com/ZhuLinsen/daily_stock_analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/ZhuLinsen/daily_stock_analysis/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-Ready-2088FF?logo=github-actions&logoColor=white)](https://github.com/features/actions)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/)

**AI Large Language Model-based A-share/HK Stock/US Stock Intelligent Analysis System**

Auto-analyze watchlist stocks -> Generate decision dashboard -> Multi-channel push (Telegram/Discord/Email/WeChat Work/Feishu)

**Zero-cost deployment** - GitHub Actions runs for free - No server needed

[**Features**](#-features) - [**Quick Start**](#-quick-start) - [**Push Examples**](#-push-examples) - [**Full Guide**](full-guide.md) - [**FAQ**](FAQ.md) - [**Changelog**](CHANGELOG.md)

English (Translated from Traditional Chinese) | [English](../README_EN.md) | [Simplified Chinese](../README.md)

</div>

## Sponsors

<div align="center">
  <a href="https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis" target="_blank">
    <img src="../sources/serpapi_banner_zh.png" alt="Easily scrape real-time financial news data from search engines - SerpApi" height="160">
  </a>
</div>
<br>

## Features

| Module | Feature | Description |
|------|------|------|
| AI | Decision Dashboard | One-sentence core conclusion + Precise buy/sell levels + Operation checklist |
| Analysis | Multi-dimensional Analysis | Technical analysis + Chip distribution + Sentiment intelligence + Real-time quotes |
| Market | Global Markets | Supports A-shares, HK stocks, US stocks |
| Review | Market Review | Daily market overview, sector performance, northbound capital flow |
| Backtest | AI Backtest Verification | Auto-evaluate historical analysis accuracy, direction win rate, take-profit/stop-loss hit rate |
| **Agent Chat** | **Strategy Conversation** | **Multi-turn strategy Q&A, supports 11 built-in strategies (Web/Bot/API)** |
| Push | Multi-channel Notifications | Telegram, Discord, Email, WeChat Work, Feishu, etc. |
| Automation | Scheduled Execution | GitHub Actions scheduled execution, no server needed |

### Tech Stack & Data Sources

| Type | Supported |
|------|------|
| AI Models | Gemini (free), OpenAI compatible, DeepSeek, Qwen (Tongyi Qianwen), Claude, Ollama |
| Market Data | AkShare, Tushare, Pytdx, Baostock, YFinance |
| News Search | Tavily, SerpAPI, Bocha, Brave |

### Built-in Trading Discipline

| Rule | Description |
|------|------|
| No Chasing Highs | Auto-warns risk when deviation rate > 5% |
| Trend Trading | MA5 > MA10 > MA20 bullish alignment |
| Precise Levels | Buy price, stop-loss price, target price |
| Checklist | Each condition marked as "Met / Caution / Not Met" |

## Quick Start

### Option 1: GitHub Actions (Recommended)

**No server needed, runs automatically every day!**

#### 1. Fork This Repository

Click the `Fork` button in the upper right corner (and give it a Star while you're at it)

#### 2. Configure Secrets

Go to your forked repository -> `Settings` -> `Secrets and variables` -> `Actions` -> `New repository secret`

**AI Model Configuration (choose one)**

| Secret Name | Description | Required |
|------------|------|:----:|
| `GEMINI_API_KEY` | Get free Key from [Google AI Studio](https://aistudio.google.com/) | Yes* |
| `OPENAI_API_KEY` | OpenAI compatible API Key (supports DeepSeek, Qwen, etc.) | Optional |
| `OPENAI_BASE_URL` | OpenAI compatible API URL (e.g., `https://api.deepseek.com/v1`) | Optional |
| `OPENAI_MODEL` | Model name (e.g., `deepseek-chat`) | Optional |

> *Note: Configure at least one of `GEMINI_API_KEY` and `OPENAI_API_KEY`

<details>
<summary><b>Notification Channel Configuration</b> (click to expand, configure at least one)</summary>

| Secret Name | Description | Required |
|------------|------|:----:|
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token (obtain from @BotFather) | Optional |
| `TELEGRAM_CHAT_ID` | Telegram Chat ID | Optional |
| `TELEGRAM_MESSAGE_THREAD_ID` | Telegram Topic ID (for sending to sub-topics) | Optional |
| `DISCORD_WEBHOOK_URL` | Discord Webhook URL | Optional |
| `DISCORD_BOT_TOKEN` | Discord Bot Token (choose either this or Webhook) | Optional |
| `DISCORD_CHANNEL_ID` | Discord Channel ID (required when using Bot) | Optional |
| `EMAIL_SENDER` | Sender email (e.g., `xxx@qq.com`) | Optional |
| `EMAIL_PASSWORD` | Email authorization code (not login password) | Optional |
| `EMAIL_RECEIVERS` | Recipient email (comma-separated for multiple, leave empty to send to self) | Optional |
| `WECHAT_WEBHOOK_URL` | WeChat Work Webhook URL | Optional |
| `FEISHU_WEBHOOK_URL` | Feishu Webhook URL | Optional |
| `PUSHPLUS_TOKEN` | PushPlus Token ([Get here](https://www.pushplus.plus), Chinese push service) | Optional |
| `SERVERCHAN3_SENDKEY` | ServerChan v3 Sendkey ([Get here](https://sc3.ft07.com/), mobile app push service) | Optional |
| `CUSTOM_WEBHOOK_URLS` | Custom Webhook (supports DingTalk, etc., comma-separated for multiple) | Optional |
| `CUSTOM_WEBHOOK_BEARER_TOKEN` | Custom Webhook Bearer Token (for Webhooks requiring authentication) | Optional |
| `SINGLE_STOCK_NOTIFY` | Single stock push mode: set to `true` to push immediately after each stock analysis | Optional |
| `REPORT_TYPE` | Report type: `simple` (brief) or `full` (complete), Docker environments recommended `full` | Optional |
| `ANALYSIS_DELAY` | Delay between individual stock and market analysis (seconds), avoids API rate limiting, e.g., `10` | Optional |

> Configure at least one channel; multiple channels push simultaneously. For more configuration, see [Full Guide](full-guide.md)

</details>

**Other Configuration**

| Secret Name | Description | Required |
|------------|------|:----:|
| `STOCK_LIST` | Watchlist stock codes, e.g., `600519,hk00700,AAPL,TSLA` | Yes |
| `TAVILY_API_KEYS` | [Tavily](https://tavily.com/) Search API (news search) | Recommended |
| `BOCHA_API_KEYS` | [Bocha Search](https://open.bocha.cn/) Web Search API (Chinese search optimization, supports AI summaries, comma-separated for multiple keys) | Optional |
| `BRAVE_API_KEYS` | [Brave Search](https://brave.com/search/api/) API (privacy-first, US stock optimization, comma-separated for multiple keys) | Optional |
| `SERPAPI_API_KEYS` | [SerpAPI](https://serpapi.com/baidu-search-api?utm_source=github_daily_stock_analysis) backup search | Optional |
| `TUSHARE_TOKEN` | [Tushare Pro](https://tushare.pro/weborder/#/login?reg=834638) Token | Optional |
| `AGENT_MODE` | Enable Agent strategy chat mode (`true`/`false`, default `false`) | Optional |
| `AGENT_MAX_STEPS` | Agent maximum reasoning steps (default `10`) | Optional |
| `AGENT_STRATEGY_DIR` | Custom strategy directory (default built-in `strategies/`) | Optional |

#### 3. Enable Actions

Go to `Actions` tab -> Click `I understand my workflows, go ahead and enable them`

#### 4. Manual Test

`Actions` -> `Daily Stock Analysis` -> `Run workflow` -> Select mode -> `Run workflow`

#### 5. Done!

By default, auto-executes every workday at **18:00 (Beijing Time)**

### Option 2: Local Run / Docker Deployment

> For detailed local run and Docker deployment steps, see [Full Configuration Guide](full-guide.md)

## Push Examples

### Decision Dashboard
```
2026-01-10 Decision Dashboard
3 stocks | Buy:1 Hold:2 Sell:0

Buy | Kweichow Moutai (600519)
Low-volume pullback to MA5 support, deviation rate 1.2% at optimal buy point
Sniper: Buy 1800 | Stop-loss 1750 | Target 1900
Bullish alignment | Deviation safe | Volume cooperating

Hold | CATL (300750)
Deviation rate 7.8% exceeds 5% warning line, strictly no chasing highs
Wait for pullback near MA5 before considering

---
Generated at: 18:00
```

### Market Review

```
2026-01-10 Market Review

Major Indices
- Shanghai Composite: 3250.12 (+0.85%)
- Shenzhen Component: 10521.36 (+1.02%)
- ChiNext: 2156.78 (+1.35%)

Market Overview
Up: 3920 | Down: 1349 | Limit Up: 155 | Limit Down: 3

Sector Performance
Leading: Internet Services, Culture & Media, Minor Metals
Lagging: Insurance, Aviation & Airports, Photovoltaic Equipment
```

## Configuration

> For complete environment variables and scheduled task configuration, see [Full Configuration Guide](full-guide.md)

## FastAPI Web Service (Optional)

When running locally, you can enable the FastAPI service to manage configuration and trigger analysis.

### Startup

| Command | Description |
|------|------|
| `python main.py --serve` | Start API service + execute one full analysis |
| `python main.py --serve-only` | Start API service only, trigger analysis manually |

- Access URL: `http://127.0.0.1:8000`
- API Documentation: `http://127.0.0.1:8000/docs`

### Features

- **Configuration Management** - View/modify watchlist
- **Quick Analysis** - Trigger analysis via API endpoint
- **Real-time Progress** - Analysis task status updates in real-time, supports multi-task parallelism
- **Agent Strategy Chat** - Enable `AGENT_MODE=true` for multi-turn Q&A at `/chat`
- **Backtest Verification** - Evaluate historical analysis accuracy, query direction win rate and simulated returns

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
| `/api/v1/agent/strategies` | GET | Get available strategy list (built-in/custom) |
| `/api/v1/agent/chat/stream` | POST (SSE) | Agent multi-turn strategy conversation (streaming) |
| `/api/health` | GET | Health check |

## Project Structure

```
daily_stock_analysis/
├── main.py              # Main program entry
├── server.py            # FastAPI service entry
├── src/                 # Core business code
│   ├── analyzer.py      # AI analyzer (Gemini)
│   ├── config.py        # Configuration management
│   ├── notification.py  # Message push
│   ├── storage.py       # Data storage
│   └── ...
├── api/                 # FastAPI API module
├── bot/                 # Bot module
├── data_provider/       # Data source adapters
├── docker/              # Docker configuration
│   ├── Dockerfile
│   └── docker-compose.yml
├── docs/                # Project documentation
│   ├── full-guide.md    # Full configuration guide
│   └── ...
└── .github/workflows/   # GitHub Actions
```

## Roadmap

> The following features will be gradually completed as the project develops. If you have good ideas or suggestions, feel free to [submit an Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues) for discussion!

### Notification Channel Expansion
- [x] WeChat Work bot
- [x] Feishu bot
- [x] Telegram Bot
- [x] Email notification (SMTP)
- [x] Custom Webhook (supports DingTalk, Discord, Slack, Bark, etc.)
- [x] iOS/Android push (Pushover)
- [x] DingTalk bot (command interaction supported >> [Configuration](bot/dingding-bot-config.md))
### AI Model Support
- [x] Google Gemini (primary, free quota)
- [x] OpenAI compatible API (supports GPT-4/DeepSeek/Qwen/Claude/Wenxin, etc.)
- [x] Local models (Ollama)

### Data Source Expansion
- [x] AkShare (free)
- [x] Tushare Pro
- [x] Baostock
- [x] YFinance

### Feature Enhancement
- [x] Decision Dashboard
- [x] Market Review
- [x] Scheduled Push
- [x] GitHub Actions
- [x] HK Stock Support
- [x] Web Management Interface (Basic Version)
- [x] US Stock Support
- [ ] Historical Analysis Backtest

## Support the Project

<div align="center">
  <a href="https://ko-fi.com/mumu157" target="_blank">
    <img src="https://storage.ko-fi.com/cdn/kofi3.png?v=3" alt="Buy Me a Coffee at ko-fi.com" style="height: 40px !important;">
  </a>
</div>

| Alipay | WeChat Pay | Ko-fi |
| :---: | :---: | :---: |
| <img src="../sources/alipay.jpg" width="200" alt="Alipay"> | <img src="../sources/wechatpay.jpg" width="200" alt="WeChat Pay"> | <a href="https://ko-fi.com/mumu157" target="_blank"><img src="../sources/ko-fi.png" width="200" alt="Ko-fi"></a> |

## Contributing

Issues and Pull Requests are welcome!

See [Contributing Guide](CONTRIBUTING.md) for details.

## License
[MIT License](../LICENSE) (c) 2026 ZhuLinsen

If you use or build upon this project in your own work,
we would appreciate a credit in your README or documentation with a link to this repository.
This helps with the project's ongoing maintenance and community growth.

## Contact & Collaboration
- GitHub Issues: [Submit an Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues)

## Star History
**If you find this useful, please give it a Star!**

<a href="https://star-history.com/#ZhuLinsen/daily_stock_analysis&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=ZhuLinsen/daily_stock_analysis&type=Date" />
 </picture>
</a>

## Disclaimer

This project is for educational and research purposes only and does not constitute any investment advice. The stock market carries risks; invest cautiously. The author is not responsible for any losses resulting from the use of this project.

---
