# -*- coding: utf-8 -*-
"""
===================================
FastAPI Application Factory Module
===================================

Responsibilities:
1. Create and configure the FastAPI application instance
2. Configure CORS middleware
3. Register routes and exception handlers
4. Serve frontend static files (production mode)

Usage:
    from api.app import create_app
    app = create_app()
"""

import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from api.v1 import api_v1_router
from api.middlewares.auth import add_auth_middleware
from api.middlewares.error_handler import add_error_handlers
from api.v1.schemas.common import RootResponse, HealthResponse
from src.services.system_config_service import SystemConfigService


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    """Initialize and release shared services for the app lifecycle."""
    app.state.system_config_service = SystemConfigService()
    try:
        yield
    finally:
        if hasattr(app.state, "system_config_service"):
            delattr(app.state, "system_config_service")


def create_app(static_dir: Optional[Path] = None) -> FastAPI:
    """
    Create and configure the FastAPI application instance

    Args:
        static_dir: Path to the static files directory (optional, defaults to 'static' under the project root)

    Returns:
        A fully configured FastAPI application instance
    """
    # Default static files directory
    if static_dir is None:
        static_dir = Path(__file__).parent.parent / "static"

    # Create FastAPI instance
    app = FastAPI(
        title="Daily Stock Analysis API",
        description=(
            "A-share / HK / US watchlist intelligent analysis system API\n\n"
            "## Feature Modules\n"
            "- Stock Analysis: Trigger AI-powered analysis\n"
            "- History: Query historical analysis reports\n"
            "- Stock Data: Retrieve market data\n\n"
            "## Authentication\n"
            "No authentication required in the current version"
        ),
        version="1.0.0",
        lifespan=app_lifespan,
    )

    # ============================================================
    # CORS Configuration
    # ============================================================

    allowed_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Add extra allowed origins from environment variable
    extra_origins = os.environ.get("CORS_ORIGINS", "")
    if extra_origins:
        allowed_origins.extend([o.strip() for o in extra_origins.split(",") if o.strip()])

    # Allow all origins (for development/demo)
    if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
        allowed_origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    add_auth_middleware(app)

    # ============================================================
    # Register Routes
    # ============================================================

    app.include_router(api_v1_router)
    add_error_handlers(app)

    # ============================================================
    # Root Route and Health Check
    # ============================================================

    has_frontend = static_dir.exists() and (static_dir / "index.html").exists()

    if has_frontend:
        @app.get("/", include_in_schema=False)
        async def root():
            """Root route - return frontend page"""
            return FileResponse(static_dir / "index.html")
    else:
        @app.get(
            "/",
            response_model=RootResponse,
            tags=["Health"],
            summary="API Root Route",
            description="Returns API runtime status information"
        )
        async def root() -> RootResponse:
            """Root route - API status information"""
            return RootResponse(
                message="Daily Stock Analysis API is running",
                version="1.0.0"
            )

    @app.get(
        "/api/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Health Check",
        description="Used by load balancers or monitoring systems to check service status"
    )
    async def health_check() -> HealthResponse:
        """Health check endpoint"""
        return HealthResponse(
            status="ok",
            timestamp=datetime.now().isoformat()
        )

    # ============================================================
    # Static File Hosting (Frontend SPA)
    # ============================================================

    if has_frontend:
        # Mount static assets directory
        assets_dir = static_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        # SPA route fallback
        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(request: Request, full_path: str):
            """SPA route fallback - return index.html for non-API routes"""
            if full_path.startswith("api/"):
                return None

            file_path = static_dir / full_path
            if file_path.exists() and file_path.is_file():
                return FileResponse(file_path)

            return FileResponse(static_dir / "index.html")

    return app


# Default application instance (for direct use by uvicorn)
app = create_app()
