"""
Configuration management for OpenAlex MCP Server.
Uses environment variables with sensible defaults.
"""

import os
from typing import List, Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Server configuration
    PORT: int = int(os.getenv('PORT', '8080'))
    HOST: str = os.getenv('HOST', '0.0.0.0')

    # OpenAlex API configuration
    OPENALEX_BASE_URL: str = os.getenv('OPENALEX_BASE_URL', 'https://api.openalex.org')
    MAILTO_EMAIL: str = os.getenv('MAILTO_EMAIL', 'researcher@williamscollege.edu')

    # Rate limiting (for polite pool)
    MAX_REQUESTS_PER_SECOND: int = int(os.getenv('MAX_REQUESTS_PER_SECOND', '10'))

    # Security
    ALLOWED_ORIGINS: Optional[List[str]] = None  # Set in production

    # Logging
    LOG_LEVEL: str = os.getenv('LOG_LEVEL', 'INFO')

    class Config:
        env_file = '.env'
        case_sensitive = True


# Global settings instance
settings = Settings()
