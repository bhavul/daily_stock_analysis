# -*- coding: utf-8 -*-
"""
===================================
Enum Type Definitions
===================================

Centralized management of enum types used throughout the system,
providing type safety and code readability.
"""

from enum import Enum


class ReportType(str, Enum):
    """
    Report type enum

    Used to select the report format when triggering analysis via API.
    Inherits from str for direct string comparison and serialization.
    """
    SIMPLE = "simple"  # Simple report: uses generate_single_stock_report
    FULL = "full"      # Full report: uses generate_dashboard_report

    @classmethod
    def from_str(cls, value: str) -> "ReportType":
        """
        Safely convert a string to an enum value

        Args:
            value: String value

        Returns:
            Corresponding enum value; returns default SIMPLE for invalid input
        """
        try:
            return cls(value.lower().strip())
        except (ValueError, AttributeError):
            return cls.SIMPLE

    @property
    def display_name(self) -> str:
        """Get the display name"""
        return {
            ReportType.SIMPLE: "Simple Report",
            ReportType.FULL: "Full Report",
        }.get(self, "Simple Report")
