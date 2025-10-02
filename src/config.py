"""Configuration settings for the similarity search application."""

import os
from typing import Optional, List
try:
    from pydantic_settings import BaseSettings
except ImportError:
    from pydantic import BaseSettings
from pydantic import Field, validator


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Elasticsearch settings
    elasticsearch_host: str = Field(default="localhost", description="Elasticsearch host")
    elasticsearch_port: int = Field(default=9200, ge=1, le=65535, description="Elasticsearch port")
    elasticsearch_username: Optional[str] = Field(default=None, description="Elasticsearch username")
    elasticsearch_password: Optional[str] = Field(default=None, description="Elasticsearch password")
    elasticsearch_max_connections: int = Field(default=50, ge=1, description="Max ES connection pool size")
    elasticsearch_timeout: int = Field(default=45, ge=5, description="ES request timeout in seconds")
    
    # Model configuration settings
    device: str = Field(default="cpu", description="Device for model inference (cpu, cuda, auto)")
    
    # Search settings
    similarity_threshold: float = Field(default=0.8, ge=0.0, le=1.0, description="Default similarity threshold")
    max_results: int = Field(default=10, ge=1, le=1000, description="Default max search results")
    
    # API settings
    api_host: str = Field(default="0.0.0.0", description="API host address")
    api_port: int = Field(default=8000, ge=1, le=65535, description="API port")
    api_title: str = Field(default="Near-Duplicate Image Search", description="API title")
    api_version: str = Field(default="3.0.0", description="API version")
    
    # Security settings
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8000", "http://localhost:8001"],
        description="Allowed CORS origins (comma-separated in env)"
    )
    cors_allow_credentials: bool = Field(default=True, description="Allow credentials in CORS")
    max_upload_size_mb: int = Field(default=10, ge=1, le=100, description="Max file upload size in MB")
    allowed_extensions: List[str] = Field(
        default=[".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"],
        description="Allowed image file extensions"
    )
    
    # Logging settings
    log_level: str = Field(default="INFO", description="Logging level")
    log_format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Log format string"
    )
    
    # Performance settings
    batch_size: int = Field(default=100, ge=1, le=1000, description="Default batch processing size")
    cache_enabled: bool = Field(default=True, description="Enable result caching")
    
    # AWS/S3 settings
    aws_access_key_id: Optional[str] = Field(default=None, description="AWS access key ID")
    aws_secret_access_key: Optional[str] = Field(default=None, description="AWS secret access key")
    aws_default_region: str = Field(default="us-east-1", description="AWS default region")
    s3_bucket_name: Optional[str] = Field(default=None, description="S3 bucket name for image storage")
    s3_enabled: bool = Field(default=False, description="Enable S3 integration")
    
    @validator('cors_origins', pre=True)
    def parse_cors_origins(cls, v):
        """Parse CORS origins from comma-separated string or list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(',') if origin.strip()]
        return v
    
    @validator('allowed_extensions', pre=True)
    def parse_allowed_extensions(cls, v):
        """Parse allowed extensions from comma-separated string or list."""
        if isinstance(v, str):
            return [ext.strip() for ext in v.split(',') if ext.strip()]
        return v
    
    @validator('device')
    def validate_device(cls, v):
        """Validate device setting."""
        valid_devices = ['cpu', 'cuda', 'auto']
        if v.lower() not in valid_devices:
            raise ValueError(f"Device must be one of {valid_devices}")
        return v.lower()
    
    @property
    def max_upload_size_bytes(self) -> int:
        """Get max upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024
    
    def configure_aws_environment(self) -> None:
        """Configure AWS environment variables from settings."""
        if self.aws_access_key_id:
            os.environ['AWS_ACCESS_KEY_ID'] = self.aws_access_key_id
        if self.aws_secret_access_key:
            os.environ['AWS_SECRET_ACCESS_KEY'] = self.aws_secret_access_key
        if self.aws_default_region:
            os.environ['AWS_DEFAULT_REGION'] = self.aws_default_region
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        env_prefix = ""


# Global settings instance
settings = Settings()
