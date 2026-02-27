# -*- coding: utf-8 -*-
"""
===================================
API v1 Module Initialization
===================================

Responsibilities:
1. Export the v1 API router
"""

from api.v1.router import router as api_v1_router

__all__ = ["api_v1_router"]
