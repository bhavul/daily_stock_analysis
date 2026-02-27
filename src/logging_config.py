# -*- coding: utf-8 -*-
"""
===================================
Logging Configuration Module - Unified Logging System Initialization
===================================

Responsibilities:
1. Provide unified log format and configuration constants
2. Support three-tier logging output: console + file (regular/debug)
3. Automatically reduce third-party library log levels
"""

import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional

# ============================================================
# Log format constants
# ============================================================

LOG_FORMAT = '%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# Default third-party libraries to reduce log levels for
DEFAULT_QUIET_LOGGERS = [
    'urllib3',
    'sqlalchemy',
    'google',
    'httpx',
]


def setup_logging(
    log_prefix: str = "app",
    log_dir: str = "./logs",
    console_level: Optional[int] = None,
    debug: bool = False,
    extra_quiet_loggers: Optional[List[str]] = None,
) -> None:
    """
    Unified logging system initialization

    Configures three-tier log output:
    1. Console: level set by debug parameter or console_level
    2. Regular log file: INFO level, 10MB rotation, 5 backups
    3. Debug log file: DEBUG level, 50MB rotation, 3 backups

    Args:
        log_prefix: Log file name prefix (e.g. "api_server" -> api_server_20240101.log)
        log_dir: Log file directory, default ./logs
        console_level: Console log level (optional, takes priority over debug parameter)
        debug: Whether to enable debug mode (console outputs DEBUG level)
        extra_quiet_loggers: Additional third-party libraries to reduce log levels for
    """
    # Determine console log level
    if console_level is not None:
        level = console_level
    else:
        level = logging.DEBUG if debug else logging.INFO

    # Create log directory
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Log file paths (split by date)
    today_str = datetime.now().strftime('%Y%m%d')
    log_file = log_path / f"{log_prefix}_{today_str}.log"
    debug_log_file = log_path / f"{log_prefix}_debug_{today_str}.log"

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)  # Set root logger to DEBUG; handlers control output level

    # Clear existing handlers to avoid duplicates
    if root_logger.handlers:
        root_logger.handlers.clear()

    # Handler 1: Console output
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    root_logger.addHandler(console_handler)

    # Handler 2: Regular log file (INFO level, 10MB rotation)
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    root_logger.addHandler(file_handler)

    # Handler 3: Debug log file (DEBUG level, includes all detailed information)
    debug_handler = RotatingFileHandler(
        debug_log_file,
        maxBytes=50 * 1024 * 1024,  # 50MB
        backupCount=3,
        encoding='utf-8'
    )
    debug_handler.setLevel(logging.DEBUG)
    debug_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    root_logger.addHandler(debug_handler)

    # Reduce third-party library log levels
    quiet_loggers = DEFAULT_QUIET_LOGGERS.copy()
    if extra_quiet_loggers:
        quiet_loggers.extend(extra_quiet_loggers)

    for logger_name in quiet_loggers:
        logging.getLogger(logger_name).setLevel(logging.WARNING)

    # Output initialization complete message
    logging.info(f"Logging system initialized, log directory: {log_path.absolute()}")
    logging.info(f"Regular log: {log_file}")
    logging.info(f"Debug log: {debug_log_file}")
