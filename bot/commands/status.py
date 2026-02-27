# -*- coding: utf-8 -*-
"""
===================================
Status Command
===================================

Display system running status and configuration information.
"""

import platform
import sys
from datetime import datetime
from typing import List

from bot.commands.base import BotCommand
from bot.models import BotMessage, BotResponse


class StatusCommand(BotCommand):
    """
    Status Command

    Display system running status, including:
    - Service status
    - Configuration information
    - Available features
    """

    @property
    def name(self) -> str:
        return "status"

    @property
    def aliases(self) -> List[str]:
        return ["s", "状态", "info"]

    @property
    def description(self) -> str:
        return "Show system status"

    @property
    def usage(self) -> str:
        return "/status"

    def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
        """Execute the status command"""
        from src.config import get_config

        config = get_config()

        # Collect status information
        status_info = self._collect_status(config)

        # Format output
        text = self._format_status(status_info, message.platform)

        return BotResponse.markdown_response(text)

    def _collect_status(self, config) -> dict:
        """Collect system status information"""
        status = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "platform": platform.system(),
            "stock_count": len(config.stock_list),
            "stock_list": config.stock_list[:5],  # Only show the first 5
        }

        # AI configuration status
        status["ai_gemini"] = bool(config.gemini_api_key)
        status["ai_openai"] = bool(config.openai_api_key)

        # Search service status
        status["search_bocha"] = len(config.bocha_api_keys) > 0
        status["search_tavily"] = len(config.tavily_api_keys) > 0
        status["search_serpapi"] = len(config.serpapi_keys) > 0

        # Notification channel status
        status["notify_wechat"] = bool(config.wechat_webhook_url)
        status["notify_feishu"] = bool(config.feishu_webhook_url)
        status["notify_telegram"] = bool(config.telegram_bot_token and config.telegram_chat_id)
        status["notify_email"] = bool(config.email_sender and config.email_password)

        return status

    def _format_status(self, status: dict, platform: str) -> str:
        """Format status information"""
        # Status icon
        def icon(enabled: bool) -> str:
            return "✅" if enabled else "❌"

        lines = [
            "📊 **Stock Analysis Assistant - System Status**",
            "",
            f"🕐 Time: {status['timestamp']}",
            f"🐍 Python: {status['python_version']}",
            f"💻 Platform: {status['platform']}",
            "",
            "---",
            "",
            "**📈 Watchlist Configuration**",
            f"• Stock count: {status['stock_count']}",
        ]

        if status['stock_list']:
            stocks_preview = ", ".join(status['stock_list'])
            if status['stock_count'] > 5:
                stocks_preview += f" ... and {status['stock_count']} total"
            lines.append(f"• Stock list: {stocks_preview}")

        lines.extend([
            "",
            "**🤖 AI Analysis Services**",
            f"• Gemini API: {icon(status['ai_gemini'])}",
            f"• OpenAI API: {icon(status['ai_openai'])}",
            "",
            "**🔍 Search Services**",
            f"• Bocha: {icon(status['search_bocha'])}",
            f"• Tavily: {icon(status['search_tavily'])}",
            f"• SerpAPI: {icon(status['search_serpapi'])}",
            "",
            "**📢 Notification Channels**",
            f"• WeCom: {icon(status['notify_wechat'])}",
            f"• Feishu: {icon(status['notify_feishu'])}",
            f"• Telegram: {icon(status['notify_telegram'])}",
            f"• Email: {icon(status['notify_email'])}",
        ])

        # Overall AI service status
        ai_available = status['ai_gemini'] or status['ai_openai']
        if ai_available:
            lines.extend([
                "",
                "---",
                "✅ **System ready, analysis can begin!**",
            ])
        else:
            lines.extend([
                "",
                "---",
                "⚠️ **AI services not configured, analysis features unavailable**",
                "Please configure a Gemini or OpenAI API Key",
            ])

        return "\n".join(lines)
