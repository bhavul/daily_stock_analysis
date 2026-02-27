# -*- coding: utf-8 -*-
"""
===================================
Scheduled Task Module
===================================

Responsibilities:
1. Support daily scheduled stock analysis execution
2. Support scheduled market review execution
3. Graceful signal handling for reliable shutdown

Dependencies:
- schedule: Lightweight scheduled task library
"""

import logging
import signal
import sys
import time
import threading
from datetime import datetime
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class GracefulShutdown:
    """
    Graceful shutdown handler

    Captures SIGTERM/SIGINT signals to ensure tasks complete before exiting
    """

    def __init__(self):
        self.shutdown_requested = False
        self._lock = threading.Lock()

        # Register signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Signal handler function"""
        with self._lock:
            if not self.shutdown_requested:
                logger.info(f"Received shutdown signal ({signum}), waiting for current task to complete...")
                self.shutdown_requested = True

    @property
    def should_shutdown(self) -> bool:
        """Check whether shutdown should proceed"""
        with self._lock:
            return self.shutdown_requested


class Scheduler:
    """
    Scheduled task scheduler

    Based on the schedule library, supports:
    - Daily scheduled execution
    - Immediate execution on startup
    - Graceful shutdown
    """

    def __init__(self, schedule_time: str = "18:00"):
        """
        Initialize the scheduler

        Args:
            schedule_time: Daily execution time in "HH:MM" format
        """
        try:
            import schedule
            self.schedule = schedule
        except ImportError:
            logger.error("schedule library not installed, please run: pip install schedule")
            raise ImportError("Please install the schedule library: pip install schedule")

        self.schedule_time = schedule_time
        self.shutdown_handler = GracefulShutdown()
        self._task_callback: Optional[Callable] = None
        self._running = False

    def set_daily_task(self, task: Callable, run_immediately: bool = True):
        """
        Set a daily scheduled task

        Args:
            task: Task function to execute (no parameters)
            run_immediately: Whether to execute immediately after setting
        """
        self._task_callback = task

        # Set daily scheduled task
        self.schedule.every().day.at(self.schedule_time).do(self._safe_run_task)
        logger.info(f"Daily scheduled task set, execution time: {self.schedule_time}")

        if run_immediately:
            logger.info("Executing task immediately...")
            self._safe_run_task()

    def _safe_run_task(self):
        """Execute task safely (with exception handling)"""
        if self._task_callback is None:
            return

        try:
            logger.info("=" * 50)
            logger.info(f"Scheduled task started - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            logger.info("=" * 50)

            self._task_callback()

            logger.info(f"Scheduled task completed - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        except Exception as e:
            logger.exception(f"Scheduled task execution failed: {e}")

    def run(self):
        """
        Run the scheduler main loop

        Blocks until a shutdown signal is received
        """
        self._running = True
        logger.info("Scheduler started running...")
        logger.info(f"Next execution time: {self._get_next_run_time()}")

        while self._running and not self.shutdown_handler.should_shutdown:
            self.schedule.run_pending()
            time.sleep(30)  # Check every 30 seconds

            # Print heartbeat once per hour
            if datetime.now().minute == 0 and datetime.now().second < 30:
                logger.info(f"Scheduler running... Next execution: {self._get_next_run_time()}")

        logger.info("Scheduler stopped")

    def _get_next_run_time(self) -> str:
        """Get next execution time"""
        jobs = self.schedule.get_jobs()
        if jobs:
            next_run = min(job.next_run for job in jobs)
            return next_run.strftime('%Y-%m-%d %H:%M:%S')
        return "Not set"

    def stop(self):
        """Stop the scheduler"""
        self._running = False


def run_with_schedule(
    task: Callable,
    schedule_time: str = "18:00",
    run_immediately: bool = True
):
    """
    Convenience function: run a task with scheduled execution

    Args:
        task: Task function to execute
        schedule_time: Daily execution time
        run_immediately: Whether to execute immediately
    """
    scheduler = Scheduler(schedule_time=schedule_time)
    scheduler.set_daily_task(task, run_immediately=run_immediately)
    scheduler.run()


if __name__ == "__main__":
    # Test scheduled execution
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s',
    )

    def test_task():
        print(f"Task executing... {datetime.now()}")
        time.sleep(2)
        print("Task complete!")

    print("Starting test scheduler (press Ctrl+C to exit)")
    run_with_schedule(test_task, schedule_time="23:59", run_immediately=True)
