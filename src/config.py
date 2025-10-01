"""Configuration settings for the similarity search application."""

import os
from typing import Optional
try:
    from pydantic_settings import BaseSettings
except ImportError:
    from pydantic import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Elasticsearch settings
    elasticsearch_host: str = "localhost"
    elasticsearch_port: int = 9200
    elasticsearch_username: Optional[str] = None
    elasticsearch_password: Optional[str] = None
    # Note: Index name comes from ESIndexManager (config/index_config.json), not here!
    
    # Model configuration settings - NO FALLBACKS!
    # Legacy settings REMOVED - no more silent fallbacks to hardcoded models
    device: str = "cpu"  # Will be auto-detected to use GPU if available
    
    # Search settings (defaults for Elasticsearch)
    similarity_threshold: float = 0.8
    max_results: int = 10
    
    # API settings
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
