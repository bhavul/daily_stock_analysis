# Zeabur Deployment Guide

This guide explains in detail how to deploy the AI Stock Analysis System on Zeabur, including WebUI and Discord bot functionality.

## Table of Contents

- [1. Pre-deployment Preparation](#1-pre-deployment-preparation)
- [2. Deploy on Zeabur](#2-deploy-on-zeabur)
- [3. Configure Startup Command](#3-configure-startup-command)
- [4. Discord Bot Deployment](#4-discord-bot-deployment)
- [5. Environment Variable Configuration](#5-environment-variable-configuration)
- [6. Mount Configuration](#6-mount-configuration)
- [7. Health Check](#7-health-check)
- [8. FAQ](#8-faq)

## 1. Pre-deployment Preparation

### 1.1 Prerequisites

- Zeabur account
- GitHub account (for connecting repository)
- Discord developer account (if deploying bot)
- Relevant API keys (e.g., Gemini API Key, search service API Key, etc.)

### 1.2 Repository Preparation

Ensure your repository contains the following files:

- `.github/workflows/docker-publish.yml` (auto-created)
- `docker/Dockerfile` (already exists)
- Complete project code

## 2. Deploy on Zeabur

### 2.1 Connect GitHub Repository

1. Log in to Zeabur console
2. Click "New Project"
3. Select "Import from GitHub"
4. Select your repository and branch (recommended: `main`)
5. Click "Import"

### 2.2 Configure Build Rules

Zeabur will auto-detect the `.github/workflows/docker-publish.yml` file and use GitHub Actions to build the image.

If not auto-detected, configure manually:

1. On the project page, click "Build Rules"
2. Select "Dockerfile"
3. Enter Dockerfile path: `docker/Dockerfile`
4. Click "Save"

### 2.3 Start Service

1. Wait for image build to complete
2. Click "Start Service"
3. After service starts, get the access URL from the "Access" tab

### 2.4 Frontend Build & Static Resources

FastAPI automatically serves frontend resources from the `static/` directory. The frontend build output location is determined by `apps/dsa-web/vite.config.ts`, defaulting to the project root `static/`.

The Dockerfile uses multi-stage builds; the frontend is automatically packaged during image build.
To override default static resources, manually build on the host and mount to `/app/static` in the container.

## 3. Configure Startup Command

### 3.1 Supported Startup Modes

The system supports multiple startup modes; configure different startup commands as needed:

| Mode | Startup Command | Description |
|------|----------|------|
| Scheduled task mode (default) | `python main.py --schedule` | Execute stock analysis on schedule |
| FastAPI mode | `python main.py --serve` | Start FastAPI and execute analysis |
| FastAPI only mode | `python main.py --serve-only` | Start FastAPI only, no analysis |
| Market review only | `python main.py --market-review` | Execute market review analysis only |

### 3.2 Configure Startup Command

1. In Zeabur console, go to the service page
2. Click "Settings"
3. Find the "Startup Command" config item
4. Enter the desired startup command, e.g.:
    - Start FastAPI: `python main.py --serve`
    - FastAPI only: `python main.py --serve-only --host 0.0.0.0 --port 8000`
    - Start scheduled task: `python main.py --schedule`
5. Click "Save"
6. Restart service

## 4. Discord Bot Deployment

### 4.1 Preparation

1. Create Discord application and bot
   - Visit [Discord Developer Portal](https://discord.com/developers/applications)
   - Click "New Application" to create a new application
   - In the "Bot" tab, click "Add Bot" to create a bot
   - Copy the bot Token

2. Configure bot permissions
   - In the "Bot" tab, scroll down to "Privileged Gateway Intents"
   - Enable "Server Members Intent" and "Message Content Intent"
   - In "OAuth2" -> "URL Generator", select the "bot" scope
   - Select required permissions (e.g., "Send Messages", "Read Messages/View Channels", etc.)
   - Copy the generated invite link and add the bot to your server

### 4.2 Configure Environment Variables

In Zeabur console's "Environment Variables" config, add the following variables:

| Variable | Description | Example Value |
|--------|------|--------|
| `DISCORD_BOT_TOKEN` | Discord bot Token | `MTAxMjM0NTY3ODkwMTEyMzQ1Ng.GhIjKl.MnOpQrStUvWxYz1234567890` |
| `DISCORD_MAIN_CHANNEL_ID` | Main channel ID | `123456789012345678` |
| `DISCORD_WEBHOOK_URL` | Discord Webhook URL (optional) | `https://discord.com/api/webhooks/...` |

### 4.3 Start Bot

Bot functionality is enabled by default through configuration, no special startup command needed. Ensure your config file contains bot-related configuration, or set via environment variables.

## 5. Environment Variable Configuration

### 5.1 Basic Environment Variables

| Variable | Description | Default |
|--------|------|--------|
| `PYTHONUNBUFFERED` | Enable Python unbuffered output | `1` |
| `LOG_DIR` | Log directory | `/app/logs` |
| `DATABASE_PATH` | Database path | `/app/data/stock_analysis.db` |

### 5.2 API Service Configuration

| Variable | Description | Default |
|--------|------|--------|
| `API_HOST` | API service listen address | `0.0.0.0` |
| `API_PORT` | API service port | `8000` |

> Legacy `WEBUI_HOST`/`WEBUI_PORT`/`WEBUI_ENABLED` environment variables are still compatible and auto-forwarded to the API service.

### 5.3 Analysis Configuration

| Variable | Description |
|--------|------|
| `GEMINI_API_KEY` | Gemini API Key |
| `BOCHA_API_KEYS` | Bocha API Keys (comma-separated) |
| `TAVILY_API_KEYS` | Tavily API Keys (comma-separated) |
| `SERPAPI_KEYS` | SerpAPI Keys (comma-separated) |

### 5.4 Configuration Method

In Zeabur console:

1. Go to the service page
2. Click "Environment Variables"
3. Click "Add Environment Variable"
4. Enter variable name and value
5. Click "Save"
6. Restart service

## 6. Mount Configuration

### 6.1 Supported Mount Directories

| Directory | Description |
|------|------|
| `/app/data` | Database and data files |
| `/app/logs` | Log files |
| `/app/reports` | Analysis reports |

### 6.2 Configure Mounts

1. In Zeabur console, go to the service page
2. Click "Storage"
3. Click "Add Storage Volume"
4. Select "Persistent Storage"
5. Configure mount path:
   - Storage volume path: `/app/data`
   - Container path: `/app/data`
6. Click "Save"
7. Repeat the above steps for other directories that need mounting

### 6.3 Notes

- After mounting, data is persistently saved and won't be lost when the container restarts
- It's recommended to mount at least the `/app/data` directory to save the database

## 7. Health Check

The system has built-in health check mechanisms, checking by default:

- WebUI mode: Check `http://localhost:8000/health` endpoint
- FastAPI mode: Check `http://localhost:8000/api/health` endpoint
- Non-service mode: Always returns healthy status

Health check configuration:

```dockerfile
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || curl -f http://localhost:8000/health \
    || python -c "import sys; sys.exit(0)"
```

## 8. FAQ

### 8.1 API Service Inaccessible

- Check if the startup command includes `--serve` or `--serve-only` parameter
- Check if a domain is configured in the "Access" tab
- Check firewall settings

### 8.2 Bot Not Responding

- Check if the Discord bot Token is correct
- Check if the bot has been added to the server
- Check if bot permissions are sufficient
- Check log files for error messages

### 8.3 Analysis Tasks Not Executing

- Check if scheduled task configuration is correct
- Check if API keys are valid
- Check log files for error messages

### 8.4 Data Loss

- Ensure the `/app/data` directory is mounted
- Check if storage volume configuration is correct

## 9. Advanced Configuration

### 9.1 Multi-Instance Deployment

You can deploy multiple instances on Zeabur for different functions:

1. One instance for API service (`python main.py --serve-only`)
2. One instance for scheduled tasks (`python main.py --schedule`)
3. One instance for the bot (`python main.py --discord-bot`)

Ensure they share the same `/app/data` storage volume to share the database.

### 9.2 Custom Domain

In Zeabur console's "Access" tab, you can:

1. Use the auto-generated domain
2. Bind a custom domain
3. Configure HTTPS

## 10. Update Deployment

### 10.1 Auto Update

When you push new code to the repository:

1. GitHub Actions will automatically build a new image
2. Zeabur will detect the new image
3. You can choose "Auto Deploy" or manually trigger deployment

### 10.2 Manual Update

1. In Zeabur console, go to the service page
2. Click "Deployment History"
3. Select "Redeploy"
4. Or click "Update Image"

## 11. Monitoring and Logs

### 11.1 View Logs

In Zeabur console, go to the service page, click the "Logs" tab to view real-time and historical logs.

### 11.2 Monitoring Metrics

Zeabur provides basic monitoring metrics:

- CPU usage
- Memory usage
- Network traffic
- Disk usage

View detailed metrics in the "Monitoring" tab.

## 12. Troubleshooting

### 12.1 View Detailed Logs

```bash
# Enter container
zeabur exec <service-name> bash

# View log files
cat /app/logs/stock_analysis_20260125.log
```

### 12.2 Check Configuration

```bash
# Enter container
zeabur exec <service-name> bash

# Check environment variables
printenv | grep -i discord
printenv | grep -i webui
```

### 12.3 Test Connectivity

```bash
# Test network connection
zeabur exec <service-name> curl -I https://api.discord.com

# Test API connection
zeabur exec <service-name> python -c "import requests; print(requests.get('https://api.discord.com').status_code)"
```

## 13. Best Practices

1. **Use persistent storage**: Always mount the `/app/data` directory to save the database
2. **Configure reasonable health checks**: Adjust health check parameters based on actual needs
3. **Use environment variables to manage sensitive information**: Don't hardcode API keys in code
4. **Regularly backup data**: Periodically download `/app/data` directory contents for backup
5. **Use appropriate startup mode**: Choose the right startup command based on requirements
6. **Monitor service status**: Regularly check service status and logs

## 14. Contact

If you have questions, feel free to contact the project maintainer or ask in GitHub Issues.
