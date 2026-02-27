# -*- coding: utf-8 -*-
"""
===================================
Stock Analysis System - Notification Layer
===================================

Responsibilities:
1. Aggregate analysis results to generate daily reports
2. Support Markdown format output
3. Multi-channel push (auto-detection):
   - WeChat Work Webhook
   - Feishu Webhook
   - Telegram Bot
   - Email SMTP
   - Pushover (mobile/desktop push)
"""
import base64
import hashlib
import hmac
import logging
import json
import smtplib
import re
import time
from datetime import datetime
from typing import List, Dict, Any, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from email.header import Header
from email.utils import formataddr
from enum import Enum

import requests
try:
    import discord
    discord_available = True
except ImportError:
    discord_available = False

from src.config import get_config
from src.analyzer import AnalysisResult
from src.formatters import format_feishu_markdown, markdown_to_html_document, chunk_content_by_max_words
from bot.models import BotMessage

logger = logging.getLogger(__name__)


# WeChat Work image msgtype limit ~2MB (base64 payload)
WECHAT_IMAGE_MAX_BYTES = 2 * 1024 * 1024


class NotificationChannel(Enum):
    """Notification channel type"""
    WECHAT = "wechat"      # WeChat Work
    FEISHU = "feishu"      # Feishu (Lark)
    TELEGRAM = "telegram"  # Telegram
    EMAIL = "email"        # Email
    PUSHOVER = "pushover"  # Pushover (mobile/desktop push)
    PUSHPLUS = "pushplus"  # PushPlus (push service)
    SERVERCHAN3 = "serverchan3"  # ServerChan3 (mobile app push)
    CUSTOM = "custom"      # Custom Webhook
    DISCORD = "discord"    # Discord Bot
    ASTRBOT = "astrbot"
    UNKNOWN = "unknown"    # Unknown


# SMTP server configuration (auto-detection)
SMTP_CONFIGS = {
    # QQ Mail
    "qq.com": {"server": "smtp.qq.com", "port": 465, "ssl": True},
    "foxmail.com": {"server": "smtp.qq.com", "port": 465, "ssl": True},
    # NetEase Mail
    "163.com": {"server": "smtp.163.com", "port": 465, "ssl": True},
    "126.com": {"server": "smtp.126.com", "port": 465, "ssl": True},
    # Gmail
    "gmail.com": {"server": "smtp.gmail.com", "port": 587, "ssl": False},
    # Outlook
    "outlook.com": {"server": "smtp-mail.outlook.com", "port": 587, "ssl": False},
    "hotmail.com": {"server": "smtp-mail.outlook.com", "port": 587, "ssl": False},
    "live.com": {"server": "smtp-mail.outlook.com", "port": 587, "ssl": False},
    # Sina
    "sina.com": {"server": "smtp.sina.com", "port": 465, "ssl": True},
    # Sohu
    "sohu.com": {"server": "smtp.sohu.com", "port": 465, "ssl": True},
    # Alibaba Cloud
    "aliyun.com": {"server": "smtp.aliyun.com", "port": 465, "ssl": True},
    # 139 Mail
    "139.com": {"server": "smtp.139.com", "port": 465, "ssl": True},
}


class ChannelDetector:
    """
    Channel Detector - Simplified version

    Determines channel type based on configuration (no URL parsing needed)
    """

    @staticmethod
    def get_channel_name(channel: NotificationChannel) -> str:
        """Get channel display name"""
        names = {
            NotificationChannel.WECHAT: "WeChat Work",
            NotificationChannel.FEISHU: "Feishu",
            NotificationChannel.TELEGRAM: "Telegram",
            NotificationChannel.EMAIL: "Email",
            NotificationChannel.PUSHOVER: "Pushover",
            NotificationChannel.PUSHPLUS: "PushPlus",
            NotificationChannel.SERVERCHAN3: "ServerChan3",
            NotificationChannel.CUSTOM: "Custom Webhook",
            NotificationChannel.DISCORD: "Discord Bot",
            NotificationChannel.ASTRBOT: "AstrBot",
            NotificationChannel.UNKNOWN: "Unknown Channel",
        }
        return names.get(channel, "Unknown Channel")


class NotificationService:
    """
    Notification Service

    Responsibilities:
    1. Generate Markdown-formatted analysis daily reports
    2. Push messages to all configured channels (multi-channel)
    3. Support local report saving

    Supported channels:
    - WeChat Work Webhook
    - Feishu Webhook
    - Telegram Bot
    - Email SMTP
    - Pushover (mobile/desktop push)

    Note: All configured channels will receive push notifications
    """

    def __init__(self, source_message: Optional[BotMessage] = None):
        """
        Initialize notification service.

        Detect all configured channels; all channels will receive pushes.
        """
        config = get_config()
        self._source_message = source_message
        self._context_channels: List[str] = []
        
        # Webhook URLs for each channel
        self._wechat_url = config.wechat_webhook_url
        self._feishu_url = getattr(config, 'feishu_webhook_url', None)

        # WeChat message type configuration
        self._wechat_msg_type = getattr(config, 'wechat_msg_type', 'markdown')
        # Telegram configuration
        self._telegram_config = {
            'bot_token': getattr(config, 'telegram_bot_token', None),
            'chat_id': getattr(config, 'telegram_chat_id', None),
            'message_thread_id': getattr(config, 'telegram_message_thread_id', None),
        }
        
        # Email configuration
        self._email_config = {
            'sender': config.email_sender,
            'sender_name': getattr(config, 'email_sender_name', 'daily_stock_analysis Stock Analysis Assistant'),
            'password': config.email_password,
            'receivers': config.email_receivers or ([config.email_sender] if config.email_sender else []),
        }
        # Stock-to-email group routing (Issue #268)
        self._stock_email_groups = getattr(config, 'stock_email_groups', None) or []

        # Pushover configuration
        self._pushover_config = {
            'user_key': getattr(config, 'pushover_user_key', None),
            'api_token': getattr(config, 'pushover_api_token', None),
        }

        # PushPlus configuration
        self._pushplus_token = getattr(config, 'pushplus_token', None)
        self._pushplus_topic = getattr(config, 'pushplus_topic', None)

        # ServerChan3 configuration
        self._serverchan3_sendkey = getattr(config, 'serverchan3_sendkey', None)

        # Custom Webhook configuration
        self._custom_webhook_urls = getattr(config, 'custom_webhook_urls', []) or []
        self._custom_webhook_bearer_token = getattr(config, 'custom_webhook_bearer_token', None)
        self._webhook_verify_ssl = getattr(config, 'webhook_verify_ssl', True)

        # Discord configuration
        self._discord_config = {
            'bot_token': getattr(config, 'discord_bot_token', None),
            'channel_id': getattr(config, 'discord_main_channel_id', None),
            'webhook_url': getattr(config, 'discord_webhook_url', None),
        }

        self._astrbot_config = {
            'astrbot_url': getattr(config, 'astrbot_url', None),
            'astrbot_token': getattr(config, 'astrbot_token', None),
        }
        
        # Message length limits (bytes)
        self._feishu_max_bytes = getattr(config, 'feishu_max_bytes', 20000)
        self._wechat_max_bytes = getattr(config, 'wechat_max_bytes', 4000)
        self._discord_max_words = getattr(config, 'discord_max_words', 2000)

        # Markdown to image (Issue #289)
        self._markdown_to_image_channels = set(
            getattr(config, 'markdown_to_image_channels', []) or []
        )
        self._markdown_to_image_max_chars = getattr(
            config, 'markdown_to_image_max_chars', 15000
        )

        # Summary only mode (Issue #262): when true, only push summary without individual stock details
        self._report_summary_only = getattr(config, 'report_summary_only', False)

        # Detect all configured channels
        self._available_channels = self._detect_all_channels()
        if self._has_context_channel():
            self._context_channels.append("DingTalk Session")

        if not self._available_channels and not self._context_channels:
            logger.warning("No valid notification channels configured, push notifications will not be sent")
        else:
            channel_names = [ChannelDetector.get_channel_name(ch) for ch in self._available_channels]
            channel_names.extend(self._context_channels)
            logger.info(f"Configured {len(channel_names)} notification channel(s): {', '.join(channel_names)}")
    
    def _detect_all_channels(self) -> List[NotificationChannel]:
        """
        Detect all configured channels.

        Returns:
            List of configured channels
        """
        channels = []

        # WeChat Work
        if self._wechat_url:
            channels.append(NotificationChannel.WECHAT)

        # Feishu
        if self._feishu_url:
            channels.append(NotificationChannel.FEISHU)

        # Telegram
        if self._is_telegram_configured():
            channels.append(NotificationChannel.TELEGRAM)

        # Email
        if self._is_email_configured():
            channels.append(NotificationChannel.EMAIL)

        # Pushover
        if self._is_pushover_configured():
            channels.append(NotificationChannel.PUSHOVER)

        # PushPlus
        if self._pushplus_token:
            channels.append(NotificationChannel.PUSHPLUS)

       # ServerChan3
        if self._serverchan3_sendkey:
            channels.append(NotificationChannel.SERVERCHAN3)

        # Custom Webhook
        if self._custom_webhook_urls:
            channels.append(NotificationChannel.CUSTOM)

        # Discord
        if self._is_discord_configured():
            channels.append(NotificationChannel.DISCORD)
        # AstrBot
        if self._is_astrbot_configured():
            channels.append(NotificationChannel.ASTRBOT)
        return channels

    def _is_telegram_configured(self) -> bool:
        """Check if Telegram configuration is complete"""
        return bool(self._telegram_config['bot_token'] and self._telegram_config['chat_id'])

    def _is_discord_configured(self) -> bool:
        """Check if Discord configuration is complete (supports Bot or Webhook)"""
        # Available if either Webhook or complete Bot Token+Channel is configured
        bot_ok = bool(self._discord_config['bot_token'] and self._discord_config['channel_id'])
        webhook_ok = bool(self._discord_config['webhook_url'])
        return bot_ok or webhook_ok

    def _is_astrbot_configured(self) -> bool:
        """Check if AstrBot configuration is complete"""
        # Available if URL is configured
        url_ok = bool(self._astrbot_config['astrbot_url'])
        return url_ok

    def _is_email_configured(self) -> bool:
        """Check if email configuration is complete (only requires email and auth code)"""
        return bool(self._email_config['sender'] and self._email_config['password'])

    def get_receivers_for_stocks(self, stock_codes: List[str]) -> List[str]:
        """
        Look up email receivers for given stock codes based on stock_email_groups.
        Returns union of receivers for all matching groups; falls back to default if none match.
        """
        if not stock_codes or not self._stock_email_groups:
            return self._email_config['receivers']
        seen: set = set()
        result: List[str] = []
        for stocks, emails in self._stock_email_groups:
            for code in stock_codes:
                if code in stocks:
                    for e in emails:
                        if e not in seen:
                            seen.add(e)
                            result.append(e)
                    break
        return result if result else self._email_config['receivers']

    def get_all_email_receivers(self) -> List[str]:
        """
        Return union of all configured email receivers (all groups + default).
        Used for market review which should go to everyone.
        """
        seen: set = set()
        result: List[str] = []
        for _, emails in self._stock_email_groups:
            for e in emails:
                if e not in seen:
                    seen.add(e)
                    result.append(e)
        for e in self._email_config['receivers']:
            if e not in seen:
                seen.add(e)
                result.append(e)
        return result
    
    def _is_pushover_configured(self) -> bool:
        """Check if Pushover configuration is complete"""
        return bool(self._pushover_config['user_key'] and self._pushover_config['api_token'])
    
    def is_available(self) -> bool:
        """Check if notification service is available (at least one channel or context channel)"""
        return len(self._available_channels) > 0 or self._has_context_channel()
    
    def get_available_channels(self) -> List[NotificationChannel]:
        """Get all configured channels"""
        return self._available_channels
    
    def get_channel_names(self) -> str:
        """Get names of all configured channels"""
        names = [ChannelDetector.get_channel_name(ch) for ch in self._available_channels]
        if self._has_context_channel():
            names.append("DingTalk Session")
        return ', '.join(names)

    def _has_context_channel(self) -> bool:
        """Check if there are context-based temporary channels (e.g. DingTalk session, Feishu session)"""
        return (
            self._extract_dingtalk_session_webhook() is not None
            or self._extract_feishu_reply_info() is not None
        )

    def _extract_dingtalk_session_webhook(self) -> Optional[str]:
        """Extract DingTalk session Webhook from source message (for Stream mode reply)"""
        if not isinstance(self._source_message, BotMessage):
            return None
        raw_data = getattr(self._source_message, "raw_data", {}) or {}
        if not isinstance(raw_data, dict):
            return None
        session_webhook = (
            raw_data.get("_session_webhook")
            or raw_data.get("sessionWebhook")
            or raw_data.get("session_webhook")
            or raw_data.get("session_webhook_url")
        )
        if not session_webhook and isinstance(raw_data.get("headers"), dict):
            session_webhook = raw_data["headers"].get("sessionWebhook")
        return session_webhook

    def _extract_feishu_reply_info(self) -> Optional[Dict[str, str]]:
        """
        Extract Feishu reply info from source message (for Stream mode reply).

        Returns:
            Dictionary containing chat_id, or None
        """
        if not isinstance(self._source_message, BotMessage):
            return None
        if getattr(self._source_message, "platform", "") != "feishu":
            return None
        chat_id = getattr(self._source_message, "chat_id", "")
        if not chat_id:
            return None
        return {"chat_id": chat_id}

    def send_to_context(self, content: str) -> bool:
        """
        Send message to context-based channels (e.g. DingTalk Stream session).

        Args:
            content: Markdown formatted content
        """
        return self._send_via_source_context(content)
    
    def generate_daily_report(
        self,
        results: List[AnalysisResult],
        report_date: Optional[str] = None
    ) -> str:
        """
        Generate Markdown-formatted daily report (detailed version).

        Args:
            results: List of analysis results
            report_date: Report date (defaults to today)

        Returns:
            Markdown formatted daily report content
        """
        if report_date is None:
            report_date = datetime.now().strftime('%Y-%m-%d')

        # Title
        report_lines = [
            f"# {report_date} Stock Analysis Report",
            "",
            f"> Analyzed **{len(results)}** stocks | Report generated at: {datetime.now().strftime('%H:%M:%S')}",
            "",
            "---",
            "",
        ]

        # Sort by score (highest first)
        sorted_results = sorted(
            results,
            key=lambda x: x.sentiment_score,
            reverse=True
        )

        # Statistics - use decision_type field for accurate counting
        buy_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'buy')
        sell_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'sell')
        hold_count = sum(1 for r in results if getattr(r, 'decision_type', '') in ('hold', ''))
        avg_score = sum(r.sentiment_score for r in results) / len(results) if results else 0

        report_lines.extend([
            "## Operation Advice Summary",
            "",
            "| Metric | Value |",
            "|------|------|",
            f"| Buy/Add | **{buy_count}** |",
            f"| Hold/Wait | **{hold_count}** |",
            f"| Reduce/Sell | **{sell_count}** |",
            f"| Avg Bullish Score | **{avg_score:.1f}** |",
            "",
            "---",
            "",
        ])
        
        # Issue #262: summary_only mode outputs summary only, skips individual stock details
        if self._report_summary_only:
            report_lines.extend(["## Analysis Results Summary", ""])
            for r in sorted_results:
                emoji = r.get_emoji()
                report_lines.append(
                    f"{emoji} **{r.name}({r.code})**: {r.operation_advice} | "
                    f"Score {r.sentiment_score} | {r.trend_prediction}"
                )
        else:
            report_lines.extend(["## Individual Stock Analysis", ""])
            # Detailed analysis for each stock
            for result in sorted_results:
                emoji = result.get_emoji()
                confidence_stars = result.get_confidence_stars() if hasattr(result, 'get_confidence_stars') else '⭐⭐'
                
                report_lines.extend([
                    f"### {emoji} {result.name} ({result.code})",
                    "",
                    f"**Advice: {result.operation_advice}** | **Score: {result.sentiment_score}** | **Trend: {result.trend_prediction}** | **Confidence: {confidence_stars}**",
                    "",
                ])

                self._append_market_snapshot(report_lines, result)
                
                # Key highlights
                if hasattr(result, 'key_points') and result.key_points:
                    report_lines.extend([
                        f"**Key Highlights**: {result.key_points}",
                        "",
                    ])
                
                # Buy/sell reasoning
                if hasattr(result, 'buy_reason') and result.buy_reason:
                    report_lines.extend([
                        f"**Operation Rationale**: {result.buy_reason}",
                        "",
                    ])
                
                # Trend analysis
                if hasattr(result, 'trend_analysis') and result.trend_analysis:
                    report_lines.extend([
                        "#### Trend Analysis",
                        f"{result.trend_analysis}",
                        "",
                    ])
                
                # Short/medium term outlook
                outlook_lines = []
                if hasattr(result, 'short_term_outlook') and result.short_term_outlook:
                    outlook_lines.append(f"- **Short-term (1-3 days)**: {result.short_term_outlook}")
                if hasattr(result, 'medium_term_outlook') and result.medium_term_outlook:
                    outlook_lines.append(f"- **Medium-term (1-2 weeks)**: {result.medium_term_outlook}")
                if outlook_lines:
                    report_lines.extend([
                        "#### Market Outlook",
                        *outlook_lines,
                        "",
                    ])
                
                # Technical analysis
                tech_lines = []
                if result.technical_analysis:
                    tech_lines.append(f"**Overview**: {result.technical_analysis}")
                if hasattr(result, 'ma_analysis') and result.ma_analysis:
                    tech_lines.append(f"**Moving Averages**: {result.ma_analysis}")
                if hasattr(result, 'volume_analysis') and result.volume_analysis:
                    tech_lines.append(f"**Volume**: {result.volume_analysis}")
                if hasattr(result, 'pattern_analysis') and result.pattern_analysis:
                    tech_lines.append(f"**Patterns**: {result.pattern_analysis}")
                if tech_lines:
                    report_lines.extend([
                        "#### Technical Analysis",
                        *tech_lines,
                        "",
                    ])
                
                # Fundamental analysis
                fund_lines = []
                if hasattr(result, 'fundamental_analysis') and result.fundamental_analysis:
                    fund_lines.append(result.fundamental_analysis)
                if hasattr(result, 'sector_position') and result.sector_position:
                    fund_lines.append(f"**Sector Position**: {result.sector_position}")
                if hasattr(result, 'company_highlights') and result.company_highlights:
                    fund_lines.append(f"**Company Highlights**: {result.company_highlights}")
                if fund_lines:
                    report_lines.extend([
                        "#### Fundamental Analysis",
                        *fund_lines,
                        "",
                    ])
                
                # News/sentiment
                news_lines = []
                if result.news_summary:
                    news_lines.append(f"**News Summary**: {result.news_summary}")
                if hasattr(result, 'market_sentiment') and result.market_sentiment:
                    news_lines.append(f"**Market Sentiment**: {result.market_sentiment}")
                if hasattr(result, 'hot_topics') and result.hot_topics:
                    news_lines.append(f"**Related Hot Topics**: {result.hot_topics}")
                if news_lines:
                    report_lines.extend([
                        "#### News/Sentiment",
                        *news_lines,
                        "",
                    ])
                
                # Overall analysis
                if result.analysis_summary:
                    report_lines.extend([
                        "#### Overall Analysis",
                        result.analysis_summary,
                        "",
                    ])
                
                # Risk warning
                if hasattr(result, 'risk_warning') and result.risk_warning:
                    report_lines.extend([
                        f"**Risk Warning**: {result.risk_warning}",
                        "",
                    ])
                
                # Data source info
                if hasattr(result, 'search_performed') and result.search_performed:
                    report_lines.append("*Web search performed*")
                if hasattr(result, 'data_sources') and result.data_sources:
                    report_lines.append(f"*Data sources: {result.data_sources}*")

                # Error info (if any)
                if not result.success and result.error_message:
                    report_lines.extend([
                        "",
                        f"**Analysis Error**: {result.error_message[:100]}",
                    ])
                
                report_lines.extend([
                    "",
                    "---",
                    "",
                ])
        
        # Footer
        report_lines.extend([
            "",
            f"*Report generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        ])

        return "\n".join(report_lines)

    @staticmethod
    def _escape_md(name: str) -> str:
        """Escape markdown special characters in stock names (e.g. *ST → \\*ST)."""
        return name.replace('*', r'\*') if name else name

    @staticmethod
    def _clean_sniper_value(value: Any) -> str:
        """Normalize sniper point values and remove redundant label prefixes."""
        if value is None:
            return 'N/A'
        if isinstance(value, (int, float)):
            return str(value)
        if not isinstance(value, str):
            return str(value)
        if not value or value == 'N/A':
            return value
        prefixes = ['Ideal Buy Point: ', 'Secondary Buy Point: ', 'Stop Loss: ', 'Target: ',
                     'Ideal Buy Point:', 'Secondary Buy Point:', 'Stop Loss:', 'Target:',
                     '理想买入点：', '次优买入点：', '止损位：', '目标位：',
                     '理想买入点:', '次优买入点:', '止损位:', '目标位:']
        for prefix in prefixes:
            if value.startswith(prefix):
                return value[len(prefix):]
        return value

    def _get_signal_level(self, result: AnalysisResult) -> tuple:
        """
        Get signal level and color based on operation advice.

        Priority: advice string takes precedence over score.
        Score-based fallback is used only when advice doesn't match
        any known value.

        Returns:
            (signal_text, emoji, color_tag)
        """
        advice = result.operation_advice
        score = result.sentiment_score

        # Advice-first lookup (exact match takes priority)
        advice_map = {
            # English keys
            'Strong Buy': ('Strong Buy', '💚', 'Strong Buy'),
            'Buy': ('Buy', '🟢', 'Buy'),
            'Add': ('Buy', '🟢', 'Buy'),
            'Hold': ('Hold', '🟡', 'Hold'),
            'Wait': ('Wait', '⚪', 'Wait'),
            'Reduce': ('Reduce', '🟠', 'Reduce'),
            'Sell': ('Sell', '🔴', 'Sell'),
            'Strong Sell': ('Sell', '🔴', 'Sell'),
            # Chinese keys for backward compatibility
            '强烈买入': ('Strong Buy', '💚', 'Strong Buy'),
            '买入': ('Buy', '🟢', 'Buy'),
            '加仓': ('Buy', '🟢', 'Buy'),
            '持有': ('Hold', '🟡', 'Hold'),
            '观望': ('Wait', '⚪', 'Wait'),
            '减仓': ('Reduce', '🟠', 'Reduce'),
            '卖出': ('Sell', '🔴', 'Sell'),
            '强烈卖出': ('Sell', '🔴', 'Sell'),
        }
        if advice in advice_map:
            return advice_map[advice]

        # Score-based fallback when advice is unrecognized
        if score >= 80:
            return ('Strong Buy', '💚', 'Strong Buy')
        elif score >= 65:
            return ('Buy', '🟢', 'Buy')
        elif score >= 55:
            return ('Hold', '🟡', 'Hold')
        elif score >= 45:
            return ('Wait', '⚪', 'Wait')
        elif score >= 35:
            return ('Reduce', '🟠', 'Reduce')
        elif score < 35:
            return ('Sell', '🔴', 'Sell')
        else:
            return ('Wait', '⚪', 'Wait')
    
    def generate_dashboard_report(
        self,
        results: List[AnalysisResult],
        report_date: Optional[str] = None
    ) -> str:
        """
        Generate decision dashboard formatted daily report (detailed version).

        Format: Market Overview + Key Info + Core Conclusion + Data Perspective + Battle Plan

        Args:
            results: List of analysis results
            report_date: Report date (defaults to today)

        Returns:
            Markdown formatted decision dashboard report
        """
        if report_date is None:
            report_date = datetime.now().strftime('%Y-%m-%d')

        # Sort by score (highest first)
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # Statistics - use decision_type field for accurate counting
        buy_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'buy')
        sell_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'sell')
        hold_count = sum(1 for r in results if getattr(r, 'decision_type', '') in ('hold', ''))

        report_lines = [
            f"# {report_date} Decision Dashboard",
            "",
            f"> Analyzed **{len(results)}** stocks | Buy:{buy_count} Hold:{hold_count} Sell:{sell_count}",
            "",
        ]

        # === Analysis Results Summary (Issue #112) ===
        if results:
            report_lines.extend([
                "## Analysis Results Summary",
                "",
            ])
            for r in sorted_results:
                _, signal_emoji, _ = self._get_signal_level(r)
                display_name = self._escape_md(r.name)
                report_lines.append(
                    f"{signal_emoji} **{display_name}({r.code})**: {r.operation_advice} | "
                    f"Score {r.sentiment_score} | {r.trend_prediction}"
                )
            report_lines.extend([
                "",
                "---",
                "",
            ])

        # Per-stock decision dashboard (Issue #262: skip details in summary_only mode)
        if not self._report_summary_only:
            for result in sorted_results:
                signal_text, signal_emoji, signal_tag = self._get_signal_level(result)
                dashboard = result.dashboard if hasattr(result, 'dashboard') and result.dashboard else {}
                
                # Stock name (prefer dashboard or result name, escape *ST and other special chars)
                raw_name = result.name if result.name and not result.name.startswith('Stock') else f'Stock {result.code}'
                stock_name = self._escape_md(raw_name)
                
                report_lines.extend([
                    f"## {signal_emoji} {stock_name} ({result.code})",
                    "",
                ])
                
                # ========== Intelligence & Fundamentals Overview (placed first) ==========
                intel = dashboard.get('intelligence', {}) if dashboard else {}
                if intel:
                    report_lines.extend([
                        "### Key Information",
                        "",
                    ])
                    # Sentiment summary
                    if intel.get('sentiment_summary'):
                        report_lines.append(f"**Sentiment**: {intel['sentiment_summary']}")
                    # Earnings outlook
                    if intel.get('earnings_outlook'):
                        report_lines.append(f"**Earnings Outlook**: {intel['earnings_outlook']}")
                    # Risk alerts (highlighted)
                    risk_alerts = intel.get('risk_alerts', [])
                    if risk_alerts:
                        report_lines.append("")
                        report_lines.append("**Risk Alerts**:")
                        for alert in risk_alerts:
                            report_lines.append(f"- {alert}")
                    # Positive catalysts
                    catalysts = intel.get('positive_catalysts', [])
                    if catalysts:
                        report_lines.append("")
                        report_lines.append("**Positive Catalysts**:")
                        for cat in catalysts:
                            report_lines.append(f"- {cat}")
                    # Latest news
                    if intel.get('latest_news'):
                        report_lines.append("")
                        report_lines.append(f"**Latest News**: {intel['latest_news']}")
                    report_lines.append("")
                
                # ========== Core Conclusion ==========
                core = dashboard.get('core_conclusion', {}) if dashboard else {}
                one_sentence = core.get('one_sentence', result.analysis_summary)
                time_sense = core.get('time_sensitivity', 'This week')
                pos_advice = core.get('position_advice', {})

                report_lines.extend([
                    "### Core Conclusion",
                    "",
                    f"**{signal_emoji} {signal_text}** | {result.trend_prediction}",
                    "",
                    f"> **One-line Decision**: {one_sentence}",
                    "",
                    f"**Time Sensitivity**: {time_sense}",
                    "",
                ])
                # Position-based advice
                if pos_advice:
                    report_lines.extend([
                        "| Position Status | Advice |",
                        "|---------|---------|",
                        f"| **No Position** | {pos_advice.get('no_position', result.operation_advice)} |",
                        f"| **Holding** | {pos_advice.get('has_position', 'Continue holding')} |",
                        "",
                    ])

                self._append_market_snapshot(report_lines, result)
                
                # ========== Data Perspective ==========
                data_persp = dashboard.get('data_perspective', {}) if dashboard else {}
                if data_persp:
                    trend_data = data_persp.get('trend_status', {})
                    price_data = data_persp.get('price_position', {})
                    vol_data = data_persp.get('volume_analysis', {})
                    chip_data = data_persp.get('chip_structure', {})
                    
                    report_lines.extend([
                        "### Data Perspective",
                        "",
                    ])
                    # Trend status
                    if trend_data:
                        is_bullish = "Yes" if trend_data.get('is_bullish', False) else "No"
                        report_lines.extend([
                            f"**MA Alignment**: {trend_data.get('ma_alignment', 'N/A')} | Bullish Alignment: {is_bullish} | Trend Strength: {trend_data.get('trend_score', 'N/A')}/100",
                            "",
                        ])
                    # Price position
                    if price_data:
                        bias_status = price_data.get('bias_status', 'N/A')
                        bias_emoji = "OK" if bias_status in ("安全", "Safe") else ("Warning" if bias_status in ("警戒", "Warning") else "Alert")
                        report_lines.extend([
                            "| Price Indicator | Value |",
                            "|---------|------|",
                            f"| Current Price | {price_data.get('current_price', 'N/A')} |",
                            f"| MA5 | {price_data.get('ma5', 'N/A')} |",
                            f"| MA10 | {price_data.get('ma10', 'N/A')} |",
                            f"| MA20 | {price_data.get('ma20', 'N/A')} |",
                            f"| Bias(MA5) | {price_data.get('bias_ma5', 'N/A')}% {bias_emoji} |",
                            f"| Support | {price_data.get('support_level', 'N/A')} |",
                            f"| Resistance | {price_data.get('resistance_level', 'N/A')} |",
                            "",
                        ])
                    # Volume analysis
                    if vol_data:
                        report_lines.extend([
                            f"**Volume**: Volume Ratio {vol_data.get('volume_ratio', 'N/A')} ({vol_data.get('volume_status', '')}) | Turnover Rate {vol_data.get('turnover_rate', 'N/A')}%",
                            f"*{vol_data.get('volume_meaning', '')}*",
                            "",
                        ])
                    # Chip structure
                    if chip_data:
                        chip_health = chip_data.get('chip_health', 'N/A')
                        chip_status = "Good" if chip_health in ("健康", "Healthy") else ("Fair" if chip_health in ("一般", "Fair") else "Poor")
                        report_lines.extend([
                            f"**Chip Structure**: Profit Ratio {chip_data.get('profit_ratio', 'N/A')} | Avg Cost {chip_data.get('avg_cost', 'N/A')} | Concentration {chip_data.get('concentration', 'N/A')} {chip_status}",
                            "",
                        ])
                
                # ========== Battle Plan ==========
                battle = dashboard.get('battle_plan', {}) if dashboard else {}
                if battle:
                    report_lines.extend([
                        "### Battle Plan",
                        "",
                    ])
                    # Sniper points
                    sniper = battle.get('sniper_points', {})
                    if sniper:
                        report_lines.extend([
                            "**Sniper Points**",
                            "",
                            "| Point Type | Price |",
                            "|---------|------|",
                            f"| Ideal Buy Point | {self._clean_sniper_value(sniper.get('ideal_buy', 'N/A'))} |",
                            f"| Secondary Buy Point | {self._clean_sniper_value(sniper.get('secondary_buy', 'N/A'))} |",
                            f"| Stop Loss | {self._clean_sniper_value(sniper.get('stop_loss', 'N/A'))} |",
                            f"| Target | {self._clean_sniper_value(sniper.get('take_profit', 'N/A'))} |",
                            "",
                        ])
                    # Position strategy
                    position = battle.get('position_strategy', {})
                    if position:
                        report_lines.extend([
                            f"**Position Advice**: {position.get('suggested_position', 'N/A')}",
                            f"- Entry Strategy: {position.get('entry_plan', 'N/A')}",
                            f"- Risk Control: {position.get('risk_control', 'N/A')}",
                            "",
                        ])
                    # Action checklist
                    checklist = battle.get('action_checklist', []) if battle else []
                    if checklist:
                        report_lines.extend([
                            "**Action Checklist**",
                            "",
                        ])
                        for item in checklist:
                            report_lines.append(f"- {item}")
                        report_lines.append("")
                
                # If no dashboard, show traditional format
                if not dashboard:
                    # Operation rationale
                    if result.buy_reason:
                        report_lines.extend([
                            f"**Operation Rationale**: {result.buy_reason}",
                            "",
                        ])
                    # Risk warning
                    if result.risk_warning:
                        report_lines.extend([
                            f"**Risk Warning**: {result.risk_warning}",
                            "",
                        ])
                    # Technical analysis
                    if result.ma_analysis or result.volume_analysis:
                        report_lines.extend([
                            "### Technical Analysis",
                            "",
                        ])
                        if result.ma_analysis:
                            report_lines.append(f"**MA**: {result.ma_analysis}")
                        if result.volume_analysis:
                            report_lines.append(f"**Volume**: {result.volume_analysis}")
                        report_lines.append("")
                    # News
                    if result.news_summary:
                        report_lines.extend([
                            "### News",
                            f"{result.news_summary}",
                            "",
                        ])
                
                report_lines.extend([
                    "---",
                    "",
                ])
        
        # Footer
        report_lines.extend([
            "",
            f"*Report generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        ])

        return "\n".join(report_lines)

    def generate_wechat_dashboard(self, results: List[AnalysisResult]) -> str:
        """
        Generate compact WeChat Work decision dashboard (within 4000 chars).

        Only keeps core conclusions and sniper points.

        Args:
            results: List of analysis results

        Returns:
            Compact decision dashboard
        """
        report_date = datetime.now().strftime('%Y-%m-%d')
        
        # Sort by score
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # Statistics - use decision_type field for accurate counting
        buy_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'buy')
        sell_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'sell')
        hold_count = sum(1 for r in results if getattr(r, 'decision_type', '') in ('hold', ''))

        lines = [
            f"## {report_date} Decision Dashboard",
            "",
            f"> {len(results)} stocks | Buy:{buy_count} Hold:{hold_count} Sell:{sell_count}",
            "",
        ]

        # Issue #262: summary_only mode outputs summary list only
        if self._report_summary_only:
            lines.append("**Analysis Results Summary**")
            lines.append("")
            for r in sorted_results:
                _, signal_emoji, _ = self._get_signal_level(r)
                stock_name = self._escape_md(r.name if r.name and not r.name.startswith('Stock') else f'Stock {r.code}')
                lines.append(
                    f"{signal_emoji} **{stock_name}({r.code})**: {r.operation_advice} | "
                    f"Score {r.sentiment_score} | {r.trend_prediction}"
                )
        else:
            for result in sorted_results:
                signal_text, signal_emoji, _ = self._get_signal_level(result)
                dashboard = result.dashboard if hasattr(result, 'dashboard') and result.dashboard else {}
                core = dashboard.get('core_conclusion', {}) if dashboard else {}
                battle = dashboard.get('battle_plan', {}) if dashboard else {}
                intel = dashboard.get('intelligence', {}) if dashboard else {}
                
                # Stock name
                stock_name = result.name if result.name and not result.name.startswith('Stock') else f'Stock {result.code}'
                stock_name = self._escape_md(stock_name)

                # Title line: signal level + stock name
                lines.append(f"### {signal_emoji} **{signal_text}** | {stock_name}({result.code})")
                lines.append("")
                
                # Core decision (one sentence)
                one_sentence = core.get('one_sentence', result.analysis_summary) if core else result.analysis_summary
                if one_sentence:
                    lines.append(f"📌 **{one_sentence[:80]}**")
                    lines.append("")
                
                # Key information (intelligence + fundamentals)
                info_lines = []

                # Earnings outlook
                if intel.get('earnings_outlook'):
                    outlook = intel['earnings_outlook'][:60]
                    info_lines.append(f"Earnings: {outlook}")
                if intel.get('sentiment_summary'):
                    sentiment = intel['sentiment_summary'][:50]
                    info_lines.append(f"Sentiment: {sentiment}")
                if info_lines:
                    lines.extend(info_lines)
                    lines.append("")
                
                # Risk alerts (most important, highlighted)
                risks = intel.get('risk_alerts', []) if intel else []
                if risks:
                    lines.append("**Risks**:")
                    for risk in risks[:2]:  # Show max 2
                        risk_text = risk[:50] + "..." if len(risk) > 50 else risk
                        lines.append(f"   • {risk_text}")
                    lines.append("")
                
                # Positive catalysts
                catalysts = intel.get('positive_catalysts', []) if intel else []
                if catalysts:
                    lines.append("**Catalysts**:")
                    for cat in catalysts[:2]:  # Show max 2
                        cat_text = cat[:50] + "..." if len(cat) > 50 else cat
                        lines.append(f"   • {cat_text}")
                    lines.append("")
                
                # Sniper points
                sniper = battle.get('sniper_points', {}) if battle else {}
                if sniper:
                    ideal_buy = sniper.get('ideal_buy', '')
                    stop_loss = sniper.get('stop_loss', '')
                    take_profit = sniper.get('take_profit', '')
                    points = []
                    if ideal_buy:
                        points.append(f"Buy:{ideal_buy[:15]}")
                    if stop_loss:
                        points.append(f"Stop:{stop_loss[:15]}")
                    if take_profit:
                        points.append(f"Target:{take_profit[:15]}")
                    if points:
                        lines.append(" | ".join(points))
                        lines.append("")
                
                # Position advice
                pos_advice = core.get('position_advice', {}) if core else {}
                if pos_advice:
                    no_pos = pos_advice.get('no_position', '')
                    has_pos = pos_advice.get('has_position', '')
                    if no_pos:
                        lines.append(f"No Position: {no_pos[:50]}")
                    if has_pos:
                        lines.append(f"Holding: {has_pos[:50]}")
                    lines.append("")
                
                # Simplified checklist
                checklist = battle.get('action_checklist', []) if battle else []
                if checklist:
                    # Only show failed items
                    failed_checks = [c for c in checklist if c.startswith('❌') or c.startswith('⚠️')]
                    if failed_checks:
                        lines.append("**Failed Checks**:")
                        for check in failed_checks[:3]:
                            lines.append(f"   {check[:40]}")
                        lines.append("")
                
                lines.append("---")
                lines.append("")
        
        # Footer
        lines.append(f"*Generated at: {datetime.now().strftime('%H:%M')}*")
        
        content = "\n".join(lines)
        
        return content
    
    def generate_wechat_summary(self, results: List[AnalysisResult]) -> str:
        """
        Generate compact WeChat Work daily report (within 4000 chars).

        Args:
            results: List of analysis results

        Returns:
            Compact Markdown content
        """
        report_date = datetime.now().strftime('%Y-%m-%d')

        # Sort by score
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # Statistics - use decision_type field for accurate counting
        buy_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'buy')
        sell_count = sum(1 for r in results if getattr(r, 'decision_type', '') == 'sell')
        hold_count = sum(1 for r in results if getattr(r, 'decision_type', '') in ('hold', ''))
        avg_score = sum(r.sentiment_score for r in results) / len(results) if results else 0

        lines = [
            f"## {report_date} Stock Analysis Report",
            "",
            f"> Total **{len(results)}** | Buy:{buy_count} Hold:{hold_count} Sell:{sell_count} | Avg:{avg_score:.0f}",
            "",
        ]

        # Compact info per stock (length controlled)
        for result in sorted_results:
            emoji = result.get_emoji()

            # Core info line
            lines.append(f"### {emoji} {result.name}({result.code})")
            lines.append(f"**{result.operation_advice}** | Score:{result.sentiment_score} | {result.trend_prediction}")

            # Operation rationale (truncated)
            if hasattr(result, 'buy_reason') and result.buy_reason:
                reason = result.buy_reason[:80] + "..." if len(result.buy_reason) > 80 else result.buy_reason
                lines.append(f"💡 {reason}")
            
            # Key highlights
            if hasattr(result, 'key_points') and result.key_points:
                points = result.key_points[:60] + "..." if len(result.key_points) > 60 else result.key_points
                lines.append(f"🎯 {points}")
            
            # Risk warning (truncated)
            if hasattr(result, 'risk_warning') and result.risk_warning:
                risk = result.risk_warning[:50] + "..." if len(result.risk_warning) > 50 else result.risk_warning
                lines.append(f"⚠️ {risk}")
            
            lines.append("")
        
        # Footer
        lines.extend([
            "---",
            "*AI-generated, for reference only, not investment advice*",
            f"*See detailed report at reports/report_{report_date.replace('-', '')}.md*"
        ])
        
        content = "\n".join(lines)
        
        return content
    
    def generate_single_stock_report(self, result: AnalysisResult) -> str:
        """
        Generate single stock analysis report (for per-stock push mode #55).

        Compact but complete format, suitable for pushing immediately after each stock analysis.

        Args:
            result: Single stock analysis result

        Returns:
            Markdown formatted single stock report
        """
        report_date = datetime.now().strftime('%Y-%m-%d %H:%M')
        signal_text, signal_emoji, _ = self._get_signal_level(result)
        dashboard = result.dashboard if hasattr(result, 'dashboard') and result.dashboard else {}
        core = dashboard.get('core_conclusion', {}) if dashboard else {}
        battle = dashboard.get('battle_plan', {}) if dashboard else {}
        intel = dashboard.get('intelligence', {}) if dashboard else {}
        
        # Stock name (escape *ST and other special chars)
        raw_name = result.name if result.name and not result.name.startswith('Stock') else f'Stock {result.code}'
        stock_name = self._escape_md(raw_name)
        
        lines = [
            f"## {signal_emoji} {stock_name} ({result.code})",
            "",
            f"> {report_date} | Score: **{result.sentiment_score}** | {result.trend_prediction}",
            "",
        ]

        self._append_market_snapshot(lines, result)
        
        # Core decision (one sentence)
        one_sentence = core.get('one_sentence', result.analysis_summary) if core else result.analysis_summary
        if one_sentence:
            lines.extend([
                "### Core Conclusion",
                "",
                f"**{signal_text}**: {one_sentence}",
                "",
            ])
        
        # Key information (intelligence + fundamentals)
        info_added = False
        if intel:
            if intel.get('earnings_outlook'):
                if not info_added:
                    lines.append("### Key Information")
                    lines.append("")
                    info_added = True
                lines.append(f"**Earnings Outlook**: {intel['earnings_outlook'][:100]}")

            if intel.get('sentiment_summary'):
                if not info_added:
                    lines.append("### Key Information")
                    lines.append("")
                    info_added = True
                lines.append(f"**Sentiment**: {intel['sentiment_summary'][:80]}")

            # Risk alerts
            risks = intel.get('risk_alerts', [])
            if risks:
                if not info_added:
                    lines.append("### Key Information")
                    lines.append("")
                    info_added = True
                lines.append("")
                lines.append("**Risk Alerts**:")
                for risk in risks[:3]:
                    lines.append(f"- {risk[:60]}")

            # Positive catalysts
            catalysts = intel.get('positive_catalysts', [])
            if catalysts:
                lines.append("")
                lines.append("**Positive Catalysts**:")
                for cat in catalysts[:3]:
                    lines.append(f"- {cat[:60]}")
        
        if info_added:
            lines.append("")
        
        # Sniper entry points
        sniper = battle.get('sniper_points', {}) if battle else {}
        if sniper:
            lines.extend([
                "### Entry Points",
                "",
                "| Buy | Stop Loss | Target |",
                "|------|------|------|",
            ])
            ideal_buy = sniper.get('ideal_buy', '-')
            stop_loss = sniper.get('stop_loss', '-')
            take_profit = sniper.get('take_profit', '-')
            lines.append(f"| {ideal_buy} | {stop_loss} | {take_profit} |")
            lines.append("")
        
        # Position advice
        pos_advice = core.get('position_advice', {}) if core else {}
        if pos_advice:
            lines.extend([
                "### Position Advice",
                "",
                f"- **No Position**: {pos_advice.get('no_position', result.operation_advice)}",
                f"- **Holding**: {pos_advice.get('has_position', 'Continue holding')}",
                "",
            ])
        
        lines.extend([
            "---",
            "*AI-generated, for reference only, not investment advice*",
        ])
        
        return "\n".join(lines)

    # Display name mapping for realtime data sources
    _SOURCE_DISPLAY_NAMES = {
        "tencent": "Tencent Finance",
        "akshare_em": "East Money",
        "akshare_sina": "Sina Finance",
        "akshare_qq": "Tencent Finance",
        "efinance": "East Money (efinance)",
        "tushare": "Tushare Pro",
        "sina": "Sina Finance",
        "fallback": "Fallback",
    }

    def _append_market_snapshot(self, lines: List[str], result: AnalysisResult) -> None:
        snapshot = getattr(result, 'market_snapshot', None)
        if not snapshot:
            return

        lines.extend([
            "### Market Data",
            "",
            "| Close | Prev Close | Open | High | Low | Change% | Change | Amplitude | Volume | Amount |",
            "|------|------|------|------|------|-------|-------|------|--------|--------|",
            f"| {snapshot.get('close', 'N/A')} | {snapshot.get('prev_close', 'N/A')} | "
            f"{snapshot.get('open', 'N/A')} | {snapshot.get('high', 'N/A')} | "
            f"{snapshot.get('low', 'N/A')} | {snapshot.get('pct_chg', 'N/A')} | "
            f"{snapshot.get('change_amount', 'N/A')} | {snapshot.get('amplitude', 'N/A')} | "
            f"{snapshot.get('volume', 'N/A')} | {snapshot.get('amount', 'N/A')} |",
        ])

        if "price" in snapshot:
            raw_source = snapshot.get('source', 'N/A')
            display_source = self._SOURCE_DISPLAY_NAMES.get(raw_source, raw_source)
            lines.extend([
                "",
                "| Price | Vol Ratio | Turnover Rate | Source |",
                "|-------|------|--------|----------|",
                f"| {snapshot.get('price', 'N/A')} | {snapshot.get('volume_ratio', 'N/A')} | "
                f"{snapshot.get('turnover_rate', 'N/A')} | {display_source} |",
            ])

        lines.append("")
    
    def send_to_wechat(self, content: str) -> bool:
        """
        Push message to WeChat Work bot.

        WeChat Work Webhook message format:
        Supports markdown and text types. Markdown type cannot render in mobile WeChat,
        use text type instead. Markdown type parses markdown format, text type sends plain text.

        Note: WeChat Work Markdown limit is 4096 bytes (not chars), Text type limit is 2048 bytes.
        Long content will be auto-chunked for sending.
        Adjustable via WECHAT_MAX_BYTES env variable.

        Args:
            content: Markdown formatted message content

        Returns:
            Whether sending was successful
        """
        if not self._wechat_url:
            logger.warning("WeChat Work Webhook not configured, skipping push")
            return False

        # Dynamic limit based on message type to avoid exceeding WeChat Work 2048 byte limit for text
        if self._wechat_msg_type == 'text':
            max_bytes = min(self._wechat_max_bytes, 2000)  # Reserve bytes for system/pagination markers
        else:
            max_bytes = self._wechat_max_bytes  # markdown default 4000 bytes

        # Check byte length, chunk if too long
        content_bytes = len(content.encode('utf-8'))
        if content_bytes > max_bytes:
            logger.info(f"Message content too long ({content_bytes} bytes/{len(content)} chars), sending in chunks")
            return self._send_wechat_chunked(content, max_bytes)

        try:
            return self._send_wechat_message(content)
        except Exception as e:
            logger.error(f"Failed to send WeChat Work message: {e}")
            return False

    def _send_wechat_image(self, image_bytes: bytes) -> bool:
        """Send image via WeChat Work webhook msgtype image (Issue #289)."""
        if not self._wechat_url:
            return False
        if len(image_bytes) > WECHAT_IMAGE_MAX_BYTES:
            logger.warning(
                "WeChat Work image exceeds limit (%d > %d bytes), rejecting send, caller should fallback to text",
                len(image_bytes), WECHAT_IMAGE_MAX_BYTES,
            )
            return False
        try:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            md5_hash = hashlib.md5(image_bytes).hexdigest()
            payload = {
                "msgtype": "image",
                "image": {"base64": b64, "md5": md5_hash},
            }
            response = requests.post(
                self._wechat_url, json=payload, timeout=30, verify=self._webhook_verify_ssl
            )
            if response.status_code == 200:
                result = response.json()
                if result.get("errcode") == 0:
                    logger.info("WeChat Work image sent successfully")
                    return True
                logger.error("WeChat Work image send failed: %s", result.get("errmsg", ""))
            else:
                logger.error("WeChat Work request failed: HTTP %s", response.status_code)
            return False
        except Exception as e:
            logger.error("WeChat Work image send error: %s", e)
            return False

    def _send_wechat_chunked(self, content: str, max_bytes: int) -> bool:
        """
        Send long messages to WeChat Work in chunks.

        Splits by stock analysis blocks (separated by --- or ###), ensuring each chunk stays within limits.

        Args:
            content: Complete message content
            max_bytes: Maximum bytes per message

        Returns:
            Whether all chunks were sent successfully
        """
        import time

        def get_bytes(s: str) -> int:
            """Get UTF-8 byte count of a string"""
            return len(s.encode('utf-8'))

        # Smart splitting: prefer "---" separators (between stocks)
        # Then try heading-level splitting
        if "\n---\n" in content:
            sections = content.split("\n---\n")
            separator = "\n---\n"
        elif "\n### " in content:
            # Split by ###
            parts = content.split("\n### ")
            sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
            separator = "\n"
        elif "\n## " in content:
            # Split by ## (compatible with h2 headings)
            parts = content.split("\n## ")
            sections = [parts[0]] + [f"## {p}" for p in parts[1:]]
            separator = "\n"
        elif "\n**" in content:
            # Split by ** bold headings (compatible with AI not outputting standard Markdown headings)
            parts = content.split("\n**")
            sections = [parts[0]] + [f"**{p}" for p in parts[1:]]
            separator = "\n"
        else:
            # Cannot split smartly, force split by characters
            return self._send_wechat_force_chunked(content, max_bytes)

        chunks = []
        current_chunk = []
        current_bytes = 0
        separator_bytes = get_bytes(separator)
        effective_max_bytes = max_bytes - 50  # Reserve space for pagination markers

        for section in sections:
            section_bytes = get_bytes(section) + separator_bytes

            # If single section exceeds limit, force truncate
            if section_bytes > effective_max_bytes:
                # Send accumulated content first
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                    current_chunk = []
                    current_bytes = 0

                # Force truncate this oversized section (by bytes)
                truncated = self._truncate_to_bytes(section, effective_max_bytes - 200)
                truncated += "\n\n...(content truncated due to length)"
                chunks.append(truncated)
                continue

            # Check if adding would exceed limit
            if current_bytes + section_bytes > effective_max_bytes:
                # Save current chunk, start new one
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                current_chunk = [section]
                current_bytes = section_bytes
            else:
                current_chunk.append(section)
                current_bytes += section_bytes

        # Add last chunk
        if current_chunk:
            chunks.append(separator.join(current_chunk))

        # Send in batches
        total_chunks = len(chunks)
        success_count = 0

        logger.info(f"WeChat Work chunked send: {total_chunks} chunk(s)")

        for i, chunk in enumerate(chunks):
            # Add pagination marker
            if total_chunks > 1:
                page_marker = f"\n\n*({i+1}/{total_chunks})*"
                chunk_with_marker = chunk + page_marker
            else:
                chunk_with_marker = chunk

            try:
                if self._send_wechat_message(chunk_with_marker):
                    success_count += 1
                    logger.info(f"WeChat Work chunk {i+1}/{total_chunks} sent successfully")
                else:
                    logger.error(f"WeChat Work chunk {i+1}/{total_chunks} send failed")
            except Exception as e:
                logger.error(f"WeChat Work chunk {i+1}/{total_chunks} send error: {e}")

            # Delay between chunks to avoid rate limiting
            if i < total_chunks - 1:
                time.sleep(2.5)

        return success_count == total_chunks
    
    def _send_wechat_force_chunked(self, content: str, max_bytes: int) -> bool:
        """
        Force split by bytes and send (fallback when smart splitting fails).

        Args:
            content: Complete message content
            max_bytes: Maximum bytes per message
        """
        import time

        chunks = []
        current_chunk = ""

        # Split by lines to avoid truncating multi-byte characters
        lines = content.split('\n')

        for line in lines:
            test_chunk = current_chunk + ('\n' if current_chunk else '') + line
            if len(test_chunk.encode('utf-8')) > max_bytes - 100:  # Reserve space for pagination markers
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = line
            else:
                current_chunk = test_chunk

        if current_chunk:
            chunks.append(current_chunk)

        total_chunks = len(chunks)
        success_count = 0

        logger.info(f"WeChat Work force-chunked send: {total_chunks} chunk(s)")

        for i, chunk in enumerate(chunks):
            page_marker = f"\n\n*({i+1}/{total_chunks})*" if total_chunks > 1 else ""

            try:
                if self._send_wechat_message(chunk + page_marker):
                    success_count += 1
            except Exception as e:
                logger.error(f"WeChat Work chunk {i+1}/{total_chunks} send error: {e}")

            if i < total_chunks - 1:
                time.sleep(1)

        return success_count == total_chunks
    
    def _truncate_to_bytes(self, text: str, max_bytes: int) -> str:
        """
        Truncate string by byte count, ensuring multi-byte characters are not split.

        Args:
            text: String to truncate
            max_bytes: Maximum byte count

        Returns:
            Truncated string
        """
        encoded = text.encode('utf-8')
        if len(encoded) <= max_bytes:
            return text

        # Search backward from max_bytes position to avoid splitting multi-byte chars
        truncated = encoded[:max_bytes]
        # Try to decode, continue backward if decode fails
        while truncated:
            try:
                return truncated.decode('utf-8')
            except UnicodeDecodeError:
                truncated = truncated[:-1]
        return ""
    
    def _gen_wechat_payload(self, content: str) -> dict:
        """Generate WeChat Work message payload"""
        if self._wechat_msg_type == 'text':
            return {
                "msgtype": "text",
                "text": {
                    "content": content
                }
            }
        else:
            return {
                "msgtype": "markdown",
                "markdown": {
                    "content": content
                }
            }

    def _send_wechat_message(self, content: str) -> bool:
        """Send WeChat Work message"""
        payload = self._gen_wechat_payload(content)
        
        response = requests.post(
            self._wechat_url,
            json=payload,
            timeout=10,
            verify=self._webhook_verify_ssl
        )
        
        if response.status_code == 200:
            result = response.json()
            if result.get('errcode') == 0:
                logger.info("WeChat Work message sent successfully")
                return True
            else:
                logger.error(f"WeChat Work returned error: {result}")
                return False
        else:
            logger.error(f"WeChat Work request failed: {response.status_code}")
            return False
    
    def send_to_feishu(self, content: str) -> bool:
        """
        Push message to Feishu bot.

        Feishu custom bot Webhook message format:
        {
            "msg_type": "text",
            "content": {
                "text": "text content"
            }
        }

        Note: Feishu text messages do not render Markdown, use interactive card (lark_md) format instead.
        Feishu text message limit is ~20KB, long content will be auto-chunked.
        Adjustable via FEISHU_MAX_BYTES env variable.

        Args:
            content: Message content (Markdown will be converted to plain text)

        Returns:
            Whether sending was successful
        """
        if not self._feishu_url:
            logger.warning("Feishu Webhook not configured, skipping push")
            return False

        # Feishu lark_md has limited support, do format conversion first
        formatted_content = format_feishu_markdown(content)

        max_bytes = self._feishu_max_bytes  # Read from config, default 20000 bytes

        # Check byte length, chunk if too long
        content_bytes = len(formatted_content.encode('utf-8'))
        if content_bytes > max_bytes:
            logger.info(f"Feishu message too long ({content_bytes} bytes/{len(content)} chars), sending in chunks")
            return self._send_feishu_chunked(formatted_content, max_bytes)

        try:
            return self._send_feishu_message(formatted_content)
        except Exception as e:
            logger.error(f"Failed to send Feishu message: {e}")
            return False
    
    def _send_feishu_chunked(self, content: str, max_bytes: int) -> bool:
        """
        Send long messages to Feishu in chunks.

        Splits by stock analysis blocks (separated by --- or ###), ensuring each chunk stays within limits.

        Args:
            content: Complete message content
            max_bytes: Maximum bytes per message

        Returns:
            Whether all chunks were sent successfully
        """
        import time

        def get_bytes(s: str) -> int:
            """Get UTF-8 byte count of a string"""
            return len(s.encode('utf-8'))

        # Smart splitting: prefer "---" separators (between stocks)
        # If no separators, split by "### " headings (each stock's title)
        if "\n---\n" in content:
            sections = content.split("\n---\n")
            separator = "\n---\n"
        elif "\n### " in content:
            # Split by ###, but preserve ### prefix
            parts = content.split("\n### ")
            sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
            separator = "\n"
        else:
            # Cannot split smartly, force split by lines
            return self._send_feishu_force_chunked(content, max_bytes)

        chunks = []
        current_chunk = []
        current_bytes = 0
        separator_bytes = get_bytes(separator)

        for section in sections:
            section_bytes = get_bytes(section) + separator_bytes

            # If single section exceeds limit, force truncate
            if section_bytes > max_bytes:
                # Send accumulated content first
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                    current_chunk = []
                    current_bytes = 0

                # Force truncate this oversized section (by bytes)
                truncated = self._truncate_to_bytes(section, max_bytes - 200)
                truncated += "\n\n...(content truncated due to length)"
                chunks.append(truncated)
                continue

            # Check if adding would exceed limit
            if current_bytes + section_bytes > max_bytes:
                # Save current chunk, start new one
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                current_chunk = [section]
                current_bytes = section_bytes
            else:
                current_chunk.append(section)
                current_bytes += section_bytes

        # Add last chunk
        if current_chunk:
            chunks.append(separator.join(current_chunk))

        # Send in batches
        total_chunks = len(chunks)
        success_count = 0

        logger.info(f"Feishu chunked send: {total_chunks} chunk(s)")

        for i, chunk in enumerate(chunks):
            # Add pagination marker
            if total_chunks > 1:
                page_marker = f"\n\n({i+1}/{total_chunks})"
                chunk_with_marker = chunk + page_marker
            else:
                chunk_with_marker = chunk

            try:
                if self._send_feishu_message(chunk_with_marker):
                    success_count += 1
                    logger.info(f"Feishu chunk {i+1}/{total_chunks} sent successfully")
                else:
                    logger.error(f"Feishu chunk {i+1}/{total_chunks} send failed")
            except Exception as e:
                logger.error(f"Feishu chunk {i+1}/{total_chunks} send error: {e}")

            # Delay between chunks to avoid rate limiting
            if i < total_chunks - 1:
                time.sleep(1)

        return success_count == total_chunks
    
    def _send_feishu_force_chunked(self, content: str, max_bytes: int) -> bool:
        """
        Force split and send by bytes (fallback when smart splitting fails)

        Args:
            content: Full message content
            max_bytes: Max bytes per message
        """
        import time

        chunks = []
        current_chunk = ""

        # Split by lines to avoid truncating in the middle of multi-byte characters
        lines = content.split('\n')

        for line in lines:
            test_chunk = current_chunk + ('\n' if current_chunk else '') + line
            if len(test_chunk.encode('utf-8')) > max_bytes - 100:  # Reserve space for page marker
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = line
            else:
                current_chunk = test_chunk
        
        if current_chunk:
            chunks.append(current_chunk)
        
        total_chunks = len(chunks)
        success_count = 0
        
        logger.info(f"Feishu force chunked send: {total_chunks} chunks total")
        
        for i, chunk in enumerate(chunks):
            page_marker = f"\n\n📄 ({i+1}/{total_chunks})" if total_chunks > 1 else ""
            
            try:
                if self._send_feishu_message(chunk + page_marker):
                    success_count += 1
            except Exception as e:
                logger.error(f"Feishu chunk {i+1}/{total_chunks} send error: {e}")
            
            if i < total_chunks - 1:
                time.sleep(1)
        
        return success_count == total_chunks
    
    def _send_feishu_message(self, content: str) -> bool:
        """Send a single Feishu message (preferring Markdown card)"""
        def _post_payload(payload: Dict[str, Any]) -> bool:
            logger.debug(f"Feishu request URL: {self._feishu_url}")
            logger.debug(f"Feishu request payload length: {len(content)} chars")

            response = requests.post(
                self._feishu_url,
                json=payload,
                timeout=30,
                verify=self._webhook_verify_ssl
            )

            logger.debug(f"Feishu response status code: {response.status_code}")
            logger.debug(f"Feishu response content: {response.text}")

            if response.status_code == 200:
                result = response.json()
                code = result.get('code') if 'code' in result else result.get('StatusCode')
                if code == 0:
                    logger.info("Feishu message sent successfully")
                    return True
                else:
                    error_msg = result.get('msg') or result.get('StatusMessage', 'Unknown error')
                    error_code = result.get('code') or result.get('StatusCode', 'N/A')
                    logger.error(f"Feishu returned error [code={error_code}]: {error_msg}")
                    logger.error(f"Full response: {result}")
                    return False
            else:
                logger.error(f"Feishu request failed: HTTP {response.status_code}")
                logger.error(f"Response content: {response.text}")
                return False

        # 1) Prefer interactive card (supports Markdown rendering)
        card_payload = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": "A-Share Smart Analysis Report"
                    }
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {
                            "tag": "lark_md",
                            "content": content
                        }
                    }
                ]
            }
        }

        if _post_payload(card_payload):
            return True

        # 2) Fall back to plain text message
        text_payload = {
            "msg_type": "text",
            "content": {
                "text": content
            }
        }

        return _post_payload(text_payload)

    def send_to_email(
        self, content: str, subject: Optional[str] = None, receivers: Optional[List[str]] = None
    ) -> bool:
        """
        Send email via SMTP (auto-detect SMTP server)

        Args:
            content: Email content (supports Markdown, will be converted to HTML)
            subject: Email subject (optional, auto-generated by default)
            receivers: Recipient list (optional, uses configured receivers by default)

        Returns:
            Whether sending was successful
        """
        if not self._is_email_configured():
            logger.warning("Email configuration incomplete, skipping push")
            return False
        
        sender = self._email_config['sender']
        password = self._email_config['password']
        receivers = receivers or self._email_config['receivers']
        
        try:
            # Generate subject
            if subject is None:
                date_str = datetime.now().strftime('%Y-%m-%d')
                subject = f"Stock Smart Analysis Report - {date_str}"

            # Convert Markdown to simple HTML
            html_content = self._markdown_to_html(content)

            # Build email
            msg = MIMEMultipart('alternative')
            msg['Subject'] = Header(subject, 'utf-8')
            msg['From'] = formataddr((self._email_config.get('sender_name', 'Stock Analysis Assistant'), sender))
            msg['To'] = ', '.join(receivers)

            # Add both plain text and HTML versions
            text_part = MIMEText(content, 'plain', 'utf-8')
            html_part = MIMEText(html_content, 'html', 'utf-8')
            msg.attach(text_part)
            msg.attach(html_part)

            # Auto-detect SMTP config
            domain = sender.split('@')[-1].lower()
            smtp_config = SMTP_CONFIGS.get(domain)

            if smtp_config:
                smtp_server = smtp_config['server']
                smtp_port = smtp_config['port']
                use_ssl = smtp_config['ssl']
                logger.info(f"Auto-detected email type: {domain} -> {smtp_server}:{smtp_port}")
            else:
                # Unknown email provider, try generic config
                smtp_server = f"smtp.{domain}"
                smtp_port = 465
                use_ssl = True
                logger.warning(f"Unknown email type {domain}, trying generic config: {smtp_server}:{smtp_port}")

            # Choose connection method based on config
            if use_ssl:
                # SSL connection (port 465)
                server = smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=30)
            else:
                # TLS connection (port 587)
                server = smtplib.SMTP(smtp_server, smtp_port, timeout=30)
                server.starttls()
            
            server.login(sender, password)
            server.send_message(msg)
            server.quit()
            
            logger.info(f"Email sent successfully, recipients: {receivers}")
            return True

        except smtplib.SMTPAuthenticationError:
            logger.error("Email send failed: authentication error, check email address and authorization code")
            return False
        except smtplib.SMTPConnectError as e:
            logger.error(f"Email send failed: cannot connect to SMTP server - {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False

    def _send_email_with_inline_image(
        self, image_bytes: bytes, receivers: Optional[List[str]] = None
    ) -> bool:
        """Send email with inline image attachment (Issue #289)."""
        if not self._is_email_configured():
            return False
        sender = self._email_config['sender']
        password = self._email_config['password']
        receivers = receivers or self._email_config['receivers']
        try:
            date_str = datetime.now().strftime('%Y-%m-%d')
            subject = f"Stock Smart Analysis Report - {date_str}"
            msg = MIMEMultipart('related')
            msg['Subject'] = Header(subject, 'utf-8')
            msg['From'] = formataddr(
                (self._email_config.get('sender_name', 'Stock Analysis Assistant'), sender)
            )
            msg['To'] = ', '.join(receivers)

            alt = MIMEMultipart('alternative')
            alt.attach(MIMEText('Report generated, see image below.', 'plain', 'utf-8'))
            html_body = (
                '<p>Report generated, see image below (click to enlarge):</p>'
                '<p><img src="cid:report-image" alt="Stock Analysis Report" style="max-width:100%%;" /></p>'
            )
            alt.attach(MIMEText(html_body, 'html', 'utf-8'))
            msg.attach(alt)

            img_part = MIMEImage(image_bytes, _subtype='png')
            img_part.add_header('Content-Disposition', 'inline', filename='report.png')
            img_part.add_header('Content-ID', '<report-image>')
            msg.attach(img_part)

            domain = sender.split('@')[-1].lower()
            smtp_config = SMTP_CONFIGS.get(domain)
            if smtp_config:
                smtp_server, smtp_port = smtp_config['server'], smtp_config['port']
                use_ssl = smtp_config['ssl']
            else:
                smtp_server, smtp_port = f"smtp.{domain}", 465
                use_ssl = True

            if use_ssl:
                server = smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=30)
            else:
                server = smtplib.SMTP(smtp_server, smtp_port, timeout=30)
                server.starttls()
            server.login(sender, password)
            server.send_message(msg)
            server.quit()
            logger.info("Email (inline image) sent successfully, recipients: %s", receivers)
            return True
        except Exception as e:
            logger.error("Email (inline image) send failed: %s", e)
            return False

    def _markdown_to_html(self, markdown_text: str) -> str:
        """
        Convert Markdown to HTML for email, with tables and compact layout.

        Delegates to formatters.markdown_to_html_document for shared logic.
        """
        return markdown_to_html_document(markdown_text)
    
    def send_to_telegram(self, content: str) -> bool:
        """
        Push message to Telegram bot.

        Telegram Bot API format:
        POST https://api.telegram.org/bot<token>/sendMessage

        Args:
            content: Message content (Markdown format)

        Returns:
            Whether sending was successful
        """
        if not self._is_telegram_configured():
            logger.warning("Telegram configuration incomplete, skipping push")
            return False
        
        bot_token = self._telegram_config['bot_token']
        chat_id = self._telegram_config['chat_id']
        message_thread_id = self._telegram_config.get('message_thread_id')
        
        try:
            # Telegram API endpoint
            api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            
            # Telegram message max length 4096 chars
            max_length = 4096

            if len(content) <= max_length:
                # Single message send
                return self._send_telegram_message(api_url, chat_id, content, message_thread_id)
            else:
                # Chunked send for long messages
                return self._send_telegram_chunked(api_url, chat_id, content, max_length, message_thread_id)

        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return False
    
    def _send_telegram_message(self, api_url: str, chat_id: str, text: str, message_thread_id: Optional[str] = None) -> bool:
        """Send a single Telegram message with exponential backoff retry (Fixes #287)"""
        # Convert Markdown to Telegram-compatible format
        telegram_text = self._convert_to_telegram_markdown(text)
        
        payload = {
            "chat_id": chat_id,
            "text": telegram_text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True
        }

        if message_thread_id:
            payload['message_thread_id'] = message_thread_id

        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                response = requests.post(api_url, json=payload, timeout=10)
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                if attempt < max_retries:
                    delay = 2 ** attempt  # 2s, 4s
                    logger.warning(f"Telegram request failed (attempt {attempt}/{max_retries}): {e}, "
                                   f"retrying in {delay}s...")
                    time.sleep(delay)
                    continue
                else:
                    logger.error(f"Telegram request failed after {max_retries} attempts: {e}")
                    return False
        
            if response.status_code == 200:
                result = response.json()
                if result.get('ok'):
                    logger.info("Telegram message sent successfully")
                    return True
                else:
                    error_desc = result.get('description', 'Unknown error')
                    logger.error(f"Telegram returned error: {error_desc}")
                    
                    # If Markdown parsing failed, fall back to plain text
                    if 'parse' in error_desc.lower() or 'markdown' in error_desc.lower():
                        logger.info("Retrying with plain text format...")
                        plain_payload = dict(payload)
                        plain_payload.pop('parse_mode', None)
                        plain_payload['text'] = text  # Use original text
                        
                        try:
                            response = requests.post(api_url, json=plain_payload, timeout=10)
                            if response.status_code == 200 and response.json().get('ok'):
                                logger.info("Telegram message sent successfully (plain text)")
                                return True
                        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                            logger.error(f"Telegram plain-text fallback failed: {e}")
                    
                    return False
            elif response.status_code == 429:
                # Rate limited — respect Retry-After header
                retry_after = int(response.headers.get('Retry-After', 2 ** attempt))
                if attempt < max_retries:
                    logger.warning(f"Telegram rate limited, retrying in {retry_after}s "
                                   f"(attempt {attempt}/{max_retries})...")
                    time.sleep(retry_after)
                    continue
                else:
                    logger.error(f"Telegram rate limited after {max_retries} attempts")
                    return False
            else:
                if attempt < max_retries and response.status_code >= 500:
                    delay = 2 ** attempt
                    logger.warning(f"Telegram server error HTTP {response.status_code} "
                                   f"(attempt {attempt}/{max_retries}), retrying in {delay}s...")
                    time.sleep(delay)
                    continue
                logger.error(f"Telegram request failed: HTTP {response.status_code}")
                logger.error(f"Response content: {response.text}")
                return False

        return False
    
    def _send_telegram_chunked(self, api_url: str, chat_id: str, content: str, max_length: int, message_thread_id: Optional[str] = None) -> bool:
        """Send long Telegram messages in chunks"""
        # Split by paragraphs
        sections = content.split("\n---\n")
        
        current_chunk = []
        current_length = 0
        all_success = True
        chunk_index = 1
        
        for section in sections:
            section_length = len(section) + 5  # +5 for "\n---\n"
            
            if current_length + section_length > max_length:
                # Send current chunk
                if current_chunk:
                    chunk_content = "\n---\n".join(current_chunk)
                    logger.info(f"Sending Telegram message chunk {chunk_index}...")
                    if not self._send_telegram_message(api_url, chat_id, chunk_content, message_thread_id):
                        all_success = False
                    chunk_index += 1
                
                # Reset
                current_chunk = [section]
                current_length = section_length
            else:
                current_chunk.append(section)
                current_length += section_length
        
        # Send last chunk
        if current_chunk:
            chunk_content = "\n---\n".join(current_chunk)
            logger.info(f"Sending Telegram message chunk {chunk_index}...")
            if not self._send_telegram_message(api_url, chat_id, chunk_content, message_thread_id):
                all_success = False
                
        return all_success

    def _send_telegram_photo(self, image_bytes: bytes) -> bool:
        """Send image via Telegram sendPhoto API (Issue #289)."""
        if not self._is_telegram_configured():
            return False
        bot_token = self._telegram_config['bot_token']
        chat_id = self._telegram_config['chat_id']
        message_thread_id = self._telegram_config.get('message_thread_id')
        api_url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
        try:
            data = {"chat_id": chat_id}
            if message_thread_id:
                data['message_thread_id'] = message_thread_id
            files = {"photo": ("report.png", image_bytes, "image/png")}
            response = requests.post(api_url, data=data, files=files, timeout=30)
            if response.status_code == 200 and response.json().get('ok'):
                logger.info("Telegram photo sent successfully")
                return True
            logger.error("Telegram photo send failed: %s", response.text[:200])
            return False
        except Exception as e:
            logger.error("Telegram photo send error: %s", e)
            return False

    def _convert_to_telegram_markdown(self, text: str) -> str:
        """
        Convert standard Markdown to Telegram-compatible format.

        Telegram Markdown limitations:
        - Does not support # headings
        - Uses *bold* instead of **bold**
        - Uses _italic_
        """
        result = text

        # Remove # heading markers (Telegram doesn't support them)
        result = re.sub(r'^#{1,6}\s+', '', result, flags=re.MULTILINE)

        # Convert **bold** to *bold*
        result = re.sub(r'\*\*(.+?)\*\*', r'*\1*', result)

        # Escape special characters (required for Telegram Markdown)
        # Note: do not escape * _ ` which are used for formatting
        for char in ['[', ']', '(', ')']:
            result = result.replace(char, f'\\{char}')
        
        return result
    
    def send_to_pushover(self, content: str, title: Optional[str] = None) -> bool:
        """
        Push message to Pushover

        Pushover API format:
        POST https://api.pushover.net/1/messages.json
        {
            "token": "App API Token",
            "user": "User Key",
            "message": "Message content",
            "title": "Title (optional)"
        }

        Pushover features:
        - Supports iOS/Android/Desktop multi-platform push
        - Message limit 1024 characters
        - Supports priority settings
        - Supports HTML format

        Args:
            content: Message content (Markdown format, will be converted to plain text)
            title: Message title (optional, defaults to "Stock Analysis Report")

        Returns:
            Whether sending was successful
        """
        if not self._is_pushover_configured():
            logger.warning("Pushover configuration incomplete, skipping push")
            return False
        
        user_key = self._pushover_config['user_key']
        api_token = self._pushover_config['api_token']
        
        # Pushover API endpoint
        api_url = "https://api.pushover.net/1/messages.json"

        # Handle message title
        if title is None:
            date_str = datetime.now().strftime('%Y-%m-%d')
            title = f"Stock Analysis Report - {date_str}"

        # Pushover message limit 1024 characters
        max_length = 1024

        # Convert Markdown to plain text (Pushover supports HTML, but plain text is more universal)
        plain_content = self._markdown_to_plain_text(content)

        if len(plain_content) <= max_length:
            # Single message send
            return self._send_pushover_message(api_url, user_key, api_token, plain_content, title)
        else:
            # Chunked send for long messages
            return self._send_pushover_chunked(api_url, user_key, api_token, plain_content, title, max_length)
    
    def _markdown_to_plain_text(self, markdown_text: str) -> str:
        """
        Convert Markdown to plain text

        Removes Markdown formatting markers while preserving readability
        """
        text = markdown_text

        # Remove heading markers # ## ###
        text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)

        # Remove bold **text** -> text
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)

        # Remove italic *text* -> text
        text = re.sub(r'\*(.+?)\*', r'\1', text)

        # Remove blockquote > text -> text
        text = re.sub(r'^>\s+', '', text, flags=re.MULTILINE)

        # Remove list markers - item -> item
        text = re.sub(r'^[-*]\s+', '', text, flags=re.MULTILINE)

        # Remove horizontal rules ---
        text = re.sub(r'^---+$', '', text, flags=re.MULTILINE)

        # Remove table syntax |---|---|
        text = re.sub(r'\|[-:]+\|[-:|\s]+\|', '', text)
        text = re.sub(r'^\|(.+)\|$', r'\1', text, flags=re.MULTILINE)

        # Clean up excessive blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text.strip()
    
    def _send_pushover_message(
        self, 
        api_url: str, 
        user_key: str, 
        api_token: str, 
        message: str, 
        title: str,
        priority: int = 0
    ) -> bool:
        """
        Send a single Pushover message

        Args:
            api_url: Pushover API endpoint
            user_key: User Key
            api_token: App API Token
            message: Message content
            title: Message title
            priority: Priority (-2 ~ 2, default 0)
        """
        try:
            payload = {
                "token": api_token,
                "user": user_key,
                "message": message,
                "title": title,
                "priority": priority,
            }
            
            response = requests.post(api_url, data=payload, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('status') == 1:
                    logger.info("Pushover message sent successfully")
                    return True
                else:
                    errors = result.get('errors', ['Unknown error'])
                    logger.error(f"Pushover returned error: {errors}")
                    return False
            else:
                logger.error(f"Pushover request failed: HTTP {response.status_code}")
                logger.debug(f"Response content: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Failed to send Pushover message: {e}")
            return False
    
    def _send_pushover_chunked(
        self, 
        api_url: str, 
        user_key: str, 
        api_token: str, 
        content: str, 
        title: str,
        max_length: int
    ) -> bool:
        """
        Send long Pushover messages in chunks

        Split by paragraphs, ensuring each chunk does not exceed max length
        """
        import time

        # Split by paragraphs (separator line or double newline)
        if "────────" in content:
            sections = content.split("────────")
            separator = "────────"
        else:
            sections = content.split("\n\n")
            separator = "\n\n"
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for section in sections:
            # Calculate actual length after adding this section
            # join() only places separator between elements, not after each one
            # So: first element doesn't need separator, subsequent elements need one separator to join
            if current_chunk:
                # Already has elements, adding new element needs: current length + separator + new section
                new_length = current_length + len(separator) + len(section)
            else:
                # First element, no separator needed
                new_length = len(section)
            
            if new_length > max_length:
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                current_chunk = [section]
                current_length = len(section)
            else:
                current_chunk.append(section)
                current_length = new_length
        
        if current_chunk:
            chunks.append(separator.join(current_chunk))
        
        total_chunks = len(chunks)
        success_count = 0
        
        logger.info(f"Pushover chunked send: {total_chunks} chunks total")

        for i, chunk in enumerate(chunks):
            # Add page marker to title
            chunk_title = f"{title} ({i+1}/{total_chunks})" if total_chunks > 1 else title

            if self._send_pushover_message(api_url, user_key, api_token, chunk, chunk_title):
                success_count += 1
                logger.info(f"Pushover chunk {i+1}/{total_chunks} sent successfully")
            else:
                logger.error(f"Pushover chunk {i+1}/{total_chunks} send failed")

            # Interval between chunks to avoid rate limiting
            if i < total_chunks - 1:
                time.sleep(1)
        
        return success_count == total_chunks
    
    def send_to_custom(self, content: str) -> bool:
        """
        Push message to custom Webhook

        Supports any Webhook endpoint accepting POST JSON
        Default format: {"text": "message content", "content": "message content"}

        Applicable to:
        - DingTalk bot
        - Discord Webhook
        - Slack Incoming Webhook
        - Self-hosted notification service
        - Other services supporting POST JSON

        Args:
            content: Message content (Markdown format)

        Returns:
            Whether at least one Webhook sent successfully
        """
        if not self._custom_webhook_urls:
            logger.warning("Custom Webhook not configured, skipping push")
            return False
        
        success_count = 0
        
        for i, url in enumerate(self._custom_webhook_urls):
            try:
                # Generic JSON format, compatible with most Webhooks
                # DingTalk format: {"msgtype": "text", "text": {"content": "xxx"}}
                # Slack format: {"text": "xxx"}
                # Discord format: {"content": "xxx"}

                # DingTalk bot has body byte limit (~20000 bytes), long messages need chunked send
                if self._is_dingtalk_webhook(url):
                    if self._send_dingtalk_chunked(url, content, max_bytes=20000):
                        logger.info(f"Custom Webhook {i+1} (DingTalk) push successful")
                        success_count += 1
                    else:
                        logger.error(f"Custom Webhook {i+1} (DingTalk) push failed")
                    continue

                # Other Webhooks: single send
                payload = self._build_custom_webhook_payload(url, content)
                if self._post_custom_webhook(url, payload, timeout=30):
                    logger.info(f"Custom Webhook {i+1} push successful")
                    success_count += 1
                else:
                    logger.error(f"Custom Webhook {i+1} push failed")

            except Exception as e:
                logger.error(f"Custom Webhook {i+1} push error: {e}")

        logger.info(f"Custom Webhook push complete: succeeded {success_count}/{len(self._custom_webhook_urls)}")
        return success_count > 0

    @staticmethod
    def _is_dingtalk_webhook(url: str) -> bool:
        url_lower = (url or "").lower()
        return 'dingtalk' in url_lower or 'oapi.dingtalk.com' in url_lower

    @staticmethod
    def _is_discord_webhook(url: str) -> bool:
        url_lower = (url or "").lower()
        return (
            'discord.com/api/webhooks' in url_lower
            or 'discordapp.com/api/webhooks' in url_lower
        )

    def _send_custom_webhook_image(
        self, image_bytes: bytes, fallback_content: str = ""
    ) -> bool:
        """Send image to Custom Webhooks; Discord supports file attachment (Issue #289)."""
        if not self._custom_webhook_urls:
            return False
        success_count = 0
        for i, url in enumerate(self._custom_webhook_urls):
            try:
                if self._is_discord_webhook(url):
                    files = {"file": ("report.png", image_bytes, "image/png")}
                    data = {"content": "Stock Smart Analysis Report"}
                    headers = {"User-Agent": "StockAnalysis/1.0"}
                    if self._custom_webhook_bearer_token:
                        headers["Authorization"] = (
                            f"Bearer {self._custom_webhook_bearer_token}"
                        )
                    response = requests.post(
                        url, data=data, files=files, headers=headers, timeout=30,
                        verify=self._webhook_verify_ssl
                    )
                    if response.status_code in (200, 204):
                        logger.info("Custom Webhook %d (Discord image) push successful", i + 1)
                        success_count += 1
                    else:
                        logger.error(
                            "Custom Webhook %d (Discord image) push failed: HTTP %s",
                            i + 1, response.status_code,
                        )
                else:
                    if fallback_content:
                        payload = self._build_custom_webhook_payload(url, fallback_content)
                        if self._post_custom_webhook(url, payload, timeout=30):
                            logger.info(
                                "Custom Webhook %d (image not supported, fallback to text) push successful", i + 1
                            )
                            success_count += 1
                    else:
                        logger.warning(
                            "Custom Webhook %d does not support images and no fallback content, skipping", i + 1
                        )
            except Exception as e:
                logger.error("Custom Webhook %d image push error: %s", i + 1, e)
        return success_count > 0

    def _post_custom_webhook(self, url: str, payload: dict, timeout: int = 30) -> bool:
        headers = {
            'Content-Type': 'application/json; charset=utf-8',
            'User-Agent': 'StockAnalysis/1.0',
        }
        # Support Bearer Token authentication (#51)
        if self._custom_webhook_bearer_token:
            headers['Authorization'] = f'Bearer {self._custom_webhook_bearer_token}'
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        response = requests.post(url, data=body, headers=headers, timeout=timeout, verify=self._webhook_verify_ssl)
        if response.status_code == 200:
            return True
        logger.error(f"Custom Webhook push failed: HTTP {response.status_code}")
        logger.debug(f"Response content: {response.text[:200]}")
        return False

    def _chunk_markdown_by_bytes(self, content: str, max_bytes: int) -> List[str]:
        def get_bytes(s: str) -> int:
            return len(s.encode('utf-8'))

        def split_by_bytes(text: str, limit: int) -> List[str]:
            parts: List[str] = []
            remaining = text
            while remaining:
                part = self._truncate_to_bytes(remaining, limit)
                if not part:
                    break
                parts.append(part)
                remaining = remaining[len(part):]
            return parts

        # Prefer splitting by separator lines/headings for natural pagination
        if "\n---\n" in content:
            sections = content.split("\n---\n")
            separator = "\n---\n"
        elif "\n### " in content:
            parts = content.split("\n### ")
            sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
            separator = "\n"
        else:
            # fallback: join by lines
            sections = content.split("\n")
            separator = "\n"

        chunks: List[str] = []
        current_chunk: List[str] = []
        current_bytes = 0
        sep_bytes = get_bytes(separator)

        for section in sections:
            section_bytes = get_bytes(section)
            extra = sep_bytes if current_chunk else 0

            # Single section too long: truncate
            if section_bytes + extra > max_bytes:
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                    current_chunk = []
                    current_bytes = 0

                # Cannot split structurally, force split by bytes to avoid losing entire section
                for part in split_by_bytes(section, max(200, max_bytes - 200)):
                    chunks.append(part)
                continue

            if current_bytes + section_bytes + extra > max_bytes:
                chunks.append(separator.join(current_chunk))
                current_chunk = [section]
                current_bytes = section_bytes
            else:
                if current_chunk:
                    current_bytes += sep_bytes
                current_chunk.append(section)
                current_bytes += section_bytes

        if current_chunk:
            chunks.append(separator.join(current_chunk))

        # Remove empty chunks
        return [c for c in (c.strip() for c in chunks) if c]

    def _send_dingtalk_chunked(self, url: str, content: str, max_bytes: int = 20000) -> bool:
        import time as _time

        # Reserve space for payload overhead to avoid body exceeding limit
        budget = max(1000, max_bytes - 1500)
        chunks = self._chunk_markdown_by_bytes(content, budget)
        if not chunks:
            return False

        total = len(chunks)
        ok = 0

        for idx, chunk in enumerate(chunks):
            marker = f"\n\n📄 *({idx+1}/{total})*" if total > 1 else ""
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": "Stock Analysis Report",
                    "text": chunk + marker,
                },
            }

            # If still over limit (extreme case), hard truncate by bytes again
            body_bytes = len(json.dumps(payload, ensure_ascii=False).encode('utf-8'))
            if body_bytes > max_bytes:
                hard_budget = max(200, budget - (body_bytes - max_bytes) - 200)
                payload["markdown"]["text"] = self._truncate_to_bytes(payload["markdown"]["text"], hard_budget)

            if self._post_custom_webhook(url, payload, timeout=30):
                ok += 1
            else:
                logger.error(f"DingTalk chunked send failed: chunk {idx+1}/{total}")

            if idx < total - 1:
                _time.sleep(1)

        return ok == total
    
    def _build_custom_webhook_payload(self, url: str, content: str) -> dict:
        """
        Build webhook payload based on URL

        Auto-detect common services and use corresponding format
        """
        url_lower = url.lower()

        # DingTalk bot
        if 'dingtalk' in url_lower or 'oapi.dingtalk.com' in url_lower:
            return {
                "msgtype": "markdown",
                "markdown": {
                    "title": "Stock Analysis Report",
                    "text": content
                }
            }
        
        # Discord Webhook
        if 'discord.com/api/webhooks' in url_lower or 'discordapp.com/api/webhooks' in url_lower:
            # Discord limits 2000 characters
            truncated = content[:1900] + "..." if len(content) > 1900 else content
            return {
                "content": truncated
            }
        
        # Slack Incoming Webhook
        if 'hooks.slack.com' in url_lower:
            return {
                "text": content,
                "mrkdwn": True
            }
        
        # Bark (iOS push)
        if 'api.day.app' in url_lower:
            return {
                "title": "Stock Analysis Report",
                "body": content[:4000],  # Bark limit
                "group": "stock"
            }
        
        # Generic format (compatible with most services)
        return {
            "text": content,
            "content": content,
            "message": content,
            "body": content
        }

    def _send_via_source_context(self, content: str) -> bool:
        """
        Send a report using message context (e.g. DingTalk/Feishu conversation)

        Primarily used for tasks triggered from bot Stream mode, ensuring results
        return to the triggering conversation.
        """
        success = False

        # Try DingTalk conversation
        session_webhook = self._extract_dingtalk_session_webhook()
        if session_webhook:
            try:
                if self._send_dingtalk_chunked(session_webhook, content, max_bytes=20000):
                    logger.info("Report pushed via DingTalk conversation (Stream)")
                    success = True
                else:
                    logger.error("DingTalk conversation (Stream) push failed")
            except Exception as e:
                logger.error(f"DingTalk conversation (Stream) push error: {e}")

        # Try Feishu conversation
        feishu_info = self._extract_feishu_reply_info()
        if feishu_info:
            try:
                if self._send_feishu_stream_reply(feishu_info["chat_id"], content):
                    logger.info("Report pushed via Feishu conversation (Stream)")
                    success = True
                else:
                    logger.error("Feishu conversation (Stream) push failed")
            except Exception as e:
                logger.error(f"Feishu conversation (Stream) push error: {e}")

        return success

    def _send_feishu_stream_reply(self, chat_id: str, content: str) -> bool:
        """
        Send message to specified conversation via Feishu Stream mode

        Args:
            chat_id: Feishu conversation ID
            content: Message content

        Returns:
            Whether sending was successful
        """
        try:
            from bot.platforms.feishu_stream import FeishuReplyClient, FEISHU_SDK_AVAILABLE
            if not FEISHU_SDK_AVAILABLE:
                logger.warning("Feishu SDK not available, cannot send Stream reply")
                return False
            
            from src.config import get_config
            config = get_config()
            
            app_id = getattr(config, 'feishu_app_id', None)
            app_secret = getattr(config, 'feishu_app_secret', None)
            
            if not app_id or not app_secret:
                logger.warning("Feishu APP_ID or APP_SECRET not configured")
                return False

            # Create reply client
            reply_client = FeishuReplyClient(app_id, app_secret)
            
            # Feishu text messages have length limits, need chunked send
            max_bytes = getattr(config, 'feishu_max_bytes', 20000)
            content_bytes = len(content.encode('utf-8'))
            
            if content_bytes > max_bytes:
                return self._send_feishu_stream_chunked(reply_client, chat_id, content, max_bytes)
            
            return reply_client.send_to_chat(chat_id, content)
            
        except ImportError as e:
            logger.error(f"Failed to import Feishu Stream module: {e}")
            return False
        except Exception as e:
            logger.error(f"Feishu Stream reply error: {e}")
            return False

    def _send_feishu_stream_chunked(
        self, 
        reply_client, 
        chat_id: str, 
        content: str, 
        max_bytes: int
    ) -> bool:
        """
        Send long messages to Feishu in chunks (Stream mode)

        Args:
            reply_client: FeishuReplyClient instance
            chat_id: Feishu conversation ID
            content: Full message content
            max_bytes: Max bytes per message

        Returns:
            Whether all chunks sent successfully
        """
        import time
        
        def get_bytes(s: str) -> int:
            return len(s.encode('utf-8'))
        
        # Split by paragraphs or separator lines
        if "\n---\n" in content:
            sections = content.split("\n---\n")
            separator = "\n---\n"
        elif "\n### " in content:
            parts = content.split("\n### ")
            sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
            separator = "\n"
        else:
            # Split by lines
            sections = content.split("\n")
            separator = "\n"
        
        chunks = []
        current_chunk = []
        current_bytes = 0
        separator_bytes = get_bytes(separator)
        
        for section in sections:
            section_bytes = get_bytes(section) + separator_bytes
            
            if current_bytes + section_bytes > max_bytes:
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                current_chunk = [section]
                current_bytes = section_bytes
            else:
                current_chunk.append(section)
                current_bytes += section_bytes
        
        if current_chunk:
            chunks.append(separator.join(current_chunk))
        
        # Send each chunk
        success = True
        for i, chunk in enumerate(chunks):
            if i > 0:
                time.sleep(0.5)  # Avoid requests too fast
            
            if not reply_client.send_to_chat(chat_id, chunk):
                success = False
                logger.error(f"Feishu Stream chunk {i+1}/{len(chunks)} send failed")
        
        return success
    
    def send_to_pushplus(self, content: str, title: Optional[str] = None) -> bool:
        """
        Push message to PushPlus

        PushPlus API format:
        POST http://www.pushplus.plus/send
        {
            "token": "User token",
            "title": "Message title",
            "content": "Message content",
            "template": "html/txt/json/markdown"
        }

        PushPlus features:
        - Domestic push service with generous free quota
        - Supports WeChat Official Account push
        - Supports multiple message formats

        Args:
            content: Message content (Markdown format)
            title: Message title (optional)

        Returns:
            Whether sending was successful
        """
        if not self._pushplus_token:
            logger.warning("PushPlus Token not configured, skipping push")
            return False

        # PushPlus API endpoint
        api_url = "http://www.pushplus.plus/send"

        # Handle message title
        if title is None:
            date_str = datetime.now().strftime('%Y-%m-%d')
            title = f"Stock Analysis Report - {date_str}"

        try:
            payload = {
                "token": self._pushplus_token,
                "title": title,
                "content": content,
                "template": "markdown"  # Use Markdown format
            }

            # Group push (push to all group members when PUSHPLUS_TOPIC is configured)
            if self._pushplus_topic:
                payload["topic"] = self._pushplus_topic

            response = requests.post(api_url, json=payload, timeout=10)

            if response.status_code == 200:
                result = response.json()
                if result.get('code') == 200:
                    logger.info("PushPlus message sent successfully")
                    return True
                else:
                    error_msg = result.get('msg', 'Unknown error')
                    logger.error(f"PushPlus returned error: {error_msg}")
                    return False
            else:
                logger.error(f"PushPlus request failed: HTTP {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Failed to send PushPlus message: {e}")
            return False

    def send_to_serverchan3(self, content: str, title: Optional[str] = None) -> bool:
        """
        Push message to ServerChan3

        ServerChan3 API format:
        POST https://sctapi.ftqq.com/{sendkey}.send
        or
        POST https://{num}.push.ft07.com/send/{sendkey}.send
        {
            "title": "Message title",
            "desp": "Message content",
            "options": {}
        }

        ServerChan3 features:
        - Domestic push service, supports multiple native push channels with no background required
        - Simple and easy-to-use API interface

        Args:
            content: Message content (Markdown format)
            title: Message title (optional)

        Returns:
            Whether sending was successful
        """
        if not self._serverchan3_sendkey:
            logger.warning("ServerChan3 SendKey not configured, skipping push")
            return False

        # Handle message title
        if title is None:
            date_str = datetime.now().strftime('%Y-%m-%d')
            title = f"Stock Analysis Report - {date_str}"

        try:
            # Build URL based on sendkey format
            sendkey = self._serverchan3_sendkey
            if sendkey.startswith('sctp'):
                match = re.match(r'sctp(\d+)t', sendkey)
                if match:
                    num = match.group(1)
                    url = f"https://{num}.push.ft07.com/send/{sendkey}.send"
                else:
                    logger.error("Invalid sendkey format for sctp")
                    return False
            else:
                url = f"https://sctapi.ftqq.com/{sendkey}.send"

            # Build request parameters
            params = {
                'title': title,
                'desp': content,
                'options': {}
            }

            # Send request
            headers = {
                'Content-Type': 'application/json;charset=utf-8'
            }
            response = requests.post(url, json=params, headers=headers, timeout=10)

            if response.status_code == 200:
                result = response.json()
                logger.info(f"ServerChan3 message sent successfully: {result}")
                return True
            else:
                logger.error(f"ServerChan3 request failed: HTTP {response.status_code}")
                logger.error(f"Response content: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Failed to send ServerChan3 message: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return False


   
    def send_to_discord(self, content: str) -> bool:
        """
        Push message to Discord (supports Webhook and Bot API)

        Args:
            content: Markdown format message content

        Returns:
            Whether sending was successful
        """
        # Split content to avoid exceeding Discord's single message limit
        try:
            chunks = chunk_content_by_max_words(content, self._discord_max_words)
        except ValueError as e:
            logger.error(f"Failed to split Discord message: {e}, trying to send as single message.")
            chunks = [content]

        # Prefer Webhook (simpler config, lower permissions)
        if self._discord_config['webhook_url']:
            return all(self._send_discord_webhook(chunk) for chunk in chunks)

        # Otherwise use Bot API (higher permissions, requires channel_id)
        if self._discord_config['bot_token'] and self._discord_config['channel_id']:
            return all(self._send_discord_bot(chunk) for chunk in chunks)

        logger.warning("Discord configuration incomplete, skipping push")
        return False


    def send_to_astrbot(self, content: str) -> bool:
        """
        Push message to AstrBot (via adapter support)

        Args:
            content: Markdown format message content

        Returns:
            Whether sending was successful
        """
        if self._astrbot_config['astrbot_url']:
            return self._send_astrbot(content)

        logger.warning("AstrBot configuration incomplete, skipping push")
        return False
    
    def _send_discord_webhook(self, content: str) -> bool:
        """
        Send message to Discord using Webhook

        Discord Webhook supports Markdown format

        Args:
            content: Markdown format message content

        Returns:
            Whether sending was successful
        """
        try:
            payload = {
                'content': content,
                'username': 'A-Share Analysis Bot',
                'avatar_url': 'https://picsum.photos/200'
            }
            
            response = requests.post(
                self._discord_config['webhook_url'],
                json=payload,
                timeout=10,
                verify=self._webhook_verify_ssl
            )
            
            if response.status_code in [200, 204]:
                logger.info("Discord Webhook message sent successfully")
                return True
            else:
                logger.error(f"Discord Webhook send failed: {response.status_code} {response.text}")
                return False
        except Exception as e:
            logger.error(f"Discord Webhook send error: {e}")
            return False
    
    def _send_discord_bot(self, content: str) -> bool:
        """
        Send message to Discord using Bot API

        Args:
            content: Markdown format message content

        Returns:
            Whether sending was successful
        """
        try:
            headers = {
                'Authorization': f'Bot {self._discord_config["bot_token"]}',
                'Content-Type': 'application/json'
            }
            
            payload = {
                'content': content
            }
            
            url = f'https://discord.com/api/v10/channels/{self._discord_config["channel_id"]}/messages'
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code == 200:
                logger.info("Discord Bot message sent successfully")
                return True
            else:
                logger.error(f"Discord Bot send failed: {response.status_code} {response.text}")
                return False
        except Exception as e:
            logger.error(f"Discord Bot send error: {e}")
            return False

    def _send_astrbot(self, content: str) -> bool:
        import time
        """
        Send message to AstrBot using Bot API

        Args:
            content: Markdown format message content

        Returns:
            Whether sending was successful
        """

        html_content = self._markdown_to_html(content)

        try:
            payload = {
                'content': html_content
            }
            signature =  ""
            timestamp = str(int(time.time()))
            if self._astrbot_config['astrbot_token']:
                """Calculate request signature"""
                payload_json = json.dumps(payload, sort_keys=True)
                sign_data = f"{timestamp}.{payload_json}".encode('utf-8')
                key = self._astrbot_config['astrbot_token']
                signature = hmac.new(
                    key.encode('utf-8'),
                    sign_data,
                    hashlib.sha256
                ).hexdigest()
            url = self._astrbot_config['astrbot_url']
            response = requests.post(
                url, json=payload, timeout=10,
                headers={
                    "Content-Type": "application/json",
                    "X-Signature": signature,
                    "X-Timestamp": timestamp
                },
                verify=self._webhook_verify_ssl
            )

            if response.status_code == 200:
                logger.info("AstrBot message sent successfully")
                return True
            else:
                logger.error(f"AstrBot send failed: {response.status_code} {response.text}")
                return False
        except Exception as e:
            logger.error(f"AstrBot send error: {e}")
            return False

    def _should_use_image_for_channel(
        self, channel: NotificationChannel, image_bytes: Optional[bytes]
    ) -> bool:
        """
        Decide whether to send as image for the given channel (Issue #289).

        Fallback rules (send as Markdown text instead of image):
        - image_bytes is None: conversion failed / imgkit not installed / content over max_chars
        - WeChat: image exceeds ~2MB limit
        """
        if channel.value not in self._markdown_to_image_channels or image_bytes is None:
            return False
        if channel == NotificationChannel.WECHAT and len(image_bytes) > WECHAT_IMAGE_MAX_BYTES:
            logger.warning(
                "WeChat Work image exceeds limit (%d bytes), falling back to Markdown text send",
                len(image_bytes),
            )
            return False
        return True

    def send(
        self,
        content: str,
        email_stock_codes: Optional[List[str]] = None,
        email_send_to_all: bool = False
    ) -> bool:
        """
        Unified send interface - send to all configured channels

        Iterates through all configured channels and sends messages one by one

        Fallback rules (Markdown-to-image, Issue #289):
        - When image_bytes is None (conversion failed / imgkit not installed /
          content over max_chars): all channels configured for image will send
          as Markdown text instead.
        - When WeChat image exceeds ~2MB: that channel falls back to Markdown text.

        Args:
            content: Message content (Markdown format)
            email_stock_codes: Stock code list (optional, for routing to corresponding group email, Issue #268)
            email_send_to_all: Whether email goes to all configured addresses (for market review etc. with no stock ownership)

        Returns:
            Whether at least one channel sent successfully
        """
        context_success = self.send_to_context(content)

        if not self._available_channels:
            if context_success:
                logger.info("Push completed via message context channel (no other notification channels)")
                return True
            logger.warning("Notification service unavailable, skipping push")
            return False

        # Markdown to image (Issue #289): convert once if any channel needs it.
        # Per-channel decision via _should_use_image_for_channel (see send() docstring for fallback rules).
        image_bytes = None
        channels_needing_image = {
            ch for ch in self._available_channels
            if ch.value in self._markdown_to_image_channels
        }
        if channels_needing_image:
            from src.md2img import markdown_to_image
            image_bytes = markdown_to_image(
                content, max_chars=self._markdown_to_image_max_chars
            )
            if image_bytes:
                logger.info("Markdown converted to image, will send image to %s",
                            [ch.value for ch in channels_needing_image])
            elif channels_needing_image:
                logger.warning("Markdown to image conversion failed, falling back to text send")

        channel_names = self.get_channel_names()
        logger.info(f"Sending notifications to {len(self._available_channels)} channels: {channel_names}")

        success_count = 0
        fail_count = 0

        for channel in self._available_channels:
            channel_name = ChannelDetector.get_channel_name(channel)
            use_image = self._should_use_image_for_channel(channel, image_bytes)
            try:
                if channel == NotificationChannel.WECHAT:
                    if use_image:
                        result = self._send_wechat_image(image_bytes)
                    else:
                        result = self.send_to_wechat(content)
                elif channel == NotificationChannel.FEISHU:
                    result = self.send_to_feishu(content)
                elif channel == NotificationChannel.TELEGRAM:
                    if use_image:
                        result = self._send_telegram_photo(image_bytes)
                    else:
                        result = self.send_to_telegram(content)
                elif channel == NotificationChannel.EMAIL:
                    receivers = None
                    if email_send_to_all and self._stock_email_groups:
                        receivers = self.get_all_email_receivers()
                    elif email_stock_codes and self._stock_email_groups:
                        receivers = self.get_receivers_for_stocks(email_stock_codes)
                    if use_image:
                        result = self._send_email_with_inline_image(
                            image_bytes, receivers=receivers
                        )
                    else:
                        result = self.send_to_email(content, receivers=receivers)
                elif channel == NotificationChannel.PUSHOVER:
                    result = self.send_to_pushover(content)
                elif channel == NotificationChannel.PUSHPLUS:
                    result = self.send_to_pushplus(content)
                elif channel == NotificationChannel.SERVERCHAN3:
                    result = self.send_to_serverchan3(content)
                elif channel == NotificationChannel.CUSTOM:
                    if use_image:
                        result = self._send_custom_webhook_image(
                            image_bytes, fallback_content=content
                        )
                    else:
                        result = self.send_to_custom(content)
                elif channel == NotificationChannel.DISCORD:
                    result = self.send_to_discord(content)
                elif channel == NotificationChannel.ASTRBOT:
                    result = self.send_to_astrbot(content)
                else:
                    logger.warning(f"Unsupported notification channel: {channel}")
                    result = False

                if result:
                    success_count += 1
                else:
                    fail_count += 1

            except Exception as e:
                logger.error(f"{channel_name} send failed: {e}")
                fail_count += 1

        logger.info(f"Notification send complete: {success_count} succeeded, {fail_count} failed")
        return success_count > 0 or context_success
    
    def _send_chunked_messages(self, content: str, max_length: int) -> bool:
        """
        Send long messages in chunks

        Split by paragraphs (---), ensuring each chunk does not exceed max length
        """
        # Split by separator lines
        sections = content.split("\n---\n")
        
        current_chunk = []
        current_length = 0
        all_success = True
        chunk_index = 1
        
        for section in sections:
            section_with_divider = section + "\n---\n"
            section_length = len(section_with_divider)
            
            if current_length + section_length > max_length:
                # Send current chunk
                if current_chunk:
                    chunk_content = "\n---\n".join(current_chunk)
                    logger.info(f"Sending message chunk {chunk_index}...")
                    if not self.send(chunk_content):
                        all_success = False
                    chunk_index += 1
                
                # Reset
                current_chunk = [section]
                current_length = section_length
            else:
                current_chunk.append(section)
                current_length += section_length
        
        # Send last chunk
        if current_chunk:
            chunk_content = "\n---\n".join(current_chunk)
            logger.info(f"Sending message chunk {chunk_index} (last)...")
            if not self.send(chunk_content):
                all_success = False
        
        return all_success
    
    def save_report_to_file(
        self, 
        content: str, 
        filename: Optional[str] = None
    ) -> str:
        """
        Save daily report to local file

        Args:
            content: Report content
            filename: Filename (optional, auto-generated by date if not provided)

        Returns:
            Saved file path
        """
        from pathlib import Path
        
        if filename is None:
            date_str = datetime.now().strftime('%Y%m%d')
            filename = f"report_{date_str}.md"
        
        # Ensure reports directory exists (under project root)
        reports_dir = Path(__file__).parent.parent / 'reports'
        reports_dir.mkdir(parents=True, exist_ok=True)
        
        filepath = reports_dir / filename
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        
        logger.info(f"Report saved to: {filepath}")
        return str(filepath)


class NotificationBuilder:
    """
    Notification message builder

    Provides convenient message building methods
    """
    
    @staticmethod
    def build_simple_alert(
        title: str,
        content: str,
        alert_type: str = "info"
    ) -> str:
        """
        Build a simple alert message

        Args:
            title: Title
            content: Content
            alert_type: Type (info, warning, error, success)
        """
        emoji_map = {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "❌",
            "success": "✅",
        }
        emoji = emoji_map.get(alert_type, "📢")
        
        return f"{emoji} **{title}**\n\n{content}"
    
    @staticmethod
    def build_stock_summary(results: List[AnalysisResult]) -> str:
        """
        Build stock summary (short version)

        Suitable for quick notifications
        """
        lines = ["**Today's Watchlist Summary**", ""]

        for r in sorted(results, key=lambda x: x.sentiment_score, reverse=True):
            emoji = r.get_emoji()
            lines.append(f"{emoji} {r.name}({r.code}): {r.operation_advice} | Score {r.sentiment_score}")
        
        return "\n".join(lines)


# Convenience functions
def get_notification_service() -> NotificationService:
    """Get notification service instance"""
    return NotificationService()


def send_daily_report(results: List[AnalysisResult]) -> bool:
    """
    Shortcut for sending daily report

    Auto-detect channels and push
    """
    service = get_notification_service()

    # Generate report
    report = service.generate_daily_report(results)

    # Save to local
    service.save_report_to_file(report)

    # Push to configured channels (auto-detect)
    return service.send(report)


if __name__ == "__main__":
    # Test code
    logging.basicConfig(level=logging.DEBUG)

    # Mock analysis results
    test_results = [
        AnalysisResult(
            code='600519',
            name='Kweichow Moutai',
            sentiment_score=75,
            trend_prediction='Bullish',
            analysis_summary='Technically strong, news positive',
            operation_advice='Buy',
            technical_analysis='Volume breakout above MA20, MACD golden cross',
            news_summary='Company announced dividend, earnings beat expectations',
        ),
        AnalysisResult(
            code='000001',
            name='Ping An Bank',
            sentiment_score=45,
            trend_prediction='Sideways',
            analysis_summary='Consolidating, waiting for direction',
            operation_advice='Hold',
            technical_analysis='Moving averages converging, volume shrinking',
            news_summary='No major news recently',
        ),
        AnalysisResult(
            code='300750',
            name='CATL',
            sentiment_score=35,
            trend_prediction='Bearish',
            analysis_summary='Technically weakening, watch for risks',
            operation_advice='Sell',
            technical_analysis='Broke below MA10 support, insufficient volume',
            news_summary='Industry competition intensifying, margin under pressure',
        ),
    ]

    service = NotificationService()

    # Show detected channels
    print("=== Notification Channel Detection ===")
    print(f"Current channels: {service.get_channel_names()}")
    print(f"Channel list: {service.get_available_channels()}")
    print(f"Service available: {service.is_available()}")

    # Generate daily report
    print("\n=== Generate Report Test ===")
    report = service.generate_daily_report(test_results)
    print(report)

    # Save to file
    print("\n=== Save Report ===")
    filepath = service.save_report_to_file(report)
    print(f"Saved successfully: {filepath}")

    # Push test
    if service.is_available():
        print(f"\n=== Push Test ({service.get_channel_names()}) ===")
        success = service.send(report)
        print(f"Push result: {'Success' if success else 'Failed'}")
    else:
        print("\nNotification channels not configured, skipping push test")
