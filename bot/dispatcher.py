# -*- coding: utf-8 -*-
"""
===================================
Command Dispatcher
===================================

Responsible for parsing commands, matching handlers, and dispatching execution.
"""

import logging
import time
from collections import defaultdict
from typing import Dict, List, Optional, Type, Callable

from bot.models import BotMessage, BotResponse
from bot.commands.base import BotCommand

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Simple rate limiter

    Based on a sliding window algorithm, limits request frequency per user.
    """

    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        """
        Args:
            max_requests: Maximum number of requests within the window
            window_seconds: Window duration (seconds)
        """
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, List[float]] = defaultdict(list)

    def is_allowed(self, user_id: str) -> bool:
        """
        Check if a user is allowed to make a request

        Args:
            user_id: User identifier

        Returns:
            Whether the request is allowed
        """
        now = time.time()
        window_start = now - self.window_seconds

        # Clean up expired records
        self._requests[user_id] = [
            t for t in self._requests[user_id]
            if t > window_start
        ]

        # Check if limit is exceeded
        if len(self._requests[user_id]) >= self.max_requests:
            return False

        # Record this request
        self._requests[user_id].append(now)
        return True

    def get_remaining(self, user_id: str) -> int:
        """Get the remaining number of available requests"""
        now = time.time()
        window_start = now - self.window_seconds

        # Clean up expired records
        self._requests[user_id] = [
            t for t in self._requests[user_id]
            if t > window_start
        ]

        return max(0, self.max_requests - len(self._requests[user_id]))


class CommandDispatcher:
    """
    Command Dispatcher

    Responsibilities:
    1. Register and manage command handlers
    2. Parse commands and arguments from messages
    3. Dispatch commands to corresponding handlers
    4. Handle unknown commands and errors

    Example usage:
        dispatcher = CommandDispatcher()
        dispatcher.register(AnalyzeCommand())
        dispatcher.register(HelpCommand())

        response = dispatcher.dispatch(message)
    """

    def __init__(
        self,
        command_prefix: str = "/",
        rate_limit_requests: int = 10,
        rate_limit_window: int = 60,
        admin_users: Optional[List[str]] = None
    ):
        """
        Args:
            command_prefix: Command prefix, default "/"
            rate_limit_requests: Rate limit: maximum requests within window
            rate_limit_window: Rate limit: window duration (seconds)
            admin_users: List of admin user IDs
        """
        self.command_prefix = command_prefix
        self.admin_users = set(admin_users or [])

        self._commands: Dict[str, BotCommand] = {}
        self._aliases: Dict[str, str] = {}
        self._rate_limiter = RateLimiter(rate_limit_requests, rate_limit_window)

        # Callback function: get command list for the help command
        self._help_command_getter: Optional[Callable] = None

    def register(self, command: BotCommand) -> None:
        """
        Register a command

        Args:
            command: Command instance
        """
        name = command.name.lower()

        if name in self._commands:
            logger.warning(f"[Dispatcher] Command '{name}' already exists, will be overwritten")

        self._commands[name] = command
        logger.debug(f"[Dispatcher] Registered command: {name}")

        # Register aliases
        for alias in command.aliases:
            alias_lower = alias.lower()
            if alias_lower in self._aliases:
                logger.warning(f"[Dispatcher] Alias '{alias_lower}' already exists, will be overwritten")
            self._aliases[alias_lower] = name
            logger.debug(f"[Dispatcher] Registered alias: {alias_lower} -> {name}")

    def register_class(self, command_class: Type[BotCommand]) -> None:
        """
        Register a command class (auto-instantiated)

        Args:
            command_class: Command class
        """
        self.register(command_class())

    def unregister(self, name: str) -> bool:
        """
        Unregister a command

        Args:
            name: Command name

        Returns:
            Whether unregistration was successful
        """
        name = name.lower()

        if name not in self._commands:
            return False

        command = self._commands.pop(name)

        # Remove aliases
        for alias in command.aliases:
            self._aliases.pop(alias.lower(), None)

        logger.debug(f"[Dispatcher] Unregistered command: {name}")
        return True

    def get_command(self, name: str) -> Optional[BotCommand]:
        """
        Get a command

        Supports lookup by command name and alias.

        Args:
            name: Command name or alias

        Returns:
            Command instance, or None
        """
        name = name.lower()

        # Check command name first
        if name in self._commands:
            return self._commands[name]

        # Then check aliases
        if name in self._aliases:
            return self._commands.get(self._aliases[name])

        return None

    def list_commands(self, include_hidden: bool = False) -> List[BotCommand]:
        """
        List all commands

        Args:
            include_hidden: Whether to include hidden commands

        Returns:
            List of commands
        """
        commands = list(self._commands.values())

        if not include_hidden:
            commands = [c for c in commands if not c.hidden]

        return sorted(commands, key=lambda c: c.name)

    def is_admin(self, user_id: str) -> bool:
        """Check if a user is an admin"""
        return user_id in self.admin_users

    def add_admin(self, user_id: str) -> None:
        """Add an admin"""
        self.admin_users.add(user_id)

    def remove_admin(self, user_id: str) -> None:
        """Remove an admin"""
        self.admin_users.discard(user_id)

    def dispatch(self, message: BotMessage) -> BotResponse:
        """
        Dispatch a message to the corresponding command

        Args:
            message: Message object

        Returns:
            Response object
        """
        # 1. Check rate limit
        if not self._rate_limiter.is_allowed(message.user_id):
            remaining_time = self._rate_limiter.window_seconds
            return BotResponse.error_response(
                f"Too many requests, please try again in {remaining_time} seconds"
            )

        # 2. Parse command and arguments
        cmd_name, args = message.get_command_and_args(self.command_prefix)

        if cmd_name is None:
            # Not a command, check if the bot was @mentioned
            if message.mentioned:
                return BotResponse.text_response(
                    "Hello! I am the Stock Analysis Assistant.\n"
                    f"Send `{self.command_prefix}help` to see available commands."
                )
            # Non-command message, do not process
            return BotResponse.text_response("")

        logger.info(f"[Dispatcher] Received command: {cmd_name}, args: {args}, user: {message.user_name}")

        # 3. Find command handler
        command = self.get_command(cmd_name)

        if command is None:
            return BotResponse.error_response(
                f"Unknown command: {cmd_name}\n"
                f"Send `{self.command_prefix}help` to see available commands."
            )

        # 4. Check permissions
        if command.admin_only and not self.is_admin(message.user_id):
            return BotResponse.error_response("This command requires admin privileges")

        # 5. Validate arguments
        error_msg = command.validate_args(args)
        if error_msg:
            return BotResponse.error_response(
                f"{error_msg}\nUsage: `{command.usage}`"
            )

        # 6. Execute command
        try:
            response = command.execute(message, args)
            logger.info(f"[Dispatcher] Command {cmd_name} executed successfully")
            return response
        except Exception as e:
            logger.error(f"[Dispatcher] Command {cmd_name} execution failed: {e}")
            logger.exception(e)
            return BotResponse.error_response(f"Command execution failed: {str(e)[:100]}")

    def set_help_command_getter(self, getter: Callable) -> None:
        """
        Set the command list getter for the help command

        Used to let HelpCommand retrieve the command list.

        Args:
            getter: Callback function that returns a command list
        """
        self._help_command_getter = getter


# Global dispatcher instance
_dispatcher: Optional[CommandDispatcher] = None


def get_dispatcher() -> CommandDispatcher:
    """
    Get the global dispatcher instance

    Uses the singleton pattern; automatically initializes and registers all commands on first call.
    """
    global _dispatcher

    if _dispatcher is None:
        from src.config import get_config

        config = get_config()

        # Create dispatcher
        _dispatcher = CommandDispatcher(
            command_prefix=getattr(config, 'bot_command_prefix', '/'),
            rate_limit_requests=getattr(config, 'bot_rate_limit_requests', 10),
            rate_limit_window=getattr(config, 'bot_rate_limit_window', 60),
            admin_users=getattr(config, 'bot_admin_users', []),
        )

        # Auto-register all commands
        from bot.commands import ALL_COMMANDS
        for command_class in ALL_COMMANDS:
            _dispatcher.register_class(command_class)

        logger.info(f"[Dispatcher] Initialization complete, {len(_dispatcher._commands)} commands registered")

    return _dispatcher


def reset_dispatcher() -> None:
    """Reset the global dispatcher (mainly for testing)"""
    global _dispatcher
    _dispatcher = None
