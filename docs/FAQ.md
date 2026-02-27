# Frequently Asked Questions (FAQ)

This document compiles common problems and solutions encountered by users.

---

## Data Related

### Q1: US stock codes (e.g., AMD, AAPL) show incorrect prices during analysis?

**Symptom**: After entering a US stock code, the displayed price is clearly wrong (e.g., AMD showing 7.33 yuan), or being misidentified as an A-share stock.

**Cause**: Earlier versions' code matching logic prioritized domestic A-share rules, causing code conflicts.

**Solution**:
1. Fixed in v2.3.0, the system now supports automatic US stock code recognition
2. If issues persist, set in `.env`:
   ```bash
   YFINANCE_PRIORITY=0
   ```
   This will prioritize Yahoo Finance as the data source for US stock data

> Related Issue: [#153](https://github.com/ZhuLinsen/daily_stock_analysis/issues/153)

---

### Q2: "Volume Ratio" field in the report shows empty or N/A?

**Symptom**: Volume ratio data is missing in the analysis report, affecting AI's judgment of volume changes.

**Cause**: Some default real-time quote sources (e.g., Sina interface) do not provide the volume ratio field.

**Solution**:
1. Fixed in v2.3.0, the Tencent interface now supports volume ratio parsing
2. Recommended real-time quote source priority configuration:
   ```bash
   REALTIME_SOURCE_PRIORITY=tencent,akshare_sina,efinance,akshare_em
   ```
3. The system has built-in 5-day average volume calculation as a fallback

> Related Issue: [#155](https://github.com/ZhuLinsen/daily_stock_analysis/issues/155)

---

### Q3: Tushare data fetch failed, saying Token is incorrect?

**Symptom**: Logs show `Tushare data fetch failed: Your token is incorrect, please verify`

**Solution**:
1. **No Tushare account**: No need to configure `TUSHARE_TOKEN`, the system will automatically use free data sources (AkShare, Efinance)
2. **Have Tushare account**: Verify if the Token is correct, check in [Tushare Pro](https://tushare.pro/weborder/#/login?reg=834638) personal center
3. All core features of this project work normally without Tushare

---

### Q4: Data fetch being rate-limited or returning empty?

**Symptom**: Logs show `Circuit breaker triggered` or data returns `None`

**Cause**: Free data sources (Eastmoney, Sina, etc.) have anti-scraping mechanisms; too many requests in a short time will be rate-limited.

**Solution**:
1. The system has built-in multi-source auto-switching and circuit breaker protection
2. Reduce the number of watchlist stocks, or increase request intervals
3. Avoid triggering analysis manually too frequently

---

## Configuration Related

### Q5: GitHub Actions run failed, saying environment variable not found?

**Symptom**: Actions logs show `GEMINI_API_KEY` or `STOCK_LIST` is undefined

**Cause**: GitHub distinguishes between `Secrets` (encrypted) and `Variables` (plain variables), incorrect placement leads to read failures.

**Solution**:
1. Go to repository `Settings` -> `Secrets and variables` -> `Actions`
2. **Secrets** (click `New repository secret`): Store sensitive information
   - `GEMINI_API_KEY`
   - `OPENAI_API_KEY`
   - `TELEGRAM_BOT_TOKEN`
   - Various Webhook URLs
3. **Variables** (click `Variables` tab): Store non-sensitive configuration
   - `STOCK_LIST`
   - `GEMINI_MODEL`
   - `REPORT_TYPE`

---

### Q6: Configuration changes not taking effect after modifying .env file?

**Solution**:
1. Ensure `.env` file is in the project root directory
2. **Docker deployment**: Restart the container after modification
   ```bash
   docker-compose down && docker-compose up -d
   ```
3. **GitHub Actions**: `.env` file doesn't take effect, must configure in Secrets/Variables
4. Check if there are multiple `.env` files (e.g., `.env.local`) causing overrides

---

### Q7: How to configure proxy to access Gemini/OpenAI API?

**Solution**:

Configure in `.env`:
```bash
USE_PROXY=true
PROXY_HOST=127.0.0.1
PROXY_PORT=10809
```

> Note: Proxy configuration only applies to local runs, GitHub Actions environment does not need proxy configuration.

---

## Push Notification Related

### Q8: Bot push failed, saying message too long?

**Symptom**: Analysis succeeded but no push received, logs show 400 error or `Message too long`

**Cause**: Different platforms have different message length limits:
- WeChat Work: 4KB
- Feishu: 20KB
- DingTalk: 20KB

**Solution**:
1. **Auto-chunking**: Latest version already implements automatic long message splitting
2. **Single stock push mode**: Set `SINGLE_STOCK_NOTIFY=true`, pushes immediately after each stock analysis
3. **Brief report**: Set `REPORT_TYPE=simple` to use compact format

---

### Q9: Telegram push not receiving messages?

**Solution**:
1. Confirm both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are configured
2. How to get Chat ID:
   - Send any message to the Bot
   - Visit `https://api.telegram.org/bot<TOKEN>/getUpdates`
   - Find `chat.id` in the returned JSON
3. Ensure the Bot has been added to the target group (if using group chat)
4. When running locally, you need to be able to access the Telegram API (may need proxy)

---

### Q10: WeChat Work Markdown format not displaying correctly?

**Solution**:
1. WeChat Work has limited Markdown support, try setting:
   ```bash
   WECHAT_MSG_TYPE=text
   ```
2. This will send messages in plain text format

---

## AI Model Related

### Q11: Gemini API returns 429 error (too many requests)?

**Symptom**: Logs show `Resource has been exhausted` or `429 Too Many Requests`

**Solution**:
1. Gemini free tier has rate limits (approximately 15 RPM)
2. Reduce the number of stocks being analyzed simultaneously
3. Increase request delay:
   ```bash
   GEMINI_REQUEST_DELAY=5
   ANALYSIS_DELAY=10
   ```
4. Or switch to OpenAI-compatible API as an alternative

---

### Q12: How to use Chinese domestic models like DeepSeek?

**Configuration method**:

```bash
# No need to configure GEMINI_API_KEY
OPENAI_API_KEY=sk-xxxxxxxx
OPENAI_BASE_URL=https://api.deepseek.com/v1
OPENAI_MODEL=deepseek-chat
# Thinking mode: deepseek-reasoner, deepseek-r1, qwq etc. auto-detected; deepseek-chat enabled by model name
```

Supported model services:
- DeepSeek: `https://api.deepseek.com/v1`
- Qwen (Tongyi Qianwen): `https://dashscope.aliyuncs.com/compatible-mode/v1`
- Moonshot: `https://api.moonshot.cn/v1`

---

## Docker Related

### Q13: Docker container exits immediately after starting?

**Solution**:
1. View container logs:
   ```bash
   docker logs <container_id>
   ```
2. Common causes:
   - Environment variables not configured correctly
   - `.env` file format errors (e.g., extra spaces)
   - Dependency version conflicts

---

### Q14: API service inaccessible in Docker?

**Solution**:
1. Ensure the startup command includes `--host 0.0.0.0` (not 127.0.0.1)
2. Check if port mapping is correct:
   ```yaml
   ports:
     - "8000:8000"
   ```

---

### Q14.1: Network/DNS resolution failure in Docker (e.g., api.tushare.pro, searchapi.eastmoney.com unresolvable)?

**Symptom**: Logs show `Temporary failure in name resolution` or `NameResolutionError`, both stock data API and LLM API are inaccessible.

**Cause**: Under custom bridge network, the container uses Docker's built-in DNS, which may fail to resolve in bypass router or specific network environments.

**Solution** (try in order of priority):

1. **Explicitly configure DNS**: Add the following under `x-common` in `docker/docker-compose.yml`:
   ```yaml
   dns:
     - 223.5.5.5
     - 119.29.29.29
     - 8.8.8.8
   ```
   Then run `docker-compose down` and `docker-compose up -d --force-recreate` to recreate containers.

2. **Switch to host network mode**: If the above still doesn't work, add `network_mode: host` under the `server` service and remove the `ports` mapping. When using host mode, `ports` is ineffective; **the port is specified by `--port` in `command`**. If the host's default port is occupied, modify to another port (e.g., set `API_PORT=8080` in `.env`), and access `http://localhost:8080`.

> Related Issue: [#372](https://github.com/ZhuLinsen/daily_stock_analysis/issues/372)

---

## Other Issues

### Q15: How to run only market review without analyzing individual stocks?

**Method**:
```bash
# Local run
python main.py --market-only

# GitHub Actions
# Select mode: market-only when manually triggering
```

---

### Q16: Buy/Hold/Sell count statistics are incorrect in analysis results?

**Cause**: Earlier versions used regex matching for statistics, which may not match actual recommendations.

**Solution**: Fixed in the latest version, the AI model now directly outputs a `decision_type` field for accurate statistics.

---

## Still Have Questions?

If the above content didn't solve your problem, feel free to:
1. Check the [Complete Configuration Guide](full-guide.md)
2. Search or submit a [GitHub Issue](https://github.com/ZhuLinsen/daily_stock_analysis/issues)
3. Check the [Changelog](CHANGELOG.md) for the latest fixes

---

*Last updated: 2026-02-23*
