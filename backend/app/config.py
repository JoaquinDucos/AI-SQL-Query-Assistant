"""
Configuration settings for the SQL Query Application.
Uses environment variables with sensible defaults.
"""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""
    
    # ─────────────────────────────────────────────────────────────────────────
    # Model Configuration (AirLLM)
    # ─────────────────────────────────────────────────────────────────────────
    model_name: str = "defog/sqlcoder-34b-alpha"
    fallback_model: str = "Qwen/Qwen2.5-Coder-7B-Instruct"
    model_compression: str = "4bit"  # '4bit', '8bit', or None
    airllm_shards_path: str = "/app/model_shards"
    hf_token: Optional[str] = None
    
    # ─────────────────────────────────────────────────────────────────────────
    # Database Configuration
    # ─────────────────────────────────────────────────────────────────────────
    database_path: str = "/app/data/sales.db"
    csv_path: str = "/app/data.csv"
    
    # ─────────────────────────────────────────────────────────────────────────
    # Query Configuration
    # ─────────────────────────────────────────────────────────────────────────
    max_retries: int = 3
    max_results: int = 1000
    max_new_tokens: int = 500
    
    # ─────────────────────────────────────────────────────────────────────────
    # Logging
    # ─────────────────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"
        extra = "ignore"


# Global settings instance
settings = Settings()
