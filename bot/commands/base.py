# -*- coding: utf-8 -*-
"""
===================================
Command Base Class
===================================

Defines the abstract base class for command handlers. All commands must inherit from this class.
"""

from abc import ABC, abstractmethod
from typing import List, Optional

from bot.models import BotMessage, BotResponse


class BotCommand(ABC):
    """
    Abstract base class for command handlers

    All commands must inherit from this class and implement the abstract methods.

    Example usage:
        class MyCommand(BotCommand):
            @property
            def name(self) -> str:
                return "mycommand"

            @property
            def aliases(self) -> List[str]:
                return ["mc", "mycommand_alias"]

            @property
            def description(self) -> str:
                return "This is my command"

            @property
            def usage(self) -> str:
                return "/mycommand [args]"

            def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
                return BotResponse.text_response("Command executed successfully")
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Command name (without prefix)

        For example "analyze", triggered when a user inputs "/analyze"
        """
        pass

    @property
    @abstractmethod
    def aliases(self) -> List[str]:
        """
        List of command aliases

        For example ["a", "analyze_alias"], so "/a" or "analyze_alias" also triggers the command
        """
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Command description (used in help messages)"""
        pass

    @property
    @abstractmethod
    def usage(self) -> str:
        """
        Usage instructions (used in help messages)

        For example "/analyze <stock_code>"
        """
        pass

    @property
    def hidden(self) -> bool:
        """
        Whether to hide this command from the help list

        Defaults to False. Set to True to hide from the /help listing.
        """
        return False

    @property
    def admin_only(self) -> bool:
        """
        Whether this command requires admin privileges

        Defaults to False. Set to True to require admin permissions.
        """
        return False

    @abstractmethod
    def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
        """
        Execute the command

        Args:
            message: Original message object
            args: Command argument list (already split)

        Returns:
            BotResponse response object
        """
        pass

    def validate_args(self, args: List[str]) -> Optional[str]:
        """
        Validate arguments

        Subclasses can override this method for argument validation.

        Args:
            args: Command argument list

        Returns:
            None if arguments are valid, otherwise an error message string
        """
        return None

    def get_help_text(self) -> str:
        """Get help text"""
        return f"**{self.name}** - {self.description}\nUsage: `{self.usage}`"
