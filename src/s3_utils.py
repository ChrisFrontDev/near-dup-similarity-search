"""
S3 utilities for downloading images and handling S3 paths.
For production use with AWS S3 or S3-compatible storage.
"""

import logging
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def is_s3_url(path: str) -> bool:
    """Check if path is an S3 URL."""
    return path.startswith('s3://') or path.startswith('https://s3.')


def download_from_s3(s3_url: str, local_path: Optional[Path] = None) -> Path:
    """
    Download image from S3 to local temporary file.
    
    Args:
        s3_url: S3 URL (e.g., s3://bucket/path/to/image.jpg or https://...)
        local_path: Optional local path to save to. If None, uses temp file.
        
    Returns:
        Path to downloaded local file
        
    Raises:
        Exception: If download fails
        
    Example:
        >>> local_file = download_from_s3("s3://my-bucket/images/photo.jpg")
        >>> # Use local_file for feature extraction
        >>> local_file.unlink()  # Clean up when done
    """
    try:
        import boto3
        from botocore.exceptions import ClientError
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 support. Install with: pip install boto3"
        )
    
    # Parse S3 URL
    if s3_url.startswith('s3://'):
        # s3://bucket/path/to/file
        parsed = urlparse(s3_url)
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
    elif 's3.amazonaws.com' in s3_url or 's3.' in s3_url:
        # https://bucket.s3.amazonaws.com/path/to/file
        # or https://s3.region.amazonaws.com/bucket/path/to/file
        parsed = urlparse(s3_url)
        path_parts = parsed.path.lstrip('/').split('/', 1)
        
        if 's3.amazonaws.com' in parsed.netloc:
            # bucket.s3.amazonaws.com format
            bucket = parsed.netloc.split('.')[0]
            key = parsed.path.lstrip('/')
        else:
            # s3.region.amazonaws.com/bucket/key format
            bucket = path_parts[0] if len(path_parts) > 0 else ''
            key = path_parts[1] if len(path_parts) > 1 else ''
    else:
        raise ValueError(f"Invalid S3 URL format: {s3_url}")
    
    if not bucket or not key:
        raise ValueError(f"Could not parse bucket and key from S3 URL: {s3_url}")
    
    # Create local path if not provided
    if local_path is None:
        # Use temp file with same extension
        suffix = Path(key).suffix or '.jpg'
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        local_path = Path(temp_file.name)
        temp_file.close()
    
    # Download from S3
    try:
        s3_client = boto3.client('s3')
        
        logger.info(
            f"Downloading from S3",
            extra={
                "bucket": bucket,
                "key": key,
                "local_path": str(local_path)
            }
        )
        
        s3_client.download_file(bucket, key, str(local_path))
        
        logger.info(
            f"Successfully downloaded from S3",
            extra={
                "s3_url": s3_url,
                "local_path": str(local_path),
                "size_bytes": local_path.stat().st_size
            }
        )
        
        return local_path
        
    except ClientError as e:
        logger.error(
            f"Failed to download from S3",
            extra={
                "s3_url": s3_url,
                "error": str(e)
            }
        )
        raise Exception(f"Failed to download from S3: {e}")


def extract_s3_metadata(s3_url: str) -> dict:
    """
    Extract metadata from S3 URL.
    
    Args:
        s3_url: S3 URL
        
    Returns:
        Dictionary with bucket, key, filename
    """
    parsed = urlparse(s3_url)
    
    if s3_url.startswith('s3://'):
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
    else:
        # HTTPS URL
        bucket = parsed.netloc.split('.')[0]
        key = parsed.path.lstrip('/')
    
    filename = Path(key).name
    
    return {
        "bucket": bucket,
        "key": key,
        "filename": filename,
        "s3_url": s3_url
    }

