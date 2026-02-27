# -*- coding: utf-8 -*-
"""
Chat command for free-form conversation with the Agent.
"""

import logging

from bot.commands.base import BotCommand
from bot.models import BotMessage, BotResponse
from src.config import get_config

logger = logging.getLogger(__name__)

class ChatCommand(BotCommand):
    """
    Chat command handler.

    Usage: /chat <message>
    Example: /chat Help me analyze Moutai's recent trend
    """

    @property
    def name(self) -> str:
        return "chat"

    @property
    def description(self) -> str:
        return "Free-form conversation with the AI assistant (requires Agent mode)"

    @property
    def usage(self) -> str:
        return "/chat <question>"

    @property
    def aliases(self) -> list[str]:
        return ["c", "问"]

    def execute(self, message: BotMessage, args: list[str]) -> BotResponse:
        """Execute the chat command."""
        config = get_config()

        if not config.agent_mode:
            return BotResponse.text_response(
                "⚠️ Agent mode is not enabled; the chat feature is unavailable.\nPlease set `AGENT_MODE=true` in the configuration."
            )

        if not args:
            return BotResponse.text_response(
                "⚠️ Please provide a question to ask.\nUsage: `/chat <question>`\nExample: `/chat Help me analyze Moutai's recent trend`"
            )

        user_message = " ".join(args)
        session_id = f"{message.platform}_{message.user_id}"

        try:
            from src.agent.factory import build_agent_executor
            executor = build_agent_executor(config)
            result = executor.chat(message=user_message, session_id=session_id)

            if result.success:
                return BotResponse.text_response(result.content)
            else:
                return BotResponse.text_response(f"⚠️ Chat failed: {result.error}")

        except Exception as e:
            logger.error(f"Chat command failed: {e}")
            logger.exception("Chat error details:")
            return BotResponse.text_response(f"⚠️ Chat execution error: {str(e)}")
