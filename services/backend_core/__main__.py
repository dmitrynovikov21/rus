"""
Main entry point for Backend Core API.
Central nervous system for all bots.
"""

import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common import (
    get_settings,
    setup_logger,
    get_logger,
    init_database,
    close_database,
)
from services.backend_core.api import internal_router, admin_router

# Initialize settings and logger
settings = get_settings()
setup_logger(log_level=settings.log_level, json_format=not settings.debug)
logger = get_logger(__name__)


# Create FastAPI app
app = FastAPI(
    title="Traffic Factory - Backend Core",
    description="Central API for Downloader, Converter, and Compressor bots",
    version="1.0.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(internal_router)
app.include_router(admin_router)


@app.on_event("startup")
async def startup():
    """Initialize database on startup."""
    logger.info("backend_core_starting")
    
    try:
        await init_database()
        logger.info("database_initialized")
    except Exception as e:
        logger.error("database_init_failed", error=str(e))
        raise


@app.on_event("shutdown")
async def shutdown():
    """Close database on shutdown."""
    logger.info("backend_core_shutting_down")
    
    try:
        await close_database()
        logger.info("database_closed")
    except Exception as e:
        logger.warning("database_close_failed", error=str(e))


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Backend Core",
        "version": "1.0.0",
        "status": "running",
    }


if __name__ == "__main__":
    uvicorn.run(
        "services.backend_core.__main__:app",
        host="0.0.0.0",
        port=8080,
        reload=settings.debug,
    )

