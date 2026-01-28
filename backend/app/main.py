"""
SQL Query Application - Main FastAPI Application
Natural Language to SQL using AirLLM for high-accuracy inference on any hardware.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database.loader import load_csv_to_sqlite, check_database_exists
from app.llm.client import LLMClient
from app.api.routes import router

# ─────────────────────────────────────────────────────────────────────────────
# Logging Configuration
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Global LLM Client (initialized on startup)
# ─────────────────────────────────────────────────────────────────────────────
from typing import Optional
llm_client: Optional[LLMClient] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    - Loads CSV data into SQLite on startup
    - Initializes AirLLM model
    """
    global llm_client
    
    logger.info("=" * 60)
    logger.info("SQL Query Application Starting...")
    logger.info("=" * 60)
    
    # ─────────────────────────────────────────────────────────────────────
    # Step 1: Load CSV into SQLite (if not already done)
    # ─────────────────────────────────────────────────────────────────────
    if not check_database_exists(settings.database_path):
        logger.info(f"Loading CSV data from {settings.csv_path}...")
        row_count = load_csv_to_sqlite(settings.csv_path, settings.database_path)
        logger.info(f"Loaded {row_count:,} rows into SQLite database")
    else:
        logger.info("Database already exists, skipping CSV load")
    
    # ─────────────────────────────────────────────────────────────────────
    # Step 2: Initialize AirLLM Model
    # ─────────────────────────────────────────────────────────────────────
    logger.info(f"Initializing AirLLM with model: {settings.model_name}")
    logger.info(f"Compression: {settings.model_compression}")
    logger.info("This may take a few minutes on first run (downloading & sharding model)...")
    
    try:
        llm_client = LLMClient(
            model_name=settings.model_name,
            fallback_model=settings.fallback_model,
            compression=settings.model_compression,
            shards_path=settings.airllm_shards_path,
            hf_token=settings.hf_token
        )
        llm_client.initialize()
        logger.info("AirLLM model initialized successfully!")
    except Exception as e:
        logger.error(f"Failed to initialize primary model: {e}")
        logger.info(f"Trying fallback model: {settings.fallback_model}")
        try:
            llm_client = LLMClient(
                model_name=settings.fallback_model,
                fallback_model=settings.fallback_model,
                compression=settings.model_compression,
                shards_path=settings.airllm_shards_path,
                hf_token=settings.hf_token
            )
            llm_client.initialize()
            logger.info("Fallback model initialized successfully!")
        except Exception as e2:
            logger.error(f"Failed to initialize fallback model: {e2}")
            llm_client = None
    
    logger.info("=" * 60)
    logger.info("Application Ready!")
    logger.info("=" * 60)
    
    # Make LLM client available to routes
    app.state.llm_client = llm_client
    
    yield
    
    # Cleanup on shutdown
    logger.info("Shutting down...")


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI Application
# ─────────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="SQL Query Application",
    description="Natural Language to SQL using AirLLM - runs 34B models on minimal hardware!",
    version="1.0.0",
    lifespan=lifespan
)

# ─────────────────────────────────────────────────────────────────────────────
# CORS Middleware (allow frontend to connect)
# ─────────────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict this
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────────────────────────────────────
# Include API Routes
# ─────────────────────────────────────────────────────────────────────────────
app.include_router(router)


@app.get("/")
async def root():
    """Root endpoint with application info."""
    return {
        "name": "SQL Query Application",
        "version": "1.0.0",
        "description": "Natural Language to SQL using AirLLM",
        "docs": "/docs",
        "health": "/health"
    }
